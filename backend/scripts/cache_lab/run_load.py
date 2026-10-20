"""Run sequential, fixed-arrival local probes and retain raw k6 + resource data."""

import argparse
import json
import subprocess
import threading
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("variant", choices=["baseline", "candidate", "uncached"])
parser.add_argument("--rates", nargs="+", type=int, default=[160, 400, 800])
parser.add_argument("--duration", default="30s")
parser.add_argument("--suffix", default="")
a = parser.parse_args()
root = Path(__file__).resolve().parents[3]
results = root / ".local/results"
compose = ["docker", "compose", "-f", str(root / "compose.cache-lab.yml")]
# Docker starting is not the same as the application being ready.
for attempt in range(30):
    ready = subprocess.run(
        compose
        + [
            "exec",
            "-T",
            a.variant,
            "python",
            "-c",
            "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2)",
        ],
        capture_output=True,
    )
    if ready.returncode == 0:
        break
    time.sleep(1)
else:
    raise RuntimeError("Local application did not become ready")
for rate in a.rates:
    run = f"{a.variant}-{rate}{a.suffix}"
    done = threading.Event()
    samples = []

    def monitor():
        while not done.is_set():
            names = subprocess.run(
                [
                    "docker",
                    "ps",
                    "--filter",
                    "label=com.docker.compose.project=portfolio-cache-lab",
                    "--format",
                    "{{.Names}}",
                ],
                capture_output=True,
                text=True,
            ).stdout.splitlines()
            command = ["docker", "stats", "--no-stream", "--format", "{{json .}}"] + names
            measured = subprocess.run(command, capture_output=True, text=True)
            samples.append(
                {
                    "time": time.time(),
                    "containers": [
                        json.loads(line)
                        for line in measured.stdout.splitlines()
                        if line.startswith("{")
                    ],
                }
            )
            done.wait(1)

    worker = threading.Thread(target=monitor)
    worker.start()
    start = time.time()
    with (results / f"{run}.log").open("w") as output:
        code = subprocess.run(
            compose
            + [
                "run",
                "--rm",
                "--no-deps",
                "-e",
                f"RATE={rate}",
                "-e",
                f"DURATION={a.duration}",
                "-e",
                f"TARGET=http://{a.variant}:8000",
                "-e",
                f"RUN={run}",
                "k6",
                "run",
                "/scripts/read.js",
            ],
            stdout=output,
            stderr=subprocess.STDOUT,
        ).returncode
    done.set()
    worker.join()
    (results / f"{run}-resources.json").write_text(
        json.dumps({"started": start, "finished": time.time(), "samples": samples}, indent=2)
    )
    path = results / f"{run}.json"
    if path.exists():
        metrics = json.loads(path.read_text())["metrics"]
        print(
            json.dumps(
                {
                    "run": run,
                    "exit": code,
                    "rps": metrics["http_reqs"]["values"]["rate"],
                    "p95": metrics["http_req_duration{phase:measured}"]["values"]["p(95)"],
                    "failed": metrics["http_req_failed"]["values"]["rate"],
                    "dropped": metrics.get("dropped_iterations", {})
                    .get("values", {})
                    .get("count", 0),
                }
            ),
            flush=True,
        )
    else:
        print(f"{run}: no summary; see log", flush=True)
    if code:
        break
