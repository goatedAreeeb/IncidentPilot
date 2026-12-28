# Stage 2A lab measurements

**Completed on 2026-12-28.** [Workflow 52255574756](https://github.com/goatedAreeeb/IncidentPilot/actions/runs/52255574756) ran the [Strands code at 3afaedd](https://github.com/goatedAreeeb/IncidentPilot/commit/3afaedd699624d3ea644683ccfe46aeb1f3504e6) on `feat/stage-2-live-evidence`. These are development checks. There is no production traffic or held-out incident set in this lab.

## Can the assistant distinguish a failed read from two healthy reads?

A fixture took an exclusive lock on the inventory table in a disposable PostgreSQL database. The catalog issued three real HTTP responses. The fixture rolled back the lock before passing the observations to the investigator. The recovery is independent of anything the model said. Elapsed time measures the database read and its error handling inside the catalog. Investigation time includes provider setup, index population where needed and drafting, up to the report insert.

| Observation | HTTP | SQLSTATE | Elapsed | Investigation | Result |
| --- | ---: | --- | ---: | ---: | --- |
| Before | 200 | 00000 | 1 ms | 427 ms | Healthy, no model or tool calls |
| Lock held | 503 | 55P03 | 181 ms | 17,774 ms | Review, two model turns and one retrieval |
| After rollback | 200 | 00000 | 0 ms rounded | 27 ms | Healthy, no model or tool calls |

The first model turn skipped the search. The runtime discarded its answer and invoked the registered Strands tool through the SDK. The top three identifiers were `55P03`, `40P01` and `57P03`. The runtime attached guide `pg-55P03` version 1 and used a second model call with the verified passage. The draft recommended checking pending locks, blocking transactions and blocker age. Only the guide and observation have verified provenance. No blocker identity or underlying cause was inferred. A fourth submission repeated the failed trace and returned HTTP 409. The database held 16 guide vectors, two healthy reports and one review report.

Earlier trials exposed two failures. [ee99254](https://github.com/goatedAreeeb/IncidentPilot/commit/ee99254) returned an incomplete result without a tool read. [e6bd79c](https://github.com/goatedAreeeb/IncidentPilot/commit/e6bd79c) retrieved the guide but rejected the draft. The exact rejected text was deliberately excluded from logs. The revised path keeps the authoritative identifier in the observation, rejects conflicting identifiers and asks the model to explain the observation in prose. These development fixes preclude treating this case as a generalization test.

## Does fusion improve retrieval?

The live incident includes a code and uses its known guide title to form a search query. That is an assisted lookup. We measured text retrieval separately with [16 development queries](../stage2/retrieval_eval.py), one hand-written paraphrase per target, without supplying the target code or title. Each has one designated relevant guide. The [saved rankings](retrieval-v1.json) include query and corpus checksums and per-query results.

| Ranking | Correct first | In first three | Mean reciprocal rank at three |
| --- | ---: | ---: | ---: |
| PostgreSQL full-text search | 13/16 | 16/16 | 0.8958 |
| MiniLM cosine distance | 13/16 | 16/16 | 0.8958 |
| Reciprocal rank fusion | 13/16 | 16/16 | 0.9062 |

Full-text search takes words longer than three characters joined by OR. Dense search uses the full question. Fusion uses up to five candidates from each list with an offset of 60. A correct item at rank one scores 1, at two scores 1/2, at three scores 1/3, otherwise 0. Mean scores are rounded to four decimals.

Fusion confused a lock wait with a read-only transaction, a deadlock with a lock wait and a starting server with a broken connection. All three correct answers came second. The gain in mean rank did not improve first-choice accuracy. Keep exact identifier verification and review. Collect independent questions and include cases with no relevant passage before enabling free-text diagnosis.

## Reproduction and limits

The [workflow](../.github/workflows/live.yml) contains the container commands. From the current checkout, run `python scripts/run_lab.py` with Docker and Linux containers as described in the [operator guide](../docs/STAGE_2.md). The runner was added after this measurement. The workflow uploads observations and rankings for 14 days. No raw logs, customer material, database dumps or model weights are tracked.

- The standard GitHub-hosted Ubuntu 24.04 x86-64 CPU runner used image 20261129.29.1. The container base was CPython 3.12.12 slim Bookworm, with [pinned Python packages](../stage2/constraints.txt), Strands 1.71.0, PostgreSQL 16.12, pgvector 0.8.1 and Ollama 0.17.7.
- The [model manifest](../stage2/providers.py) pins Qwen2.5 1.5B Instruct and MiniLM 22M by digest. Qwen used seed 73, temperature 0, context 4,096 and an output budget of 128 tokens. Embeddings have 384 dimensions. The [corpus](../stage2/guides.json) is 16 original troubleshooting notes. No model weights were trained.
- One induced failure and two controls cannot estimate a latency percentile, fault coverage or error rate. Timings include cold initialization. Model output can vary across machines. The setup does not measure AWS inference, production traffic, autonomous tool use success rates or human acceptance. The independent [public CPU study](CLOUDWATCH.md) is detector-only.
