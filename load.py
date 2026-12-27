"""Repeat the 640x480 case with a quiet computer and with busy processors.

Usage: python load.py

Also checks which node needs the larger segment: the one that sends or the one that receives.
"""

import csv
import multiprocessing
import os

from run import HERE, TRACE_SIZE, transmit

REPEATS, COUNT = 8, 100
# publisher configuration, subscriber configuration, are the processors busy?
CASES = [
    ("default", "default", False),
    ("default", "default", True),
    ("shm_1024k", "shm_1024k", True),
    ("shm_1024k", "default", False),
    ("default", "shm_1024k", False),
]


def spin() -> None:
    while True:
        pass


def main() -> None:
    with (HERE / "results" / "load.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["publisher", "subscriber", "busy", "sent", "received"])
        for repeat in range(REPEATS):
            for publisher, subscriber, busy in CASES[repeat % len(CASES):] + CASES[:repeat % len(CASES)]:
                workers = [multiprocessing.Process(target=spin, daemon=True) for _ in range(os.cpu_count() if busy else 0)]
                for worker in workers:
                    worker.start()
                frames = transmit(publisher, TRACE_SIZE, "best_effort", COUNT, subscriber)["frames"]
                for worker in workers:
                    worker.terminate()
                    worker.join()
                row = [publisher, subscriber, busy, COUNT, len(frames)]
                writer.writerow(row)
                file.flush()
                print(*row, flush=True)


if __name__ == "__main__":
    main()
