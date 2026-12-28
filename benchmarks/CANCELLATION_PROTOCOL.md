# PostgreSQL cancellation diagnostic check

Development protocol v1 for IP-F01, IP-F02 and IP-F05 through IP-F07. This extends the independent Strands lab. The original 70-case policy benchmark and the public CPU study stay frozen.

## Question

Can a model select the right read-only check when a cancelled query has two different explanations? With only HTTP status and SQLSTATE the two cases look identical. A fixed lookup returns the same cancellation guide for both. Under the two prescribed targets it would select one of two. Abstention is the safe behavior if samples cannot be resolved.

## Inputs and order

Run the existing stock control and lock timeout, then the same inventory query twice with a 400 ms statement deadline and one fixed one-second delay in the projection. The first cancellation occurs while an exclusive lock blocks access. Roll back the fixture transaction before the second cancellation. Then read healthy stock and submit a synthetic negative control with a new trace ID and no samples.

The catalog samples its own backend up to 12 times at nominal 20 ms intervals. It counts only active waits. A relation lock needs at least one blocking PID. A PgSleep event needs zero blockers. At least two supporting observations and no competing observations are required. Other samples do not count as support. The sampler saves counts only. The model is given a verbal rendering of observed waits, without the test order, route, trace, elapsed time, fixture state or expected label.

## Acceptance and limitations

- Both cancellation observations must have status 503 and code 57014. Score the two model choices against the fixture order only after investigation. LOCK must lead to the lock diagnostic and guide pg-55P03. DELAY must lead to the duration diagnostic and guide pg-57014.
- Each accepted report needs the original event, the matching wait citation, a positive fusion score for the retrieved guide, two model turns, a single selected search and a draft marked for human review. The guide identifier must never replace the observed error code.
- Unsupported choices and insufficient evidence must stop before retrieval. Withholding the trace must prevent both generation and retrieval. Healthy controls bypass investigation. Duplicate delivery must return 409. The worker must have no direct read privilege on samples or access through the function once a report is saved.
- Record every failure. Do not present a deterministic evidence check as a model improvement. This is one controlled example per condition, with no estimate of production accuracy. Labels, probes and runtime checks are development fixtures. No model training or protected evaluation is involved.
