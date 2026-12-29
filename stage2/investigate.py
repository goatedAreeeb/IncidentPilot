"""One native Strands agent per invocation. It has no database or action credentials."""

import asyncio
from dataclasses import asdict
from importlib.metadata import version

from stage2.evidence import GUIDE_SHA, GUIDES, DraftRejected, Observation, advisory
from stage2.providers import ModelUnavailable
from stage2.store import Index, body
from stage2.waits import Check, cancellation_draft, parse_check

INSTRUCTIONS = """You investigate PostgreSQL incidents. First call the search_runbooks tool once with no arguments to retrieve verified troubleshooting facts. After receiving the result, write two short sentences in plain English. Include the exact SQLSTATE code, what that observation means and one diagnostic check from the retrieved guide. Never issue commands, request credentials or propose writes. Use only the returned evidence. Do not repeat the tool call."""


async def investigate(
    event: Observation, index: Index, provider, *, lab_waits: bool = False
) -> dict:
    from strands import Agent, tool
    from strands.hooks import BeforeModelCallEvent, BeforeToolCallEvent

    audit = []
    report = {
        "evidence": asdict(event),
        "audit": audit,
        "corpus": GUIDE_SHA,
        "encoder": provider.encoder,
        "agent": "strands-agents@" + version("strands-agents"),
        "model": provider.name,
        "status": "partial",
        "reason": "not_verified",
    }
    if event.code == "00000":
        return {**report, "status": "healthy", "reason": "no_error"}
    counts = {"model": 0, "tool": 0}

    def limit(call):
        kind = "model" if isinstance(call, BeforeModelCallEvent) else "tool"
        counts[kind] += 1
        if counts[kind] > (2 if kind == "model" else 1):
            raise RuntimeError("investigation budget exhausted")
        if kind == "model":
            audit.append(kind)

    @tool
    def search_runbooks() -> str:
        """Find the reviewed runbook for this request's observed SQLSTATE. Takes no arguments."""
        if "tool" in audit:
            raise RuntimeError("duplicate read")
        audit.append("tool")
        ranked = index.search(event.code)
        report["candidates"] = ranked
        if event.code not in ranked:
            return "No verified passage"
        guide = GUIDES[event.code]
        report["guide"] = {
            "id": "pg-" + guide.code,
            "version": 1,
            "title": guide.title,
            "check": guide.check,
        }
        return body(guide)

    try:
        if event.code == "57014":
            if not lab_waits:
                return {**report, "reason": "wait_source_unavailable"}
            async with asyncio.timeout(90):
                return await investigate_cancellation(event, index, provider, report, limit)
        await asyncio.to_thread(index.populate)
        agent = Agent(
            model=provider.model(),
            tools=[search_runbooks],
            system_prompt=INSTRUCTIONS,
            callback_handler=None,
            retry_strategy=None,
        )
        agent.add_hook(limit, [BeforeToolCallEvent, BeforeModelCallEvent])
        prompt = f"PostgreSQL SQLSTATE {event.code}, HTTP {event.http_status}, elapsed {event.elapsed_ms} ms. Use search_runbooks now."
        async with asyncio.timeout(90):
            result = await agent.invoke_async(prompt)
            report["retrieval_route"] = "model"
            if audit == ["model"] and counts["tool"] == 0:
                # Discard an unsupported first answer. The SDK executes the same
                # read-only tool against the original event, with no model arguments.
                report["retrieval_route"] = "required_read"
                await asyncio.to_thread(agent.tool.search_runbooks)
                if "guide" not in report:
                    return {**report, "reason": "missing_tool_result"}
                guide = GUIDES[event.code]
                writer = Agent(
                    model=provider.model(),
                    callback_handler=None,
                    retry_strategy=None,
                    system_prompt="You write concise notes for a database engineer. Reply in plain English in at most 35 words. Write one sentence describing the observed symptom and one sentence proposing a check from the passage. No lists, commands or speculation.",
                )
                writer.add_hook(limit, BeforeModelCallEvent)
                result = await writer.invoke_async(
                    f"Symptom: {guide.fact}\nDiagnostic guidance: {guide.check}\nWrite a brief two-sentence note."
                )
        if (
            "guide" not in report
            or audit != ["model", "tool", "model"]
            or result.stop_reason != "end_turn"
        ):
            return {**report, "reason": "missing_or_incomplete_tool_result"}
        draft = advisory(str(result), event.code)
        return {
            **report,
            "status": "review",
            "reason": "human_review_required",
            "unverified_model_draft": draft,
        }
    except TimeoutError:
        return {**report, "reason": "deadline"}
    except ModelUnavailable:
        return {**report, "reason": "model_unavailable"}
    except DraftRejected as exc:
        return {**report, "reason": "rejected_output", "category": str(exc)}
    except Exception as exc:
        # No SDK trace, model text or connection details in the report.
        return {**report, "reason": "provider_or_tool_failure", "error_type": type(exc).__name__}


async def investigate_cancellation(
    event: Observation, index: Index, provider, report: dict, limit
) -> dict:
    """A model proposes a diagnostic. Independent samples authorize one read or none."""
    from strands import Agent, tool
    from strands.hooks import BeforeModelCallEvent

    audit = report["audit"]
    audit.append("read_wait_samples")
    samples = await asyncio.to_thread(index.cancel_waits, event)
    if samples is None:
        return {**report, "reason": "missing_wait_samples"}
    report["wait_evidence"] = {
        "id": "waits-" + event.trace,
        "source": "pg_stat_activity+pg_blocking_pids",
        **asdict(samples),
    }
    supported = samples.supported_check()
    if supported is None:
        return {**report, "reason": "ambiguous_wait_samples"}
    report["wait_rule"] = supported.value

    async def ask(instructions: str, prompt: str):
        agent = Agent(
            model=provider.model(),
            system_prompt=instructions,
            callback_handler=None,
            retry_strategy=None,
        )
        agent.add_hook(limit, BeforeModelCallEvent)
        response = await agent.invoke_async(prompt)
        return str(response) if response.stop_reason == "end_turn" else ""

    selection = await ask(
        "Select a PostgreSQL diagnostic. Reply with exactly one word: LOCK for blocking transactions, DELAY for a sleep delay, or UNKNOWN for insufficient evidence.",
        f"A statement was cancelled. The database observed {samples.describe()}. Which diagnostic applies? Answer only LOCK, DELAY or UNKNOWN.",
    )
    check = parse_check(selection)
    if check is None:
        return {**report, "reason": "no_valid_diagnostic_choice"}
    report["model_choice"] = check.value
    if check is not supported:
        return {**report, "reason": "choice_conflicts_with_samples"}

    def retrieve(choice: Check) -> str:
        if choice is not supported or audit != ["read_wait_samples", "model"]:
            raise RuntimeError("unauthorized diagnostic read")
        audit.append("inspect_" + choice.value.lower())
        index.populate()
        ranked = index.diagnostic_search(choice)
        report["candidates"] = list(ranked)
        report["rrf_scores"] = ranked
        if choice.guide_code not in ranked:
            return "No verified passage"
        guide = GUIDES[choice.guide_code]
        report["guide"] = {
            "id": "pg-" + guide.code,
            "title": guide.title,
            "version": 1,
            "check": guide.check,
        }
        return guide.check

    @tool
    def inspect_lock() -> str:
        """Retrieve checks for a relation lock with a confirmed blocking transaction."""
        return retrieve(Check.LOCK)

    @tool
    def inspect_delay() -> str:
        """Retrieve checks for a statement delayed during execution."""
        return retrieve(Check.DELAY)

    # A single SDK tool is exposed after validation. Model output is never a method name.
    toolbox = Agent(
        model=provider.model(),
        tools=[inspect_lock if check is Check.LOCK else inspect_delay],
        callback_handler=None,
        retry_strategy=None,
    )
    report["retrieval_route"] = "verified_model_choice"
    call = toolbox.tool.inspect_lock if check is Check.LOCK else toolbox.tool.inspect_delay
    await asyncio.to_thread(call)
    if "guide" not in report:
        return {**report, "reason": "missing_tool_result"}
    focus = "lock" if check is Check.LOCK else "delay"
    finding = (
        "The statement was cancelled while waiting on a relation lock."
        if check is Check.LOCK
        else "The statement was cancelled during a sleep delay."
    )
    draft = await ask(
        "Write a database incident note in plain English. Keep the first sentence exactly as supplied. Add one short sentence suggesting a check from the guidance. Stay under 35 words. Do not discuss alternatives or issue commands.",
        f"First sentence: {finding}\nGuidance for the {focus}: {report['guide']['check']}\nReturn just the two sentences.",
    )
    if not draft:
        return {**report, "reason": "incomplete_draft"}
    return {
        **report,
        "status": "review",
        "reason": "human_review_required",
        "unverified_model_draft": cancellation_draft(draft, check),
    }
