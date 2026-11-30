# Characterized behavior and limitations

The tests in this directory characterize the extracted core and the standalone CLI compatibility wrapper. They use synthetic CSV records and task files in pytest temporary directories; no repository student, task, or assignment data is used.

## Observed behavior

- Ordinary assignment uses shuffled rounds: each complete round consumes every task once, so assignment counts differ by at most one. Random outcomes are deliberately not asserted.
- Reassignment excludes each student's previous task and greedily selects among the currently least-used eligible tasks. The tests do not claim a globally optimal distribution when students have different eligibility sets.
- Ordinary assignment and reassignment reject duplicate student identifiers using the existing SHA-256 identity semantics. Distinct identifiers with identical names remain valid.
- The CSV reader accepts ragged rows: absent cells become empty values and additional cells are ignored by the student loader. It supports UTF-8/BOM and CP1252 input.
- Task discovery excludes the known generated filenames but otherwise treats regular files as tasks.
- HTML output escapes student values, task names, and the report title.
- Audit verification authenticates canonicalized JSON content with HMAC-SHA256. A sidecar signature is checked when present, but a correctly signed audit without a sidecar is accepted. Audit data includes hashes of the CSV, task files, HTML, and assignment list.
- Successful assignment and reassignment exit 0; failed verification exits 2.

## CLI behavior updates (Iteration 4)

- The CLI now uses `argparse`; global and subcommand help exit 0, version reporting exits 0, and invocation without a command exits 2. Help and version do not require the audit key.
- The preferred assignment/reassignment forms use named options, while all previously supported positional forms remain covered by regression tests.
- Compared with the pre-Iteration 4 CLI, help no longer prints the old manual usage text or exits 1. Failed audit verification now writes its `FAILED` message to stderr rather than stdout. Operational/domain errors use stderr and exit 1; invalid arguments use stderr and exit 2.

## Technical debt and design limitations

- **TD-001 (resolved in Iteration 5A):** Ordinary assignment rejects duplicate student identifiers before assignment generation or output changes, using the same hashed identity check as reassignment. Tests cover identical and differing names, preservation of existing outputs, and distinct identifiers with identical names.
- **TD-002 (resolved in Iteration 5A):** `generate_assignments` rejects negative student counts and positive counts with an empty task pool, and returns an empty list for zero students. The positive-count/empty-pool regression test runs in a subprocess with a two-second timeout to bound the original non-terminating behavior.
- Reassignment is a greedy strategy, not a global optimizer. This is a design limitation rather than a demonstrated violation of the current strategy.
- Assignment and reassignment validate the required audit key before creating or modifying output files. Tests cover missing and empty keys and both absent and pre-existing outputs.
- **TD-003 (unresolved):** Audit verification authenticates the signed audit content but does not independently reopen and re-hash the original CSV, task files, or HTML during a later `verify` invocation.

## Deferred CLI observations (Iteration 5D)

- Repeated named CLI options are accepted.
- `argparse` accepts abbreviated options.
- Package version discovery occurs eagerly when constructing the argument parser.

## Signed legacy audit fixture

`fixtures/legacy_audit_v1.json` is a static version-1 audit generated once through the unchanged production `assign_tasks` implementation at baseline commit `c33516f49dba777e4697897c0710c91e85317046`. It contains only synthetic student/task data and is signed with the explicit test-only audit key configured in `tests/conftest.py`; tests verify this committed fixture and a modified temporary copy without regenerating or re-signing it.

## Not covered

- Flask REST API and Docker behavior remain outside the test scope for this core/CLI extraction.
- Tests do not exercise every recognized CSV header alias, every malformed quoting case, missing/corrupt audit JSON syntax, filesystem permission failures, or concurrent CLI runs.
- Audit verification validates its signature and optional sidecar; it does not independently revalidate the original artifact hashes (TD-003).
