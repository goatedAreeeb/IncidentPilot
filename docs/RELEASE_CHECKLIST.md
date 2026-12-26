# IncidentPilot — Portfolio Release Checklist

**Status** | Local MVP implemented. See the [accepted design](LOCAL_ARCHITECTURE.md) for current scope. Remaining targets are proposals.

Checked items cover local development only. The [console verification](../experiments/CONSOLE.md) records the HTTP checks and remaining browser limitations. The [test plan](EVALUATION_AND_TEST_PLAN.md) and [experiment report](../experiments/LOCAL_MVP.md) record evidence. This is not a release sign-off.

## Product and research

- [x] P0 required features implemented with passing linked acceptance tests.
- [ ] P1 release scope completed or explicitly deferred with reason.
- [x] Baseline and advanced comparison completed on frozen data/config.
- [x] Actual measured results include units, sample counts, conditions and limitations.
- [x] Reproducible benchmark/experiment commands and artifacts present.
- [x] Failure examples, uncertainty, and any negative results discussed.

## Engineering

- [x] Clean standard-library CLI installation and local demo verified.
- [x] A [fresh Ubuntu runner](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/51960692351) installed the console and evaluation dependencies and passed all 38 tests.
- [ ] Complete the rendered browser and keyboard acceptance checks.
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
- [ ] Demo screenshots or video accurately represent working functionality.
- [ ] Resume bullets are truthful and no claimed result is based solely on a planned feature.
