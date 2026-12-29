"""Operator command for a fresh, disposable Compose project. Never shipped to the agent."""

import argparse
import importlib
import os
import secrets
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PASSWORDS = ("POSTGRES_PASSWORD", "CATALOG_PASSWORD", "PILOT_PASSWORD", "FIXTURE_PASSWORD")


class LabPrerequisiteError(RuntimeError):
    """A local prerequisite failed before the lab created any resources."""


def find_docker() -> str:
    """Honor PATH first, then use Docker Desktop's standard Windows install roots."""
    windows = sys.platform == "win32"
    found = shutil.which("docker.exe" if windows else "docker")
    if found:
        return found
    if windows:
        # Some launchers redirect LOCALAPPDATA even when the user's installation is visible.
        locations = (
            ("LOCALAPPDATA", "Programs/DockerDesktop"),
            ("USERPROFILE", "AppData/Local/Programs/DockerDesktop"),
            ("ProgramFiles", "Docker/Docker"),
            ("ProgramW6432", "Docker/Docker"),
        )
        for variable, directory in locations:
            root = os.environ.get(variable)
            if root and Path(root).is_absolute():
                candidate = Path(root) / directory / "resources/bin/docker.exe"
                if candidate.is_file():
                    return str(candidate)
    raise LabPrerequisiteError(
        "Docker CLI not found. Add the directory containing the Docker executable "
        "to PATH in this terminal, then retry."
    )


def check_engine(docker: str, env: dict[str, str]) -> None:
    """Distinguish a missing Compose plugin from an unreachable or incompatible daemon."""

    def probe(args: list[str], failure: str) -> str:
        try:
            result = subprocess.run(
                [docker, *args],
                cwd=ROOT,
                env=env,
                timeout=20,
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise LabPrerequisiteError(
                f"Docker {args[0]} timed out. Wait for Docker Desktop to finish starting and retry."
            ) from exc
        if result.returncode:
            message = result.stderr.lower()
            if args[0] == "info" and any(
                word in message
                for word in ("permission denied", "access is denied", "access denied")
            ):
                raise LabPrerequisiteError(
                    "Docker engine access denied. Use a terminal under the account that "
                    "started Docker Desktop and has access to the Linux engine."
                )
            raise LabPrerequisiteError(failure)
        return result.stdout.strip()

    compose_error = "Docker CLI found, but Docker Compose v2 or newer is unavailable."
    version = probe(["compose", "version", "--short"], compose_error)
    major = version.removeprefix("v").partition(".")[0]
    if not major.isdecimal() or int(major) < 2:
        raise LabPrerequisiteError(compose_error)
    engine = probe(
        ["info", "--format", "{{.OSType}}"],
        "Docker CLI and Compose found, but the engine is unreachable. "
        "Check Docker Desktop and the active Docker context.",
    )
    if engine != "linux":
        raise LabPrerequisiteError(
            "The selected Docker engine must run Linux containers. "
            "Switch Docker Desktop to Linux containers and retry."
        )


def run(*, forest: bool = False, check_only: bool = False, study: bool = False) -> Path | None:
    docker = find_docker()
    project = "pilot-" + secrets.token_hex(12)
    command = [docker, "compose", "-p", project, "-f", str(ROOT / "stage2" / "compose.yaml")]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COMPOSE_", "AWS_"))}
    if sys.platform == "win32":
        # Compose, Buildx and credential helpers inherit this process-local search path.
        env["PATH"] = os.pathsep.join([str(Path(docker).parent), env.get("PATH", os.defpath)])
    env["COMPOSE_DISABLE_ENV_FILE"] = "1"
    check_engine(docker, env)
    if forest:
        try:
            importlib.import_module("sklearn.ensemble")
        except (ImportError, OSError, ValueError) as exc:
            raise LabPrerequisiteError(
                "Isolation Forest is unavailable in this Python environment. "
                "Run python -m pip install -r requirements-eval.lock or omit --forest."
            ) from exc
    env = {**env, **{name: secrets.token_hex(24) for name in PASSWORDS}}

    output = ROOT / "artifacts" / "live" / project

    def compose(*args: str, source: str | None = None, dest: str | None = None) -> None:
        with ExitStack() as stack:
            stdin = stack.enter_context((output / source).open("rb")) if source else None
            stdout = stack.enter_context((output / dest).open("xb")) if dest else None
            subprocess.run(
                command + list(args), check=True, env=env, cwd=ROOT, stdin=stdin, stdout=stdout
            )

    compose("config", "--quiet")
    if check_only:
        return None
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
        if study:
            compose(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "checkout",
                "python",
                "-m",
                "stage2.decision_eval",
                dest="decisions.json",
            )
            compose("stop", "models")
            compose(
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "fixture",
                "python",
                "-m",
                "stage2.outage_check",
                dest="outage.json",
            )
    finally:
        compose("down", "--volumes", "--remove-orphans")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--study",
        action="store_true",
        help="Compare diagnostic prompts and stop the disposable model service to test outages",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check prerequisites and Compose configuration without building or starting the lab",
    )
    parser.add_argument(
        "--forest",
        action="store_true",
        help="Compare Isolation Forest with requirements-eval.lock installed",
    )
    args = parser.parse_args()
    try:
        result = run(forest=args.forest, check_only=args.check, study=args.study)
        if result is None:
            print("Lab checks passed. Docker Compose and the Linux engine are ready.")
        else:
            print("Lab results in", result)
    except (LabPrerequisiteError, OSError, subprocess.CalledProcessError) as exc:
        print(f"Lab stopped. {exc}", file=sys.stderr)
        sys.exit(1)
