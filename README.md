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

- Python 3.9 or later (recommended)
- No external packages for the standalone CLI

For the preserved web API:
- Flask and Gunicorn (installed from `requirements.txt`)
- Docker (if you want to run the API in a container)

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

Before running the script, set a key for audit signing:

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

### Assign tasks

```sh
python3 task-assigninator.py assign students.csv tasks
```

The backward-compatible command form is also supported:

```sh
python3 task-assigninator.py students.csv tasks
```

The source-layout package can also be invoked when `src/` is on the Python module search path:

```sh
PYTHONPATH=src python3 -m task_assigninator assign students.csv tasks
```

### Verify an audit

```sh
python3 task-assigninator.py verify tasks
```

You can also verify a specific audit file, for example after a reassignment:

```sh
python3 task-assigninator.py verify tasks/reassigned_tasks_audit.json
```

### Reassign tasks for a resit

Use a new CSV containing the students who need a new task, together with the audit file from the original assignment:

```sh
python3 task-assigninator.py reassign reexam_students.csv tasks tasks/assigned_tasks_audit.json
```

In this mode:
- the task pool must be the same as for the original assignment,
- the original audit file is verified first,
- each student receives a new task from the same pool, and
- no student can receive the task they were assigned previously.

Successful verification is reported as `OK`; failed verification is reported as `FAILED` and exits with status 2.

## Output

The script writes the following files to the tasks directory:

- `assigned_tasks.html` — an HTML table with student number, name, and task
- `assigned_tasks_audit.json` — audit information about the input, output, and assignments, including an HMAC-SHA256 signature field
- `assigned_tasks_audit.sig` — the signature in a separate file

For `reassign`, it writes instead:

- `reassigned_tasks.html` — an HTML table with the new assignments
- `reassigned_tasks_audit.json` — audit information about the input, output, new assignments, and reference to the original audit file
- `reassigned_tasks_audit.sig` — the signature in a separate file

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
