"""Restart the placeholder service when Python files change in development."""

import subprocess
import sys
import time
from pathlib import Path


def sources() -> dict[Path, int]:
    return {path: path.stat().st_mtime_ns for path in Path("/app").rglob("*.py")}


if __name__ == "__main__":
    process = subprocess.Popen([sys.executable, "-u", "main.py"])
    previous = sources()

    try:
        while True:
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
            process.wait()
