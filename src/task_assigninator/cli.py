import sys
from pathlib import Path

from .core import (
    ASSIGN_OUTPUT_AUDIT,
    assign_tasks,
    reassign_tasks,
    verify_audit_file,
)


def run_assign_mode(base_filename, tasks_dir):
    if not base_filename.lower().endswith('.csv'):
        raise ValueError("Input file must be a .csv file")

    output_path, audit_path, sig_path, all_task_counts = assign_tasks(base_filename, tasks_dir)
    print(f"Assigned tasks to students: {output_path}")
    print(f"Audit trail written to: {audit_path}")
    print(f"Audit signature written to: {sig_path}")
    print("\nAssignment count per task (alphabetical):")
    for task_name, count in all_task_counts.items():
        print(f"- {task_name}: {count}")


def run_reassign_mode(base_filename, tasks_dir, source_audit_filename):
    if not base_filename.lower().endswith('.csv'):
        raise ValueError("Input file must be a .csv file")

    if not source_audit_filename.lower().endswith('.json'):
        raise ValueError("Audit file must be a .json file")

    output_path, audit_path, sig_path, all_task_counts = reassign_tasks(
        base_filename,
        tasks_dir,
        source_audit_filename,
    )
    print(f"Reassigned tasks to students: {output_path}")
    print(f"Audit trail written to: {audit_path}")
    print(f"Audit signature written to: {sig_path}")
    print("\nAssignment count per task (alphabetical):")
    for task_name, count in all_task_counts.items():
        print(f"- {task_name}: {count}")


def run_verify_mode(audit_target):
    audit_target_path = Path(audit_target).resolve()
    audit_path = audit_target_path
    if audit_target_path.is_dir():
        audit_path = audit_target_path / ASSIGN_OUTPUT_AUDIT

    if not audit_path.exists():
        raise ValueError(f"Audit file not found: {audit_path}")

    is_valid, message = verify_audit_file(audit_path)
    if is_valid:
        print(f"OK: {message}")
    else:
        print(f"FAILED: {message}")
        sys.exit(2)


def main():
    try:
        # Backward compatible mode: script.py <students.csv> <tasks_folder>
        if len(sys.argv) == 3 and sys.argv[1].lower().endswith('.csv'):
            run_assign_mode(sys.argv[1], sys.argv[2])
            return

        if len(sys.argv) == 4 and sys.argv[1] == "assign":
            run_assign_mode(sys.argv[2], sys.argv[3])
            return

        if len(sys.argv) == 5 and sys.argv[1] == "reassign":
            run_reassign_mode(sys.argv[2], sys.argv[3], sys.argv[4])
            return

        if len(sys.argv) == 3 and sys.argv[1] == "verify":
            run_verify_mode(sys.argv[2])
            return

        print("Usage:")
        print("  task-assigninator.py <students.csv> <tasks_folder>")
        print("  task-assigninator.py assign <students.csv> <tasks_folder>")
        print("  task-assigninator.py reassign <students.csv> <tasks_folder> <original_audit.json>")
        print("  task-assigninator.py verify <tasks_folder|audit.json>")
        print("Environment variable required: TASK_ASSIGNMENT_AUDIT_KEY")
        sys.exit(1)
    except ValueError as error:
        print(error)
        sys.exit(1)
