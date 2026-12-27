# IncidentPilot — Portfolio Release Checklist

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

Checked items cover local development and CI only. The [console verification](../experiments/CONSOLE.md) records the HTTP checks. The [test plan](EVALUATION_AND_TEST_PLAN.md) and [experiment report](../experiments/LOCAL_MVP.md) record evidence. Release sign-off remains open.

## Product and research

- [x] P0 required features implemented with passing linked acceptance tests.
- [x] All four P1 requirements have [linked local acceptance evidence](EVALUATION_AND_TEST_PLAN.md). The policy comparison is deterministic and uses synthetic data only.
- [x] Baseline and advanced comparison completed on frozen data/config.
- [x] Actual measured results include units, sample counts, conditions and limitations.
- [x] Reproducible benchmark/experiment commands and artifacts present.
- [x] Failure examples, uncertainty, and any negative results discussed.

## Engineering

- [x] Clean standard-library CLI installation and local demo verified.
- [x] A [fresh Ubuntu runner](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52073687886) installed the console and evaluation dependencies, passed all 46 tests and reproduced the 28-run development benchmark.
- [x] [Five Chromium checks and a byte-for-byte Compose replay](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52060521840) passed on Linux.
- [ ] Review visual readability and screen-reader behavior manually.
- [x] Unit, integration, contract and meaningful end-to-end tests passed.
- [x] Local input validation, worker errors, missing dependencies and failed ledger writes tested.
- [x] API contract and architecture documentation updated for actual system.
- [x] Dataset/model/config versions recorded.
- [x] Model and data acquisition steps documented; large/restricted artifacts excluded from Git.

## Security and deployment

- [x] Project-specific safeguards and responsible-use scope visible.
- [ ] Credentials, private input data and secrets absent from Git and release assets.
- [x] Test/mock defaults prevent unauthorized external actions/costs.
- [ ] Local deployment smoke test, rollback plan and dependency review.
- [ ] License and third-party redistribution checks finalized.

## GitHub and portfolio

- [x] Repository-local author and committer match the owner-confirmed identity. The remote URL matches [goatedAreeeb/IncidentPilot](https://github.com/goatedAreeeb/IncidentPilot).
- [x] Published `main` under `goatedAreeeb`. GitHub confirmed account attribution and a passing hosted run.
- [x] Meaningful commit history for actual work; no artificial contributions or fabricated metrics.
- [x] Owner authorized pushing the source to the named GitHub repository.
- [ ] Obtain separate authorization before public hosting or package publication.
- [x] README explains problem, architecture, actual results, setup and limits.
- [x] The browser suite captures desktop, phone and partial-result screenshots from the running local demo. CI retains them for 14 days.
- [ ] Resume bullets are truthful and no claimed result is based solely on a planned feature.
