"""Start both local services; terminate only the child processes created by this launcher."""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    python = ROOT / "backend/.venv/bin/python"
    npm = shutil.which("npm")
    if not python.exists() or not npm or not (ROOT / "frontend/node_modules").exists():
        raise SystemExit("Install the backend and frontend dependencies first; see README.md.")
    children = []
    exit_code = 0

    def stop(signum, frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        children.append(subprocess.Popen(
            [str(python), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload", "--env-file", str(ROOT / ".env")],
            cwd=ROOT / "backend", start_new_session=True,
        ))
        children.append(subprocess.Popen([npm, "run", "dev"], cwd=ROOT / "frontend", start_new_session=True))
        print("Portfolio: http://127.0.0.1:5173/ | API: http://127.0.0.1:8000/docs", flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(0.3)
        exit_code = next((child.returncode for child in children if child.returncode is not None), 1)
    except KeyboardInterrupt:
        print("\nStopping Portfolio…", flush=True)
    finally:
        for child in children:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for child in children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())

