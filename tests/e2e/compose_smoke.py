"""Run the real Compose service in a disposable checkout, with no network or user data."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from incidentpilot.config import ROOT

IMAGE = "python:3.12.8-slim"
INPUTS = ("src", "configs", "runbooks", "web")
COMMAND = ["python", "-B", "-m", "incidentpilot", "demo", "db-pool", "--seed", "42"]


def run(root: Path, command: list[str]) -> str:
    return subprocess.run(
        command,
        cwd=root,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        timeout=90,
        env=dict(os.environ, PYTHONPATH=str(root / "src")),
    ).stdout.strip()


def copy_inputs(root: Path) -> None:
    paths = [ROOT / "testbed/compose.yaml", ROOT / "web/report.html"]
    paths.extend((ROOT / "src/incidentpilot").rglob("*.py"))
    paths.extend([ROOT / "configs/detection-v1.json", ROOT / "runbooks/triage-v1.json"])
    for source in paths:
        if source.is_symlink() or not source.resolve().is_relative_to(ROOT):
            raise ValueError("unexpected input location")
        dest = root / source.relative_to(ROOT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(source.read_bytes())


def check_service(service: dict, root: Path) -> None:
    if (
        service["image"] != IMAGE
        or service["command"] != COMMAND
        or service["network_mode"] != "none"
        or not service["read_only"]
        or service.get("privileged")
        or service.get("ports")
        or service.get("cap_add")
        or service["cap_drop"] != ["ALL"]
        or "no-new-privileges:true" not in service["security_opt"]
    ):
        raise ValueError("replay service deviates from the offline contract")
    mounts = service["volumes"]
    expected = {f"/app/{name}": root / name for name in (*INPUTS, "artifacts")}
    if len(mounts) != len(expected) or {m["target"] for m in mounts} != set(expected):
        raise ValueError("unexpected mount list")
    for m in mounts:
        target = m["target"]
        if (
            m["type"] != "bind"
            or Path(m["source"]).resolve() != expected[target]
            or m.get("read_only", False) != (target != "/app/artifacts")
        ):
            raise ValueError("unexpected bind mount or write access")


def smoke(root: Path) -> None:
    copy_inputs(root)
    compose = ["docker", "compose", "-p", f"ip-{uuid4().hex}", "-f", "testbed/compose.yaml"]
    service = json.loads(run(root, [*compose, "config", "--format", "json"]))["services"]["replay"]
    check_service(service, root)
    image = run(root, ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"])
    host = json.loads(run(root, [sys.executable, *COMMAND[1:]]))
    output = root / "artifacts"
    reference = root / "reference"
    output.rename(reference)
    output.mkdir()
    user = ["--user", f"{os.getuid()}:{os.getgid()}"] if os.name == "posix" else []
    container = json.loads(
        run(root, [*compose, "run", "--rm", "--no-deps", "--pull", "never", "-T", *user, "replay"])
    )
    if host["status"] != "complete" or host["lead"] != "database":
        raise AssertionError("seed 42 did not diagnose the expected service")
    expected = set()
    for key in ("report", "dashboard"):
        name = Path(host.pop(key)).name
        expected.add(name)
        if container.pop(key) != f"/app/artifacts/{name}":
            raise AssertionError(f"incorrect {key} output path")
        actual = (output / name).read_bytes()
        if not actual or actual != (reference / name).read_bytes():
            raise AssertionError(f"{key} differs between the CLI and Compose")
        print(f"{key} sha256={hashlib.sha256(actual).hexdigest()}")
    if {p.name for p in output.iterdir()} != expected or host != container:
        raise AssertionError("unexpected artifacts or mismatched replay summary")
    print(f"Verified isolated replay {host['run_id']} with {IMAGE} {image}")


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT, prefix="compose-test-") as directory:
        smoke(Path(directory).resolve())
