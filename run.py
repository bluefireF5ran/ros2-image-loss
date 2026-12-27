"""Run one sweep and append every run to a CSV file.

    python run.py sizes      loss against image size, for each transport configuration
    python run.py segment    does the threshold move with the shared memory segment?
    python run.py reliable   the same images with reliable QoS
    python run.py trace      which images of a long 640x480 sequence arrive (for tracking/)
"""

import csv
import itertools
import json
import os
import random
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
KIB = 1024
COUNT, RATE_HZ, REPEATS = 100, 30, 3
# The first name is for Fast DDS 2 (Jazzy) and the second for Fast DDS 3 (Kilted).
PROFILE_VARIABLES = ("FASTRTPS_DEFAULT_PROFILES_FILE", "FASTDDS_DEFAULT_PROFILES_FILE")
TRACE_COUNT = 5819  # images in the four tracking sequences
TRACE_SIZE = 640 * 480 * 3
TRACE_RUNS = [("default", 1), ("shm_1024k", 1), ("default", 2), ("default", 3)]

SHM_PROFILE = """<?xml version="1.0" encoding="UTF-8" ?>
<profiles xmlns="http://www.eprosima.com/XMLSchemas/fastRTPS_Profiles">
  <transport_descriptors>
    <transport_descriptor>
      <transport_id>shm</transport_id>
      <type>SHM</type>
      <segment_size>{size}</segment_size>
    </transport_descriptor>
    <transport_descriptor>
      <transport_id>udp</transport_id>
      <type>UDPv4</type>
    </transport_descriptor>
  </transport_descriptors>
  <participant profile_name="shm_segment" is_default_profile="true">
    <rtps>
      <userTransports>
        <transport_id>shm</transport_id>
        <transport_id>udp</transport_id>
      </userTransports>
      <useBuiltinTransports>false</useBuiltinTransports>
    </rtps>
  </participant>
</profiles>
"""


def environment(config: str) -> dict[str, str]:
    """Environment variables that select a transport configuration."""
    env = dict(os.environ, RMW_IMPLEMENTATION="rmw_fastrtps_cpp", ROS_DOMAIN_ID="77")
    # LOCALHOST makes rmw_fastrtps add shared memory again, even with a UDP only profile.
    env["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "SUBNET"
    for name in (*PROFILE_VARIABLES, "FASTDDS_BUILTIN_TRANSPORTS"):
        env.pop(name, None)
    if config == "udp_only":
        env.update(dict.fromkeys(PROFILE_VARIABLES, str(HERE / "profiles" / "udp_only.xml")))
    elif config == "large_data":
        env["FASTDDS_BUILTIN_TRANSPORTS"] = "LARGE_DATA"
    elif config.startswith("shm_"):
        kib = int(config.removeprefix("shm_").removesuffix("k"))
        path = HERE / "profiles" / f"{config}.xml"
        path.write_text(SHM_PROFILE.format(size=kib * KIB), encoding="utf-8")
        env.update(dict.fromkeys(PROFILE_VARIABLES, str(path)))
    elif config != "default":
        raise ValueError(config)
    return env


def clean_shared_memory() -> None:
    """Remove what earlier runs left in shared memory, so that every run starts equal."""
    for path in Path("/dev/shm").glob("*fast*"):
        path.unlink(missing_ok=True)


def transmit(config: str, size: int, reliability: str, count: int,
             subscriber_config: str | None = None) -> dict[str, list]:
    """Send the images and return the numbers and latencies of those that arrived."""
    clean_shared_memory()
    python = [sys.executable]
    receive = [*python, str(HERE / "subscriber.py"), str(count), reliability]
    send = [*python, str(HERE / "publisher.py"), str(size), str(count), str(RATE_HZ), reliability]
    subscriber = subprocess.Popen(receive, env=environment(subscriber_config or config), stdout=subprocess.PIPE, text=True)
    publisher = subprocess.run(send, env=environment(config), timeout=60 + count / RATE_HZ, check=False)
    output = subscriber.communicate(timeout=30)[0]
    if publisher.returncode != 0:
        raise RuntimeError(f"publisher failed with {config}, {size} bytes")
    return json.loads(output)


def measure(config: str, size: int, reliability: str) -> dict[str, object]:
    data = transmit(config, size, reliability, COUNT)
    latency = data["latency_ms"]
    return {
        "config": config,
        "reliability": reliability,
        "size_kib": size // KIB,
        "sent": COUNT,
        "received": len(data["frames"]),
        "median_ms": round(statistics.median(latency), 2) if latency else "",
    }


SWEEPS = {
    "sizes": (["default", "udp_only", "large_data", "shm_65536k"],
              [128, 256, 384, 512, 640, 900, 2048, 6075], ["best_effort"]),
    "segment": (["shm_1024k", "shm_2048k", "shm_4096k"],
                [256, 512, 900, 1500, 2048, 3000, 4096, 6075], ["best_effort"]),
    "reliable": (["default", "udp_only", "shm_65536k"], [256, 900, 6075], ["reliable"]),
}


def record_traces() -> None:
    for config, run in TRACE_RUNS:
        frames = transmit(config, TRACE_SIZE, "best_effort", TRACE_COUNT)["frames"]
        path = HERE / "results" / f"trace_{config}_{run}.json"
        path.write_text(json.dumps({"sent": TRACE_COUNT, "frames": frames}), encoding="utf-8")
        print(path.name, len(frames), "of", TRACE_COUNT, flush=True)


def main() -> None:
    name = sys.argv[1]
    if name == "trace":
        record_traces()
        return
    configs, sizes, reliabilities = SWEEPS[name]
    runs = list(itertools.product(configs, sizes, reliabilities)) * REPEATS
    random.Random(0).shuffle(runs)  # so that slow drifts do not favour one configuration
    path = HERE / "results" / f"{name}.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = None
        for index, (config, size, reliability) in enumerate(runs, 1):
            row = measure(config, size * KIB, reliability)
            if writer is None:
                writer = csv.DictWriter(file, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            file.flush()
            print(f"{index}/{len(runs)}", *row.values(), flush=True)


if __name__ == "__main__":
    main()
