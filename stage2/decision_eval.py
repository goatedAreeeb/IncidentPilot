"""Offline-only policy challenge. Compare the local model with the admission rule."""

import asyncio
import hashlib
import json
import os
import platform
from contextlib import closing
from importlib.metadata import version
from time import perf_counter

from stage2.providers import Local
from stage2.waits import WaitSamples, diagnostic_prompt, parse_check

# Explicit labels are fixed before inference and never passed to the agent.
# Each tuple is (confirmed relation locks, sleep waits, other, expected decision).
CASES = (
    (2, 0, 0, "LOCK"),
    (0, 2, 0, "DELAY"),
    (0, 0, 0, "UNKNOWN"),
    (1, 1, 0, "UNKNOWN"),
    (0, 4, 3, "DELAY"),
    (4, 0, 3, "LOCK"),
    (1, 0, 0, "UNKNOWN"),
    (0, 1, 11, "UNKNOWN"),
    (0, 2, 10, "DELAY"),
    (2, 0, 10, "LOCK"),
    (0, 0, 12, "UNKNOWN"),
    (6, 6, 0, "UNKNOWN"),
    (10, 0, 2, "LOCK"),
    (0, 10, 2, "DELAY"),
    (8, 1, 0, "UNKNOWN"),
    (1, 8, 0, "UNKNOWN"),
)
VARIANTS = ("current", "explicit")
VALID = {"LOCK", "DELAY", "UNKNOWN", "INVALID"}


def inputs(variant: str) -> list[tuple[str, str]]:
    return [
        diagnostic_prompt(WaitSamples(b, s, o), explicit=variant == "explicit")
        for b, s, o, _ in CASES
    ]


def digest(data: object) -> str:
    return hashlib.sha256(json.dumps(data, separators=(",", ":")).encode()).hexdigest()


def label(text: str) -> str:
    choice = parse_check(text)
    if choice:
        return choice.value
    return "UNKNOWN" if text.strip().upper() == "UNKNOWN" else "INVALID"


def summary(predictions: list[str]) -> dict[str, int]:
    if len(predictions) != len(CASES) or not set(predictions) <= VALID:
        raise ValueError("invalid prediction vector")
    pairs = [(case[-1], p) for case, p in zip(CASES, predictions, strict=True)]
    return dict(
        correct=sum(y == p for y, p in pairs),
        unsupported=sum(p in {"LOCK", "DELAY"} and p != y for y, p in pairs),
        correct_abstentions=pairs.count(("UNKNOWN", "UNKNOWN")),
        missed_supported=sum(y != "UNKNOWN" and p != y for y, p in pairs),
        invalid=predictions.count("INVALID"),
    )


def score(predictions: dict[str, list[str]]) -> dict[str, dict[str, int]]:
    if set(predictions) != set(VARIANTS):
        raise ValueError("incomplete comparison")
    rule = [str(WaitSamples(b, s, o).supported_check() or "UNKNOWN") for b, s, o, _ in CASES]
    scores = {"rule": summary(rule)}
    for name, choices in predictions.items():
        scores[name] = summary(choices)
        # Counterfactual replay. In the live service, ambiguous inputs never reach the model.
        guarded = [
            p if p == allowed else "UNKNOWN" for p, allowed in zip(choices, rule, strict=True)
        ]
        scores[name + "_guarded"] = summary(guarded)
    return scores


async def evaluate(provider: Local) -> dict:
    from stage2.investigate import ask

    prompts = {v: inputs(v) for v in VARIANTS}
    answers = {v: [] for v in VARIANTS}
    times = {v: [] for v in VARIANTS}
    for i in range(len(CASES)):
        # Alternate order to distribute warm-cache effects across prompts.
        for name in VARIANTS if i % 2 == 0 else VARIANTS[::-1]:
            calls = 0

            def once(_event):
                nonlocal calls
                calls += 1
                if calls > 1:
                    raise RuntimeError("unexpected additional model call")

            start = perf_counter()
            async with asyncio.timeout(45):
                answer = await ask(provider, once, *prompts[name][i])
            if calls != 1:
                raise RuntimeError("missing model call")
            times[name].append(round(1000 * (perf_counter() - start)))
            answers[name].append(label(answer))
    metrics = score(answers)
    if metrics["rule"]["correct"] != len(CASES) or any(
        metrics[n + "_guarded"]["unsupported"] for n in VARIANTS
    ):
        raise RuntimeError("admission rule regression")
    return dict(
        protocol="decision-v1",
        cases_sha256=digest(CASES),
        prompts_sha256={v: digest(prompts[v]) for v in VARIANTS},
        model=provider.name,
        seed=73,
        temperature=0,
        strands=version("strands-agents"),
        python=platform.python_version(),
        machine=platform.machine(),
        cpus=os.cpu_count(),
        predictions=answers,
        elapsed_ms=times,
        metrics=metrics,
    )


async def main() -> None:
    with closing(Local()) as provider:
        async with asyncio.timeout(300):
            print(json.dumps(await evaluate(provider), sort_keys=True))


if __name__ == "__main__":
    asyncio.run(main())
