"""Operator command for a fresh, disposable Compose project. Never shipped to the agent."""

import argparse
import os
import secrets
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORDS = ("POSTGRES_PASSWORD", "CATALOG_PASSWORD", "PILOT_PASSWORD", "FIXTURE_PASSWORD")


def run(*, forest: bool = False) -> Path:
    docker = shutil.which("docker")
    if not docker:
        raise FileNotFoundError("Install Docker with Compose v2 and start the Linux engine.")
    project = "pilot-" + secrets.token_hex(12)
    command = [docker, "compose", "-p", project, "-f", str(ROOT / "stage2" / "compose.yaml")]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "AWS_"))}
    env.update({name: secrets.token_hex(24) for name in PASSWORDS})
    env["COMPOSE_DISABLE_ENV_FILE"] = "1"

    output = ROOT / "artifacts" / "live" / project

    def compose(*args: str, source: str | None = None, dest: str | None = None) -> None:
        with ExitStack() as stack:
            stdin = stack.enter_context((output / source).open("rb")) if source else None
            stdout = stack.enter_context((output / dest).open("xb")) if dest else None
            subprocess.run(
                command + list(args), check=True, env=env, cwd=ROOT, stdin=stdin, stdout=stdout
            )

    compose("config", "--quiet")
    print(f"Starting disposable Compose project {project}", flush=True)
    try:
        compose("build", "investigator")
        compose("run", "--rm", "--no-deps", "-T", "download")
        compose("up", "-d", "--wait", "db", "catalog", "checkout", "models", "investigator")
        output.mkdir(parents=True)
        compose("run", "--rm", "--no-deps", "-T", "fixture", dest="capture.jsonl")
        compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "investigator",
            "python",
            "-m",
            "stage2.trace_review",
            source="capture.jsonl",
            dest="reviews.json",
        )
        subprocess.run(
            [sys.executable, "-m", "benchmarks.trace_study", str(output)]
            + (["--forest"] if forest else []),
            check=True,
            env=env,
            cwd=ROOT,
        )
        compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "investigator",
            "python",
            "-m",
            "stage2.retrieval_eval",
            dest="retrieval.json",
        )
    finally:
        compose("down", "--volumes", "--remove-orphans")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--forest",
        action="store_true",
        help="Compare Isolation Forest with requirements-eval.lock installed",
    )
    try:
        print("Lab results in", run(forest=parser.parse_args().forest))
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Lab stopped. {exc}", file=sys.stderr)
        sys.exit(1)
