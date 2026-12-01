import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CLI_PATH = PROJECT_ROOT / "task-assigninator.py"
SOURCE_ROOT = PROJECT_ROOT / "src"
TEST_AUDIT_KEY = "pytest-only-audit-key"


def run_cli(tmp_path, *arguments, audit_key=TEST_AUDIT_KEY, module=False):
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    if audit_key is None:
        environment.pop("TASK_ASSIGNMENT_AUDIT_KEY", None)
    else:
        environment["TASK_ASSIGNMENT_AUDIT_KEY"] = audit_key

    command = [sys.executable]
    if module:
        environment["PYTHONPATH"] = str(SOURCE_ROOT)
        command.extend(("-S", "-m", "task_assigninator"))
    else:
        command.append(str(CLI_PATH))
    command.extend(str(argument) for argument in arguments)
    return subprocess.run(
        command,
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def write_synthetic_inputs(tmp_path):
    students_csv = tmp_path / "students.csv"
    students_csv.write_text(
        "student_number;name\n11;Synthetic One\n12;Synthetic Two\n",
        encoding="utf-8",
    )
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    for task_name in ("one.md", "two.md"):
        (tasks_dir / task_name).write_text(f"Synthetic {task_name}\n", encoding="utf-8")
    return students_csv, tasks_dir


def test_subcommand_help_succeeds_without_audit_key(tmp_path):
    expected_help = {
        "assign": ("--students", "--assignments", "--output", "--force", "--key-file"),
        "reassign": (
            "--students",
            "--assignments",
            "--audit",
            "--output",
            "--force",
            "--key-file",
        ),
        "verify": (
            "ASSIGNMENTS_OR_JSON",
            "--key-file",
            "--students",
            "--assignments",
            "--html",
            "--source-audit",
        ),
        "init-key": ("--key-file",),
    }
    for command, expected_items in expected_help.items():
        result = run_cli(tmp_path, command, "--help", audit_key=None)

        assert result.returncode == 0
        assert f"usage: task-assigninator {command}" in result.stdout
        assert all(item in result.stdout for item in expected_items)
        assert "--tasks" not in result.stdout
        assert result.stderr == ""


def test_version_succeeds_from_source_checkout_without_audit_key(tmp_path):
    result = run_cli(tmp_path, "--version", audit_key=None)

    assert result.returncode == 0
    assert result.stdout == "task-assigninator 0.1.0\n"
    assert result.stderr == ""


def test_key_file_end_to_end_cli_smoke(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    key_path = tmp_path / "smoke.key"
    key_created = run_cli(tmp_path, "init-key", "--key-file", key_path, audit_key=None)
    assert key_created.returncode == 0, key_created.stderr
    assert str(key_path) in key_created.stdout
    assert key_path.read_text(encoding="utf-8").strip() not in key_created.stdout

    ordinary_output = tmp_path / "ordinary results"
    assigned = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        ordinary_output,
        "--key-file",
        key_path,
        audit_key=None,
    )
    assert assigned.returncode == 0, assigned.stderr
    original_audit = ordinary_output / "assigned_tasks_audit.json"
    ordinary_html = ordinary_output / "assigned_tasks.html"
    assert original_audit.is_file() and ordinary_html.is_file()

    ordinary_verified = run_cli(
        tmp_path,
        "verify",
        original_audit,
        "--key-file",
        key_path,
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--html",
        ordinary_html,
        audit_key=None,
    )
    assert ordinary_verified.returncode == 0, ordinary_verified.stderr
    assert "artifact integrity verified for: CSV, tasks, HTML" in ordinary_verified.stdout

    reexam_csv = tmp_path / "reexam students.csv"
    reexam_csv.write_bytes(students_csv.read_bytes())
    reassignment_output = tmp_path / "reassignment results"
    reassigned = run_cli(
        tmp_path,
        "reassign",
        "--students",
        reexam_csv,
        "--assignments",
        tasks_dir,
        "--audit",
        original_audit,
        "--output",
        reassignment_output,
        "--key-file",
        key_path,
        audit_key=None,
    )
    assert reassigned.returncode == 0, reassigned.stderr

    reassignment_audit = reassignment_output / "reassigned_tasks_audit.json"
    reassignment_html = reassignment_output / "reassigned_tasks.html"
    reassignment_verified = run_cli(
        tmp_path,
        "verify",
        reassignment_audit,
        "--key-file",
        key_path,
        "--students",
        reexam_csv,
        "--assignments",
        tasks_dir,
        "--html",
        reassignment_html,
        "--source-audit",
        original_audit,
        audit_key=None,
    )
    assert reassignment_verified.returncode == 0, reassignment_verified.stderr
    assert "artifact integrity verified for: CSV, tasks, HTML, source audit" in reassignment_verified.stdout


def test_key_output_collision_is_operational_cli_error(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    output_dir = tmp_path / "protected results"
    output_dir.mkdir()
    key_path = output_dir / "assigned_tasks.html"
    key_bytes = b"pytest-only-audit-key\n"
    key_path.write_bytes(key_bytes)
    audit_path = output_dir / "assigned_tasks_audit.json"
    signature_path = output_dir / "assigned_tasks_audit.sig"
    audit_path.write_bytes(b"existing audit bytes")
    signature_path.write_bytes(b"existing signature bytes")

    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        output_dir,
        "--force",
        "--key-file",
        key_path,
    )

    assert result.returncode == 1
    assert "collides with an input file" in result.stderr
    assert "pytest-only-audit-key" not in result.stderr
    assert result.stdout == ""
    assert key_path.read_bytes() == key_bytes
    assert audit_path.read_bytes() == b"existing audit bytes"
    assert signature_path.read_bytes() == b"existing signature bytes"


def test_source_version_fallback_reads_project_metadata():
    from task_assigninator import cli

    with patch.object(
        cli.importlib.metadata,
        "version",
        side_effect=cli.importlib.metadata.PackageNotFoundError,
    ):
        assert cli.get_version() == "0.1.0"


def test_invocation_without_arguments_prints_usage_and_exits_two(tmp_path):
    result = run_cli(tmp_path, audit_key=None)

    assert result.returncode == 2
    assert "usage: task-assigninator" in result.stderr
    assert result.stdout == ""


def test_unknown_command_is_an_argument_error(tmp_path):
    result = run_cli(tmp_path, "unknown", audit_key=None)

    assert result.returncode == 2
    assert "invalid choice" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "arguments",
    [
        ("assign",),
        ("assign", "--students", "students.csv"),
        ("assign", "students.csv"),
        ("reassign",),
        ("reassign", "--students", "students.csv", "--assignments", "tasks"),
        ("reassign", "students.csv", "tasks"),
        ("verify",),
    ],
)
def test_missing_required_arguments_are_argument_errors(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments, audit_key=None)

    assert result.returncode == 2
    assert "error:" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "arguments",
    [
        ("assign", "students.csv", "tasks", "extra"),
        ("assign", "--students", "students.csv", "--assignments", "tasks", "extra"),
        ("reassign", "students.csv", "tasks", "audit.json", "extra"),
        ("verify", "audit.json", "extra"),
    ],
)
def test_invalid_extra_arguments_are_rejected(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments, audit_key=None)

    assert result.returncode == 2
    assert "error:" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "arguments",
    [
        (
            "assign",
            "--students",
            "students.csv",
            "--tasks",
            "tasks",
            "--output",
            "not-created",
        ),
        (
            "assign",
            "--students=students.csv",
            "--tasks=tasks",
            "--output=not-created",
        ),
        (
            "reassign",
            "--students",
            "students.csv",
            "--tasks",
            "tasks",
            "--audit",
            "original.json",
            "--output",
            "not-created",
        ),
        (
            "reassign",
            "--students=students.csv",
            "--tasks=tasks",
            "--audit=original.json",
            "--output=not-created",
        ),
        ("verify", "audit.json", "--tasks", "tasks"),
        ("verify", "audit.json", "--tasks=tasks"),
    ],
)
def test_legacy_tasks_option_is_rejected_for_all_commands(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments, audit_key=None)

    assert result.returncode == 2
    assert "unrecognized arguments: --tasks" in result.stderr
    assert result.stdout == ""
    assert not (tmp_path / "not-created").exists()


def test_named_option_assignment_succeeds_and_uses_stdout(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)

    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
    )

    assert result.returncode == 0, result.stderr
    assert "Assigned tasks to students:" in result.stdout
    assert result.stderr == ""
    assert (tasks_dir / "assigned_tasks_audit.json").is_file()


def test_cli_rejects_duplicate_student_identifiers_as_operational_error(tmp_path):
    students_csv = tmp_path / "students.csv"
    students_csv.write_text(
        "student_number;name\n11;Synthetic One\n11;Synthetic Two\n",
        encoding="utf-8",
    )
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    (tasks_dir / "one.md").write_text("Synthetic task one\n", encoding="utf-8")
    (tasks_dir / "two.md").write_text("Synthetic task two\n", encoding="utf-8")

    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert "Duplicate student number" in result.stderr
    assert not (tasks_dir / "assigned_tasks.html").exists()
    assert not (tasks_dir / "assigned_tasks_audit.json").exists()
    assert not (tasks_dir / "assigned_tasks_audit.sig").exists()


def test_named_option_reassignment_succeeds(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    assigned = run_cli(tmp_path, students_csv, tasks_dir)
    assert assigned.returncode == 0, assigned.stdout + assigned.stderr

    result = run_cli(
        tmp_path,
        "reassign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--audit",
        tasks_dir / "assigned_tasks_audit.json",
    )

    assert result.returncode == 0, result.stderr
    assert "Reassigned tasks to students:" in result.stdout
    assert result.stderr == ""
    assert (tasks_dir / "reassigned_tasks_audit.json").is_file()


def test_named_output_option_separates_results_and_verification(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    output_dir = tmp_path / "ordinary results"

    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        output_dir,
    )

    assert result.returncode == 0, result.stderr
    assert (output_dir / "assigned_tasks.html").is_file()
    assert (output_dir / "assigned_tasks_audit.json").is_file()
    assert (output_dir / "assigned_tasks_audit.sig").is_file()
    forced = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        output_dir,
        "--force",
    )
    assert forced.returncode == 0, forced.stderr
    verification = run_cli(
        tmp_path, "verify", output_dir / "assigned_tasks_audit.json"
    )
    assert verification.returncode == 0, verification.stderr
    assert "OK: Audit signature verified" in verification.stdout


def test_positional_and_shorthand_forms_support_output_and_force(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    output_dir = tmp_path / "results"
    first = run_cli(tmp_path, "assign", students_csv, tasks_dir, "--output", output_dir)
    assert first.returncode == 0, first.stderr

    refused = run_cli(tmp_path, students_csv, tasks_dir, "--output", output_dir)
    assert refused.returncode == 1
    assert refused.stdout == ""
    assert "Output artifact already exists" in refused.stderr

    forced = run_cli(
        tmp_path,
        students_csv,
        tasks_dir,
        "--output",
        output_dir,
        "--force",
    )
    assert forced.returncode == 0, forced.stderr
    assert "Assigned tasks to students:" in forced.stdout
    assert forced.stderr == ""


def test_cli_reassignment_accepts_source_audit_outside_task_directory(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    original_output = tmp_path / "original output"
    assigned = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        original_output,
    )
    assert assigned.returncode == 0, assigned.stderr

    reexam_output = tmp_path / "reexam output"
    reassigned = run_cli(
        tmp_path,
        "reassign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--audit",
        original_output / "assigned_tasks_audit.json",
        "--output",
        reexam_output,
    )

    assert reassigned.returncode == 0, reassigned.stderr
    assert (reexam_output / "reassigned_tasks_audit.json").is_file()
    verified = run_cli(
        tmp_path, "verify", reexam_output / "reassigned_tasks_audit.json"
    )
    assert verified.returncode == 0, verified.stderr

    positional_output = tmp_path / "positional reexam output"
    positional = run_cli(
        tmp_path,
        "reassign",
        students_csv,
        tasks_dir,
        original_output / "assigned_tasks_audit.json",
        "--output",
        positional_output,
    )
    assert positional.returncode == 0, positional.stderr
    assert (positional_output / "reassigned_tasks_audit.json").is_file()


@pytest.mark.parametrize(
    "arguments",
    [
        ("assign", "students.csv", "tasks", "--students", "students.csv", "--assignments", "tasks"),
        (
            "reassign",
            "students.csv",
            "tasks",
            "audit.json",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--audit",
            "audit.json",
        ),
        ("assign", "students.csv", "--assignments", "tasks"),
    ],
)
def test_positional_and_named_forms_cannot_be_mixed(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments, audit_key=None)

    assert result.returncode == 2
    assert "cannot mix positional arguments and named options" in result.stderr
    assert result.stdout == ""


def test_failed_audit_verification_uses_stderr_and_exit_two(tmp_path):
    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    assigned = run_cli(tmp_path, "assign", students_csv, tasks_dir)
    assert assigned.returncode == 0, assigned.stdout + assigned.stderr

    result = run_cli(
        tmp_path,
        "verify",
        tasks_dir / "assigned_tasks_audit.json",
        audit_key="incorrect-test-key",
    )

    assert result.returncode == 2
    assert "FAILED: Audit JSON signature mismatch" in result.stderr
    assert result.stdout == ""


def test_operational_error_uses_stderr_and_exit_one(tmp_path):
    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        tmp_path / "missing.csv",
        "--assignments",
        tmp_path / "missing-tasks",
    )

    assert result.returncode == 1
    assert result.stderr
    assert result.stdout == ""


def test_missing_audit_file_is_an_operational_error(tmp_path):
    result = run_cli(tmp_path, "verify", tmp_path / "missing.json")

    assert result.returncode == 1
    assert "Audit file not found" in result.stderr
    assert result.stdout == ""


def test_main_accepts_an_explicit_argument_list(tmp_path, monkeypatch, capsys):
    from task_assigninator.cli import main

    students_csv, tasks_dir = write_synthetic_inputs(tmp_path)
    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", TEST_AUDIT_KEY)

    result = main(
        ["assign", "--students", str(students_csv), "--assignments", str(tasks_dir)]
    )

    assert result == 0
    assert "Assigned tasks to students:" in capsys.readouterr().out


def test_package_module_help_and_source_wrapper_work_without_audit_key(tmp_path):
    module_result = run_cli(tmp_path, "--help", audit_key=None, module=True)
    wrapper_result = run_cli(tmp_path, "--help", audit_key=None)

    assert module_result.returncode == 0
    assert "usage: task-assigninator" in module_result.stdout
    assert module_result.stderr == ""
    assert wrapper_result.returncode == 0
    assert "usage: task-assigninator" in wrapper_result.stdout
    assert wrapper_result.stderr == ""


@pytest.mark.parametrize(
    "arguments",
    [
        (
            "assign",
            "--students",
            "students.csv",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--output",
            "not-created",
        ),
        (
            "assign",
            "--students=students.csv",
            "--students=students.csv",
            "--assignments=tasks",
            "--output=not-created",
        ),
        (
            "assign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--assignments",
            "tasks",
            "--output",
            "not-created",
        ),
        (
            "assign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--output=not-created",
            "--output=not-created",
        ),
        (
            "assign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--output",
            "not-created",
            "--key-file",
            "key",
            "--key-file",
            "key",
        ),
        (
            "reassign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--audit",
            "original.json",
            "--audit",
            "original.json",
            "--output",
            "not-created",
        ),
        (
            "reassign",
            "--students=students.csv",
            "--assignments=tasks",
            "--audit=original.json",
            "--audit=original.json",
            "--output=not-created",
        ),
        (
            "reassign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--assignments",
            "tasks",
            "--audit",
            "original.json",
            "--output",
            "not-created",
        ),
        (
            "verify",
            "audit.json",
            "--students",
            "students.csv",
            "--students",
            "students.csv",
        ),
        (
            "verify",
            "audit.json",
            "--assignments=tasks",
            "--assignments=tasks",
        ),
        (
            "verify",
            "audit.json",
            "--html",
            "report.html",
            "--html",
            "report.html",
        ),
        (
            "verify",
            "audit.json",
            "--source-audit=source.json",
            "--source-audit=source.json",
        ),
        (
            "verify",
            "audit.json",
            "--key-file",
            "key",
            "--key-file",
            "key",
        ),
        (
            "init-key",
            "--key-file",
            "not-created.key",
            "--key-file",
            "not-created.key",
        ),
    ],
)
def test_repeated_single_value_options_are_rejected_before_execution(
    tmp_path, arguments
):
    result = run_cli(tmp_path, *arguments)

    assert result.returncode == 2
    assert "may only be specified once" in result.stderr
    assert result.stdout == ""
    assert not (tmp_path / "not-created").exists()
    assert not (tmp_path / "not-created.key").exists()


@pytest.mark.parametrize(
    "arguments",
    [
        ("--vers",),
        ("assign", "--stud", "students.csv", "--assignments", "tasks"),
        ("assign", "--students", "students.csv", "--ass", "tasks"),
        (
            "reassign",
            "--students",
            "students.csv",
            "--ass",
            "tasks",
            "--audit",
            "original.json",
        ),
        ("verify", "audit.json", "--ass", "tasks"),
        (
            "reassign",
            "--students",
            "students.csv",
            "--assignments",
            "tasks",
            "--aud",
            "original.json",
        ),
        ("verify", "audit.json", "--stu", "students.csv"),
        ("init-key", "--key", "audit.key"),
    ],
)
def test_abbreviated_options_are_rejected_for_all_commands(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments)

    assert result.returncode == 2
    assert result.stdout == ""
    if arguments == ("--vers",):
        assert "required: command" in result.stderr
    else:
        assert "unrecognized arguments" in result.stderr


@pytest.mark.parametrize("arguments", [("-h",), ("assign", "-h"), ("reassign", "-h"), ("verify", "-h"), ("init-key", "-h")])
def test_explicit_short_help_option_remains_supported(tmp_path, arguments):
    result = run_cli(tmp_path, *arguments, audit_key=None)

    assert result.returncode == 0
    assert "usage: task-assigninator" in result.stdout
    assert result.stderr == ""


def test_help_and_normal_command_do_not_discover_package_version(
    monkeypatch, capsys
):
    from task_assigninator import cli

    def unavailable_version():
        raise RuntimeError("version discovery should not run")

    monkeypatch.setattr(cli, "get_version", unavailable_version)
    with pytest.raises(SystemExit) as help_result:
        cli.main(["--help"])
    assert help_result.value.code == 0
    assert "usage: task-assigninator" in capsys.readouterr().out

    with pytest.raises(SystemExit) as subcommand_help_result:
        cli.main(["assign", "--help"])
    assert subcommand_help_result.value.code == 0
    assert "usage: task-assigninator assign" in capsys.readouterr().out

    invoked = []
    monkeypatch.setattr(cli, "run_assign_mode", lambda *args: invoked.append(args))
    assert cli.main(
        ["assign", "--students", "students.csv", "--assignments", "tasks"]
    ) == 0
    assert invoked == [("students.csv", "tasks", None, False, None)]


def test_version_discovery_runs_only_for_explicit_version_request(
    monkeypatch, capsys
):
    from task_assigninator import cli

    calls = []
    monkeypatch.setattr(cli, "get_version", lambda: calls.append(True) or "test-version")

    with pytest.raises(SystemExit) as version_result:
        cli.main(["--version"])

    assert version_result.value.code == 0
    assert capsys.readouterr().out == "task-assigninator test-version\n"
    assert calls == [True]


def test_student_csv_in_task_pool_is_operational_cli_error(tmp_path):
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    for task_name in ("one.md", "two.md"):
        (tasks_dir / task_name).write_text(f"Synthetic {task_name}\n", encoding="utf-8")
    students_csv = tasks_dir / "students.csv"
    students_csv.write_text(
        "student_number;name\n31;Synthetic One\n32;Synthetic Two\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "results"

    result = run_cli(
        tmp_path,
        "assign",
        "--students",
        students_csv,
        "--assignments",
        tasks_dir,
        "--output",
        output_dir,
    )

    assert result.returncode == 1
    assert "student CSV file cannot be included among examination tasks" in result.stderr
    assert result.stdout == ""
    assert not output_dir.exists()
