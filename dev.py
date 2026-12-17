#!/usr/bin/env python3
"""Run LKam and restart it when source files change."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WATCHED_FILES = (ROOT / "run.py",)
WATCHED_DIRS = (ROOT / "src",)
POLL_INTERVAL = 0.5
DEBOUNCE_SECONDS = 0.25
STOP_TIMEOUT = 5.0


def source_snapshot() -> dict[Path, int]:
    snapshot: dict[Path, int] = {}
    for path in WATCHED_FILES:
        if path.exists():
            snapshot[path] = path.stat().st_mtime_ns
    for directory in WATCHED_DIRS:
        for path in directory.rglob("*.py"):
            if "__pycache__" not in path.parts:
                snapshot[path] = path.stat().st_mtime_ns
    return snapshot


def find_app_python() -> str:
    override = os.environ.get("LKAM_PYTHON")
    if override:
        return override
    for candidate in (
        ROOT / ".venv" / "Scripts" / "python.exe",
        ROOT / ".venv" / "bin" / "python",
    ):
        if candidate.is_file():
            return str(candidate)
    return sys.executable


def start_app(args: list[str]) -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [find_app_python(), str(ROOT / "run.py"), *args],
        cwd=ROOT,
    )


def stop_app(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=STOP_TIMEOUT)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def main() -> None:
    args = sys.argv[1:]
    print("[dev] Starting LKam; save a .py file to restart.", flush=True)
    process = start_app(args)
    snapshot = source_snapshot()
    try:
        while True:
            time.sleep(POLL_INTERVAL)
            if source_snapshot() == snapshot:
                continue
            time.sleep(DEBOUNCE_SECONDS)
            snapshot = source_snapshot()
            print("[dev] Change detected; restarting LKam.", flush=True)
            stop_app(process)
            process = start_app(args)
    except KeyboardInterrupt:
        print("\n[dev] Stopping LKam.", flush=True)
    finally:
        stop_app(process)


if __name__ == "__main__":
    main()
