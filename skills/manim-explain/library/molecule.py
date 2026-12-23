"""Shape library: DNA, RNA, proteins and the machines that copy, read, cut and destroy them.

Every component is ``name(spec, kit) -> Mobject`` in canvas pixels (y down) and palette tokens.
``x``, ``y`` is the centre unless a docstring says otherwise, and every field described as 0-1 is
meant for the ``tween`` action. Functions ending in ``_sites`` (and ``strand_partner_y``,
``nanopore_signal``) are plain helpers for layout scripts: they take the same spec and return
canvas points, so labels and arrows can be aimed at a part of a shape.

Colours: DNA blue, RNA gold, protein pink, machines teal; A green, T and U red, G yellow, C blue.
"""

import json
from collections.abc import Callable
from functools import lru_cache, wraps

import manimgx as m
import numpy as np

from explain.objects import Kit

BASE_COLORS = {"A": "green", "T": "red", "U": "red", "G": "yellow", "C": "blue"}
PARTNER = {"A": "T", "T": "A", "U": "A", "G": "C", "C": "G"}
STOPS = ("UAA", "UAG", "UGA")
FILLER = "GATCCTGAACGTTAGCATCGGATTACAGCCTA"
KIND_COLORS = {"H": "gold", "P": "pink", "C": "purple"}
SITE_COLORS = {"enhancer": "green", "promoter": "gold", "gene": "purple"}
TAU = 2 * np.pi
_PHI = np.linspace(1e-4, np.pi, 400)
_SINC = np.sin(_PHI) / _PHI


# ---------------------------------------------------------------- geometry


def _ease(t: float | np.ndarray, a: float = 0.0, b: float = 1.0) -> float | np.ndarray:
    """Smoothstep of ``t`` over the interval from ``a`` to ``b``."""
    u = np.clip((np.asarray(t, dtype=float) - a) / (b - a), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def _share(spec: dict, name: str, default: float = 0.0) -> float:
    """A 0-1 field, clipped."""
    return float(np.clip(spec.get(name, default), 0.0, 1.0))


def _circle(x: float, y: float, rx: float, ry: float | None = None, n: int = 0) -> np.ndarray:
    """A closed ellipse, with as many corners as its size needs."""
    n = n or int(np.clip(8 + 4 * np.sqrt(max(rx, ry or 0, 0)), 10, 72))
    t = np.linspace(0, TAU, n + 1)
    return np.stack([x + rx * np.cos(t), y + (rx if ry is None else ry) * np.sin(t)], axis=1)


def _smooth(points: object, closed: bool = False, n: int = 8) -> np.ndarray:
    """A Catmull-Rom curve through points, ``n`` samples per span."""
    p = np.asarray(points, dtype=float)
    p = np.vstack([p[-1], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    a, b, c, d = (q[:, None, :] for q in (p[:-3], p[1:-2], p[2:-1], p[3:]))
    t = np.linspace(0, 1, n, endpoint=False)[None, :, None]
    curve = 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
    return np.vstack([curve.reshape(-1, 2), p[-2]])


def _normals(path: np.ndarray) -> np.ndarray:
    """Unit normals of a polyline (to the right of the direction of travel, on screen)."""
    d = np.gradient(path, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    return np.stack([-d[:, 1], d[:, 0]], axis=1)


def _tube(path: np.ndarray, width: float | np.ndarray) -> np.ndarray:
    """The closed outline of a band around a path, flat at its ends."""
    side = _normals(path) * (np.broadcast_to(width, len(path)) / 2)[:, None]
    ring = np.vstack([path + side, (path - side)[::-1]])
    return np.vstack([ring, ring[:1]])


def _lengths(path: np.ndarray) -> np.ndarray:
    """Cumulative length along a polyline."""
    d = np.diff(path, axis=0)
    return np.concatenate([[0.0], np.cumsum(np.hypot(d[:, 0], d[:, 1]))])


def _at(path: np.ndarray, s: object) -> np.ndarray:
    """Points at given lengths along a polyline; beyond its ends, straight on."""
    s, at = np.atleast_1d(np.asarray(s, dtype=float)), _lengths(path)
    out = np.stack([np.interp(s, at, path[:, 0]), np.interp(s, at, path[:, 1])], axis=1)
    for over, end, back in ((np.minimum(s, 0), path[0], path[1]), (np.minimum(at[-1] - s, 0), path[-1], path[-2])):
        u = (end - back) / max(np.hypot(*(end - back)), 1e-9)
        out -= over[:, None] * u
    return out


def _cut(path: np.ndarray, a: float, b: float) -> np.ndarray:
    """The part of a polyline between two lengths."""
    at = _lengths(path)
    a, b = np.clip([a, max(b, a + 0.01)], 0, at[-1])
    inside = path[(at > a) & (at < b)]
    return np.vstack([_at(path, a), inside, _at(path, b)])


def _arc(a: float, b: float, y: float, length: float, side: float, n: int = 40) -> np.ndarray:
    """An arc of fixed length from ``(a, y)`` to ``(b, y)``: it bulges into a full loop as they meet."""
    phi = float(np.interp(-min((b - a) / length, 1.0), -_SINC, _PHI))
    t, radius = np.linspace(-phi, phi, n), length / (2 * phi)
    return np.stack([(a + b) / 2 + radius * np.sin(t), y + side * radius * (np.cos(t) - np.cos(phi))], axis=1)


def _omega(a: float, b: float, y: float, length: float, side: float, neck: float) -> np.ndarray:
    """``_arc`` on a neck: down from ``a``, round the loop, and back up to ``b``."""
    foot = np.linspace(0, neck, 6)[:, None] * [0, side] if neck > 1 else np.zeros((1, 2))
    return np.vstack([foot[:-1] + [a, y], _arc(a, b, y + side * neck, length, side), foot[:-1][::-1] + [b, y]])


def _inside(points: np.ndarray, ring: np.ndarray) -> np.ndarray:
    """Which points lie inside a closed outline."""
    a, b, p = ring[:-1], ring[1:], points[:, None]
    span = (a[:, 1] > p[..., 1]) != (b[:, 1] > p[..., 1])
    rise = np.where(b[:, 1] == a[:, 1], 1e-9, b[:, 1] - a[:, 1])
    return (span & (p[..., 0] < (b[:, 0] - a[:, 0]) * (p[..., 1] - a[:, 1]) / rise + a[:, 0])).sum(1) % 2 == 1


def _blob(x: float, y: float, w: float, h: float, seed: int = 1, bump: float = 0.05, n: int = 72) -> np.ndarray:
    """An organic closed outline, about ``w`` by ``h``."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0, TAU, n + 1)
    k = np.arange(2, 7)[:, None]
    r = 1 + bump * (rng.uniform(0.4, 1, (5, 1)) * np.cos(k * t + rng.uniform(0, TAU, (5, 1)))).sum(0)
    ring = np.stack([r * np.cos(t), r * np.sin(t)], axis=1)
    low, high = ring.min(0), ring.max(0)
    return (ring - (low + high) / 2) / (high - low) * [w, h] + [x, y]


def _letters(sequence: str, n: int, start: int = 0) -> str:
    """``n`` bases: the sequence first, then a fixed filler."""
    text = sequence.upper()
    return "".join(text[i] if 0 <= i < len(text) else FILLER[i % len(FILLER)] for i in range(start, start + n))


def _purine(base: str) -> float:
    """Share of a base pair's length that this base takes: purines are the long ones."""
    return 0.57 if base in "AG" else 0.43


def _tile_shapes() -> dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Each base's outline: position across (in widths), whether at the tip, and tip relief."""
    point, bowl = [(-0.5, 0), (0, 1), (0.5, 0)], [(-0.5, 0), (-0.32, 0.7), (0, 1), (0.32, 0.7), (0.5, 0)]
    tips = {"A": point, "G": bowl, "T": [(a, -b) for a, b in point], "C": [(a, -b) for a, b in bowl]}
    tips["U"] = tips["T"]
    return {
        base: (
            np.array([0.5, -0.5, *(a for a, _ in tip), 0.5]),
            np.array([0.0, 0.0, *(1.0 for _ in tip), 0.0]),
            np.array([0.0, 0.0, *(b for _, b in tip), 0.0]),
        )
        for base, tip in tips.items()
    }


_TILES = _tile_shapes()


def _tiles(base: str, items: np.ndarray) -> np.ndarray:
    """Tiles of one base, ``(n, corners, 2)``: rows of foot x, y, direction x, y, length, width.

    Purine tips bulge and pyrimidine tips are hollow, so partners fit.
    """
    across, tip, relief = _TILES[base]
    foot, up, length, width = items[:, None, :2], items[:, None, 2:4], items[:, 4:5], items[:, 5:6]
    depth = np.sign(length) * np.minimum(0.2 * width, 0.4 * np.abs(length))
    side = np.stack([-up[..., 1], up[..., 0]], axis=2)
    return foot + (across * width)[..., None] * side + (tip * length + relief * depth)[..., None] * up


# ---------------------------------------------------------------- drawing


@lru_cache(maxsize=4096)
def _tint(color: str, shade: float) -> str:
    """Mix a hex colour towards white (``shade`` > 0) or black (< 0)."""
    rgb = np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], dtype=float)
    rgb += (np.array([255.0 if shade > 0 else 0.0] * 3) - rgb) * abs(shade)
    return "#" + "".join(f"{round(v):02x}" for v in rgb)


@lru_cache(maxsize=256)
def _glyph(kit: Kit, text: str) -> np.ndarray:
    """Outline of a short text, centred, one px per px of font size (y down)."""
    points = np.vstack(
        [part.points for part in kit.text(text, 100, "white", weight="BOLD").family_members_with_points()]
    )
    flat = points[:, :2] * [kit.px_per_unit / 100, -kit.px_per_unit / 100]
    return flat - (flat.min(0) + flat.max(0)) / 2


class _Ink:
    """Collects painted paths in drawing order; paths are ``(n, 2)`` arrays in canvas pixels.

    Args:
        kit: Unit conversion.
        angle: Turn the whole drawing by this many degrees (clockwise on screen).
        pivot: The point it turns about.
        mirror: Flip left and right about the pivot.
    """

    def __init__(self, kit: Kit, angle: float = 0.0, pivot: tuple[float, float] = (0, 0), mirror: bool = False) -> None:
        """Set up the placement shared by everything drawn."""
        self.kit = kit
        self.mobs: list[m.Mobject] = []
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        self.turn = np.array([[c, s], [-s, c]])
        if mirror:
            self.turn = np.diag([-1.0, 1.0]) @ self.turn
        self.still = angle == 0 and not mirror
        self.pivot = np.asarray(pivot, dtype=float)
        canvas = kit.style.canvas
        self.origin = np.array([canvas.width / 2, canvas.height / 2])

    def scene(self, points: np.ndarray) -> np.ndarray:
        """Canvas pixels to scene points."""
        if not self.still:
            points = (points - self.pivot) @ self.turn + self.pivot
        out = np.zeros((len(points), 3))
        out[:, :2] = (points - self.origin) * [1 / self.kit.px_per_unit, -1 / self.kit.px_per_unit]
        return out

    def add(self, points: np.ndarray, **look: object) -> None:
        """Add one path given as cubic segments in canvas pixels."""
        mob = m.VMobject(joint_type=m.LineJointType.ROUND, cap_style=m.CapStyleType.ROUND, **look)
        mob.set_points(self.scene(points))
        self.mobs.append(mob)

    @staticmethod
    def segments(paths: list[np.ndarray]) -> np.ndarray:
        """Polylines as cubic segments (four points each), one subpath per polyline."""
        points = np.concatenate(paths)
        keep = np.ones(len(points), dtype=bool)
        keep[np.cumsum([len(p) for p in paths]) - 1] = False
        start, end = points[:-1][keep[:-1]], points[1:][keep[:-1]]
        third = (end - start) / 3
        return np.stack([start, start + third, end - third, end], axis=1).reshape(-1, 2)

    def tint(self, color: str, shade: float) -> str:
        """A palette token, lightened or darkened."""
        return _tint(self.kit.color(color), round(shade, 2))

    def fill(
        self,
        paths: list[np.ndarray],
        color: str,
        shade: float = 0.0,
        to: float | None = None,
        opacity: float = 1.0,
        edge: float | None = None,
        edge_px: float = 3.0,
        toward: np.ndarray = m.DR,
    ) -> None:
        """Fill closed paths (a reversed path is a hole), flat or from ``shade`` to ``to``."""
        if not paths or opacity <= 0.003:
            return
        look: dict = {"fill_color": self.tint(color, shade), "fill_opacity": opacity, "stroke_width": 0}
        if edge is not None:
            look |= {
                "stroke_color": self.tint(color, edge),
                "stroke_width": self.kit.stroke(edge_px),
                "stroke_opacity": opacity,
            }
        self.add(self.segments(paths), **look)
        if to is not None:
            self.mobs[-1].set_fill([self.tint(color, shade), self.tint(color, to)], opacity)
            self.mobs[-1].set_sheen_direction(toward)

    def line(self, paths: list[np.ndarray], color: str, width: float, shade: float = 0.0, opacity: float = 1.0) -> None:
        """Stroke open paths with round ends."""
        if paths and opacity > 0.003 and width > 0.05:
            self.add(
                self.segments(paths),
                stroke_color=self.tint(color, shade),
                stroke_width=self.kit.stroke(width),
                stroke_opacity=opacity,
                fill_opacity=0,
            )

    def rope(self, paths: list[np.ndarray], color: str, width: float, shade: float = 0.0, opacity: float = 1.0) -> None:
        """A round cord: dark rim, body and a highlight."""
        self.line(paths, color, width, shade - 0.45, opacity)
        self.line(paths, color, max(width * 0.68, width - 8), shade, opacity)
        self.line([p - [0, 0.17 * width] for p in paths], color, 0.18 * width, min(shade + 0.45, 0.9), 0.7 * opacity)

    def ball(self, centers: object, r: float, color: str, opacity: float = 1.0, shade: float = 0.0) -> None:
        """Round beads lit from the upper left."""
        c = np.asarray(centers, dtype=float).reshape(-1, 2)
        if len(c) and r > 0.3:
            n = int(np.clip(9 + 2.6 * np.sqrt(r), 12, 60))
            self.fill([_circle(*p, r, n=n) for p in c], color, shade - 0.5, opacity=opacity)
            self.fill([_circle(*(p - 0.07 * r), 0.84 * r, n=n) for p in c], color, shade, opacity=opacity)
            self.fill(
                [_circle(*(p - 0.36 * r), 0.24 * r, n=10) for p in c],
                color,
                min(shade + 0.6, 0.95),
                opacity=0.8 * opacity,
            )

    def tiles(self, items: list[tuple], opacity: float = 1.0) -> None:
        """Bases ``(base, foot, up, length, width, shade)``, batched by colour."""
        groups: dict[tuple, list] = {}
        for base, foot, up, length, width, shade in items:
            if abs(length) > 0.8 and width > 0.4:
                groups.setdefault((round(shade * 4) / 4, base), []).append(
                    (foot[0], foot[1], up[0], up[1], length, width)
                )
        for (shade, base), rows in sorted(groups.items()):
            self.fill(list(_tiles(base, np.array(rows))), BASE_COLORS[base], shade, opacity=opacity)

    def text(self, items: list[tuple], size: float, color: str, shade: float = 0.0, opacity: float = 1.0) -> None:
        """Short texts ``(text, x, y)`` in one path."""
        if items and opacity > 0.003:
            self.add(
                np.vstack([_glyph(self.kit, t) * size + [x, y] for t, x, y in items]),
                fill_color=self.tint(color, shade),
                fill_opacity=opacity,
                stroke_width=0,
            )

    def protein(
        self, outline: np.ndarray, color: str, shade: float = 0.0, opacity: float = 1.0, seed: int = 1, lumps: int = 6
    ) -> None:
        """An organic body: shaded fill, light rim, soft highlight and a few surface folds."""
        self.fill([outline], color, shade - 0.12, shade - 0.58, opacity, edge=shade + 0.12)
        low, high = outline.min(0), outline.max(0)
        mid, size = (low + high) / 2, high - low
        ring = mid + (outline - mid) * 0.84
        turn = np.arctan2(*((ring - mid) / size).T[::-1])
        run = np.flatnonzero((turn > -2.8) & (turn < -1.75))
        runs = np.split(run, np.flatnonzero(np.diff(run) > 1) + 1)
        lit = ring[
            max(
                (q for q in runs if len(q)),
                key=lambda q: np.hypot(*(ring[q] - mid).T).mean() + 0.01 * len(q),
                default=run,
            )
        ]
        if len(lit) > 3:
            self.line([lit], color, 0.035 * size.min(), shade + 0.5, 0.5 * opacity)
        rng, folds = np.random.default_rng(seed), []
        for t0, r in zip(np.arange(lumps) * 2.4 + rng.uniform(0, 1), rng.uniform(0.25, 0.62, lumps), strict=True):
            c = mid + size / 2 * r * np.array([np.cos(t0), np.sin(t0)])
            a = np.linspace(0.2, 2.2, 7) + rng.uniform(-0.5, 0.5)
            folds.append(c + 0.085 * size.min() * np.stack([np.cos(a), np.sin(a)], axis=1))
        room = _inside(np.concatenate(folds), outline).reshape(lumps, -1).all(1) if folds else []
        folds = [f for f, ok in zip(folds, room, strict=True) if ok]
        self.line(folds, color, max(2.0, 0.014 * size.min()), shade - 0.68, 0.6 * opacity)

    def glow(self, outline: np.ndarray, color: str, level: float, width: float) -> None:
        """A soft light around an outline."""
        for k in (1.0, 0.84, 0.68, 0.52, 0.36, 0.2):
            self.line([outline], color, width * k, 0.0, 0.13 * level)

    def done(self) -> m.VGroup:
        """Everything drawn so far, as one group."""
        return m.VGroup(*self.mobs)


# ---------------------------------------------------------------- steady boxes

STEPS = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
FINE = tuple(i / 32 for i in range(33))
SOFT = {
    "phase",
    "glow",
    "letters",
    "closed",
    "pocket",
    "machines",
    "machine",
    "ligate",
    "pair_bonds",
    "ribbon",
    "core",
    "skin",
    "bonds",
    "tails",
    "bands",
    "amino",
    "keep",
    "mark",
    "color",
    "z",
}
_FRAMES: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}


def _inner_exons(spec: dict) -> tuple[list[float], list[float]]:
    """The two extremes of ``keep`` in an ``mrna``: every exon kept, or only the outer two."""
    n = len(spec["keep"])
    return [1.0] * n, [1.0 if i in (0, n - 1) else 0.0 for i in range(n)]


def _steady(**poses: tuple[float, ...] | Callable[[dict], tuple]) -> Callable:
    """Give a component one bounding box for the whole range of its moving fields.

    An invisible frame covers every pose of the ``poses`` fields that the spec sets, so a tween
    does not change the box. The frame is worked out once per spec and kept.

    Args:
        **poses: Field names, each with the values to try (or a function of the spec giving them).

    Returns:
        The decorator.
    """

    def wrap(build: Callable[[dict, Kit], m.VGroup]) -> Callable[[dict, Kit], m.VGroup]:
        """Decorate one component."""

        @wraps(build)
        def steady(spec: dict, kit: Kit) -> m.VGroup:
            """Build the component and add its frame."""
            mob, fields = build(spec, kit), [name for name in poses if name in spec]
            if not fields:
                return mob
            still = {k: v for k, v in spec.items() if k not in poses and k not in SOFT and k not in ("x", "y")}
            key = (build.__name__, kit, *fields, json.dumps(still, sort_keys=True, default=str))
            home = np.array([float(spec["x"]), float(spec["y"])])
            if key not in _FRAMES:
                corners = []
                moves = {f: poses[f](spec) if callable(poses[f]) else poses[f] for f in fields}
                for name in fields:
                    for end in (0, -1):
                        rest = {other: moves[other][end] for other in fields}
                        for value in moves[name]:
                            parts = [p.points for p in build({**spec, **rest, name: value}, kit).submobjects]
                            corners += [q for p in parts for q in (p.min(0), p.max(0))]
                low, high = np.min(corners, axis=0)[:2], np.max(corners, axis=0)[:2]
                (x0, y1), (x1, y0) = kit.to_px(low), kit.to_px(high)
                pad = 4 + 0.012 * np.array([x1 - x0, y1 - y0])
                _FRAMES[key] = (np.array([x0, y0]) - pad - home, np.array([x1, y1]) + pad - home)
            (x0, y0), (x1, y1) = (corner + home for corner in _FRAMES[key])
            ink = _Ink(kit)
            ink.add(
                ink.segments([np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])]),
                fill_opacity=0,
                stroke_opacity=0,
                stroke_width=0,
            )
            return mob.add(ink.mobs[0])

        return steady

    return wrap


# ---------------------------------------------------------------- double strands


def _opened(
    s: np.ndarray,
    left: float,
    right: float,
    r: float,
    pitch: float,
    spread: float,
    soft: float,
    twist: float = 1.0,
    phase: float = 0.0,
) -> dict[str, np.ndarray]:
    """Two strands wound along ``s``, unwound between ``left`` and ``right`` (either may be infinite).

    The winding is counted from the edges of the opening, so moving an edge spins the helix, as a
    helicase does. Strand 0 runs along the top of the opening, strand 1 along the bottom.
    """
    gate = np.ones_like(s)
    if np.isfinite(left):
        gate = gate * _ease((s - left) / soft)
    if np.isfinite(right):
        gate = gate * _ease((right - s) / soft)
    shut = right <= left
    if shut:
        gate = np.zeros_like(s)
    turn = np.where(s < left, s - left if np.isfinite(left) else 0.0, 0.0)
    turn = np.where(s > right, s - right if np.isfinite(right) else 0.0, turn)
    t = TAU * twist * (turn / pitch + phase)
    groove = np.pi * (1 - 0.2 * twist * (1 - gate))
    flat = np.maximum(gate, 1 - twist)
    y = np.stack([-r * np.cos(t) - spread * gate, -r * np.cos(t + groove) + spread * gate])
    z = np.stack([np.sin(t), np.sin(t + groove)]) * (1 - flat) + 0.75 * flat
    return {"y": y, "z": z, "gate": gate}


def _ribbons(ink: _Ink, strands: list[tuple], front: bool, opacity: float = 1.0) -> None:
    """Paint the near or far part of ribbons ``(path, depth, width, colour, shade)``, far to near."""
    runs: dict[tuple, list] = {}
    for path, z, width, color, shade in strands:
        level = np.clip(np.round((z + 1) * 2), 0, 4).astype(int)
        side = _normals(path) * (width / 2)[:, None]
        halo = side * (1 + 7 / width)[:, None]
        edges = np.concatenate([[0], np.flatnonzero(np.diff(level)) + 1, [len(level)]])
        for a, b in zip(edges[:-1], edges[1:], strict=True):
            if (level[a] >= 2) == front:
                pick = slice(max(a - 1, 0), min(b + 1, len(path)))
                runs.setdefault((level[a], color, shade), []).append((path[pick], side[pick], halo[pick], width[a]))
    ring = lambda p, s: np.concatenate([p + s, (p - s)[::-1], p[:1] + s[:1]])  # noqa: E731
    for (level, color, shade), parts in sorted(runs.items(), key=lambda g: g[0][0]):
        if front and level > 2:
            ink.fill([ring(p, h) for p, _, h, _ in parts], "black", opacity=opacity)
        ink.fill([ring(p, s) for p, s, _, _ in parts], color, shade - 0.60 + 0.165 * level, opacity=opacity)
        if level == 4:
            ink.line(
                [p for p, *_ in parts], color, 0.16 * max(q[3] for q in parts), min(shade + 0.5, 0.9), 0.6 * opacity
            )


def _duplex(
    ink: _Ink,
    x: float,
    y: float,
    s: np.ndarray,
    shape: dict,
    r: float,
    band: float,
    bases: str,
    at: np.ndarray,
    colors: tuple[str, str],
    shades: tuple[float, float] = (0.0, 0.0),
    letters: float = 0.0,
    opacity: float = 1.0,
    hide: np.ndarray | None = None,
) -> None:
    """Paint a double strand from ``_opened``: far ribbon, rungs, near ribbon.

    ``hide`` (one 0-1 value per base) shortens rungs, e.g. where something else is drawn.
    """
    strands = []
    for k in (0, 1):
        path = np.stack([x + s, y + shape["y"][k]], axis=1)
        steep = np.abs(np.gradient(shape["y"][k], s))
        width = band * (0.62 + 0.38 * np.minimum(steep / 0.8, 1.0))
        strands.append((path, shape["z"][k], width, colors[k], shades[k]))
    _ribbons(ink, strands, front=False, opacity=opacity)
    if len(at):
        top, bottom = (np.interp(at, s, shape["y"][k]) for k in (0, 1))
        depth = [np.interp(at, s, shape["z"][k]) for k in (0, 1)]
        step = at[1] - at[0] if len(at) > 1 else r
        reach = np.minimum(np.abs(bottom - top), 2 * r) * np.where(bottom >= top, 1, -1)
        items, marks = [], []
        for i, base in enumerate(bases):
            keep = 1.0 if hide is None else 1.0 - float(hide[i])
            for k, letter in ((0, base), (1, PARTNER[base])):
                foot = np.array([x + at[i], y + (top, bottom)[k][i]])
                length = (0.97 * _purine(letter) * reach[i]) * (1 if k == 0 else -1) * keep
                items.append((letter, foot, np.array([0.0, 1.0]), length, 0.62 * step, -0.42 + 0.3 * depth[k][i]))
                if letters > 0 and abs(length) > 0.55 * r:
                    marks.append((letter, foot[0], foot[1] + 0.6 * length))
        ink.tiles(items, opacity)
        ink.text(marks, min(0.62 * step, 0.5 * r) * 1.15, "black", opacity=letters * opacity)
    _ribbons(ink, strands, front=True, opacity=opacity)


def _dna_along(
    ink: _Ink,
    path: np.ndarray,
    r: float,
    pitch: float,
    color: str,
    opacity: float = 1.0,
    shade: float = 0.0,
    start: float = 0.0,
) -> None:
    """A thin double helix that follows any curve."""
    total = _lengths(path)[-1]
    s = np.linspace(0, total, max(int(total / pitch * 14), 8))
    line = _at(path, s)
    side, t = _normals(line), TAU * (s + start) / pitch
    ticks = np.arange(pitch / 12 - start % (pitch / 6), total, pitch / 6)
    if len(ticks):
        feet, normal, a = _at(path, ticks), None, TAU * (ticks + start) / pitch
        normal = np.stack([np.interp(ticks, s, side[:, 0]), np.interp(ticks, s, side[:, 1])], axis=1)
        ink.line(
            [
                np.stack([f + n * r * np.cos(u), f + n * r * np.cos(u + 0.8 * np.pi)])
                for f, n, u in zip(feet, normal, a, strict=True)
            ],
            color,
            max(2.0, 0.2 * r),
            0.35,
            0.75 * opacity,
        )
    width = np.full(len(s), max(0.42 * r, 3.0))
    strands = [
        (line + side * (r * np.cos(t + k))[:, None], np.sin(t + k), width, color, shade) for k in (0.0, 0.8 * np.pi)
    ]
    _ribbons(ink, strands, front=False, opacity=opacity)
    _ribbons(ink, strands, front=True, opacity=opacity)


def _cord(ink: _Ink, paths: list[np.ndarray], width: float, color: str) -> None:
    """DNA seen from afar: smooth cords with a twist drawn on them."""
    ink.line(paths, "black", width * 1.3)
    ink.rope(paths, color, width)
    marks = []
    for path in paths:
        whole = _lengths(path)
        at = np.arange(0.4 * width, whole[-1], 0.85 * width)
        if len(at):
            spots, normals = _at(path, at), _normals(path)
            side = np.stack([np.interp(at, whole, normals[:, k]) for k in (0, 1)], axis=1)
            reach = (0.34 * side + 0.2 * np.stack([side[:, 1], -side[:, 0]], axis=1)) * width
            marks += list(np.stack([spots - reach, spots + reach], axis=1))
    ink.line(marks, color, max(2.0, 0.15 * width), -0.55, 0.9)


@_steady(phase=(0.0, 0.2, 0.4, 0.6, 0.8), unzip=STEPS, twist=STEPS)
def helix(spec: dict, kit: Kit) -> m.Mobject:
    """A DNA double helix with base pairs; it can spin, flatten to a ladder and unzip.

    Fields:
        x, y: Centre (px).
        w: Length along the axis (px).
        r: Radius of the helix (px), default ``w / 10``.
        pitch: Length of one turn (px), default ``4.6 r``.
        pairs: Base pairs per turn, default 10.
        angle: Tilt of the axis in degrees, clockwise, default 0.
        sequence: Bases of the first strand from the left; a fixed filler continues it.
        twist: 1 a helix, 0 a flat ladder. Default 1.
        phase: Turns of rotation about the axis; tween it with ``ease: linear``.
        unzip: 0-1, share of the length opened from one end. The helix spins as it opens.
        unzip_from: ``right`` (default) or ``left``.
        spread: How far each opened strand moves out (px), default ``1.3 r``.
        letters: 0-1, base letters where a rung is seen broadside; use with ``twist`` 0.
        band: Ribbon width (px), default ``0.3 r``.
        color, color2: The two backbones, default ``blue`` and ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    r = float(spec.get("r", w / 10))
    pitch, twist = float(spec.get("pitch", 4.6 * r)), _share(spec, "twist", 1.0)
    unzip = _share(spec, "unzip")
    phase = float(spec.get("phase", 0.0)) * (1 - _ease(unzip, 0, 0.12))
    mirror = spec.get("unzip_from", "right") == "left"
    step = pitch / float(spec.get("pairs", 10))
    n = max(int(w / step), 1)
    at = (np.arange(n) - (n - 1) / 2) * step
    s = np.linspace(-w / 2, w / 2, max(int(w / pitch * 40), 60))
    fork = w / 2 - unzip * (w + 1.6 * r)
    side = -1 if mirror else 1
    shape = _opened(s * side, fork, np.inf, r, pitch, float(spec.get("spread", 1.3 * r)), 1.6 * r, twist, phase)
    ink = _Ink(kit, float(spec.get("angle", 0.0)), (x, y))
    color = spec.get("color", "blue")
    _duplex(
        ink,
        x,
        y,
        s,
        shape,
        r,
        float(spec.get("band", 0.3 * r)),
        _letters(spec.get("sequence", ""), n),
        at,
        (color, spec.get("color2", color)),
        (0.0, -0.12),
        _share(spec, "letters"),
    )
    return ink.done()


def _strand_size(spec: dict) -> tuple[float, float, float]:
    """Pitch, base-pair length and backbone width of a ``strand``."""
    pitch = float(spec.get("pitch", 48))
    return pitch, float(spec.get("h", 2.1 * pitch)), float(spec.get("band", 0.3 * pitch))


def strand_partner_y(spec: dict) -> float:
    """The ``y`` at which a partner strand pairs with this one (give it the other ``side``).

    Args:
        spec: A ``strand`` spec.

    Returns:
        Canvas y of the partner's backbone.
    """
    _, h, band = _strand_size(spec)
    return float(spec["y"]) + (h + band) * (-1 if spec.get("side", "up") == "up" else 1)


def strand_sites(spec: dict) -> list[tuple[float, float]]:
    """Centre of every base of a ``strand``.

    Args:
        spec: A ``strand`` spec.

    Returns:
        One canvas point per base, left to right.
    """
    pitch, h, band = _strand_size(spec)
    side, n = (-1 if spec.get("side", "up") == "up" else 1), len(spec["sequence"])
    return [
        (float(spec["x"]) + (i - (n - 1) / 2) * pitch, float(spec["y"]) + side * (band / 2 + 0.45 * _purine(b) * h))
        for i, b in enumerate(spec["sequence"])
    ]


@_steady(shown=FINE, pair_bonds=(0.0, 1.0))
def strand(spec: dict, kit: Kit) -> m.Mobject:
    """One readable strand: letters on base tiles standing on a sugar-phosphate backbone.

    Tile tips fit their partners (A with T or U, G with C), and purines are longer, so two strands
    with opposite ``side`` at ``strand_partner_y`` close up exactly.

    Fields:
        x, y: Middle of the backbone (px).
        sequence: Letters from left to right.
        kind: ``dna`` (default) or ``rna`` (gold backbone).
        side: ``up`` (default) or ``down``: where the bases point.
        direction: ``right`` (default: 5' at the left) or ``left``.
        ends: Show 5' and 3' at the ends (they follow the growing end), default false.
        pitch: Width of one base (px), default 48.
        h: Length of a whole base pair (px), default ``2.1 * pitch``.
        shown: 0-1, bases added one by one. Default 1.
        grow_from: ``left``, ``right`` or ``5`` (default, the 5' end).
        pair_bonds: 0-1, hydrogen bonds at the tips: 2 dots for A and T, 3 for G and C.
        letters: 0-1, default 1.
        mark: Indices of bases to light up; ``glow`` 0-1 (default 1) is the strength.
        color: Backbone colour. ``band``: its width, default ``0.3 * pitch``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    seq = spec["sequence"].upper()
    n, (pitch, h, band) = len(seq), _strand_size(spec)
    x, y, shown = float(spec["x"]), float(spec["y"]), _share(spec, "shown", 1.0)
    side = -1 if spec.get("side", "up") == "up" else 1
    color = spec.get("color", "gold" if spec.get("kind", "dna") == "rna" else "blue")
    rightward = spec.get("direction", "right") == "right"
    origin = str(spec.get("grow_from", "5"))
    from_left = rightward if origin.startswith("5") else origin == "left"
    ink, up = _Ink(kit), np.array([0.0, float(side)])
    left = x - n * pitch / 2
    order = np.arange(n) if from_left else np.arange(n)[::-1]
    here = np.clip(shown * n - order, 0.0, 1.0)
    if spec.get("mark"):
        lit = [
            _circle(left + (i + 0.5) * pitch, y + side * (band / 2 + 0.47 * _purine(seq[i]) * h), 0.72 * pitch, 0.4 * h)
            for i in spec["mark"]
        ]
        for k in (1.0, 0.85, 0.7):
            ink.fill([c.mean(0) + (c - c.mean(0)) * k for c in lit], "yellow", opacity=0.2 * _share(spec, "glow", 1.0))
    items, marks, beads, dots = [], [], [], []
    for i, base in enumerate(seq):
        if here[i] <= 0:
            continue
        away = (1 - _ease(here[i])) * 0.5 * h
        foot = np.array([left + (i + 0.5) * pitch, y + side * (0.3 * band + away)])
        length = _purine(base) * h + 0.2 * band - 0.075 * h
        grow = float(_ease(here[i], 0, 0.5))
        items.append((base, foot, up, length * grow, 0.8 * pitch * grow, -0.12))
        if grow > 0.6:
            marks.append((base, foot[0], foot[1] + side * 0.54 * length))
        beads.append((left + (i + 0.5) * pitch, y))
        tip = foot + up * (length + 0.075 * h)
        count = 3 if base in "GC" else 2
        if here[i] >= 1:
            dots += [tip + [(j - (count - 1) / 2) * 0.24 * pitch, 0] for j in range(count)]
    ink.tiles(items)
    done = shown * n * pitch
    if done > 0:
        a, b = (left, left + done) if from_left else (left + n * pitch - done, left + n * pitch)
        ink.rope([np.array([[a + band / 2, y], [max(b - band / 2, a + band / 2 + 0.01), y]])], color, band)
        ink.fill([_circle(*p, 0.3 * band, n=12) for p in beads], color, 0.55)
    ink.text(marks, 0.62 * pitch, "black", opacity=_share(spec, "letters", 1.0))
    ink.fill([_circle(*p, 0.055 * pitch + 0.8, n=10) for p in dots], "white", opacity=_share(spec, "pair_bonds"))
    if spec.get("ends", False):
        first, last = ("5'", "3'") if rightward else ("3'", "5'")
        low, high = (left, left + done) if from_left else (left + n * pitch - done, left + n * pitch)
        ink.text(
            [(first, low - 0.55 * pitch, y), (last, high + 0.55 * pitch, y)],
            0.62 * pitch,
            "grey_light",
            opacity=float(_ease(shown * n)),
        )
    return ink.done()


# ---------------------------------------------------------------- machines on DNA


def _ring_half(x: float, y: float, rx: float, ry: float, near: bool, spin: float = 0.0) -> list[np.ndarray]:
    """The near or far lobes of a six-part ring seen almost edge-on."""
    turns = (np.arange(6) + spin % 1.0) / 6 * TAU
    lobes = []
    for t in turns:
        if (np.cos(t) > 0) == near:
            lobes.append(_circle(x + rx * np.cos(t), y + ry * np.sin(t), 0.95 * rx, 0.46 * ry))
    return lobes


def _fork_state(spec: dict) -> dict[str, float]:
    """Sizes and moving positions of a ``fork``, relative to its centre."""
    w = float(spec["w"])
    r = float(spec.get("r", 0.036 * w))
    soft, start, piece = 0.12 * w, -w / 2, 0.2 * w
    tip = start + 1.25 * soft + _share(spec, "progress", 0.6) * 0.62 * w
    ready = tip - 1.15 * soft
    k = int(np.floor(max((ready - start - piece) / piece, 0.0)))
    f = float(np.clip((ready - start - piece * (k + 1)) / piece, 0.0, 1.0))
    grown = float(_ease(f, 0.0, 0.82))
    here = start + piece * (k + 1) - grown * piece
    here += (piece * (k + 2) + start - here) * float(_ease(f, 0.82, 1.0))
    return {
        "w": w,
        "r": r,
        "soft": soft,
        "start": start,
        "piece": piece,
        "tip": tip,
        "ready": ready,
        "arm": 3.2 * r,
        "lead": tip - 0.95 * soft,
        "lag": min(here, tip - 0.95 * soft),
    }


def fork_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on a ``fork``.

    Args:
        spec: A ``fork`` spec.

    Returns:
        ``helicase``, ``leading_polymerase``, ``lagging_polymerase``, ``leading_strand``,
        ``lagging_strand`` and ``parent`` canvas points.
    """
    f = _fork_state(spec)
    flip, x, y = (-1 if spec.get("mirror", False) else 1), float(spec["x"]), float(spec["y"])
    mid = f["arm"] - f["r"]
    points = {
        "helicase": (f["tip"], 0),
        "leading_polymerase": (f["lead"], -mid),
        "lagging_polymerase": (f["lag"], mid),
        "leading_strand": ((f["start"] + f["lead"]) / 2, -mid),
        "lagging_strand": (f["start"] + f["piece"] / 2, mid),
        "parent": ((f["tip"] + f["w"] / 2) / 2, 0),
    }
    return {name: (x + flip * a, y + b) for name, (a, b) in points.items()}


@_steady(progress=FINE, machines=(0.0, 1.0))
def fork(spec: dict, kit: Kit) -> m.Mobject:
    """A replication fork moving to the right along the parental helix.

    Top arm: the leading strand, one piece growing 5' to 3' towards the fork. Bottom arm: the
    lagging strand, Okazaki fragments that each start with an RNA primer near the fork and grow
    5' to 3' away from it. Old strands keep ``color``; new ones are paler.

    Fields:
        x, y: Centre (px).
        w: Width (px). ``r``: radius of the helix (px), default ``0.036 w``. Height is about ``0.32 w``.
        progress: 0-1, how far the fork has moved. Default 0.6.
        machines: 0-1, opacity of helicase and polymerases, default 1.
        ligate: 0-1, primers turn into DNA and the gaps between fragments close.
        ends: Show 5' and 3' on old and new strands, default false.
        mirror: The fork moves to the left instead, default false (leave ``ends`` off).
        color: Old strands, default ``blue``. new_color: new strands, default a pale ``color``.
        primer_color: default ``gold``. polymerase_color: ``teal``. helicase_color: ``pink``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    f = _fork_state(spec)
    x, y, w, r, start, piece = float(spec["x"]), float(spec["y"]), f["w"], f["r"], f["start"], f["piece"]
    color, fresh = spec.get("color", "blue"), spec.get("new_color")
    new, pale = (fresh, 0.0) if fresh else (color, 0.55)
    rna, machines, ligate = spec.get("primer_color", "gold"), _share(spec, "machines", 1.0), _share(spec, "ligate")
    teal, band = spec.get("polymerase_color", "teal"), 0.36 * r
    ink = _Ink(kit, 0.0, (x, y), mirror=bool(spec.get("mirror", False)))
    s = np.linspace(-w / 2, w / 2, 260)
    shape = _opened(s, -np.inf, f["tip"], r, 4.6 * r, f["arm"] - r, f["soft"])
    step = 0.46 * r
    at = np.arange(-w / 2 + step / 2, w / 2, step)
    bases = _letters(spec.get("sequence", ""), len(at))
    mid, inner = f["arm"] - r, f["arm"] - 2 * r
    spin = float(spec.get("progress", 0.6)) * 3
    holders = [(f["lead"] - 0.2 * r, -mid, 5), (f["lag"] + 0.2 * r, mid, 9)]
    bodies = [_blob(x + a, y + b, 4.4 * r, 3.5 * r, seed, 0.045) for a, b, seed in holders]
    for body in bodies:
        ink.fill([body], teal, -0.45, -0.72, machines, edge=-0.1)
    ink.fill(
        _ring_half(x + f["tip"], y, 0.55 * r, 1.5 * r, near=False, spin=spin),
        spec.get("helicase_color", "pink"),
        -0.6,
        opacity=machines,
        edge=-0.35,
    )
    _duplex(ink, x, y, s, shape, r, band, bases, at, (color, color))

    pieces = [(start, f["lead"], start, "top")]
    k = 0
    while start + piece * (k + 1) <= f["ready"]:
        right = start + piece * (k + 1)
        grown = float(_ease((f["ready"] - right) / piece, 0.0, 0.82))
        pieces.append((right - grown * piece, right, right, "bottom"))
        k += 1
    tiles: list[tuple] = []
    old: list[np.ndarray] = []
    primed: list[np.ndarray] = []
    primer, nick = 0.042 * w, 0.011 * w * (1 - ligate)
    for a, b, _, arm in pieces:
        up = -1.0 if arm == "top" else 1.0
        level = y + up * inner
        a, b = (a, b) if arm == "top" else (a + nick, b)
        if b - a < 1:
            continue
        for i in np.flatnonzero((at > a) & (at < b)):
            letter = PARTNER[bases[i]] if arm == "top" else bases[i]
            tiles.append(
                (
                    letter,
                    np.array([x + at[i], level]),
                    np.array([0.0, up]),
                    0.97 * _purine(letter) * 2 * r,
                    0.62 * step,
                    -0.1,
                )
            )
        cut = min(a + primer, b) if arm == "top" else max(b - primer, a)
        dna, rna_part = ((cut, b), (a, cut)) if arm == "top" else ((a, cut), (cut, b))
        for bucket, (lo, hi) in ((old, dna), (primed, rna_part)):
            if hi - lo > 0.5:
                bucket.append(_tube(np.array([[x + lo, level], [(2 * x + lo + hi) / 2, level], [x + hi, level]]), band))
    ink.tiles(tiles)
    ink.fill(old, new, pale)
    ink.fill(primed, rna, 0.0, edge=-0.25, edge_px=2)
    ink.fill(primed, new, pale, opacity=ligate)

    for body, (_, _, seed) in zip(bodies, holders, strict=True):
        ink.protein(body, teal, 0.0, 0.5 * machines, seed, 4)
    ink.fill(
        _ring_half(x + f["tip"], y, 0.55 * r, 1.5 * r, near=True, spin=spin),
        spec.get("helicase_color", "pink"),
        0.05,
        -0.4,
        machines,
        edge=0.35,
    )
    if spec.get("ends", False):
        size, out = 1.25 * r, x + start - 1.1 * r
        ink.text([("3'", out, y - f["arm"]), ("5'", out, y + f["arm"])], size, color, 0.1)
        ink.text([("5'", out, y - inner), ("3'", out, y + inner)], size, new, pale)
    return ink.done()


def transcription_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on a ``transcription`` drawing.

    Args:
        spec: A ``transcription`` spec.

    Returns:
        ``polymerase``, ``coding``, ``template``, ``rna`` (middle of the tail) and ``rna_end`` (5').
    """
    w, x, y = float(spec["w"]), float(spec["x"]), float(spec["y"])
    r = float(spec.get("r", 0.045 * w))
    here = -0.33 * w + _share(spec, "progress", 0.5) * 0.66 * w
    tail = _rna_tail(x + here - 1.9 * r, y, r, here + 0.33 * w)
    return {
        "polymerase": (x + here, y),
        "coding": (x + here, y - 2.1 * r),
        "template": (x + here, y + 2.1 * r),
        "rna": tuple(map(float, tail[len(tail) // 2])),
        "rna_end": tuple(map(float, tail[-1])),
    }


def _rna_tail(x: float, y: float, r: float, length: float) -> np.ndarray:
    """The freed RNA: up out of the polymerase, then back over the DNA in lazy waves."""
    back = np.arange(0.0, max(length, 1.0) * 1.05 + 2 * r, 0.8 * r)
    wave = 0.7 * r * np.sin(back / (2.2 * r)) * _ease(back, 0, 5 * r)
    lift = [[x + 0.9 * r, y + 0.15 * r], [x, y - 0.35 * r], [x - 0.7 * r, y - 1.6 * r], [x - 1.4 * r, y - 3.0 * r]]
    path = _smooth(np.vstack([lift, np.stack([x - 2.6 * r - back, y - 3.8 * r - wave], axis=1)]), n=6)
    return _cut(path, 0.0, 1.2 * r + length)


@_steady(progress=STEPS, bubble=(0.0, 1.0))
def transcription(spec: dict, kit: Kit) -> m.Mobject:
    """RNA polymerase moving right along DNA, with an open bubble and a growing RNA.

    The bottom strand is the template (3' at the left). The RNA pairs with it inside the bubble,
    grows 5' to 3' to the right and peels off upwards, its 5' end first.

    Fields:
        x, y: Centre of the DNA (px).
        w: Length of DNA (px). ``r``: radius of the helix, default ``0.045 w``.
        progress: 0-1, position along the gene; the RNA is as long as the way travelled. Default 0.5.
        bubble: 0-1, 0 is closed DNA before initiation. Default 1.
        machine: 0-1, opacity of the polymerase, default 1.
        rna: 0-1, opacity of the RNA, default 1.
        ends: Show 5' on the RNA, default false.
        sequence: Bases of the coding (top) strand from the left; a filler continues it.
        color, rna_color, machine_color: default ``blue``, ``gold``, ``teal``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    w, x, y = float(spec["w"]), float(spec["x"]), float(spec["y"])
    r = float(spec.get("r", 0.045 * w))
    bubble, machine = _share(spec, "bubble", 1.0), _share(spec, "machine", 1.0)
    here = -0.33 * w + _share(spec, "progress", 0.5) * 0.66 * w
    half = 3.4 * r * bubble
    s = np.linspace(-w / 2, w / 2, 260)
    shape = _opened(s, here - half, here + half, r, 4.6 * r, 1.15 * r * bubble, 2.0 * r)
    step = 0.46 * r
    at = np.arange(-w / 2 + step / 2, w / 2, step)
    bases = _letters(spec.get("sequence", ""), len(at))
    color, gold, teal = spec.get("color", "blue"), spec.get("rna_color", "gold"), spec.get("machine_color", "teal")
    ink = _Ink(kit)
    body = _blob(x + here, y - 0.2 * r, 9.4 * r, 6.4 * r, 12, 0.04)
    ink.fill([body], teal, -0.45, -0.72, machine, edge=-0.1)
    show = _share(spec, "rna", 1.0) * float(_ease(bubble, 0.5, 1.0))
    path = _rna_tail(x + here - 1.9 * r, y, r, here + 0.33 * w)
    if show > 0:
        spots = np.arange(4.2 * r, _lengths(path)[-1], 1.4 * step)
        feet = _at(path, spots)
        normal = np.stack([np.interp(spots, _lengths(path), n) for n in _normals(path).T], axis=1)
        letters = _letters("", len(spots), 5)
        ink.tiles(
            [
                (b.replace("T", "U"), p, n, 0.62 * r, 0.8 * step, -0.15)
                for b, p, n in zip(letters, feet, normal, strict=True)
            ],
            show,
        )
        lo, hi, level = here - 1.6 * r, here + 0.62 * half, y + 0.15 * r
        ink.tiles(
            [
                (
                    bases[i].replace("T", "U"),
                    np.array([x + at[i], level]),
                    np.array([0.0, 1.0]),
                    0.97 * _purine(bases[i]) * 2 * r,
                    0.62 * step,
                    -0.1,
                )
                for i in np.flatnonzero((at > lo) & (at < hi))
            ],
            show,
        )
        ink.rope([np.vstack([[x + hi, level], path])], gold, 0.42 * r, opacity=show)
    _duplex(ink, x, y, s, shape, r, 0.34 * r, bases, at, (color, color))
    ink.protein(body, teal, 0.0, 0.36 * machine, 12, 5)
    if spec.get("ends", False) and show > 0:
        end, before = path[-1], path[-4]
        out = end + (end - before) / max(np.hypot(*(end - before)), 1e-6) * 1.1 * r
        ink.text([("5'", *out)], 1.2 * r, gold, 0.2, show)
    return ink.done()


# ---------------------------------------------------------------- enzymes


def _enzyme_outline(variant: str, closed: float, pocket: float) -> np.ndarray:
    """Outline of an enzyme in a box from -1 to 1."""
    c, d = closed, pocket
    if variant == "polymerase":  # a right hand: thumb left, fingers right, DNA groove between
        points = [
            (-0.62, -0.62 + 0.04 * c),
            (-0.36 + 0.10 * c, -0.60 + 0.02 * c),
            (-0.30 + 0.05 * c, -0.28),
            (-0.22, 0.02 * d),
            (0.02, 0.16 * d),
            (0.24, 0.0),
            (0.28 - 0.05 * c, -0.34),
            (0.20 - 0.22 * c, -0.62),
            (0.18 - 0.30 * c, -0.84 + 0.04 * c),
            (0.42 - 0.22 * c, -1.0),
            (0.76 - 0.12 * c, -0.88),
            (0.95, -0.45),
            (0.98, 0.1),
            (0.8, 0.62),
            (0.3, 0.9),
            (-0.3, 0.98),
            (-0.82, 0.7),
            (-1.0, 0.18),
            (-0.92, -0.32),
        ]
    elif variant == "nuclease":  # jaws that open to the right
        gape = 0.52 * (1 - c) + 0.07
        points = [
            (0.92, -gape - 0.08),
            (0.62, -gape * 0.62 - 0.02),
            (0.50, -gape * 0.62 - 0.12),
            (0.34, -gape * 0.4),
            (0.34 - 0.42 * d, 0.0),
            (0.34, gape * 0.4),
            (0.50, gape * 0.62 + 0.12),
            (0.62, gape * 0.62 + 0.02),
            (0.92, gape + 0.08),
            (0.72, 0.68 + 0.18 * (1 - c)),
            (0.2, 0.96),
            (-0.45, 0.92),
            (-0.9, 0.5),
            (-1.0, -0.05),
            (-0.88, -0.55),
            (-0.4, -0.95),
            (0.25, -0.95),
            (0.72, -0.68 - 0.18 * (1 - c)),
        ]
    else:
        points = [
            (-0.44 + 0.08 * c, -0.95),
            (-0.22 + 0.11 * c, -0.80),
            (-0.25 + 0.05 * c, -0.52),
            (-0.20, -0.80 + 0.52 * d),
            (0.0, -0.72 + 0.62 * d),
            (0.20, -0.80 + 0.52 * d),
            (0.25 - 0.05 * c, -0.52),
            (0.22 - 0.11 * c, -0.82),
            (0.48 - 0.08 * c, -0.97),
            (0.86 - 0.03 * c, -0.62),
            (1.0, -0.08),
            (0.93, 0.30),
            (0.72 + 0.10 * c, 0.42),
            (0.70 + 0.10 * c, 0.60),
            (0.80, 0.74),
            (0.42, 0.97),
            (-0.2, 0.96),
            (-0.78, 0.76),
            (-1.0, 0.2),
            (-0.86, -0.52),
        ]
    return _smooth(points, closed=True, n=7)


def enzyme_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on an ``enzyme``.

    Args:
        spec: An ``enzyme`` spec.

    Returns:
        ``pocket``, ``allosteric`` and ``phosphate`` canvas points.
    """
    w, variant = float(spec["w"]), spec.get("variant", "generic")
    h, x, y = float(spec.get("h", 0.86 * w)), float(spec["x"]), float(spec["y"])
    pocket = {"polymerase": (0.0, -0.2), "nuclease": (0.3, 0.0), "helicase": (0.0, 0.0)}.get(variant, (0.0, -0.42))
    spots = {"pocket": pocket, "allosteric": (0.88, 0.52), "phosphate": (-0.84, -0.78)}
    return {name: (x + a * w / 2, y + b * h / 2) for name, (a, b) in spots.items()}


@_steady(
    closed=STEPS,
    phosphate=(0.0, 0.1, 1.0),
    substrate=(0.0, 0.1, 1.0),
    product=(0.0, 0.5, 0.9),
    ligand=(0.0, 0.1, 1.0),
    glow=(0.0, 1.0),
)
def enzyme(spec: dict, kit: Kit) -> m.Mobject:
    """A protein machine with an active-site groove that can close, light up and be phosphorylated.

    Fields:
        x, y: Centre (px).
        w, h: Size (px); ``h`` defaults to ``0.86 w``.
        variant: ``generic`` (default: pocket on top, allosteric notch at the lower right),
            ``polymerase`` (a hand around a groove), ``helicase`` (six-part ring), ``nuclease`` (jaws).
        closed: 0-1, the change of shape: lobes, fingers or jaws close; the ring tightens and turns.
        pocket: 0-1, depth of the active site, default 1.
        glow: 0-1, light around the body, in ``glow_color`` (default ``yellow``).
        phosphate: 0-1, a P tag flies in and attaches at the upper left.
        substrate: 0-1 (``generic`` only), a substrate comes down into the pocket.
        product: 0-1, the docked substrate splits in two and leaves.
        ligand: 0-1, a small regulator docks in the allosteric site.
        color: default ``teal``. substrate_color: ``gold``. ligand_color: ``purple``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    w, x, y = float(spec["w"]), float(spec["x"]), float(spec["y"])
    h, variant, color = float(spec.get("h", 0.86 * w)), spec.get("variant", "generic"), spec.get("color", "teal")
    closed, glow, tag = float(_ease(_share(spec, "closed"))), _share(spec, "glow"), _share(spec, "phosphate")
    ink, lit = _Ink(kit), spec.get("glow_color", "yellow")
    scale, at = np.array([w / 2, h / 2]), np.array([x, y])
    if variant == "helicase":
        turn = np.arange(6) / 6 * TAU + 0.5 * closed + 0.26
        ring = 0.60 - 0.05 * closed
        hole = _circle(x, y, (0.27 - 0.09 * closed) * w / 2, (0.27 - 0.09 * closed) * h / 2)
        lobes = [
            _blob(*(at + scale * ring * [np.cos(t), np.sin(t)]), 0.40 * w, 0.40 * h, 3 + i, 0.03, 40)
            for i, t in enumerate(turn)
        ]
        if glow:
            ink.glow(_circle(x, y, 0.93 * w / 2, 0.93 * h / 2, 48), lit, glow, 0.16 * w)
        ink.fill([_circle(x, y, 0.78 * w / 2, 0.78 * h / 2, 40), hole[::-1]], color, -0.55)
        for i, lobe in enumerate(lobes):
            ink.protein(lobe, color, 0.0 if i % 2 else -0.14, 1.0, i, 2)
        ink.line([hole], color, max(2.5, 0.014 * w), 0.3)
    else:
        outline = at + scale * _enzyme_outline(variant, closed, _share(spec, "pocket", 1.0))
        if glow:
            ink.glow(outline, lit, glow, 0.13 * w)
        dock, split, blend = _share(spec, "substrate"), _share(spec, "product"), 0.0
        if variant == "generic" and dock > 0:
            blend = float(_ease(dock, 0, 0.35)) * (1 - float(_ease(split, 0.5, 1.0)))
            lift = np.array([0, -0.75 * (1 - float(_ease(dock)))])
            seat = np.array(
                [
                    (-0.19, -0.50),
                    (-0.15, -0.28),
                    (0.0, -0.16),
                    (0.15, -0.28),
                    (0.19, -0.50),
                    (0.17, -0.74),
                    (0.24, -1.02),
                    (0.0, -1.16),
                    (-0.24, -1.02),
                    (-0.17, -0.74),
                ]
            )
            shape = _smooth(seat, closed=True, n=6)
            go = float(_ease(split))
            pieces = [shape + lift]
            if go > 0:
                pieces = [
                    np.stack(
                        [np.maximum(shape[:, 0] * sign, 0) * sign + sign * 0.62 * go, shape[:, 1] - 0.62 * go], axis=1
                    )
                    for sign in (-1, 1)
                ]
            for piece in pieces:
                ink.fill([at + scale * piece], spec.get("substrate_color", "gold"), 0.1, -0.35, blend, edge=0.35)
        ink.protein(outline, color, seed=int(spec.get("seed", 4)))
        if variant == "generic":
            fit = _share(spec, "ligand")
            seat = np.array([0.90, 0.51]) + np.array([0.75, 0.25]) * (1 - float(_ease(fit)))
            ink.ball(at + scale * seat, 0.075 * w, spec.get("ligand_color", "purple"), float(_ease(fit, 0, 0.3)))
    if tag > 0:
        seat = at + scale * ((-0.84, -0.78) if variant != "nuclease" else (-0.80, -0.86))
        spot, r = seat + np.array([-0.35 * w, -0.25 * w]) * (1 - float(_ease(tag))), 0.095 * w
        ink.line([np.stack([spot, spot + scale * [0.16, 0.18]])], "gold", 0.03 * w, -0.1, float(_ease(tag, 0.85, 1)))
        shown = float(_ease(tag, 0, 0.3))
        ink.ball(spot, r, "gold", shown)
        ink.text([("P", *spot)], 1.25 * r, "black", opacity=shown)
    return ink.done()


# ---------------------------------------------------------------- RNA


@_steady(keep=_inner_exons, splice=FINE, cap=(0.0, 0.05, 1.0), tail=(0.0, 1.0))
def mrna(spec: dict, kit: Kit) -> m.Mobject:
    """A transcript with exons and introns that can be capped, tailed and spliced.

    Fields:
        x, y: Centre (px); the transcript stays centred as it gets shorter.
        blocks: From 5' to 3', dicts ``{"kind": "exon" | "intron" | "utr", "w": px, "color": token}``.
            Exon colours default to blue, green, purple, pink, teal in turn.
        h: Height of an exon (px), default 46.
        cap: 0-1, the 5' cap arrives. ``tail``: 0-1, the poly-A tail grows.
        tail_n: Number of A's, default 8.
        splice: 0-1. To 0.55 the introns loop out and the exons meet; then the lariats let go,
            drift off and fade.
        keep: One 0-1 weight per exon (default all 1): an exon at 0 leaves inside the loop of
            its introns. Tweened at ``splice`` 1, an exon drops out of the finished mRNA.
        side: ``down`` (default) or ``up``: where loops go.
        color: RNA thread, default ``gold``. cap_color: ``purple``. tail_color: ``green``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    blocks, h, y = spec["blocks"], float(spec.get("h", 46)), float(spec["y"])
    splice, side = _share(spec, "splice"), (1 if spec.get("side", "down") == "down" else -1)
    gold = spec.get("color", "gold")
    pull, leave = float(_ease(splice, 0.0, 0.55)), float(_ease(splice, 0.58, 1.0))
    exons = [b for b in blocks if b["kind"] == "exon"]
    weights = list(spec.get("keep", [1.0] * len(exons)))
    palette = ("blue", "green", "purple", "pink", "teal")
    parts, looks, n = [], [], 0  # parts: [block, share of its width gone, spliced out inside a loop]
    for b in blocks:
        gone, color, rides = (pull if b["kind"] == "intron" else 0.0), gold, False
        if b["kind"] == "exon":
            keep, color, n = float(np.clip(weights[n], 0, 1)), b.get("color", palette[n % 5]), n + 1
            gone, rides = pull * (1 - keep), keep < 0.5 and splice < 0.999
            gone = pull if rides else gone
        elif b["kind"] == "utr":
            color = b.get("color", "grey")
        parts.append((b, gone, rides))
        looks.append(color)
    widths = [float(b["w"]) * (1 - gone) for b, gone, _ in parts]
    tail, letters = _share(spec, "tail"), int(spec.get("tail_n", 8))
    lead, a_step = 0.75 * h, 0.62 * h
    edges = float(spec["x"]) - sum(widths) / 2 + np.concatenate([[0.0], np.cumsum(widths)])
    ink, cord = _Ink(kit), 0.2 * h
    thread = [
        np.array([[edges[0] - lead, y], [edges[0] + 2, y]]),
        np.array([[edges[-1] - 2, y], [edges[-1] + lead, y]]),
    ]
    ink.rope(thread, gold, cord)
    i = 0
    while i < len(parts):
        j = i
        while j < len(parts) and (parts[j][0]["kind"] == "intron" or parts[j][2]):
            j += 1
        if j == i:
            i += 1
            continue
        a, z, length = edges[i], edges[j], sum(float(p[0]["w"]) for p in parts[i:j])
        fade = 1 - float(_ease(splice, 0.8, 1.0))
        if pull < 0.999:
            neck = min(0.62 * h * pull, 0.2 * length)
            loop = _omega(a, z, y, length - 2 * neck, side, neck)
        else:
            radius, turn = (length - 1.24 * h) / TAU, np.linspace(0, TAU, 48)
            tail_end = np.stack(
                [[0.62 * h * (0.4 + leave), -0.5 * h * leave * side], [0.25 * h * leave, -0.05 * h * side]]
            )
            ring = np.stack([radius * np.sin(turn), radius * (1 - np.cos(turn)) * side], axis=1)
            stem = _smooth(
                np.vstack([[[0.3 * h * leave, -0.62 * h * side * (1 - 0.3 * leave)]], tail_end[1:] * [1, 2], [[0, 0]]]),
                n=5,
            )
            loop = np.vstack([stem, ring]) + [a, y + side * (0.62 + 1.5 * leave) * h]
        ink.rope([loop], gold, cord, -0.25, fade)
        start = 0.0
        for k in range(i, j):
            size = float(parts[k][0]["w"])
            if parts[k][2]:
                bend = _cut(loop, start + 2, start + size - 2)
                bend = _at(bend, np.linspace(0, size - 4, 40))
                from_end = np.minimum(np.linspace(0, size, 40), np.linspace(size, 0, 40)) / (0.32 * h)
                width = h - 0.64 * h * (1 - np.sqrt(1 - (1 - np.minimum(from_end, 1)) ** 2))
                ink.fill([_tube(bend, width)], looks[k], 0.12, -0.42, fade, edge=0.2, edge_px=2.5, toward=m.DOWN)
                ink.line([(bend - 0.27 * h * _normals(bend))[8:-8]], looks[k], 0.09 * h, 0.55, 0.6 * fade)
            start += size
        i = j
    order = sorted(range(len(blocks)), key=lambda i: -parts[i][1])
    for i in order:
        (b, gone, rides), a, z = parts[i], edges[i], edges[i + 1]
        if b["kind"] == "intron" or rides or gone > 0.995:
            continue
        full, tall = float(b["w"]), h if b["kind"] == "exon" else 0.62 * h
        mid, fade = (a + z) / 2, 1 - float(_ease(gone, 0.35, 1.0))
        low = y + side * gone * 2.2 * h
        round_, half = 0.32 * tall, full / 2 - 1.5
        t = np.linspace(0, np.pi / 2, 6)
        corner = np.stack([np.cos(t), np.sin(t)], axis=1) * round_
        shape = np.vstack(
            [
                corner * [1, 1] + [half - round_, tall / 2 - round_],
                corner[::-1] * [-1, 1] + [-half + round_, tall / 2 - round_],
                corner * [-1, -1] + [-half + round_, -tall / 2 + round_],
                corner[::-1] * [1, -1] + [half - round_, -tall / 2 + round_],
            ]
        )
        ring = np.vstack([shape, shape[:1]]) + [mid, low]
        ink.fill([ring], looks[i], 0.12, -0.42, fade, edge=0.2, edge_px=2.5, toward=m.DOWN)
        shine = np.array([[mid - half + round_, low - 0.27 * tall], [mid + half - round_, low - 0.27 * tall]])
        if half > round_:
            ink.line([shine], looks[i], 0.09 * tall, 0.55, 0.6 * fade)
    cap = _share(spec, "cap")
    if cap > 0:
        spot = np.array([edges[0] - lead - (1 - float(_ease(cap))) * 2 * h, y])
        ink.ball(spot, 0.42 * h, spec.get("cap_color", "purple"), float(_ease(cap, 0, 0.4)))
    if tail > 0:
        first, grown = edges[-1] + lead, tail * letters
        spots = [first + (i + 0.5) * a_step for i in range(letters) if grown > i]
        size = [float(_ease(grown - i)) for i in range(letters) if grown > i]
        ink.rope([np.array([[first, y], [first + max(grown, 0.02) * a_step, y]])], gold, cord)
        ink.tiles(
            [
                ("A", np.array([a, y + 0.42 * h]), np.array([0.0, -1.0]), 0.72 * h * k, 0.86 * a_step * k, -0.1)
                for a, k in zip(spots, size, strict=True)
            ]
        )
        ink.text([("A", a, y + 0.06 * h) for a, k in zip(spots, size, strict=True) if k > 0.6], 0.55 * h, "black")
    return ink.done()


def _stem(a: np.ndarray, b: np.ndarray, gap: float, count: int) -> list[np.ndarray]:
    """Rungs across a stem from ``a`` to ``b``."""
    u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    side = np.array([-u[1], u[0]]) * gap / 2
    return [np.stack([a + (b - a) * t - side, a + (b - a) * t + side]) for t in (np.arange(count) + 0.5) / count]


def _trna_solid() -> np.ndarray:
    """Cloverleaf silhouette, anticodon foot at (0, 0), tip at (0, -1)."""
    right = [
        (0.105, -0.01),
        (0.135, -0.13),
        (0.075, -0.25),
        (0.075, -0.36),
        (0.16, -0.40),
        (0.25, -0.43),
        (0.275, -0.52),
        (0.22, -0.60),
        (0.12, -0.595),
        (0.075, -0.65),
        (0.07, -0.82),
        (0.05, -0.97),
    ]
    return _smooth([*right, *((-a, b) for a, b in right[::-1])], closed=True, n=5)


@_steady(amino=(0.0, 1.0))
def trna(spec: dict, kit: Kit) -> m.Mobject:
    """A transfer RNA: three bases that read a codon at the bottom, an amino acid on top.

    Fields:
        x, y: Middle of the anticodon tips (px): the point that touches the mRNA.
        h: Height without the amino acid (px).
        shape: ``cloverleaf`` (default), ``solid`` (its filled silhouette, for small sizes) or
            ``L`` (the folded form).
        anticodon: Three letters from left to right, default ``UAC``.
        amino: 0-1, the amino acid on top. Default 1.
        letters: 0-1, default 1.
        color: default ``gold``. amino_color: default ``pink``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    ink = _Ink(kit)
    _trna(
        ink,
        float(spec["x"]),
        float(spec["y"]),
        float(spec["h"]),
        spec.get("shape", "cloverleaf"),
        spec.get("anticodon", "UAC"),
        spec.get("color", "gold"),
        spec.get("amino_color", "pink"),
        _share(spec, "amino", 1.0),
        _share(spec, "letters", 1.0),
    )
    return ink.done()


def _trna(
    ink: _Ink,
    x: float,
    y: float,
    h: float,
    shape: str,
    anticodon: str,
    color: str,
    amino_color: str,
    amino: float = 1.0,
    letters: float = 1.0,
    opacity: float = 1.0,
    pitch: float | None = None,
) -> None:
    """Draw a tRNA with its anticodon tips at ``(x, y)``."""
    foot, tip = np.array([x, y]), np.array([x, y - h])
    pitch = pitch or 0.105 * h
    tall = 0.12 * h if shape != "solid" else 0.17 * h
    body = foot - [0, 0.8 * tall]
    reach = h - 0.8 * tall
    if shape == "solid":
        outline = body + _trna_solid() * reach
        ink.fill([outline], color, 0.05, -0.5, opacity, edge=0.3)
        ink.line([body + np.array([(-0.028, -0.2), (-0.028, -0.86)]) * reach], color, 0.03 * reach, 0.6, 0.45 * opacity)
    else:
        g, cord = 0.075, 0.034 * reach
        ring = lambda cx, cy, r, a, b: np.stack(  # noqa: E731
            [cx + r * np.cos(np.linspace(a, b, 22)), cy + r * np.sin(np.linspace(a, b, 22))], axis=1
        )
        if shape == "L":
            low = ring(0, -0.10, 0.092, -1.0, np.pi + 1.0)
            path = [
                (0.50, -0.955),
                (0.42, -0.955),
                (0.1, -0.955),
                (-0.10, -0.955),
                *ring(-0.25, -0.885, 0.115, -0.9, -TAU + 1.0),
                (-0.10, -0.755),
                (-g / 2 - 0.02, -0.64),
                (-g / 2 - 0.02, -0.40),
                *low[::-1],
                (g / 2 + 0.02, -0.40),
                (g / 2 + 0.02, -0.68),
                (0.13, -0.79),
                (0.42, -0.79),
            ]
            stems = [
                *_stem(np.array([0.0, -0.24]), np.array([0.0, -0.66]), g + 0.03, 7),
                *_stem(np.array([0.08, -0.872]), np.array([0.42, -0.872]), 0.15, 6),
            ]
            tip = body + np.array([0.50, -0.955]) * reach
        else:
            right = [
                (g / 2 + 0.02, -0.24),
                (g / 2 + 0.02, -0.40),
                (0.16, -0.455),
                *ring(0.325, -0.50, 0.09, 2.6, -2.6),
                (0.16, -0.555),
                (g / 2 + 0.02, -0.60),
                (g / 2 + 0.02, -0.86),
                (0.03, -0.94),
                (0.0, -1.0),
            ]
            left = [
                (-0.055, -0.86),
                (-0.055, -0.60),
                (-0.16, -0.555),
                *ring(-0.325, -0.50, 0.09, -0.54, -TAU + 0.54),
                (-0.16, -0.455),
                (-0.055, -0.40),
                (-0.055, -0.24),
            ]
            path = [*left, *ring(0, -0.11, 0.105, -2.2, -TAU + -0.94), *right]
            stems = [
                *_stem(np.array([0.0, -0.25]), np.array([0.0, -0.40]), 0.11, 4),
                *_stem(np.array([0.0, -0.61]), np.array([0.0, -0.86]), 0.11, 6),
                *_stem(np.array([-0.235, -0.505]), np.array([-0.09, -0.505]), 0.10, 4),
                *_stem(np.array([0.09, -0.505]), np.array([0.235, -0.505]), 0.10, 4),
            ]
        ink.line([body + s * reach for s in stems], color, 0.6 * cord, 0.45, 0.8 * opacity)
        ink.rope([body + _smooth(path, n=4) * reach], color, cord, opacity=opacity)
    cells = [(b, x + (i - 1) * pitch) for i, b in enumerate(anticodon.upper())]
    top = y - 1.0 * tall
    ink.tiles(
        [
            (b, np.array([a, top]), np.array([0.0, 1.0]), tall * (0.62 + 0.75 * _purine(b)) * 0.94, 0.84 * pitch, -0.1)
            for b, a in cells
        ],
        opacity,
    )
    ink.text(
        [(b, a, top + 0.5 * tall) for b, a in cells], min(0.72 * pitch, 0.8 * tall), "black", opacity=letters * opacity
    )
    if amino > 0:
        ink.ball(tip - [0, 0.055 * h], 0.085 * h, amino_color, amino * opacity)


# ---------------------------------------------------------------- translation


def _ribosome_state(spec: dict) -> dict:
    """Sizes, and positions that depend on ``step``, of a ``ribosome``."""
    stops = [i for i, c in enumerate(spec["codons"]) if c.upper().replace("T", "U") in STOPS]
    last = stops[0] - 0.4 if stops else len(spec["codons"]) - 1
    w, step = float(spec["w"]), float(np.clip(spec.get("step", 0.0), 0.0, max(last, 0.0)))
    codon, whole = 0.2 * w, int(np.floor(step))
    part = step - whole
    shift = whole + float(_ease(part, 0.66, 1.0))
    x = float(spec["x"])
    travel = shift * codon if spec.get("moves", "mrna") == "ribosome" else 0.0
    return {
        "w": w,
        "codon": codon,
        "whole": whole,
        "part": part,
        "shift": shift,
        "x": x + travel,
        "y": float(spec["y"]),
        "tile": 0.075 * w,
        "trna": 0.36 * w,
        "zero": x + travel - shift * codon,
        "bond": whole + float(_ease(part, 0.46, 0.62)),
    }


def ribosome_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on a ``ribosome``.

    Args:
        spec: A ``ribosome`` spec.

    Returns:
        ``E``, ``P``, ``A`` (inside each site, near its top), ``tunnel`` (where the chain leaves),
        ``large`` and ``small`` (body centres), ``codon`` (the codon in the A site, below the mRNA).
    """
    s = _ribosome_state(spec)
    x, y, w, c = s["x"], s["y"], s["w"], s["codon"]
    return {
        "E": (x - c, y - 0.42 * w),
        "P": (x, y - 0.42 * w),
        "A": (x + c, y - 0.42 * w),
        "tunnel": (x, y - 0.66 * w),
        "large": (x, y - 0.33 * w),
        "small": (x, y + 0.13 * w),
        "codon": (x + c, y + 0.05 * w),
    }


@_steady(step=(0.0, 0.05, 1.3, 1e6), assemble=(0.0, 0.02, 0.1, 0.3, 1.0), release=(0.0, 1.0))
def ribosome(spec: dict, kit: Kit) -> m.Mobject:
    """A ribosome reading an mRNA: tRNAs enter at A, move to P, leave from E, and the chain grows.

    At a whole ``step`` k, codon k is in the P site with its tRNA, which holds the chain. Going
    to k + 1: the next tRNA enters A (to 0.45), the chain moves onto it (to 0.62), and everything
    shifts one codon to the left (to 1). A stop codon calls a release factor, which has no amino acid;
    reading ends there (``step`` is held at 0.6 past the last sense codon).

    Fields:
        x, y: The P site on the mRNA backbone (px).
        w: Width of the ribosome (px); it reaches ``0.66 w`` above and ``0.26 w`` below ``y``.
        codons: List of three-letter codons, the first is the start codon.
        step: Codons read so far, a continuous count from 0. Tween it with ``ease: linear``.
        moves: ``mrna`` (default: the mRNA slides left) or ``ribosome`` (it travels right).
        mrna_w: Length of mRNA shown (px), default ``1.9 w``.
        assemble: 0-1, the large subunit lands on the small one. Default 1.
        release: 0-1, the finished chain floats off. Use after a stop codon.
        letters: 0-1, default 1.
        amino_colors: Tokens, one per codon, repeated. Default gold, pink, purple, green, blue, red.
        color: Large subunit, default ``teal``. small_color: default ``color``.
        rna_color: default ``gold``. trna_color: default ``gold``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    s = _ribosome_state(spec)
    x, y, w, codon, whole, part = s["x"], s["y"], s["w"], s["codon"], s["whole"], s["part"]
    codons = [c.upper().replace("T", "U") for c in spec["codons"]]
    teal, gold = spec.get("color", "teal"), spec.get("rna_color", "gold")
    letters, joined = _share(spec, "letters", 1.0), _share(spec, "assemble", 1.0)
    paint = spec.get("amino_colors", ["pink", "gold", "purple", "green", "blue", "red"])
    ink, pitch, tall = _Ink(kit), codon / 3, s["tile"]
    up = -(1 - float(_ease(joined))) * 0.24 * w
    solid = float(_ease(joined, 0.0, 0.6))

    small = np.array(
        [
            (-0.47, 0.03),
            (-0.40, -0.035),
            (-0.2, -0.02),
            (0.0, -0.03),
            (0.22, -0.02),
            (0.42, -0.04),
            (0.49, 0.04),
            (0.42, 0.17),
            (0.2, 0.25),
            (-0.05, 0.225),
            (-0.28, 0.26),
            (-0.45, 0.16),
        ]
    )
    ink.protein(_smooth(small, closed=True) * w + [x, y], spec.get("small_color", teal), -0.18, seed=3, lumps=5)
    large = np.array(
        [
            (-0.50, -0.10),
            (-0.505, -0.30),
            (-0.41, -0.50),
            (-0.22, -0.60),
            (-0.05, -0.665),
            (0.08, -0.62),
            (0.27, -0.60),
            (0.44, -0.46),
            (0.51, -0.27),
            (0.49, -0.10),
            (0.3, -0.055),
            (0.0, -0.065),
            (-0.3, -0.055),
        ]
    )
    dome = _smooth(large, closed=True) * w + [x, y + up]
    ink.protein(dome, teal, -0.05, solid, 8, 0)
    slots = []
    for k in (-1, 0, 1):
        a = 0.088 * w
        t = np.linspace(np.pi, TAU, 14)
        arch = np.stack([x + k * codon + a * np.cos(t), y + up - 0.40 * w + 0.075 * w * np.sin(t)], axis=1)
        slots.append(
            np.vstack(
                [
                    [x + k * codon - a, y + up - 0.07 * w],
                    arch,
                    [x + k * codon + a, y + up - 0.07 * w],
                    [x + k * codon - a, y + up - 0.07 * w],
                ]
            )
        )
    ink.fill(slots, teal, -0.72, opacity=0.9 * solid, edge=-0.35, edge_px=2.5)
    tunnel = _smooth([[x, y + up - 0.45 * w], [x + 0.012 * w, y + up - 0.55 * w], [x, y + up - 0.655 * w]])
    ink.line([tunnel], teal, 0.085 * w, -0.72, 0.9 * solid)

    half = float(spec.get("mrna_w", 1.9 * w)) / 2
    mid = float(spec["x"])
    first = int(np.ceil((mid - half - s["zero"]) / pitch + 1.0))
    last = int(np.floor((mid + half - s["zero"]) / pitch + 1.0))
    message = "".join(codons)
    tiles, marks = [], []
    for i in range(first, last + 1):
        a = s["zero"] + (i - 1) * pitch
        room = min(a - (mid - half), mid + half - a) / pitch
        if room <= 0.35:
            continue
        base = message[i] if 0 <= i < len(message) else FILLER[(i * 7) % len(FILLER)].replace("T", "U")
        size = min(room, 1.0)
        coding = 0 <= i < len(message)
        length = tall * (0.62 + 0.75 * _purine(base)) * 0.94 * size
        tiles.append(
            (base, np.array([a, y]), np.array([0.0, -1.0]), length, 0.84 * pitch * size, -0.1 if coding else -0.5)
        )
        if size > 0.9:
            marks.append((base, a, y - 0.62 * tall))
    ink.tiles(tiles)
    ink.text(marks, 0.66 * pitch, "black", opacity=letters)
    ink.rope([np.array([[mid - half, y], [mid + half, y]])], gold, 0.024 * w)

    tips: dict[int, np.ndarray] = {}
    for k in range(max(whole - 1, 0), min(whole + 2, len(codons))):
        u = whole + part - k
        a, b, fade = s["zero"] + k * codon, y - 1.05 * tall, 1.0
        if u < -0.55:
            come = 1 - float(_ease(u, -1.0, -0.55))
            a, b, fade = a + 0.55 * w * come, b - 0.34 * w * come**1.4, float(_ease(u, -1.0, -0.88))
        elif u > 1.0:
            go = float(_ease(u, 1.0, 1.45))
            a, b, fade = a - 0.5 * w * go, b - 0.3 * w * go**1.4, 1 - float(_ease(u, 1.25, 1.45))
        if fade <= 0.003:
            continue
        if codons[k] in STOPS:
            body = _blob(a, b - 0.5 * s["trna"], 0.75 * codon, 0.98 * s["trna"], 6, 0.05)
            ink.protein(body, "purple", 0.0, fade, 6, 3)
            continue
        anti = "".join({"A": "U", "U": "A", "G": "C", "C": "G"}[c] for c in codons[k])
        _trna(
            ink,
            a,
            b,
            s["trna"],
            "solid",
            anti,
            spec.get("trna_color", "gold"),
            paint[k % len(paint)],
            0.0,
            letters,
            fade,
            pitch,
        )
        tips[k] = np.array([a, b - 1.045 * s["trna"], fade])

    bead, gap = 0.034 * w, 0.075 * w
    stops = [i for i, c in enumerate(codons) if c in STOPS]
    longest = (stops[0] if stops else len(codons)) - 1
    bond = min(s["bond"], float(longest))
    lower = min(int(np.floor(bond)), longest)
    if lower in tips:
        head = tips[lower][:2]
        if lower + 1 in tips and bond > lower:
            head = head + (tips[lower + 1][:2] - head) * (bond - lower)
        free = float(_ease(_share(spec, "release")))
        lift = np.array([-0.30 * w, -0.22 * w]) * free
        turn = np.linspace(0, 1, 40)
        coil = np.stack(
            [
                x - 0.55 * w * turn + 0.02 * w * np.sin(9 * turn),
                y - 0.80 * w - 0.05 * w * np.sin(turn * 17) * _ease(turn, 0, 0.2),
            ],
            axis=1,
        )
        inside = np.array([[x, y + up - 0.50 * w], [x + 0.012 * w, y + up - 0.58 * w], [x, y + up - 0.68 * w]])
        path = _smooth(np.vstack([head, inside, coil[2::3] + [0, up]]), n=6)
        spots = _at(path, [(bond - j) * gap for j in range(lower, -1, -1)]) + lift
        ink.line([np.vstack([head + lift, _cut(path, 0, max(bond * gap, 0.1)) + lift])], "grey_light", 0.012 * w, -0.1)
        for tone in dict.fromkeys(paint):
            pick = [p for p, j in zip(spots, range(lower, -1, -1), strict=True) if paint[j % len(paint)] == tone]
            ink.ball(pick, bead, tone)
        nxt = lower + 1
        if nxt in tips and nxt <= longest:
            ink.ball(tips[nxt][:2], bead, paint[nxt % len(paint)], float(tips[nxt][2]))
    ink.fill([dome], teal, 0.1, opacity=0.13 * solid)
    return ink.done()


# ---------------------------------------------------------------- proteins


@lru_cache(maxsize=32)
def _folding(kinds: str) -> tuple[np.ndarray, np.ndarray]:
    """Collapse a bead chain (bead radius 1) in a plane: hydrophobic beads pull to the middle.

    Returns:
        The frames ``(t, n, 2)`` and the share of the whole motion done at each frame.
    """
    n = len(kinds)
    u = np.linspace(0, 40 * n, 40 * n + 1) / 20
    wave = np.stack([u, 4.2 * np.sin(u / 1.95)], axis=1)
    pos = _at(wave, np.arange(n) * 1.95)
    pos -= (pos.min(0) + pos.max(0)) / 2
    oily = np.array([k == "H" for k in kinds])
    pull = np.where(oily, 0.10, 0.018)
    pos_all, away = [pos.copy()], ~np.eye(n, dtype=bool)
    core = 1.15 * np.sqrt(max(oily.sum(), 1))
    for i in range(900):
        gap = pos[:, None] - pos[None]
        dist = np.hypot(gap[..., 0], gap[..., 1]) + 1e-6
        push = np.where(away & (dist < 2.02), (2.02 - dist) * 0.32, 0.0)
        force = (gap / dist[..., None] * push[..., None]).sum(1)
        link = np.diff(pos, axis=0)
        size = np.hypot(link[:, 0], link[:, 1])[:, None]
        tug = link / size * (size - 1.95) * 0.3
        force[:-1] += tug
        force[1:] -= tug
        middle = pos[oily].mean(0) if oily.any() else pos.mean(0)
        out = pos - middle
        far = np.hypot(out[:, 0], out[:, 1])[:, None] + 1e-6
        warm = min(i / 60, 1.0)
        force -= warm * out / far * np.minimum(far, 4) / 4 * pull[:, None] * 2
        force += warm * out / far * np.where(~oily[:, None] & (far < core + 0.8), 0.13, 0.0)
        pos = pos + np.clip(force, -0.4, 0.4)
        if i % 12 == 11:
            pos_all.append(pos - (pos.min(0) + pos.max(0)) / 2)
    frames = np.array(pos_all)
    moved = np.concatenate([[0.0], np.cumsum(np.hypot(*np.moveaxis(np.diff(frames, axis=0), 2, 0)).mean(1))])
    return frames, moved / moved[-1]


def _folded(kinds: str, fold: float) -> np.ndarray:
    """Bead positions (bead radius 1) at a stage of the collapse."""
    frames, done = _folding(kinds)
    i = float(np.interp(fold, done, np.arange(len(done))))
    a = min(int(i), len(done) - 2)
    return frames[a] + (frames[a + 1] - frames[a]) * (i - a)


@_steady(fold=STEPS, skin=(0.0, 1.0))
def chain(spec: dict, kit: Kit) -> m.Mobject:
    """A chain of amino acids that collapses into a globule with its hydrophobic beads inside.

    Fields:
        x, y: Centre (px).
        r: Bead radius (px), default 16. The open chain is about ``1.1 n r`` wide and ``10 r`` tall, the
            globule about ``2.2 r sqrt(n)`` across.
        kinds: One letter per bead: ``H`` hydrophobic, ``P`` polar, ``C`` charged. Default 32 beads.
        fold: 0-1, from a wavy thread to the globule.
        colors: Token per kind, default ``{"H": "gold", "P": "pink", "C": "purple"}``.
        thread: Colour of the backbone, default ``grey_light``.
        skin: 0-1, a translucent surface around the globule (use with ``fold`` 1), in ``skin_color``
            (default ``pink``).

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    kinds = spec.get("kinds", "PCHHPCPCPHPHCHHHPPHPPHHCPHCHPHHP").upper()
    r, at = float(spec.get("r", 16)), np.array([float(spec["x"]), float(spec["y"])])
    colors = {**KIND_COLORS, **spec.get("colors", {})}
    spots = _folded(kinds, _share(spec, "fold")) * r + at
    ink, skin = _Ink(kit), _share(spec, "skin")
    if skin > 0:
        size = spots.max(0) - spots.min(0) + 3.6 * r
        ink.protein(
            _blob(*((spots.max(0) + spots.min(0)) / 2), *size, 7, 0.03),
            spec.get("skin_color", "pink"),
            -0.35,
            0.75 * skin,
            7,
            0,
        )
    ink.line([_smooth(spots, n=4)], spec.get("thread", "grey_light"), 0.42 * r)
    for kind, color in colors.items():
        ink.ball([p for p, k in zip(spots, kinds, strict=True) if k == kind], 0.93 * r, color)
    return ink.done()


@_steady(coil=STEPS, phase=(0.0, 0.25, 0.5, 0.75))
def alpha_helix(spec: dict, kit: Kit) -> m.Mobject:
    """An alpha helix as a coiled ribbon.

    Fields:
        x, y: Centre (px).
        w: Length along the axis (px). ``r``: radius (px), default ``0.16 w``.
        turns: Default 4. ``angle``: tilt in degrees, default 0 (90 is upright).
        coil: 0-1, from a straight thread to the coil. Default 1.
        phase: Turns of rotation about the axis.
        band: Ribbon width (px), default ``0.62 r``.
        color: default ``pink``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    r, turns, coil = float(spec.get("r", 0.16 * w)), float(spec.get("turns", 4)), _share(spec, "coil", 1.0)
    ink = _Ink(kit, float(spec.get("angle", 0.0)), (x, y))
    _coil(
        ink,
        np.array([[x - w / 2, y], [x + w / 2, y]]),
        r,
        turns,
        float(spec.get("band", 0.62 * r)),
        spec.get("color", "pink"),
        coil,
        float(spec.get("phase", 0.0)),
    )
    return ink.done()


def _coil(
    ink: _Ink,
    axis: np.ndarray,
    r: float,
    turns: float,
    band: float,
    color: str,
    coil: float = 1.0,
    phase: float = 0.0,
    shade: float = 0.0,
) -> None:
    """A ribbon wound around a path."""
    total = _lengths(axis)[-1]
    s = np.linspace(0, total, int(max(turns, 1) * 34))
    line = _at(axis, s)
    ends = _ease(s, 0, 0.35 * total / max(turns, 1)) * _ease(total - s, 0, 0.35 * total / max(turns, 1))
    t = TAU * (turns * s / total + phase)
    side = _normals(line)
    along = np.stack([side[:, 1], -side[:, 0]], axis=1)
    lean = 0.42 * r * coil**2 * ends
    path = line - side * (r * coil * ends * np.cos(t))[:, None] + along * (lean * np.sin(t))[:, None]
    depth = np.sin(t) * coil * ends + 0.6 * (1 - coil * ends)
    width = band * (0.35 + 0.65 * coil * ends) * (1 - 0.45 * coil * (1 - np.abs(np.sin(t)) ** 0.8))
    strands = [(path, depth, width, color, shade)]
    _ribbons(ink, strands, front=False)
    _ribbons(ink, strands, front=True)


@_steady(form=STEPS)
def beta_sheet(spec: dict, kit: Kit) -> m.Mobject:
    """A beta sheet: flat arrows side by side, joined by turns and hydrogen bonds.

    Fields:
        x, y: Centre (px).
        w: Length of a strand (px). ``h``: height of the sheet (px), default ``0.62 w``.
        strands: Number of arrows, default 4; neighbours run in opposite directions.
        form: 0-1, from a loose thread to flat arrows. Default 1.
        bonds: 0-1, dotted hydrogen bonds between neighbours. Default 1.
        color: default ``pink``. ``angle``: tilt in degrees, default 0.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    h, n, color = float(spec.get("h", 0.62 * w)), int(spec.get("strands", 4)), spec.get("color", "pink")
    form, gap = float(_ease(_share(spec, "form", 1.0))), h / max(n - 0.3, 1)
    ink = _Ink(kit, float(spec.get("angle", 0.0)), (x, y))
    rows = y + (np.arange(n) - (n - 1) / 2) * gap
    t = np.linspace(-0.5, 0.5, 60)
    wave = lambda k: (
        0.05 * gap * np.sin(TAU * 2.5 * t)
        + 0.10 * gap * np.sin(np.pi * t) * form  # noqa: E731
        + (1 - form) * 0.22 * gap * np.sin(TAU * 2 * t + 1.7 * k)
    )
    bonds = [
        _circle(x + u * w, (rows[k] + rows[k + 1]) / 2 + v * 0.095 * gap, 0.028 * gap + 1, n=8)
        for k in range(n - 1)
        for u in np.linspace(-0.36, 0.28, 7) + 0.04 * (k % 2)
        for v in (-1, 0, 1)
    ]
    ink.fill(bonds, "grey_light", opacity=_share(spec, "bonds", 1.0) * form)
    links = []
    for k in range(n - 1):
        side = 1 if k % 2 == 0 else -1
        a = np.linspace(-np.pi / 2, np.pi / 2, 16)
        mid, edge = (rows[k] + rows[k + 1]) / 2, x + side * w / 2
        ends = [
            (edge, rows[k] + wave(k)[-1 if side > 0 else 0]),
            (edge, rows[k + 1] + wave(k + 1)[-1 if side > 0 else 0]),
        ]
        bend = np.stack([edge + side * 0.42 * gap * np.cos(a), mid + 0.5 * gap * np.sin(a)], axis=1)
        links.append(
            _smooth(
                [
                    (ends[0][0] - side * 6, ends[0][1]),
                    ends[0],
                    *bend[3:-3:3],
                    ends[1],
                    (ends[1][0] - side * 6, ends[1][1]),
                ]
            )
        )
    ink.rope(links, color, 0.12 * gap, -0.1)
    for k in range(n):
        path = np.stack([x + t * w, rows[k] + wave(k)], axis=1)
        if k % 2:
            path = path[::-1]
        u = np.linspace(0, 1, 60)
        head = 0.17 * w / w
        body = np.where(u < 1 - head, 0.40, 0.84 * (1 - u) / head) * gap
        width = 0.12 * gap + form * (np.maximum(body, 0.12 * gap * (u > 0.97)) - 0.12 * gap)
        outline = _tube(path, width)
        ink.fill([outline + [0, 0.07 * gap * form]], color, -0.62)
        ink.fill([outline], color, 0.12, -0.35, edge=0.3, edge_px=2.5, toward=m.RIGHT if k % 2 == 0 else m.LEFT)
        pleats = [path[i : i + 5] for i in range(5, 46, 11)]
        ink.line(pleats, color, 0.13 * gap * form, 0.5, 0.35 * form)
    return ink.done()


@_steady(assemble=(0.0, 1.0))
def complex(spec: dict, kit: Kit) -> m.Mobject:
    """Several folded chains that fit together into one protein (quaternary structure).

    Fields:
        x, y: Centre (px).
        w: Width of the assembled complex (px).
        subunits: How many, 2 to 6, default 4.
        colors: Tokens, repeated around the ring, default ``["pink", "purple"]``.
        assemble: 0-1, from apart to fitted together. Default 1.
        ribbon: 0-1, the folded chain drawn inside each subunit, default 1.
        core: 0-1, a small bound group in each subunit (like heme), default 0; ``core_color`` ``red``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    w, n = float(spec["w"]), int(spec.get("subunits", 4))
    at, colors = np.array([float(spec["x"]), float(spec["y"])]), spec.get("colors", ["pink", "purple"])
    far = 1 + 0.75 * (1 - float(_ease(_share(spec, "assemble", 1.0))))
    size = {2: 0.56, 3: 0.54, 4: 0.52, 5: 0.44, 6: 0.39}.get(n, 0.36) * w
    ring = (w - size) / 2 * (1.12 if n != 2 else 1.0)
    start = {2: 0.0, 3: -np.pi / 2, 4: -3 * np.pi / 4}.get(n, -np.pi / 2)
    ink = _Ink(kit)
    for k in range(n):
        t = start + TAU * k / n
        spot = at + ring * far * np.array([np.cos(t), np.sin(t)])
        color = colors[k % len(colors)]
        body = _blob(*spot, size, size * 0.96, 20 + k, 0.05)
        ink.line([body], "black", 0.05 * size)
        ink.protein(body, color, 0.0, 1.0, k, 0)
        inner = _folded("PHPHHPHPHHPPHPHHPHPP", 1.0) @ np.array(
            [[np.cos(2 * k), -np.sin(2 * k)], [np.sin(2 * k), np.cos(2 * k)]]
        )
        fold = spot + (inner - inner.mean(0)) / np.abs(inner - inner.mean(0)).max() * 0.36 * size
        ink.rope([_smooth(fold, n=8)], color, 0.075 * size, 0.18, 0.85 * _share(spec, "ribbon", 1.0))
        ink.fill(
            [_circle(*spot, 0.12 * size, 0.07 * size)],
            spec.get("core_color", "red"),
            0.0,
            -0.3,
            _share(spec, "core"),
            edge=0.3,
        )
    return ink.done()


# ---------------------------------------------------------------- chromatin


def _bead_places(spec: dict) -> tuple[np.ndarray, float]:
    """Centres of the nucleosomes of a ``nucleosomes`` spec, and their radius."""
    w, n, opened = float(spec["w"]), int(spec.get("n", 6)), float(_ease(_share(spec, "open", 1.0)))
    r = float(spec.get("r", min(0.3 * w / n, 0.09 * w)))
    i = np.arange(n) - (n - 1) / 2
    row = np.where(np.arange(n) % 2 == 0, -1.0, 1.0)
    packed = np.stack([i * 0.98 * r, row * 0.92 * r], axis=1)
    loose = np.stack([i * w / (n + 0.3), 0.35 * r * row], axis=1)
    return packed + (loose - packed) * opened + [float(spec["x"]), float(spec["y"])], r


def nucleosomes_sites(spec: dict) -> dict[str, list[tuple[float, float]]]:
    """Points on a ``nucleosomes`` drawing.

    Args:
        spec: A ``nucleosomes`` spec.

    Returns:
        ``beads`` (centres) and ``linkers`` (middles of the DNA between beads).
    """
    places, r = _bead_places(spec)
    mids = (places[:-1] + places[1:]) / 2 + [0, 0.55 * r]
    return {"beads": [tuple(map(float, p)) for p in places], "linkers": [tuple(map(float, p)) for p in mids]}


@_steady(open=STEPS, tails=(0.0, 1.0), acetyl=(0.0, 1.0), methyl=(0.0, 1.0), dna_methyl=(0.0, 1.0))
def nucleosomes(spec: dict, kit: Kit) -> m.Mobject:
    """DNA wound on histone beads, from a packed fibre to an open string.

    Fields:
        x, y: Centre (px).
        w: Full width (px); DNA always runs from edge to edge.
        n: Number of nucleosomes, default 6. ``r``: bead radius (px), default from ``w``.
        open: 0-1, 0 packed (closed chromatin), 1 beads on a string. Default 1.
        tails: 0-1, histone tails, default 1.
        acetyl: 0-1, acetyl flags on the tails, in ``acetyl_color`` (default ``green``).
        methyl: 0-1, methyl flags on the tails, in ``methyl_color`` (default ``red``).
        dna_methyl: 0-1, methyl pins on the DNA between beads, same colour.
        color: Histones, default ``pink``. dna_color: default ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    places, r = _bead_places(spec)
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    color, blue = spec.get("color", "pink"), spec.get("dna_color", "blue")
    opened, tails = float(_ease(_share(spec, "open", 1.0))), _share(spec, "tails", 1.0)
    ink, cord = _Ink(kit), 0.24 * r
    inlet, outlet = np.array([-0.98 * r, 0.42 * r]), np.array([0.98 * r, 0.42 * r])
    stops = np.vstack(
        [
            [x - w / 2, y + 0.5 * r],
            *np.stack([places + inlet, places + outlet], axis=1).reshape(-1, 2),
            [x + w / 2, y + 0.5 * r],
        ]
    )
    links = []
    for a, b in zip(stops[::2], stops[1::2], strict=True):
        sag = np.array([0, (0.55 + 0.25 * opened) * r])
        links.append(
            _smooth(
                [
                    a - [0, 0.1 * r],
                    a,
                    (a + b) / 2 + sag * (1 if 0 < len(links) < len(places) else 0.3),
                    b,
                    b - [0, 0.1 * r],
                ],
                n=8,
            )[8:-8]
        )
    _cord(ink, links, cord, blue)
    pins = _share(spec, "dna_methyl")
    if pins > 0:
        spots = [link[len(link) // 2] for link in links]
        ink.line([np.stack([p, p + [0, 0.45 * r * pins]]) for p in spots], "grey_light", 0.05 * r + 1, opacity=pins)
        ink.ball([p + [0, 0.55 * r * pins] for p in spots], 0.15 * r, spec.get("methyl_color", "red"), pins)
    flags = {"acetyl": [], "methyl": []}
    t = np.linspace(np.pi, 0, 26)
    half = np.stack([1.03 * r * np.cos(t), 0.54 * r * np.sin(t)], axis=1)
    lid = _circle(0, -0.32 * r, r, 0.5 * r, 40)
    drum = np.vstack([lid[20:], _circle(0, 0.32 * r, r, 0.5 * r, 40)[:21], lid[20:21]])
    for row in (0, 1):
        threads = []
        for k in range(row, len(places), 2):
            c, rng = places[k], np.random.default_rng(70 + k)
            for j, turn in enumerate((-2.25, -1.35, -0.7)):
                out = np.array([np.cos(turn), np.sin(turn)])
                side = np.array([-out[1], out[0]])
                reach = r * (0.62 + 0.2 * rng.uniform())
                bend = np.array([0.0, 0.14, -0.14, 0.10]) * (1 if j % 2 else -1) * r
                thread = [
                    c + out * (0.85 * r + reach * q) + side * b for q, b in zip((0, 0.33, 0.7, 1.0), bend, strict=True)
                ]
                threads.append(_smooth(thread, n=5))
                flags["acetyl"].append((thread[2], thread[3]) if j != 1 else (thread[1], thread[2]))
                flags["methyl"].append((thread[3], thread[3] + out * 0.1 * r))
        here = places[row::2]
        ink.line(threads, color, 0.105 * r + 1, 0.25, tails)
        ink.fill([c + drum * 1.05 for c in here], "black")
        ink.fill([c + drum for c in here], color, -0.1, -0.5, edge=-0.1, edge_px=2, toward=m.DOWN)
        ink.fill([c + lid for c in here], color, 0.28, -0.08, edge=0.35, edge_px=2, toward=m.DOWN)
        ink.line(
            [c + np.array([[-0.62 * q, -0.62], [0.62 * q, -0.02]]) * r for c in here for q in (-1, 1)],
            color,
            max(2.0, 0.035 * r),
            -0.35,
        )
        _cord(ink, [c + half + [0, d * r] for c in here for d in (-0.13, 0.27)], cord, blue)
    for name, fallback in (("acetyl", "green"), ("methyl", "red")):
        level = _share(spec, name) * tails
        if level > 0:
            tint = spec.get(f"{name}_color", fallback)
            ink.ball(
                [a + (b - a) * 0.6 for a, b in flags[name]],
                0.17 * r * float(_ease(level)),
                tint,
                float(_ease(level, 0, 0.5)),
            )
    return ink.done()


@_steady(split=STEPS)
def chromosome(spec: dict, kit: Kit) -> m.Mobject:
    """A condensed chromosome: an X of two sister chromatids, or a single one.

    Fields:
        x, y: Position of the centromere when joined (px).
        h: Height (px).
        kind: ``double`` (default, duplicated X) or ``single`` (one chromatid).
        parent: ``maternal`` (red, default) or ``paternal`` (blue); ``color`` overrides it.
        centromere: Share of the height above the centromere, default 0.42.
        bands: 0-1, strength of the dark bands, default 1; ``seed`` picks the pattern, default 1.
        marks: Gene positions ``[[share from the top, token], ...]`` drawn as bright bands.
        split: 0-1, the sisters let go and are pulled apart by their centromeres.
        apart: Distance each sister travels at ``split`` 1 (px), default ``0.42 h``.
        cross: 0-1, the tip of the right sister's lower arm is swapped for ``cross_color`` (up to
            45% of the arm), as after crossing over. Default 0, ``blue``.
        thick: Width of an arm (px), default ``0.15 h``.
        angle: Tilt in degrees, default 0.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, h = float(spec["x"]), float(spec["y"]), float(spec["h"])
    color = spec.get("color", "blue" if spec.get("parent", "maternal") == "paternal" else "red")
    upper, thick = float(spec.get("centromere", 0.42)), float(spec.get("thick", 0.15 * h))
    split, double = float(_ease(_share(spec, "split"))), spec.get("kind", "double") == "double"
    ink = _Ink(kit, float(spec.get("angle", 0.0)), (x, y))
    rng = np.random.default_rng(int(spec.get("seed", 1)))
    spots = np.sort(rng.uniform(0.07, 0.93, 9))
    spots = spots[np.abs(spots - upper) > 0.07]
    wide = rng.uniform(0.012, 0.032, len(spots))
    u = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, 90))
    v = np.where(u < upper, (upper - u) / upper, (u - upper) / (1 - upper))
    for side in (-1, 1) if double else (0,):
        lean = (0.30 * thick + 1.02 * thick * _ease(v, 0.0, 0.9) * (0.75 + 0.35 * v)) * side
        drift = split * float(spec.get("apart", 0.42 * h)) * side
        trail = -1.6 * thick * split * v**1.3 * side
        bow = 0.10 * thick * np.sin(u * 9 + 1) if side == 0 else 0.0
        path = np.stack([x + lean * (1 - 0.3 * split) + drift + trail + bow, y + (u - upper) * h], axis=1)
        round_ = np.sqrt(np.clip(1 - (1 - np.minimum(np.minimum(u, 1 - u) * h / (0.5 * thick), 1)) ** 2, 0.0, 1))
        width = thick * (1 - 0.42 * np.exp(-(((u - upper) * h / (0.42 * thick)) ** 2))) * np.maximum(round_, 0.02)
        body = _tube(path, width)
        if side == 1:
            ink.line([body], "black", 5)
        ink.fill([body], color, 0.12, -0.4, edge=0.25, toward=m.RIGHT)

        def piece(
            a: float, b: float, share: float = 1.0, path: np.ndarray = path, width: np.ndarray = width
        ) -> np.ndarray:
            """The slice of this chromatid between two shares of its height."""
            t = np.linspace(a, b, 9 if b - a < 0.1 else 24)
            mid = np.stack([np.interp(t, u, path[:, 0]), np.interp(t, u, path[:, 1])], axis=1)
            return _tube(mid, np.interp(t, u, width) * share)

        swap = _share(spec, "cross")
        if side == 1 and swap > 0:
            ink.fill(
                [piece(1 - 0.45 * swap * (1 - upper), 1.0)],
                spec.get("cross_color", "blue"),
                0.12,
                -0.4,
                edge=0.25,
                toward=m.RIGHT,
            )
        ink.fill(
            [piece(a - b, a + b, 0.93) for a, b in zip(spots, wide, strict=True)],
            "black",
            opacity=0.34 * _share(spec, "bands", 1.0),
        )
        shine = path[(v > 0.12) & (v < 0.9)] - [0.24 * thick, 0]
        cut = np.argmax(np.diff(shine[:, 1])) + 1
        ink.line([shine[:cut], shine[cut:]], color, 0.1 * thick, 0.6, 0.5)
        for share, token in spec.get("marks", []):
            ink.fill([piece(share - 0.026, share + 0.026)], token, 0.1, edge=0.6, edge_px=2)
        ink.fill(
            [_circle(*(np.array([np.interp(upper, u, path[:, 0]), y])), 0.27 * thick, 0.2 * thick)],
            color,
            0.55,
            0.0,
            edge=-0.4,
            edge_px=2,
        )
    return ink.done()


# ---------------------------------------------------------------- regulation and tools


def _loop_path(spec: dict) -> dict:
    """The bent DNA of a ``loop_dna`` and the lengths at which its parts lie."""
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    loop = float(_ease(_share(spec, "loop")))
    site, gene = 0.1 * w, 0.27 * w
    prom_a = x + 0.08 * w
    enh_b0 = x - 0.32 * w
    length = prom_a - enh_b0
    gap = length + (0.035 * w - length) * loop
    enh_b = prom_a - gap
    neck = 0.035 * w * loop
    bend = _omega(enh_b, prom_a, y, length - 2 * neck, -1.0, neck)
    path = np.vstack(
        [np.linspace([x - w / 2, y], [enh_b - 1, y], 40), bend, np.linspace([prom_a + 1, y], [x + w / 2, y], 70)]
    )
    dense = _at(path, np.linspace(0, _lengths(path)[-1], 320))
    soft = 9
    kernel = np.hanning(2 * soft + 1)
    kernel /= kernel.sum()
    padded = np.vstack([2 * dense[0] - dense[soft:0:-1], dense, 2 * dense[-1] - dense[-2 : -soft - 2 : -1]])
    smooth = np.stack([np.convolve(padded[:, i], kernel, "valid") for i in (0, 1)], axis=1)
    smooth = dense + (smooth - dense) * _ease(loop, 0, 0.25)
    total, full = _lengths(smooth)[-1], _lengths(path)[-1]
    at = lambda s: s / full * total  # noqa: E731
    end = enh_b - (x - w / 2)
    prom = end + length
    return {
        "path": smooth,
        "enhancer": (at(end - site), at(end)),
        "promoter": (at(prom), at(prom + site)),
        "gene": (at(prom + site + 0.03 * w), at(prom + site + 0.03 * w + gene)),
    }


def loop_dna_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on a ``loop_dna``, for transcription factors and labels.

    Args:
        spec: A ``loop_dna`` spec.

    Returns:
        ``enhancer``, ``promoter``, ``gene`` (centres on the DNA) and ``top`` (top of the loop).
    """
    parts = _loop_path(spec)
    out = {name: tuple(map(float, _at(parts["path"], np.mean(parts[name]))[0])) for name in SITE_COLORS}
    path = parts["path"]
    return {**out, "top": tuple(map(float, path[np.argmin(path[:, 1])]))}


@_steady(loop=STEPS, activator=(0.0, 0.1, 1.0), polymerase=(0.0, 0.1, 1.0), rna=(0.0, 1.0), glow=(0.0, 1.0))
def loop_dna(spec: dict, kit: Kit) -> m.Mobject:
    """DNA that bends so a distant enhancer meets the promoter of its gene.

    Fields:
        x, y: Centre of the straight DNA (px); the loop rises above ``y`` by about ``0.16 w``.
        w: Width (px). ``r``: radius of the DNA (px), default ``0.013 w``.
        loop: 0-1, straight to looped.
        activator: 0-1, a protein lands under the enhancer and rides with it.
        polymerase: 0-1, RNA polymerase lands on the promoter.
        glow: 0-1, light around both proteins where they touch.
        rna: 0-1, an RNA grows out of the gene.
        colors: Tokens for ``enhancer`` (green), ``promoter`` (gold), ``gene`` (purple).
        color: DNA, default ``blue``. activator_color: ``pink``. polymerase_color: ``teal``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    w, parts, ink = float(spec["w"]), _loop_path(spec), _Ink(kit)
    r, path = float(spec.get("r", 0.013 * w)), parts["path"]
    colors = {**SITE_COLORS, **spec.get("colors", {})}
    rna, poly, active = (_share(spec, k) for k in ("rna", "polymerase", "activator"))
    if rna > 0:
        a, b = parts["gene"]
        root = _at(path, a + 0.03 * w)[0]
        t = np.linspace(0, 1, 30)
        tail = np.stack(
            [
                root[0] + t * 0.24 * w * rna,
                root[1] - 2.6 * r * np.minimum(1, 6 * t) - 4 * r * t - 1.4 * r * np.sin(t * 16) * _ease(t, 0.1, 0.4),
            ],
            axis=1,
        )
        ink.rope([tail], "gold", 0.5 * r)
    seats = {}
    for name, color in colors.items():
        a, b = parts[name]
        band = _cut(path, a, b)
        tall = 3.3 * r if name == "gene" else 3.9 * r
        ink.line([band], color, tall, -0.55)
        ink.line([band], color, tall - max(5, 0.45 * r), -0.12)
        mid = _at(path, (a + b) / 2)[0]
        seats[name] = mid
    _dna_along(ink, path, r, 5.2 * r, spec.get("color", "blue"))
    bodies = []
    for name, level, color, size, seed in (
        ("enhancer", active, spec.get("activator_color", "pink"), (0.135, 0.09), 15),
        ("promoter", poly, spec.get("polymerase_color", "teal"), (0.168, 0.105), 12),
    ):
        if level > 0:
            lift = 0.5 * size[1] * w * 0.72 + (1 - float(_ease(level))) * 0.09 * w
            body = _blob(*(seats[name] + [0, lift]), size[0] * w, size[1] * w, seed, 0.05)
            bodies.append((body, color, float(_ease(level, 0, 0.4)), seed))
    for body, *_ in bodies:
        ink.glow(body, "yellow", _share(spec, "glow"), 0.03 * w)
    for body, color, shown, seed in bodies:
        ink.protein(body, color, 0.0, 0.95 * shown, seed, 4)
    return ink.done()


def _cas9_state(spec: dict) -> dict[str, float]:
    """Sizes and positions of a ``cas9``, relative to its centre."""
    w = float(spec["w"])
    r = float(spec.get("r", 0.04 * w))
    bind, cut = _share(spec, "bind", 1.0), _share(spec, "cut")
    away = float(_ease(cut, 0.35, 1.0))
    return {
        "w": w,
        "r": r,
        "land": float(_ease(bind, 0.0, 0.45)),
        "cut": cut,
        "away": away,
        "open": float(_ease(bind, 0.42, 1.0)) * (1 - float(_ease(cut, 0.25, 0.6))),
        "from": -4.6 * r,
        "to": 4.2 * r,
        "nick": 2.8 * r,
        "gap": away * 0.085 * w,
    }


def cas9_sites(spec: dict) -> dict[str, tuple[float, float]]:
    """Points on a ``cas9`` drawing.

    Args:
        spec: A ``cas9`` spec.

    Returns:
        ``protein``, ``guide``, ``pam`` and ``cut`` canvas points.
    """
    s = _cas9_state(spec)
    x, y, r = float(spec["x"]), float(spec["y"]), s["r"]
    rise = 0.18 * s["w"] * (1 - s["land"] * (1 - s["away"]))
    return {
        "protein": (x, y - 2.6 * r - rise),
        "guide": (x - r, y - rise),
        "pam": (x + s["to"] + 1.0 * r + s["gap"], y),
        "cut": (x + s["nick"], y),
    }


@_steady(bind=(0.0, 0.5, 1.0), cut=(0.0, 0.2, 0.6, 1.0))
def cas9(spec: dict, kit: Kit) -> m.Mobject:
    """Cas9 with its guide RNA finds a site in DNA, opens it and cuts both strands.

    The guide pairs with the bottom strand; the top strand is pushed aside (an R-loop). The PAM is
    the bright patch just right of the opening, and the cut falls three bases to its left.

    Fields:
        x, y: Centre of the DNA (px).
        w: Length of DNA (px). ``r``: radius of the helix, default ``0.04 w``.
        bind: 0-1. To 0.45 Cas9 comes down on the DNA; after that the DNA opens. Default 1.
        cut: 0-1. To 0.25 both strands are nicked; then the ends move apart and Cas9 lifts off.
        pam_color: default ``yellow``. guide_color: ``gold``. color: Cas9, ``teal``. dna_color: ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    s = _cas9_state(spec)
    x, y, w, r = float(spec["x"]), float(spec["y"]), s["w"], s["r"]
    teal, gold, blue = spec.get("color", "teal"), spec.get("guide_color", "gold"), spec.get("dna_color", "blue")
    rise = 0.18 * w * (1 - s["land"] * (1 - s["away"]))
    ink, opened = _Ink(kit), s["open"]
    lobes = np.array(
        [
            (-6.6, -0.6),
            (-6.3, -3.6),
            (-4.0, -5.6),
            (-1.2, -5.0),
            (0.4, -4.7),
            (2.4, -5.9),
            (5.4, -5.0),
            (6.6, -2.4),
            (6.3, 0.9),
            (4.6, 2.9),
            (1.6, 3.1),
            (-1.0, 2.8),
            (-4.2, 3.1),
            (-6.1, 1.8),
        ]
    )
    body = _smooth(lobes, closed=True, n=6) * r + [x, y - rise]
    ink.fill([body], teal, -0.45, -0.75, edge=-0.1)

    middle = 0.5 * (s["from"] + s["to"])
    left, right = middle + (s["from"] - middle) * opened, middle + (s["to"] - middle) * opened
    step = 0.46 * r
    letters = _letters(spec.get("sequence", ""), int(w / step))
    at = (np.arange(len(letters)) - (len(letters) - 1) / 2) * step
    nick = s["nick"]
    clip = float(_ease(s["cut"], 0.0, 0.25))
    pam = [_circle(x + s["to"] + 1.05 * r + s["gap"], y, 1.0 * r, 1.45 * r)]
    ink.fill(pam, spec.get("pam_color", "yellow"), opacity=0.35)
    for a, b, move in ((-w / 2, nick, -s["gap"]), (nick, w / 2, s["gap"])):
        if clip > 0:
            a, b = (a, b - 0.16 * r * clip) if move <= 0 and a < 0 and b == nick else (a + 0.16 * r * clip, b)
        line = np.linspace(a, b, int(260 * (b - a) / w) + 10)
        shape = _opened(line, left, right, r, 4.6 * r, 1.1 * r * opened, 1.7 * r)
        pick = (at > a) & (at < b)
        _duplex(
            ink,
            x + move,
            y,
            line,
            shape,
            r,
            0.34 * r,
            "".join(c for c, p in zip(letters, pick, strict=True) if p),
            at[pick],
            (blue, blue),
        )
    paired, level = 1 - s["away"], y + 0.1 * r + (-rise if s["land"] < 1 or s["away"] > 0 else 0.0)
    guide = _smooth(
        [
            [x - 3.6 * r, level],
            [x + 2.0 * r, level],
            [x + 3.4 * r, level - 0.3 * r],
            [x + 3.9 * r, level - 1.6 * r],
            [x + 3.0 * r, level - 3.0 * r],
            [x + 3.2 * r, level - 4.3 * r],
            [x + 4.1 * r, level - 4.4 * r],
            [x + 4.2 * r, level - 3.1 * r],
            [x + 4.9 * r, level - 2.2 * r],
            [x + 5.4 * r, level - 3.4 * r],
        ],
        n=8,
    )
    pick = np.flatnonzero((at > -3.5 * r) & (at < 2.9 * r))
    reach = 0.45 + 0.52 * opened * paired
    ink.tiles(
        [
            (
                letters[i].replace("T", "U"),
                np.array([x + at[i], level]),
                np.array([0.0, 1.0]),
                reach * _purine(letters[i]) * 2 * r,
                0.62 * step,
                -0.1,
            )
            for i in pick
        ]
    )
    ink.line(
        [np.stack([[x + 3.05 * r, level - q * r], [x + 4.15 * r, level - q * r]]) for q in (3.2, 3.65, 4.1)],
        gold,
        0.12 * r,
        0.4,
    )
    ink.rope([guide], gold, 0.42 * r)
    ink.protein(body, teal, 0.0, 0.3, 4, 5)
    if 0 < s["cut"] < 0.6:
        flash = clip * (1 - float(_ease(s["cut"], 0.3, 0.6)))
        spread = 1.0 * r * opened + r
        for level_y in (y - spread, y + spread):
            star = [
                np.stack(
                    [
                        [x + nick + 0.35 * r * np.cos(t), level_y + 0.35 * r * np.sin(t)],
                        [x + nick + 0.95 * r * np.cos(t), level_y + 0.95 * r * np.sin(t)],
                    ]
                )
                for t in np.arange(8) / 8 * TAU
            ]
            ink.line(star, "white", max(2.5, 0.12 * r), opacity=flash)
    return ink.done()


def _lipids(ink: _Ink, spans: list[tuple[float, float]], y: float, thick: float) -> None:
    """A stretch of bilayer around ``y``: heads outside, tails inside."""
    head = 0.13 * thick
    heads, tails = [], []
    for a, b in spans:
        for x in np.arange(a + head, b, 2.15 * head):
            heads += [(x, y - thick / 2 + head), (x, y + thick / 2 - head)]
            for side in (-1, 1):
                for leg in (-0.42, 0.42):
                    top = y + side * (thick / 2 - 2 * head)
                    tails.append(
                        np.array(
                            [
                                [x + leg * head, top],
                                [x + leg * 1.4 * head, (top + y + side * 2) / 2],
                                [x + leg * head, y + side * 0.03 * thick],
                            ]
                        )
                    )
    ink.line(tails, "grey", max(2.0, 0.28 * head), -0.3)
    ink.fill([_circle(*p, head, n=16) for p in heads], "grey", -0.35)
    ink.fill([_circle(p[0] - 0.12 * head, p[1] - 0.12 * head, 0.75 * head, n=14) for p in heads], "grey", 0.12)


def nanopore_signal(spec: dict, x0: float, x1: float, y0: float, y1: float) -> list[list[float]]:
    """The current trace a ``nanopore`` would record, as points for ``flow:trace``.

    Tween the trace's ``progress`` together with the pore's ``pass``, both ``ease: linear``.

    Args:
        spec: A ``nanopore`` spec (its ``sequence``).
        x0: Left edge of the plot (px).
        x1: Right edge.
        y0: Top edge.
        y1: Bottom edge.

    Returns:
        ``[x, y]`` points, one level per base.
    """
    seq = _letters(spec.get("sequence", "GATTACAGCT"), len(spec.get("sequence", "GATTACAGCT")))
    height, step = {"A": 0.15, "C": 0.42, "G": 0.68, "T": 0.92}, (x1 - x0) / len(seq)
    points = []
    for i, base in enumerate(seq):
        level = y0 + height[base] * (y1 - y0)
        points += [[x0 + i * step + 0.1 * step, level], [x0 + (i + 1) * step - 0.1 * step, level]]
    return points


@_steady(**{"pass": STEPS})
def nanopore(spec: dict, kit: Kit) -> m.Mobject:
    """A single DNA strand threads through a protein pore in a membrane, base by base.

    A motor protein on top unzips the double strand and feeds one strand down. At ``pass`` t the
    base numbered ``t * len(sequence)`` sits in the narrow part, which lights up in its colour.

    Fields:
        x, y: Centre of the membrane (px).
        h: Height of the pore with its motor (px); the drawing is about ``1.75 h`` tall.
        w: Width of membrane shown (px), default ``2.4 h``.
        sequence: Bases read, first to last, default ``GATTACAGCT``.
        pass: 0-1, how much of the sequence has gone through.
        letters: 0-1, base letters on the strand below the pore. Default 1.
        color: Pore, default ``teal``. motor_color: default ``pink``. dna_color: ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, h = float(spec["x"]), float(spec["y"]), float(spec["h"])
    w, seq = float(spec.get("w", 2.4 * h)), spec.get("sequence", "GATTACAGCT").upper()
    teal, blue, pink = spec.get("color", "teal"), spec.get("dna_color", "blue"), spec.get("motor_color", "pink")
    ink, thick = _Ink(kit), 0.25 * h
    _lipids(ink, [(x - w / 2, x - 0.2 * h), (x + 0.2 * h, x + w / 2)], y, thick)
    right = np.array(
        [
            (0.085, -0.40),
            (0.24, -0.415),
            (0.31, -0.33),
            (0.30, -0.20),
            (0.215, -0.13),
            (0.20, 0.0),
            (0.21, 0.13),
            (0.19, 0.19),
            (0.10, 0.185),
            (0.075, 0.10),
            (0.045, 0.0),
            (0.07, -0.12),
            (0.105, -0.27),
        ]
    )
    walls = [_smooth(right * [k, 1], closed=True, n=6) * h + [x, y] for k in (-1, 1)]
    back = _smooth(
        [
            (-0.1, -0.38),
            (0, -0.41),
            (0.1, -0.38),
            (0.12, -0.2),
            (0.06, 0),
            (0.1, 0.17),
            (0, 0.2),
            (-0.1, 0.17),
            (-0.06, 0),
            (-0.12, -0.2),
        ],
        closed=True,
        n=5,
    ) * h + [x, y]
    ink.fill([back], teal, -0.75)

    count, step = len(seq), 0.092 * h
    slide = _share(spec, "pass") * count
    path_top, neck = y - 0.60 * h, y
    lines = np.linspace(path_top, y + 0.80 * h, 60)
    sway = 0.045 * h * np.sin((lines - y) / (0.16 * h)) * _ease(lines, y + 0.2 * h, y + 0.5 * h)
    strand_path = np.stack([x + sway - 0.03 * h, lines], axis=1)
    entered = min((slide + 6) * step, _lengths(strand_path)[-1] - (neck - path_top)) + (neck - path_top)
    current = min(int(slide), count - 1)
    glow = float(np.sin(np.pi * np.clip(slide - current, 0.02, 0.98))) * 0.5 + 0.5
    items, marks = [], []
    normal = _normals(strand_path)
    for i in range(-7, count + 8):
        s = (neck - path_top) + (slide - i - 0.5) * step
        if not 0 < s < entered:
            continue
        p = _at(strand_path, s)[0]
        n = np.array([np.interp(s, _lengths(strand_path), normal[:, k]) for k in (0, 1)])
        base = seq[i] if 0 <= i < count else FILLER[i % len(FILLER)]
        size = float(_ease(entered - s, 0, step))
        inside = abs(p[1] - y) < 0.17 * h
        reach = (0.055 if inside else 0.115) * h * size
        items.append((base, p, -n, reach, 0.78 * step, 0.1 if i == current else (-0.15 if 0 <= i < count else -0.5)))
        if not inside and 0 <= i < count and p[1] > y and size > 0.9:
            marks.append((base, *(p - n * 0.068 * h)))
    ink.tiles(items)
    ink.rope([_cut(strand_path, 0, entered)], blue, 0.035 * h)
    ink.text(marks, 0.72 * step, "black", opacity=_share(spec, "letters", 1.0))
    for wall in walls:
        ink.protein(wall, teal, 0.0, 1.0, 3, 3)
    tone = BASE_COLORS[seq[current]]
    for k in (1.0, 0.7, 0.42):
        ink.fill([_circle(x, y, 0.115 * h * k, 0.075 * h * k)], tone, 0.2, opacity=0.3 * glow)

    motor = _blob(x, y - 0.545 * h, 0.40 * h, 0.27 * h, 9, 0.05)
    ink.fill([motor], pink, -0.5, -0.75, edge=-0.15)
    r = 0.075 * h
    top = np.linspace(-0.62 * h, 0.0, 90)
    shape = _opened(top, 0.0, 0.0, r, 4.6 * r, 0.0, r, 1.0, -slide * step / (4.6 * r))
    turned = _Ink(kit, 90.0, (x, y - 0.56 * h))
    at = np.arange(-0.62 * h + (slide * 0.46 * r * 2) % (0.46 * r), 0.0, 0.46 * r)
    _duplex(turned, x, y - 0.56 * h, top, shape, r, 0.36 * r, _letters("", len(at)), at, (blue, blue))
    ink.mobs += turned.mobs
    ink.protein(motor, pink, 0.0, 0.92, 9, 4)
    return ink.done()


@_steady(eat=FINE, tags=(0.0, 1.0))
def proteasome(spec: dict, kit: Kit) -> m.Mobject:
    """A proteasome pulls in a protein tagged with ubiquitin and lets out short peptides.

    Fields:
        x, y: Centre of the barrel (px).
        h: Height of the barrel with its lids (px); the drawing is about ``2 h`` tall.
        eat: 0-1. To 0.2 the ubiquitins let go and leave; the chain then runs in and comes out in
            pieces below.
        tags: 0-1, the ubiquitins on the protein, default 1.
        color: Lids, default ``teal``. ring_colors: outer and inner rings, default
            ``["purple", "gold"]``.
        chain_color: default ``pink``. tag_color: default ``green``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, h = float(spec["x"]), float(spec["y"]), float(spec["h"])
    eat, ink = _share(spec, "eat"), _Ink(kit)
    teal, rings = spec.get("color", "teal"), spec.get("ring_colors", ["purple", "gold"])
    pink, green = spec.get("chain_color", "pink"), spec.get("tag_color", "green")
    r, lobe = 0.24 * h, 0.066 * h
    levels = [(-0.235, rings[0]), (-0.08, rings[1]), (0.08, rings[1]), (0.235, rings[0])]
    ink.fill([_blob(x, y - 0.40 * h, 0.62 * h, 0.2 * h, 5, 0.03)], teal, -0.6)
    for level, color in levels:
        back = [
            _circle(x + r * np.cos(t), y + level * h - 0.05 * h * np.sin(t), lobe, 0.083 * h)
            for t in np.linspace(0.35, np.pi - 0.35, 4)
        ]
        ink.fill(back, color, -0.72)

    bead, gap = 0.034 * h, 0.05 * h
    a = np.linspace(0, 1, 60)
    curl = np.stack(
        [
            x + 0.03 * h + (0.05 + 0.17 * np.sin(np.pi * a) ** 0.6) * h * np.sin(a * 21),
            y - (0.98 - 0.36 * a) * h + 0.05 * h * np.cos(a * 33),
        ],
        axis=1,
    )
    path = _smooth(np.vstack([curl[::2], [[x, y - 0.55 * h], [x, y - 0.4 * h], [x, y], [x, y + 0.30 * h]]]), n=5)
    total, count = _lengths(path)[-1], 36
    entry = total - 0.85 * h
    pull = float(_ease(eat, 0.12, 1.0))
    s = entry - 0.05 * h - np.arange(count) * gap * (entry - 0.05 * h) / (count * gap) + pull * (total + 0.42 * h)
    here = s < total
    spots = _at(path, np.maximum(s[here], 0))
    if here.any():
        ink.line([_cut(path, max(s[here].min(), 0), s[here].max())], pink, 0.9 * bead, -0.4)
        ink.ball(spots, bead, pink)
    pieces, links = [], []
    for i in np.flatnonzero(~here):
        group, inside = divmod(int(i), 4)
        out = (s[i - inside] if i >= inside else s[i]) - total
        rng = np.random.default_rng(500 + group)
        aim = 2 * ((group * 0.618 + 0.3) % 1.0) - 1
        far = float(1 - np.exp(-2.6 * out / h))
        base = np.array([x + aim * 0.62 * h * far, y + (0.40 + far * (0.2 + 0.36 * ((group * 0.382 + 0.2) % 1.0))) * h])
        tilt = rng.uniform(0, np.pi) * far + (1 - far) * np.pi / 2
        pieces.append(
            (
                group,
                base
                + (inside - 1.5) * 2 * bead * np.array([np.cos(tilt), np.sin(tilt)]) * (0.4 + 0.6 * min(far * 4, 1)),
            )
        )
    for group in {g for g, _ in pieces}:
        members = np.array([p for g, p in pieces if g == group])
        if len(members) > 1:
            links.append(members)
    ink.line(links, pink, 0.9 * bead, -0.4)
    ink.ball([p for _, p in pieces], bead, pink)

    ink.fill([_blob(x, y + 0.395 * h, 0.6 * h, 0.17 * h, 6, 0.03)], teal, 0.0, -0.5, 0.88, edge=0.2)
    for level, color in levels[::-1]:
        for t in (np.pi * 0.13, np.pi * 0.87, np.pi * 0.32, np.pi * 0.68, np.pi * 0.5):
            spot = (x + r * np.cos(t), y + level * h + 0.045 * h * np.sin(t))
            ink.fill(
                [_circle(*spot, lobe * 1.06, 0.086 * h)],
                color,
                0.12 if abs(t - np.pi / 2) < 1 else -0.12,
                -0.5,
                0.86,
                edge=0.2,
                edge_px=2,
            )
    lid = _smooth(
        [
            (-0.31, -0.36),
            (-0.33, -0.44),
            (-0.24, -0.50),
            (-0.12, -0.485),
            (-0.05, -0.435),
            (0.05, -0.435),
            (0.12, -0.49),
            (0.25, -0.50),
            (0.33, -0.43),
            (0.31, -0.35),
            (0.15, -0.32),
            (-0.15, -0.32),
        ],
        closed=True,
        n=6,
    ) * h + [x, y]
    ink.protein(lid, teal, 0.0, 0.92, 4, 4)

    tags = _share(spec, "tags", 1.0)
    if tags > 0:
        go = float(_ease(eat, 0.02, 0.24))
        root = _at(path, 0.40 * entry)[0]
        base = root + [0.17 * h, -0.02 * h]
        spots = [base + np.array([0.105 * h * i, -0.05 * h * i * (1 - 0.2 * i)]) for i in range(4)]
        shown, drift = tags * (1 - float(_ease(eat, 0.12, 0.26))), np.array([0.35 * h, -0.1 * h]) * go
        ink.line(
            [np.vstack([root * (1 - go) + (spots[0] + drift) * go, np.array(spots) + drift])],
            green,
            0.02 * h,
            -0.2,
            shown,
        )
        ink.ball(np.array(spots) + drift, 0.05 * h, green, shown)
    return ink.done()


def _seed(ink: _Ink, x: float, y: float, r: float, color: str, wrinkle: float, seed: int = 1) -> None:
    """One pea."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0, TAU, 97)
    k = np.array([5, 8, 11])[:, None]
    dents = (np.array([0.07, 0.06, 0.035])[:, None] * np.abs(np.sin(k * t / 2 + rng.uniform(0, TAU, (3, 1))))).sum(0)
    ring = np.stack([np.cos(t), np.sin(t)], axis=1) * (1 - wrinkle * dents)[:, None] * r + [x, y]
    ring[-1] = ring[0]
    ink.fill([ring], color, 0.06, -0.5, edge=-0.3, edge_px=max(2, 0.03 * r))
    ink.fill([_circle(x - 0.12 * r, y - 0.14 * r, 0.70 * r)], color, 0.25, 0.0, 0.5 * (1 - 0.6 * wrinkle))
    if wrinkle > 0:
        folds = []
        for i in range(9):
            a, d = i * 2.4 + rng.uniform(0, 0.6), r * np.sqrt((i + 0.6) / 9.5) * 0.66
            c, turn, size = (
                np.array([x + d * np.cos(a), y + d * np.sin(a)]),
                rng.uniform(0, TAU),
                r * rng.uniform(0.15, 0.24),
            )
            u = np.linspace(-1, 1, 9)
            bend = np.stack([u, 0.5 * u**2], axis=1) * size
            folds.append(c + bend @ np.array([[np.cos(turn), np.sin(turn)], [-np.sin(turn), np.cos(turn)]]))
        ink.line([f + 0.03 * r for f in folds], color, 0.06 * r, 0.5, 0.45 * wrinkle)
        ink.line(folds, color, max(2.0, 0.045 * r), -0.5, wrinkle)
    ink.fill([_circle(x - 0.36 * r, y - 0.42 * r, 0.17 * r, 0.12 * r)], "white", opacity=0.75 * (1 - 0.55 * wrinkle))


@_steady(wrinkle=(0.0, 0.5, 1.0))
def pea(spec: dict, kit: Kit) -> m.Mobject:
    """A pea seed, or an open pod with a row of peas.

    Fields:
        x, y: Centre (px).
        r: Radius of a seed (px).
        form: ``seed`` (default) or ``pod``.
        color: Seed colour, ``yellow`` (default) or ``green``.
        wrinkle: 0-1, smooth to wrinkled. Default 0.
        peas: For a pod: one entry per pea, ``[color, wrinkle]``. Default five yellow, smooth peas.
        pod_color: default ``green``. ``angle``: tilt of the pod in degrees, default 0.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The drawing.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec["r"])
    ink = _Ink(kit, float(spec.get("angle", 0.0)), (x, y))
    if spec.get("form", "seed") == "seed":
        _seed(ink, x, y, r, spec.get("color", "yellow"), _share(spec, "wrinkle"), int(spec.get("seed", 1)))
        return ink.done()
    peas = spec.get("peas", [["yellow", 0.0]] * 5)
    pod, half = spec.get("pod_color", "green"), (len(peas) * 2.02 * r) / 2 + 1.3 * r
    u = np.linspace(-1, 1, 60)
    belly = (1 - np.abs(u) ** 2.6) ** 0.75
    sag = 0.35 * r * (1 - u**2)
    mid = np.stack([x + u * half, y + sag - 0.2 * r], axis=1)
    ink.fill([_tube(mid, 3.5 * r * belly + 2)], pod, -0.3, -0.62, edge=0.1)
    ink.fill([_tube(mid - [0, 0.05 * r], 2.75 * r * belly + 1)], pod, -0.72)
    tip = np.array(
        [[x + half - 3, y - 0.2 * r], [x + half + 0.35 * r, y - 0.35 * r], [x + half + 0.7 * r, y - 0.75 * r]]
    )
    stalk = np.array(
        [[x - half + 3, y - 0.2 * r], [x - half - 0.6 * r, y - 0.45 * r], [x - half - 1.3 * r, y - 0.35 * r]]
    )
    ink.rope([_smooth(tip)], pod, 0.13 * r, -0.2)
    ink.rope([_smooth(stalk)], pod, 0.28 * r, -0.2)
    for i, (color, wrinkle) in enumerate(peas):
        a = (i - (len(peas) - 1) / 2) * 2.02 * r
        _seed(
            ink,
            x + a,
            y - 0.2 * r + 0.35 * r * (1 - (a / half) ** 2),
            r * (0.98 - 0.12 * (a / half) ** 2),
            color,
            float(wrinkle),
            i + 1,
        )
    lip = np.vstack(
        [
            mid + np.stack([0 * u, 1.75 * r * belly + 1], axis=1),
            (mid + np.stack([0 * u, 0.98 * r * belly], axis=1))[::-1],
        ]
    )
    ink.fill([np.vstack([lip, lip[:1]])], pod, 0.05, -0.4, 0.96, edge=0.25)
    return ink.done()
