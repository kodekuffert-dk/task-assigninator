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

### Installed command syntax

The preferred syntax uses named options for assignment and reassignment:

```sh
task-assigninator assign --students students.csv --tasks ./tasks
task-assigninator reassign --students reexam_students.csv --tasks ./tasks --audit ./tasks/assigned_tasks_audit.json
task-assigninator verify ./tasks/assigned_tasks_audit.json
task-assigninator verify ./tasks
```

The existing positional forms remain supported:

```sh
task-assigninator students.csv tasks
task-assigninator assign students.csv tasks
task-assigninator reassign reexam_students.csv tasks tasks/assigned_tasks_audit.json
task-assigninator verify tasks
task-assigninator verify tasks/reassigned_tasks_audit.json
```

Use global or command-specific help, or request the installed package version. Version reporting reads installed distribution metadata; from an uninstalled source checkout it derives the version from `pyproject.toml`:

```sh
task-assigninator --help
task-assigninator assign --help
task-assigninator reassign --help
task-assigninator verify --help
task-assigninator --version
```

Help and version requests do not require an audit key. Assignment, reassignment, and verification require `TASK_ASSIGNMENT_AUDIT_KEY`, as described in [Required environment variable](#required-environment-variable). Successful output, including summaries and successful verification, is written to stdout; operational errors and failed verification are written to stderr. Exit codes are 0 for success/help/version, 1 for operational or domain errors, and 2 for invalid arguments or failed audit verification. Assignment and reassignment accept `--output DIRECTORY`; if omitted, generated files remain in the task directory.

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
    students.csv
    tasks/
        task-1.md
        task-2.md
        task-3.md
```

All files in the tasks directory are treated as tasks, except generated output and audit files, including:
- `assigned_tasks.md`
- `assigned_tasks.html`
- `assigned_tasks_audit.json` and its `.sig` file
- `reassigned_tasks.html`
- `reassigned_tasks_audit.json` and its `.sig` file

## Required environment variable

Before running assignment, reassignment, or audit verification, set the audit key. Help and version requests do not require it:

```sh
export TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key"
```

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
task-assigninator assign --students students.csv --tasks ./tasks --output ./results/ordinary
```

For compatibility, both positional assignment forms are supported:

```sh
task-assigninator students.csv tasks
task-assigninator assign students.csv tasks
task-assigninator assign students.csv tasks --output ./results/ordinary
```

### Verify an audit

```sh
task-assigninator verify tasks
```

You can also verify a specific audit file, for example after a reassignment:

```sh
task-assigninator verify tasks/reassigned_tasks_audit.json
```

### Reassign tasks for a resit

Use a new CSV containing the students who need a new task, together with the audit file from the original assignment:

```sh
task-assigninator reassign --students reexam_students.csv --tasks ./tasks --audit ./tasks/assigned_tasks_audit.json
```

Choose a separate output directory for resit results; the original audit can be outside the task directory:

```sh
task-assigninator reassign --students reexam_students.csv --tasks ./tasks --audit ./results/ordinary/assigned_tasks_audit.json --output ./results/reexam
```

The positional reassignment form remains available, including output options: `task-assigninator reassign reexam_students.csv tasks tasks/assigned_tasks_audit.json --output ./results/reexam`.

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

Existing output files are never replaced by default. If any of the three intended artifacts already exists—including only one file of a partial set—the operation fails before changing it. Pass `--force` to replace only the intended regular output files; input CSVs, task files, source audits, symlinks, directories, and unrelated files are protected. For example:

```sh
task-assigninator assign students.csv ./tasks --output ./results/ordinary --force
```

The HTML, audit, and signature are generated in a temporary directory on the destination filesystem before publication. The audit hashes the staged HTML under its final filename; the audit is signed before any final artifact is published. A failure during generation leaves existing outputs untouched. Publication uses per-file filesystem operations and best-effort rollback, not a multi-file atomic transaction. Concurrent processes can still race, and process termination or power loss may leave a partial output set.

If publication fails and rollback is incomplete, the CLI reports the absolute path of a retained recovery directory under the output directory. It contains backups named `.backup-<output filename>` (for example, `.backup-assigned_tasks.html`) and any remaining staged artifacts under their final filenames. The recovery directory is created with local-user-only permissions where supported. Treat it as confidential examination data; manual recovery may be necessary. Do not delete it until recovery is complete or you explicitly decide to discard its contents. Retention provides recovery material but does not guarantee recovery after every filesystem or process failure.

## Security and traceability

- Student numbers are stored as SHA-256 hashes in the audit file.
- The audit payload is signed with HMAC-SHA256 using the key in `TASK_ASSIGNMENT_AUDIT_KEY`.
- The `verify` command validates the signature in the JSON file and, when present, the `.sig` file.

## Common errors

- `Task directory does not exist` — the tasks directory cannot be found.
- `No task files found in directory` — the tasks directory is empty after generated files are excluded.
- `Input CSV must contain a header and at least one student row` — the CSV has no student data.
- `Missing audit key. Set environment variable TASK_ASSIGNMENT_AUDIT_KEY.` — the required environment variable is not set.

## Quick manual check

1. Create a small synthetic `students.csv` with two or three students.
2. Create a `tasks/` directory with a few task files.
3. Set `TASK_ASSIGNMENT_AUDIT_KEY`.
4. Run `assign`.
5. Run `verify`.

If verification reports `OK`, the audit file has not changed since it was generated.

## Web API (Flask)

The existing Flask REST API is in `app.py` and reuses the business logic in `src/task_assigninator/core.py`.

The API continues to call the core with its existing positional arguments and therefore uses the task directory as its output directory. Since overwrite protection is now the default and the API does not expose a force option, a repeated assignment or reassignment that would reuse existing output filenames returns an operational error (currently HTTP 422) until those generated files are managed outside the API. This is an intentional compatibility impact; the API does not silently bypass protection.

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

The app expects a `tasks/` directory in the container with task files. Download links serve files from `tasks/`, such as `assigned_tasks.html`, `assigned_tasks_audit.json`, and `assigned_tasks_audit.sig`.
