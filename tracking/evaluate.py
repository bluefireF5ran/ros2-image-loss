"""Track people using only the images that arrived, and count the mistakes.

Usage: python tracking/evaluate.py SEQUENCES_DIR REID_WEIGHTS.pt

Reads results/trace_<config>_<run>.json, written by "run.py trace". When an image is lost,
the last known boxes are kept, which is what a robot that follows a person would have.
"""

import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import motmetrics
import numpy as np
from boxmot.trackers.tracker_zoo import create_tracker, get_tracker_config

HERE = Path(__file__).parent
RESULTS = HERE.parent / "results"
TRACKERS = ["bytetrack", "strongsort"]  # by movement only, and by movement and appearance
METRICS = ["num_switches", "num_misses", "num_false_positives", "idf1", "mota"]
WORKERS = 4
NOTHING = ([], np.empty((0, 4)))


def load_truth(path: Path) -> dict[int, tuple[list[int], np.ndarray]]:
    """Frame (from 0) -> identities and boxes as x1, y1, x2, y2."""
    rows = np.loadtxt(path, delimiter=",")
    rows[:, 4:6] += rows[:, 2:4]
    return {int(f) - 1: (rows[rows[:, 0] == f, 1].astype(int).tolist(), rows[rows[:, 0] == f, 2:6])
            for f in np.unique(rows[:, 0])}


def centre_distance(truth: np.ndarray, found: np.ndarray) -> np.ndarray:
    """Distance between centres, and NaN beyond half the diagonal of the true box."""
    centres = [(boxes[:, :2] + boxes[:, 2:]) / 2 for boxes in (truth, found)]
    distance = np.linalg.norm(centres[0][:, None] - centres[1][None], axis=2)
    limit = np.linalg.norm(truth[:, 2:] - truth[:, :2], axis=1) / 2
    return np.where(distance <= limit[:, None], distance, np.nan)


def follow(job: tuple[str, str, Path, Path, set[int] | None]) -> motmetrics.MOTAccumulator:
    """Track one sequence with the frames that arrived and compare it with the truth."""
    tracker_name, _, sequence, weights, arrived = job
    tracker = create_tracker(tracker_name, get_tracker_config(tracker_name), reid_weights=weights,
                             device="cuda:0", half=False)
    boxes = np.load(HERE / "detections" / f"{sequence.name}.npz")["boxes"]
    truth = load_truth(sequence / "gt.txt")
    known = NOTHING
    result = motmetrics.MOTAccumulator(auto_id=True)
    for frame, path in enumerate(sorted(sequence.glob("*.jpg"))):
        if arrived is None or frame in arrived:
            found = boxes[boxes[:, 0] == frame, 1:]
            tracks = tracker.update(np.column_stack([found, np.zeros(len(found))]), cv2.imread(str(path)))
            known = (tracks[:, 4].astype(int).tolist(), tracks[:, :4]) if len(tracks) else NOTHING
        true_ids, true_boxes = truth.get(frame, NOTHING)
        result.update(true_ids, known[0], centre_distance(true_boxes, np.asarray(known[1], dtype=float)))
    return result


def main() -> None:
    sequences = sorted(path.parent for path in Path(sys.argv[1]).glob("*/gt.txt"))
    weights = Path(sys.argv[2])
    traces: dict[str, set[int] | None] = {"no_loss": None}
    for path in sorted(RESULTS.glob("trace_*.json")):
        traces[path.stem.removeprefix("trace_")] = set(json.loads(path.read_text(encoding="utf-8"))["frames"])

    jobs, lost, start = [], dict.fromkeys(traces, 0), 0
    for sequence in sequences:
        count = len(list(sequence.glob("*.jpg")))
        for trace, arrived in traces.items():
            here = None if arrived is None else {f - start for f in arrived if start <= f < start + count}
            lost[trace] += 0 if here is None else count - len(here)
            jobs += [(tracker, trace, sequence, weights, here) for tracker in TRACKERS]
        start += count
    with ProcessPoolExecutor(WORKERS) as pool:
        scores = list(pool.map(follow, jobs))

    rows = []
    for tracker in TRACKERS:
        for trace in traces:
            chosen = [(job[2].name, s) for job, s in zip(jobs, scores) if job[:2] == (tracker, trace)]
            table = motmetrics.metrics.create().compute_many(
                [s for _, s in chosen], names=[n for n, _ in chosen], metrics=METRICS, generate_overall=True)
            for name, values in table.iterrows():
                rows.append({"tracker": tracker, "trace": trace, "lost_percent": round(100 * lost[trace] / start, 1),
                             "sequence": name, "switches": int(values["num_switches"]),
                             "misses": int(values["num_misses"]),
                             "false_positives": int(values["num_false_positives"]),
                             "idf1": round(float(values["idf1"]), 3), "mota": round(float(values["mota"]), 3)})
    with (RESULTS / "tracking.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        if row["sequence"] == "OVERALL":
            print(*row.values())


if __name__ == "__main__":
    main()
