"""Checks of the recommendation. They need a terminal with ROS 2 Jazzy."""

import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from check_topic import suggested_segment
from run import HERE, KIB, TRACE_SIZE, environment, transmit

COUNT, RATE_HZ = 60, 30


@pytest.mark.parametrize(("image_kib", "segment_kib"), [(100, 512), (511, 512), (512, 1024), (900, 1024), (6075, 8192)])
def test_suggested_segment_is_larger_than_the_image(image_kib: int, segment_kib: int) -> None:
    assert suggested_segment(image_kib * KIB) == segment_kib * KIB


def test_profile_sets_the_segment_and_replaces_the_default_transports() -> None:
    profile = environment("shm_1024k")["FASTRTPS_DEFAULT_PROFILES_FILE"]
    values = {element.tag.split("}")[1]: element.text for element in ElementTree.parse(profile).iter()}
    assert values["segment_size"] == str(1024 * KIB)
    assert values["useBuiltinTransports"] == "false"


def test_unknown_configuration_is_an_error() -> None:
    with pytest.raises(ValueError):
        environment("typo")


@pytest.mark.parametrize("config", ["shm_1024k", "udp_only"])
def test_recommended_configurations_lose_no_image(config: str) -> None:
    assert transmit(config, TRACE_SIZE, "best_effort", COUNT)["frames"] == list(range(COUNT))


@pytest.mark.parametrize(("size", "exit_code"), [(128 * KIB, 0), (TRACE_SIZE, 1)])
def test_check_topic_warns_only_when_the_image_does_not_fit(size: int, exit_code: int) -> None:
    env = environment("udp_only")
    publisher = subprocess.Popen(
        [sys.executable, str(HERE / "publisher.py"), str(size), str(COUNT), str(RATE_HZ), "best_effort"], env=env)
    try:
        check = subprocess.run([sys.executable, str(HERE / "check_topic.py"), "/image"], env=env, timeout=30, check=False)
    finally:
        publisher.wait(timeout=30)
    assert check.returncode == exit_code
