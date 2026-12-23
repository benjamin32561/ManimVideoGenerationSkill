"""Hide the black frames a video opens on: ``cover_start.py <in.mp4> <out.mp4>``.

The first event starts ``motion.start_offset`` in, so a video opens on a few black frames. Between
episodes that share a frame they show as a blink. This holds the first real picture over them.
Only the first keyframe interval is encoded again; the rest of the picture and the sound are copied. Run it on
a delivered video, not on one that should fade in from black.
"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np

LOOK = 30
VISIBLE = 25
SMALL = (320, 180)


def run(*command: object) -> bytes:
    """Run a command and return its output.

    Args:
        *command: The program and its arguments.

    Returns:
        Its standard output.
    """
    return subprocess.run([str(c) for c in command], check=True, capture_output=True).stdout


def first_picture(video: Path) -> int:
    """The index of the first frame that differs visibly from frame 0 (0 if none of the first ``LOOK`` does)."""
    raw = run("ffmpeg", "-v", "error", "-i", video, "-frames:v", LOOK, "-vf",
              f"scale={SMALL[0]}:{SMALL[1]},format=gray", "-f", "rawvideo", "-")
    frames = np.frombuffer(raw, np.uint8).reshape(-1, SMALL[0] * SMALL[1]).astype(int)
    return next((i for i, f in enumerate(frames) if np.abs(f - frames[0]).max() > VISIBLE), 0)


def cover(video: Path, out: Path) -> int:
    """Write ``video`` to ``out`` with its first picture held over the frames before it.

    Args:
        video: The video.
        out: Where to write; not the same file.

    Returns:
        How many frames were covered.
    """
    black = first_picture(video)
    probe = json.loads(run("ffprobe", "-v", "error", "-select_streams", "v", "-of", "json", "-show_entries",
                           "stream=pix_fmt,r_frame_rate,time_base:packet=pts_time,flags", "-read_intervals", "%+40", video))
    stream = probe["streams"][0]
    keys = [float(p["pts_time"]) for p in probe["packets"] if "K" in p["flags"]]
    up, down = (int(v) for v in stream["r_frame_rate"].split("/"))
    scale = stream["time_base"].split("/")[1]
    with tempfile.TemporaryDirectory() as folder:
        head, tail, parts = (Path(folder, n) for n in ("head.mp4", "tail.mp4", "parts.txt"))
        run("ffmpeg", "-v", "error", "-i", video, "-an", "-frames:v", round(keys[1] * up / down), "-vf",
            f"trim=start_frame={black},setpts=PTS-STARTPTS,tpad=start={black}:start_mode=clone",
            "-c:v", "libx264", "-crf", 12, "-preset", "slow", "-pix_fmt", stream["pix_fmt"],
            "-video_track_timescale", scale, head)
        run("ffmpeg", "-v", "error", "-ss", keys[1], "-i", video, "-an", "-c", "copy",
            "-video_track_timescale", scale, tail)
        parts.write_text(f"file '{head}'\nfile '{tail}'\n")
        run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", parts, "-i", video, "-map", "0:v",
            "-map", "1:a", "-c", "copy", "-movflags", "+faststart", out)
    return black


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    print(f"covered {cover(args.video, args.out)} frame(s): {args.out}")
