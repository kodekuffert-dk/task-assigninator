# Task Assigninator

A small Python tool for randomly assigning tasks to students from a CSV file.

The script:
- reads students from a semicolon-separated CSV file,
- reads task files from a directory,
- assigns tasks in rounds (each task is used once before any task is reused),
- supports reassignment for resits using the original audit file,
- generates an HTML overview,
- creates a signed audit log, and
- verifies an audit file after generation.

## Requirements

- Python 3.12 or later for the standalone CLI package
- No external runtime packages for the standalone CLI

For the preserved web API:
- Flask and Gunicorn (installed from `requirements.txt`)
- Docker (if you want to run the API in a container)

## Standalone CLI installation

The installable standalone CLI requires Python 3.12 or later and has no third-party runtime dependencies.

### Install from a local checkout

From the project root, install the current checkout with `pipx`:

```sh
pipx install .
```

This installs the source currently present in that checkout, including local development changes.

### Install from GitHub

Install the code committed to the repository's default branch:

```sh
pipx install "git+https://github.com/kodekuffert-dk/task-assigninator.git"
```

This installs committed remote code; it does not include uncommitted changes in a local checkout.

### Upgrade or uninstall

```sh
pipx upgrade task-assigninator
pipx uninstall task-assigninator
```

### Developer setup

Create an isolated environment, install the package with its development dependencies, and run the tests:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest
```

`pyproject.toml` is the authoritative source of development dependencies. The `requirements-dev.txt` file is retained as a compatibility helper; from the project root, it delegates to the same development extra:

```sh
python -m pip install -r requirements-dev.txt
```

## Quick Start with Demo Data

After installing the CLI, run these commands from the repository root. The demo files are synthetic and are arranged as follows:

```text
demo/
    students.csv
    reexam_students.csv
    assignments/
        A.txt
        B.txt
        C.txt
```

Create a dedicated demo key. This explicit path avoids creating, replacing, or relying on the user's personal default audit key:

```sh
task-assigninator init-key --key-file results/demo/audit.key
```

Ordinary assignment writes to its own results directory. First verify only the signature, then explicitly verify the CSV, assignment files, and HTML report:

```sh
task-assigninator assign --students demo/students.csv --assignments demo/assignments --output results/demo/ordinary --key-file results/demo/audit.key
task-assigninator verify results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
task-assigninator verify results/demo/ordinary/assigned_tasks_audit.json --students demo/students.csv --assignments demo/assignments --html results/demo/ordinary/assigned_tasks.html --key-file results/demo/audit.key
```

Reassignment uses a separate results directory and the ordinary audit as its source. Verify the reassignment artifacts and source-audit reference explicitly:

```sh
task-assigninator reassign --students demo/reexam_students.csv --assignments demo/assignments --audit results/demo/ordinary/assigned_tasks_audit.json --output results/demo/reassignment --key-file results/demo/audit.key
task-assigninator verify results/demo/reassignment/reassigned_tasks_audit.json --students demo/reexam_students.csv --assignments demo/assignments --html results/demo/reassignment/reassigned_tasks.html --source-audit results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
```

`init-key` refuses to replace an existing key, and assignment commands refuse to overwrite existing outputs unless `--force` is explicitly supplied. For repeated demos, reuse the existing demo key and select new, unused output directories (for example, `results/demo/ordinary-run-2` and `results/demo/reassignment-run-2`); do not rerun key initialization over an existing key or use `--force` for this walkthrough.

## Installed command syntax

The preferred syntax uses named options for assignment and reassignment:

```sh
task-assigninator assign --students FILE --assignments DIRECTORY [--output DIRECTORY] [--key-file FILE]
task-assigninator reassign --students FILE --assignments DIRECTORY --audit FILE [--output DIRECTORY] [--key-file FILE]
task-assigninator verify AUDIT [--key-file FILE]
```

The existing positional forms remain supported:

```sh
task-assigninator FILE.csv DIRECTORY [--output DIRECTORY] [--key-file FILE]
task-assigninator assign FILE.csv DIRECTORY [--output DIRECTORY] [--key-file FILE]
task-assigninator reassign FILE.csv DIRECTORY AUDIT.json [--output DIRECTORY] [--key-file FILE]
task-assigninator verify DIRECTORY_OR_AUDIT.json [--key-file FILE]
```

Use global or command-specific help, or request the installed package version. Version reporting reads installed distribution metadata; from an uninstalled source checkout it derives the version from `pyproject.toml`:

```sh
task-assigninator --help
task-assigninator assign --help
task-assigninator reassign --help
task-assigninator verify --help
task-assigninator --version
```

Help and version requests do not require an audit key. Assignment, reassignment, and verification use the key-source precedence and key-file configuration described in [Audit key management](#audit-key-management). Successful output, including summaries and successful verification, is written to stdout; operational errors and failed verification are written to stderr. Exit codes are 0 for success/help/version, 1 for operational or domain errors, and 2 for invalid arguments or failed signature/artifact verification. Assignment and reassignment accept `--output DIRECTORY`; if omitted, generated files remain in the assignment directory.

Single-value named options (such as `--students`, `--assignments`, `--output`, `--audit`, `--key-file`, and verification artifact options) may be supplied only once per command; repeated values are rejected with exit code 2, even if identical. Option abbreviations are disabled, while explicit short options such as `-h` remain available. Repeated boolean flags retain standard `argparse` behavior. The former `--tasks` option is rejected; positional assignment-directory arguments remain supported. Package version lookup occurs only for `--version`; installed distribution metadata is authoritative, with `pyproject.toml` used as the source-checkout fallback.

The root-level `task-assigninator.py` wrapper remains available for direct execution from a source checkout without installation.

## Run tests

From the project root, run the characterization suite with:

```sh
python -m pytest
```

## Expected structure

Example:

```text
project/
    task-assigninator.py
    src/
        task_assigninator/
            __init__.py
            __main__.py
            cli.py
            core.py
    assignments/
        A.txt
        B.txt
        C.txt
    demo/
        students.csv
        reexam_students.csv
        assignments/
            A.txt
            B.txt
            C.txt
```

The included `demo/` files are synthetic examples. The CLI accepts arbitrary assignment directory names; the new `--assignments DIRECTORY` option identifies that directory for assignment, reassignment, and optional verification. Keep the assignment directory limited to examination task files, apart from the known generated output and audit files below. All other direct regular files are treated as tasks; the application does not attempt to classify arbitrary files. Assignment and reassignment reject a student CSV, source audit, present source-audit signature sidecar, or selected audit key that aliases a discovered task file through a normalized path, symbolic link, or hard link. Keep these input artifacts outside the assignment directory:

- `assigned_tasks.md`
- `assigned_tasks.html`
- `assigned_tasks_audit.json` and its `.sig` file
- `reassigned_tasks.html`
- `reassigned_tasks_audit.json` and its `.sig` file

If any protected input is discovered as a task, the operation stops before task snapshots or output creation; input contents are not distributed or added as task hashes. The API and Docker application default to the root `assignments/` directory. The six generated reports, audit logs, and signatures formerly present there are kept only in the local ignored `data/legacy-results/` archive and are deleted from the current tracked tree. This removal does not erase their contents from previous Git commits; Git history has not been rewritten.

## Audit key management

The audit key is resolved once at the beginning of each assignment, reassignment, or verification operation. The source precedence is:

1. A key file supplied with `--key-file FILE`.
2. `TASK_ASSIGNMENT_AUDIT_KEY`, if set (an explicitly empty value is an error).
3. The default local key file: `$XDG_CONFIG_HOME/task-assigninator/audit.key` when `XDG_CONFIG_HOME` is an absolute path, or `~/.config/task-assigninator/audit.key` when it is unset, empty, or relative.

If an explicitly selected key file cannot be read, is not a regular file, is invalid, or is empty, the operation fails without falling back. The `--key-file` option is supported by `assign`, `reassign`, and `verify`:

```sh
task-assigninator assign --students demo/students.csv --assignments ./demo/assignments --output ./results/demo/ordinary --key-file results/demo/audit.key
task-assigninator reassign --students demo/reexam_students.csv --assignments ./demo/assignments --audit ./results/demo/ordinary/assigned_tasks_audit.json --output ./results/demo/reassignment --key-file results/demo/audit.key
task-assigninator verify ./results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
```

Key files are UTF-8 text. The UTF-8 bytes of the text are the HMAC key; at most one final LF or CRLF line ending is removed. Environment-variable values retain their legacy behavior: their UTF-8 bytes are used exactly, without newline trimming. To migrate an existing environment key, save its exact value as UTF-8 text, adding one final newline if desired; if the value itself ends in a newline, add an additional newline so the original final newline remains part of the key.

For new installations, create a random key without displaying its contents:

```sh
task-assigninator init-key
task-assigninator init-key --key-file /secure/path/audit.key
```

`init-key` generates 256 bits of secure random data, stores it as 64 lowercase hexadecimal characters plus a newline, creates missing configuration directories with owner-only permissions where supported, and creates the file with mode `0600` on Linux. It never replaces an existing file or follows a symbolic-link target. It does not impose a new strength requirement on legacy keys. Keep secure backups of keys: losing a key prevents verification of audit logs signed with it. Keys are not automatically generated or rotated.

Existing key files are not silently chmodded, so group/world-readable legacy keys remain usable but may be exposed to other local accounts. Restrict an existing key on Linux with `chmod 600 /path/to/audit.key` and keep its parent configuration directory private; review ownership and permissions before relying on the key.

The existing environment-variable mechanism remains supported for API and legacy callers:

```sh
export TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key"
```

Help and version requests do not require a key.

## CSV format

CSV files use a semicolon as the delimiter and must have a header row. The script tries to identify the student number and name columns automatically.

Recognized student-number headers include:
- `nummer`
- `studentnr`
- `studienummer`
- `nr`
- `id`
- `number`

Recognized name headers include:
- `navn`
- `name`
- `fulde navn`
- `full name`

If the headers do not match, the first column is used as the student number and the second column, if present, as the name.

Example:

```csv
nummer;navn
12345;Anna Jensen
12346;Jonas Nielsen
```

## Usage

The examples below show the current installed command. The source-checkout wrapper supports the same syntax by replacing `task-assigninator` with `python3 task-assigninator.py`.

### Assign tasks

```sh
task-assigninator assign --students demo/students.csv --assignments ./demo/assignments --output ./results/demo/ordinary --key-file results/demo/audit.key
```

For compatibility, both positional assignment forms are supported:

```sh
task-assigninator demo/students.csv demo/assignments --output ./results/demo/shorthand --key-file results/demo/audit.key
task-assigninator assign demo/students.csv demo/assignments --output ./results/demo/positional --key-file results/demo/audit.key
```

### Verify an audit

```sh
task-assigninator verify results/demo/ordinary --key-file results/demo/audit.key
```

You can also verify a specific audit file, for example after a reassignment:

```sh
task-assigninator verify results/demo/reassignment/reassigned_tasks_audit.json --key-file results/demo/audit.key
```

By default, `verify` checks the audit HMAC and its `.sig` sidecar when present; it does not check original artifacts. Supply artifact locations explicitly to verify their authenticated hashes:

```sh
task-assigninator verify ./results/demo/ordinary/assigned_tasks_audit.json \
  --students demo/students.csv --assignments ./demo/assignments --html ./results/demo/ordinary/assigned_tasks.html \
  --key-file results/demo/audit.key
task-assigninator verify ./results/demo/reassignment/reassigned_tasks_audit.json \
  --students demo/reexam_students.csv --assignments ./demo/assignments --html ./results/demo/reassignment/reassigned_tasks.html \
  --source-audit ./results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
```

Optional checks are `--students FILE`, `--assignments DIRECTORY`, `--html FILE`, and `--source-audit FILE`. Missing, modified, or unexpected task files are reported as integrity mismatches. Output identifies which artifacts were checked and which were not; omitted artifacts are never fetched using paths stored in the audit. Exit 2 means the signature or a requested artifact check did not match; exit 1 indicates an operational problem such as an unavailable explicit file or key. Successful checks establish only that the supplied bytes match authenticated audit hashes—not that the examination process was correct or fair.

### Reassign tasks for a resit

Use a new CSV containing the students who need a new task, together with the audit file from the original assignment:

```sh
task-assigninator reassign --students demo/reexam_students.csv --assignments ./demo/assignments --audit ./results/demo/ordinary/assigned_tasks_audit.json --output ./results/demo/reassignment --key-file results/demo/audit.key
```

Choose a separate output directory for resit results; the original audit can be outside the task directory:

```sh
task-assigninator reassign --students demo/reexam_students.csv --assignments ./demo/assignments --audit ./results/demo/ordinary/assigned_tasks_audit.json --output ./results/demo/reassignment --key-file results/demo/audit.key
```

The positional reassignment form remains available, including output options: `task-assigninator reassign demo/reexam_students.csv demo/assignments results/demo/ordinary/assigned_tasks_audit.json --output ./results/demo/reassignment --key-file results/demo/audit.key`.

In this mode:
- the task pool must be the same as for the original assignment,
- the original audit file is verified first,
- each student receives a new task from the same pool, and
- no student can receive the task they were assigned previously.

Successful verification is reported as `OK` on stdout; failed verification is reported as `FAILED` on stderr and exits with status 2. Invalid command-line arguments exit with status 2, while operational/domain errors exit with status 1. Help and version information exit with status 0.

## Output

By default, the script writes generated files to the task directory. Use `--output DIRECTORY` with `assign` or `reassign` to keep examination inputs separate from generated results. A missing output directory is created. The task directory continues to be the source of examination task files, regardless of the output location.

Ordinary assignment writes:

- `assigned_tasks.html` — an HTML table with student number, name, and task
- `assigned_tasks_audit.json` — audit information about the input, output, and assignments, including an HMAC-SHA256 signature field
- `assigned_tasks_audit.sig` — the signature in a separate file

Reassignment writes instead:

- `reassigned_tasks.html` — an HTML table with the new assignments
- `reassigned_tasks_audit.json` — audit information about the input, output, new assignments, and reference to the original audit file
- `reassigned_tasks_audit.sig` — the signature in a separate file

Newly generated HTML, audit, and signature files are created with owner-only mode `0600` on Linux, including when a permissive process umask is in effect. Existing historical artifacts are not chmodded. These permissions depend on filesystem/platform support and do not provide encryption or protect against the owner or privileged users.

Existing output files are never replaced by default. If any of the three intended artifacts already exists—including only one file of a partial set—the operation fails before changing it. Pass `--force` to replace only the intended regular output files; input CSVs, task files, source audits, selected audit key files, symlinks, directories, and unrelated files are protected. For example:

```sh
task-assigninator assign demo/students.csv ./demo/assignments --output ./results/demo/ordinary --force --key-file results/demo/audit.key
```

The HTML, audit, and signature are generated in a temporary directory on the destination filesystem before publication. The audit hashes the staged HTML under its final filename; the audit is signed before any final artifact is published. A failure during generation leaves existing outputs untouched. Publication uses per-file filesystem operations and best-effort rollback, not a multi-file atomic transaction. Concurrent processes can still race, and process termination or power loss may leave a partial output set.

If publication fails and rollback is incomplete, the CLI reports the absolute path of a retained recovery directory under the output directory. It contains backups named `.backup-<output filename>` (for example, `.backup-assigned_tasks.html`) and any remaining staged artifacts under their final filenames. The recovery directory is created with local-user-only permissions where supported. Treat it as confidential examination data; manual recovery may be necessary. Do not delete it until recovery is complete or you explicitly decide to discard its contents. Retention provides recovery material but does not guarantee recovery after every filesystem or process failure.

## Security and traceability

- Student numbers are stored as SHA-256 hashes in the audit file.
- Audit payloads are signed with HMAC-SHA256 using the resolved key source.
- Audit logs and generated reports contain personal data, including student names; hashed student identifiers are not necessarily anonymous.
- Store and back up keys securely. Do not commit keys, audit logs, reports, examination inputs, or recovery directories to public repositories.
- CSV contents are read once and the exact byte snapshot used for parsing is hashed. Reassignment parses, verifies, and hashes the same source-audit byte snapshot. Task files and generated HTML use streaming SHA-256 hashing rather than loading whole files into memory; task contents are hashed at operation start and checked again before publishing, and observable changes abort publication. Concurrent filesystem changes after the final check cannot be completely prevented.
- Explicit artifact verification authenticates the audit before using its hashes or metadata. Signature-only verification remains available, but does not check original input/output files.

## Common errors

- `Task directory does not exist` — the tasks directory cannot be found.
- `No task files found in directory` — the tasks directory is empty after generated files are excluded.
- `Input CSV must contain a header and at least one student row` — the CSV has no student data.
- `Missing audit key` — no explicit key file, environment key, or default key file is available.
- `Student number cannot be empty or whitespace-only` — a non-empty CSV record has no usable student number.

## Quick manual check

For an end-to-end example using synthetic inputs, a dedicated demo key, separate ordinary/reassignment output directories, and explicit verification, follow [Quick Start with Demo Data](#quick-start-with-demo-data). Signature-only verification checks the audit signature and optional sidecar; the quick start also demonstrates explicit artifact integrity checks.

## Web API (Flask)

The existing Flask REST API is in `app.py` and reuses the business logic in `src/task_assigninator/core.py`.

The API continues to call the core with its existing positional arguments and defaults to the root `assignments/` directory. Since overwrite protection is now the default and the API does not expose a force option, a repeated assignment or reassignment that would reuse existing output filenames returns an operational error (currently HTTP 422) until those generated files are managed outside the API. This is an intentional compatibility impact; the API does not silently bypass protection.

The API provides:
- `POST /tasks` — upload tasks as a `.zip` file (replaces current task files)
- `POST /assignments` — upload a CSV and optionally a ZIP file, then run assignment
- `POST /reassignments` — upload a CSV, an audit JSON file, and optionally a ZIP file, then run reassignment
- `GET /files` — list available output files with download links
- `GET /files/<filename>` — download a specific output file
- `GET /health` — liveness probe for container orchestration

### Run locally

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key"
python3 app.py
```

Then open `http://localhost:8000`.

Example API requests using `curl`:

```sh
# Upload tasks
curl -F "tasks_zip=@tasks.zip" http://localhost:8000/tasks

# Assign tasks
curl -F "students_csv=@students.csv" http://localhost:8000/assignments

# List output files
curl http://localhost:8000/files

# Download a file
curl -OJ http://localhost:8000/files/assigned_tasks.html
```

### ZIP upload safety

The web API validates uploaded ZIP files:
- the file must have a `.zip` extension,
- the maximum ZIP size is 20 MB,
- the maximum number of files is 500,
- unsafe paths (such as `../` and absolute paths) are rejected,
- only files with safe names are saved, and
- existing task files are replaced, but output and audit files are preserved.

These checks reduce risk. As an additional precaution, only accept ZIP files from trusted sources.

## Run the web API in Docker

Build the image:

```sh
docker build -t task-assigninator-web .
```

Start the container:

```sh
docker run --rm -p 8000:8000 -e TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key" task-assigninator-web
```

Then open `http://localhost:8000`.

The app expects an `assignments/` directory in the container with task files. Download links serve files from `assignments/`, such as `assigned_tasks.html`, `assigned_tasks_audit.json`, and `assigned_tasks_audit.sig`. Override the directory with the `TASKS_DIR` environment variable if needed.
