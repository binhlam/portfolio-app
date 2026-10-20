"""Linux process metrics alongside Prometheus' multiprocess application metrics."""
from __future__ import annotations

import os
from pathlib import Path

from prometheus_client import ProcessCollector
from prometheus_client.metrics_core import Metric


class BackendProcessCollector:
    """Read live Gunicorn master/descendant processes, with one series per PID.

    Never use the multiprocess files as a process inventory: counter files can
    outlive workers. Reading /proc also includes idle workers on every scrape.
    RSS summed across processes includes shared pages; it is not cgroup usage.
    """

    def __init__(self, proc: Path = Path("/proc"), pid: int | None = None):
        self.proc = proc
        self.pid = os.getpid() if pid is None else pid

    def describe(self):
        # A fresh scrape registry needs no eager process sampling at registration.
        return ()

    def _process(self, pid: int):
        try:
            stat = (self.proc / str(pid) / "stat").read_text()
            command, fields = stat.rsplit(")", 1)
            fields = fields.split()
            return command.split("(", 1)[1], fields[0], int(fields[1])
        except (OSError, ValueError, IndexError):
            # Exit races or an unavailable /proc must not break HTTP metrics.
            return None

    def _pids(self):
        current = self._process(self.pid)
        if current is None:
            return []
        parent = self._process(current[2])
        root = current[2] if parent and parent[0] == "gunicorn" else self.pid
        processes = {}
        try:
            for entry in self.proc.iterdir():
                if entry.name.isdecimal():
                    info = self._process(int(entry.name))
                    if info and info[1] not in {"Z", "X"}:
                        processes[int(entry.name)] = info[2]
        except OSError:
            return []
        selected = {root} if root in processes else set()
        while True:
            children = {pid for pid, ppid in processes.items() if ppid in selected}
            if children.issubset(selected):
                return sorted(selected)
            selected.update(children)

    def collect(self):
        families = {}
        for pid in self._pids():
            collector = ProcessCollector(pid=lambda pid=pid: pid, proc=str(self.proc), registry=None)
            try:
                metrics = collector.collect()
            except (OSError, ValueError, IndexError):
                continue
            for metric in metrics:
                family = families.setdefault(metric.name, Metric(metric.name, metric.documentation, metric.type))
                for sample in metric.samples:
                    family.add_sample(sample.name, {**sample.labels, "pid": str(pid)}, sample.value)
        return families.values()
