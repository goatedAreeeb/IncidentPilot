"""Operator command for a fresh, disposable Compose project. Never shipped to the agent."""

import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORDS = ("POSTGRES_PASSWORD", "CATALOG_PASSWORD", "PILOT_PASSWORD", "FIXTURE_PASSWORD")


def run() -> None:
    docker = shutil.which("docker")
    if not docker:
        raise FileNotFoundError("Install Docker with Compose v2 and start the Linux engine.")
    project = "pilot-" + secrets.token_hex(12)
    command = [docker, "compose", "-p", project, "-f", str(ROOT / "stage2" / "compose.yaml")]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "AWS_"))}
    env.update({name: secrets.token_hex(24) for name in PASSWORDS})
    env["COMPOSE_DISABLE_ENV_FILE"] = "1"

    def compose(*args: str) -> None:
        subprocess.run(command + list(args), check=True, env=env, cwd=ROOT)

    compose("config", "--quiet")
    print(f"Starting disposable Compose project {project}", flush=True)
    try:
        compose("build", "investigator")
        compose("run", "--rm", "--no-deps", "-T", "download")
        compose("up", "-d", "--wait", "db", "catalog", "checkout", "models", "investigator")
        compose("run", "--rm", "--no-deps", "-T", "fixture")
        compose(
            "run",
            "--rm",
            "--no-deps",
            "-T",
            "investigator",
            "python",
            "-m",
            "stage2.retrieval_eval",
        )
    finally:
        compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    try:
        run()
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"Lab stopped. {exc}", file=sys.stderr)
        sys.exit(1)
