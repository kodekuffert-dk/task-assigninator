# Changelog

All notable changes to Task Assigninator will be documented here. This changelog does not treat intermediate development iterations as published releases.

## [Unreleased]

### Changed

- Aligned project instructions and review-artifact exclusions with Smedje Development Practices 0.1.0.
- Restricted default pytest discovery to `tests/` and added a product backlog for deferred improvement candidates.

## [1.0.0] - 2026-12-01

First stable release of Task Assigninator as a standalone, installable Python CLI application.

### Added

- Randomized ordinary assignment with balanced rounds, HTML reports, and signed audit logs.
- Reassignment that avoids each student's previous assignment and uses greedy load balancing.
- Signature verification and opt-in integrity checks for CSV, assignment files, HTML reports, and source-audit linkage.
- Standalone, installable Python CLI, local audit-key file support, and safe key initialization.
- Separate output directories, default overwrite protection, explicit force replacement, staged publication, and recovery preservation after incomplete rollback.
- Synthetic demonstration data, regression tests, CI workflow, and user/developer documentation.

### Changed

- Transitioned from the original standalone Python script to the `task-assigninator` installable CLI package, retaining a source-checkout compatibility wrapper.
- Standardized the CLI assignment-directory option as `--assignments`; the previous `--tasks` CLI option is intentionally not accepted. Historical audit field names and serialization remain unchanged.

### Security

- Added input validation, owner-only local audit-key initialization, private permissions for newly generated confidential artifacts, and explicit verification of supplied artifacts.

### Documentation

- Added Linux Mint installation guidance, an isolated synthetic demo workflow, the CLI and input-format reference, security and recovery notes, and developer/CI instructions.
