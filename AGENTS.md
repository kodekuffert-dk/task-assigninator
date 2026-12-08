# Project guidelines

- Use Python.
- Use PyCharm and Junie as the development environment.
- Use `argparse` for the CLI.
- Use `pytest` for automated testing.
- Treat `pyproject.toml` as the authoritative packaging and project configuration.
- Support installation through `pipx`.
- Treat Linux Mint as the primary target platform.
- Keep business logic independent of its interfaces.
- Preserve backward compatibility with existing audit logs.
- Preserve existing assignment and reassignment behavior.
- Avoid unnecessary dependencies and premature abstractions.
- Work in small, independently verifiable iterations.
- Do not introduce unrelated changes.
- Use English for source code, comments, and technical documentation.

## Shared development practices

The authoritative common development and review practices for Smedje projects are maintained in [Smedje Development Practices](https://github.com/smedje-online/development-practices). This project adopts the approved documentation version **0.1.0 (unreleased)** at commit `8fbdf8813620f4268da7379f9aea33dcac2aa26d` (repository URL: `https://github.com/smedje-online/development-practices`). The shared guide, not this file, is the source of common practices.

The applicable approved reference must be available to the implementation assistant before work begins. If it cannot be accessed or its approved version cannot be established, report that limitation to the product owner; do not invent, infer, or assume its requirements. The sibling checkout at `../../development-practices` is a local convenience only, not a runtime or build dependency.

## Product-specific constraints

- The hosting migration destination is `https://github.com/smedje-online/assignment-inator`; until the product owner completes the cutover, Codeberg remains the current source. The original `https://github.com/kodekuffert-dk/task-assigninator` repository is retained as a historical migration reference, not as the destination.
- Assignment-Inator is a Python 3.12+ command-line application for local, single-operator randomized examination assignment. `src/assignment_inator/cli.py` owns the `argparse` interface; `src/assignment_inator/core.py` contains CLI-independent assignment, reassignment, audit, and artifact logic; `assignment-inator.py` is the source-checkout script entry point.
- Preserve existing CLI command/argument behavior, assignment and reassignment semantics, audit formats, and backward compatibility with historical audit logs. The preferred assignment option is `--assignments`; existing supported positional forms are also covered by regression tests.
- Keep business logic independent of interfaces. Do not add dependencies or abstractions without a concrete need.
- The standalone CLI is the supported local workflow. The Flask REST API in `app.py` and its Docker configuration are experimental and are not part of the CLI production-readiness assessment. Do not imply that the API is ready for network or production exposure.
- Treat student records, assignment files, reports, audit logs, recovery material, and audit keys as confidential. Do not put real examination data, keys, or credentials in Git, logs, or review artifacts. Tests and documented demo inputs use synthetic data.
- The product README is the operational reference for installation, CLI usage, security/privacy boundaries, audit verification, recovery, and experimental API limitations. Keep technical documentation in English; user-facing language changes require an explicit product decision.
- `pyproject.toml` is authoritative for package metadata and dependencies. Preserve pipx installation and the Linux Mint target. The development suite is run with `python3.12 -m pytest -ra` from the repository root; relevant CLI help/version smoke checks are `python3 assignment-inator.py --help` and `python3 assignment-inator.py --version`. `.github/workflows/ci.yml` mirrors the regression, distribution, clean-install, and CLI smoke checks on Python 3.12 and 3.13 for pushes and pull requests targeting `main`; hosted GitHub Actions verification is pending the hosting cutover.

## Iteration and review handoff

- Follow the shared guide's iteration levels, scope/acceptance, testing, review, and owner-acceptance practices without duplicating them here. Keep this file limited to product-specific constraints and handoff details.
- Before implementation, identify the iteration baseline and inspect for unrelated changes. Do not overwrite or incorporate unrelated developer work; raise scope changes for product-owner approval.
- Place review packages under the root `/review/` directory, using `review/iteration-N-review.zip` for the first package and `review/iteration-N-review-r2.zip` for a later revision. Never overwrite an earlier package. Keep temporary staging outside repository test-discovery paths and do not leave unpacked source or test snapshots in `review/`.
- Prepare a self-contained ZIP with a structured report, actual Git status and diff relative to the recorded baseline, diff summary, actual test/validation output, a relevant project tree, and complete relevant changed files. Record baseline and implementation state; include relevant iteration requirements and evidence. Record renames/deletions and include staged, unstaged, and relevant untracked changes.
- Exclude real examination data, confidential audit logs, audit keys, credentials, tokens, secrets, environment files, IDE configuration, virtual environments, caches, build artifacts, and previous review packages. Document necessary omissions without disclosing their contents.
- Run relevant tests and validation, including `git diff --check`; verify the archive opens, required artifacts are present, its patch reflects actual changes, and exclusions are respected. Report the repository-relative archive path.
- Do not commit or push unless explicitly authorized. Hand off for independent review and stop; only the product owner can accept the iteration.
