"""Draw figures/loss.png from the CSV files in results/."""

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

HERE = Path(__file__).parent
SEGMENT_KIB = 512
LEFT = {
    "default": ("Default (512 KiB segment)", "#c0392b", "o"),
    "large_data": ("LARGE_DATA mode", "#e08e0b", "s"),
    "udp_only": ("UDP only", "#2471a3", "^"),
    "shm_65536k": ("64 MiB segment", "#1e8449", "D"),
}
RIGHT = {
    "shm_1024k": ("1 MiB segment", "#c0392b", "o"),
    "shm_2048k": ("2 MiB segment", "#e08e0b", "s"),
    "shm_4096k": ("4 MiB segment", "#2471a3", "^"),
}


def load(name: str) -> dict[str, dict[int, list[float]]]:
    """Percentage of images lost: configuration -> size in KiB -> one value per run."""
    loss: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    with (HERE / "results" / f"{name}.csv").open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            sent, received = int(row["sent"]), int(row["received"])
            loss[row["config"]][int(row["size_kib"])].append(100 * (sent - received) / sent)
    return loss


def draw(axis, name: str, styles: dict[str, tuple[str, str, str]]) -> None:
    loss = load(name)
    for config, (label, color, marker) in styles.items():
        sizes = sorted(loss[config])
        means = [sum(loss[config][s]) / len(loss[config][s]) for s in sizes]
        axis.plot(sizes, means, color=color, marker=marker, label=label, linewidth=2)
        for size in sizes:  # every run, not only the mean
            axis.scatter([size] * len(loss[config][size]), loss[config][size], color=color, s=12, alpha=0.4)
    axis.set_xscale("log", base=2)
    ticks = sorted({s for sizes in loss.values() for s in sizes})
    axis.set_xticks(ticks, [str(t) for t in ticks], rotation=45)
    axis.minorticks_off()
    axis.set_ylim(-3, 103)
    axis.set_xlabel("Image size (KiB)")
    axis.grid(alpha=0.25)
    axis.spines[["top", "right"]].set_visible(False)
    axis.legend(frameon=False, loc="upper left")


def main() -> None:
    figure, (left, right) = plt.subplots(1, 2, figsize=(12, 4.6), sharey=True)
    draw(left, "sizes", LEFT)
    left.axvline(SEGMENT_KIB, color="gray", linestyle="--", linewidth=1)
    left.set_title("Images lost, by transport configuration", loc="left", fontsize=11)
    left.set_ylabel("Images lost (%)")
    draw(right, "segment", RIGHT)
    right.set_title("The threshold, by segment size", loc="left", fontsize=11)
    figure.tight_layout()
    (HERE / "figures").mkdir(exist_ok=True)
    figure.savefig(HERE / "figures" / "loss.png", dpi=150)


if __name__ == "__main__":
    main()
