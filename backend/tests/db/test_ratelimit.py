"""The Redis token bucket. Set TEST_REDIS_URL, e.g. redis://127.0.0.1:6379/15."""

import os
import subprocess
import time
import uuid
from pathlib import Path

import pytest

URL = os.environ.get("TEST_REDIS_URL", "")
SCRIPT = Path(__file__).parents[2] / "app" / "core" / "ratelimit.lua"

pytestmark = pytest.mark.skipif(not URL, reason="TEST_REDIS_URL is not set")


def command(key: str, capacity: int, rate: float) -> list[str]:
    return ["redis-cli", "-u", URL, "--eval", str(SCRIPT), key, ",", str(capacity), str(rate)]


def take(key: str, capacity: int, rate: float) -> tuple[int, int, int]:
    out = subprocess.run(command(key, capacity, rate), capture_output=True, text=True, check=True)
    allowed, left, retry = (int(x) for x in out.stdout.split())
    return allowed, left, retry


def test_burst_is_capped_exactly_under_concurrency():
    key = f"rl:test:{uuid.uuid4().hex}"
    workers = [subprocess.Popen(command(key, 10, 0.001), stdout=subprocess.PIPE, text=True)
               for _ in range(40)]
    allowed = sum(int(w.communicate(timeout=30)[0].split()[0]) for w in workers)
    assert allowed == 10


def test_tokens_refill_and_retry_time_is_reported():
    key = f"rl:test:{uuid.uuid4().hex}"
    assert take(key, 1, 5)[0] == 1
    allowed, _, retry_ms = take(key, 1, 5)
    assert allowed == 0 and 0 < retry_ms <= 200
    time.sleep(0.25)
    assert take(key, 1, 5)[0] == 1
