# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Cross-platform launcher for Invoice Review prototype.

Starts both the Express API server (port 8000) and Vite dev server (port 3000).
"""

import subprocess
import sys
import os
import signal
import time
from pathlib import Path

FRONTEND_PORT = 3000
BACKEND_PORT = 8000
ROOT = Path(__file__).parent


def kill_port(port: int):
    """Kill any process listening on the given port."""
    if sys.platform == "win32":
        result = subprocess.run(
            f'netstat -ano | findstr :{port}',
            shell=True, capture_output=True, text=True
        )
        for line in result.stdout.strip().splitlines():
            parts = line.split()
            if len(parts) >= 5 and f":{port}" in parts[1]:
                pid = parts[-1]
                if not pid.isdigit():
                    continue
                try:
                    subprocess.run(["taskkill", "/F", "/PID", pid],
                                   capture_output=True)
                    print(f"  Killed PID {pid} on port {port}")
                except Exception:
                    pass
    else:
        result = subprocess.run(
            ["lsof", "-ti", f":{port}"], capture_output=True, text=True
        )
        for pid in result.stdout.strip().splitlines():
            if not pid.strip().isdigit():
                continue
            subprocess.run(["kill", "-9", pid.strip()], capture_output=True)


def main():
    print("=" * 60)
    print("  Invoice Review Prototype — Starting Servers")
    print("=" * 60)

    # Kill existing processes on our ports
    print("\nCleaning up ports...")
    kill_port(FRONTEND_PORT)
    kill_port(BACKEND_PORT)
    time.sleep(1)

    processes = []

    # Start backend
    api_dir = ROOT / "api-server"
    if (api_dir / "package.json").exists():
        print(f"\nStarting API server on port {BACKEND_PORT}...")
        backend = subprocess.Popen(
            "npm run dev",
            shell=True,
            cwd=str(api_dir),
            env={**os.environ, "PORT": str(BACKEND_PORT)},
        )
        processes.append(backend)
    else:
        print(f"\nWARN: {api_dir}/package.json not found — skipping backend")

    # Start frontend
    ui_dir = ROOT / "ui"
    if (ui_dir / "package.json").exists():
        print(f"Starting UI dev server on port {FRONTEND_PORT}...")
        frontend = subprocess.Popen(
            "npm run dev",
            shell=True,
            cwd=str(ui_dir),
            env={**os.environ, "PORT": str(FRONTEND_PORT)},
        )
        processes.append(frontend)
    else:
        print(f"WARN: {ui_dir}/package.json not found — skipping frontend")

    if not processes:
        print("\nNo servers to start. Run 'npm install' in ui/ and api-server/ first.")
        return

    print(f"\n  Frontend: http://localhost:{FRONTEND_PORT}")
    print(f"  Backend:  http://localhost:{BACKEND_PORT}")
    print("\n  Press Ctrl+C to stop all servers.\n")

    try:
        for p in processes:
            p.wait()
    except KeyboardInterrupt:
        print("\n\nShutting down...")
        for p in processes:
            p.terminate()
        time.sleep(1)
        for p in processes:
            if p.poll() is None:
                p.kill()
        print("All servers stopped.")


if __name__ == "__main__":
    main()
