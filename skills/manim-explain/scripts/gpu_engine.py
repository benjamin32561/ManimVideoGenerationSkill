"""The manimgx engine GPU workers draw with: the installed one, with one shader constant corrected.

manimgx 0.1.1 finds how much of a pixel an edge covers by dividing the change of an integral by
the change of the edge's height (``edge_area`` in its ``vector.wgsl``). For an almost level edge both are tiny.
Mesa's CPU driver rounds them alike; NVIDIA's compiler may reorder the arithmetic, so their
ratio jumps and level lines grow comb-shaped teeth. The shader already takes the edge's midpoint
when the height changes by less than 1e-5 px. ``patched_engine`` raises that to 1e-2 px, where
the midpoint is still exact to 1/800 of a pixel. GPU frames then match the CPU's (checked on
Tesla V100, driver 535: 0 of 203 frames differ, 44 without it).

The installed package is never changed: the copy lives in ``vulkan/build`` and links to it.
"""

import subprocess
from importlib.metadata import version
from pathlib import Path

import manimgx

from explain.device import LAYER_BUILD

SHADER_LINE = b"if (abs(yb - ya) < 1e-5) {"
CORRECTED = b"if (abs(yb - ya) < 1e-2) {"
ENGINE = "_engine.abi3.so"
IDLE_PERCENT = 5
IDLE_MIB = 2000


def patched_engine() -> Path:
    """Build the corrected copy of manimgx once per version.

    Returns:
        The directory to put first on ``PYTHONPATH``.

    Raises:
        RuntimeError: If the installed engine does not hold the shader line exactly once: another
            manimgx version, whose GPU frames must be compared with the CPU's before use.
    """
    installed = Path(manimgx.__file__).parent
    root = LAYER_BUILD / f"manimgx-{version('manimgx')}"
    package = root / "manimgx"
    engine = package / ENGINE
    if engine.is_file():
        return root
    data = (installed / ENGINE).read_bytes()
    if data.count(SHADER_LINE) != 1:
        raise RuntimeError(f"manimgx {version('manimgx')} does not hold the shader line gpu_engine.py corrects; "
                           "compare its GPU frames with the CPU's, then update or drop the correction")
    package.mkdir(parents=True, exist_ok=True)
    for part in installed.iterdir():
        link = package / part.name
        if part.name not in (ENGINE, "__pycache__") and not link.exists():
            link.symlink_to(part)
    partial = engine.with_suffix(".partial")
    partial.write_bytes(data.replace(SHADER_LINE, CORRECTED))
    partial.replace(engine)
    return root


def idle_gpus(most: int) -> list[int]:
    """The GPUs nobody is computing on, emptiest first.

    Args:
        most: How many to return at most.

    Returns:
        ``nvidia-smi`` indices.

    Raises:
        RuntimeError: If every GPU is busy.
    """
    out = subprocess.run(["nvidia-smi", "--query-gpu=index,utilization.gpu,memory.used",
                          "--format=csv,noheader,nounits"], capture_output=True, text=True, check=True).stdout
    rows = [tuple(int(v) for v in line.split(",")) for line in out.strip().splitlines()]
    idle = sorted((memory, index) for index, busy, memory in rows if busy <= IDLE_PERCENT and memory < IDLE_MIB)
    if not idle:
        raise RuntimeError("Every GPU is busy; render on the CPU or name GPUs")
    return [index for _, index in idle[:most]]
