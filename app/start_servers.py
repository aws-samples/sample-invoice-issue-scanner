# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Start both the FastAPI backend and Vite frontend dev servers.

Cross-platform: works on macOS, Linux, and Windows.
If preferred ports (8000/3000) are in use, automatically picks the next
available port without killing existing processes.

Usage:
    python app/start_servers.py
"""

import os
import platform
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
API_DIR = Path(__file__).parent / "api-server"
UI_DIR = Path(__file__).parent / "ui"

API_PORT = 8000
UI_PORT = 3000
IS_WINDOWS = platform.system() == "Windows"

processes: list[subprocess.Popen] = []


def is_port_in_use(port: int) -> bool:
    """Check if a port is in use by attempting to connect to it."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        s.close()
        return True
    except (ConnectionRefusedError, OSError):
        s.close()
        return False


def find_available_port(preferred: int, max_attempts: int = 5) -> int:
    """Find an available port starting from the preferred port."""
    for offset in range(max_attempts):
        port = preferred + offset
        if not is_port_in_use(port):
            return port
    return preferred


def start_api(port: int = API_PORT):
    """Start the FastAPI server with uvicorn via uv (uses project venv)."""
    cmd = [
        "uv", "run", "python", "-m", "uvicorn",
        "main:app",
        "--host", "127.0.0.1",
        "--port", str(port),
        "--reload",
        "--app-dir", str(API_DIR),
    ]
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT) + os.pathsep + str(API_DIR)

    proc = subprocess.Popen(cmd, env=env, cwd=str(PROJECT_ROOT), shell=IS_WINDOWS)
    processes.append(proc)
    print(f"  API server starting on http://localhost:{port}")
    return proc


def start_ui(ui_port: int = UI_PORT, api_port: int = API_PORT):
    """Start the Vite dev server with API port configured."""
    if not (UI_DIR / "node_modules").exists():
        print("  Installing UI dependencies...")
        subprocess.run(
            ["npm", "install"], cwd=str(UI_DIR),
            shell=IS_WINDOWS, check=True
        )

    cmd = ["npm", "run", "dev", "--", "--port", str(ui_port)]
    env = os.environ.copy()
    env["VITE_API_PORT"] = str(api_port)

    proc = subprocess.Popen(cmd, cwd=str(UI_DIR), shell=IS_WINDOWS, env=env)
    processes.append(proc)
    print(f"  UI server starting on http://localhost:{ui_port} (API port: {api_port})")
    return proc


def cleanup(_signum=None, _frame=None):
    """Kill child processes on exit."""
    print("\n  Shutting down...")
    for proc in processes:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
    sys.exit(0)


def main():
    """Entry point — find available ports, start both servers."""
    print("\n=== Invoice Review System (Live) ===\n")
    print(f"  Project root: {PROJECT_ROOT}")

    # Find available ports (never force-kill existing processes)
    print(f"  [1/3] Finding available ports...")
    api_port = find_available_port(API_PORT)
    ui_port = find_available_port(UI_PORT)

    if api_port != API_PORT:
        print(f"    Port {API_PORT} in use — API will use {api_port}")
    if ui_port != UI_PORT:
        print(f"    Port {UI_PORT} in use — UI will use {ui_port}")

    signal.signal(signal.SIGINT, cleanup)
    if not IS_WINDOWS:
        signal.signal(signal.SIGTERM, cleanup)

    # Start both servers
    print("  [2/3] Starting servers...")
    start_api(api_port)
    time.sleep(2)
    start_ui(ui_port, api_port)

    print("\n  [3/3] Ready!")
    print(f"    API:  http://localhost:{api_port}/docs")
    print(f"    UI:   http://localhost:{ui_port}")
    print("\n  Press Ctrl+C to stop.\n")

    try:
        while True:
            for proc in processes:
                if proc.poll() is not None:
                    print(f"  Process {proc.pid} exited with code {proc.returncode}")
                    cleanup()
            time.sleep(2)
    except KeyboardInterrupt:
        cleanup()


if __name__ == "__main__":
    main()
