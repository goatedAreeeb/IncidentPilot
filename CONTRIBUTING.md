# Contributing to IncidentPilot

## Development lifecycle

1. Open a feature branch for a scoped milestone (e.g., `feat/gate-1-data-pipeline`).
2. Link the relevant PRD requirement and expected acceptance test.
3. Implement code, then run its test and lint/format checks once tooling is configured.
4. Record experimental configuration and results when relevant.
5. Review for secrets, data leakage, licenses, error states and reproducibility.
6. Commit a coherent change with a descriptive message; use actual authorship. GitHub pushes and publishing require confirmed account access and authorization.

### Suggested commit messages

- `docs: define dataset and evaluation protocol`
- `feat: add initial reproducible baseline`
- `test: cover validation and failure paths`
- `perf: benchmark the optimized inference path`

Do not commit data, private logs, credentials, weights or generated caches. Keep `docs/ARCHITECTURE_DECISIONS.md` current and use the PR template. See the [README](README.md) for the tested commands.

## Local Git layout

Standard clones of [goatedAreeeb/IncidentPilot](https://github.com/goatedAreeeb/IncidentPilot) use normal Git commands. The original linked workspace stores its Git metadata in an ignored project directory because it protects the usual `.git` path. Only in that workspace, use `git --git-dir=.local-history status --short --branch` and `git --git-dir=.local-history log --oneline` from the root.
