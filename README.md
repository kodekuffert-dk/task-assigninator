# Assignment-Inator

Assignment-Inator is a standalone command-line application for randomized, auditable allocation of examination assignments to students. It reads a student CSV and assignment files, produces an HTML report and signed audit log, and can verify the audit signature and explicitly supplied input and output artifacts.

Ordinary allocation shuffles assignment files in rounds, using each available assignment once before reusing any. Reassignment uses the original audit to ensure a student does not receive their previous assignment and applies a greedy balancing strategy. These mechanisms do not establish that an examination was fair or that reassignment is globally optimal.

The standalone CLI targets local, single-operator use and has no third-party runtime dependencies. The separate REST API is preserved for future development and is not part of the CLI production-readiness assessment. Assignment-Inator is distributed under the [MIT License](LICENSE); see the [changelog](CHANGELOG.md) for the first-release scope.

## Installation

The standalone CLI requires Python 3.12 or newer. It has no third-party runtime dependencies; Flask, Gunicorn, and Docker are only relevant to the experimental REST API described below.

### Install pipx on Linux Mint

Install the distribution package and make sure pipx's application directory is on your `PATH`:

```sh
sudo apt update
sudo apt install pipx
pipx ensurepath
```

Open a new shell after `pipx ensurepath` if the command is not yet available.

### Install the CLI

This iteration prepares a hosting migration from Codeberg to `https://github.com/smedje-online/assignment-inator`; the cutover is not complete, and Codeberg remains the current host until the product owner completes it. Once the cutover is complete, clone the development branch over HTTPS and install its checkout:

```sh
git clone https://github.com/smedje-online/assignment-inator.git
cd assignment-inator
pipx install .
```

For SSH cloning after cutover, use `git@github.com:smedje-online/assignment-inator.git`. After cutover, to install the target `main` branch directly without first cloning it:

```sh
pipx install "git+https://github.com/smedje-online/assignment-inator.git@main"
```

The `main` branch is development code, not a published renamed release. The version remains `1.0.0` until a later release is explicitly approved. The historical `v1.0.0` tag identifies the original `task-assigninator` release and does not contain the renamed `assignment-inator` distribution; do not install it as that product. After cutover and after A6 authorizes and publishes a renamed release, install its GitHub source tag with:

```sh
pipx install "git+https://github.com/smedje-online/assignment-inator.git@vX.Y.Z"
```

The migration is from Codeberg, which remains the current host until cutover. The original [GitHub repository](https://github.com/kodekuffert-dk/task-assigninator) is retained as a historical migration reference, not as the migration destination. No PyPI publication is part of this iteration.

### Update, uninstall, and version

```sh
pipx upgrade assignment-inator
pipx uninstall assignment-inator
assignment-inator --version
```

For an installation pinned to a Git tag, select a newer approved tag when one has been published and reinstall that tag with `pipx install --force "git+https://github.com/smedje-online/assignment-inator.git@vX.Y.Z"` after cutover. The version is defined only in `pyproject.toml`; installed metadata is authoritative, and an uninstalled source checkout reads the same value from that file.

### Migrate an existing pipx installation

The renamed package does not upgrade the old `task-assigninator` distribution in place. Wait for an owner-approved renamed release before replacing an operational installation; the development checkout is not a published release. Migrate each machine explicitly:

1. Run `pipx list` and note the existing `task-assigninator` installation source and version.
2. Locate existing user data without displaying key contents. The default audit key remains at `~/.config/task-assigninator/audit.key`, or `$XDG_CONFIG_HOME/task-assigninator/audit.key` when `XDG_CONFIG_HOME` is absolute. An explicitly configured `TASK_ASSIGNMENT_AUDIT_KEY` remains valid.
3. Uninstall only the old application environment with `pipx uninstall task-assigninator`.
4. After the renamed release is approved and published, install it from the documented GitHub tag using the command above. For development from this checkout only, `pipx install .` installs the unreleased renamed distribution.
5. Verify the new command with `assignment-inator --version` and verify a historical audit using its original key, for example `assignment-inator verify /path/to/assigned_tasks_audit.json --key-file ~/.config/task-assigninator/audit.key`.

Uninstalling or renaming the application must not delete, move, copy, regenerate, or overwrite audit keys, configuration directories, assignment data, reports, audit logs, recovery material, or historical artifacts. Do not print or share key contents during migration.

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
assignment-inator init-key --key-file results/demo/audit.key
```

Ordinary assignment writes to its own results directory. First verify only the signature, then explicitly verify the CSV, assignment files, and HTML report:

```sh
assignment-inator assign --students demo/students.csv --assignments demo/assignments --output results/demo/ordinary --key-file results/demo/audit.key
assignment-inator verify results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
assignment-inator verify results/demo/ordinary/assigned_tasks_audit.json --students demo/students.csv --assignments demo/assignments --html results/demo/ordinary/assigned_tasks.html --key-file results/demo/audit.key
```

Reassignment uses a separate results directory and the ordinary audit as its source. Verify the reassignment artifacts and source-audit reference explicitly:

```sh
assignment-inator reassign --students demo/reexam_students.csv --assignments demo/assignments --audit results/demo/ordinary/assigned_tasks_audit.json --output results/demo/reassignment --key-file results/demo/audit.key
assignment-inator verify results/demo/reassignment/reassigned_tasks_audit.json --students demo/reexam_students.csv --assignments demo/assignments --html results/demo/reassignment/reassigned_tasks.html --source-audit results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
```

`init-key` refuses to replace an existing key, and assignment commands refuse to overwrite existing outputs unless `--force` is explicitly supplied. For repeated demos, reuse the existing demo key and select new, unused output directories (for example, `results/demo/ordinary-run-2` and `results/demo/reassignment-run-2`); do not rerun key initialization over an existing key or use `--force` for this walkthrough.

## CLI reference

Use the installed `assignment-inator` command, the source-checkout script `python3 assignment-inator.py`, or `python -m assignment_inator` when the `src` directory is on `PYTHONPATH`. The script works directly from an unrelated working directory without installing the package or setting `PYTHONPATH`. The named-option forms below are preferred. Run `assignment-inator --help` or append `--help` to any subcommand for the current full help text.

### Global options

| Option | Meaning |
| --- | --- |
| `-h`, `--help` | Show global or command-specific help and exit successfully. |
| `--version` | Print the installed version, or the `pyproject.toml` version from an uninstalled source checkout. |

### Commands and options

| Command | Required arguments | Optional arguments |
| --- | --- | --- |
| `assign` | `--students CSV_FILE`, `--assignments DIRECTORY` | `--output DIRECTORY`, `--force`, `--key-file FILE` |
| `reassign` | `--students CSV_FILE`, `--assignments DIRECTORY`, `--audit JSON_FILE` | `--output DIRECTORY`, `--force`, `--key-file FILE` |
| `verify` | `ASSIGNMENTS_OR_JSON` (directory or audit file) | `--key-file FILE`, `--students FILE`, `--assignments DIRECTORY`, `--html FILE`, `--source-audit FILE` |
| `init-key` | None | `--key-file FILE` (otherwise the default local key path) |

For example:

```sh
assignment-inator assign --students students.csv --assignments ./assignments
assignment-inator reassign --students resit.csv --assignments ./assignments --audit ./results/assigned_tasks_audit.json
assignment-inator verify ./results/assigned_tasks_audit.json --students students.csv --assignments ./assignments --html ./results/assigned_tasks.html
assignment-inator init-key --key-file ~/.config/task-assigninator/audit.key
```

`assign` and `reassign` also accept their complete positional forms; the original shorthand `assignment-inator FILE.csv DIRECTORY` remains supported. `verify` accepts either an audit file or a directory containing the default ordinary audit. For assignment and reassignment, choose either the complete positional input form or the complete named required-input form; do not mix the two:

```text
assignment-inator FILE.csv DIRECTORY [--output DIRECTORY] [--force] [--key-file FILE]
assignment-inator assign FILE.csv DIRECTORY [--output DIRECTORY] [--force] [--key-file FILE]
assignment-inator reassign FILE.csv DIRECTORY AUDIT.json [--output DIRECTORY] [--force] [--key-file FILE]
assignment-inator verify DIRECTORY_OR_AUDIT.json [verification options]
```

Single-value options, including all verification artifact paths, may appear only once. Repeated values are rejected even when identical, and option abbreviations are disabled; the explicit `-h` short option remains supported. The `--tasks` option is not accepted; use `--assignments`.

Successful operations, help, version output, summaries, and successful verification use stdout. Argument errors, operational errors, and failed verification use stderr. Exit status is `0` for success/help/version, `1` for operational or domain errors, and `2` for invalid arguments or audit/artifact integrity failure. Help and version do not require a key or input files.

## Input formats

Student CSV files must use a semicolon delimiter and a header row. The reader tries UTF-8 with BOM, UTF-8, then Windows-1252. Recognized headers are matched after trimming and lowercasing: student-number names include `nummer`, `studentnr`, `studienummer`, `nr`, `id`, and `number`; name headers include `navn`, `name`, `fulde navn`, and `full name`. If no recognized header is found, the first column is used for the student number and the second column, when present, for the name. Field values are trimmed. Completely empty rows are ignored; non-empty records require a non-blank student number, and duplicate student numbers are rejected. Identifiers need not be numeric.

Example:

```csv
nummer;navn
12345;Synthetic Student One
12346;Synthetic Student Two
```

The CLI accepts arbitrary assignment directory names. Task discovery considers every direct regular file in that directory; there is no extension allowlist or general file classifier. Keep it limited to examination assignment files, apart from explicitly excluded legacy generated artifacts (`assigned_tasks.md`, the ordinary and reassignment HTML/audit/signature filenames). Assignment and reassignment reject a student CSV, source audit, present source-audit signature sidecar, or selected key file if it aliases a discovered assignment file by normalized path, symlink, or hard link. Keep these inputs and the key outside the assignment directory.

The `demo/` directory contains synthetic example CSVs and assignments. Historical generated result files were removed from the current tracked tree, but their presence in earlier Git commits is not removed by that cleanup; Git history has not been rewritten.

## Audit key management

The audit key is resolved once at the beginning of each assignment, reassignment, or verification operation. The source precedence is:

1. A key file supplied with `--key-file FILE`.
2. `TASK_ASSIGNMENT_AUDIT_KEY`, if set (an explicitly empty value is an error).
3. The default local key file: `$XDG_CONFIG_HOME/task-assigninator/audit.key` when `XDG_CONFIG_HOME` is an absolute path, or `~/.config/task-assigninator/audit.key` when it is unset, empty, or relative.

If an explicitly selected key file cannot be read, is not a regular file, is invalid, or is empty, the operation fails without falling back. The `--key-file` option is supported by `assign`, `reassign`, and `verify`:

```sh
assignment-inator assign --students demo/students.csv --assignments ./demo/assignments --output ./results/demo/ordinary --key-file results/demo/audit.key
assignment-inator reassign --students demo/reexam_students.csv --assignments ./demo/assignments --audit ./results/demo/ordinary/assigned_tasks_audit.json --output ./results/demo/reassignment --key-file results/demo/audit.key
assignment-inator verify ./results/demo/ordinary/assigned_tasks_audit.json --key-file results/demo/audit.key
```

Key files are UTF-8 text. The UTF-8 bytes of the text are the HMAC key; at most one final LF or CRLF line ending is removed. Environment-variable values retain their legacy behavior: their UTF-8 bytes are used exactly, without newline trimming. To migrate an existing environment key, save its exact value as UTF-8 text, adding one final newline if desired; if the value itself ends in a newline, add an additional newline so the original final newline remains part of the key.

For new installations, create a random key without displaying its contents:

```sh
assignment-inator init-key
assignment-inator init-key --key-file /secure/path/audit.key
```

`init-key` generates 256 bits of secure random data, stores it as 64 lowercase hexadecimal characters plus a newline, creates missing configuration directories with owner-only permissions where supported, and creates the file with mode `0600` on Linux. It never replaces an existing file or follows a symbolic-link target. It does not impose a new strength requirement on legacy keys. Keep secure backups of keys: losing a key prevents verification of audit logs signed with it, while compromise may permit creation of forged audit signatures. Keys are not automatically generated or rotated.

Existing key files are not silently chmodded, so group/world-readable legacy keys remain usable but may be exposed to other local accounts. Restrict an existing key on Linux with `chmod 600 /path/to/audit.key` and keep its parent configuration directory private; review ownership and permissions before relying on the key.

The existing environment-variable mechanism remains supported for API and legacy callers:

```sh
export TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key"
```

The `TASK_ASSIGNMENT_AUDIT_KEY` environment variable and the historical `task-assigninator` default key directory are intentionally retained for compatibility. The XDG and home paths above remain the only default key locations; the rename does not add a fallback directory or migrate existing keys. Internal output staging directories named `.task-assigninator-*` and the experimental API upload directory `/tmp/task-assigninator-uploads` are also intentionally unchanged.

Help and version requests do not require a key.

## Assignment and reassignment

For ordinary assignment, the CLI uses the cryptographically secure `secrets.SystemRandom` generator to shuffle assignment files in rounds. Each assignment is used once per round before reuse, so allocation counts differ by at most one when every student receives one assignment.

Reassignment reads and verifies the original audit first. Each eligible student is excluded from their previous assignment, then the implementation greedily selects among currently least-used eligible assignments and randomizes ties. This is a local balancing strategy, not a globally optimal allocation algorithm. Reassignment cannot be completed for a student if there is no eligible alternative (for example, when the pool has only one assignment).

The named command forms and a complete synthetic ordinary-assignment/reassignment example are shown in [CLI reference](#cli-reference) and [Quick Start with Demo Data](#quick-start-with-demo-data).

## Audit verification

By default, `verify` authenticates the audit signature and checks its `.sig` sidecar when present; signature-only verification does not check the original artifacts. Supply only the files and directories you want checked:

- `--students FILE` compares the supplied CSV with the authenticated input hash.
- `--assignments DIRECTORY` checks assignment filenames and contents, including missing, modified, or unexpected files.
- `--html FILE` checks the supplied generated report against its authenticated hash.
- `--source-audit FILE` checks the supplied source-audit link when the audit records one (for reassignment verification).

The audit HMAC is verified before its hashes or metadata are trusted. Verification uses explicitly supplied artifact locations rather than paths read from the audit. Output identifies checks performed and checks omitted; successful verification establishes that the checked bytes match the authenticated hashes, not that assignments were correct, fair, or conducted as intended. A failed signature or integrity check returns status `2`; an operational problem such as an unavailable explicit file or key returns status `1`.

## Output management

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
assignment-inator assign demo/students.csv ./demo/assignments --output ./results/demo/ordinary --force --key-file results/demo/audit.key
```

The HTML, audit, and signature are generated in a temporary directory on the destination filesystem before publication. The audit hashes the staged HTML under its final filename; the audit is signed before any final artifact is published. A failure during generation leaves existing outputs untouched. Publication uses per-file filesystem operations and best-effort rollback, not a multi-file atomic transaction. Concurrent processes can still race, and process termination or power loss may leave a partial output set.

If publication fails and rollback is incomplete, the CLI reports the absolute path of a retained recovery directory under the output directory. It contains backups named `.backup-<output filename>` (for example, `.backup-assigned_tasks.html`) and any remaining staged artifacts under their final filenames. The recovery directory is created with local-user-only permissions where supported. Treat it as confidential examination data; manual recovery may be necessary. Do not delete it until recovery is complete or you explicitly decide to discard its contents. Retention provides recovery material but does not guarantee recovery after every filesystem or process failure.

## Security and privacy

- Student numbers are stored as SHA-256 hashes in the audit file.
- Audit payloads are signed with HMAC-SHA256 using the resolved key source.
- HMAC verification requires the shared secret and does not provide non-repudiation. A valid signature does not independently prove that an examination was conducted correctly or fairly.
- Audit logs and generated reports contain personal data, including student names; hashed student identifiers are not necessarily anonymous.
- Store and back up keys securely. Do not commit keys, audit logs, reports, examination inputs, or recovery directories to public repositories.
- CSV contents are read once and the exact byte snapshot used for parsing is hashed. Reassignment parses, verifies, and hashes the same source-audit byte snapshot. Task files and generated HTML use streaming SHA-256 hashing rather than loading whole files into memory; task contents are hashed at operation start and checked again before publishing, and observable changes abort publication. Concurrent filesystem changes after the final check cannot be completely prevented.
- Explicit artifact verification authenticates the audit before using its hashes or metadata. Signature-only verification remains available, but does not check original input/output files.
- The CLI is intended for a local, single-operator workflow. File permissions do not encrypt artifacts or defend against the file owner, privileged users, all filesystem races, or concurrent output writers.

## Common errors

- `Task directory does not exist` — the tasks directory cannot be found.
- `No task files found in directory` — the tasks directory is empty after generated files are excluded.
- `Input CSV must contain a header and at least one student row` — the CSV has no student data.
- `Missing audit key` — no explicit key file, environment key, or default key file is available.
- `Student number cannot be empty or whitespace-only` — a non-empty CSV record has no usable student number.

## Development and validation

The source layout separates the standalone CLI and business logic from its interfaces:

```text
assignment-inator.py              # source-checkout script entry point
src/assignment_inator/
    __init__.py
    __main__.py
    cli.py
    core.py                        # standard-library business logic
tests/                             # synthetic regression suite and legacy fixture
```

Set up an isolated development environment and run the complete suite:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -ra
```

The `dev` extra in `pyproject.toml` is authoritative and contains pytest. `requirements-dev.txt` remains a compatibility helper for the same extra. To build a wheel and source distribution locally, install the build frontend in the environment and run:

```sh
python -m pip install build
python -m build --wheel --sdist
```

The `.github/workflows/ci.yml` workflow is prepared to run the regression suite, inspect wheel and source-distribution contents and metadata, install the wheel in a clean environment, and smoke-test the installed CLI on Python 3.12 and 3.13 for pushes and pull requests targeting `main`. Hosted GitHub Actions verification is pending the hosting cutover; local validation does not constitute a hosted workflow run. Shared development and review practices are maintained in [Smedje Development Practices](https://github.com/smedje-online/development-practices); product-specific constraints and the approved reference revision are recorded in [AGENTS.md](AGENTS.md). Keep unpacked review-package snapshots out of the active repository and test-discovery paths.

## Experimental REST API and Docker

The existing Flask REST API in `app.py` and its Docker configuration are preserved for future development. The standalone CLI does not require Flask, Gunicorn, or Docker; the API is not covered by the CLI production-readiness assessment. Further security, concurrency, and integration work is required before exposing it as a production service.

The API reuses `src/assignment_inator/core.py` and defaults to the root `assignments/` directory. Since overwrite protection is now the default and the API does not expose a force option, a repeated assignment or reassignment that would reuse existing output filenames returns an operational error (currently HTTP 422). The API does not silently bypass protection.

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

### Run the web API in Docker

Build the image:

```sh
docker build -t assignment-inator-web .
```

Start the container:

```sh
docker run --rm -p 8000:8000 -e TASK_ASSIGNMENT_AUDIT_KEY="your-secret-key" assignment-inator-web
```

Then open `http://localhost:8000`.

The app expects an `assignments/` directory in the container with task files. Download links serve files from `assignments/`, such as `assigned_tasks.html`, `assigned_tasks_audit.json`, and `assigned_tasks_audit.sig`. Override the directory with the `TASKS_DIR` environment variable if needed.
