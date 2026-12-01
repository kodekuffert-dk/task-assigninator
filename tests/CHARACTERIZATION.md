# Characterized behavior and limitations

The tests in this directory characterize the extracted core and the standalone CLI compatibility wrapper. They use synthetic CSV records and task files in pytest temporary directories; no repository student, task, or assignment data is used.

## Observed behavior

- Ordinary assignment uses shuffled rounds: each complete round consumes every task once, so assignment counts differ by at most one. Random outcomes are deliberately not asserted.
- Reassignment excludes each student's previous task and greedily selects among the currently least-used eligible tasks. The tests do not claim a globally optimal distribution when students have different eligibility sets.
- Ordinary assignment and reassignment reject duplicate student identifiers using the existing SHA-256 identity semantics. Distinct identifiers with identical names remain valid.
- The CSV reader accepts ragged rows: absent cells become empty values and additional cells are ignored by the student loader. It supports UTF-8/BOM and CP1252 input.
- Task discovery excludes the known generated filenames but otherwise treats regular files as tasks. It scans only direct files; output staging directories are not included in the pool. Assignment and reassignment reject student CSVs, source audits, present source-audit signature sidecars, and selected explicit/default audit keys if they would otherwise be discovered as tasks. Collision checks cover normalized paths, symbolic links, and hard links.
- HTML output escapes student values, task names, and the report title.
- Audit verification authenticates canonicalized JSON content with HMAC-SHA256. A sidecar signature is checked when present, but a correctly signed audit without a sidecar is accepted. Audit data includes hashes of the CSV, task files, HTML, and assignment list.
- Signature-only `verify` remains the default. Optional explicit artifact paths verify CSV, task-directory contents, HTML, and source-audit hashes after HMAC verification; omitted artifact types are identified as not checked.
- Key sources resolve in order: explicit `--key-file`, `TASK_ASSIGNMENT_AUDIT_KEY`, then the XDG/home default key file. `XDG_CONFIG_HOME` is used only when absolute; unset, empty, or relative values select the home config path. Key-file bytes are UTF-8 with at most one final LF/CRLF removed; environment-variable encoding remains exact UTF-8 without trimming.
- The selected key-file path is protected from output replacement, including with `--force`, and its location is resolved once alongside the signing bytes. Output path aliases are compared after path resolution. The public `get_audit_hmac_key()` continues to return only the signing bytes.
- Existing audit key permissions are not silently changed. On Linux, users should restrict pre-existing key files to owner-only access (for example, `chmod 600`) and keep them outside the task directory.
- `init-key` writes 256 random bits as 64 lowercase hexadecimal characters and a newline, using exclusive creation, mode `0600` files, and owner-only newly created configuration directories where supported.
- CSV bytes used for parsing are also the bytes hashed in the audit. Reassignment verifies, parses, and hashes one source-audit byte snapshot. Task files are SHA-256 hashed in streaming chunks at operation start and checked again before publication; explicit task and HTML artifact verification also streams hashes. Observable task changes abort publication, but concurrent modification after that check remains possible.
- Newly generated HTML, JSON audit, and signature files are private from creation (`0600` on Linux); existing historical artifact permissions are not changed.
- Non-empty student records with empty or whitespace-only student numbers are rejected before assignment outputs are created or modified.
- Successful assignment and reassignment exit 0; failed verification exits 2.

## CLI behavior updates (Iteration 4)

- The CLI now uses `argparse`; global and subcommand help exit 0, version reporting exits 0, and invocation without a command exits 2. Help and version do not require the audit key.
- The preferred assignment/reassignment forms use named options, while all previously supported positional forms remain covered by regression tests.
- Compared with the pre-Iteration 4 CLI, help no longer prints the old manual usage text or exits 1. Failed audit verification now writes its `FAILED` message to stderr rather than stdout. Operational/domain errors use stderr and exit 1; invalid arguments use stderr and exit 2.

## CLI hardening (Iteration 5D)

- Named options that accept one value are rejected when repeated, including when repeated values are identical and when written with `--option=value`. These parse errors exit 2 before command execution; repeated boolean flags retain standard `argparse` behavior.
- Abbreviated options are disabled on the main parser and all subparsers. Explicit short help `-h` remains supported.
- The assignment-directory option is `--assignments` for assignment, reassignment, and optional artifact verification; the former `--tasks` option is rejected with exit code 2. Positional assignment-directory forms remain supported, and the directory name itself is unrestricted.
- Package version discovery is lazy: only `--version` reads installed distribution metadata or the source-checkout `pyproject.toml` fallback. Help and ordinary command dispatch do not depend on version discovery.
- Assignment and reassignment reject the current student CSV, source audit, present source-audit `.sig` sidecar, or selected audit key when the same file is discovered in the task directory, including normalized path aliases, symlinks, and hard links. Rejection occurs before task snapshots or generated outputs.
- The task directory should contain examination tasks only, aside from the explicitly excluded generated filenames. Other direct regular files remain eligible tasks; arbitrary files are not automatically classified or excluded.

The root `tasks/` directory was renamed to `assignments/` for the preserved API/Docker default. Synthetic demonstration CSVs and copies of the three example task files live under `demo/`; the standalone CLI continues to accept any assignment directory path.

## Output management (Iteration 5B)

- Assignment and reassignment accept an optional output directory; without one, generated artifacts remain in the task directory and keep their existing filenames.
- An output directory is created when missing. The task directory remains the source for task discovery and audit task hashes, even when generated files go elsewhere.
- By default, any existing intended output artifact rejects the operation, including partial output sets. `--force` replaces only regular files at the three intended generated paths; symlink/directory targets and collisions with the CSV, discovered task files, or reassignment source audit are rejected.
- HTML, audit JSON, and signature are generated in a same-filesystem temporary staging directory. Audit HTML hash and filename metadata refer to the staged HTML using the final filename. The signature is generated before publication.
- Non-force publication uses no-clobber file creation and rechecks targets before publishing. If a later artifact cannot be published, already-published files are rolled back best-effort. Forced operations save existing outputs in staging before replacement and restore them on recoverable publication failures.
- This is not a multi-file atomic transaction. Concurrent processes can race; termination or power loss may leave a partial output set. Successful publication, generation failure, and successful rollback remove staging directories. If rollback is incomplete, the staging directory is preserved and its absolute path is reported on stderr; backups use `.backup-<original output filename>`, while remaining staged artifacts retain their final filenames. Treat preserved recovery material as confidential examination data, perform manual recovery if needed, and delete it only after successful recovery or an explicit decision to discard it. Recovery is not guaranteed under all filesystem failures.
- Existing REST API callers remain callable with their prior positional arguments and use the task directory by default. Because the API does not expose `force`, a repeated assignment/reassignment with existing output names is rejected and currently becomes an HTTP 422 operational error.

## Technical debt and design limitations

- **TD-001 (resolved in Iteration 5A):** Ordinary assignment rejects duplicate student identifiers before assignment generation or output changes, using the same hashed identity check as reassignment. Tests cover identical and differing names, preservation of existing outputs, and distinct identifiers with identical names.
- **TD-002 (resolved in Iteration 5A):** `generate_assignments` rejects negative student counts and positive counts with an empty task pool, and returns an empty list for zero students. The positive-count/empty-pool regression test runs in a subprocess with a two-second timeout to bound the original non-terminating behavior.
- Reassignment is a greedy strategy, not a global optimizer. This is a design limitation rather than a demonstrated violation of the current strategy.
- Assignment and reassignment validate the required audit key before creating or modifying output files. Tests cover missing and empty keys and both absent and pre-existing outputs.
- **TD-003 (resolved in Iteration 5C):** `verify` can independently hash explicitly supplied CSV, task directory, HTML, and source-audit artifacts after authenticating the audit. Signature-only verification remains the default and does not check artifacts that were omitted.
- Audit input consistency uses single byte snapshots for CSV and source audit, and a pre-publication task recheck. Filesystem races remain possible, especially for task changes after the final recheck; this is not a lock or transaction guarantee.
- Audit records and reports retain student names, and hashes of student numbers are not necessarily anonymous. Keys and all examination artifacts require confidential storage.

## Signed legacy audit fixture

`fixtures/legacy_audit_v1.json` is a static version-1 audit generated once through the unchanged production `assign_tasks` implementation at baseline commit `c33516f49dba777e4697897c0710c91e85317046`. It contains only synthetic student/task data and is signed with the explicit test-only audit key configured in `tests/conftest.py`; tests verify this committed fixture and a modified temporary copy without regenerating or re-signing it.

## Not covered

- Flask REST API and Docker behavior remain outside the test scope for this core/CLI extraction.
- Tests do not exercise every recognized CSV header alias, every malformed quoting case, every unreadable-filesystem scenario, concurrent CLI runs, process termination, or power loss.
- Artifact checks use explicitly supplied paths and do not prove examination correctness or fairness. They do not prevent all filesystem races or guarantee safe state against concurrent writers.
