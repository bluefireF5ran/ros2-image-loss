"""Run the person detector once over every sequence and save the boxes.

Usage: python tracking/detect.py SEQUENCES_DIR MODEL.pt

Detections are saved before any image is dropped, so every configuration is compared with
exactly the same boxes.
"""

import sys
from pathlib import Path

import numpy as np
from ultralytics import YOLO

OUT = Path(__file__).parent / "detections"
MIN_CONFIDENCE = 0.3


def main() -> None:
    sequences, model = Path(sys.argv[1]), YOLO(sys.argv[2])
    OUT.mkdir(exist_ok=True)
    for truth in sorted(sequences.glob("*/gt.txt")):
        rows = []
        frames = sorted(truth.parent.glob("*.jpg"))
        for start in range(0, len(frames), 32):
            batch = [str(path) for path in frames[start:start + 32]]
            for offset, result in enumerate(model.predict(batch, classes=[0], conf=MIN_CONFIDENCE, verbose=False)):
                boxes = result.boxes
                for box, confidence in zip(boxes.xyxy.tolist(), boxes.conf.tolist()):
                    rows.append([start + offset, *box, confidence])
        np.savez_compressed(OUT / f"{truth.parent.name}.npz", boxes=np.array(rows), frames=len(frames))
        print(truth.parent.name, len(frames), "images,", len(rows), "boxes", flush=True)


if __name__ == "__main__":
    main()
