# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""
Kill processes occupying the app's ports (8000, 3000).

Cross-platform: works on macOS, Linux, and Windows.

Usage:
    python app/kill_ports.py              # Kill both ports
    python app/kill_ports.py --port 8000  # Kill specific port
"""

import argparse
import os
import platform
import signal
import subprocess
import time

APP_PORTS = [8000, 3000]
IS_WINDOWS = platform.system() == "Windows"


def find_pids_on_port(port: int) -> list[int]:
    """Find all PIDs listening on the given port."""
    pids: set[int] = set()

    if IS_WINDOWS:
        try:
            result = subprocess.run(
                ["netstat", "-ano"],
                capture_output=True, text=True, timeout=10, check=False
            )
        except OSError:
            return []
        for line in result.stdout.splitlines():
            if f":{port}" in line and ("LISTENING" in line or "ESTABLISHED" in line):
                parts = line.split()
                if parts:
                    try:
                        pid = int(parts[-1])
                        if pid > 0:
                            pids.add(pid)
                    except ValueError:
                        pass
    else:
        # macOS / Linux: use lsof
        try:
            result = subprocess.run(
                ["lsof", "-ti", f":{port}"],
                capture_output=True, text=True, timeout=10, check=False
            )
        except OSError:
            return []
        for line in result.stdout.strip().splitlines():
            try:
                pid = int(line.strip())
                if pid > 0:
                    pids.add(pid)
            except ValueError:
                pass

    return list(pids)


def pid_exists(pid: int) -> bool:
    """Check if a PID actually exists."""
    if IS_WINDOWS:
        try:
            result = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}"],
                capture_output=True, text=True, timeout=5, check=False
            )
            return str(pid) in result.stdout
        except OSError:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except (ProcessLookupError, PermissionError):
            return False


def kill_pid(pid: int) -> bool:
    """Force-kill a process by PID."""
    if IS_WINDOWS:
        try:
            result = subprocess.run(
                ["taskkill", "/F", "/PID", str(pid), "/T"],
                capture_output=True, text=True, timeout=10, check=False
            )
            return result.returncode == 0 or "not found" in result.stderr.lower()
        except OSError:
            return False
    else:
        try:
            os.kill(pid, signal.SIGKILL)
            return True
        except (ProcessLookupError, PermissionError):
            return False


def kill_ports(ports: list[int]) -> int:
    """Kill all processes on the specified ports. Returns count of killed PIDs."""
    total_killed = 0
    for port in ports:
        pids = find_pids_on_port(port)
        for pid in pids:
            if not pid_exists(pid):
                continue
            if kill_pid(pid):
                total_killed += 1
                print(f"  Killed PID {pid} on port {port}")
            else:
                print(f"  Could not kill PID {pid} on port {port}")

    if total_killed > 0:
        time.sleep(1)

    return total_killed


def main():
    parser = argparse.ArgumentParser(description="Kill processes on app ports")
    parser.add_argument("--port", type=int, help="Specific port to kill")
    args = parser.parse_args()

    ports = [args.port] if args.port else APP_PORTS
    print(f"\n=== Killing processes on ports: {ports} ===\n")

    killed = kill_ports(ports)

    if killed == 0:
        print("  No active processes found on those ports.")
    else:
        print(f"\n  Killed {killed} process(es).")

    # Check for zombie sockets (Windows-specific issue)
    if IS_WINDOWS:
        for port in ports:
            pids = find_pids_on_port(port)
            live_pids = [p for p in pids if pid_exists(p)]
            if pids and not live_pids:
                print(f"  Note: Port {port} has orphan socket entries (TIME_WAIT). Will auto-clear in ~60s.")


if __name__ == "__main__":
    main()
