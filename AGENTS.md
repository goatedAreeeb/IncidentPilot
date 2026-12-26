# Engineering instructions — IncidentPilot

This repository is the user's independent engineering project under GitHub account `goatedAreeeb`. Its canonical intended root is `D:\IncidentPilot`. Only modify the current repository; do not read or change the user's unrelated files or sibling project folders.

## Required workflow

1. Read `README.md`, `docs/PROJECT_BLUEPRINT.md`, `docs/PRD.md`, `docs/TECHNICAL_DESIGN.md` and the current roadmap before work. For modeling, read the data/ML and evaluation plans as well.
2. Inspect actual source, Git status and current milestone. If the repository is still only a starter kit, treat Gate 1 as the first task. Preserve existing user changes.
3. Pick one small vertical slice. Identify matching requirements and tests before editing. Prefer one working baseline with measured results to additional frameworks.
4. Write production-quality code with typed interfaces, validation, error handling, separate configuration and appropriate unit/contract/integration tests. Never introduce fake functionality with placeholders presented as implemented.
5. Run relevant tests and describe what actually passed or failed. Do not fabricate model scores, speedups, usage, external deployments, GitHub history or benchmark outputs.
6. Record experiment manifests, model/data versions, hardware, seeds and limitations. Never tune on a protected held-out split. Use the experiment report template.
7. Update documentation when behavior or a design decision changes. Mark proposed vs implemented decisions explicitly.
8. Keep secrets, personal data, raw datasets/logs, restricted materials and large weights out of Git. Use only authorized external sources and check licenses.
9. Before commits: verify current Git author email is connected to `goatedAreeeb` or its GitHub noreply address. Use repo-local config, not global changes. Make meaningful commits for real work only; report commit status. Verify remote destination and authorization before creating/pushing a repo. Do not fabricate activity or backdate commits.
10. Do not enable paid provider calls, public services, managed infrastructure, package publication or production actions without explicit approval. Use mocks/local simulation first.

## Project guardrails

Ingestion redaction; read-only allowlisted tools; explicit simulated-action approval; reject prompt injection; no shell execution; scope privileged diagnostic data by session; fixed step/time budgets.

## Release discipline

Do not call the project complete until the release checklist and relevant acceptance criteria are satisfied. Treat optional research experiments as optional. If an experiment underperforms the baseline, report the result and investigate; do not hide it or tune against the final test.
