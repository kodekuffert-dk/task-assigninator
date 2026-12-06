import hashlib
import json
import os
import stat
from pathlib import Path

import pytest


OUTPUTS = {
    "assign": (
        "assigned_tasks.html",
        "assigned_tasks_audit.json",
        "assigned_tasks_audit.sig",
    ),
    "reassign": (
        "reassigned_tasks.html",
        "reassigned_tasks_audit.json",
        "reassigned_tasks_audit.sig",
    ),
}


def write_inputs(directory):
    directory.mkdir()
    students_csv = directory / "students.csv"
    students_csv.write_text(
        "student_number;name\n101;Synthetic One\n102;Synthetic Two\n",
        encoding="utf-8",
    )
    tasks_dir = directory / "tasks"
    tasks_dir.mkdir()
    for task_name in ("one.md", "two.md", "three.md"):
        (tasks_dir / task_name).write_text(f"Synthetic {task_name}\n", encoding="utf-8")
    return students_csv, tasks_dir


def paths_for(directory, operation):
    return tuple(directory / name for name in OUTPUTS[operation])


def sha256_files(paths):
    return {
        path: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in paths
    }


def assign_source_audit(cli_module, students_csv, tasks_dir, directory):
    output_dir = directory / "original results"
    _, audit_path, _, _ = cli_module.assign_tasks(
        students_csv, tasks_dir, output_dir=output_dir
    )
    return audit_path


def assert_no_staging_directories(output_dir):
    assert not list(output_dir.glob(".task-assigninator-*"))


@pytest.mark.parametrize("absolute", [False, True])
def test_assignment_supports_relative_and_absolute_unicode_output_directories(
    cli_module, monkeypatch, tmp_path, absolute
):
    students_csv, tasks_dir = write_inputs(tmp_path / "input set")
    relative_output = Path("résultats ordinaires")
    output_dir = tmp_path / relative_output if absolute else relative_output
    monkeypatch.chdir(tmp_path)

    html_path, audit_path, signature_path, counts = cli_module.assign_tasks(
        students_csv, tasks_dir, output_dir=output_dir
    )

    expected_dir = output_dir.resolve()
    assert (html_path, audit_path, signature_path) == paths_for(expected_dir, "assign")
    assert all(path.is_file() for path in (html_path, audit_path, signature_path))
    assert counts
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    assert audit["input"]["tasks_folder"] == tasks_dir.name
    assert audit["output"]["assigned_tasks_html_file"] == html_path.name
    assert audit["output"]["assigned_tasks_html_sha256"] == cli_module.sha256_file(html_path)
    assert cli_module.verify_audit_file(audit_path) == (True, "Audit signature verified")


def test_assignment_uses_existing_empty_output_directory(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "empty output"
    output_dir.mkdir()

    result = cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert result[:3] == paths_for(output_dir, "assign")
    assert all(path.is_file() for path in paths_for(output_dir, "assign"))


def test_assignment_creates_missing_output_directory(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "new" / "nested" / "results"

    cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert output_dir.is_dir()
    assert all(path.is_file() for path in paths_for(output_dir, "assign"))


def test_existing_task_directory_remains_the_default_output_location(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")

    result = cli_module.assign_tasks(students_csv, tasks_dir)

    assert result[:3] == paths_for(tasks_dir.resolve(), "assign")
    assert set(cli_module.load_task_filenames(tasks_dir)) == {
        "one.md",
        "two.md",
        "three.md",
    }


def test_non_directory_output_path_is_rejected(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_path = tmp_path / "not a directory"
    output_path.write_text("synthetic sentinel\n", encoding="utf-8")

    with pytest.raises(ValueError, match="Output path is not a directory"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_path)

    assert output_path.read_text(encoding="utf-8") == "synthetic sentinel\n"


def test_reassignment_writes_to_separate_directory_and_verifies(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    source_audit = assign_source_audit(cli_module, students_csv, tasks_dir, tmp_path)
    output_dir = tmp_path / "resit results"

    result = cli_module.reassign_tasks(
        students_csv, tasks_dir, source_audit, output_dir=output_dir
    )

    assert result[:3] == paths_for(output_dir, "reassign")
    assert all(path.is_file() for path in paths_for(output_dir, "reassign"))
    audit = json.loads(result[1].read_text(encoding="utf-8-sig"))
    assert audit["input"]["tasks_folder"] == tasks_dir.name
    assert audit["output"]["assigned_tasks_html_file"] == result[0].name
    assert audit["output"]["assigned_tasks_html_sha256"] == cli_module.sha256_file(result[0])
    assert audit["source_assignment"]["audit_file"] == source_audit.name
    assert cli_module.verify_audit_file(result[1]) == (True, "Audit signature verified")


@pytest.mark.parametrize(
    "existing_names",
    [
        OUTPUTS["assign"],
        (OUTPUTS["assign"][0],),
        (OUTPUTS["assign"][1],),
        (OUTPUTS["assign"][2],),
        (OUTPUTS["assign"][0], OUTPUTS["assign"][2]),
    ],
)
def test_existing_output_files_are_rejected_without_force(
    cli_module, tmp_path, existing_names
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    for name in existing_names:
        path = output_dir / name
        path.write_bytes(f"sentinel:{name}".encode("utf-8"))
    original_hashes = sha256_files(output_dir / name for name in existing_names)

    with pytest.raises(ValueError, match="Output artifact already exists"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert sha256_files(original_hashes) == original_hashes
    assert_no_staging_directories(output_dir)


def test_force_replaces_only_intended_outputs_and_preserves_unrelated_files(
    cli_module, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    for path in paths_for(output_dir, "assign"):
        path.write_text(f"old {path.name}\n", encoding="utf-8")
    unrelated = output_dir / "keep.txt"
    unrelated.write_text("unrelated synthetic file\n", encoding="utf-8")

    result = cli_module.assign_tasks(students_csv, tasks_dir, output_dir, force=True)

    assert result[:3] == paths_for(output_dir, "assign")
    assert all(path.is_file() for path in paths_for(output_dir, "assign"))
    assert unrelated.read_text(encoding="utf-8") == "unrelated synthetic file\n"
    assert cli_module.verify_audit_file(result[1]) == (True, "Audit signature verified")


@pytest.mark.parametrize("target_kind", ["symlink", "directory"])
def test_unsafe_output_target_collisions_are_rejected(cli_module, tmp_path, target_kind):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    target = output_dir / OUTPUTS["assign"][0]
    protected = tmp_path / "protected.html"
    if target_kind == "symlink":
        protected.write_text("do not replace\n", encoding="utf-8")
        target.symlink_to(protected)
        error = "Unsafe output target"
    else:
        target.mkdir()
        error = "Unsafe output target"

    with pytest.raises(ValueError, match=error):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir, force=True)

    if target_kind == "symlink":
        assert target.is_symlink()
        assert protected.read_text(encoding="utf-8") == "do not replace\n"
    else:
        assert target.is_dir()


def test_assignment_rejects_output_collision_with_input_csv(cli_module, tmp_path):
    root = tmp_path / "inputs"
    root.mkdir()
    students_csv = root / OUTPUTS["assign"][0]
    students_csv.write_text("student_number;name\n101;Synthetic One\n", encoding="utf-8")
    tasks_dir = root / "tasks"
    tasks_dir.mkdir()
    (tasks_dir / "one.md").write_text("Synthetic task\n", encoding="utf-8")
    original = students_csv.read_bytes()

    with pytest.raises(ValueError, match="Output path collides with an input file"):
        cli_module.assign_tasks(students_csv, tasks_dir, root, force=True)

    assert students_csv.read_bytes() == original


def test_assignment_rejects_symlink_collision_with_examination_task(
    cli_module, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    task_path = tasks_dir / "one.md"
    original_task = task_path.read_bytes()
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    colliding_target = output_dir / OUTPUTS["assign"][0]
    colliding_target.symlink_to(task_path)

    with pytest.raises(ValueError, match="Unsafe output target"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir, force=True)

    assert colliding_target.is_symlink()
    assert task_path.read_bytes() == original_task


def test_reassignment_rejects_output_collision_with_source_audit(cli_module, tmp_path):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    source_audit = assign_source_audit(cli_module, students_csv, tasks_dir, tmp_path)
    output_dir = tmp_path / "collision"
    output_dir.mkdir()
    colliding_source = output_dir / OUTPUTS["reassign"][1]
    colliding_source.write_bytes(source_audit.read_bytes())
    original = colliding_source.read_bytes()

    with pytest.raises(ValueError, match="Output path collides with an input file"):
        cli_module.reassign_tasks(
            students_csv, tasks_dir, colliding_source, output_dir, force=True
        )

    assert colliding_source.read_bytes() == original


@pytest.mark.parametrize("failure_point", ["html", "audit", "signature"])
def test_generation_failures_preserve_forced_outputs_and_clean_staging(
    cli_module, monkeypatch, tmp_path, failure_point
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    original_paths = paths_for(output_dir, "assign")
    original_modes = {}
    for index, path in enumerate(original_paths):
        path.write_bytes(f"old:{path.name}".encode("utf-8"))
        path.chmod((0o640, 0o604, 0o600)[index])
        original_modes[path] = stat.S_IMODE(path.stat().st_mode)
    original_hashes = sha256_files(original_paths)

    target_name = {
        "html": "write_assignments_html",
        "audit": "write_audit_log",
        "signature": "sign_audit_payload",
    }[failure_point]

    def fail_generation(*args, **kwargs):
        raise OSError(f"synthetic {failure_point} failure")

    monkeypatch.setattr(cli_module, target_name, fail_generation)
    with pytest.raises(OSError, match=f"synthetic {failure_point} failure"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir, force=True)

    assert sha256_files(original_hashes) == original_hashes
    assert {
        path: stat.S_IMODE(path.stat().st_mode) for path in original_paths
    } == original_modes
    assert_no_staging_directories(output_dir)


@pytest.mark.parametrize("failure_index", [2, 3])
def test_forced_publication_failure_restores_all_previous_results(
    cli_module, monkeypatch, tmp_path, failure_index
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    original_paths = paths_for(output_dir, "assign")
    original_modes = {}
    for index, path in enumerate(original_paths):
        path.write_bytes(f"old:{path.name}".encode("utf-8"))
        path.chmod((0o640, 0o604, 0o600)[index])
        original_modes[path] = stat.S_IMODE(path.stat().st_mode)
    original_hashes = sha256_files(original_paths)

    original_replace = os.replace
    publication_calls = 0

    def fail_publication_once(source, destination):
        nonlocal publication_calls
        publication_calls += 1
        if publication_calls == failure_index:
            raise OSError("synthetic publication failure")
        return original_replace(source, destination)

    monkeypatch.setattr(cli_module.os, "replace", fail_publication_once)
    with pytest.raises(OSError, match="Could not publish output artifacts"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir, force=True)

    assert sha256_files(original_hashes) == original_hashes
    assert {
        path: stat.S_IMODE(path.stat().st_mode) for path in original_paths
    } == original_modes
    assert_no_staging_directories(output_dir)


def test_incomplete_forced_rollback_preserves_recovery_material(
    cli_module, monkeypatch, tmp_path, capsys
):
    from assignment_inator import cli

    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    output_paths = paths_for(output_dir, "assign")
    for path in output_paths:
        path.write_bytes(f"original:{path.name}".encode("utf-8"))
    original_hashes = sha256_files(output_paths)

    original_replace = os.replace
    replace_calls = 0

    def fail_publication_and_rollback(source, destination):
        nonlocal replace_calls
        replace_calls += 1
        if replace_calls == 2:
            raise OSError("synthetic second-artifact publication failure")
        if replace_calls == 3:
            raise OSError("synthetic first-artifact restoration failure")
        return original_replace(source, destination)

    monkeypatch.setattr(cli_module.os, "replace", fail_publication_and_rollback)
    exit_code = cli.main(
        [
            "assign",
            "--students",
            str(students_csv),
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
    assert "rollback incomplete" in captured.err
    assert "Recovery directory: " in captured.err
    recovery_directory = Path(
        captured.err.split("Recovery directory: ", maxsplit=1)[1].strip()
    )
    assert recovery_directory.is_absolute()
    assert recovery_directory.is_dir()
    assert list(output_dir.glob(".task-assigninator-*")) == [recovery_directory]
    assert stat.S_IMODE(recovery_directory.stat().st_mode) == 0o700
    assert str(output_paths[0]) in captured.err

    html_backup = recovery_directory / f".backup-{output_paths[0].name}"
    assert html_backup.is_file()
    assert hashlib.sha256(html_backup.read_bytes()).hexdigest() == original_hashes[
        output_paths[0]
    ]
    assert sha256_files(output_paths[1:]) == {
        path: original_hashes[path] for path in output_paths[1:]
    }
    assert (recovery_directory / output_paths[1].name).is_file()
    assert (recovery_directory / output_paths[2].name).is_file()
    assert "Assigned tasks to students:" not in captured.out


@pytest.mark.parametrize("failure_index", [2, 3])
def test_nonforce_publication_failure_rolls_back_new_files(
    cli_module, monkeypatch, tmp_path, failure_index
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    original_link = os.link
    publication_calls = 0

    def fail_publication_once(source, destination, *args, **kwargs):
        nonlocal publication_calls
        publication_calls += 1
        if publication_calls == failure_index:
            raise OSError("synthetic publication failure")
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(cli_module.os, "link", fail_publication_once)
    with pytest.raises(OSError, match="Could not publish output artifacts"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert not any(path.exists() for path in paths_for(output_dir, "assign"))
    assert_no_staging_directories(output_dir)


def test_nonforce_destination_collision_after_preflight_is_not_overwritten(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    original_write_audit = cli_module.write_audit_log
    collision = output_dir / OUTPUTS["assign"][1]
    sentinel = b"created after initial validation"

    def create_late_collision(*args, **kwargs):
        result = original_write_audit(*args, **kwargs)
        collision.write_bytes(sentinel)
        return result

    monkeypatch.setattr(cli_module, "write_audit_log", create_late_collision)
    with pytest.raises(ValueError, match="Output artifact already exists"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert collision.read_bytes() == sentinel
    assert not (output_dir / OUTPUTS["assign"][0]).exists()
    assert_no_staging_directories(output_dir)


def test_nonforce_atomic_publication_does_not_replace_late_collision(
    cli_module, monkeypatch, tmp_path
):
    students_csv, tasks_dir = write_inputs(tmp_path / "inputs")
    output_dir = tmp_path / "results"
    output_dir.mkdir()
    original_link = os.link
    first = True
    collision = output_dir / OUTPUTS["assign"][1]
    sentinel = b"racing process result"

    def create_collision_before_link(source, destination, *args, **kwargs):
        nonlocal first
        if first:
            first = False
            collision.write_bytes(sentinel)
        return original_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(cli_module.os, "link", create_collision_before_link)
    with pytest.raises(OSError, match="Could not publish output artifacts"):
        cli_module.assign_tasks(students_csv, tasks_dir, output_dir)

    assert collision.read_bytes() == sentinel
    assert not (output_dir / OUTPUTS["assign"][0]).exists()
    assert_no_staging_directories(output_dir)
