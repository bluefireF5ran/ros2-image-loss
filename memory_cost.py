"""Measure the shared memory used by idle nodes, for several segment sizes.

Usage: python memory_cost.py
"""

import csv
import subprocess
import sys
import time
from pathlib import Path

from run import HERE, clean_shared_memory, environment

CONFIGS = ["default", "shm_1024k", "shm_4096k", "shm_65536k"]
NODE_COUNTS = [1, 20]
NODE = "import rclpy; rclpy.init(); n = rclpy.create_node('idle'); print('ready', flush=True); rclpy.spin(n)"


def used_mib() -> float:
    """Memory really in use in /dev/shm, not the nominal size of the files."""
    return sum(p.stat().st_blocks * 512 for p in Path("/dev/shm").glob("*fast*")) / 2**20


def measure(config: str, count: int) -> float:
    clean_shared_memory()
    nodes = [subprocess.Popen([sys.executable, "-c", NODE], env=environment(config),
                              stdout=subprocess.PIPE, text=True) for _ in range(count)]
    try:
        for node in nodes:
            node.stdout.readline()
        time.sleep(1)
        return used_mib()
    finally:
        for node in nodes:
            node.kill()
        for node in nodes:
            node.wait()


def main() -> None:
    with (HERE / "results" / "memory.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["config", "nodes", "shared_memory_mib"])
        for config in CONFIGS:
            for count in NODE_COUNTS:
                row = [config, count, round(measure(config, count), 1)]
                writer.writerow(row)
                print(*row, flush=True)


if __name__ == "__main__":
    main()
