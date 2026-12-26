"""Portable hashes and atomic publication under a fixed project directory."""

import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from incidentpilot.config import ARTIFACTS


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def publish(name: str, content: str, *, directory: Path = ARTIFACTS) -> Path:
    if not name or Path(name).name != name or name in {".", ".."} or ":" in name:
        raise ValueError("invalid artifact name")
    directory.mkdir(exist_ok=True)
    if directory.is_symlink() or directory.is_junction():
        raise ValueError("unsafe artifact directory")
    dest = directory / name
    with NamedTemporaryFile(dir=directory, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(content, encoding="utf-8", newline="\n")
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest
