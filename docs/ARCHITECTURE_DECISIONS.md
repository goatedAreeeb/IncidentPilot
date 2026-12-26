# IncidentPilot — Architecture Decision Register

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

ADR-001 through ADR-003 and ADR-005 were accepted for the local scope on 2026-12-25. See [decisions and evidence](LOCAL_ARCHITECTURE.md). The single shared database proposal remains open.

| ID | Decision | Reason | Status |
| --- | --- | --- | --- |
| ADR-001 | Local replay before live integrations | Controlled ground truth and no production permissions; use injected faults with known labels. | Accepted locally |
| ADR-002 | Explicit graph + classical ranker first | Interpretable RCA baseline before a graph neural network. | Accepted locally |
| ADR-003 | Typed bounded state machine | Better testability and predictable tool budgets than unconstrained autonomous loops. | Accepted locally |
| ADR-004 | One database for metadata and vectors | Limit operational complexity until measured scale warrants separation. | Proposed |
| ADR-005 | Single-process loopback console | Keep replay, evidence and decisions in a bounded local workspace. | Accepted locally |

## Alternatives to consider

- Simpler architecture before adding an additional database/broker/model.
- Deterministic/statistical baseline instead of immediately using a heavyweight model.
- Lightweight local deployment versus hosted services with additional cost and security obligations.
- Mocked or simulated resources versus production integrations.

Use [ADR_TEMPLATE.md](templates/ADR_TEMPLATE.md) for changes that materially alter data, architecture, model choice, deployment or security. Keep superseded records; do not erase decision history.
