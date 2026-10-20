"""Host-side outage drill, restricted to the disposable cache-lab Compose project."""

import json
import subprocess
import time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[3]
COMPOSE = ["docker", "compose", "-f", str(ROOT / "compose.cache-lab.yml")]
URL = "http://127.0.0.1:18082/api/projects/lab-project-00"
COOKIE = "portfolio_admin_session=local-cache-lab-test-session"


def run(*args):
    return subprocess.run(
        COMPOSE + list(args), check=True, capture_output=True, text=True
    ).stdout.strip()


def request(payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "Cookie": COOKIE}
    with urlopen(
        Request(URL, data=data, headers=headers, method="GET" if payload is None else "PUT"),
        timeout=15,
    ) as response:
        assert response.status == 200
        return json.load(response)


def pending():
    return int(
        run(
            "exec",
            "-T",
            "db",
            "psql",
            "-U",
            "lab",
            "-d",
            "cache_lab",
            "-Atc",
            "SELECT count(*) FROM cache_invalidations",
        )
    )


for attempt in range(30):
    try:
        original = request()
        break
    except Exception:
        if attempt == 29:
            raise
        time.sleep(1)
request()  # Warm cache before interrupting Redis.
try:
    run("stop", "redis")
    assert request()["title"] == original["title"]
    changed = dict(request(), title=original["title"] + " outage probe")
    saved = request(changed)
    assert saved["title"] == changed["title"]
    queued = pending()
    assert queued > 0
    started = time.perf_counter()
    run("start", "redis")
    deadline = time.monotonic() + 15
    while pending() and time.monotonic() < deadline:
        time.sleep(0.25)
    assert pending() == 0
    assert request()["title"] == changed["title"]
    result = {
        "redis_actually_stopped": True,
        "database_fallback_read": True,
        "write_committed_during_outage": True,
        "pending_invalidations": queued,
        "retry_drained": True,
        "recovery_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    (ROOT / ".local/results/outage-probe.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))
finally:
    run("start", "redis")
    current = request()
    request(dict(current, title=original["title"]))
