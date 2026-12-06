# Product Backlog Candidates

These are deferred candidates for product-owner triage, not approved implementation tasks. “Conditional” means the work should be considered only if the stated use is approved. No item below asserts an active incident or production deployment.

## Product decisions requiring clarification

| ID | Candidate | Context or risk | Status | Dependencies or decisions |
|---|---|---|---|---|
| DEC-01 | Decide the future role of the experimental REST API. | The API accepts uploads and exposes assignment-related routes; the product documentation says it is experimental and not part of CLI production readiness. Its deployment and reachability are unknown. | Decision needed before any network exposure. | Product owner defines intended users, deployment boundary, and whether API hardening is in scope. |
| DEC-02 | Decide how Docker should receive assignment files at runtime. | The image currently copies the build context, while `assignments/` is the API default. Excluding that directory without a runtime replacement could break the existing container workflow. | Decision needed before populated-checkout builds or deployment. | Confirm whether Docker remains supported and select a runtime mount/input policy; use synthetic validation only. |
| DEC-03 | Decide whether user-facing CLI/API text remains English or follows the shared guide’s Danish defaults. | CLI help and README are English; localization can affect user expectations, tests, and scripts. | Decision needed; no text change approved. | Identify intended users and resolve the README/user-guide language distinction in the shared guide. |
| DEC-04 | Consider future PyPI or other package-index publication. | `pipx` installation from a tagged Git source is documented; publication creates account, release, and supply-chain obligations. | Optional; not approved or scheduled. | Compare distribution needs and maintenance/security obligations against the current VCS-tag installation. |

## Security improvement candidates

| ID | Candidate | Context or risk | Status | Dependencies or decisions |
|---|---|---|---|---|
| SEC-01 | Add API authentication and authorization if non-local or multi-user access is approved. | No visible authentication gate was identified in the A2 static review; actual deployment is unknown. | Conditional; gate before exposure. | Depends on DEC-01 and an approved threat model and deployment boundary. |
| SEC-02 | Bound API uploads, archive expansion, and temporary-file retention. | Static A2 evidence identified resource and cleanup questions around uploaded files; no runtime or stress testing established exploitability. | Conditional; prioritize before untrusted upload use. | Depends on DEC-01; define limits, ownership, failure cleanup, and retention. |
| SEC-03 | Assess API shared-state and concurrent-request safety. | API handlers share task state; product characterization notes that concurrent writers can race. Multi-operator use is not established. | Conditional; no multi-user guarantee. | Depends on DEC-01 and the approved concurrency requirements. |
| SEC-04 | Review audit-key delivery, permissions, and handling at any API deployment boundary. | The CLI documents local key controls; API secret handling has not been assessed in a real deployment. | Conditional; assess before API exposure. | Depends on DEC-01; use the deployment’s approved secret mechanism and test logs/access. |
| SEC-05 | Decide whether symlink targets are permitted in assignment directories. | File discovery follows symlinks; current characterization covers collision checks but does not establish a product policy for untrusted task directories. | Deferred for the local single-operator CLI. | Revisit if task directories are untrusted or the threat model changes; define behavior before changing it. |
| SEC-06 | Assess dependency advisories and maintenance status if the REST API remains supported. | Flask and Gunicorn are API dependencies; no A3 vulnerability scan was performed and no known vulnerability is asserted here. | Conditional; assessment only until API support is decided. | Depends on DEC-01; use an approved review process before an API release. |

## Functional improvement candidates

| ID | Candidate | Context or risk | Status | Dependencies or decisions |
|---|---|---|---|---|
| FUN-01 | Make API task replacement validated and recoverable before replacing existing tasks. | The A2 static review identified that current replacement is not transactional; the API is experimental and no deployment use is established. | Conditional on retaining the API. | Depends on DEC-01; specify failure and rollback behavior and add focused tests before implementation. |
| FUN-02 | Improve discoverability of optional artifact verification if users misunderstand signature-only verification. | Signature-only verification is the documented default; explicit paths enable CSV, task, HTML, and source-audit checks. No user confusion is demonstrated. | Retain current behavior; revisit only with concrete user evidence. | Gather user feedback before proposing behavior or documentation changes. |

## Technical improvement candidates

| ID | Candidate | Context or risk | Status | Dependencies or decisions |
|---|---|---|---|---|
| TECH-01 | Reassess core-module maintainability only when a concrete change makes current responsibilities difficult to test or review. | Existing CLI/core separation and tests provide a usable boundary; module size alone is not evidence of a defect. | Deferred; no refactor approved. | Revisit against a specific maintenance need and preserve audit and assignment compatibility. |

## Historical data context

The product owner has historically stated that only synthetic data was used during development. Existing demo and test documentation also identifies synthetic examples. This is a recorded historical statement, not independent verification of every Git object or every historical artifact; this backlog entry does not reopen a completed historical privacy assessment or assert that real data was present.
