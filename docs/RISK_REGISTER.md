# IncidentPilot — Risk Register

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

Likelihood/impact ratings are preliminary qualitative assessments until evidence is available. The developer initially owns all risks and should revisit them at every gate.

| ID | Risk | Initial priority | Mitigation / evidence required | Status |
| --- | --- | --- | --- | --- |
| R-01 | Synthetic RCA may not generalize | High | Use independent replay families and clearly label simulation; avoid production claims. | Open |
| R-02 | Agent hallucinated evidence | High | Validate source IDs and claims, permit abstention, manually audit sample reports. | Open |
| R-03 | Sensitive telemetry | Medium | Redact at ingestion, never commit raw employer logs, restrict access. | Open |
| R-04 | Overbuilt infrastructure | Medium | Make detector + replay + benchmark the first vertical slice; defer remote connectors. | Open |
| R-X1 | Over-scoping and missed deadlines | High | Complete first vertical slice; defer optional stack additions; gate reviews. | Open |
| R-X2 | Misleading resume or benchmark claim | High | Publish measured numbers only, include protocol, sample counts and limits. | Open |
| R-X3 | GitHub credentials or artifact leakage | High | Repo-local verified identity, secrets ignored, artifact review before remote. | Open |
| R-X4 | External usage cost or availability | Medium | Mocks/local default, explicit budget and provider authorization. | Open |

Review triggers: new external provider, dataset license change, unexpected performance, security issue, deployment failure, or material scope change. Assign mitigation owners and dates when implementation begins. Record residual risk and acceptance rather than silently closing unresolved issues.
