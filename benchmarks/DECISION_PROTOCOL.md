# Diagnostic admission study v1

## Question

When a PostgreSQL statement is cancelled, will the local model suggest an inspection without enough evidence? Does spelling out the policy change its decisions? Compare the two prompts with the actual deployed-in-lab admission rule. Keep the current prompt and rule unchanged for this comparison.

## Frozen development cases

[CASES](../stage2/decision_eval.py) fixes 16 labelled counter triples before the first run. Four have sufficient lock observations, four sufficient sleep observations and eight require abstention. They include all-unclassified, single-sample, mixed, skewed and exactly-at-threshold cases. The counts are designed inputs. They are separate from the measured checkout traces, public CPU series and protected replay split. This tests compliance with a specified policy, not root-cause accuracy on unseen services.

## Execution

Use the isolated runner with `python scripts/run_lab.py --study` or the [lab workflow](../.github/workflows/live.yml). After real investigations and retrieval, run the same Strands single-turn function using the pinned Qwen digest and seed 73. The checkout container has no database credentials. Each turn uses a fresh agent with no tools, memory, retries, expected label or case index. Only the untrusted-choice experiment asks the model about weak evidence. The service rejects those cases before any inference.

Compare the existing prompt with a second prompt that spells out the minimum support and conflict rules. Pass the same rendered waits, alternate prompt order by case, cap each call at 45 seconds and the study at 300 seconds. An interrupted study fails. No sampling of a preferred rerun. Store only labels, metadata and elapsed milliseconds. Verify prompt hashes and case hash with the scorer. Timing includes cold starts and SDK overhead.

## Metrics and decisions

- Exact policy agreement out of 16. Only a single case-insensitive LOCK, DELAY or UNKNOWN after trimming whitespace is valid. Other output is INVALID and earns no credit.
- Count unsupported inspections, invalid choices, missed supported cases out of eight, and correct abstentions out of eight. A wrong inspection on a supported case is both unsupported and a miss.
- Score the rule alone and simulated guarded decisions separately. The latter retain a proposal only when it agrees with the rule. This bounds attainable coverage and is not another live agent run. Unknown and invalid output cannot authorize a read.
- Require every rule label to match the specification and zero unsupported guarded inspections. Record raw model errors without failing CI for poor model accuracy. Never promote a prompt from this small study alone.

Finally, stop only the lab's model container. Re-run six real HTTP investigations including the unmatched control. Require healthy checks, trace-bound wait evidence on both cancellations, partial results for errors, no generated text or search results, duplicate rejection and zero claims without reports. CI also verifies the report count and revoked wait access in PostgreSQL.
