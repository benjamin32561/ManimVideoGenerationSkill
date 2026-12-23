"""Preview components without a video: ``gallery.py <specs.json> <out.png> [--style 3b1b]``.

``specs.json`` is a list of frames, drawn one per tile, left to right::

    [{"caption": "closed", "objects": [{"type": "component", "name": "membrane:channel", ...}]},
     {"caption": "opening", "sweep": {"open": [0, 1]}, "steps": 4, "objects": [...]}]

A frame with ``sweep`` becomes ``steps`` tiles, with those numeric fields of its last object
interpolated exactly as a ``tween`` does. Objects are ordinary layout objects in 1920 x 1080
canvas pixels. ``custom:`` components need ``--video demos/<series>/<slug>``.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import argparse
import json
import os

from PIL import Image, ImageDraw

from explain.device import Device, device_env

TILE_W = 960
CAPTION_H = 34


def expand(frames: list[dict]) -> list[tuple[str, list[dict]]]:
    """Turn sweeps into one tile per step.

    Args:
        frames: The frames as written.

    Returns:
        ``(caption, object specs)`` per tile.
    """
    from explain.actions import blend

    tiles = []
    for frame in frames:
        objects = frame["objects"]
        if "sweep" not in frame:
            tiles.append((frame.get("caption", ""), objects))
            continue
        steps = int(frame.get("steps", 5))
        for i in range(steps):
            t = i / (steps - 1)
            now = {name: blend(lo, hi, t) for name, (lo, hi) in frame["sweep"].items()}
            tiles.append((f"{frame.get('caption', '')} t={t:.2f}", [*objects[:-1], {**objects[-1], **now}]))
    return tiles


def main() -> None:
    """Draw every tile and save them as one sheet."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("specs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--style", default="3b1b")
    parser.add_argument("--video", type=Path, help="a video directory, for its custom.py")
    parser.add_argument("--columns", type=int, default=3)
    args = parser.parse_args()
    os.environ.update(device_env(Device()))

    import manimgx as m

    from explain.objects import Builder
    from explain.plan import Layout
    from explain.scene import configure
    from explain.styles import load_style

    style = load_style(args.style)
    configure(style)
    custom = args.video / "custom.py" if args.video else Path("/nonexistent")
    tiles = expand(json.loads(args.specs.read_text()))
    shots: list[Image.Image] = []
    size = (style.canvas.width, style.canvas.height)

    class Tile(m.Scene):
        """One still tile."""

        specs: list[dict] = []

        def construct(self) -> None:
            """Place the tile's objects and hold one frame."""
            layout = Layout({f"o{i}": s for i, s in enumerate(self.specs)}, {}, {}, {})
            self.add(*Builder(style, layout, custom).build_all().values())
            self.wait(1 / style.canvas.fps, frozen_frame=True)

    for _, specs in tiles:
        Tile.specs = specs
        grabbed: list[bytes] = []
        Tile().render(frames=lambda frame, grabbed=grabbed: grabbed.append(frame.pixels()))
        data = grabbed[-1]
        mode = "RGBA" if len(data) == size[0] * size[1] * 4 else "RGB"
        shots.append(Image.frombytes(mode, size, data).convert("RGB"))

    tile_h = TILE_W * size[1] // size[0]
    columns = min(args.columns, len(shots))
    rows = -(-len(shots) // columns)
    sheet = Image.new("RGB", (columns * TILE_W, rows * (tile_h + CAPTION_H)), "#303030")
    draw = ImageDraw.Draw(sheet)
    for i, ((caption, _), shot) in enumerate(zip(tiles, shots, strict=True)):
        x, y = (i % columns) * TILE_W, (i // columns) * (tile_h + CAPTION_H)
        sheet.paste(shot.resize((TILE_W, tile_h), Image.LANCZOS), (x, y))
        draw.text((x + 8, y + tile_h + 8), caption, fill="white", font_size=18)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.out)
    print(f"{args.out}: {len(shots)} tiles, {sheet.width} x {sheet.height}")


if __name__ == "__main__":
    main()
