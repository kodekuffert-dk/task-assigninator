import hashlib
import json
import os
import stat

import pytest


def write_inputs(directory):
    directory.mkdir()
    students_csv = directory / "students.csv"
    students_csv.write_bytes(b"student_number;name\n101;Synthetic One\n102;Synthetic Two\n")
    tasks_dir = directory / "tasks"
    tasks_dir.mkdir()
    for name in ("one.md", "two.md", "three.md"):
        (tasks_dir / name).write_bytes(f"Synthetic task {name}\n".encode("utf-8"))
    return students_csv, tasks_dir


def make_assignment(core, directory):
    students_csv, tasks_dir = write_inputs(directory / "inputs")
    output_dir = directory / "ordinary"
    html_path, audit_path, signature_path, _ = core.assign_tasks(
        students_csv, tasks_dir, output_dir=output_dir
    )
    return students_csv, tasks_dir, output_dir, html_path, audit_path, signature_path


def test_key_source_precedence_and_trailing_newline_policy(
    cli_module, monkeypatch, tmp_path
):
    config_dir = tmp_path / "xdg"
    default_key = config_dir / "task-assigninator" / "audit.key"
    default_key.parent.mkdir(parents=True)
    default_key.write_bytes(b"default-key\n")
    explicit_key = tmp_path / "explicit.key"
    explicit_key.write_bytes(b"explicit-key\r\n")
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "environment-key")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_dir))

    assert cli_module.get_audit_hmac_key(explicit_key) == b"explicit-key"
    assert cli_module.get_audit_hmac_key() == b"environment-key"

    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")
    assert cli_module.get_audit_hmac_key() == b"default-key"


@pytest.mark.parametrize(
    ("legacy_key", "file_contents"),
    [
        ("ordinary-key", "ordinary-key\n"),
        ("key-ending-lf\n", "key-ending-lf\n\n"),
        ("key-ending-cr\r", "key-ending-cr\r\r\n"),
        ("key-ending-crlf\r\n", "key-ending-crlf\r\n\n"),
    ],
)
def test_environment_key_can_be_migrated_without_changing_signing_bytes(
    cli_module, monkeypatch, tmp_path, legacy_key, file_contents
):
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", legacy_key)
    key_path = tmp_path / "migrated.key"
    key_path.write_bytes(file_contents.encode("utf-8"))
    assert cli_module.get_audit_hmac_key(key_path) == cli_module.get_audit_hmac_key()


@pytest.mark.parametrize("kind", ["missing", "empty", "invalid_utf8", "directory", "fifo"])
def test_explicit_invalid_key_file_fails_without_fallback(
    cli_module, monkeypatch, tmp_path, kind
):
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "must-not-be-used")
    key_path = tmp_path / "selected.key"
    if kind == "empty":
        key_path.write_bytes(b"")
    elif kind == "invalid_utf8":
        key_path.write_bytes(b"\xff")
    elif kind == "directory":
        key_path.mkdir()
    elif kind == "fifo":
        if not hasattr(os, "mkfifo"):
            pytest.skip("Named pipes are not available on this platform")
        os.mkfifo(key_path)

    with pytest.raises((OSError, ValueError)):
        cli_module.get_audit_hmac_key(key_path)


def test_unreadable_explicit_key_file_fails_without_fallback(
    cli_module, monkeypatch, tmp_path
):
    key_path = tmp_path / "unreadable.key"
    key_path.write_text("synthetic-key", encoding="utf-8")
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "must-not-be-used")
    original_open = os.open

    def deny_key_read(path, flags, *args, **kwargs):
        if os.fspath(path) == os.fspath(key_path):
            raise PermissionError("synthetic unreadable key file")
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(cli_module.os, "open", deny_key_read)
    with pytest.raises(PermissionError, match="synthetic unreadable"):
        cli_module.get_audit_hmac_key(key_path)


def test_force_assignment_rejects_key_file_at_output_path(
    cli_module, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    external_key = tmp_path / "external.key"
    key_bytes = b"synthetic-protected-key\n"
    external_key.write_bytes(key_bytes)
    html_path, audit_path, signature_path, _ = cli_module.assign_tasks(
        students_csv, tasks_dir, output_dir=output_dir, key_file=external_key
    )
    (output_dir / "path-alias").mkdir()
    key_path = output_dir / "path-alias" / ".." / "assigned_tasks.html"
    html_path.write_bytes(key_bytes)
    original_html = html_path.read_bytes()
    original_audit = audit_path.read_bytes()
    original_signature = signature_path.read_bytes()

    with pytest.raises(ValueError, match="collides with an input file"):
        cli_module.assign_tasks(
            students_csv,
            tasks_dir,
            output_dir=output_dir,
            force=True,
            key_file=key_path,
        )

    assert key_path.read_bytes() == original_html
    assert html_path.read_bytes() == original_html
    assert audit_path.read_bytes() == original_audit
    assert signature_path.read_bytes() == original_signature
    assert cli_module.verify_audit_file(audit_path, key_file=key_path)[0] is True


def test_force_reassignment_rejects_key_file_at_output_path(
    cli_module, tmp_path
):
    students_csv, tasks_dir, _, _, source_audit_path, _ = make_assignment(
        cli_module, tmp_path
    )
    output_dir = tmp_path / "reassignment results"
    html_path, audit_path, signature_path, _ = cli_module.reassign_tasks(
        students_csv, tasks_dir, source_audit_path, output_dir=output_dir
    )
    key_path = output_dir / "reassigned_tasks.html"
    key_bytes = b"pytest-only-audit-key\n"
    html_path.write_bytes(key_bytes)
    original_html = html_path.read_bytes()
    original_audit = audit_path.read_bytes()
    original_signature = signature_path.read_bytes()

    with pytest.raises(ValueError, match="collides with an input file"):
        cli_module.reassign_tasks(
            students_csv,
            tasks_dir,
            source_audit_path,
            output_dir=output_dir,
            force=True,
            key_file=key_path,
        )

    assert key_path.read_bytes() == original_html
    assert html_path.read_bytes() == original_html
    assert audit_path.read_bytes() == original_audit
    assert signature_path.read_bytes() == original_signature
    assert cli_module.verify_audit_file(audit_path, key_file=key_path)[0] is True


@pytest.mark.parametrize("operation", ["assign", "reassign"])
@pytest.mark.parametrize("key_source", ["explicit", "default"])
def test_selected_key_inside_task_directory_is_rejected_before_outputs(
    cli_module, monkeypatch, tmp_path, operation, key_source
):
    students_csv = tmp_path / "students.csv"
    students_csv.write_bytes(b"student_number;name\n101;Synthetic One\n102;Synthetic Two\n")
    if key_source == "default":
        config_home = tmp_path / "config"
        tasks_dir = config_home / "task-assigninator"
        tasks_dir.mkdir(parents=True)
        key_path = tasks_dir / "audit.key"
        explicit_key = None
    else:
        tasks_dir = tmp_path / "tasks"
        tasks_dir.mkdir()
        key_path = tasks_dir / "audit.key"
        explicit_key = key_path

    for name in ("one.md", "two.md", "three.md"):
        (tasks_dir / name).write_bytes(f"Synthetic task {name}\n".encode("utf-8"))
    source_audit_path = None
    if operation == "reassign":
        if key_source == "default":
            source_tasks_dir = tmp_path / "source-tasks"
            source_tasks_dir.mkdir()
            for name in ("one.md", "two.md", "three.md"):
                (source_tasks_dir / name).write_bytes((tasks_dir / name).read_bytes())
        else:
            source_tasks_dir = tasks_dir
        _, source_audit_path, _, _ = cli_module.assign_tasks(
            students_csv, source_tasks_dir, output_dir=tmp_path / "source-results"
        )
    if key_source == "default":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
        monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")
    key_bytes = b"pytest-only-audit-key\n"
    key_path.write_bytes(key_bytes)
    key_hash = hashlib.sha256(b"pytest-only-audit-key").hexdigest()

    with pytest.raises(ValueError, match="cannot be included among examination tasks") as error:
        if operation == "assign":
            cli_module.assign_tasks(students_csv, tasks_dir, key_file=explicit_key)
        else:
            cli_module.reassign_tasks(
                students_csv,
                tasks_dir,
                source_audit_path,
                key_file=explicit_key,
            )

    assert "pytest-only-audit-key" not in str(error.value)
    assert key_hash not in str(error.value)
    assert not (tasks_dir / "assigned_tasks.html").exists()
    assert not (tasks_dir / "assigned_tasks_audit.json").exists()
    assert not (tasks_dir / "assigned_tasks_audit.sig").exists()
    assert not (tasks_dir / "reassigned_tasks.html").exists()
    assert not (tasks_dir / "reassigned_tasks_audit.json").exists()
    assert not (tasks_dir / "reassigned_tasks_audit.sig").exists()


def test_explicit_key_path_alias_to_task_is_rejected(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    (tasks_dir / "path-alias").mkdir()
    actual_key_path = tasks_dir / "private.key"
    actual_key_path.write_bytes(b"synthetic-alias-key\n")
    key_path_alias = tasks_dir / "path-alias" / ".." / "private.key"

    with pytest.raises(ValueError, match="cannot be included among examination tasks"):
        cli_module.assign_tasks(students_csv, tasks_dir, key_file=key_path_alias)

    assert not (tasks_dir / "assigned_tasks.html").exists()


def test_hardlinked_selected_key_inside_task_pool_is_rejected(
    cli_module, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    external_key = tmp_path / "external.key"
    external_key.write_bytes(b"synthetic-hardlink-key\n")
    task_alias = tasks_dir / "linked-key.md"
    try:
        os.link(external_key, task_alias)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"Hard links are unavailable: {error}")

    with pytest.raises(ValueError, match="cannot be included among examination tasks"):
        cli_module.assign_tasks(students_csv, tasks_dir, key_file=external_key)

    assert not (tasks_dir / "assigned_tasks.html").exists()


def test_relative_xdg_config_home_falls_back_to_home(
    cli_module, monkeypatch, tmp_path
):
    home = tmp_path / "synthetic-home"
    home_key = home / ".config" / "task-assigninator" / "audit.key"
    home_key.parent.mkdir(parents=True)
    home_key.write_bytes(b"home-key\n")
    relative_key = tmp_path / "relative-config" / "task-assigninator" / "audit.key"
    relative_key.parent.mkdir(parents=True)
    relative_key.write_bytes(b"relative-xdg-key\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative-config")
    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")

    assert cli_module.get_audit_hmac_key() == b"home-key"


def test_explicit_relative_key_file_remains_supported(
    cli_module, monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    relative_key = tmp_path / "keys" / "audit.key"
    relative_key.parent.mkdir()
    relative_key.write_bytes(b"relative-key\n")
    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")

    assert cli_module.get_audit_hmac_key("keys/audit.key") == b"relative-key"


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits are required")
def test_existing_key_permissions_are_not_changed(cli_module, tmp_path):
    key_path = tmp_path / "existing.key"
    key_path.write_bytes(b"synthetic-existing-key")
    key_path.chmod(0o644)

    assert cli_module.get_audit_hmac_key(key_path) == b"synthetic-existing-key"
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o644


@pytest.mark.parametrize("operation", ["assign", "reassign", "verify"])
def test_operation_resolves_selected_audit_key_once(
    cli_module, monkeypatch, tmp_path, operation
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    if operation == "reassign":
        _, source_audit_path, _, _ = cli_module.assign_tasks(
            students_csv, tasks_dir, output_dir=tmp_path / "original"
        )
        source_csv = tmp_path / "reexam.csv"
        source_csv.write_bytes(students_csv.read_bytes())
        students_csv = source_csv
    elif operation == "verify":
        _, audit_path, _, _ = cli_module.assign_tasks(
            students_csv, tasks_dir, output_dir=tmp_path / "original"
        )

    original_resolver = cli_module._resolve_audit_key
    resolved_sources = []

    def count_resolution(key_file=None):
        result = original_resolver(key_file)
        resolved_sources.append(key_file)
        return result

    monkeypatch.setattr(cli_module, "_resolve_audit_key", count_resolution)
    selected_key = tmp_path / "explicit.key"
    selected_key.write_bytes(b"pytest-only-audit-key\n")
    if operation == "assign":
        cli_module.assign_tasks(
            students_csv, tasks_dir, output_dir=tmp_path / "assigned", key_file=selected_key
        )
    elif operation == "reassign":
        cli_module.reassign_tasks(
            students_csv,
            tasks_dir,
            source_audit_path,
            output_dir=tmp_path / "reassigned",
            key_file=selected_key,
        )
    else:
        assert cli_module.verify_audit_file(audit_path, key_file=selected_key)[0]

    assert resolved_sources == [selected_key]


def test_artifact_hashing_streams_task_and_html_files(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir, _, html_path, audit_path, _ = make_assignment(
        cli_module, tmp_path
    )
    original_sha256_file = cli_module.sha256_file
    hashed_paths = []

    def record_streamed_hash(path):
        hashed_paths.append(path.resolve())
        return original_sha256_file(path)

    monkeypatch.setattr(cli_module, "sha256_file", record_streamed_hash)
    is_valid, _ = cli_module.verify_audit_file(
        audit_path, students_path=students_csv, tasks_dir=tasks_dir, html_path=html_path
    )

    assert is_valid is True
    assert html_path.resolve() in hashed_paths
    assert all((tasks_dir / name).resolve() in hashed_paths for name in ("one.md", "two.md", "three.md"))
    assert original_sha256_file(html_path) == hashlib.sha256(html_path.read_bytes()).hexdigest()
    assert all(
        original_sha256_file(tasks_dir / name)
        == hashlib.sha256((tasks_dir / name).read_bytes()).hexdigest()
        for name in ("one.md", "two.md", "three.md")
    )


def test_default_key_path_uses_home_when_xdg_config_home_is_empty(
    cli_module, monkeypatch, tmp_path
):
    home = tmp_path / "synthetic-home"
    default_key = home / ".config" / "task-assigninator" / "audit.key"
    default_key.parent.mkdir(parents=True)
    default_key.write_bytes(b"home-key\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", "")
    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")

    assert cli_module.get_audit_hmac_key() == b"home-key"


def test_init_key_creates_private_hex_key_and_private_directories(
    cli_module, monkeypatch, tmp_path
):
    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "configuration"))
    monkeypatch.setattr(cli_module.secrets, "token_bytes", lambda count: b"\x01" * count)
    previous_umask = os.umask(0)
    try:
        key_path = cli_module.create_audit_key_file()
    finally:
        os.umask(previous_umask)

    assert key_path == tmp_path / "configuration/task-assigninator/audit.key"
    assert key_path.read_text(encoding="utf-8") == "01" * 32 + "\n"
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    assert stat.S_IMODE(key_path.parent.stat().st_mode) == 0o700
    assert cli_module.get_audit_hmac_key(key_path) == ("01" * 32).encode("ascii")


def test_init_key_never_overwrites_existing_key_or_symlink(cli_module, tmp_path):
    existing = tmp_path / "existing.key"
    existing.write_bytes(b"keep-this-key\n")
    with pytest.raises((OSError, ValueError)):
        cli_module.create_audit_key_file(existing)
    assert existing.read_bytes() == b"keep-this-key\n"

    link = tmp_path / "linked.key"
    link.symlink_to(existing)
    with pytest.raises((OSError, ValueError)):
        cli_module.create_audit_key_file(link)
    assert existing.read_bytes() == b"keep-this-key\n"


def test_init_key_rejects_a_collision_created_at_exclusive_open(
    cli_module, monkeypatch, tmp_path
):
    key_path = tmp_path / "race.key"
    original_open = os.open

    def create_collision(path, flags, *args, **kwargs):
        if os.fspath(path) == os.fspath(key_path) and not key_path.exists():
            key_path.write_bytes(b"concurrent-key\n")
        return original_open(path, flags, *args, **kwargs)

    monkeypatch.setattr(cli_module.os, "open", create_collision)
    with pytest.raises(FileExistsError):
        cli_module.create_audit_key_file(key_path)
    assert key_path.read_bytes() == b"concurrent-key\n"


def test_assignment_resolves_key_once_even_if_environment_changes_during_operation(
    cli_module, monkeypatch, tmp_path
):
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "initial-key")
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    original_writer = cli_module.write_assignments_html

    def write_then_change_key(*args, **kwargs):
        result = original_writer(*args, **kwargs)
        monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "changed-key")
        return result

    monkeypatch.setattr(cli_module, "write_assignments_html", write_then_change_key)
    _, audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)

    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "initial-key")
    assert cli_module.verify_audit_file(audit_path)[0] is True
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "changed-key")
    assert cli_module.verify_audit_file(audit_path)[0] is False


def test_explicit_artifact_verification_reports_all_checked_artifacts(
    cli_module, tmp_path
):
    students_csv, tasks_dir, _, html_path, audit_path, _ = make_assignment(
        cli_module, tmp_path
    )
    is_valid, message = cli_module.verify_audit_file(
        audit_path,
        students_path=students_csv,
        tasks_dir=tasks_dir,
        html_path=html_path,
    )
    assert is_valid is True
    assert "CSV" in message and "tasks" in message and "HTML" in message
    assert "integrity verified" in message


@pytest.mark.parametrize("artifact", ["students", "task", "html"])
def test_explicit_artifact_verification_detects_modified_files(
    cli_module, tmp_path, artifact
):
    students_csv, tasks_dir, _, html_path, audit_path, _ = make_assignment(
        cli_module, tmp_path
    )
    target = {"students": students_csv, "task": tasks_dir / "one.md", "html": html_path}[artifact]
    target.write_bytes(target.read_bytes() + b"modified\n")
    options = {
        "students_path": students_csv,
        "tasks_dir": tasks_dir,
        "html_path": html_path,
    }
    is_valid, message = cli_module.verify_audit_file(audit_path, **options)
    assert is_valid is False
    assert "mismatch" in message.lower()


@pytest.mark.parametrize("change", ["missing", "unexpected"])
def test_task_artifact_verification_detects_missing_and_unexpected_files(
    cli_module, tmp_path, change
):
    _, tasks_dir, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    if change == "missing":
        (tasks_dir / "one.md").unlink()
    else:
        (tasks_dir / "unexpected.md").write_text("Synthetic extra task\n", encoding="utf-8")
    is_valid, message = cli_module.verify_audit_file(audit_path, tasks_dir=tasks_dir)
    assert is_valid is False
    assert change in message.lower()


def test_task_artifact_verification_reports_an_empty_directory_as_integrity_mismatch(
    cli_module, tmp_path
):
    _, tasks_dir, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    for task_path in tasks_dir.iterdir():
        task_path.unlink()
    is_valid, message = cli_module.verify_audit_file(audit_path, tasks_dir=tasks_dir)
    assert is_valid is False
    assert "missing task files" in message.lower()


def test_artifact_verification_authenticates_before_using_audit_metadata(
    cli_module, tmp_path
):
    students_csv, _, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    audit["input"]["csv_sha256"] = "0" * 64
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    is_valid, message = cli_module.verify_audit_file(audit_path, students_path=students_csv)
    assert is_valid is False
    assert message == "Audit JSON signature mismatch"


def test_malformed_signed_task_filename_reference_is_rejected(cli_module, tmp_path):
    _, tasks_dir, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    audit["input"]["task_files_sha256"]["../outside.md"] = "0" * 64
    audit["audit_hmac_sha256"] = cli_module.sign_audit_payload(
        audit, b"pytest-only-audit-key"
    )
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    audit_path.with_suffix(".sig").write_text(
        audit["audit_hmac_sha256"] + "\n", encoding="utf-8"
    )
    is_valid, message = cli_module.verify_audit_file(audit_path, tasks_dir=tasks_dir)
    assert is_valid is False
    assert "unsafe task filename" in message.lower()


def test_missing_required_artifact_hash_field_is_reported(cli_module, tmp_path):
    students_csv, _, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    del audit["input"]["csv_sha256"]
    audit["audit_hmac_sha256"] = cli_module.sign_audit_payload(
        audit, b"pytest-only-audit-key"
    )
    audit_path.write_text(json.dumps(audit), encoding="utf-8")
    audit_path.with_suffix(".sig").write_text(
        audit["audit_hmac_sha256"] + "\n", encoding="utf-8"
    )
    is_valid, message = cli_module.verify_audit_file(audit_path, students_path=students_csv)
    assert is_valid is False
    assert "missing required audit field" in message.lower()


def test_source_audit_hash_is_checked_when_explicitly_supplied(cli_module, tmp_path):
    students_csv, tasks_dir, _, _, source_audit_path, _ = make_assignment(
        cli_module, tmp_path
    )
    reexam_csv = tmp_path / "reexam.csv"
    reexam_csv.write_bytes(students_csv.read_bytes())
    _, reassigned_audit_path, _, _ = cli_module.reassign_tasks(
        reexam_csv, tasks_dir, source_audit_path, output_dir=tmp_path / "reexam-results"
    )
    source_audit_path.write_bytes(source_audit_path.read_bytes() + b"\n")
    is_valid, message = cli_module.verify_audit_file(
        reassigned_audit_path, source_audit_path=source_audit_path
    )
    assert is_valid is False
    assert "source audit artifact hash mismatch" in message.lower()


def test_reassignment_resolves_one_key_and_one_source_audit_snapshot(
    cli_module, monkeypatch, tmp_path
):
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "operation-key")
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    _, source_audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)
    source_audit_bytes = source_audit_path.read_bytes()
    reexam_csv = tmp_path / "reexam.csv"
    reexam_csv.write_bytes(students_csv.read_bytes())
    original_generate = cli_module.generate_reassignments

    def generate_then_mutate_inputs(*args, **kwargs):
        assignments = original_generate(*args, **kwargs)
        monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "changed-key")
        source_audit_path.write_bytes(source_audit_bytes + b"\nchanged after read")
        return assignments

    monkeypatch.setattr(cli_module, "generate_reassignments", generate_then_mutate_inputs)
    _, reassigned_audit_path, _, _ = cli_module.reassign_tasks(
        reexam_csv, tasks_dir, source_audit_path, output_dir=tmp_path / "reassigned"
    )
    reassigned_audit = json.loads(reassigned_audit_path.read_text(encoding="utf-8-sig"))
    assert reassigned_audit["source_assignment"]["audit_file_sha256"] == hashlib.sha256(
        source_audit_bytes
    ).hexdigest()

    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "operation-key")
    assert cli_module.verify_audit_file(reassigned_audit_path)[0] is True


def test_audit_hashes_match_the_csv_snapshot_used_for_assignment(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    original_bytes = students_csv.read_bytes()
    original_generator = cli_module.generate_assignments

    def generate_then_mutate_csv(*args, **kwargs):
        result = original_generator(*args, **kwargs)
        students_csv.write_bytes(b"student_number;name\n999;Changed Later\n")
        return result

    monkeypatch.setattr(cli_module, "generate_assignments", generate_then_mutate_csv)
    _, audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    assert audit["input"]["csv_sha256"] == hashlib.sha256(original_bytes).hexdigest()
    assert audit["assignments"][0]["student_name"] == "Synthetic One"


def test_reassignment_audit_hashes_the_csv_snapshot_used_for_processing(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    _, source_audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)
    reexam_csv = tmp_path / "reexam.csv"
    reexam_csv.write_bytes(students_csv.read_bytes())
    original_bytes = reexam_csv.read_bytes()
    original_generator = cli_module.generate_reassignments

    def generate_then_mutate_csv(*args, **kwargs):
        result = original_generator(*args, **kwargs)
        reexam_csv.write_bytes(b"student_number;name\n999;Changed Later\n")
        return result

    monkeypatch.setattr(cli_module, "generate_reassignments", generate_then_mutate_csv)
    _, reassigned_audit_path, _, _ = cli_module.reassign_tasks(
        reexam_csv, tasks_dir, source_audit_path, output_dir=tmp_path / "reassigned"
    )
    audit = json.loads(reassigned_audit_path.read_text(encoding="utf-8-sig"))
    assert audit["input"]["csv_sha256"] == hashlib.sha256(original_bytes).hexdigest()
    assert audit["assignments"][0]["student_name"] == "Synthetic One"


def test_task_mutation_before_publication_aborts_without_outputs(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    original_writer = cli_module.write_assignments_html

    def write_then_mutate_task(*args, **kwargs):
        result = original_writer(*args, **kwargs)
        (tasks_dir / "one.md").write_bytes(b"Changed during assignment\n")
        return result

    monkeypatch.setattr(cli_module, "write_assignments_html", write_then_mutate_task)
    with pytest.raises(ValueError, match="Task files changed during assignment"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir=output_dir)
    assert not list(output_dir.glob("assigned_tasks*"))
    assert not list(output_dir.glob(".task-assigninator-*"))


@pytest.mark.parametrize("operation", ["assign", "reassign"])
@pytest.mark.parametrize("student_number", ["", "   "])
def test_assignment_modes_reject_missing_student_identifiers_before_outputs(
    cli_module, tmp_path, operation, student_number
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    invalid_csv = tmp_path / f"{operation}.csv"
    invalid_csv.write_text(
        f"student_number;name\n{student_number};Synthetic Student\n", encoding="utf-8"
    )
    source_audit = None
    if operation == "reassign":
        _, source_audit, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)
    output_dir = tmp_path / f"{operation}-results"
    with pytest.raises(ValueError, match="Student number cannot be empty"):
        if operation == "assign":
            cli_module.assign_tasks(invalid_csv, tasks_dir, output_dir=output_dir)
        else:
            cli_module.reassign_tasks(
                invalid_csv, tasks_dir, source_audit, output_dir=output_dir
            )
    assert not output_dir.exists()


@pytest.mark.parametrize("operation", ["assign", "reassign"])
def test_new_confidential_artifacts_are_owner_only_under_permissive_umask(
    cli_module, tmp_path, operation
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    source_audit = None
    if operation == "reassign":
        _, source_audit, _, _ = cli_module.assign_tasks(
            students_csv, tasks_dir, output_dir=tmp_path / "source-results"
        )
    output_dir = tmp_path / f"{operation}-results"
    previous_umask = os.umask(0)
    try:
        if operation == "assign":
            outputs = cli_module.assign_tasks(students_csv, tasks_dir, output_dir=output_dir)[:3]
        else:
            reexam_csv = tmp_path / "reexam.csv"
            reexam_csv.write_bytes(students_csv.read_bytes())
            outputs = cli_module.reassign_tasks(
                reexam_csv, tasks_dir, source_audit, output_dir=output_dir
            )[:3]
    finally:
        os.umask(previous_umask)
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in outputs)


def test_cli_init_key_never_displays_key_material(cli_module, capsys, tmp_path):
    from task_assigninator import cli

    key_path = tmp_path / "created.key"
    exit_code = cli.main(["init-key", "--key-file", str(key_path)])
    captured = capsys.readouterr()

    assert exit_code == 0
    assert str(key_path) in captured.out
    assert key_path.read_text(encoding="utf-8").strip() not in captured.out
    assert captured.err == ""
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600


def test_cli_key_file_supports_assignment_reassignment_and_artifact_verification(
    cli_module, capsys, monkeypatch, tmp_path
):
    from task_assigninator import cli

    key_path = tmp_path / "audit.key"
    key_path.write_text("explicit-test-key\n", encoding="utf-8")
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "ignored-environment-key")
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    ordinary_output = tmp_path / "ordinary-results"
    assigned = cli.main(
        [
            "assign",
            "--students",
            str(students_csv),
            "--assignments",
            str(tasks_dir),
            "--output",
            str(ordinary_output),
            "--key-file",
            str(key_path),
        ]
    )
    assert assigned == 0
    capsys.readouterr()

    audit_path = ordinary_output / "assigned_tasks_audit.json"
    html_path = ordinary_output / "assigned_tasks.html"
    verified = cli.main(
        [
            "verify",
            str(audit_path),
            "--key-file",
            str(key_path),
            "--students",
            str(students_csv),
            "--assignments",
            str(tasks_dir),
            "--html",
            str(html_path),
        ]
    )
    verification_output = capsys.readouterr()
    assert verified == 0
    assert "artifact integrity verified for: CSV, tasks, HTML" in verification_output.out
    assert "not checked: source audit" in verification_output.out
    assert verification_output.err == ""

    reexam_csv = tmp_path / "reexam.csv"
    reexam_csv.write_bytes(students_csv.read_bytes())
    reassign_code = cli.main(
        [
            "reassign",
            "--students",
            str(reexam_csv),
            "--assignments",
            str(tasks_dir),
            "--audit",
            str(audit_path),
            "--output",
            str(tmp_path / "reexam-results"),
            "--key-file",
            str(key_path),
        ]
    )
    assert reassign_code == 0
    assert capsys.readouterr().err == ""


def test_cli_artifact_mismatch_exits_two_and_missing_file_exits_one(
    cli_module, capsys, tmp_path
):
    from task_assigninator import cli

    students_csv, _, _, html_path, audit_path, _ = make_assignment(cli_module, tmp_path)
    html_path.write_bytes(html_path.read_bytes() + b"modified")
    mismatch_code = cli.main(
        ["verify", str(audit_path), "--html", str(html_path)]
    )
    mismatch_output = capsys.readouterr()
    assert mismatch_code == 2
    assert "HTML artifact hash mismatch" in mismatch_output.err
    assert mismatch_output.out == ""

    missing_code = cli.main(
        ["verify", str(audit_path), "--students", str(tmp_path / "missing.csv")]
    )
    missing_output = capsys.readouterr()
    assert missing_code == 1
    assert missing_output.out == ""
    assert "No such file" in missing_output.err or "not found" in missing_output.err


def test_cli_explicit_missing_key_is_operational_error_without_fallback(
    cli_module, capsys, monkeypatch, tmp_path
):
    from task_assigninator import cli

    _, _, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    missing_key = tmp_path / "missing.key"
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "otherwise-valid-environment-key")
    exit_code = cli.main(["verify", str(audit_path), "--key-file", str(missing_key)])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "missing.key" in captured.err


def test_cli_missing_student_identifier_is_operational_and_preserves_outputs(
    cli_module, capsys, tmp_path
):
    from task_assigninator import cli

    _, tasks_dir = write_inputs(tmp_path / "inputs")
    invalid_csv = tmp_path / "invalid.csv"
    invalid_csv.write_text("student_number;name\n   ;Synthetic Student\n", encoding="utf-8")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    existing = output_dir / "assigned_tasks.html"
    existing.write_bytes(b"original confidential output")

    exit_code = cli.main(
        [
            "assign",
            "--students",
            str(invalid_csv),
            "--assignments",
            str(tasks_dir),
            "--output",
            str(output_dir),
            "--force",
        ]
    )
    captured = capsys.readouterr()
    assert exit_code == 1
    assert captured.out == ""
    assert "Student number cannot be empty" in captured.err
    assert existing.read_bytes() == b"original confidential output"


def test_cli_signature_only_verification_disclaims_artifact_integrity(
    cli_module, capsys, tmp_path
):
    from task_assigninator import cli

    _, _, _, _, audit_path, _ = make_assignment(cli_module, tmp_path)
    exit_code = cli.main(["verify", str(audit_path)])
    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Audit signature verified" in captured.out
    assert "artifact integrity not checked" in captured.out


def test_assignment_rejects_normalized_student_csv_task_alias_and_preserves_outputs(
    cli_module, tmp_path
):
    _, tasks_dir = write_inputs(tmp_path / "inputs")
    student_task = tasks_dir / "students.csv"
    student_task.write_bytes(b"student_number;name\n201;Synthetic Student\n")
    alias_directory = tasks_dir / "alias"
    alias_directory.mkdir()
    student_path_alias = alias_directory / ".." / "students.csv"

    output_dir = tmp_path / "existing-results"
    output_dir.mkdir()
    existing_outputs = {
        "assigned_tasks.html": b"original html",
        "assigned_tasks_audit.json": b"original audit",
        "assigned_tasks_audit.sig": b"original signature",
    }
    for filename, contents in existing_outputs.items():
        (output_dir / filename).write_bytes(contents)

    with pytest.raises(ValueError, match="student CSV.*examination tasks"):
        cli_module.assign_tasks(
            student_path_alias,
            tasks_dir,
            output_dir=output_dir,
            force=True,
        )

    assert {
        filename: (output_dir / filename).read_bytes()
        for filename in existing_outputs
    } == existing_outputs
    assert student_task.read_bytes() == b"student_number;name\n201;Synthetic Student\n"


def test_assignment_rejects_hardlinked_student_csv_task_alias(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    task_alias = tasks_dir / "student-data.bin"
    try:
        os.link(students_csv, task_alias)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"Hard links are unavailable: {error}")

    with pytest.raises(ValueError, match="student CSV.*examination tasks"):
        cli_module.assign_tasks(students_csv, tasks_dir)

    assert not (tasks_dir / "assigned_tasks.html").exists()
    assert students_csv.read_bytes() == task_alias.read_bytes()


def test_reassignment_rejects_source_audit_symlink_in_task_pool_and_preserves_outputs(
    cli_module, tmp_path
):
    (tmp_path / "assignment").mkdir()
    students_csv, tasks_dir, _, _, source_audit_path, _ = make_assignment(
        cli_module, tmp_path / "assignment"
    )
    task_audit_alias = tasks_dir / "source-audit-copy.json"
    task_audit_alias.symlink_to(source_audit_path)
    output_dir = tmp_path / "reassignment-results"
    output_dir.mkdir()
    existing_outputs = {
        "reassigned_tasks.html": b"original reassignment html",
        "reassigned_tasks_audit.json": b"original reassignment audit",
        "reassigned_tasks_audit.sig": b"original reassignment signature",
    }
    for filename, contents in existing_outputs.items():
        (output_dir / filename).write_bytes(contents)

    with pytest.raises(ValueError, match="source audit.*examination tasks"):
        cli_module.reassign_tasks(
            students_csv,
            tasks_dir,
            source_audit_path,
            output_dir=output_dir,
            force=True,
        )

    assert {
        filename: (output_dir / filename).read_bytes()
        for filename in existing_outputs
    } == existing_outputs
    assert task_audit_alias.is_symlink()
    assert source_audit_path.is_file()


def test_reassignment_rejects_hardlinked_source_audit_signature_task_alias(
    cli_module, tmp_path
):
    (tmp_path / "assignment").mkdir()
    students_csv, tasks_dir, _, _, source_audit_path, source_signature_path = (
        make_assignment(cli_module, tmp_path / "assignment")
    )
    task_signature_alias = tasks_dir / "source-signature-copy.bin"
    try:
        os.link(source_signature_path, task_signature_alias)
    except (NotImplementedError, OSError) as error:
        pytest.skip(f"Hard links are unavailable: {error}")

    output_dir = tmp_path / "reassignment-results"
    with pytest.raises(ValueError, match="source audit signature.*examination tasks"):
        cli_module.reassign_tasks(
            students_csv,
            tasks_dir,
            source_audit_path,
            output_dir=output_dir,
        )

    assert not output_dir.exists()
    assert source_signature_path.read_bytes() == task_signature_alias.read_bytes()
