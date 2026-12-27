"""Publish a fixed number of images, each one with its sequence number.

Usage: python publisher.py BYTES COUNT RATE_HZ {best_effort|reliable}
"""

import array
import sys
import time

import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image


def main() -> None:
    size, count, rate = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
    reliability = ReliabilityPolicy[sys.argv[4].upper()]
    rclpy.init()
    node = rclpy.create_node("image_publisher")
    publisher = node.create_publisher(Image, "/image", QoSProfile(depth=5, reliability=reliability))

    # The content does not matter, so the image is built only once.
    image = Image(height=1, width=size, encoding="mono8", step=size)
    image.data = array.array("B", bytes(size))

    # Nothing sent before discovery ends may count as a loss.
    deadline = time.monotonic() + 8
    while publisher.get_subscription_count() == 0:
        if time.monotonic() > deadline:
            sys.exit("no subscriber found")
        time.sleep(0.05)
    time.sleep(0.5)

    start = time.monotonic()
    for number in range(count):
        time.sleep(max(0.0, start + number / rate - time.monotonic()))
        image.header.frame_id = str(number)
        image.header.stamp = node.get_clock().now().to_msg()
        publisher.publish(image)
    time.sleep(1.0)


if __name__ == "__main__":
    main()
