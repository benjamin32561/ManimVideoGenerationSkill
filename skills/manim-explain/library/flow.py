"""Shape library: things that flow along a path, and traces that draw themselves.

Every component is ``name(spec, kit) -> Mobject`` in canvas pixels and palette tokens. Their
numeric fields are meant for the ``tween`` action.
"""

import manimgx as m
import numpy as np

from explain.objects import Kit


def along(points: list[list[float]], share: np.ndarray) -> np.ndarray:
    """Points at given shares of a polyline's length.

    Args:
        points: Two or more ``[x, y]`` points (px).
        share: Shares from 0 (start) to 1 (end).

    Returns:
        ``(n, 2)`` points (px).
    """
    path = np.asarray(points, dtype=float)
    lengths = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    at = np.clip(share, 0.0, 1.0) * lengths[-1]
    return np.stack([np.interp(at, lengths, path[:, 0]), np.interp(at, lengths, path[:, 1])], axis=1)


def stream(spec: dict, kit: Kit) -> m.Mobject:
    """Particles streaming along a path: raise ``phase`` to make them flow (1 = one full trip).

    Particles fade in at the start and out at the end, so the stream has no seams. The
    object's box is the whole path, whatever the phase.

    Fields:
        points: The path (px).
        phase: Progress of the flow; tween it with ``ease: linear``.
        count: How many particles share the path.
        r: Particle radius (px).
        color: Palette token.
        spread: Sideways scatter (px), default 0.
        seed: Scatter seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of dots.
    """
    count, r = int(spec["count"]), float(spec["r"])
    share = (np.arange(count) / count + float(spec["phase"])) % 1.0
    scatter = np.random.default_rng(int(spec.get("seed", 1))).uniform(-1, 1, (count, 2)) * spec.get("spread", 0.0)
    fade = np.clip(np.minimum(share, 1 - share) / 0.12, 0.0, 1.0)
    dots = [m.Circle(radius=kit.units(r), color=kit.color(spec["color"]), fill_opacity=float(f), stroke_width=0)
            .move_to(kit.pt(*(p + s))) for p, s, f in zip(along(spec["points"], share), scatter, fade, strict=True)]
    return m.VGroup(*dots)


def trace(spec: dict, kit: Kit) -> m.Mobject:
    """A plotted line that draws itself with a playhead dot: tween ``progress`` from 0 to 1.

    Fields:
        points: The sampled curve (px), at least two points.
        progress: Share drawn so far, by horizontal position when x only grows, else by length.
        stroke: Palette token.
        stroke_width: Width (px), default 4.
        dot_r: Playhead radius (px), default 0 (no dot); it shows only while drawing.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the drawn part and the dot.
    """
    path = np.asarray(spec["points"], dtype=float)
    progress = float(np.clip(spec["progress"], 0.0, 1.0))
    if np.all(np.diff(path[:, 0]) > 0):
        x = path[0, 0] + progress * (path[-1, 0] - path[0, 0])
        head = np.array([x, np.interp(x, path[:, 0], path[:, 1])])
        body = np.vstack([path[path[:, 0] < x], head])
    else:
        head = along(spec["points"], np.array([progress]))[0]
        body = np.vstack([along(spec["points"], np.linspace(0, progress, max(int(len(path) * progress), 2)))])
    if len(body) < 2:
        body = np.vstack([body, body + 0.01])
    line = m.VMobject(color=kit.color(spec["stroke"]), stroke_width=kit.stroke(spec.get("stroke_width", 4)),
                      stroke_opacity=1.0 if progress > 0 else 0.0)
    line.set_points_as_corners([kit.pt(*p) for p in body])
    r = float(spec.get("dot_r", 0))
    dot = m.Circle(radius=kit.units(max(r, 0.1)), color=kit.color(spec["stroke"]), stroke_width=0,
                   fill_opacity=1.0 if r and 0 < progress < 1 else 0.0).move_to(kit.pt(*head))
    return m.VGroup(line, dot)
