import os
import subprocess
import sys
from pathlib import Path


CLI_PATH = Path(__file__).resolve().parents[1] / "task-assigninator.py"
SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src"
TEST_AUDIT_KEY = "pytest-only-audit-key"


def run_cli(tmp_path, *arguments, audit_key=TEST_AUDIT_KEY):
    environment = os.environ.copy()
    if audit_key is None:
        environment.pop("TASK_ASSIGNMENT_AUDIT_KEY", None)
    else:
        environment["TASK_ASSIGNMENT_AUDIT_KEY"] = audit_key
    return subprocess.run(
        [sys.executable, str(CLI_PATH), *(str(argument) for argument in arguments)],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


def write_csv(path, rows):
    contents = ["student_number;name"]
    contents.extend(f"{number};{name}" for number, name in rows)
    path.write_text("\n".join(contents) + "\n", encoding="utf-8")
    return path


def test_global_help_prints_usage_and_exits_zero_without_audit_key(tmp_path):
    result = run_cli(tmp_path, "--help", audit_key=None)

    assert result.returncode == 0
    assert "usage: task-assigninator" in result.stdout
    assert "assign" in result.stdout
    assert result.stderr == ""


def test_cli_assignment_verification_and_reassignment(tmp_path):
    students_csv = write_csv(
        tmp_path / "students.csv", [("11", "Student One"), ("12", "Student Two")]
    )
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    for task_name in ("one.md", "two.md"):
        (tasks_dir / task_name).write_text(f"Synthetic {task_name}\n", encoding="utf-8")

    assigned = run_cli(tmp_path, "assign", students_csv, tasks_dir)
    assert assigned.returncode == 0, assigned.stdout + assigned.stderr
    source_audit = tasks_dir / "assigned_tasks_audit.json"
    assert source_audit.is_file()
    assert (tasks_dir / "assigned_tasks.html").is_file()
    assert (tasks_dir / "assigned_tasks_audit.sig").is_file()

    verified = run_cli(tmp_path, "verify", tasks_dir)
    assert verified.returncode == 0
    assert "OK: Audit signature verified" in verified.stdout

    reassigned = run_cli(tmp_path, "reassign", students_csv, tasks_dir, source_audit)
    assert reassigned.returncode == 0, reassigned.stdout + reassigned.stderr
    reassign_audit = tasks_dir / "reassigned_tasks_audit.json"
    assert (tasks_dir / "reassigned_tasks.html").is_file()
    assert (tasks_dir / "reassigned_tasks_audit.sig").is_file()

    verified_reassignment = run_cli(tmp_path, "verify", reassign_audit)
    assert verified_reassignment.returncode == 0
    assert "OK: Audit signature verified" in verified_reassignment.stdout


def test_cli_failed_audit_verification_exits_two(tmp_path):
    students_csv = write_csv(tmp_path / "students.csv", [("11", "Student One")])
    tasks_dir = tmp_path / "tasks"
    tasks_dir.mkdir()
    (tasks_dir / "one.md").write_text("Synthetic task\n", encoding="utf-8")
    assigned = run_cli(tmp_path, students_csv, tasks_dir)
    assert assigned.returncode == 0, assigned.stdout + assigned.stderr

    verification = run_cli(
        tmp_path,
        "verify",
        tasks_dir / "assigned_tasks_audit.json",
        audit_key="wrong-test-key",
    )

    assert verification.returncode == 2
    assert "FAILED: Audit JSON signature mismatch" in verification.stderr
    assert verification.stdout == ""


def test_core_import_does_not_execute_cli_or_import_rest_dependencies(tmp_path):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-c",
            "import sys; import task_assigninator.core; "
            "assert 'task_assigninator.cli' not in sys.modules; "
            "assert 'flask' not in sys.modules; "
            "assert 'gunicorn' not in sys.modules",
        ],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == ""


def test_core_and_cli_import_without_rest_dependencies(tmp_path):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-c",
            "import sys; import task_assigninator.core; import task_assigninator.cli; "
            "assert 'flask' not in sys.modules; "
            "assert 'gunicorn' not in sys.modules",
        ],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_package_module_invocation_works_from_unrelated_directory(tmp_path):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    result = subprocess.run(
        [sys.executable, "-S", "-m", "task_assigninator", "--help"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )

    assert result.returncode == 0
    assert (
        "Legacy assignment form: task-assigninator <students.csv> <assignments>"
        in result.stdout
    )
