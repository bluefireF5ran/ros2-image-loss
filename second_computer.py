"""A short sweep to repeat the main result on another computer or ROS 2 version.

Usage: python second_computer.py
"""

import csv
import itertools
import os
import random

from run import HERE, KIB, measure

CONFIGS = ["default", "large_data", "shm_1024k"]
if os.environ["ROS_DISTRO"] == "jazzy":
    CONFIGS.append("udp_only")  # that profile is written for Fast DDS 2 and does not load in Fast DDS 3
SIZES_KIB = [384, 512, 900]
REPEATS = 5


def main() -> None:
    runs = list(itertools.product(CONFIGS, SIZES_KIB)) * REPEATS
    random.Random(0).shuffle(runs)
    rows = [measure(config, size * KIB, "best_effort") for config, size in runs]
    path = HERE / "results" / f"second_computer_{os.environ['ROS_DISTRO']}.csv"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for config, size in itertools.product(CONFIGS, SIZES_KIB):
        lost = [row["sent"] - row["received"] for row in rows if (row["config"], row["size_kib"]) == (config, size)]
        print(f"LOST {config:12} {size:5} KiB  {sorted(lost)}")


if __name__ == "__main__":
    main()
