import csv
import io
import html
import json
import hashlib
import hmac
import os
import secrets
import shutil
import stat
import tempfile
from datetime import datetime, timezone
from collections import Counter
from pathlib import Path


ASSIGN_OUTPUT_HTML = "assigned_tasks.html"
ASSIGN_OUTPUT_AUDIT = "assigned_tasks_audit.json"
REASSIGN_OUTPUT_HTML = "reassigned_tasks.html"
REASSIGN_OUTPUT_AUDIT = "reassigned_tasks_audit.json"


class _OutputPublicationError(OSError):
    def __init__(self, message, preserve_recovery=False):
        self.preserve_recovery = preserve_recovery
        super().__init__(message)


# Reads task files from a directory and returns their filenames.
def load_task_filenames(tasks_dir, allow_empty=False):
    task_dir_path = Path(tasks_dir)
    if not task_dir_path.exists() or not task_dir_path.is_dir():
        raise ValueError(f"Task directory does not exist: {tasks_dir}")

    task_files = [
        path.name
        for path in task_dir_path.iterdir()
        if path.is_file() and path.name not in {
            "assigned_tasks.md",
            ASSIGN_OUTPUT_HTML,
            ASSIGN_OUTPUT_AUDIT,
            f"{Path(ASSIGN_OUTPUT_AUDIT).stem}.sig",
            REASSIGN_OUTPUT_HTML,
            REASSIGN_OUTPUT_AUDIT,
            f"{Path(REASSIGN_OUTPUT_AUDIT).stem}.sig",
        }
    ]
    if not task_files and not allow_empty:
        raise ValueError(f"No task files found in directory: {tasks_dir}")

    return task_files


def generate_assignments(student_count, task_files):
    if student_count < 0:
        raise ValueError("Student count cannot be negative")
    if student_count == 0:
        return []
    if not task_files:
        raise ValueError("At least one task is required for a positive student count")

    rng = secrets.SystemRandom()
    assignments = []

    # Shuffle in rounds so each task is used once before being reused.
    while len(assignments) < student_count:
        round_tasks = task_files[:]
        rng.shuffle(round_tasks)
        for task in round_tasks:
            assignments.append(task)
            if len(assignments) >= student_count:
                break

    return assignments


def generate_reassignments(student_rows, task_files, previous_assignments_by_hash):
    rng = secrets.SystemRandom()
    assignment_counts = Counter()
    assignments = []

    # Keep the same iteration order as the input rows so assignments align 1:1 later.
    for student_row in student_rows:
        previous_task = previous_assignments_by_hash[student_row["student_number_sha256"]]["assigned_task"]
        eligible_tasks = [task for task in task_files if task != previous_task]
        if not eligible_tasks:
            raise ValueError(
                f"Student {student_row['student_name'] or student_row['student_number']} cannot be reassigned because there is only one available task"
            )

        lowest_count = min(assignment_counts[task] for task in eligible_tasks)
        candidate_tasks = [task for task in eligible_tasks if assignment_counts[task] == lowest_count]
        assigned_task = rng.choice(candidate_tasks)
        assignment_counts[assigned_task] += 1
        assignments.append(assigned_task)

    return assignments


def find_column_index(headers, keywords, fallback_index):
    for idx, header in enumerate(headers):
        normalized = header.strip().lower()
        if normalized in keywords:
            return idx
    return fallback_index


def read_csv_rows(csv_path, content_bytes=None):
    if content_bytes is None:
        content_bytes = Path(csv_path).read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            contents = content_bytes.decode(encoding)
            reader = csv.reader(io.StringIO(contents, newline=""), delimiter=';')
            return list(reader)
        except UnicodeDecodeError:
            continue

    raise ValueError(f"Could not decode CSV file with supported encodings: {csv_path}")


def sha256_file(file_path):
    digest = hashlib.sha256()
    with open(file_path, "rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(content):
    return hashlib.sha256(content).hexdigest()


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _default_audit_key_path():
    xdg_config_home = os.getenv("XDG_CONFIG_HOME")
    if xdg_config_home and Path(xdg_config_home).is_absolute():
        return Path(xdg_config_home) / "task-assigninator" / "audit.key"
    return Path.home() / ".config" / "task-assigninator" / "audit.key"


def _read_audit_key_file(key_path):
    key_path = Path(key_path).expanduser()
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(key_path, flags)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError(f"Audit key file is not a regular file: {key_path}")
        with os.fdopen(descriptor, "rb") as key_file:
            descriptor = -1
            content = key_file.read()
    finally:
        if descriptor >= 0:
            os.close(descriptor)

    try:
        key_text = content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"Audit key file is not valid UTF-8: {key_path}") from error

    if key_text.endswith("\r\n"):
        key_text = key_text[:-2]
    elif key_text.endswith("\n"):
        key_text = key_text[:-1]
    if not key_text:
        raise ValueError(f"Audit key file is empty: {key_path}")
    return key_text.encode("utf-8")


def _resolve_audit_key(key_file=None):
    if key_file is not None:
        key_path = Path(key_file).expanduser()
        return _read_audit_key_file(key_path), key_path.resolve()

    key = os.getenv("TASK_ASSIGNMENT_AUDIT_KEY")
    if key is not None:
        if not key:
            raise ValueError(
                "Missing audit key. Set environment variable TASK_ASSIGNMENT_AUDIT_KEY."
            )
        return key.encode("utf-8"), None

    default_key_path = _default_audit_key_path()
    try:
        return _read_audit_key_file(default_key_path), default_key_path.resolve()
    except FileNotFoundError as error:
        raise ValueError(
            "Missing audit key. Set environment variable TASK_ASSIGNMENT_AUDIT_KEY "
            f"or create key file: {default_key_path}"
        ) from error


def get_audit_hmac_key(key_file=None):
    return _resolve_audit_key(key_file)[0]


def _validate_key_not_in_task_pool(key_path, tasks_path, task_files):
    if key_path is None:
        return
    _validate_known_inputs_not_in_task_pool(
        tasks_path,
        task_files,
        [("Selected audit key file", key_path)],
    )


def _paths_refer_to_same_file(first_path, second_path):
    first_path = Path(first_path)
    second_path = Path(second_path)
    try:
        if first_path.resolve() == second_path.resolve():
            return True
    except OSError:
        pass
    try:
        return os.path.samefile(first_path, second_path)
    except OSError:
        return False


def _validate_known_inputs_not_in_task_pool(tasks_path, task_files, known_inputs):
    for label, input_path in known_inputs:
        if input_path is None or not os.path.lexists(input_path):
            continue
        for task in task_files:
            task_path = tasks_path / task
            if _paths_refer_to_same_file(task_path, input_path):
                raise ValueError(
                    f"{label} cannot be included among examination tasks"
                )


def _create_private_directories(directory):
    directory = Path(os.path.abspath(directory))
    parts = directory.parts
    current = Path(parts[0])
    for part in parts[1:]:
        current = current / part
        try:
            current.mkdir(mode=0o700)
            current.chmod(0o700)
        except FileExistsError:
            try:
                mode = current.lstat().st_mode
            except OSError:
                raise
            if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
                raise ValueError(f"Unsafe audit key directory: {current}")


def create_audit_key_file(key_file=None):
    key_path = (
        _default_audit_key_path() if key_file is None else Path(key_file).expanduser()
    )
    key_path = Path(os.path.abspath(key_path))
    _create_private_directories(key_path.parent)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(key_path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        key_content = secrets.token_bytes(32).hex().encode("ascii") + b"\n"
        with os.fdopen(descriptor, "wb") as key_file_handle:
            descriptor = -1
            key_file_handle.write(key_content)
            key_file_handle.flush()
            os.fsync(key_file_handle.fileno())
    except Exception:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            key_path.unlink()
        except OSError:
            pass
        raise
    return key_path


def canonical_json(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sign_audit_payload(audit_payload, key_bytes):
    payload_to_sign = dict(audit_payload)
    payload_to_sign.pop("audit_hmac_sha256", None)
    message = canonical_json(payload_to_sign).encode("utf-8")
    return hmac.new(key_bytes, message, hashlib.sha256).hexdigest()


def _verify_audit_payload(audit_payload, audit_path, key_bytes):
    if not isinstance(audit_payload, dict):
        return False, "Audit JSON payload is not an object"
    signature_in_file = audit_payload.get("audit_hmac_sha256", "")
    if (
        not isinstance(signature_in_file, str)
        or not signature_in_file
        or not signature_in_file.isascii()
    ):
        return False, "Missing or malformed audit_hmac_sha256 in audit file"

    expected_signature = sign_audit_payload(audit_payload, key_bytes)
    if not hmac.compare_digest(signature_in_file, expected_signature):
        return False, "Audit JSON signature mismatch"

    sig_path = audit_path.with_suffix(".sig")
    if sig_path.exists():
        with open(sig_path, mode='r', encoding='utf-8-sig') as file:
            signature_in_sig_file = file.read().strip()
        if not signature_in_sig_file.isascii():
            return False, "Malformed signature file"
        if not hmac.compare_digest(signature_in_sig_file, expected_signature):
            return False, "Signature file mismatch"

    return True, "Audit signature verified"


def _verify_artifacts(audit_payload, students_path, tasks_dir, html_path, source_audit_path):
    checked = []

    def required(mapping, key, field_name):
        if not isinstance(mapping, dict) or key not in mapping:
            return None, f"Missing required audit field: {field_name}"
        return mapping[key], None

    if students_path is not None:
        input_metadata = audit_payload.get("input")
        expected_hash, error = required(input_metadata, "csv_sha256", "input.csv_sha256")
        if error:
            return False, error
        actual_hash = _sha256_bytes(Path(students_path).read_bytes())
        if actual_hash != expected_hash:
            return False, "CSV artifact hash mismatch"
        checked.append("CSV")

    if tasks_dir is not None:
        input_metadata = audit_payload.get("input")
        expected_hashes, error = required(
            input_metadata, "task_files_sha256", "input.task_files_sha256"
        )
        if error:
            return False, error
        if not isinstance(expected_hashes, dict):
            return False, "Malformed audit field: input.task_files_sha256 must be an object"
        for filename, digest in expected_hashes.items():
            if (
                not isinstance(filename, str)
                or not filename
                or filename in {".", ".."}
                or "/" in filename
                or "\\" in filename
                or "\x00" in filename
            ):
                return False, f"Unsafe task filename reference in audit: {filename!r}"
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                return False, f"Malformed task hash in audit for filename: {filename!r}"
        task_names = load_task_filenames(tasks_dir, allow_empty=True)
        current_hashes = {
            name: sha256_file(Path(tasks_dir) / name)
            for name in sorted(task_names)
        }
        missing = sorted(set(expected_hashes) - set(current_hashes))
        unexpected = sorted(set(current_hashes) - set(expected_hashes))
        if missing or unexpected:
            details = []
            if missing:
                details.append(f"missing task files: {', '.join(missing)}")
            if unexpected:
                details.append(f"unexpected task files: {', '.join(unexpected)}")
            return False, "Task artifact set mismatch (" + "; ".join(details) + ")"
        changed = sorted(
            name for name, digest in current_hashes.items() if expected_hashes[name] != digest
        )
        if changed:
            return False, f"Task artifact hash mismatch: {', '.join(changed)}"
        checked.append("tasks")

    if html_path is not None:
        output_metadata = audit_payload.get("output")
        expected_hash, error = required(
            output_metadata,
            "assigned_tasks_html_sha256",
            "output.assigned_tasks_html_sha256",
        )
        if error:
            return False, error
        if sha256_file(html_path) != expected_hash:
            return False, "HTML artifact hash mismatch"
        checked.append("HTML")

    if source_audit_path is not None:
        source_metadata = audit_payload.get("source_assignment")
        expected_hash, error = required(
            source_metadata,
            "audit_file_sha256",
            "source_assignment.audit_file_sha256",
        )
        if error:
            return False, error
        if _sha256_bytes(Path(source_audit_path).read_bytes()) != expected_hash:
            return False, "Source audit artifact hash mismatch"
        checked.append("source audit")

    unchecked = [name for name in ("CSV", "tasks", "HTML", "source audit") if name not in checked]
    if checked:
        message = "Audit signature verified; artifact integrity verified for: " + ", ".join(checked)
    else:
        message = "Audit signature verified"
    if unchecked and checked:
        message += "; not checked: " + ", ".join(unchecked)
    return True, message


def verify_audit_file(
    audit_path,
    key_bytes=None,
    students_path=None,
    tasks_dir=None,
    html_path=None,
    source_audit_path=None,
    key_file=None,
):
    audit_path = Path(audit_path)
    if key_bytes is None:
        key_bytes, _ = _resolve_audit_key(key_file)
    audit_bytes = Path(audit_path).read_bytes()
    try:
        audit_payload = json.loads(audit_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False, "Malformed audit JSON"

    is_valid, message = _verify_audit_payload(audit_payload, audit_path, key_bytes)
    if not is_valid:
        return is_valid, message
    return _verify_artifacts(
        audit_payload, students_path, tasks_dir, html_path, source_audit_path
    )


def load_students_from_csv(input_csv_path, content_bytes=None):
    lines = read_csv_rows(input_csv_path, content_bytes=content_bytes)

    if len(lines) <= 1:
        raise ValueError("Input CSV must contain a header and at least one student row")

    headers = lines[0]
    number_index = find_column_index(
        headers,
        {"nummer", "studentnr", "studienummer", "nr", "id", "number"},
        0,
    )
    name_index = find_column_index(
        headers,
        {"navn", "name", "fulde navn", "full name"},
        1 if len(headers) > 1 else 0,
    )

    student_rows = []
    for line in lines[1:]:
        student_number = line[number_index].strip() if number_index < len(line) else ""
        student_name = line[name_index].strip() if name_index < len(line) else ""
        if not student_number and not student_name:
            continue
        if not student_number:
            raise ValueError("Student number cannot be empty or whitespace-only")

        student_rows.append({
            "student_number": student_number,
            "student_name": student_name,
            "student_number_sha256": sha256_text(student_number),
        })

    if not student_rows:
        raise ValueError("Input CSV must contain at least one non-empty student row")

    return student_rows


def build_student_assignments(student_rows, assigned_tasks):
    student_assignments = []
    for student_row, assigned_task in zip(student_rows, assigned_tasks):
        student_assignments.append({
            "student_number_sha256": student_row["student_number_sha256"],
            "student_name": student_row["student_name"],
            "assigned_task": assigned_task,
        })
    return student_assignments


def _validate_unique_student_number(student_row, seen_student_hashes, operation):
    student_hash = student_row["student_number_sha256"]
    if student_hash in seen_student_hashes:
        raise ValueError(
            f"Duplicate student number in {operation} input: {student_row['student_number']}"
        )
    seen_student_hashes.add(student_hash)


def write_assignments_html(output_path, title, student_rows, assigned_tasks):
    html_lines = [
        "<!doctype html>",
        "<html lang=\"da\">",
        "<head>",
        "  <meta charset=\"utf-8\">",
        "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
        f"  <title>{html.escape(title)}</title>",
        "  <style>",
        "    body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2937; }",
        "    h1 { margin: 0 0 16px; font-size: 24px; }",
        "    table { border-collapse: collapse; width: 100%; max-width: 1200px; }",
        "    th, td { border: 1px solid #d1d5db; padding: 8px 10px; text-align: left; }",
        "    th { background: #e5e7eb; }",
        "    tbody tr:nth-child(even) { background: #f9fafb; }",
        "    tbody tr:nth-child(odd) { background: #ffffff; }",
        "  </style>",
        "</head>",
        "<body>",
        f"  <h1>{html.escape(title)}</h1>",
        "  <table>",
        "    <thead>",
        "      <tr><th>Nummer</th><th>Navn</th><th>Opgave</th></tr>",
        "    </thead>",
        "    <tbody>",
    ]

    for student_row, assigned_task in zip(student_rows, assigned_tasks):
        html_lines.append(
            "      <tr>"
            f"<td>{html.escape(student_row['student_number'])}</td>"
            f"<td>{html.escape(student_row['student_name'])}</td>"
            f"<td>{html.escape(assigned_task)}</td>"
            "</tr>"
        )

    html_lines.extend([
        "    </tbody>",
        "  </table>",
        "</body>",
        "</html>",
    ])

    with _open_private_output(output_path, encoding="utf-8-sig", newline="") as file:
        file.write("\n".join(html_lines) + "\n")


def _open_private_output(output_path, encoding, newline):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(output_path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        return os.fdopen(descriptor, "w", encoding=encoding, newline=newline)
    except Exception:
        os.close(descriptor)
        try:
            Path(output_path).unlink()
        except OSError:
            pass
        raise


def write_audit_log(
    audit_path,
    input_csv_path,
    tasks_path,
    output_path,
    task_files,
    all_task_counts,
    student_assignments,
    mode="assign",
    source_audit_path=None,
    source_audit_payload=None,
    key_bytes=None,
    input_csv_bytes=None,
    task_file_hashes=None,
    source_audit_bytes=None,
):
    if key_bytes is None:
        key_bytes = get_audit_hmac_key()

    if task_file_hashes is None:
        task_file_hashes = {
            task: sha256_file(tasks_path / task)
            for task in sorted(task_files)
        }

    assignment_digest = hashlib.sha256(
        json.dumps(student_assignments, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    audit_payload = {
        "audit_version": 1,
        "mode": mode,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input": {
            "csv_file": input_csv_path.name,
            "csv_sha256": (
                _sha256_bytes(input_csv_bytes)
                if input_csv_bytes is not None
                else sha256_file(input_csv_path)
            ),
            "tasks_folder": tasks_path.name,
            "task_files_sha256": task_file_hashes,
        },
        "output": {
            "assigned_tasks_html_file": output_path.name,
            "assigned_tasks_html_sha256": sha256_file(output_path),
            "audit_file": audit_path.name,
        },
        "summary": {
            "student_count": len(student_assignments),
            "task_count": len(task_files),
            "assignment_count_per_task": all_task_counts,
            "assignment_list_sha256": assignment_digest,
            "student_number_hash_algorithm": "sha256",
        },
        "assignments": student_assignments,
    }

    if source_audit_path and source_audit_payload:
        audit_payload["source_assignment"] = {
            "audit_file": source_audit_path.name,
            "audit_file_sha256": (
                _sha256_bytes(source_audit_bytes)
                if source_audit_bytes is not None
                else sha256_file(source_audit_path)
            ),
            "assignment_list_sha256": source_audit_payload.get("summary", {}).get("assignment_list_sha256"),
        }

    audit_signature = sign_audit_payload(audit_payload, key_bytes)
    audit_payload["audit_hmac_sha256"] = audit_signature

    with _open_private_output(audit_path, encoding="utf-8-sig", newline="") as file:
        json.dump(audit_payload, file, ensure_ascii=False, indent=2)
        file.write("\n")

    sig_path = audit_path.with_suffix(".sig")
    with _open_private_output(sig_path, encoding="utf-8-sig", newline="") as file:
        file.write(audit_signature + "\n")

    return sig_path


def _prepare_output_directory(output_dir, tasks_path):
    requested_path = tasks_path if output_dir is None else Path(output_dir)
    output_path = Path(os.path.abspath(requested_path))
    if output_path.is_symlink() and not output_path.is_dir():
        raise ValueError(f"Output path is not a directory: {output_path}")
    if output_path.exists() and not output_path.is_dir():
        raise ValueError(f"Output path is not a directory: {output_path}")
    try:
        output_path.mkdir(parents=True, exist_ok=True)
    except FileExistsError as error:
        raise ValueError(f"Output path is not a directory: {output_path}") from error
    return output_path


def _validate_output_targets(output_paths, force, input_paths):
    protected_paths = {Path(path).resolve() for path in input_paths}
    for output_path in output_paths:
        if output_path.is_symlink():
            raise ValueError(f"Unsafe output target (symbolic link): {output_path}")
        if output_path.resolve() in protected_paths:
            raise ValueError(f"Output path collides with an input file: {output_path}")
        if not os.path.lexists(output_path):
            continue
        if not output_path.is_file():
            raise ValueError(f"Unsafe output target (not a regular file): {output_path}")
        if not force:
            raise ValueError(
                f"Output artifact already exists (use --force to replace it): {output_path}"
            )


def _publish_output_files(staged_paths, output_paths, force, staging_dir):
    backups = {}
    if force:
        for output_path in output_paths:
            if os.path.lexists(output_path):
                backup_path = staging_dir / f".backup-{output_path.name}"
                shutil.copy2(output_path, backup_path)
                backups[output_path] = backup_path

    attempted = []
    try:
        for staged_path, output_path in zip(staged_paths, output_paths):
            staged_stat = staged_path.stat()
            staged_identity = (staged_stat.st_dev, staged_stat.st_ino)
            attempted.append((output_path, staged_identity))
            if force:
                os.replace(staged_path, output_path)
            else:
                os.link(staged_path, output_path)
    except OSError as error:
        rollback_errors = []
        for output_path, staged_identity in reversed(attempted):
            try:
                if not os.path.lexists(output_path):
                    continue
                current_stat = output_path.stat()
                current_identity = (current_stat.st_dev, current_stat.st_ino)
                if current_identity != staged_identity:
                    continue
                if output_path in backups:
                    os.replace(backups[output_path], output_path)
                else:
                    output_path.unlink()
            except OSError as rollback_error:
                rollback_errors.append((output_path, rollback_error))

        message = f"Could not publish output artifacts: {error}"
        if rollback_errors:
            details = "; ".join(
                f"{output_path}: {rollback_error}"
                for output_path, rollback_error in rollback_errors
            )
            message += (
                "; rollback incomplete; output artifacts not restored: "
                f"{details}; Recovery directory: {staging_dir.resolve()}"
            )
        raise _OutputPublicationError(
            message, preserve_recovery=bool(rollback_errors)
        ) from error


def _write_and_publish_outputs(
    output_dir,
    output_paths,
    input_paths,
    force,
    html_title,
    student_rows,
    assignments,
    input_csv_path,
    tasks_path,
    task_files,
    all_task_counts,
    student_assignments,
    mode="assign",
    source_audit_path=None,
    source_audit_payload=None,
    key_bytes=None,
    input_csv_bytes=None,
    task_file_hashes=None,
    source_audit_bytes=None,
    operation_name="assignment",
):
    _validate_output_targets(output_paths, force, input_paths)

    staging_dir = Path(
        tempfile.mkdtemp(prefix=".task-assigninator-", dir=output_dir)
    )
    preserve_recovery = False
    try:
        staged_paths = [staging_dir / output_path.name for output_path in output_paths]
        staged_html_path, staged_audit_path, _ = staged_paths

        write_assignments_html(
            staged_html_path, html_title, student_rows, assignments
        )
        write_audit_log(
            staged_audit_path,
            input_csv_path,
            tasks_path,
            staged_html_path,
            task_files,
            all_task_counts,
            student_assignments,
            mode=mode,
            source_audit_path=source_audit_path,
            source_audit_payload=source_audit_payload,
            key_bytes=key_bytes,
            input_csv_bytes=input_csv_bytes,
            task_file_hashes=task_file_hashes,
            source_audit_bytes=source_audit_bytes,
        )
        if not all(path.is_file() for path in staged_paths):
            raise OSError("Staged output set is incomplete")

        _validate_task_snapshot(tasks_path, task_file_hashes, operation_name)
        _validate_output_targets(output_paths, force, input_paths)
        _publish_output_files(staged_paths, output_paths, force, staging_dir)
    except _OutputPublicationError as error:
        preserve_recovery = error.preserve_recovery
        raise
    finally:
        if not preserve_recovery:
            shutil.rmtree(staging_dir)


def _snapshot_task_files(tasks_path, task_files):
    return {
        task: sha256_file(tasks_path / task)
        for task in sorted(task_files)
    }


def _validate_task_snapshot(tasks_path, expected_hashes, operation_name):
    try:
        current_task_files = load_task_filenames(tasks_path)
        current_hashes = _snapshot_task_files(tasks_path, current_task_files)
    except (OSError, ValueError) as error:
        raise ValueError(f"Task files changed during {operation_name}") from error
    if current_hashes != expected_hashes:
        raise ValueError(f"Task files changed during {operation_name}")


def assign_tasks(input_filename, tasks_dir, output_dir=None, force=False, key_file=None):
    task_files = load_task_filenames(tasks_dir)
    tasks_path = Path(tasks_dir).resolve()
    input_csv_path = Path(input_filename).resolve()
    _validate_known_inputs_not_in_task_pool(
        tasks_path,
        task_files,
        [("student CSV file", input_csv_path)],
    )
    input_csv_bytes = input_csv_path.read_bytes()

    student_rows = load_students_from_csv(input_csv_path, content_bytes=input_csv_bytes)
    seen_student_hashes = set()
    for student_row in student_rows:
        _validate_unique_student_number(student_row, seen_student_hashes, "assignment")

    key_bytes, key_path = _resolve_audit_key(key_file)
    _validate_key_not_in_task_pool(key_path, tasks_path, task_files)
    task_file_hashes = _snapshot_task_files(tasks_path, task_files)
    output_directory = _prepare_output_directory(output_dir, tasks_path)
    output_paths = [
        output_directory / ASSIGN_OUTPUT_HTML,
        output_directory / ASSIGN_OUTPUT_AUDIT,
        output_directory / f"{Path(ASSIGN_OUTPUT_AUDIT).stem}.sig",
    ]
    input_paths = [input_csv_path, *(tasks_path / task for task in task_files)]
    if key_path is not None:
        input_paths.append(key_path)

    assignments = generate_assignments(len(student_rows), task_files)
    student_assignments = build_student_assignments(student_rows, assignments)

    assignment_counts = Counter(assignments)
    all_task_counts = {task: assignment_counts.get(task, 0) for task in sorted(task_files)}

    _write_and_publish_outputs(
        output_directory,
        output_paths,
        input_paths,
        force,
        "Tildelte eksamensopgaver",
        student_rows,
        assignments,
        input_csv_path,
        tasks_path,
        task_files,
        all_task_counts,
        student_assignments,
        key_bytes=key_bytes,
        input_csv_bytes=input_csv_bytes,
        task_file_hashes=task_file_hashes,
    )

    return output_paths[0], output_paths[1], output_paths[2], all_task_counts


def reassign_tasks(
    input_filename,
    tasks_dir,
    source_audit_filename,
    output_dir=None,
    force=False,
    key_file=None,
):
    task_files = load_task_filenames(tasks_dir)
    tasks_path = Path(tasks_dir).resolve()
    input_csv_path = Path(input_filename).resolve()
    source_audit_path = Path(source_audit_filename).resolve()

    if not source_audit_path.exists():
        raise ValueError(f"Audit file not found: {source_audit_path}")

    key_bytes, key_path = _resolve_audit_key(key_file)
    _validate_key_not_in_task_pool(key_path, tasks_path, task_files)
    source_audit_signature_path = source_audit_path.with_suffix(".sig")
    known_inputs = [
        ("student CSV file", input_csv_path),
        ("source audit file", source_audit_path),
    ]
    if os.path.lexists(source_audit_signature_path):
        known_inputs.append(
            ("source audit signature file", source_audit_signature_path)
        )
    _validate_known_inputs_not_in_task_pool(tasks_path, task_files, known_inputs)
    source_audit_bytes = source_audit_path.read_bytes()
    try:
        source_audit_payload = json.loads(source_audit_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Source audit file is invalid: Malformed audit JSON") from error

    is_valid, message = _verify_audit_payload(
        source_audit_payload, source_audit_path, key_bytes
    )
    if not is_valid:
        raise ValueError(f"Source audit file is invalid: {message}")

    source_task_hashes = source_audit_payload.get("input", {}).get("task_files_sha256", {})
    task_file_hashes = _snapshot_task_files(tasks_path, task_files)
    current_task_hashes = task_file_hashes
    if source_task_hashes != current_task_hashes:
        raise ValueError("Tasks folder does not match the original assignment audit")

    previous_assignments_by_hash = {
        assignment["student_number_sha256"]: assignment
        for assignment in source_audit_payload.get("assignments", [])
    }
    if not previous_assignments_by_hash:
        raise ValueError("Source audit file does not contain any assignments")

    input_csv_bytes = input_csv_path.read_bytes()
    student_rows = load_students_from_csv(input_csv_path, content_bytes=input_csv_bytes)
    seen_student_hashes = set()
    for student_row in student_rows:
        student_hash = student_row["student_number_sha256"]
        _validate_unique_student_number(student_row, seen_student_hashes, "reassign")
        if student_hash not in previous_assignments_by_hash:
            raise ValueError(
                f"Student {student_row['student_name'] or student_row['student_number']} was not found in the original audit file"
            )

    assignments = generate_reassignments(student_rows, task_files, previous_assignments_by_hash)

    # Defense in depth: reject output if any student keeps the same task.
    for student_row, assigned_task in zip(student_rows, assignments):
        previous_task = previous_assignments_by_hash[student_row["student_number_sha256"]]["assigned_task"]
        if assigned_task == previous_task:
            raise ValueError(
                f"Invalid reassignment for student {student_row['student_name'] or student_row['student_number']}: got the same task as previously assigned"
            )

    student_assignments = build_student_assignments(student_rows, assignments)

    assignment_counts = Counter(assignments)
    all_task_counts = {task: assignment_counts.get(task, 0) for task in sorted(task_files)}

    output_directory = _prepare_output_directory(output_dir, tasks_path)
    output_paths = [
        output_directory / REASSIGN_OUTPUT_HTML,
        output_directory / REASSIGN_OUTPUT_AUDIT,
        output_directory / f"{Path(REASSIGN_OUTPUT_AUDIT).stem}.sig",
    ]
    input_paths = [
        input_csv_path,
        source_audit_path,
        *(tasks_path / task for task in task_files),
    ]
    if os.path.lexists(source_audit_signature_path):
        input_paths.append(source_audit_signature_path)
    if key_path is not None:
        input_paths.append(key_path)

    _write_and_publish_outputs(
        output_directory,
        output_paths,
        input_paths,
        force,
        "Nytildelte eksamensopgaver",
        student_rows,
        assignments,
        input_csv_path,
        tasks_path,
        task_files,
        all_task_counts,
        student_assignments,
        mode="reassign",
        source_audit_path=source_audit_path,
        source_audit_payload=source_audit_payload,
        key_bytes=key_bytes,
        input_csv_bytes=input_csv_bytes,
        task_file_hashes=task_file_hashes,
        source_audit_bytes=source_audit_bytes,
        operation_name="reassignment",
    )

    return output_paths[0], output_paths[1], output_paths[2], all_task_counts
