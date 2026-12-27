"""Receive images and print, as JSON, which ones arrived and how long they took.

Usage: python subscriber.py COUNT {best_effort|reliable}
"""

import json
import sys
import time

import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from rclpy.time import Time
from sensor_msgs.msg import Image

FIRST_IMAGE_TIMEOUT_S = 12.0
IDLE_TIMEOUT_S = 1.5


def main() -> None:
    count, reliability = int(sys.argv[1]), ReliabilityPolicy[sys.argv[2].upper()]
    rclpy.init()
    node = rclpy.create_node("image_subscriber")
    latency_ms: dict[int, float] = {}
    last_arrival = time.monotonic() + FIRST_IMAGE_TIMEOUT_S - IDLE_TIMEOUT_S

    def receive(image: Image) -> None:
        nonlocal last_arrival
        elapsed = node.get_clock().now() - Time.from_msg(image.header.stamp)
        latency_ms[int(image.header.frame_id)] = elapsed.nanoseconds / 1e6
        last_arrival = time.monotonic()

    node.create_subscription(Image, "/image", receive, QoSProfile(depth=5, reliability=reliability))
    while (count - 1) not in latency_ms and time.monotonic() - last_arrival < IDLE_TIMEOUT_S:
        rclpy.spin_once(node, timeout_sec=0.1)
    print(json.dumps({"frames": sorted(latency_ms), "latency_ms": sorted(latency_ms.values())}))


if __name__ == "__main__":
    main()
