"""Prometheus worker lifecycle; multiprocess files reset once per container start."""

import os
from pathlib import Path

from prometheus_client import multiprocess


def on_starting(server):
    directory = Path(os.environ["PROMETHEUS_MULTIPROC_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    for file in directory.glob("*.db"):
        file.unlink()


def child_exit(server, worker):
    multiprocess.mark_process_dead(worker.pid)
