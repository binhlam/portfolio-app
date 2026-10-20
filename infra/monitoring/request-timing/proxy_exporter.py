"""Small bounded-label exporter for Nginx JSON timing logs (stdlib only)."""

import argparse
import collections
import json
import math
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BOUNDS = (.001, .005, .01, .025, .05, .1, .25, .5, 1, 2, 5, 10, 30, math.inf)
STAGES = ("request_seconds", "upstream_connect_seconds", "upstream_header_seconds", "upstream_seconds")
ROUTES = {"/api/projects", "/api/projects/{project_id}", "/api/analytics/profile",
          "/api/analytics/public_stats", "/api/health"}


class Metrics:
    def __init__(self, role):
        self.role = role
        self.lock = threading.Lock()
        self.requests = collections.Counter()
        self.histograms = {}
        self.last_line = 0
        self.bad_lines = 0

    def observe(self, line):
        try:
            item = json.loads(line)
            route = item["route"] if item["route"] in ROUTES else "other"
            method = item["method"] if item["method"] in {"GET", "PUT", "POST", "DELETE", "PATCH", "OPTIONS", "HEAD"} else "OTHER"
            status = str(int(item["status"]) // 100) + "xx"
            with self.lock:
                self.requests[(method, route, status)] += 1
                for stage in STAGES:
                    try:
                        value = float(item[stage])
                        if not math.isfinite(value) or value < 0:
                            continue
                    except (ValueError, KeyError):
                        continue  # Retries have comma-separated values; do not invent a total.
                    key = method, route, stage
                    buckets, total, count = self.histograms.get(key, ([0] * len(BOUNDS), 0, 0))
                    for i, bound in enumerate(BOUNDS):
                        buckets[i] += value <= bound
                    self.histograms[key] = buckets, total + value, count + 1
                self.last_line = time.time()
        except (ValueError, KeyError, TypeError):
            self.bad_lines += 1

    def render(self):
        def labels(items):
            return ",".join(k + "=" + json.dumps(str(v)) for k, v in items.items())
        lines = ["# TYPE portfolio_proxy_requests_total counter",
                 "# TYPE portfolio_proxy_stage_seconds histogram"]
        with self.lock:
            for (method, route, status), count in self.requests.items():
                ls = labels(dict(role=self.role, method=method, route=route, status=status))
                lines.append(f"portfolio_proxy_requests_total{{{ls}}} {count}")
            for (method, route, stage), (buckets, total, count) in self.histograms.items():
                base = dict(role=self.role, method=method, route=route, stage=stage)
                for bound, value in zip(BOUNDS, buckets):
                    ls = labels(dict(base, le="+Inf" if math.isinf(bound) else str(bound)))
                    lines.append(f"portfolio_proxy_stage_seconds_bucket{{{ls}}} {value}")
                ls = labels(base)
                lines += [f"portfolio_proxy_stage_seconds_sum{{{ls}}} {total}",
                          f"portfolio_proxy_stage_seconds_count{{{ls}}} {count}"]
            lines += [f'portfolio_proxy_last_log_timestamp_seconds{{role="{self.role}"}} {self.last_line}',
                      f'portfolio_proxy_parse_errors_total{{role="{self.role}"}} {self.bad_lines}']
        if self.role == "edge":
            ticks = os.sysconf("SC_CLK_TCK")
            modes = ["user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal"]
            for line in Path("/proc/stat").read_text().splitlines():
                fields = line.split()
                if fields and fields[0].startswith("cpu") and fields[0] != "cpu":
                    for mode, value in zip(modes, fields[1:]):
                        lines.append(f'portfolio_edge_cpu_seconds_total{{cpu="{fields[0]}",mode="{mode}"}} {int(value)/ticks}')
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    lines.append(f"portfolio_edge_memory_available_bytes {int(line.split()[1])*1024}")
        return ("\n".join(lines) + "\n").encode()


def follow(path, metrics):
    position, inode = 0, None
    while True:
        try:
            stat = path.stat()
            if stat.st_ino != inode or stat.st_size < position:
                position, inode = 0, stat.st_ino
            with path.open() as stream:
                stream.seek(position)
                while True:
                    previous = stream.tell()
                    line = stream.readline()
                    if not line or not line.endswith("\n"):
                        position = previous
                        break
                    metrics.observe(line)
                    position = stream.tell()
        except FileNotFoundError:
            pass
        time.sleep(.25)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=["edge", "private"], required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9114)
    args = parser.parse_args()
    metrics = Metrics(args.role)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/metrics":
                self.send_error(404)
                return
            body = metrics.render()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    threading.Thread(target=follow, args=(args.log, metrics), daemon=True).start()
    ThreadingHTTPServer((args.bind, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
