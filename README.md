# Why does my ROS 2 camera lose images?

With ROS 2 Jazzy and its default middleware (Fast DDS), two nodes on the same computer can lose
images without any visible warning. A 640x480 colour camera is enough to see it.

**The fix:** give the node that publishes the images a shared memory segment larger than one image.

```bash
FASTRTPS_DEFAULT_PROFILES_FILE=profiles/shm_1024k.xml ros2 run your_package your_camera_node
```

| 640x480 colour at 30 images per second, best effort | Received | Lost |
|---|---|---|
| Default, 512 KiB segment (three runs) | 4820, 4403, 3967 of 5819 | 17 %, 24 %, 32 % |
| 1 MiB segment (one run) | 5819 of 5819 | 0 % |

## Is my camera affected?

```bash
python check_topic.py /camera/image_raw --write camera_shm.xml
```

```
/camera/image_raw: 900 KiB per image, 512 KiB segment
RISK: the image does not fit, so images can be lost without a visible warning
Use a segment of 1024 KiB in the node that publishes the images
```

The command measures the size of a real image. It cannot read the segment of another process, so
it assumes the default unless you pass `--segment-kib`.

## Why it happens

Fast DDS sends local messages through a block of shared memory, 512 KiB by default. When an image
does not fit, the publisher overwrites the first pieces before the reader has taken them.
With best effort nobody sends them again, and one missing piece loses the whole image. The
[documentation](https://fast-dds.docs.eprosima.com/en/2.14.x/fastdds/transport/shared_memory/shared_memory.html)
warns about this case. This repository measures how much it matters for images.

If that is the cause, a larger segment must move the point where losses start. It does:

![Images lost against image size](figures/loss.png)

| Segment | Largest size with no loss | Smallest size with losses |
|---|---|---|
| 512 KiB (default) | 384 KiB | 512 KiB |
| 1 MiB | 900 KiB | 1500 KiB |
| 2 MiB | 1500 KiB | 2048 KiB |
| 4 MiB | 3000 KiB | 4096 KiB |

## Which node needs the change?

Only the one that publishes. Eight runs of 100 images for each row, 640x480:

| Publisher | Subscriber | Processors | Mean loss | Range |
|---|---|---|---|---|
| default | default | idle | 28 % | 7 to 46 % |
| default | default | all busy | 16 % | 5 to 29 % |
| **1 MiB** | default | idle | **0 %** | always 0 |
| default | 1 MiB | idle | 41 % | 29 to 56 % |
| 1 MiB | 1 MiB | all busy | **0 %** | always 0 |

I expected more losses with busy processors, and that is not what happened. The difference between
the first two rows is not conclusive (permutation test, p = 0.06). So the segment size decides
whether images are lost, but I do not know yet what decides how many.

## Why is the default so small?

Because every process pays for it, including those that never send an image:

| Segment | 1 idle node | 20 idle nodes |
|---|---|---|
| 512 KiB (default) | 0.6 MiB | 13 MiB |
| 1 MiB | 1.2 MiB | 23 MiB |
| 4 MiB | 4.3 MiB | 86 MiB |
| 64 MiB | 67 MiB | 1342 MiB |

A large segment for the whole robot is a waste. A slightly larger one in the camera node is not.
I have not found the reason for 512 KiB written anywhere. The
[source code](https://github.com/eProsima/Fast-DDS/blob/2.14.x/src/cpp/rtps/transport/shared_mem/SharedMemTransport.cpp)
has a pending note to calculate it from the UDP buffers.

## Other ways to avoid it

| Option | Loss at 640x480 | Median latency | Note |
|---|---|---|---|
| Default, best effort | 6 to 30 % | 2.0 ms | |
| Default, reliable | 0 % | 12.6 ms | images are sent again, so they arrive late |
| UDP only | 0 % | 2.2 ms | `profiles/udp_only.xml` |
| 64 MiB segment, best effort | 0 % | 1.9 ms | |
| `LARGE_DATA` mode | 12 to 22 % | 2.0 ms | same 512 KiB segment in this version |

`LARGE_DATA` got a segment of 8500 KiB in [Fast DDS 3.2](https://github.com/eProsima/Fast-DDS/pull/5725),
the version of ROS 2 Kilted. That change is not in 2.14, the version of Jazzy. I have not measured Kilted.

Fast DDS does detect the problem and logs "Buffer is being invalidated, segment_size may be
insufficient". It is a warning, and by default only errors are shown.

## Does a robot that follows people notice?

Less than I feared. I took the images that arrived in the three default runs above and gave only
those to two trackers, over four annotated sequences (5819 images). When an image was missing, the
last known positions were kept.

| Images lost | ByteTrack: identity changes | StrongSORT: identity changes | StrongSORT: MOTA |
|---|---|---|---|
| 0 % | 28 | 19 | 0.930 |
| 17 % | 29 | 22 | 0.927 |
| 24 % | 26 | 15 | 0.928 |
| 32 % | 32 | 20 | 0.921 |

The losses are mostly one or two images in a row, and both trackers bridge them. The longest gap
was 14 images, about half a second. A system that needs every image could suffer more, but I have
not measured one.

## Limits

- One computer: Fast DDS 2.14.7 and `rmw_fastrtps_cpp` 8.4.4 in WSL2, not a robot. Python nodes.
- One publisher, one subscriber, 30 images per second. Several cameras or readers may need more
  than the minimum segment.
- Other programs were running during the sweeps and the long runs. The table of nodes was measured
  with nothing else running, and agrees on when losses appear.
- The percentage of images lost changes a lot between runs. The point where losses start does not.
- The sequences show real people and are not mine to share, so only the results are here.

## Run it

In a terminal with ROS 2 Jazzy:

```bash
python run.py sizes          # about 9 minutes
python run.py segment        # about 7 minutes
python run.py reliable       # about 3 minutes
python run.py trace          # about 14 minutes
python load.py               # about 4 minutes
python memory_cost.py        # about 1 minute
```

Then, with matplotlib installed, `python plot.py` draws the figure. `run.py` removes the Fast DDS
files left in `/dev/shm` before every run, so stop your other ROS 2 nodes first.

If you write your own test, do not set `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST`: it turns shared
memory on again even with a UDP only profile. It spoiled my first comparison.

## How it was made

I chose the question, the experiments and what to recommend. Claude Code wrote the code and ran it,
and I reviewed the results.

MIT licence.
