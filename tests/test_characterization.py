import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest


def write_csv(path, rows, header="student_number;name"):
    contents = [header]
    contents.extend(";".join(row) for row in rows)
    path.write_text("\n".join(contents) + "\n", encoding="utf-8")
    return path


def write_tasks(tasks_dir, task_names):
    tasks_dir.mkdir(parents=True, exist_ok=True)
    for task_name in task_names:
        (tasks_dir / task_name).write_text(f"Synthetic content for {task_name}\n", encoding="utf-8")
    return tasks_dir


def create_assignment(cli_module, tmp_path, student_records, task_names):
    students_csv = write_csv(tmp_path / "students.csv", student_records)
    tasks_dir = write_tasks(tmp_path / "tasks", task_names)
    output_path, audit_path, sig_path, task_counts = cli_module.assign_tasks(students_csv, tasks_dir)
    return students_csv, tasks_dir, output_path, audit_path, sig_path, task_counts


@pytest.mark.parametrize(
    ("student_count", "task_count"),
    [(1, 3), (3, 3), (8, 3), (1, 1), (4, 1)],
)
def test_assignments_use_each_task_once_per_round_and_balance_counts(
    cli_module, student_count, task_count
):
    task_names = [f"task-{index}.md" for index in range(task_count)]

    assignments = cli_module.generate_assignments(student_count, task_names)

    assert len(assignments) == student_count
    assert set(assignments) <= set(task_names)
    counts = Counter(assignments)
    assert max(counts.get(task, 0) for task in task_names) - min(
        counts.get(task, 0) for task in task_names
    ) <= 1
    for start in range(0, student_count, task_count):
        round_assignments = assignments[start : start + task_count]
        assert len(round_assignments) == len(set(round_assignments))


def test_assignment_writes_expected_records_hashes_and_audit(cli_module, tmp_path):
    students = [("001", "Zoë Jensen"), ("002", "李雷"), ("003", "Ana")]
    task_names = ["alpha.md", "beta.md"]
    students_csv, tasks_dir, output_path, audit_path, sig_path, counts = create_assignment(
        cli_module, tmp_path, students, task_names
    )

    student_rows = cli_module.load_students_from_csv(students_csv)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    assignment_by_hash = {row["student_number_sha256"]: row for row in audit["assignments"]}

    assert output_path == tasks_dir / cli_module.ASSIGN_OUTPUT_HTML
    assert audit_path == tasks_dir / cli_module.ASSIGN_OUTPUT_AUDIT
    assert sig_path == tasks_dir / "assigned_tasks_audit.sig"
    assert len(audit["assignments"]) == len(students)
    assert set(assignment_by_hash) == {row["student_number_sha256"] for row in student_rows}
    assert all(row["assigned_task"] in task_names for row in audit["assignments"])
    assert {row["student_number_sha256"]: row["student_name"] for row in audit["assignments"]} == {
        row["student_number_sha256"]: row["student_name"] for row in student_rows
    }
    assert audit["audit_version"] == 1
    assert audit["mode"] == "assign"
    assert audit["summary"]["student_count"] == len(students)
    assert audit["summary"]["task_count"] == len(task_names)
    assert audit["summary"]["assignment_count_per_task"] == counts
    assert audit["summary"]["student_number_hash_algorithm"] == "sha256"
    assert audit["input"]["csv_sha256"] == cli_module.sha256_file(students_csv)
    assert audit["input"]["task_files_sha256"] == {
        name: cli_module.sha256_file(tasks_dir / name) for name in sorted(task_names)
    }
    assert audit["output"]["assigned_tasks_html_sha256"] == cli_module.sha256_file(output_path)
    serialized_assignments = json.dumps(
        audit["assignments"], ensure_ascii=False, sort_keys=True
    ).encode("utf-8")
    assert audit["summary"]["assignment_list_sha256"] == hashlib.sha256(
        serialized_assignments
    ).hexdigest()
    assert sig_path.read_text(encoding="utf-8-sig").strip() == audit["audit_hmac_sha256"]
    assert cli_module.verify_audit_file(audit_path) == (True, "Audit signature verified")


def test_task_discovery_ignores_known_generated_files(cli_module, tmp_path):
    tasks_dir = write_tasks(
        tmp_path / "tasks",
        [
            "exercise.md",
            "assigned_tasks.md",
            "assigned_tasks.html",
            "assigned_tasks_audit.json",
            "assigned_tasks_audit.sig",
            "reassigned_tasks.html",
            "reassigned_tasks_audit.json",
            "reassigned_tasks_audit.sig",
        ],
    )

    assert cli_module.load_task_filenames(tasks_dir) == ["exercise.md"]


def test_missing_or_empty_task_directory_is_rejected(cli_module, tmp_path):
    with pytest.raises(ValueError, match="Task directory does not exist"):
        cli_module.load_task_filenames(tmp_path / "missing")

    empty_tasks = tmp_path / "empty"
    empty_tasks.mkdir()
    with pytest.raises(ValueError, match="No task files found"):
        cli_module.load_task_filenames(empty_tasks)


def test_empty_student_csv_is_rejected(cli_module, tmp_path):
    header_only = tmp_path / "header-only.csv"
    header_only.write_text("id;name\n", encoding="utf-8")
    with pytest.raises(ValueError, match="header and at least one student row"):
        cli_module.load_students_from_csv(header_only)

    blank_rows = tmp_path / "blank-rows.csv"
    blank_rows.write_text("id;name\n;\n", encoding="utf-8")
    with pytest.raises(ValueError, match="at least one non-empty student row"):
        cli_module.load_students_from_csv(blank_rows)


def test_csv_handles_unicode_cp1252_and_ragged_rows(cli_module, tmp_path):
    unicode_csv = tmp_path / "unicode.csv"
    unicode_csv.write_text("number;full name\n100;Zoë 李雷\n", encoding="utf-8-sig")
    unicode_rows = cli_module.load_students_from_csv(unicode_csv)
    assert unicode_rows[0]["student_number"] == "100"
    assert unicode_rows[0]["student_name"] == "Zoë 李雷"

    cp1252_csv = tmp_path / "cp1252.csv"
    cp1252_csv.write_bytes("nummer;navn\n101;Søren\n".encode("cp1252"))
    assert cli_module.load_students_from_csv(cp1252_csv)[0]["student_name"] == "Søren"

    ragged_csv = tmp_path / "ragged.csv"
    ragged_csv.write_text("id;name\n102\n103;Extra;Ignored\n", encoding="utf-8")
    ragged_rows = cli_module.load_students_from_csv(ragged_csv)
    assert [row["student_name"] for row in ragged_rows] == ["", "Extra"]


def test_duplicate_student_identifiers_are_accepted_for_ordinary_assignment(
    cli_module, tmp_path
):
    csv_path = write_csv(tmp_path / "duplicates.csv", [("007", "First"), ("007", "Second")])
    tasks_dir = write_tasks(tmp_path / "tasks", ["one.md", "two.md"])

    _, audit_path, _, _ = cli_module.assign_tasks(csv_path, tasks_dir)
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    assignments = audit["assignments"]

    assert len(assignments) == 2
    assert assignments[0]["student_number_sha256"] == assignments[1]["student_number_sha256"]
    assert {row["student_name"] for row in assignments} == {"First", "Second"}


def test_html_report_escapes_student_values_task_names_and_title(cli_module, tmp_path):
    output_path = tmp_path / "report.html"
    student_rows = [{
        "student_number": "<100&>",
        "student_name": "A&B <admin>",
    }]

    cli_module.write_assignments_html(
        output_path, "Title <b>&", student_rows, ["<task>.md"]
    )
    report = output_path.read_text(encoding="utf-8-sig")

    assert "Title &lt;b&gt;&amp;" in report
    assert "&lt;100&amp;&gt;" in report
    assert "A&amp;B &lt;admin&gt;" in report
    assert "&lt;task&gt;.md" in report
    assert "<admin>" not in report


def test_reassignment_never_reuses_previous_task_and_links_audits(cli_module, tmp_path):
    students = [(str(index), f"Student {index}") for index in range(1, 6)]
    task_names = ["a.md", "b.md", "c.md"]
    students_csv, tasks_dir, _, source_audit_path, _, _ = create_assignment(
        cli_module, tmp_path, students, task_names
    )
    source_audit = json.loads(source_audit_path.read_text(encoding="utf-8-sig"))
    source_tasks = {
        row["student_number_sha256"]: row["assigned_task"]
        for row in source_audit["assignments"]
    }

    _, reassigned_audit_path, _, counts = cli_module.reassign_tasks(
        students_csv, tasks_dir, source_audit_path
    )
    reassigned_audit = json.loads(reassigned_audit_path.read_text(encoding="utf-8-sig"))

    assert len(reassigned_audit["assignments"]) == len(students)
    assert all(row["assigned_task"] in task_names for row in reassigned_audit["assignments"])
    assert all(
        row["assigned_task"] != source_tasks[row["student_number_sha256"]]
        for row in reassigned_audit["assignments"]
    )
    assert reassigned_audit["mode"] == "reassign"
    assert counts == reassigned_audit["summary"]["assignment_count_per_task"]
    assert reassigned_audit["source_assignment"] == {
        "audit_file": source_audit_path.name,
        "audit_file_sha256": cli_module.sha256_file(source_audit_path),
        "assignment_list_sha256": source_audit["summary"]["assignment_list_sha256"],
    }
    assert cli_module.verify_audit_file(reassigned_audit_path) == (
        True,
        "Audit signature verified",
    )


def test_reassignment_uses_greedy_lowest_current_count_strategy(cli_module):
    task_names = ["previous.md", "a.md", "b.md", "c.md"]
    student_rows = []
    previous_by_hash = {}
    for index in range(9):
        student_number = str(index)
        student_hash = cli_module.sha256_text(student_number)
        student_rows.append({
            "student_number": student_number,
            "student_name": f"Student {index}",
            "student_number_sha256": student_hash,
        })
        previous_by_hash[student_hash] = {"assigned_task": "previous.md"}

    assignments = cli_module.generate_reassignments(
        student_rows, task_names, previous_by_hash
    )

    assert len(assignments) == len(student_rows)
    assert set(assignments) == {"a.md", "b.md", "c.md"}
    counts = Counter(assignments)
    assert max(counts.values()) - min(counts.values()) <= 1


def test_reassignment_rejects_modified_task_files(cli_module, tmp_path):
    students_csv, tasks_dir, _, source_audit_path, _, _ = create_assignment(
        cli_module, tmp_path, [("1", "One"), ("2", "Two")], ["a.md", "b.md"]
    )
    (tasks_dir / "a.md").write_text("Modified synthetic task\n", encoding="utf-8")

    with pytest.raises(ValueError, match="does not match the original assignment"):
        cli_module.reassign_tasks(students_csv, tasks_dir, source_audit_path)


def test_reassignment_rejects_tampered_source_audit(cli_module, tmp_path):
    students_csv, tasks_dir, _, source_audit_path, _, _ = create_assignment(
        cli_module, tmp_path, [("1", "One"), ("2", "Two")], ["a.md", "b.md"]
    )
    source_audit = json.loads(source_audit_path.read_text(encoding="utf-8-sig"))
    source_audit["summary"]["student_count"] += 1
    source_audit_path.write_text(json.dumps(source_audit), encoding="utf-8")

    with pytest.raises(ValueError, match="Source audit file is invalid: Audit JSON signature mismatch"):
        cli_module.reassign_tasks(students_csv, tasks_dir, source_audit_path)


@pytest.mark.parametrize(
    ("records", "error"),
    [
        ([("999", "Unknown")], "was not found in the original audit file"),
        ([("1", "One"), ("1", "Duplicate")], "Duplicate student number in reassign input"),
    ],
)
def test_reassignment_rejects_unknown_or_duplicate_students(
    cli_module, tmp_path, records, error
):
    _, tasks_dir, _, source_audit_path, _, _ = create_assignment(
        cli_module, tmp_path, [("1", "One"), ("2", "Two")], ["a.md", "b.md"]
    )
    reassign_csv = write_csv(tmp_path / "reassign.csv", records)

    with pytest.raises(ValueError, match=error):
        cli_module.reassign_tasks(reassign_csv, tasks_dir, source_audit_path)


def test_reassignment_rejects_a_student_with_no_eligible_tasks(cli_module, tmp_path):
    students_csv, tasks_dir, _, source_audit_path, _, _ = create_assignment(
        cli_module, tmp_path, [("1", "One")], ["only.md"]
    )

    with pytest.raises(ValueError, match="only one available task"):
        cli_module.reassign_tasks(students_csv, tasks_dir, source_audit_path)


def test_audit_rejects_wrong_key_and_modified_signature_file(
    cli_module, monkeypatch, tmp_path
):
    _, _, _, audit_path, sig_path, _ = create_assignment(
        cli_module, tmp_path, [("1", "One")], ["a.md"]
    )

    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "wrong-test-key")
    assert cli_module.verify_audit_file(audit_path) == (
        False,
        "Audit JSON signature mismatch",
    )

    monkeypatch.setenv("TASK_ASSIGNMENT_AUDIT_KEY", "pytest-only-audit-key")
    sig_path.write_text("0" * 64, encoding="utf-8")
    assert cli_module.verify_audit_file(audit_path) == (False, "Signature file mismatch")


def test_audit_verification_requires_an_explicit_key(cli_module, monkeypatch, tmp_path):
    monkeypatch.delenv("TASK_ASSIGNMENT_AUDIT_KEY")

    with pytest.raises(ValueError, match="Missing audit key"):
        cli_module.get_audit_hmac_key()


def test_legacy_audit_without_signature_sidecar_remains_valid(
    cli_module, tmp_path
):
    legacy_payload = {
        "audit_version": 1,
        "mode": "assign",
        "input": {"csv_file": "legacy.csv", "task_files_sha256": {}},
        "output": {"assigned_tasks_html_file": "assigned_tasks.html"},
        "summary": {"student_count": 0, "assignment_count_per_task": {}},
        "assignments": [],
    }
    legacy_payload["audit_hmac_sha256"] = cli_module.sign_audit_payload(
        legacy_payload, b"pytest-only-audit-key"
    )
    legacy_path = tmp_path / "legacy_audit.json"
    legacy_path.write_text(json.dumps(legacy_payload), encoding="utf-8")

    assert not legacy_path.with_suffix(".sig").exists()
    assert cli_module.verify_audit_file(legacy_path) == (
        True,
        "Audit signature verified",
    )


def test_static_legacy_audit_fixture_verifies(cli_module):
    fixture_path = Path(__file__).parent / "fixtures" / "legacy_audit_v1.json"

    assert cli_module.verify_audit_file(fixture_path) == (
        True,
        "Audit signature verified",
    )


def test_modified_copy_of_static_legacy_audit_fixture_is_rejected(
    cli_module, tmp_path
):
    fixture_path = Path(__file__).parent / "fixtures" / "legacy_audit_v1.json"
    modified_path = tmp_path / "modified_legacy_audit_v1.json"
    audit_payload = json.loads(fixture_path.read_text(encoding="utf-8-sig"))
    audit_payload["summary"]["student_count"] += 1
    modified_path.write_text(json.dumps(audit_payload), encoding="utf-8")

    assert cli_module.verify_audit_file(modified_path) == (
        False,
        "Audit JSON signature mismatch",
    )
