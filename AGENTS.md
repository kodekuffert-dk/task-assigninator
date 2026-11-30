# Project guidelines

- Use Python.
- Use PyCharm and Junie as the development environment.
- Use `argparse` for the CLI.
- Use `pytest` for automated testing.
- Use `pyproject.toml` for future packaging configuration.
- Support installation through `pipx`.
- Treat Linux Mint as the primary target platform.
- Keep business logic independent of its interfaces.
- Preserve backward compatibility with existing audit logs.
- Preserve existing assignment and reassignment behavior.
- Avoid unnecessary dependencies and premature abstractions.
- Work in small, independently verifiable iterations.
- Do not introduce unrelated changes.
- Use English for source code, comments, and technical documentation.

## Iteration Review Workflow

### Before implementation

- Identify and record the Git commit that represents the iteration baseline.
- Inspect the working tree for unrelated changes before editing.
- Do not overwrite or incorporate unrelated developer changes.

### After implementation

- Run all relevant tests and validation commands.
- Run `git diff --check`.
- Generate a structured completion report.
- Create a self-contained review package.
- Do not commit or push changes unless explicitly instructed.
- Stop and await review.

### Review package location

- Create each iteration's first review package at `diffs/iteration-N-review.zip`.
- For subsequent review rounds in the same iteration, use `diffs/iteration-N-review-r2.zip`, incrementing the revision number as needed.
- Never overwrite a previous review package.

### Review package contents

Each package must contain:

- `review.md`: structured implementation report covering objectives, changes, validation results, deviations, technical debt, known issues, and limitations.
- `git-status.txt`: actual Git working tree status.
- `git-diff.patch`: complete iteration diff relative to the recorded baseline, including relevant newly created files.
- `git-diff-stat.txt`: summary of the iteration changes.
- `test-results.txt`: actual test and validation command output, including exit codes.
- `project-tree.txt`: relevant project directory structure.
- `files/`: complete copies of relevant changed and newly created files, preserving repository-relative paths.

Record the baseline commit SHA in `review.md`. Include staged and unstaged changes and relevant untracked files; do not rely solely on a plain `git diff`, which omits untracked files. Record renamed and deleted files explicitly.

### Privacy and security

Do not include real student records, actual examination assignments or results, confidential audit logs, audit keys, credentials, tokens, secrets, environment files, IDE configuration, virtual environments, generated caches, or previous review packages in any package artifact, including patches, reports, test output, and copied files. Synthetic test fixtures and example data may be included when relevant.

If necessary review material must be omitted for privacy or security, document the omission without disclosing its contents.

### Review package validation

Before reporting completion:

- Verify that the ZIP archive opens and all required review artifacts are present.
- Verify that the patch covers the relevant iteration changes.
- Verify that excluded files and sensitive information are absent from every artifact.
- Report the repository-relative path of the generated ZIP file.