# Changelog

All notable changes to Assignment-Inator will be documented here. This changelog does not treat intermediate development iterations as published releases.

## [Unreleased]

### Changed

- Renamed the product, Python distribution and import package, installed command, module invocation, and source-checkout wrapper to Assignment-Inator (`assignment-inator` / `assignment_inator`).
- **Breaking change:** removed the `task-assigninator` command, `task_assigninator` import package, and `task-assigninator.py` wrapper without compatibility aliases; existing installations require the documented manual uninstall/install migration.
- Preserved the existing audit-key environment variable and default key path, audit formats, signatures, and verification of historical audit logs.
- Aligned project instructions and review-artifact exclusions with Smedje Development Practices 0.1.0.
- Restricted default pytest discovery to `tests/` and added a product backlog for deferred improvement candidates.
- Migrated the authoritative repository and active installation references from GitHub to Codeberg while retaining the original GitHub repository as historical provenance.
- Replaced the GitHub Actions workflow with a Woodpecker CI configuration for Python 3.12 and 3.13; hosted Codeberg CI execution remains pending onboarding and verification.
- Updated development and published-release installation guidance to distinguish the unreleased `main` branch from future approved version tags.
- Prepared a hosting migration from Codeberg to `https://github.com/smedje-online/assignment-inator`; Codeberg remains the active host until the product owner completes the cutover.
- Restored GitHub Actions CI for pushes and pull requests targeting `main`, retaining the existing regression, build, distribution-inspection, clean-install, and synthetic CLI checks with read-only permissions and full-SHA action pins. Hosted GitHub Actions verification is pending the hosting cutover.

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
