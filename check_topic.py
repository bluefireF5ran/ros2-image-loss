"""Tell whether the images of a topic fit in the Fast DDS shared memory segment.

Usage: python check_topic.py /camera/image_raw [--segment-kib 512] [--write camera_shm.xml]

Waits for one image, compares its size with the segment that the publisher uses, and
suggests a size. The segment of another process cannot be read from here, so it is the
Fast DDS default (512 KiB) unless --segment-kib says otherwise.
"""

import argparse
import sys
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from run import KIB, SHM_PROFILE

DEFAULT_SEGMENT_KIB = 512
TIMEOUT_S = 10.0


def suggested_segment(size: int) -> int:
    """Smallest power of two, in bytes, that is larger than the image."""
    segment = DEFAULT_SEGMENT_KIB * KIB
    while segment <= size:
        segment *= 2
    return segment


def message_size(topic: str) -> int | None:
    """Size in bytes of the first image that arrives, or None if there is none."""
    rclpy.init()
    node = rclpy.create_node("check_topic")
    sizes: list[int] = []
    node.create_subscription(Image, topic, lambda data: sizes.append(len(data)),
                             qos_profile_sensor_data, raw=True)
    deadline = time.monotonic() + TIMEOUT_S
    while not sizes and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
    node.destroy_node()
    rclpy.shutdown()
    return sizes[0] if sizes else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("topic")
    parser.add_argument("--segment-kib", type=int, default=DEFAULT_SEGMENT_KIB)
    parser.add_argument("--write", metavar="FILE", help="save a profile with the suggested segment")
    args = parser.parse_args()

    size = message_size(args.topic)
    if size is None:
        print(f"No image received on {args.topic} in {TIMEOUT_S:.0f} s")
        return 2
    fits = size < args.segment_kib * KIB
    print(f"{args.topic}: {size / KIB:.0f} KiB per image, {args.segment_kib} KiB segment")
    if fits:
        print("OK: the image fits in the segment")
        return 0
    segment = suggested_segment(size)
    print("RISK: the image does not fit, so images can be lost without a visible warning")
    print(f"Use a segment of {segment // KIB} KiB in the node that publishes the images")
    if args.write:
        with open(args.write, "w", encoding="utf-8") as file:
            file.write(SHM_PROFILE.format(size=segment))
        print(f"Saved. Start that node with FASTRTPS_DEFAULT_PROFILES_FILE={args.write}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
