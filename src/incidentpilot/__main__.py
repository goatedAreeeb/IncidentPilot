"""Offline commands and an optional loopback-only investigation console."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError
from typing import Never

from incidentpilot.agent.graph import investigate
from incidentpilot.agent.tools import MAX_STEPS
from incidentpilot.approval.policy import Conflict, Decision, decide
from incidentpilot.config import GENERATOR, SCHEMA
from incidentpilot.evaluation import evaluate
from incidentpilot.report import export
from incidentpilot.storage import canonical, digest, publish
from incidentpilot.testbed import Cancelled, Scenario, run_scenario


def replay(scenario: Scenario, seed: int) -> dict[str, object]:
    result = run_scenario(scenario, seed)
    records = [e.record() for e in result.events]
    path = publish(f"{result.run_id}.telemetry.json", canonical(records))
    manifest = {
        "generator": GENERATOR,
        "schema": SCHEMA,
        "run_id": result.run_id,
        "seed": seed,
        "scenario": scenario.value,
        "count": len(records),
        "sha256": digest(records),
        "file": path.name,
        "label": asdict(result.label) if result.label else None,
    }
    publish(f"{result.run_id}.manifest.json", canonical(manifest))
    return manifest


class CommandParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        self.exit(2, '{"error":"Invalid arguments. See python -m incidentpilot --help"}\n')


def main(argv: list[str] | None = None) -> int:
    parser = CommandParser(prog="incidentpilot")
    commands = parser.add_subparsers(dest="command", required=True)
    console = commands.add_parser("serve", help="start the local console at 127.0.0.1")
    console.add_argument("--port", type=int, default=8000)
    run = commands.add_parser("replay", help="produce telemetry and a separate evaluation manifest")
    run.add_argument("scenario", choices=list(Scenario))
    run.add_argument("--seed", type=int, default=42)
    demo = commands.add_parser("demo", help="investigate a replay and save an offline dashboard")
    demo.add_argument(
        "scenario", choices=list(Scenario), nargs="?", default=Scenario.DATABASE.value
    )
    demo.add_argument("--seed", type=int, default=42)
    demo.add_argument("--max-steps", type=int, choices=range(1, MAX_STEPS + 1), default=MAX_STEPS)
    action = commands.add_parser(
        "decide", help="approve or decline a one-window open circuit simulation"
    )
    action.add_argument("scenario", choices=list(Scenario))
    action.add_argument("--seed", type=int, required=True)
    action.add_argument("--action-id", required=True)
    action.add_argument("--decision", choices=list(Decision), required=True)
    benchmark = commands.add_parser("evaluate", help="benchmark two detectors on development data")
    benchmark.add_argument("--split", choices=("validation", "holdout"), default="validation")
    args = parser.parse_args(argv)
    if hasattr(args, "seed") and not 0 <= args.seed < 2**32:
        print('{"error":"seed must be an integer from 0 through 4294967295"}', file=sys.stderr)
        return 1
    try:
        if args.command == "serve":
            if not 1024 <= args.port <= 65535:
                parser.error("invalid port")
            import uvicorn

            from incidentpilot.api.routes import create_app

            uvicorn.run(
                create_app(),
                host="127.0.0.1",
                port=args.port,
                proxy_headers=False,
                access_log=False,
                server_header=False,
                ws="none",
                http="h11",
                limit_concurrency=32,
                timeout_keep_alive=5,
            )
            return 0
        if args.command == "evaluate":
            output = evaluate(args.split)
        elif args.command == "demo":
            events = run_scenario(Scenario(args.scenario), args.seed).events
            report = investigate(events, max_steps=args.max_steps)
            output = export(report, events)
        elif args.command == "decide":
            events = run_scenario(Scenario(args.scenario), args.seed).events
            output = decide(events, args.action_id, Decision(args.decision))
        else:
            output = replay(Scenario(args.scenario), args.seed)
    except (PackageNotFoundError, ImportError):
        lock = "requirements-api.lock" if args.command == "serve" else "requirements-eval.lock"
        print(json.dumps({"error": f"Check dependencies in {lock}"}), file=sys.stderr)
        return 1
    except (Cancelled, KeyboardInterrupt):
        print('{"status":"cancelled"}', file=sys.stderr)
        return 130
    except Conflict:
        print('{"error":"a different decision already exists for this action"}', file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        print(
            '{"error":"check input, pinned configuration, dependencies and artifact directory"}',
            file=sys.stderr,
        )
        return 1
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
