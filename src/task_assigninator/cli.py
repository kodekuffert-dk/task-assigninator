import argparse
import importlib.metadata
import sys
import tomllib
from pathlib import Path

from .core import (
    ASSIGN_OUTPUT_AUDIT,
    assign_tasks,
    create_audit_key_file,
    reassign_tasks,
    verify_audit_file,
)


class _SingleUseAction(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest, None) is not None:
            raise argparse.ArgumentError(
                self, f"{option_string} may only be specified once"
            )
        setattr(namespace, self.dest, values)


class _VersionAction(argparse.Action):
    def __init__(self, option_strings, dest, **kwargs):
        kwargs.setdefault("nargs", 0)
        super().__init__(option_strings, dest, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        sys.stdout.write(f"{parser.prog} {get_version()}\n")
        parser.exit()


def get_version():
    try:
        return importlib.metadata.version("task-assigninator")
    except importlib.metadata.PackageNotFoundError:
        project_file = Path(__file__).resolve().parents[2] / "pyproject.toml"
        with project_file.open("rb") as file:
            return tomllib.load(file)["project"]["version"]


def run_assign_mode(base_filename, tasks_dir, output_dir=None, force=False, key_file=None):
    if not base_filename.lower().endswith('.csv'):
        raise ValueError("Input file must be a .csv file")

    output_path, audit_path, sig_path, all_task_counts = assign_tasks(
        base_filename,
        tasks_dir,
        output_dir=output_dir,
        force=force,
        key_file=key_file,
    )
    print(f"Assigned tasks to students: {output_path}")
    print(f"Audit trail written to: {audit_path}")
    print(f"Audit signature written to: {sig_path}")
    print("\nAssignment count per task (alphabetical):")
    for task_name, count in all_task_counts.items():
        print(f"- {task_name}: {count}")


def run_reassign_mode(
    base_filename,
    tasks_dir,
    source_audit_filename,
    output_dir=None,
    force=False,
    key_file=None,
):
    if not base_filename.lower().endswith('.csv'):
        raise ValueError("Input file must be a .csv file")

    if not source_audit_filename.lower().endswith('.json'):
        raise ValueError("Audit file must be a .json file")

    output_path, audit_path, sig_path, all_task_counts = reassign_tasks(
        base_filename,
        tasks_dir,
        source_audit_filename,
        output_dir=output_dir,
        force=force,
        key_file=key_file,
    )
    print(f"Reassigned tasks to students: {output_path}")
    print(f"Audit trail written to: {audit_path}")
    print(f"Audit signature written to: {sig_path}")
    print("\nAssignment count per task (alphabetical):")
    for task_name, count in all_task_counts.items():
        print(f"- {task_name}: {count}")


def run_verify_mode(
    audit_target,
    key_file=None,
    students_path=None,
    tasks_dir=None,
    html_path=None,
    source_audit_path=None,
):
    audit_target_path = Path(audit_target).resolve()
    audit_path = audit_target_path
    if audit_target_path.is_dir():
        audit_path = audit_target_path / ASSIGN_OUTPUT_AUDIT

    if not audit_path.exists():
        raise ValueError(f"Audit file not found: {audit_path}")

    is_valid, message = verify_audit_file(
        audit_path,
        key_file=key_file,
        students_path=students_path,
        tasks_dir=tasks_dir,
        html_path=html_path,
        source_audit_path=source_audit_path,
    )
    if is_valid:
        if all(
            artifact is None
            for artifact in (students_path, tasks_dir, html_path, source_audit_path)
        ):
            message += "; artifact integrity not checked (CSV, tasks, HTML, and source audit)"
        print(f"OK: {message}")
        return 0

    print(f"FAILED: {message}", file=sys.stderr)
    return 2


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="task-assigninator",
        description="Assign tasks to students and verify signed audit files.",
        epilog=(
            "Legacy assignment form: task-assigninator "
            "<students.csv> <assignments>"
        ),
        allow_abbrev=False,
    )
    parser.add_argument(
        "--version",
        action=_VersionAction,
        help="show the installed package version and exit",
    )
    subparsers = parser.add_subparsers(dest="command", required=True, title="commands")

    assign_parser = subparsers.add_parser(
        "assign",
        help="assign tasks to students",
        description="Generate an ordinary task assignment and signed audit log.",
        allow_abbrev=False,
    )
    assign_parser.add_argument(
        "students_positional",
        nargs="?",
        metavar="students.csv",
        help="student CSV file (legacy positional form)",
    )
    assign_parser.add_argument(
        "tasks_positional",
        nargs="?",
        metavar="assignments",
        help="assignment directory (legacy positional form)",
    )
    assign_parser.add_argument(
        "--students",
        dest="students_option",
        metavar="CSV_FILE",
        action=_SingleUseAction,
        help="student CSV file",
    )
    assign_parser.add_argument(
        "--assignments",
        dest="assignments_option",
        metavar="DIRECTORY",
        action=_SingleUseAction,
        help="assignment directory containing task files",
    )
    assign_parser.add_argument(
        "--output",
        metavar="DIRECTORY",
        action=_SingleUseAction,
        help=(
            "directory for generated reports and audit files "
            "(default: assignment directory)"
        ),
    )
    assign_parser.add_argument(
        "--force",
        action="store_true",
        help="replace existing generated output files",
    )

    reassign_parser = subparsers.add_parser(
        "reassign",
        help="generate replacement assignments",
        description="Reassign students using the original signed assignment audit.",
        allow_abbrev=False,
    )
    reassign_parser.add_argument(
        "students_positional",
        nargs="?",
        metavar="students.csv",
        help="student CSV file (legacy positional form)",
    )
    reassign_parser.add_argument(
        "tasks_positional",
        nargs="?",
        metavar="assignments",
        help="assignment directory (legacy positional form)",
    )
    reassign_parser.add_argument(
        "audit_positional",
        nargs="?",
        metavar="original_audit.json",
        help="original assignment audit JSON file (legacy positional form)",
    )
    reassign_parser.add_argument(
        "--students",
        dest="students_option",
        metavar="CSV_FILE",
        action=_SingleUseAction,
        help="student CSV file for reassignment",
    )
    reassign_parser.add_argument(
        "--assignments",
        dest="assignments_option",
        metavar="DIRECTORY",
        action=_SingleUseAction,
        help="assignment directory containing task files",
    )
    reassign_parser.add_argument(
        "--audit",
        dest="audit_option",
        metavar="JSON_FILE",
        action=_SingleUseAction,
        help="original assignment audit JSON file",
    )
    reassign_parser.add_argument(
        "--output",
        metavar="DIRECTORY",
        action=_SingleUseAction,
        help=(
            "directory for generated reports and audit files "
            "(default: assignment directory)"
        ),
    )
    reassign_parser.add_argument(
        "--force",
        action="store_true",
        help="replace existing generated output files",
    )

    verify_parser = subparsers.add_parser(
        "verify",
        help="verify an audit file or the default audit in an assignment directory",
        description="Check the signature of an audit JSON file.",
        allow_abbrev=False,
    )
    verify_parser.add_argument(
        "audit_target",
        metavar="ASSIGNMENTS_OR_JSON",
        help="assignment directory or audit JSON file to verify",
    )
    for subcommand_parser in (assign_parser, reassign_parser, verify_parser):
        subcommand_parser.add_argument(
            "--key-file",
            metavar="FILE",
            action=_SingleUseAction,
            help="audit key file (overrides the environment and default key file)",
        )

    verify_parser.add_argument(
        "--students",
        metavar="FILE",
        action=_SingleUseAction,
        help="CSV file to verify",
    )
    verify_parser.add_argument(
        "--assignments",
        dest="assignments_dir",
        metavar="DIRECTORY",
        action=_SingleUseAction,
        help="assignment directory to verify",
    )
    verify_parser.add_argument(
        "--html",
        metavar="FILE",
        action=_SingleUseAction,
        help="HTML report to verify",
    )
    verify_parser.add_argument(
        "--source-audit",
        metavar="FILE",
        action=_SingleUseAction,
        help="source audit file to verify",
    )

    init_key_parser = subparsers.add_parser(
        "init-key",
        help="create a private audit key file",
        description="Create a new owner-only audit key without replacing an existing key.",
        allow_abbrev=False,
    )
    init_key_parser.add_argument(
        "--key-file",
        metavar="FILE",
        action=_SingleUseAction,
        help="path for the new key (default: local Task Assigninator configuration)",
    )
    return parser, assign_parser, reassign_parser, verify_parser


def _resolve_assignment_arguments(parser, positional, options, labels):
    has_positional = any(value is not None for value in positional)
    has_options = any(value is not None for value in options)

    if has_positional and has_options:
        parser.error("cannot mix positional arguments and named options")

    selected = positional if has_positional else options
    if any(value is None for value in selected):
        form = "positional arguments" if has_positional else "named options"
        parser.error(f"provide all required {form}: {', '.join(labels)}")

    return selected


def main(argv=None):
    parser, assign_parser, reassign_parser, verify_parser = _build_parser()
    arguments = list(sys.argv[1:] if argv is None else argv)

    # Preserve the original shorthand: task-assigninator students.csv tasks.
    if arguments and arguments[0].lower().endswith('.csv'):
        arguments.insert(0, "assign")

    parsed = parser.parse_args(arguments)
    try:
        if parsed.command == "init-key":
            key_path = create_audit_key_file(parsed.key_file)
            print(f"Audit key created: {key_path}")
            return 0

        if parsed.command == "assign":
            students, assignments = _resolve_assignment_arguments(
                assign_parser,
                (parsed.students_positional, parsed.tasks_positional),
                (parsed.students_option, parsed.assignments_option),
                ("student CSV file", "assignment directory"),
            )
            run_assign_mode(
                students, assignments, parsed.output, parsed.force, parsed.key_file
            )
            return 0

        if parsed.command == "reassign":
            students, assignments, audit = _resolve_assignment_arguments(
                reassign_parser,
                (
                    parsed.students_positional,
                    parsed.tasks_positional,
                    parsed.audit_positional,
                ),
                (
                    parsed.students_option,
                    parsed.assignments_option,
                    parsed.audit_option,
                ),
                (
                    "student CSV file",
                    "assignment directory",
                    "original audit JSON file",
                ),
            )
            run_reassign_mode(
                students,
                assignments,
                audit,
                parsed.output,
                parsed.force,
                parsed.key_file,
            )
            return 0

        if parsed.command == "verify":
            return run_verify_mode(
                parsed.audit_target,
                key_file=parsed.key_file,
                students_path=parsed.students,
                tasks_dir=parsed.assignments_dir,
                html_path=parsed.html,
                source_audit_path=parsed.source_audit,
            )
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
