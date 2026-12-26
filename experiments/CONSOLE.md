# Local console verification

**Completed 2026-12-25** for IncidentPilot 0.2.0. Experiment `console-parity-v1` ran on the `feat/local-triage` working tree based on `13c1a2b15f4fccc8863f1a8f631a24fbe5d9faf3`. The original local implementation was committed as `9b9b2f9`. The [published snapshot](https://github.com/goatedAreeeb/IncidentPilot/commit/ce7085d60906a38dd447620f40aebfd736046539) contains the measured code, benchmark and report. The earlier short hashes in these reports refer to the separate local development history. The [second pass manifest](console-parity-v1.json) identifies the measured source, packages, config, split, reviewed corpus and every replay. The source digest covers the Python package, console assets, API lock and benchmark script.

## Question and decision

Does the interactive HTTP path preserve the direct Python diagnosis, evidence and proposal scope? Retain the shared implementation for local use. Both passes agreed on every replay and citation. The browser walkthrough and deployment checks remain open.

## Inputs and procedure

- [Protocol](../benchmarks/CONSOLE_PROTOCOL.md) and [frozen detection settings](../configs/detection-v1.json). Synthetic `stack-v1` with `telemetry-v1`. Four seeds each for healthy traffic (201-204), noisy traffic (205-208), database pool exhaustion (209-212), cache outage (213-216) and upstream timeout (217-220).
- Use the persistence threshold and `triage-v1` policy with eight allowed reads, two seconds of cooperative tool time and the pinned sparse runbook retriever. No retraining, ablation, external service, decision submission, holdout evaluation or final research run.
- Run direct Python first, then submit the same scenario to an ephemeral loopback server using a new session. Compare stable replay IDs, 150 service samples per replay, alert flags, the typed report including audited tools, runbook and proposal, and every cited event against the original. Normalize timestamps and exclude the session-specific action ID. An alert-free reference must abstain and the server must omit the incident.
- Windows 11 build 26300, Intel64 family 6 model 183 stepping 1, 16 logical CPUs. CPython 3.12.8, FastAPI 0.111.0, Uvicorn 0.30.1, Pydantic 2.13.4, Starlette 0.37.2, HTTPX 0.28.1. The client and server share one Python process. Two workers, eight available job slots and one sequential client. Each pass uses a new server.

## Observations

Each pass matched 12 complete diagnoses, 8 controls and 132 cited records across 20 runs. Both produced report digest `bf37394ebf89acf947ca0d31e995322ebefc5fd2eb13637e743edbc16947f576` and source digest `9edfd06e857528690495178c87f4e2f2ce41f32caa7002e16e2b324429eed4af`.

| Pass | Direct P50 ms | Direct P95 ms | HTTP P50 ms | HTTP P95 ms | Whole pass s | Process peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| First | 28.218 | 35.495 | 49.089 | 59.829 | 4.015 | 72,458,240 |
| Repeat | 28.192 | 44.164 | 54.534 | 61.621 | 2.524 | 74,174,464 |

Direct time includes generation and diagnosis. HTTP time includes submission, 10 ms polling, JSON transfer and typed validation through the final result. It excludes server and session setup, later source lookups and browser rendering. The dashboard polls every 90 ms. Controls skip HTTP investigation. Whole-pass time includes the checks, session and server lifecycle, imports and artifact writing. Peak working set is cumulative over both passes in one process. Cached imports affect the second pass.

Nearest-rank percentiles include the first sample. With only 20 observations per pass in fixed order and repeated seeds, these are descriptive timings. Agreement tests transport fidelity. Shared implementation defects or an incorrect diagnosis can still agree across both paths. The [earlier detector study](LOCAL_MVP.md) discusses accuracy and generalization.

## Failure checks

No comparison mismatch occurred. Separate [contract tests](../tests/contract/test_console.py) exercise failures using disposable state.

- Removing the first successful submission response caused the JavaScript client to retry. The same key returned one incident.
- An injected tool timeout produced a partial report without a proposal. A late worker result after cancellation could not replace the cancelled state.
- A ledger failure returned 503 and recorded no success. Identical concurrent approvals invoked the simulation once. A prior decline prevented approval on a repeated replay within that session.

An additional check copied the 105 non-ignored project files into an empty temporary directory inside the checkout. With the installed interpreter and packages, all 38 tests passed, the seed 42 demo reproduced the CLI action ID, and the benchmark reproduced both hashes. A separate `python -m incidentpilot serve` process answered `/health`, `/ready`, `/` and `/client.mjs` on a temporary loopback port. The server was stopped and the copy removed. This check did not install fresh wheels.

The test client ran successfully against the ephemeral server. The interactive browser could not connect to the standalone server in this environment. Layout, focus order and keyboard behavior still require a rendered walkthrough.

## Reproduction

Use the [console environment](../README.md) in the repository root. A single pass writes `artifacts/console-parity-v1.json`. Compare the hashes and counts with the [recorded manifest](console-parity-v1.json).

```powershell
$env:PYTHONPATH = "$PWD\src"
python benchmarks\evaluate_console.py
```

For the two resource observations use an interpreter with `psutil==7.2.2`. It is optional and used only by this measurement wrapper.

```powershell
@'
import runpy, time, psutil
for repeat in range(2):
    start = time.perf_counter()
    runpy.run_path("benchmarks/evaluate_console.py", run_name="__main__")
    print(round(time.perf_counter() - start, 3), psutil.Process().memory_info().peak_wset)
'@ | python -
```
