# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Kill processes on prototype ports (3000 and 8000)."""

import subprocess
import sys

PORTS = [3000, 8000]


def kill_port(port: int):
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
                    print(f"Killed PID {pid} on port {port}")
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
            print(f"Killed PID {pid} on port {port}")


if __name__ == "__main__":
    for port in PORTS:
        kill_port(port)
    print("Done.")
