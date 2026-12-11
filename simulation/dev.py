"""Restart the simulator on code changes and forward shutdown to its producer."""

import signal
import subprocess
import sys
import time
from pathlib import Path


def sources() -> dict[Path, int]:
    return {path: path.stat().st_mtime_ns for path in Path("/app").rglob("*.py")}


if __name__ == "__main__":
    process = subprocess.Popen([sys.executable, "-u", "main.py"])
    previous = sources()
    stopping = False

    def stop(_signum, _frame) -> None:
        global stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    try:
        while not stopping:
            time.sleep(1)
            current = sources()
            if current != previous:
                process.terminate()
                process.wait()
                process = subprocess.Popen([sys.executable, "-u", "main.py"])
                previous = current
            elif process.poll() is not None:
                raise SystemExit(process.returncode)
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=55)
