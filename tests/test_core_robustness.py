import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"


def write_students_csv(path, records):
    contents = ["student_number;name"]
    contents.extend(f"{student_number};{student_name}" for student_number, student_name in records)
    path.write_text("\n".join(contents) + "\n", encoding="utf-8")
    return path


def write_tasks(tasks_dir, task_names):
    tasks_dir.mkdir()
    for task_name in task_names:
        (tasks_dir / task_name).write_text(f"Synthetic content for {task_name}\n", encoding="utf-8")
    return tasks_dir


def assignment_output_paths(tasks_dir, cli_module, operation):
    if operation == "assign":
        html_name = cli_module.ASSIGN_OUTPUT_HTML
        audit_name = cli_module.ASSIGN_OUTPUT_AUDIT
    else:
        html_name = cli_module.REASSIGN_OUTPUT_HTML
        audit_name = cli_module.REASSIGN_OUTPUT_AUDIT
    audit_path = tasks_dir / audit_name
    return tasks_dir / html_name, audit_path, audit_path.with_suffix(".sig")


@pytest.mark.parametrize("student_count", [-1, -2])
def test_generate_assignments_rejects_negative_student_counts(cli_module, student_count):
    with pytest.raises(ValueError, match="Student count cannot be negative"):
        cli_module.generate_assignments(student_count, ["one.md"])


def test_generate_assignments_with_zero_students_returns_empty_list(cli_module):
    assert cli_module.generate_assignments(0, []) == []


def test_generate_assignments_with_positive_count_and_no_tasks_fails_within_timeout(
    tmp_path,
):
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(SOURCE_ROOT)
    script = (
        "from assignment_inator.core import generate_assignments\n"
        "try:\n"
        "    generate_assignments(1, [])\n"
        "except ValueError as error:\n"
        "    print(error)\n"
        "else:\n"
        "    raise SystemExit('expected ValueError')\n"
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=2,
    )

    assert result.returncode == 0, result.stderr
    assert "task" in result.stdout.lower()


@pytest.mark.parametrize(
    "records",
    [
        [("007", "First"), ("007", "First")],
        [("007", "First"), ("007", "Second")],
    ],
)
def test_ordinary_assignment_rejects_duplicate_student_identifiers_before_generation(
    cli_module, monkeypatch, tmp_path, records
):
    students_csv = write_students_csv(tmp_path / "students.csv", records)
    tasks_dir = write_tasks(tmp_path / "tasks", ["one.md", "two.md"])

    def fail_if_assignments_are_generated(*args):
        raise AssertionError("duplicate student IDs must be rejected before assignment")

    monkeypatch.setattr(cli_module, "generate_assignments", fail_if_assignments_are_generated)

    with pytest.raises(
        ValueError, match="Duplicate student number in assignment input: 007"
    ):
        cli_module.assign_tasks(students_csv, tasks_dir)

    assert not any(path.exists() for path in assignment_output_paths(tasks_dir, cli_module, "assign"))


def test_duplicate_student_identifiers_preserve_existing_assignment_outputs(
    cli_module, tmp_path
):
    students_csv = write_students_csv(
        tmp_path / "students.csv", [("007", "First"), ("007", "Second")]
    )
    tasks_dir = write_tasks(tmp_path / "tasks", ["one.md", "two.md"])
    output_paths = assignment_output_paths(tasks_dir, cli_module, "assign")
    original_contents = {}
    for output_path in output_paths:
        output_path.write_text(f"preserve {output_path.name}\n", encoding="utf-8")
        original_contents[output_path] = output_path.read_bytes()

    with pytest.raises(ValueError, match="Duplicate student number"):
        cli_module.assign_tasks(students_csv, tasks_dir)

    assert {path: path.read_bytes() for path in output_paths} == original_contents


def test_distinct_student_identifiers_with_same_name_remain_valid(
    cli_module, tmp_path
):
    students_csv = write_students_csv(
        tmp_path / "students.csv", [("007", "Same Name"), ("008", "Same Name")]
    )
    tasks_dir = write_tasks(tmp_path / "tasks", ["one.md", "two.md"])

    _, audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)
    assignments = json.loads(audit_path.read_text(encoding="utf-8-sig"))["assignments"]

    assert [row["student_name"] for row in assignments] == ["Same Name", "Same Name"]
    assert assignments[0]["student_number_sha256"] != assignments[1]["student_number_sha256"]


@pytest.mark.parametrize("operation", ["assign", "reassign"])
@pytest.mark.parametrize("audit_key", [None, ""])
@pytest.mark.parametrize("preexisting_outputs", [False, True])
def test_audit_key_is_validated_before_assignment_outputs_change(
    cli_module, monkeypatch, tmp_path, operation, audit_key, preexisting_outputs
):
    students_csv = write_students_csv(
        tmp_path / "students.csv", [("011", "Synthetic One"), ("012", "Synthetic Two")]
    )
    tasks_dir = write_tasks(tmp_path / "tasks", ["one.md", "two.md", "three.md"])
    source_audit_path = None
    if operation == "reassign":
        _, source_audit_path, _, _ = cli_module.assign_tasks(students_csv, tasks_dir)

    output_paths = assignment_output_paths(tasks_dir, cli_module, operation)
    original_contents = {}
    if preexisting_outputs:
        for output_path in output_paths:
            output_path.write_text(f"preserve {output_path.name}\n", encoding="utf-8")
            original_contents[output_path] = output_path.read_bytes()

    if audit_key is None:
        monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY", raising=False)
    else:
        monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", audit_key)

    with pytest.raises(ValueError, match="Missing audit key"):
        if operation == "assign":
            cli_module.assign_tasks(students_csv, tasks_dir)
        else:
            cli_module.reassign_tasks(students_csv, tasks_dir, source_audit_path)

    if preexisting_outputs:
        assert {path: path.read_bytes() for path in output_paths} == original_contents
    else:
        assert not any(path.exists() for path in output_paths)