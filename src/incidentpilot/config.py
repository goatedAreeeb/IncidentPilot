"""Versioned parameters for the synthetic testbed. All times are logical UTC."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts"
SCHEMA = "telemetry-v1"
GENERATOR = "stack-v1"
EPOCH = datetime(2026, 1, 1, tzinfo=UTC)
WINDOW = timedelta(seconds=10)
WINDOWS = 30
REQUESTS = 5
DEPENDENCIES = {
    "frontend": ("api",),
    "api": ("database", "cache", "upstream"),
    "database": (),
    "cache": (),
    "upstream": (),
}
MAX_EVENTS = WINDOWS * REQUESTS * len(DEPENDENCIES) * 3
