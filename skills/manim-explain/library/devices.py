"""Shape library: the things philosophical arguments are made of.

Machines (``tape``, ``state_graph``, ``network``, ``logic_box``, ``governor``, ``flywheel_engine``, ``mill``), scenes
(``mary_room``, ``answer_tree``, ``drawers``, ``campus``) and small props (``frog``, ``gauge``, ``hourglass``, ...).

Every component is ``name(spec, kit) -> Mobject`` in canvas pixels (y down) and palette tokens. Fields described as
0-1, positions and phases are meant for the ``tween`` action, and are clipped to safe values. ``points(spec)`` returns the
canvas points that labels, arrows and other objects can be attached to; it takes the same spec, ``name`` included.

Colours follow the series: physical things blue and grey, computation teal, behaviour green, content gold.
"""

from functools import lru_cache

import manimgx as m
import numpy as np
import pathops

from explain.objects import Kit

TAU = 2 * np.pi
BLANKS = ("", " ", "_")


# ---------------------------------------------------------------- numbers and outlines


def _clip(value: object) -> float:
    """Limit a number to 0-1."""
    return float(np.clip(float(value), 0.0, 1.0))


def _ease(t: float | np.ndarray, a: float = 0.0, b: float = 1.0) -> float | np.ndarray:
    """0 before ``a``, 1 after ``b``, smooth in between."""
    t = np.clip((np.asarray(t, dtype=float) - a) / (b - a), 0.0, 1.0)
    out = t * t * (3 - 2 * t)
    return out if out.ndim else float(out)


def _arr(*points: object) -> np.ndarray:
    """Points as an ``(n, 2)`` array."""
    return np.array(points, dtype=float)


def _circle(x: float, y: float, rx: float, ry: float | None = None, n: int = 40) -> np.ndarray:
    """An ellipse outline."""
    t = np.arange(n) / n * TAU
    return np.stack([x + rx * np.cos(t), y + (rx if ry is None else ry) * np.sin(t)], axis=1)


def _arc(x: float, y: float, rx: float, ry: float, a: float, b: float, n: int = 24) -> np.ndarray:
    """An elliptic arc from angle ``a`` to ``b`` (radians, clockwise on screen)."""
    t = np.linspace(a, b, n)
    return np.stack([x + rx * np.cos(t), y + ry * np.sin(t)], axis=1)


def _box(x0: float, y0: float, x1: float, y1: float, r: float = 0.0) -> np.ndarray:
    """A rectangle outline, with corners of radius ``r``."""
    r = min(r, abs(x1 - x0) / 2, abs(y1 - y0) / 2)
    if r <= 0:
        return _arr((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    q = np.pi / 2
    return np.vstack([_arc(x0 + r, y0 + r, r, r, 2 * q, 3 * q, 7), _arc(x1 - r, y0 + r, r, r, 3 * q, 4 * q, 7),
                      _arc(x1 - r, y1 - r, r, r, 0, q, 7), _arc(x0 + r, y1 - r, r, r, q, 2 * q, 7)])


def _turn(points: np.ndarray, angle: float, about: tuple = (0.0, 0.0)) -> np.ndarray:
    """Rotate points by ``angle`` radians, clockwise on screen."""
    c, s = np.cos(angle), np.sin(angle)
    return (np.asarray(points, dtype=float) - about) @ np.array([[c, s], [-s, c]]) + about


def _copies(shape: np.ndarray, places: np.ndarray) -> np.ndarray:
    """One shape at many places, as an ``(n, k, 2)`` array."""
    return shape[None] + np.asarray(places, dtype=float)[:, None]


def _curve(points: object, closed: bool = False, n: int = 8) -> np.ndarray:
    """A smooth curve through waypoints, ``n`` samples per piece (Catmull-Rom)."""
    p = np.asarray(points, dtype=float)
    q = np.vstack([p[-1], p, p[0], p[1]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    t = np.arange(n)[None, :, None] / n
    a, b, c, d = (q[i : len(q) - 3 + i, None] for i in range(4))
    out = 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3)
    out = out.reshape(-1, 2)
    return out if closed else np.vstack([out, p[-1]])


def _lengths(path: np.ndarray) -> np.ndarray:
    """Distance along a polyline at each of its points."""
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])


def _at(path: np.ndarray, share: object) -> np.ndarray:
    """Points at shares 0-1 of a polyline's length."""
    s = _lengths(path)
    d = np.clip(share, 0, 1) * s[-1]
    return np.stack([np.interp(d, s, path[:, 0]), np.interp(d, s, path[:, 1])], axis=-1)


def _part(path: np.ndarray, a: float, b: float) -> np.ndarray:
    """The piece of a polyline between two shares of its length."""
    s = _lengths(path) / max(_lengths(path)[-1], 1e-9)
    return np.vstack([_at(path, a), path[(s > a) & (s < b)], _at(path, b)])


def _normals(path: np.ndarray) -> np.ndarray:
    """Unit normals of a polyline."""
    d = np.gradient(path, axis=0)
    d = d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    return np.stack([-d[:, 1], d[:, 0]], axis=1)


def _band(path: np.ndarray, width: object) -> np.ndarray:
    """The outline of a flat-ended band along a path; ``width`` may vary along it."""
    side = _normals(path) * (np.broadcast_to(np.asarray(width, dtype=float), len(path)) / 2)[:, None]
    return np.vstack([path + side, (path - side)[::-1]])


def _capsule(a: object, b: object, ra: float, rb: float | None = None, n: int = 10) -> np.ndarray:
    """A bar with round ends of radii ``ra`` and ``rb``."""
    a, b, rb = np.asarray(a, dtype=float), np.asarray(b, dtype=float), ra if rb is None else rb
    t = np.arctan2(*(b - a)[::-1])
    return np.vstack([_arc(*b, rb, rb, t - np.pi / 2, t + np.pi / 2, n), _arc(*a, ra, ra, t + np.pi / 2, t + 3 * np.pi / 2, n)])


def _area(poly: np.ndarray) -> float:
    """Signed polygon area."""
    x, y = poly.T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def _union(polys: list[np.ndarray], soft: float = 0.0, step: float = 4.0) -> list[np.ndarray]:
    """Merge overlapping polygons into one outline, its corners rounded by ``soft`` units."""
    path = pathops.Path()
    pen = path.getPen()
    for poly in polys:
        poly = poly if _area(poly) > 0 else poly[::-1]
        pen.moveTo(tuple(map(float, poly[0])))
        for q in poly[1:]:
            pen.lineTo((float(q[0]), float(q[1])))
        pen.closePath()
    path.simplify(fix_winding=True)
    rings: list[list] = []
    for verb, pts in path.segments:
        if verb == "moveTo":
            rings.append([pts[0]])
        elif verb == "lineTo":
            rings[-1].append(pts[0])
    out = []
    for ring in (np.array(r) for r in rings if len(r) > 2):
        if abs(_area(ring)) < 12:
            continue
        loop = np.vstack([ring, ring[:1]])
        n = max(int(_lengths(loop)[-1] / step), 24)
        p = _at(loop, np.arange(n) / n)
        if soft:
            gain = np.exp(-2 * (np.pi * soft * np.fft.fftfreq(n, d=_lengths(loop)[-1] / n)) ** 2)[:, None]
            p = np.fft.ifft(np.fft.fft(p, axis=0) * gain, axis=0).real
        out.append(p)
    return out


def _gear(x: float, y: float, r: float, teeth: int, angle: float, depth: float) -> np.ndarray:
    """A gear outline with pitch radius ``r`` and one tooth centred on ``angle``."""
    pitch = TAU / teeth
    a = angle + pitch * (np.arange(teeth)[:, None] + np.array([-0.29, -0.15, 0.15, 0.29]))
    rad = np.tile([r - depth / 2, r + depth / 2, r + depth / 2, r - depth / 2], teeth)
    return np.stack([x + rad * np.cos(a.ravel()), y + rad * np.sin(a.ravel())], axis=1)


def _meshed(angle: float, teeth: int, toward: float, teeth2: int) -> float:
    """The angle of a second gear that lies in direction ``toward`` and meshes with the first."""
    return toward + np.pi - TAU / teeth2 * (0.5 - (toward - angle) * teeth / TAU)


# ---------------------------------------------------------------- the pen


@lru_cache(maxsize=4096)
def _tint(color: str, shade: float) -> str:
    """Mix a hex colour towards white (``shade`` > 0) or black (< 0)."""
    goal = 255.0 if shade > 0 else 0.0
    return "#" + "".join(f"{round(c + (goal - c) * abs(shade)):02x}" for c in (int(color[i : i + 2], 16) for i in (1, 3, 5)))


@lru_cache(maxsize=512)
def _glyph(kit: Kit, text: str, weight: str) -> np.ndarray:
    """Outline of a short text at 100 px, centred (y down)."""
    parts = kit.text(text, 100, "white", weight=weight).family_members_with_points()
    flat = np.vstack([p.points for p in parts])[:, :2] * [kit.px_per_unit, -kit.px_per_unit]
    return flat - (flat.min(0) + flat.max(0)) / 2


class _Pen:
    """Collects painted paths, given in a component's own units, in drawing order.

    Args:
        kit: Unit conversion.
        x: Canvas x of the drawing's origin.
        y: Canvas y of the drawing's origin.
        s: Canvas pixels per drawing unit.
        weight: Factor on line widths, default ``s``; no line gets thinner than 2 px.
    """

    def __init__(self, kit: Kit, x: float, y: float, s: float, weight: float | None = None) -> None:
        """Set up the placement."""
        self.kit, self.home, self.s = kit, np.array([x, y], dtype=float), float(s)
        self.weight = self.s if weight is None else float(weight)
        self.mobs: list[m.Mobject] = []
        self.level = 1.0
        canvas = kit.style.canvas
        self.middle = np.array([canvas.width / 2, canvas.height / 2])

    def tint(self, color: str, shade: float) -> str:
        """A palette token (or hex), lightened or darkened."""
        return _tint(color if color.startswith("#") else self.kit.color(color), round(shade, 2))

    def _add(self, cubics: np.ndarray, **look: object) -> None:
        """Add one path of cubic control points in drawing units."""
        px = cubics * self.s + self.home
        points = np.zeros((len(px), 3))
        points[:, :2] = (px - self.middle) * [1 / self.kit.px_per_unit, -1 / self.kit.px_per_unit]
        mob = m.VMobject(joint_type=m.LineJointType.ROUND, cap_style=m.CapStyleType.ROUND, **look)
        mob.set_points(points)
        self.mobs.append(mob)

    @staticmethod
    def _cubics(paths: list[np.ndarray], closed: bool) -> np.ndarray:
        """Polylines as straight cubic segments, one subpath each; an ``(n, k, 2)`` array is the fast way for equal shapes."""
        if isinstance(paths, np.ndarray):
            p = np.concatenate([paths, paths[:, :1]], axis=1) if closed else paths
            a, b = p[:, :-1].reshape(-1, 2), p[:, 1:].reshape(-1, 2)
            third = (b - a) / 3
            return np.stack([a, a + third, b - third, b], axis=1).reshape(-1, 2)
        rows = [np.vstack([p, p[:1]]) if closed else p for p in paths]
        points = np.concatenate(rows)
        keep = np.ones(len(points), dtype=bool)
        keep[np.cumsum([len(r) for r in rows]) - 1] = False
        a, b = points[:-1][keep[:-1]], points[1:][keep[:-1]]
        third = (b - a) / 3
        return np.stack([a, a + third, b - third, b], axis=1).reshape(-1, 2)

    def fill(self, paths: list[np.ndarray], color: str, shade: float = -0.7, to: float | None = None,
             edge: float | None = None, width: float = 4.0, opacity: float = 1.0, toward: np.ndarray = m.DOWN) -> None:
        """Fill closed outlines, flat or from ``shade`` to ``to``; ``edge`` is the outline's shade."""
        opacity *= self.level
        if not len(paths) or opacity < 0.004:
            return
        look: dict = {"fill_color": self.tint(color, shade), "fill_opacity": opacity, "stroke_width": 0}
        if edge is not None:
            look |= {"stroke_color": self.tint(color, edge), "stroke_opacity": opacity,
                     "stroke_width": self.kit.stroke(max(width * self.weight, 2.0))}
        self._add(self._cubics(paths, True), **look)
        if to is not None:
            self.mobs[-1].set_fill([self.tint(color, shade), self.tint(color, to)], opacity)
            self.mobs[-1].set_sheen_direction(toward)

    def line(self, paths: list[np.ndarray], color: str, width: float = 4.0, shade: float = 0.0, opacity: float = 1.0,
             closed: bool = False) -> None:
        """Stroke lines with round ends."""
        opacity *= self.level
        if len(paths) and opacity >= 0.004:
            self._add(self._cubics(paths, closed), stroke_color=self.tint(color, shade), stroke_opacity=opacity,
                      stroke_width=self.kit.stroke(max(width * self.weight, 2.0)), fill_opacity=0)

    def rod(self, paths: list[np.ndarray], color: str, width: float, shade: float = -0.35, edge: float = 0.1,
            opacity: float = 1.0) -> None:
        """A round bar: outline, then a darker body inside."""
        self.line(paths, color, width, edge, opacity)
        self.line(paths, color, max(width - 7, width * 0.45), shade, opacity)

    def ball(self, x: float, y: float, r: float, color: str, shade: float = -0.45, edge: float = 0.1, width: float = 4.0,
             opacity: float = 1.0) -> None:
        """A round body lit from the upper left."""
        self.fill([_circle(x, y, r, n=48)], color, shade, edge=edge, width=width, opacity=opacity)
        self.fill([_circle(x - 0.08 * r, y - 0.1 * r, 0.78 * r, n=40)], color, shade + 0.14, opacity=opacity)
        self.line([_arc(x, y, 0.62 * r, 0.62 * r, np.pi * 1.08, np.pi * 1.42, 10)], color, max(0.11 * r, 3), 0.55, 0.85 * opacity)

    def glow(self, x: float, y: float, r: float, color: str, level: float, ry: float | None = None,
             rings: int = 14) -> None:
        """A soft light, brightest in the middle."""
        for i, k in enumerate(np.linspace(1.0, 0.3, rings)) if level > 0.01 else ():
            self.fill([_circle(x, y, r * k, (r if ry is None else ry) * k)], color, 0, opacity=1.26 * (i + 1) / (rings * (rings + 1)) * level)

    def halo(self, paths: list[np.ndarray], color: str, level: float, reach: float = 34, closed: bool = True) -> None:
        """A soft light around outlines or along lines."""
        for i, k in enumerate(np.linspace(1.0, 0.25, 9)) if level > 0.01 else ():
            self.line(paths, color, reach * k, 0, 0.013 * (i + 1) * level, closed)

    def text(self, items: list[tuple], size: float, color: str, shade: float = 0.0, opacity: float = 1.0,
             weight: str = "NORMAL") -> None:
        """Short texts ``(text, x, y)``, centred, in one path; blanks are skipped."""
        items = [i for i in items if str(i[0]).strip()]
        opacity *= self.level
        if items and opacity >= 0.004:
            self._add(np.vstack([_glyph(self.kit, str(t), weight) * (size / 100) + [x, y] for t, x, y in items]),
                      fill_color=self.tint(color, shade), fill_opacity=opacity, stroke_width=0)

    def done(self, frame: tuple[float, float, float, float]) -> m.VGroup:
        """Everything drawn, with an invisible frame that keeps the object's box still during a tween."""
        self._add(self._cubics([_box(*frame)], True), fill_opacity=0, stroke_opacity=0, stroke_width=0)
        return m.VGroup(*self.mobs)


def _placed(spec: dict, s: float, table: dict[str, tuple]) -> dict[str, list[float]]:
    """Named points in drawing units, moved to the canvas."""
    return {k: [float(spec["x"] + s * x), float(spec["y"] + s * y)] for k, (x, y) in table.items()}


# ---------------------------------------------------------------- tape


def _tape_x(spec: dict, index: float) -> float:
    """Canvas x of the centre of cell ``index``."""
    c = float(spec.get("cell", 110))
    x0, x1 = float(spec.get("x0", 160)), float(spec.get("x1", 1760))
    home = spec.get("origin", (x0 + x1) / 2 - c * (len(spec["symbols"]) - 1) / 2)
    return float(home) + c * (index - float(spec.get("scroll", 0)))


def _tape_points(spec: dict) -> dict:
    """``cells`` (centres of the written cells), ``head``, ``lamps``, ``left``, ``right``."""
    c, y = float(spec.get("cell", 110)), float(spec["y"])
    hx = _tape_x(spec, float(spec.get("head", 0)))
    states = spec.get("states") or []
    gap = 0.56 * c
    return {"cells": [[_tape_x(spec, i), y] for i in range(len(spec["symbols"]))], "head": [hx, y - 1.5 * c],
            "lamps": [[hx + gap * (i - (len(states) - 1) / 2), y - 1.43 * c] for i in range(len(states))],
            "left": [float(spec.get("x0", 160)), y], "right": [float(spec.get("x1", 1760)), y]}


def tape(spec: dict, kit: Kit) -> m.Mobject:
    """A Turing machine: a paper strip in squares, and a head that slides over it, reads and writes.

    Fields:
        y: Centre line of the strip (px).
        symbols: What the squares hold from square 0 on, a string or list; ``_`` or a space is a blank square.
        x0, x1: Ends of the strip (px), default 160 and 1760. Beyond the frame (-100, 2020) it runs off the picture; tween
            ``x1`` to unroll it.
        cell: Size of a square (px), default 110.
        origin: Canvas x of square 0, default such that the symbols are centred.
        scroll: Squares the strip has slid to the left, continuous, default 0.
        head: Square under the head, continuous, default 0.
        show_head: 0-1, default 1.
        writes: ``[square, symbol]`` pairs in the order they are written, default none.
        written: How many of them are done, continuous, default 0; during each one the pencil dips.
        states: Names of the state lamps on the head, default none.
        lit: One 0-1 level per lamp, default the first lamp on.
        fade: 0-1, the ends of the strip fade out, default 0.
        color: The strip and its symbols, default ``teal``.
        head_color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    c, y, color = float(spec.get("cell", 110)), float(spec["y"]), spec.get("color", "teal")
    x0, x1 = float(spec.get("x0", 160)), max(float(spec.get("x1", 1760)), float(spec.get("x0", 160)) + 1)
    pen = _Pen(kit, 0, 0, 1, c / 110)
    top, low = y - c / 2, y + c / 2
    fade = _clip(spec.get("fade", 0))

    def seen(x: float) -> float:
        """Opacity at a place along the strip."""
        return 1 - fade * (1 - _ease(min(x - x0, x1 - x) / (2.2 * c)))

    first = int(np.floor((x0 - _tape_x(spec, 0)) / c + 0.5))
    last = int(np.ceil((x1 - _tape_x(spec, 0)) / c - 0.5))
    edges = [max(min(_tape_x(spec, i - 0.5), x1), x0) for i in range(first, last + 2)]
    if fade:
        for a, b in zip(edges, edges[1:], strict=False):
            look = seen((a + b) / 2)
            pen.fill([_box(a, top, b, low)], color, -0.8, opacity=look)
            pen.line([_arr((a, top), (b, top)), _arr((a, low), (b, low))], color, 4, opacity=look)
            pen.line([_arr((b, top), (b, low))], color, 3, -0.35, look if b < x1 else 0)
    else:
        pen.fill([_box(x0, top, x1, low)], color, -0.8, edge=0)
        pen.fill([_box(x0, top + 0.02 * c, x1, top + 0.12 * c)], color, -0.68)
        pen.line([_arr((x, top), (x, low)) for x in edges[1:-1] if x0 + 2 < x < x1 - 2], color, 3, -0.35)

    # symbols, with the writing in progress
    now = {i: [(str(s), 1.0)] for i, s in enumerate(spec["symbols"])}
    done, dip = float(spec.get("written", 0)), 0.0
    for k, (square, symbol) in enumerate(spec.get("writes") or []):
        share = float(np.clip(done - k, 0, 1))
        if share > 0:
            old = now.get(int(square), [("", 1.0)])[-1][0]
            now[int(square)] = [(old, 1 - _ease(share, 0.15, 0.5)), (str(symbol), _ease(share, 0.45, 0.85))]
        dip = max(dip, np.sin(np.pi * share))
    solid, passing = [], []
    for i, layers in now.items():
        x = _tape_x(spec, i)
        if x0 + 0.3 * c < x < x1 - 0.3 * c:
            for symbol, level in layers:
                if symbol not in BLANKS and level > 0:
                    whole = level * seen(x) > 0.995
                    (solid if whole else passing).append((symbol, x, y, level * seen(x)))
    pen.text([s[:3] for s in solid], 0.68 * c, color, 0.45)
    for symbol, x, sy, level in passing:
        pen.text([(symbol, x, sy)], 0.68 * c, color, 0.45, level)

    # the head: a carriage that clasps one square
    pen.level = _clip(spec.get("show_head", 1))
    hx, metal = _tape_x(spec, float(spec.get("head", 0))), spec.get("head_color", "grey_light")
    states = spec.get("states") or []
    half = max(0.92 * c, 0.28 * c * len(states) + 0.2 * c)
    pen.fill([_box(hx - c / 2, top, hx + c / 2, low)], color, 0.3, opacity=0.16)
    for side in (-1, 1):
        rail = _arr((hx + side * 0.6 * c, top - 0.5 * c), (hx + side * 0.6 * c, low + 0.14 * c), (hx + side * 0.44 * c, low + 0.14 * c))
        pen.rod([rail], metal, 13, -0.55, 0)
    tip = top - 0.03 * c + 0.36 * c * dip
    pen.fill([_arr((hx - 0.11 * c, tip - 0.5 * c), (hx + 0.11 * c, tip - 0.5 * c), (hx + 0.11 * c, tip - 0.22 * c), (hx, tip),
                   (hx - 0.11 * c, tip - 0.22 * c))], metal, -0.45, edge=0, width=3.5)
    pen.fill([_arr((hx - 0.045 * c, tip - 0.09 * c), (hx + 0.045 * c, tip - 0.09 * c), (hx, tip))], color, 0.2)
    roof, floor = top - 1.42 * c, top - 0.42 * c
    pen.fill([_box(hx - half, roof, hx + half, floor, 0.2 * c)], metal, -0.62, -0.82, edge=0, width=4.5)
    pen.line([_arr((hx - half + 0.2 * c, roof + 0.13 * c), (hx + half - 0.2 * c, roof + 0.13 * c))], metal, 3, -0.3)
    lit = spec.get("lit") or [1.0] + [0.0] * (len(states) - 1)
    lamps = [hx + 0.56 * c * (i - (len(states) - 1) / 2) for i in range(len(states))] or [hx]
    for x, level, name in zip(lamps, lit if states else [1.0], states or [""], strict=True):
        ly, level = y - 1.43 * c + (0 if states else 0.05 * c), _clip(level)
        pen.glow(x, ly, 0.42 * c, color, level)
        pen.fill([_circle(x, ly, 0.21 * c)], color, -0.85 + 0.85 * level, edge=-0.3 + 0.6 * level, width=3)
        pen.text([(name, x, ly)], 0.27 * c, "black" if level > 0.5 else color, 0, 1 if name else 0, "BOLD")
    pen.level = 1.0
    reach = [_tape_x(spec, i) for i in (0, len(spec["symbols"]) - 1)] if "head" in spec else [hx]
    return pen.done((min(x0, hx - half, *reach), roof - 4, max(x1, hx + half, *reach), low + 0.22 * c))


# ---------------------------------------------------------------- state graph


def _graph_edge(spec: dict, i: int, j: int, bend: float) -> np.ndarray:
    """The path of an edge from centre to centre; a loop above the node when both ends are the same."""
    a, b = (np.array(spec["nodes"][k][:2], dtype=float) for k in (i, j))
    if i == j:
        r = _graph_r(spec, i)
        away = _turn(_arr((0, -1)), np.radians(bend))[0]
        side = np.array([-away[1], away[0]])
        t = np.linspace(-0.8, 0.8, 40)[:, None] * np.pi
        return a + away * r * (1.55 + 0.72 * np.cos(t)) + side * r * 0.72 * np.sin(t)
    t = np.linspace(0, 1, 36)[:, None]
    d = b - a
    mid = (a + b) / 2 + bend * np.array([d[1], -d[0]]) * 2
    return (1 - t) ** 2 * a + 2 * t * (1 - t) * mid + t**2 * b


def _graph_r(spec: dict, i: int) -> float:
    """Radius of node ``i``."""
    r = spec.get("r", 60)
    return float(r[i] if isinstance(r, (list, tuple)) else r)


def _state_graph_points(spec: dict) -> dict:
    """``nodes`` (centres), ``edges`` (midpoints) and ``token``."""
    edges = [[*e, 0][:3] for e in spec.get("edges", [])]
    route = spec.get("path") or [0]
    travel = float(np.clip(spec.get("travel", 0), 0, len(route) - 1))
    k = min(int(travel), max(len(route) - 2, 0))
    token = spec["nodes"][route[0]][:2]
    if len(route) > 1:
        bend = next((e[2] for e in edges if [e[0], e[1]] == [route[k], route[k + 1]]), 0)
        token = _at(_graph_edge(spec, route[k], route[k + 1], bend), travel - k).tolist()
    return {"nodes": [list(n[:2]) for n in spec["nodes"]], "token": token,
            "edges": [_at(_graph_edge(spec, *e), 0.5).tolist() for e in edges]}


def state_graph(spec: dict, kit: Kit) -> m.Mobject:
    """States as circles and transitions as arrows, with a token that walks along them; also a web of mental states.

    Fields:
        nodes: ``[x, y]`` centres (px); tween the whole list to rearrange the web.
        edges: ``[from, to]`` or ``[from, to, bend]`` with node indices. ``bend`` bows the arrow to its left, as a share of its
            length (0.15 is gentle); for a loop ``[i, i, degrees]`` it turns the loop clockwise from straight up.
        r: Radius, one number or one per node, default 60.
        labels: Short text per node, default none.
        colors: Token per node, default ``color`` for all.
        color: Default ``teal`` (use ``yellow`` for mental states).
        path: Node indices the token visits, default none.
        travel: Steps taken along ``path``, continuous, default 0; the node it stands on lights up.
        lit: One 0-1 level per node, added to the token's light, default none.
        accept: Indices drawn with a double ring, default none.
        grow: 0-1, nodes and then their arrows appear in order, default 1.
        arrows: false draws plain links, default true.
        stroke: Line width (px), default 5.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    nodes = np.array([n[:2] for n in spec["nodes"]], dtype=float)
    count, width = len(nodes), float(spec.get("stroke", 5))
    color = spec.get("color", "teal")
    colors = spec.get("colors") or [color] * count
    radii = [_graph_r(spec, i) for i in range(count)]
    pen = _Pen(kit, 0, 0, 1)
    grow = _clip(spec.get("grow", 1)) * (count + 1)
    born = [_ease(grow - i) for i in range(count)]

    route, travel = spec.get("path") or [], float(spec.get("travel", 0))
    level = [float(v) for v in spec.get("lit") or [0.0] * count]
    step, share = 0, 0.0
    if route:
        travel = float(np.clip(travel, 0, len(route) - 1))
        step = min(int(travel), max(len(route) - 2, 0))
        share = travel - step
        level[route[step]] = max(level[route[step]], 1 - _ease(share, 0.1, 0.4))
        if len(route) > 1:
            level[route[step + 1]] = max(level[route[step + 1]], _ease(share, 0.65, 0.95))

    for i, j, bend in ([*e, 0][:3] for e in spec.get("edges", [])):
        shown = _ease(grow - max(i, j), 0.5, 1.4)
        if shown <= 0:
            continue
        path = _graph_edge(spec, i, j, bend)
        gap = np.hypot(*(path - nodes[i]).T) > radii[i] + 0.8 * width
        far = np.hypot(*(path - nodes[j]).T) > radii[j] + 1.2 * width
        keep = np.flatnonzero(gap & far) if i != j else np.flatnonzero(gap)
        if len(keep) < 3:
            continue
        dense = _at(path[keep[0] : keep[-1] + 1], np.linspace(0, shown, 24))
        active = len(route) > 1 and [i, j] == [route[step], route[step + 1]]
        hot = float(np.sin(np.pi * np.clip(share, 0, 1))) if active else 0.0
        tone = -0.3 + 0.55 * hot
        size = 5.4 * width
        if spec.get("arrows", True):
            tip = dense[-1]
            total = max(_lengths(dense)[-1], 1e-6)
            body = _part(dense, 0, max(1 - 0.75 * size / total, 0.02))
            back = body[-1]
            ahead = (tip - back) / max(np.hypot(*(tip - back)), 1e-6)
            side = np.array([-ahead[1], ahead[0]])
            root = tip - ahead * size
            pen.line([body], colors[i], width, tone)
            pen.fill([_arr(tip, root + side * 0.46 * size, root + ahead * 0.2 * size, root - side * 0.46 * size)], colors[i], tone)
        else:
            pen.line([dense], colors[i], width, tone)

    for i, (x, y) in enumerate(nodes):
        r, up = radii[i] * born[i], _clip(level[i])
        if r < 1:
            continue
        pen.glow(x, y, 1.75 * r, colors[i], up)
        pen.fill([_circle(x, y, r, n=56)], colors[i], -0.8 + 0.7 * up, -0.88 + 0.6 * up, edge=0.45 * up, width=width)
        if i in (spec.get("accept") or []):
            pen.line([_circle(x, y, 0.8 * r, n=48)], colors[i], 0.7 * width, 0.35 * up, closed=True)
        if spec.get("labels"):
            pen.text([(spec["labels"][i], x, y)], 0.8 * r, "text" if up < 0.5 else "black", 0, born[i])
    if len(route) > 1:
        x, y = _state_graph_points(spec)["token"]
        size, shown = 0.24 * float(np.mean(radii)), _ease(min(share, 1 - share), 0.02, 0.12)
        pen.glow(x, y, 3 * size, color, shown)
        pen.fill([_circle(x, y, size)], color, 0.75, opacity=shown)
    pad = max(radii)
    reach = np.vstack([nodes - 0.75 * pad, nodes + 0.75 * pad, *(_graph_edge(spec, *[*e, 0][:3]) for e in spec.get("edges", []))])
    return pen.done((*(reach.min(0) - pad), *(reach.max(0) + pad)))


# ---------------------------------------------------------------- network


def _net_state(spec: dict) -> tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray]]:
    """Node centres, weights and activations of a network, layer by layer."""
    sizes = [int(n) for n in spec.get("layers", [4, 6, 6, 3])]
    w, h = float(spec.get("w", 1200)), float(spec.get("h", 700))
    r = _net_r(spec)
    gap = min((h - 2 * r) / max(max(sizes) - 1, 1), 4 * r)
    xs = np.linspace(spec["x"] - w / 2 + r, spec["x"] + w / 2 - r, len(sizes))
    places = [np.stack([np.full(n, x), spec["y"] + gap * (np.arange(n) - (n - 1) / 2)], axis=1)
              for x, n in zip(xs, sizes, strict=True)]
    learn = _clip(spec.get("learn", 0))

    def draw(seed: int) -> list[np.ndarray]:
        """Random weights, a few strong and many weak."""
        rng = np.random.default_rng(seed)
        return [np.clip(rng.normal(0, 0.5, (a, b)) * rng.uniform(0.3, 1.7, (a, b)), -1, 1)
                for a, b in zip(sizes, sizes[1:], strict=False)]

    seed = int(spec.get("seed", 1))
    old = [np.array(v, dtype=float) for v in spec["weights"]] if "weights" in spec else draw(seed)
    new = [np.array(v, dtype=float) for v in spec["weights2"]] if "weights2" in spec else draw(seed + 100)
    weights = [a + (b - a) * learn for a, b in zip(old, new, strict=True)] if learn else old
    if "activations" in spec:
        return places, weights, [np.array(a, dtype=float) for a in spec["activations"]]
    start = spec.get("input") or np.random.default_rng(seed + 7).uniform(0.1, 1, sizes[0]).round(2)
    acts = [np.array(start, dtype=float)]
    for v in weights:
        acts.append(1 / (1 + np.exp(-3.2 * (acts[-1] - 0.25) @ v)))
    return places, weights, acts


def _net_r(spec: dict) -> float:
    """Node radius of a network."""
    most = max(spec.get("layers", [4, 6, 6, 3]))
    return float(spec.get("r", min(0.36 * float(spec.get("h", 700)) / most, 46)))


def _network_points(spec: dict) -> dict:
    """``layers``: the node centres, layer by layer."""
    return {"layers": [p.tolist() for p in _net_state(spec)[0]]}


def network(spec: dict, kit: Kit) -> m.Mobject:
    """A layered neural network: brightness is activation, line strength is weight. It really computes its activations.

    Fields:
        x, y: Centre (px).
        w, h: Size (px), default 1200 by 700.
        layers: Nodes per layer, default ``[4, 6, 6, 3]``.
        r: Node radius (px), default fitted.
        input: Input activations 0-1, default seeded.
        activations: One list per layer, instead of the computed ones.
        weights, weights2: Matrices ``[from][to]`` in -1 to 1 per gap, before and after learning; default seeded.
        learn: 0-1, the weights move from the first set to the second and the activations follow, default 0.
        forward: 0-1, a pulse runs from the input to the output and lights the nodes; default 1 (all lit).
        backward: 0-1, an error runs from the output back; nothing shows at 0 and 1, default 0.
        numbers: 0-1, the activations as numbers in the nodes, default 0.
        lines: 0-1, opacity of the connections, default 1.
        seed: Default 1.
        color: Nodes and positive weights, default ``teal``.
        negative_color: Negative weights, default ``grey``.
        error_color: Default ``pink``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    places, weights, acts = _net_state(spec)
    r, color, bad = _net_r(spec), spec.get("color", "teal"), spec.get("error_color", "pink")
    pen = _Pen(kit, 0, 0, 1, r / 40)
    depth = len(places)
    wave = -0.4 + _clip(spec.get("forward", 1)) * (depth - 0.2)
    back = _clip(spec.get("backward", 0))
    error = depth - 0.6 - back * (depth - 0.2)
    lines = _clip(spec.get("lines", 1))
    base = np.array([0.0, 0.16, 0.34, 0.54, 0.76, 1.01])
    for g, v in enumerate(weights):
        ends = np.stack([np.repeat(places[g], len(places[g + 1]), axis=0), np.tile(places[g + 1], (len(places[g]), 1))], axis=1)
        flat = v.ravel()
        front, tail = wave - g, error - g
        for lo, hi in zip(base, base[1:], strict=False):
            pick = (np.abs(flat) >= lo) & (np.abs(flat) < hi)
            size = (lo + hi) / 2
            for sign, tone in ((flat >= 0, color), (flat < 0, spec.get("negative_color", "grey"))):
                chosen = ends[pick & sign]
                pen.line(chosen, tone, 1.6 + 6.5 * size, -0.15, lines * (0.14 + 0.72 * size))
        for at, tone, sense in ((front, color, 1), (tail, bad, -1)):
            if 0 < at < 1.3 if sense > 0 else -0.3 < at < 1:
                strong = ends[np.abs(flat) > 0.12]
                for reach, level in ((0.3, 0.3), (0.2, 0.45), (0.1, 0.75)):
                    a, b = sorted((np.clip(at, 0, 1), np.clip(at - sense * reach, 0, 1)))
                    if b - a > 0.003:
                        steps = strong[:, 0, None] + (strong[:, 1] - strong[:, 0])[:, None] * np.array([a, b])[None, :, None]
                        pen.line(steps, tone, 6, 0.35, level * lines)
    for i, (spots, act) in enumerate(zip(places, acts, strict=True)):
        shown = _ease(wave - i, -0.12, 0.2)
        hurt = max(0.0, 1 - abs(error - i) / 0.55) if 0 < back < 1 else 0.0
        for (x, y), a in zip(spots, act, strict=True):
            a = _clip(a) * shown
            pen.glow(x, y, 1.6 * r, color, 0.9 * max(a - 0.6, 0) / 0.4, rings=5)
            pen.fill([_circle(x, y, r)], color, -0.88 + 0.98 * a, edge=0.05 + 0.3 * a, width=4)
            if hurt > 0:
                pen.line([_circle(x, y, 1.22 * r)], bad, 6, 0.15, _ease(hurt), True)
        if spec.get("numbers"):
            for (x, y), a in zip(spots, act, strict=True):
                pen.text([(f"{a:.1f}", x, y)], 0.82 * r, "black" if a * shown > 0.5 else "text", 0, _clip(spec["numbers"]))
    w, h = float(spec.get("w", 1200)) / 2, float(spec.get("h", 700)) / 2
    return pen.done((spec["x"] - w - 0.65 * r, spec["y"] - h - 0.65 * r, spec["x"] + w + 0.65 * r, spec["y"] + h + 0.65 * r))


# ---------------------------------------------------------------- logic box


def _logic_out(spec: dict) -> float:
    """Output level of the box: the ``out`` field, or worked out from the inputs."""
    if "out" in spec:
        return _clip(spec["out"])
    a, b = _clip(spec.get("in1", 0)), _clip(spec.get("in2", 0))
    kind = spec.get("kind", "and")
    if kind == "and":
        return min(a, b)
    if kind == "or":
        return max(a, b)
    if kind == "three":
        return (a + b) / 2
    raise ValueError(f"logic_box: unknown kind {kind!r}")


def _logic_box_points(spec: dict) -> dict:
    """``in1``, ``in2``, ``out`` (wire ends), ``box``."""
    s = float(spec.get("w", 1000)) / 1000
    return _placed(spec, s, {"in1": (-500, -90), "in2": (-500, 90), "out": (500, 0), "box": (0, 0)})


def logic_box(spec: dict, kit: Kit) -> m.Mobject:
    """A plain closed box with two wires in and one out. Each wire carries a level, shown by its light and by a small meter.

    Fields:
        x, y: Centre of the box (px).
        w: Width from wire end to wire end (px), default 1000; the drawing is 0.44 w tall.
        in1, in2: Levels 0-1 of the upper and lower input, default 0.
        out: Level 0-1 of the output, default worked out by ``kind``.
        kind: ``and`` (default), ``or`` or ``three`` (low, medium, high: the mean of the inputs).
        meters: 0-1, the level meters on the wires, default 1.
        cut: 0-1, height of a dashed cut line on every meter, default none.
        color: The levels, default ``teal``.
        box_color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    s = float(spec.get("w", 1000)) / 1000
    pen = _Pen(kit, spec["x"], spec["y"], s)
    color, metal = spec.get("color", "teal"), spec.get("box_color", "grey_light")
    shown = _clip(spec.get("meters", 1))
    wires = [(_arr((-500, -90), (-150, -90)), _clip(spec.get("in1", 0)), -330), (_arr((-500, 90), (-150, 90)), _clip(spec.get("in2", 0)), -330),
             (_arr((150, 0), (500, 0)), _logic_out(spec), 330)]
    for path, level, _ in wires:
        pen.halo([path], color, 0.9 * level, 46, False)
        pen.line([path], "grey", 17, -0.1)
        pen.line([path], color, 10, -0.82 + 1.05 * level)
        pen.fill([_circle(*path[0 if path[0, 0] < 0 else 1], 14, n=28)], color, -0.82 + 1.05 * level, edge=0, width=4)
    # a box with a lid edge and a side, so that it reads as a solid thing
    pen.fill([_arr((-170, -170), (-140, -205), (200, -205), (200, 135), (170, 170), (-170, 170))], metal, -0.72, edge=-0.25, width=5)
    pen.fill([_box(-170, -170, 170, 170, 10)], metal, -0.78, -0.88, edge=0, width=5)
    pen.line([_arr((170, -170), (200, -205))], metal, 4, -0.25)
    screws = [(x, y) for x in (-142, 142) for y in (-142, 142)]
    pen.fill([_circle(x, y, 10, n=20) for x, y in screws], metal, -0.6, edge=-0.25, width=3)
    pen.line([_arr((x - 5, y - 5), (x + 5, y + 5)) for x, y in screws], metal, 2.5, -0.25)
    for path, _, _ in wires:
        x, y = path[1 if path[0, 0] < 0 else 0]
        pen.fill([_box(x - 12, y - 24, x + 12, y + 24, 5)], metal, -0.5, edge=0, width=4)
    for path, level, x in wires:
        y = path[0, 1]
        pen.fill([_box(x - 15, y - 50, x + 15, y + 50, 6)], "black", 0, edge=0, width=0, opacity=shown)
        if level > 0.01:
            pen.fill([_box(x - 13, y + 48 - 96 * level, x + 13, y + 48, 4)], color, 0.1, opacity=shown)
        pen.line([_box(x - 15, y - 50, x + 15, y + 50, 6)], metal, 4, -0.1, shown, True)
        if "cut" in spec:
            at = y + 48 - 96 * _clip(spec["cut"])
            pen.line([_arr((x - 34, at), (x - 20, at)), _arr((x - 7, at), (x + 7, at)), _arr((x + 20, at), (x + 34, at))], "white", 4, 0, shown)
    return pen.done((-518, -212, 518, 176))


def _logic_table_points(spec: dict) -> dict:
    """``rows``: centres of the body rows, and ``columns``: centres of the head cells."""
    rows = len(spec["rows"])
    w = float(spec.get("w", 520))
    h = float(spec.get("row_h", 0.15 * w))
    cols = len(spec["rows"][0])
    top = spec["y"] - h * (rows + 1) / 2
    return {"rows": [[spec["x"], top + h * (i + 1.5)] for i in range(rows)],
            "columns": [[spec["x"] - w / 2 + w / cols * (j + 0.5), top + h / 2] for j in range(cols)]}


def logic_table(spec: dict, kit: Kit) -> m.Mobject:
    """The behaviour of a ``logic_box`` as a small table, whose entries can be renamed in place.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 520.
        row_h: Row height (px), default 0.15 w.
        rows: Lists of short texts, the output last, e.g. ``[["LOW", "LOW", "LOW"], ...]``.
        rows2: The same table in other words; ``relabel`` turns the first into the second.
        relabel: 0-1, default 0.
        head: Column titles, default ``["in", "in", "out"]``.
        row: Index of the lit row, continuous, default none.
        shown: Rows shown so far, continuous, default all.
        color: The output column, default ``teal``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    rows, w = spec["rows"], float(spec.get("w", 520))
    h, cols = float(spec.get("row_h", 0.15 * w)), len(rows[0])
    pen = _Pen(kit, spec["x"], spec["y"], 1, w / 520)
    top, step, size = -h * (len(rows) + 1) / 2, w / cols, min(0.52 * h, w / cols * 0.26)
    color, turn = spec.get("color", "teal"), _clip(spec.get("relabel", 0))
    if "row" in spec:
        y = top + h * (1 + float(np.clip(spec["row"], 0, len(rows) - 1)))
        pen.fill([_box(-w / 2, y + 3, w / 2, y + h - 3, 8)], color, -0.55, opacity=0.75)
    xs = [-w / 2 + step * (j + 0.5) for j in range(cols)]
    pen.text([(t, x, top + h / 2) for t, x in zip(spec.get("head", ["in", "in", "out"]), xs, strict=True)], size, "grey_light")
    pen.line([_arr((-w / 2, top + h), (w / 2, top + h)), _arr((w / 2 - step, top + 0.1 * h), (w / 2 - step, -top))], "grey", 3)
    shown = float(spec.get("shown", len(rows)))
    for i in range(len(rows)):
        up, y = _ease(shown - i), top + h * (i + 1.5)
        for table, level in ((rows, 1 - _ease(turn, 0, 0.55)), (spec.get("rows2", rows), _ease(turn, 0.45, 1))):
            pen.text([(str(t), x, y) for t, x in zip(table[i][:-1], xs, strict=False)], size, "text", 0, up * level)
            pen.text([(str(table[i][-1]), xs[-1], y)], size, color, 0.2, up * level)
    return pen.done((-w / 2, top, w / 2, -top))


# ---------------------------------------------------------------- governor and engine

_PIVOT, _ARM, _LINK = -330.0, 330.0, 175.0
_VALVE = (500.0, 300.0)


def _lift(spec: dict) -> dict:
    """The governor's linkage at one lift, in drawing units."""
    lift = _clip(spec.get("lift", 0.3))
    theta = np.radians(20 + 48 * lift)
    collar = _PIVOT + 40 + 2 * _LINK * np.cos(theta)
    low, high = (_PIVOT + 40 + 2 * _LINK * np.cos(np.radians(a)) for a in (20, 68))
    mid = (low + high) / 2
    ratio = 160 / 200
    lever = mid - (collar - mid) * ratio
    reach = (low - high) / 2 * ratio
    swing = np.arcsin(np.clip((lever - mid) / 125, -1, 1))
    return {"theta": theta, "collar": collar, "mid": mid, "lever": lever, "swing": swing, "reach": reach,
            "open": _clip(spec.get("valve", 1 - lift))}


def _governor_points(spec: dict) -> dict:
    """``balls`` (left, right at phase 0), ``collar``, ``valve``, ``pulley``, ``steam_in``, ``steam_out``, ``top``."""
    s, g = float(spec.get("h", 900)) / 1000, _lift(spec)
    turn = np.cos(TAU * float(spec.get("phase", 0)))
    dx, dy = _ARM * np.sin(g["theta"]) * turn, _PIVOT + _ARM * np.cos(g["theta"])
    out = _placed(spec, s, {"collar": (0, g["collar"]), "valve": _VALVE, "pulley": (-250, 335), "steam_in": (720, 300),
                            "steam_out": (330, 300), "top": (0, -420), "b0": (-dx, dy), "b1": (dx, dy)})
    out["balls"] = [out.pop("b0"), out.pop("b1")]
    return out


def governor(spec: dict, kit: Kit) -> m.Mobject:
    """Watt's centrifugal governor: a spindle with two swinging balls, a collar, a lever, and the throttle valve in the steam pipe.

    The linkage is a true mechanism: as the balls rise the collar rises, the lever tips and the valve closes.

    Fields:
        x, y: Centre of the spindle (px).
        h: Height (px), default 900; the drawing reaches 0.38 h to the left and 0.74 h to the right.
        lift: 0-1, how far the balls have swung out and up, default 0.3.
        phase: Turns of the spindle, default 0; tween it with ``ease: linear``.
        valve: 0-1, how open the throttle is, default ``1 - lift``. Give it only to break the coupling.
        steam: Flow of the steam, default ``phase``; behind the valve it thins out as the valve closes.
        belt_to: ``[x, y, r]`` (px) of a pulley on the engine that drives the governor by a belt, default none.
        pipe_to: ``[x, y]`` (px) where the steam pipe ends, below the drawing, default a short stub.
        color: Balls and linkage, default ``blue``.
        metal: Spindle, pipe and frame, default ``grey_light``.
        steam_color: Default ``white``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    s, g = float(spec.get("h", 900)) / 1000, _lift(spec)
    pen = _Pen(kit, spec["x"], spec["y"], s)
    color, metal, phase = spec.get("color", "blue"), spec.get("metal", "grey_light"), float(spec.get("phase", 0))
    home = np.array([spec["x"], spec["y"]], dtype=float)
    vx, vy = _VALVE

    # steam pipe, cut open, with the butterfly valve in it
    end = (np.array(spec["pipe_to"], dtype=float) - home) / s if "pipe_to" in spec else None
    route = _arr((720, vy), (330, vy))
    if end is not None:
        route = np.vstack([[720, vy], [end[0] + 70, vy], _arc(end[0] + 70, vy + 70, 70, 70, -np.pi / 2, -np.pi, 12)[1:], end])
    pen.line([route], metal, 104, -0.1)
    pen.line([route], metal, 92, -0.88)
    share = _lengths(route)[-1]
    split = (720 - vx) / share
    flow, rng = float(spec.get("steam", phase)), np.random.default_rng(5)
    spots = (np.arange(34) / 34 + 0.35 * flow + rng.uniform(0, 0.02, 34)) % 1.0
    places = _at(route, spots) + rng.uniform(-28, 28, (34, 1)) * _normals(_at(route, np.linspace(0, 1, 200)))[(spots * 199).astype(int)]
    ahead = spots < split
    fog = spec.get("steam_color", "white")
    pen.fill([_circle(*p, 8, n=12) for p in places[ahead]], fog, -0.1, opacity=0.75)
    pen.fill([_circle(*p, 8, n=12) for p in places[~ahead]], fog, -0.1, opacity=0.75 * g["open"])
    disc = np.radians(80) * (1 - g["open"])
    d = np.array([np.cos(disc), -np.sin(disc)]) * 43
    pen.rod([_arr((vx - d[0], vy - d[1]), (vx + d[0], vy + d[1]))], color, 15, 0, 0.45)

    # stand, horizontal shaft with its pulley, and the bevel gears that turn the spindle
    pen.fill([_arr((-150, 430), (-105, 395), (105, 395), (150, 430))], metal, -0.6, edge=0)
    pen.rod([_arr((-250, 335), (-28, 335))], metal, 20)
    if "belt_to" in spec:
        far = np.array(spec["belt_to"], dtype=float)
        a, ra, b, rb = _arr((-250, 335))[0], 62.0, (far[:2] - home) / s, far[2] / s
        gap = b - a
        lean, open_ = np.arctan2(gap[1], gap[0]), np.arccos(np.clip((ra - rb) / np.hypot(*gap), -1, 1))
        for sign in (-1, 1):
            u = np.array([np.cos(lean + sign * open_), np.sin(lean + sign * open_)])
            pen.line([np.stack([a + ra * u, b + rb * u])], "grey", 9)
    pen.fill([_circle(-250, 335, 62)], metal, -0.62, edge=0, width=5)
    pen.line([_circle(-250, 335, 46)], metal, 3, -0.35, closed=True)
    spokes = TAU * phase + np.arange(4) * np.pi / 2
    pen.line([_arr((-250, 335), (-250 + 44 * np.cos(q), 335 + 44 * np.sin(q))) for q in spokes], metal, 6, -0.15)
    pen.fill([_circle(-250, 335, 11, n=20)], metal, 0)
    pen.fill([_arr((-62, 292), (-30, 316), (-30, 354), (-62, 378))], metal, -0.45, edge=0)
    teeth = (np.arange(7) / 7 + phase * 2) % 1
    pen.line([_arr((-58, 296 + 78 * t), (-34, 318 + 34 * t)) for t in teeth], metal, 3, -0.1)
    pen.rod([_arr((0, 395), (0, _PIVOT - 30))], metal, 24)
    pen.fill([_arr((-46, 276), (46, 276), (24, 308), (-24, 308))], metal, -0.45, edge=0)
    pen.line([_arr((-42 + 84 * t, 280), (-22 + 44 * t, 304)) for t in teeth], metal, 3, -0.1)
    # a post carries the lever
    fx = 230.0
    pen.rod([_curve([(105, 412), (210, 380), (fx, 250), (fx, g["mid"])])], metal, 20)

    # lever, fork on the collar, and the rod down to the valve arm
    left, right = np.array([14.0, g["collar"]]), np.array([390.0, g["lever"]])
    arm = np.array([vx - 125 * np.cos(g["swing"]), vy + 125 * np.sin(g["swing"])])
    pen.rod([_arr(right, arm)], color, 13)
    pen.rod([_arr((vx, vy), arm)], color, 20)
    pen.rod([_arr(left, right)], color, 19)
    pen.fill([_circle(*p, r, n=24) for p, r in ((right, 13), (arm, 13), ((vx, vy), 16), ((fx, g["mid"]), 16))], color, -0.6,
             edge=0.3, width=4)

    # arms, links and balls turn about the spindle; the far one is drawn first
    turn, depth = np.cos(TAU * phase), np.sin(TAU * phase)
    c, z = g["collar"], np.sin(g["theta"])
    parts = []
    for side in (1, -1):
        tilt = 0.13 * side * depth
        root = np.array([side * 20 * turn, _PIVOT + 20 * tilt])
        tip = np.array([side * _ARM * z * turn, _PIVOT + _ARM * np.cos(g["theta"]) + _ARM * z * tilt])
        knee = np.array([side * _LINK * z * turn, _PIVOT + _LINK * np.cos(g["theta"]) + _LINK * z * tilt])
        parts.append((side * depth, root, knee, tip, np.array([side * 26 * turn, c - 30])))
    ring = _circle(0, _PIVOT + _ARM * np.cos(g["theta"]), _ARM * z, 0.13 * _ARM * z, 72)
    pen.line([ring], color, 2.5, -0.5, 0.8, True)
    parts.sort(key=lambda p: p[0])

    def swing(part: tuple) -> None:
        """Draw one arm with its link and ball."""
        near, root, knee, tip, foot = part
        shade = 0.12 * near
        pen.rod([_arr(knee, foot)], color, 13, -0.4 + shade, 0.05 + shade)
        pen.rod([_arr(root, tip)], color, 18, -0.4 + shade, 0.05 + shade)
        pen.ball(*tip, 60 * (1 + 0.07 * near), color, -0.45 + shade, 0.15 + shade, 5)
        pen.fill([_circle(*knee, 10, n=20)], color, 0.3)

    swing(parts[0])
    pen.rod([_arr((0, c + 60), (0, _PIVOT))], metal, 24)
    pen.fill([_box(-34, c - 42, 34, c - 16, 6), _box(-34, c + 16, 34, c + 42, 6)], color, -0.4, edge=0.15)
    pen.fill([_box(-22, c - 18, 22, c + 18)], color, -0.65, edge=0.15)
    pen.fill([_box(-40, _PIVOT - 22, 40, _PIVOT + 18, 8)], metal, -0.45, edge=0.1)
    pen.fill([_circle(0, _PIVOT - 52, 20, n=28)], metal, -0.45, edge=0.1)
    swing(parts[1])
    frame = [-382.0, -412.0, 726.0, 436.0]
    if end is not None:
        frame[3] = max(frame[3], end[1])
    return pen.done(tuple(frame))


def _flywheel_engine_points(spec: dict) -> dict:
    """``hub``, ``pulley`` (``[x, y, r]``, for ``belt_to``), ``steam_in`` (for ``pipe_to``), ``piston``, ``rim``."""
    s = float(spec.get("w", 1000)) / 1000
    out = _placed(spec, s, {"hub": (-230, 0), "steam_in": (400, -112), "piston": (400, 0), "rim": (-230, -250)})
    out["pulley"] = [*out["hub"], 92 * s]
    return out


def flywheel_engine(spec: dict, kit: Kit) -> m.Mobject:
    """A steam engine: a piston drives a crank and a heavy flywheel.

    Fields:
        x, y: Height of the shaft, middle of the drawing (px).
        w: Width (px), default 1000; the drawing is 0.62 w tall.
        phase: Turns of the wheel, default 0; tween it with ``ease: linear``.
        load: 0-1, a brake block is pressed on the rim, default 0.
        color: Wheel and moving parts, default ``blue``.
        metal: Frame and cylinder, default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 1000)) / 1000)
    color, metal = spec.get("color", "blue"), spec.get("metal", "grey_light")
    angle, hx = TAU * float(spec.get("phase", 0)), -230.0
    pin = np.array([hx + 78 * np.cos(angle), 78 * np.sin(angle)])
    cross = pin[0] + np.sqrt(330**2 - pin[1] ** 2)
    head = cross + 315
    # bed and bearing
    pen.fill([_arr((-60, 88), (560, 88), (580, 300), (-60, 300))], metal, -0.72, -0.85, edge=-0.1, width=5)
    pen.line([_arr((-60, 130), (565, 130))], metal, 3, -0.4)
    pen.line([_arr((-520, 300), (590, 300))], metal, 6, -0.1)
    # cylinder, cut open
    pen.fill([_box(268, -74, 540, 74, 8)], metal, -0.5, edge=0, width=5)
    pen.fill([_box(284, -54, 524, 54)], "black", 0.05)
    pen.fill([_box(head + 16, -54, 524, 54)], "white", -0.45, opacity=0.55)
    pen.fill([_box(372, -112, 428, -72)], metal, -0.6, edge=0)
    pen.rod([_arr((cross, 0), (head, 0))], metal, 15)
    pen.fill([_box(head - 18, -53, head + 18, 53, 4)], color, -0.35, edge=0.2)
    pen.line([_arr((head, -44), (head, 44))], color, 3, 0.1)
    pen.fill([_box(258, -26, 284, 26, 4)], metal, -0.4, edge=0)
    pen.line([_arr((20, 34), (258, 34))], metal, 7, -0.2)
    pen.fill([_box(cross - 30, -26, cross + 30, 30, 5)], color, -0.5, edge=0.1)
    # flywheel
    r = 250.0
    pen.fill([_circle(hx, 0, r, n=96), _circle(hx, 0, r - 44, n=96)[::-1]], color, -0.5, -0.68, edge=0.05, width=5)
    pen.line([_circle(hx, 0, r - 14, n=96)], color, 3, -0.3, closed=True)
    spokes = [_turn(_arr((36, -15), (r - 42, -9), (r - 42, 9), (36, 15)), angle + k * TAU / 6) + (hx, 0) for k in range(6)]
    pen.fill(spokes, color, -0.58, edge=-0.05, width=4)
    pen.fill([_circle(hx, 0, 92, n=56)], metal, -0.62, edge=-0.1, width=4)
    pen.line([_circle(hx, 0, 80, n=48)], metal, 2.5, -0.4, closed=True)
    pen.fill([_circle(hx, 0, 30, n=32)], metal, -0.4, edge=0.1)
    # crank and connecting rod
    pen.rod([_arr((hx, 0), pin)], metal, 34, -0.45, 0.1)
    pen.rod([_arr(pin, (cross, 0))], color, 22, -0.3, 0.25)
    pen.fill([_circle(*pin, 17, n=28), _circle(cross, 2, 13, n=24)], color, -0.6, edge=0.4)
    load = _clip(spec.get("load", 0))
    if "load" in spec:
        gap = 46 * (1 - load)
        face = _arc(hx - gap, 0, r + 4, r + 4, np.pi * 0.89, np.pi * 1.11, 12)
        block = np.vstack([face, [[hx - gap - r - 42, face[-1, 1]], [hx - gap - r - 42, face[0, 1]]]])
        pen.rod([_arr((hx - r - 60 - gap, 0), (hx - r - 60 - gap, 296))], metal, 20)
        pen.glow(hx - r, 0, 90, "white", 0.35 * load)
        pen.fill([block], metal, -0.45, edge=0.1, width=5)
    return pen.done((-545 if "load" not in spec else -610, -258, 590, 306))


def _engine_layout(spec: dict) -> tuple[dict, dict]:
    """The two coupled machines behind ``governed_engine``."""
    s = float(spec.get("w", 1300)) / 1300
    look = {k: spec[k] for k in ("color", "metal") if k in spec}
    turn = float(spec.get("phase", 0))
    wheel = {"x": spec["x"] - 40 * s, "y": spec["y"] + 195 * s, "w": 1130 * s, "phase": turn, **look}
    if "load" in spec:
        wheel["load"] = spec["load"]
    at = _flywheel_engine_points(wheel)
    top = {"x": spec["x"] + 220 * s, "y": spec["y"] - 215 * s, "h": 640 * s, "lift": spec.get("lift", 0.3), "phase": 1.5 * turn,
           "steam": 2 * turn, "belt_to": at["pulley"], "pipe_to": at["steam_in"], **look}
    if "valve" in spec:
        top["valve"] = spec["valve"]
    return wheel, top


def _governed_engine_points(spec: dict) -> dict:
    """The points of the ``governor`` and the ``flywheel_engine`` together."""
    wheel, top = _engine_layout(spec)
    return {**_flywheel_engine_points(wheel), **_governor_points(top)}


def governed_engine(spec: dict, kit: Kit) -> m.Mobject:
    """The governor coupled to its engine: wheel, belt, balls, lever, valve and steam pipe in one closed loop.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 1300; the drawing is 0.77 w tall.
        phase: Turns of the flywheel, default 0; the governor turns 1.5 times as fast.
        lift: 0-1, how far the balls are out, default 0.3; the valve follows.
        valve: 0-1, only to break the coupling, default ``1 - lift``.
        load: 0-1, a brake on the wheel, default none.
        color, metal: As in ``governor``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the two machines.
    """
    wheel, top = _engine_layout(spec)
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 1300)) / 1300)
    legs = [_arr((220 + 84 * k, 55), (220 + 104 * k, 300)) for k in (-1, 1)]
    pen.rod(legs, spec.get("metal", "grey_light"), 15, -0.6, -0.3)
    return m.VGroup(pen.done((-660, -480, 690, 535)), flywheel_engine(wheel, kit), governor(top, kit))


# ---------------------------------------------------------------- mill


def _mill_size(spec: dict) -> float:
    """Drawing scale of the mill: grows evenly (in ratio) from ``w0`` to ``w``."""
    w, w0 = float(spec.get("w", 1560)), float(spec.get("w0", 150))
    return w0 * (w / w0) ** _clip(spec.get("scale", 1)) / 1600


def _mill_points(spec: dict) -> dict:
    """``door`` (foot of the doorway), ``inside`` (floor, middle), ``wheel`` (hub), ``top``."""
    return _placed(spec, _mill_size(spec), {"door": (-660, 0), "inside": (60, 0), "wheel": (-215, -400), "top": (0, -900)})


def mill(spec: dict, kit: Kit) -> m.Mobject:
    """Leibniz's mill: a machine cut open, all wheels, levers and pistons, that grows from the size of a head to a building.

    Fields:
        x, y: Middle of the floor (px).
        w: Full width (px), default 1560; the drawing is 0.57 w tall.
        w0: Width at ``scale`` 0, default 150.
        scale: 0-1, from head size to building size, default 1.
        phase: Turns of the great wheel, default 0; 1 is a full cycle and looks like 0.
        case: 0-1, the walls and the doorway, default 1.
        color: The works, default ``blue``.
        case_color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    s = _mill_size(spec)
    pen = _Pen(kit, spec["x"], spec["y"], s)
    color, wall, a = spec.get("color", "blue"), spec.get("case_color", "grey_light"), TAU * float(spec.get("phase", 0))
    fine = _ease(s, 0.12, 0.4)
    # walls: a gabled hall with an arched doorway on the left
    pen.level = _clip(spec.get("case", 1))
    shell = _arr((-780, 0), (-780, -640), (0, -900), (780, -640), (780, 0))
    pen.fill([shell], wall, -0.86, -0.94, edge=0, width=9)
    pen.line([_arr((-744, 0), (-744, -614), (0, -862), (744, -614), (744, 0))], wall, 4, -0.5)
    pen.line([_arr((-744, -614), (744, -614)), _arr((-372, -738), (-372, -614)), _arr((372, -738), (372, -614)), _arr((0, -862), (0, -614))], wall, 12, -0.68)
    door = np.vstack([_arr((-735, 0), (-735, -190)), _arc(-660, -190, 75, 75, np.pi, TAU, 18), _arr((-585, 0))])
    pen.fill([door], wall, 0.2, -0.45, opacity=0.9)
    pen.line([door], wall, 8, 0)
    pen.level = 1.0

    def wheel(x: float, y: float, r: float, teeth: int, angle: float, shade: float, arms: int) -> None:
        """One spoked gear."""
        pen.fill([_gear(x, y, r, teeth, angle, 26), _circle(x, y, 0.76 * r, n=56)[::-1]], color, shade - 0.06, shade - 0.2,
                 edge=shade + 0.62, width=4.5)
        bars = [_turn(_arr((0.1 * r, -0.075 * r), (0.8 * r, -0.05 * r), (0.8 * r, 0.05 * r), (0.1 * r, 0.075 * r)), angle + k * TAU / arms) + (x, y)
                for k in range(arms)]
        pen.fill(bars, color, shade - 0.12, edge=shade + 0.5, width=3.5)
        pen.fill([_circle(x, y, 0.2 * r, n=30)], color, shade, edge=shade + 0.62, width=4)
        pen.fill([_circle(x, y, 0.07 * r, n=18)], color, 0.35)

    # back: a slow train of wheels in the shade, and stampers lifted by cams
    b0 = -a / 2
    if fine > 0:
        pen.level = fine
        wheel(300, -330, 215, 40, b0, -0.74, 8)
        wheel(300 + 322.5 * np.cos(-0.62), -330 + 322.5 * np.sin(-0.62), 107.5, 20, _meshed(b0, 40, -0.62, 20), -0.72, 5)
        wheel(300 + 268.75 * np.cos(0.33), -330 + 268.75 * np.sin(0.33), 53.75, 10, _meshed(b0, 40, 0.33, 10), -0.7, 4)
        pen.level = 1.0
    for k, x in enumerate((-545, -503, -461)):
        up = 62 * max(np.sin(3 * a + k * TAU / 3), 0) ** 0.8
        pen.rod([_arr((x, -300 - up), (x, -80 - up))], color, 13, -0.5, -0.1)
        pen.fill([_box(x - 17, -92 - up, x + 17, -34 - up, 4)], color, -0.5, edge=0.05)
        pen.fill([_box(x - 18, -22, x + 18, 0, 3)], wall, -0.6, edge=-0.2)
    pen.fill([_box(-570, -262, -436, -240, 4), _box(-570, -172, -436, -150, 4)], wall, -0.62, edge=-0.2)
    # beam engine: great wheel, crank, rod, rocking beam, piston
    hub = np.array([-215.0, -400.0])
    crank = hub + 95 * np.array([np.cos(a), np.sin(a)])
    pivot, arm = np.array([140.0, -600.0]), 330.0
    lean = 0.0
    for _ in range(8):  # the connecting rod is rigid, so the crank decides how the beam lies
        side = pivot[0] - arm * np.cos(lean) - crank[0]
        lean = np.arcsin(np.clip((pivot[1] - crank[1] + np.sqrt(215**2 - side**2)) / arm, -0.9, 0.9))
    near, far = pivot - arm * np.array([np.cos(lean), np.sin(lean)]), pivot + arm * np.array([np.cos(lean), np.sin(lean)])
    pen.fill([_arr((95, 0), (122, -600), (158, -600), (185, 0))], color, -0.78, edge=-0.35, width=4)
    pen.line([_arr((104, -200), (176, -200)), _arr((113, -400), (167, -400))], color, 5, -0.4)
    g1 = (36, 185.0)
    t2 = _meshed(a, 36, np.radians(62), 18)
    c2 = hub + (185 + 92.5) * np.array([np.cos(np.radians(62)), np.sin(np.radians(62))])
    t3 = _meshed(a, 36, np.radians(140), 12)
    c3 = hub + (185 + 61.7) * np.array([np.cos(np.radians(140)), np.sin(np.radians(140))])
    c4 = c2 + (92.5 + 61.7) * np.array([np.cos(np.radians(15)), np.sin(np.radians(15))])
    t4 = _meshed(t2, 18, np.radians(15), 12)
    wheel(*c3, 61.7, 12, t3, -0.5, 4)
    wheel(*c4, 61.7, 12, t4, -0.5, 4)
    wheel(*c2, 92.5, 18, t2, -0.45, 5)
    wheel(*hub, g1[1], g1[0], a, -0.4, 6)
    # piston in an open cylinder on the right
    top = -385.0
    head = far[1] + 370
    pen.fill([_arr((400, 0), (400, top), (425, top), (425, -22), (515, -22), (515, top), (540, top), (540, 0))], wall, -0.62, edge=-0.05, width=5)
    pen.fill([_box(427, min(head + 22, -24), 513, -24)], "white", -0.5, opacity=0.35)
    pen.rod([_arr(far, (470, head))], color, 15)
    pen.fill([_box(428, head - 22, 512, head + 22, 5)], color, -0.3, edge=0.3)
    # a second, small piston worked by the last gear
    pin = c4 + 38 * np.array([np.cos(t4), np.sin(t4)])
    slide = pin[0] + np.sqrt(150**2 - (pin[1] + 60) ** 2)
    pen.rod([_arr(pin, (slide, -60)), _arr((slide, -60), (slide + 90, -60))], color, 12)
    pen.fill([_box(262, -92, 386, -28, 6)], wall, -0.62, edge=-0.05)
    pen.fill([_circle(slide, -60, 9, n=18)], color, 0.2)
    # beam and connecting rod in front
    pen.rod([_arr(crank, near)], color, 17, -0.25, 0.3)
    girder = _turn(_arr((-arm - 22, -14), (0, -42), (arm + 22, -14), (arm + 22, 14), (0, 42), (-arm - 22, 14)), lean) + pivot
    pen.fill([girder], color, -0.45, edge=0.25, width=5)
    pen.line([_turn(_arr((-arm + 30, 0), (arm - 30, 0)), lean) + pivot], color, 4, -0.1)
    pen.fill([_circle(*p, r, n=26) for p, r in ((crank, 17), (near, 14), (far, 14), (pivot, 24))], color, -0.55, edge=0.45)
    pen.line([_arr((-800, 0), (800, 0))], wall, 10, -0.1)
    return pen.done((-800, -906, 800, 8))


# ---------------------------------------------------------------- Mary's room

_DOOR = (300.0, -205.0, 470.0, 190.0)


def _mary_room_points(spec: dict) -> dict:
    """``stand`` (floor, middle), ``door`` (foot of the doorway), ``outside`` (in the doorway), ``monitor``, ``desk``, ``lamp``."""
    s = float(spec.get("w", 1500)) / 1600
    return _placed(spec, s, {"stand": (150, 330), "door": (385, 190), "outside": (385, 20), "monitor": (-330, -12), "desk": (-330, 95),
                             "lamp": (-40, -300)})


def _clipped(poly: np.ndarray, x0: float, y0: float, x1: float, y1: float) -> np.ndarray:
    """A polygon pressed into a rectangle: enough for hills and skies seen through a door."""
    return np.stack([np.clip(poly[:, 0], x0, x1), np.clip(poly[:, 1], y0, y1)], axis=1)


def mary_room(spec: dict, kit: Kit) -> m.Mobject:
    """Mary's black, white and grey room: desk, monitor, books, and a door that opens on a world in colour.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 1500; the drawing is 0.56 w tall.
        open: 0-1, the door swings outwards and light falls in, default 0.
        screen: 0-1, brightness of the monitor, default 1.
        sky, hill, sun: Colours outside, default ``blue``, ``green``, ``yellow``.
        flower: The colour of the flowers outside, default ``red``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 1500)) / 1600)
    g, opened = "white", _clip(spec.get("open", 0))
    x0, y0, x1, y1 = -520.0, -300.0, 520.0, 190.0
    # walls, ceiling, floor
    pen.fill([_arr((-800, -450), (800, -450), (x1, y0), (x0, y0))], g, -0.91)
    pen.fill([_arr((-800, 450), (800, 450), (x1, y1), (x0, y1))], g, -0.72, -0.85)
    pen.fill([_arr((-800, -450), (x0, y0), (x0, y1), (-800, 450))], g, -0.86)
    pen.fill([_arr((800, -450), (x1, y0), (x1, y1), (800, 450))], g, -0.86)
    pen.fill([_box(x0, y0, x1, y1)], g, -0.78, -0.82)
    boards = [_arr((x0 + (x1 - x0) * q, y1), (-800 + 1600 * q, 450)) for q in np.linspace(0, 1, 9)[1:-1]]
    pen.line(boards, g, 2.5, -0.78)
    pen.line([_arr((-800, -450), (x0, y0)), _arr((800, -450), (x1, y0)), _arr((-800, 450), (x0, y1)), _arr((800, 450), (x1, y1))], g, 3.5, -0.45)
    pen.line([_box(x0, y0, x1, y1)], g, 3.5, -0.45, closed=True)
    pen.line([_arr((x0, y1 - 20), (300 - 14, y1 - 20)), _arr((470 + 14, y1 - 20), (x1, y1 - 20))], g, 2.5, -0.6)

    # the world outside, and its light on the floor
    a, b, c, d = _DOOR
    if opened > 0:
        light = _ease(opened)
        pen.fill([_arr((a, d), (c, d), (c + 60, d + 235), (a - 250, d + 235))], g, -0.42, -0.82, opacity=light)
        sky, hill = spec.get("sky", "blue"), spec.get("hill", "green")
        pen.fill([_box(a, b, c, d)], sky, -0.1, 0.55)
        pen.glow(c - 50, b + 58, 48, "white", 1.0, rings=5)
        pen.fill([_circle(c - 48, b + 58, 24)], spec.get("sun", "yellow"), 0.15)
        cloud = [_circle(a + 48 + dx, b + 96 + dy, q, 0.7 * q, n=20) for dx, dy, q in ((0, 0, 20), (24, -8, 24), (48, 2, 17))]
        pen.fill(cloud, "white", 0, opacity=0.9)
        far = np.vstack([_curve([(a, 40), (a + 60, 5), (a + 120, 28), (c, 0)], n=8), [[c, d], [a, d]]])
        near = np.vstack([_curve([(a, 95), (a + 70, 70), (c, 90)], n=8), [[c, d], [a, d]]])
        pen.fill([_clipped(far, a, b, c, d)], hill, -0.3)
        pen.fill([_clipped(near, a, b, c, d)], hill, 0.05, -0.3)
        path = _arr((a + 66, d), (a + 92, 118), (a + 78, 82), (a + 90, 82), (a + 108, 118), (a + 108, d))
        pen.fill([path], "gold", 0.35)
        spots = [(a + 22, 128, 9), (a + 44, 158, 11), (c - 34, 126, 8), (c - 20, 160, 12), (c - 46, 150, 9), (a + 16, 172, 11)]
        pen.line([_arr((x, y), (x, y + 2 * q)) for x, y, q in spots], hill, 3, -0.45)
        pen.fill([_circle(x, y, q, n=18) for x, y, q in spots], spec.get("flower", "red"), 0)
    else:
        pen.fill([_box(a, b, c, d)], g, -0.95)
    turn = np.radians(100) * _ease(opened)
    # the leaf hinges on the right and swings away, so its free edge gets shorter
    wide, away = 170 * np.cos(turn), np.sin(turn)
    free, small = c - wide, 1 - 0.16 * away
    mid = (b + d) / 2 - 20
    top, low = mid + (b - mid) * small, mid + (d - mid) * small
    leaf = _arr((c, b), (free, top), (free, low), (c, d))

    def on(u: float, v: float) -> tuple[float, float]:
        """A place on the leaf: ``u`` from the hinge, ``v`` from the top."""
        return c + (free - c) * u, (b + (top - b) * u) * (1 - v) + (d + (low - d) * u) * v

    if turn < np.radians(97):
        pen.fill([leaf], g, -0.55 - 0.15 * away, edge=0.0 - 0.2 * away, width=4)
        for v0, v1 in ((0.08, 0.46), (0.54, 0.92)):
            pen.line([_arr(on(0.16, v0), on(0.84, v0), on(0.84, v1), on(0.16, v1))], g, 3, -0.35, closed=True)
        if wide > 25:
            pen.fill([_circle(*on(0.92, 0.52), 8 * max(np.cos(turn), 0.3), 8, n=20)], g, -0.05)
    pen.line([_arr((a - 7, d), (a - 7, b - 7), (c + 7, b - 7), (c + 7, d))], g, 11, -0.35)

    # lamp
    pen.line([_arr((-40, -372), (-40, -322))], g, 4, -0.4)
    for k in np.linspace(1, 0.4, 6):
        pen.fill([_arr((-68, -283), (-12, -283), (-40 + 330 * k, 190), (-40 - 330 * k, 190))], "white", 0, opacity=0.012)
    pen.glow(-40, -282, 90, "white", 0.7, rings=8)
    pen.fill([_arr((-56, -322), (-24, -322), (4, -284), (-84, -284))], g, -0.45, edge=0, width=4)
    pen.fill([_box(-70, -284, -10, -278)], g, 0)

    # bookshelf on the wall
    rng = np.random.default_rng(4)
    for shelf, start in ((-150.0, -478.0), (-228.0, -478.0)):
        x, books = start, []
        while x < -205:
            wide_, tall = rng.uniform(13, 25), rng.uniform(40, 60)
            books.append((x, tall, wide_, rng.uniform(-0.65, -0.1)))
            x += wide_ + (18 if rng.random() < 0.08 else 1)
        for shade in (-0.6, -0.42, -0.2):
            pen.fill([_box(x, shelf - tall, x + q, shelf, 2) for x, tall, q, v in books if abs(v - shade) <= 0.13 or (shade == -0.6 and v < -0.55)],
                     g, shade, edge=-0.85, width=2.5)
        pen.fill([_box(start - 10, shelf, -185, shelf + 9)], g, -0.4, edge=-0.15, width=2.5)

    # desk with monitor, keyboard, books
    pen.fill([_box(-548, 104, -532, 300), _box(-148, 104, -132, 300)], g, -0.6, edge=-0.25, width=3)
    pen.fill([_box(-540, 118, -400, 268, 3)], g, -0.68, edge=-0.3, width=3)
    pen.line([_arr((-540, 168), (-400, 168)), _arr((-540, 218), (-400, 218))], g, 3, -0.3)
    pen.fill([_circle(-470, y, 5, n=14) for y in (143, 193, 243)], g, -0.1)
    pen.fill([_arr((-510, 66), (-160, 66), (-118, 104), (-562, 104))], g, -0.5, edge=-0.05, width=4)
    pen.fill([_box(-562, 104, -118, 118)], g, -0.62, edge=-0.05, width=4)
    bright = _clip(spec.get("screen", 1))
    pen.fill([_arr((-372, 48), (-288, 48), (-272, 82), (-388, 82))], g, -0.6, edge=-0.15)
    pen.glow(-330, -28, 170, "white", 0.55 * bright, 130, rings=8)
    pen.fill([_box(-430, -106, -230, 52, 14)], g, -0.6, edge=0, width=5)
    pen.fill([_box(-414, -91, -246, 30, 10)], "white", -0.92 + 0.72 * bright, -0.92 + 0.5 * bright, edge=-0.75, width=3)
    if bright > 0.02:
        q = np.linspace(-1, 1, 40)
        for centre, tone in ((-0.45, -0.85), (0.05, -0.6), (0.4, -0.75)):
            pen.line([np.stack([-330 + 76 * q, 18 - 88 * np.exp(-((q - centre) / 0.24) ** 2)], axis=1)], g, 4, tone, bright)
    pen.fill([_circle(-246, 41, 3.5, n=12)], g, 0)
    pen.fill([_arr((-392, 86), (-268, 86), (-258, 100), (-402, 100))], g, -0.35, edge=0, width=3)
    for i, (dx, q, shade) in enumerate(((0, 88, -0.35), (7, 74, -0.55), (-3, 80, -0.15), (9, 62, -0.45))):
        y = 90 - 17 * i
        pen.fill([_box(-222 + dx, y - 16, -222 + dx + q, y, 3)], g, shade, edge=-0.85, width=2.5)
    # chair
    pen.rod([_arr((-352, 262), (-368, 372)), _arr((-252, 262), (-236, 372)), _arr((-336, 250), (-336, 338)), _arr((-268, 250), (-268, 338))], g, 11, -0.55, -0.15)
    pen.fill([_box(-370, 238, -234, 264, 10)], g, -0.5, edge=0, width=4)
    pen.rod([_arr((-352, 240), (-352, 150)), _arr((-252, 240), (-252, 150))], g, 11, -0.55, -0.15)
    pen.fill([_box(-364, 128, -240, 186, 14)], g, -0.55, edge=0, width=4)
    pen.line([_box(-800, -450, 800, 450)], g, 5, -0.2, closed=True)
    return pen.done((-803, -453, 803, 453))


# ---------------------------------------------------------------- Blockhead's answers


def _answer_rows(spec: dict) -> list[np.ndarray]:
    """Centres of the cards, row by row: line, reply, line, reply, ...; the first row is the root."""
    fan = [int(b) for b in spec.get("branches", [3, 3, 3])]
    w, h = float(spec.get("w", 1700)), float(spec.get("h", 900))
    count, rows = 1, []
    ys = np.linspace(-h / 2, h / 2, 2 * len(fan) + 2)
    rows.append(_arr((0, ys[0] + 0.5 * (ys[1] - ys[0]))))
    for i, b in enumerate(fan):
        count *= b
        xs = w * ((np.arange(count) + 0.5) / count - 0.5)
        rows.append(np.stack([xs, np.full(count, ys[2 * i + 1] + 0.42 * (ys[1] - ys[0]))], axis=1))
        rows.append(np.stack([xs, np.full(count, ys[2 * i + 2] + 0.26 * (ys[1] - ys[0]))], axis=1))
    return rows


def _answer_route(spec: dict) -> list[int]:
    """Index of the lit card in each level."""
    index, out = 0, []
    for b, k in zip(spec.get("branches", [3, 3, 3]), spec.get("path") or [], strict=False):
        index = index * int(b) + int(k)
        out.append(index)
    return out


def _answer_tree_points(spec: dict) -> dict:
    """``root``, and ``lines`` and ``replies``: the centres, level by level."""
    rows = [(r + (spec["x"], spec["y"])).tolist() for r in _answer_rows(spec)]
    return {"root": rows[0][0], "lines": rows[1::2], "replies": rows[2::2]}


def answer_tree(spec: dict, kit: Kit) -> m.Mobject:
    """Blockhead's tree: everything the examiner might say, and under each line the one reply stored for it.

    Grey cards are the examiner's lines, green cards the stored replies.

    Fields:
        x, y: Centre (px).
        w, h: Size (px), default 1700 by 900.
        branches: How many lines the examiner might say at each level, default ``[3, 3, 3]``; at most about 60 in all.
        grow: Levels grown so far, continuous, default all.
        path: Which branch is taken at each level (0 is the left one), default none.
        walk: Levels of ``path`` lit so far, continuous, default all.
        rest: 0-1, opacity of everything off the path, default 1.
        stubs: 0-1, short lines below the last level that say it goes on, default 1.
        color: Replies and the lit path, default ``green``.
        line_color: The examiner's lines, default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    rows, fan = _answer_rows(spec), [int(b) for b in spec.get("branches", [3, 3, 3])]
    w, h, depth = float(spec.get("w", 1700)), float(spec.get("h", 900)), len(fan)
    pen = _Pen(kit, spec["x"], spec["y"], 1, min(w / 1700, h / 900))
    grow, route = float(spec.get("grow", depth)), _answer_route(spec)
    walk = float(spec.get("walk", len(route)))
    ask, answer = spec.get("line_color", "grey_light"), spec.get("color", "green")
    rest, unit = _clip(spec.get("rest", 1)), h / (2 * depth + 2)

    def size(level: int) -> tuple[float, float]:
        """Half width and height of the cards on a level."""
        half = min(0.4 * w / len(rows[2 * level + 1]), 0.95 * unit, 92)
        return half, min(0.56 * half, 0.3 * unit)

    def cards(places: np.ndarray, half: float, tall: float, color: str, lit: bool, tail: int, up: float) -> None:
        """Speech cards with scribbled lines on them."""
        if not len(places) or half * up < 5:
            return
        half, tall = half * up, tall * up
        boxes = _copies(_box(-half, -tall, half, tall, 0.45 * tall)[::1 if len(places) < 10 else 2], places)
        tails = [_arr((x + tail * 0.62 * half, y + 0.9 * tall), (x + tail * 0.3 * half, y + 0.9 * tall), (x + tail * 0.72 * half, y + 1.5 * tall))
                 for x, y in places] if tall > 7 else []
        if lit:
            pen.halo(boxes, color, 1.0, 40)
        width = 4 if half > 24 else 2.5
        pen.fill(tails, color, 0.1 if lit else -0.15)
        pen.fill(boxes, color, -0.25 if lit else -0.72, edge=0.25 if lit else -0.1, width=width)
        if tall > 8:
            ink = [_copies(_arr((-0.68 * half, dy * tall), (e * half, dy * tall)), places) for dy, e in ((-0.36, 0.66), (0.3, 0.25))]
            pen.line(np.concatenate(ink), color, min(0.17 * tall, 6), 0.7 if lit else -0.2)

    def links(a: np.ndarray, b: np.ndarray, gap_a: float, gap_b: float, share: float) -> np.ndarray:
        """Curves from cards down to the cards below."""
        if share < 0.02:
            return np.zeros((0, 12, 2))
        t = np.linspace(0, share, 12)
        start, end = a + (0, gap_a), b - (0, gap_b)
        both = np.stack([t * t * (3 - 2 * t), t], axis=1)
        return start[:, None] + (end - start)[:, None] * both

    root = rows[0]
    for lit in (False, True):
        above, gap = root, 0.4 * unit
        for i, b in enumerate(fan):
            up, pop, below = _ease(grow - i, 0, 0.5), _ease(grow - i, 0.3, 0.7), _ease(grow - i, 0.6, 1)
            lines, replies = rows[2 * i + 1], rows[2 * i + 2]
            half, tall = size(i)
            on = _ease(walk - i) if i < len(route) else 0.0
            pick = np.arange(len(lines)) == route[i] if lit and i < len(route) else np.full(len(lines), not lit)
            pen.level = on if lit else rest
            parents = np.repeat(above, b, axis=0)
            color = answer if lit else ask
            if up > 0 and (not lit or on > 0):
                if lit:
                    pen.halo(links(parents[pick], lines[pick], gap, tall, on), color, 0.8, 26, False)
                pen.line(links(parents[pick], lines[pick], gap, tall, on if lit else up), color, 7 if lit else 3, 0.2 if lit else -0.5)
                pen.line(links(lines[pick], replies[pick], tall, tall, below), answer, 6 if lit else 3, 0.2 if lit else -0.45)
                cards(lines[pick], half, tall, ask, lit, 1, pop)
                cards(replies[pick], half, tall, answer, lit, -1, below)
            if i == depth - 1 and not lit and _clip(spec.get("stubs", 1)) and below > 0:
                ends = np.concatenate([_copies(_arr((dx * 0.7 * half, tall + 0.12 * unit), (dx * 1.5 * half, tall + 0.42 * unit)), replies) for dx in (-0.5, 0, 0.5)])
                pen.line(ends, ask, 2.5, -0.55, _clip(spec.get("stubs", 1)) * below)
            above, gap = replies, tall
    pen.level = 1.0
    pen.fill([_circle(*root[0], 0.4 * unit, n=40)], ask, -0.55, edge=0.1, width=5)
    pen.fill([_circle(root[0, 0], root[0, 1], 0.14 * unit, n=24)], ask, 0.1)
    return pen.done((-w / 2, -h / 2, w / 2, h / 2))


def _drawer_size(spec: dict) -> tuple[int, int, float, float]:
    """Columns, rows, and the size of one drawer."""
    cols, rows = int(spec.get("cols", 16)), int(spec.get("rows", 11))
    return cols, rows, float(spec.get("w", 1920)) / cols, float(spec.get("h", 1080)) / rows


def _drawers_points(spec: dict) -> dict:
    """``pick`` (centre of the chosen drawer) and ``card`` (where its card ends up)."""
    cols, rows, dw, dh = _drawer_size(spec)
    col, row = spec.get("pick", [cols // 2, rows // 2])
    x, y = spec["x"] + dw * (col + 0.5 - cols / 2), spec["y"] + dh * (row + 0.5 - rows / 2)
    return {"pick": [x, y], "card": [x, y - 0.75 * dh]}


def drawers(spec: dict, kit: Kit) -> m.Mobject:
    """A huge wall of drawers, one of which slides out and gives up a card.

    Fields:
        x, y: Centre (px).
        w, h: Size (px), default 1920 by 1080, a full frame.
        cols, rows: Default 16 and 11.
        pick: ``[column, row]`` of the drawer that opens, default the middle one.
        open: 0-1, it slides towards us, default 0.
        card: 0-1, a card rises out of it (needs ``open``), default 0.
        ladder: Position 0-1 of the ladder along the wall, default none.
        dark: 0-1, the wall sinks into shadow towards its edges, default 0.7.
        color: The wall, default ``grey_light``.
        card_color: Default ``green``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    cols, rows, dw, dh = _drawer_size(spec)
    w, h = dw * cols, dh * rows
    pen = _Pen(kit, spec["x"], spec["y"], 1, min(dw / 120, dh / 98))
    wood, dark = spec.get("color", "grey_light"), _clip(spec.get("dark", 0.7))
    col, row = (int(v) for v in spec.get("pick", [cols // 2, rows // 2]))
    opened, card = _ease(_clip(spec.get("open", 0))), _clip(spec.get("card", 0))
    pen.fill([_box(-w / 2, -h / 2, w / 2, h / 2)], wood, -0.93)
    centres = np.stack([np.tile(dw * (np.arange(cols) + 0.5) - w / 2, rows), np.repeat(dh * (np.arange(rows) + 0.5) - h / 2, cols)], axis=1)
    home = centres[row * cols + col]
    # drawers are painted in rings of equal light around the chosen one
    far = np.clip(np.hypot((centres[:, 0] - home[0]) / 1100, (centres[:, 1] - home[1]) / 760) / max(w / 1920, h / 1080), 0, 0.999)
    a, b = 0.43 * dw, 0.4 * dh
    for k in range(7):
        ring = centres[((far * 7).astype(int) == k) & (np.arange(len(centres)) != row * cols + col)]
        if not len(ring):
            continue
        lit = 1 - dark * (k + 0.5) / 7
        pen.fill(_copies(_box(-a, -b, a, b, 0.05 * dw)[::3], ring), wood, -1 + 0.34 * lit, edge=-1 + 0.68 * lit, width=2.5)
        pen.fill(_copies(_box(-0.2 * dw, -0.23 * dh, 0.2 * dw, -0.02 * dh), ring), wood, -1 + 0.62 * lit)
        pen.line(_copies(_arc(0, 0.1 * dh, 0.11 * dw, 0.12 * dh, 0.1, np.pi - 0.1, 8), ring), wood, 4, -1 + 0.95 * lit)
    if "ladder" in spec:
        x = -w / 2 + w * (0.05 + 0.9 * _clip(spec["ladder"]))
        lean = 0.35 * dw
        rails = [_arr((x - 0.32 * dw + lean, -h / 2), (x - 0.42 * dw, h / 2)), _arr((x + 0.32 * dw + lean, -h / 2), (x + 0.42 * dw, h / 2))]
        steps = np.linspace(0.02, 0.98, int(rows * 2.4))
        pen.rod([np.vstack([_at(rails[0], t), _at(rails[1], t)]) for t in steps], wood, 9, -0.5, -0.2)
        pen.rod(rails, wood, 14, -0.45, 0)
    # the open drawer comes towards us: its front grows and drops, and shows the box behind it
    x, y = home
    grow, drop = 1 + 0.32 * opened, 0.62 * dh * opened
    fa, fb = a * grow, b * grow
    top = y + drop - fb
    if opened > 0.01:
        pen.fill([_box(x - a, y - b, x + a, y + b)], wood, -0.95)
        pen.fill([_arr((x - a, y - b), (x + a, y - b), (x + fa, top), (x - fa, top))], wood, -0.86, edge=-0.3, width=3)
        rows_ = [(1 - t) * _arr((x - 0.86 * a, y - 0.8 * b), (x + 0.86 * a, y - 0.8 * b)) + t * _arr((x - 0.88 * fa, top), (x + 0.88 * fa, top)) for t in np.linspace(0.15, 0.85, 5)]
        pen.fill([_arr(p[0], p[1], p[1] - (0, 0.1 * dh), p[0] - (0, 0.1 * dh)) for p in rows_], wood, -0.45, edge=-0.75, width=2, opacity=opened)
        if card > 0:
            tone, rise = spec.get("card_color", "green"), _ease(card)
            cy, cw, ch = y - 0.05 * dh - 0.7 * dh * rise, 0.36 * dw * (1 + 0.35 * rise), 0.34 * dh * (1 + 0.35 * rise)
            pen.glow(x, cy, 1.1 * dw, tone, 0.8 * rise, 0.9 * dh)
            pen.fill([_box(x - cw, cy - ch, x + cw, max(cy + ch, y), 5)], tone, -0.35, edge=0.2, width=3.5)
            pen.line([_arr((x - 0.7 * cw, cy - q * ch), (x + e * cw, cy - q * ch)) for q, e in ((0.45, 0.7), (0.05, 0.6), (-0.35, 0.1))], tone, 4, 0.6)
    pen.fill([_box(x - fa, top, x + fa, top + 2 * fb, 0.05 * dw)], wood, -0.62 + 0.12 * opened, edge=-0.25 + 0.25 * opened, width=3.5)
    pen.fill([_box(x - 0.2 * dw * grow, top + 0.17 * dh * grow, x + 0.2 * dw * grow, top + 0.38 * dh * grow, 3)], wood, -0.3 + 0.25 * opened)
    pen.line([_arc(x, top + 0.5 * dh * grow, 0.11 * dw * grow, 0.12 * dh * grow, 0.1, np.pi - 0.1, 10)], wood, 5, -0.05)
    return pen.done((-w / 2, -h / 2, w / 2, h / 2))


# ---------------------------------------------------------------- frog

_FROG_MOUTH = (392.0, -92.0)
_FROG_THROAT = (286.0, -72.0)


def _frog_points(spec: dict) -> dict:
    """``mouth``, ``eye``, ``feet`` (ground under the frog) and ``dot``."""
    s = float(spec.get("w", 700)) / 900
    out = _placed(spec, s, {"mouth": _FROG_MOUTH, "eye": (222, -232), "feet": (0, 262)})
    out["dot"] = _frog_dot(spec).tolist()
    return out


def _frog_dot(spec: dict) -> np.ndarray:
    """Where the dot is now, in canvas pixels: it rides the tongue on the way back."""
    s = float(spec.get("w", 700)) / 900
    mouth = np.array([spec["x"], spec["y"]]) + s * np.array(_FROG_MOUTH)
    place = np.array(spec.get("dot", mouth + s * np.array([420.0, -200.0])), dtype=float)
    throat = np.array([spec["x"], spec["y"]]) + s * np.array(_FROG_THROAT)
    return place + (throat - place) * _ease(_clip(spec.get("strike", 0)), 0.5, 0.95)


def frog(spec: dict, kit: Kit) -> m.Mobject:
    """A sitting frog that shoots out its tongue at a small dark dot.

    Fields:
        x, y: Centre of the frog (px).
        w: Its length (px), default 700; it is 0.65 w tall. The dot and the tongue reach outside it.
        dot: ``[x, y]`` of the dot (px), default up and to the right of the mouth; tween it to let it move. The eye follows it.
        dot_r: Radius (px), default 0.016 w.
        show_dot: 0-1, default 1.
        fly: 0-1, wings and legs turn the dot into a fly, default 0.
        strike: 0-1: the tongue hits the dot at 0.45, brings it back, and the mouth is shut again at 1; default 0.
        color: Default ``green``.
        tongue_color: Default ``pink``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    s, home = float(spec.get("w", 700)) / 900, np.array([spec["x"], spec["y"]], dtype=float)
    pen = _Pen(kit, *home, s)
    color, strike = spec.get("color", "green"), _clip(spec.get("strike", 0))
    dot = (_frog_dot(spec) - home) / s
    aim = (np.array(spec["dot"], dtype=float) - home) / s if "dot" in spec else np.array(_FROG_MOUTH) + [420, -200]
    gape = _ease(strike, 0, 0.12) * (1 - _ease(strike, 0.9, 1))
    out = _ease(strike, 0.06, 0.45) * (1 - _ease(strike, 0.5, 0.95))

    # far legs
    pen.fill([_curve([(255, 60), (330, 110), (352, 180), (330, 232), (392, 244), (400, 262), (290, 262), (276, 200), (232, 140)], True)], color, -0.72, edge=-0.35, width=4)
    # body and head; the lower jaw drops about the corner of the mouth
    hinge = np.array([232.0, -84.0])
    jaw = _turn(_arr((386, -78), (352, -38), (300, 0)), np.radians(26) * gape, tuple(hinge))
    lip = _arr((398, -96))
    back = [(-392, 190), (-372, 96), (-300, -10), (-196, -92), (-80, -150), (60, -196), (150, -226), (250, -226), (330, -178), (392, -126)]
    under = [(292, 70), (262, 150), (190, 214), (60, 240), (-150, 250), (-330, 246)]
    outline = _curve(np.vstack([back, lip, hinge + (18, 4) if gape > 0.3 else lip + (-8, 10), jaw, under]), True, 7)
    if gape > 0:
        cave = np.vstack([hinge, lip + (-6, 2), jaw[:1] + (4, 0)])
        pen.fill([cave], spec.get("tongue_color", "pink"), -0.72, edge=-0.6, width=3)
    # the tongue comes out from behind the upper lip
    shown = _clip(spec.get("show_dot", 1)) * (1 - _ease(strike, 0.8, 0.86))
    r = float(spec.get("dot_r", 0.016 * float(spec.get("w", 700)))) / s
    wings = _clip(spec.get("fly", 0)) * shown

    def bug() -> None:
        """The dot, with wings if it is a fly."""
        if wings > 0:
            for lean in (-0.7, 0.35):
                wing = _turn(_circle(-1.7 * r, 0, 1.9 * r, 0.75 * r, n=24), lean + np.pi / 2.4) + dot
                pen.fill([wing], "white", -0.35, edge=0, width=3, opacity=0.6 * wings)
            pen.line([_arr(dot + (dx * r, 0.6 * r), dot + (1.8 * dx * r, 1.9 * r)) for dx in (-0.6, 0, 0.6)], "grey_light", 3, 0, wings)
        pen.fill([_circle(*dot, r, n=28)], "grey_dark", -0.35, edge=0.6, width=4, opacity=shown)

    if out > 0.001:
        mouth = np.array(_FROG_THROAT)
        tip = mouth + (aim - mouth) * out
        reach = np.hypot(*(tip - mouth))
        side = np.array([-(aim - mouth)[1], (aim - mouth)[0]]) / max(np.hypot(*(aim - mouth)), 1)
        t = np.linspace(0, 1, 30)
        path = mouth + (tip - mouth) * t[:, None] + side * (0.05 * reach * np.sin(np.pi * t))[:, None]
        half = 13 + 9 * np.exp(-t * 5) + 15 * np.exp(-(((t - 1) * reach / 34) ** 2))
        pen.fill(_union([_band(path, 2 * half), _circle(*tip, half[-1], n=28)]), spec.get("tongue_color", "pink"), -0.12, edge=0.35, width=4)

    pen.fill([outline], color, -0.42, -0.62, edge=0.12, width=6)
    belly = _curve([(318, -22), (286, 70), (250, 140), (180, 196), (60, 226), (-60, 232), (40, 170), (150, 110), (230, 30)], True)
    pen.fill([belly], color, 0.25, opacity=0.28)
    pen.fill([_circle(*p, r, 0.7 * r, n=18) for p, r in (((-250, -20), 20), ((-160, -66), 26), ((-60, -104), 20), ((30, -128), 28), ((-120, -14), 17), ((-20, -44), 22), ((100, -80), 16))],
             color, -0.68)
    if gape < 0.99:
        pen.line([_curve([(396, -98), (330, -84), (262, -80), (196, -104)])], color, 5, -0.8, 1 - gape)
    pen.fill([_circle(362, -140, 6, 4, n=12)], color, -0.85)
    pen.fill([_circle(150, -62, 32, 38, n=30)], color, -0.55, edge=-0.15, width=3.5)
    # hind leg: thigh, shin tucked under, long foot
    foot = _curve([(-318, 214), (-190, 214), (-60, 226), (40, 238), (86, 250), (84, 264), (-120, 264), (-300, 264), (-352, 246)], True)
    pen.fill([foot], color, -0.5, edge=0.05, width=5)
    pen.line([_arr((-20, 246), (62, 256)), _arr((-50, 252), (20, 262))], color, 4, -0.72)
    thigh = _curve([(-352, 214), (-368, 120), (-300, 22), (-180, -14), (-72, 26), (-44, 92), (-104, 162), (-220, 218), (-300, 236)], True)
    pen.fill([thigh], color, -0.36, -0.58, edge=0.12, width=6)
    pen.line([_curve([(-300, 214), (-196, 186), (-116, 128), (-86, 78)])], color, 4, -0.68)
    # near front leg
    arm = _curve([(150, 76), (214, 74), (240, 128), (228, 194), (236, 234), (300, 246), (312, 262), (236, 264), (160, 264), (170, 240), (178, 196), (146, 134)], True)
    pen.fill([arm], color, -0.4, -0.55, edge=0.12, width=5.5)
    pen.line([_arr((226, 246), (284, 256)), _arr((206, 250), (244, 262))], color, 4, -0.72)
    # eye on its bump, looking at the dot
    pen.fill([_circle(222, -226, 70, 64, n=48)], color, -0.4, -0.5, edge=0.12, width=6)
    pen.fill([_circle(230, -230, 47, 45, n=44)], "gold", 0.1, edge=-0.55, width=4)
    look = aim - (230, -230)
    if 0.1 < strike:
        look = dot - (230, -230)
    look = look / max(np.hypot(*look), 1) * 15
    pen.fill([_circle(230 + look[0], -230 + look[1], 25, 19, n=32)], "black", 0)
    pen.fill([_circle(222 + look[0], -238 + look[1], 6, n=14)], "white", 0)

    bug()
    if "strike" in spec or "dot" in spec:
        reach = np.array([aim - 40, aim + 40, (-398, -296), (408, 268)])
        return pen.done((*reach.min(0), *reach.max(0)))
    return pen.done((-398, -296, 408, 268))


# ---------------------------------------------------------------- dials


def _gauge_angle(share: float) -> float:
    """Needle direction (radians) for a reading."""
    return np.pi * (1.16 + 0.68 * share)


def _gauge_points(spec: dict) -> dict:
    """``hub``, ``needle`` (tip), ``empty``, ``full``."""
    s, stuck = float(spec.get("w", 600)) / 1000, _clip(spec.get("stuck", 0))
    read = _clip(spec.get("level", 0.7)) * (1 - stuck) + _clip(spec.get("stuck_at", 0)) * stuck

    def at(share: float, r: float) -> tuple[float, float]:
        """A place on the dial."""
        a = _gauge_angle(share)
        return r * np.cos(a), 170 + r * np.sin(a)

    return _placed(spec, s, {"hub": (0, 170), "needle": at(read, 350), "empty": at(0, 420), "full": at(1, 420)})


def gauge(spec: dict, kit: Kit) -> m.Mobject:
    """A fuel gauge whose needle can stick, so that it says something false.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 600; it is 0.64 w tall.
        level: 0-1, the fuel in the tank, default 0.7.
        stuck: 0-1, how far the needle has gone from ``level`` to ``stuck_at``, default 0. At 1 it ignores the level.
        stuck_at: The reading it sticks at, default 0.
        letters: 0-1, E, F and the little pump, default 1.
        needle_color: Default ``gold``, what the gauge says.
        color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    s, stuck = float(spec.get("w", 600)) / 1000, _clip(spec.get("stuck", 0))
    pen = _Pen(kit, spec["x"], spec["y"], s)
    metal, ink = spec.get("color", "grey_light"), spec.get("needle_color", "gold")
    read = _clip(spec.get("level", 0.7)) * (1 - stuck) + _clip(spec.get("stuck_at", 0)) * stuck
    shape = np.vstack([_arc(0, 175, 495, 490, np.pi, TAU, 60), _arc(425, 245, 70, 70, 0, np.pi / 2, 10), _arc(-425, 245, 70, 70, np.pi / 2, np.pi, 10)])
    pen.fill([shape], metal, -0.6, -0.75, edge=0, width=8)
    pen.fill([shape * 0.93 + (0, 4)], metal, -0.88, -0.93, edge=-0.55, width=4)
    dial = _arc(0, 170, 365, 365, _gauge_angle(0), _gauge_angle(1), 50)
    pen.line([dial], metal, 6, -0.25)
    marks = [(_gauge_angle(q / 8), 322 if q % 4 == 0 else 340) for q in range(9)]
    pen.line([_arr((r * np.cos(a), 170 + r * np.sin(a)), (365 * np.cos(a), 170 + 365 * np.sin(a))) for a, r in marks[::4]], metal, 11, 0.1)
    pen.line([_arr((r * np.cos(a), 170 + r * np.sin(a)), (365 * np.cos(a), 170 + 365 * np.sin(a))) for i, (a, r) in enumerate(marks) if i % 4], metal, 6, -0.1)
    low = _arc(0, 170, 384, 384, _gauge_angle(0), _gauge_angle(0.125), 10)
    pen.line([low], "red", 11, -0.1)
    shown = _clip(spec.get("letters", 1))
    pen.text([("E", -285, 98), ("F", 285, 98)], 84, metal, 0.2, shown, "BOLD")
    pump = [_box(-34, 24, 10, 92, 6), _box(-42, 90, 18, 100, 2)]
    pen.fill(pump, metal, -0.3, opacity=shown)
    pen.fill([_box(-25, 34, 1, 54, 3)], metal, -0.9, opacity=shown)
    pen.line([_curve([(10, 60), (26, 62), (28, 84), (40, 82), (40, 46), (24, 30)], n=6)], metal, 6, -0.3, shown)
    a = _gauge_angle(read)
    d, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
    hub = np.array([0.0, 170.0])
    needle = np.vstack([hub - 62 * d + 13 * n, hub + 350 * d + 2 * n, hub + 350 * d - 2 * n, hub - 62 * d - 13 * n])
    pen.fill([needle + (6, 9)], "black", 0, opacity=0.5)
    pen.fill([needle], ink, 0, edge=0.25, width=4)
    pen.fill([_circle(*hub, 40, n=40)], metal, -0.45, edge=0.1, width=5)
    pen.fill([_circle(*hub, 12, n=20)], metal, -0.1)
    return pen.done((-500, -320, 500, 320))


def _tank_points(spec: dict) -> dict:
    """``surface``, ``float`` and ``pipe`` (top, where a wire to the gauge starts)."""
    s, y = float(spec.get("w", 600)) / 1000, 200 - 355 * _clip(spec.get("level", 0.7))
    return _placed(spec, s, {"surface": (-150, y), "float": (110, y), "pipe": (330, -262)})


def tank(spec: dict, kit: Kit) -> m.Mobject:
    """The fuel tank behind the gauge, cut open: the level really is what it is, and a float rides on it.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 600; it is 0.55 w tall.
        level: 0-1, default 0.7.
        color: Tank, default ``grey_light``.
        fuel_color: Default ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 600)) / 1000)
    metal, fuel, level = spec.get("color", "grey_light"), spec.get("fuel_color", "blue"), _clip(spec.get("level", 0.7))
    y = 200 - 355 * level
    pen.fill([_box(300, -262, 360, -210, 6), _box(-360, -258, -250, -210, 6)], metal, -0.5, edge=0, width=5)
    pen.fill([_box(-490, -225, 490, 235, 70)], metal, -0.6, -0.72, edge=0, width=8)
    pen.fill([_box(-460, -198, 460, 208, 50)], metal, -0.94)
    if level > 0.005:
        full = _box(-456, -194, 456, 204, 48)
        full[:, 1] = np.maximum(full[:, 1], y)
        pen.fill([full], fuel, -0.35, -0.65)
        inset = max(0.0, 48 - min(y + 194, 204 - y, 48))
        pen.line([_arr((-452 + 0.7 * inset, y), (452 - 0.7 * inset, y))], fuel, 6, 0.35)
    pen.rod([_arr((330, -205), (330, -20)), _arr((330, -20), (130, y - 16))], metal, 14, -0.4, 0)
    pen.fill([_circle(330, -20, 15, n=24)], metal, -0.5, edge=0.1)
    pen.fill([_box(58, y - 38, 162, y + 7, 21)], metal, -0.3, edge=0.3, width=5)
    return pen.done((-496, -270, 496, 242))


def _barometer_points(spec: dict) -> dict:
    """``hub``, ``needle`` (tip), ``storm`` and ``fair`` (ends of the scale)."""
    s, a = float(spec.get("w", 520)) / 1000, np.pi * (0.75 + 1.5 * _clip(spec.get("pressure", 0.7)))
    return _placed(spec, s, {"hub": (0, 0), "needle": (300 * np.cos(a), 300 * np.sin(a)), "storm": (-300, 300), "fair": (300, 300)})


def barometer(spec: dict, kit: Kit) -> m.Mobject:
    """A wall barometer, a natural sign of the storm: the needle falls with the pressure.

    Fields:
        x, y: Centre of the dial (px).
        w: Width (px), default 520; the ring for hanging adds 0.1 w on top.
        pressure: 0-1, storm to fair weather, default 0.7.
        color: Case, default ``grey_light``.
        needle_color: Default ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 520)) / 1000)
    metal, ink, p = spec.get("color", "grey_light"), spec.get("needle_color", "blue"), _clip(spec.get("pressure", 0.7))
    pen.line([_circle(0, -536, 38, n=30)], metal, 13, -0.2, closed=True)
    pen.fill([_box(-34, -512, 34, -470, 8)], metal, -0.5, edge=0)
    pen.fill([_circle(0, 0, 490, n=100)], metal, -0.55, -0.78, edge=0, width=8)
    pen.fill([_circle(0, 0, 424, n=90)], metal, -0.88, -0.93, edge=-0.4, width=5)
    turn = np.pi * (0.75 + 1.5 * np.arange(31) / 30)
    ray = np.stack([np.cos(turn), np.sin(turn)], axis=1)
    pen.line([_arr(384 * d, 352 * d) for d in ray], metal, 5, -0.3)
    pen.line([_arr(384 * d, 330 * d) for d in ray[::5]], metal, 9, 0.05)
    pen.line([_arc(0, 0, 384, 384, turn[0], turn[-1], 80)], metal, 5, -0.2)
    # a storm cloud at the low end, a sun at the high end
    puffs = [_circle(-168 + dx, 176 + dy, r, 0.85 * r, n=28) for dx, dy, r in ((-44, 8, 34), (0, -14, 44), (44, 8, 32))]
    pen.fill(_union([*puffs, _box(-240, 180, -96, 214, 16)], 2), metal, -0.35, edge=0.05, width=4)
    pen.fill([_arr((-164, 222), (-192, 262), (-172, 262), (-186, 300), (-142, 250), (-162, 250), (-146, 222))], "white", 0)
    pen.fill([_circle(168, 206, 32, n=30)], metal, 0.1)
    rays = np.arange(8) * TAU / 8
    pen.line([_arr((168 + 44 * np.cos(q), 206 + 44 * np.sin(q)), (168 + 62 * np.cos(q), 206 + 62 * np.sin(q))) for q in rays], metal, 8, 0.1)
    a = np.pi * (0.75 + 1.5 * p)
    d, n = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
    needle = np.vstack([-120 * d + 20 * n, -90 * d, 300 * d + 3 * n, 300 * d - 3 * n, -90 * d, -120 * d - 20 * n])
    pen.fill([needle[[0, 2, 3, 5, 1]]], ink, 0, edge=0.3, width=4)
    pen.fill([_circle(0, 0, 30, n=36)], metal, -0.4, edge=0.1, width=5)
    pen.line([_arc(0, 0, 396, 396, np.pi * 1.12, np.pi * 1.38, 20)], "white", 10, 0, 0.25)
    return pen.done((-496, -580, 496, 496))


# ---------------------------------------------------------------- footprints


def _print_shape(kind: str) -> list[np.ndarray]:
    """One right footprint, 100 long, pointing up (-y)."""
    if kind == "shoe":
        sole = _curve([(-6, -50), (12, -44), (19, -26), (16, -4), (10, 10), (-9, 10), (-15, -8), (-19, -28), (-16, -43)], True)
        heel = _curve([(-8, 20), (9, 20), (13, 34), (8, 48), (-7, 48), (-12, 34)], True)
        return [sole, heel]
    if kind == "bare":
        sole = _curve([(-10, -24), (6, -26), (16, -12), (13, 6), (9, 22), (10, 38), (2, 50), (-9, 48), (-12, 34), (-7, 14), (-15, -6)], True)
        toes = [_circle(x, y, r, 1.2 * r, n=16) for x, y, r in ((-13, -38, 7), (-1, -42, 5), (8, -39, 4.4), (15, -33, 4), (20, -25, 3.4))]
        return [sole, *toes]
    if kind == "dino":
        toes = [_curve(_turn(_arr((-7, 4), (-9, -26), (0, -52), (9, -26), (7, 4)), np.radians(a)) + (0, 12), True) for a in (-38, 0, 38)]
        return _union([*toes, _circle(0, 20, 17, 20)], 1.5, 3)
    raise ValueError(f"footprints: unknown kind {kind!r}")


def _footprints_points(spec: dict) -> dict:
    """``prints``: the centre of every print, in walking order."""
    path, count = _curve(spec["points"], n=20), int(spec.get("count", 9))
    at, side = np.linspace(0.02, 0.98, count), 0.24 * float(spec.get("size", 90)) * (-1) ** np.arange(count)
    normal = _normals(_at(path, np.linspace(0, 1, 200)))[(at * 199).astype(int)]
    return {"prints": (_at(path, at) + normal * side[:, None]).tolist()}


def footprints(spec: dict, kit: Kit) -> m.Mobject:
    """A trail of footprints, a natural sign that somebody walked there.

    Fields:
        points: The way walked, two or more ``[x, y]`` (px).
        count: Number of prints, default 9.
        size: Length of a print (px), default 90.
        walk: 0-1, the prints appear one after another, default 1.
        kind: ``shoe`` (default), ``bare`` or ``dino``.
        flat: Height of a print on screen as a share of its length, default 1 (seen from above); 0.45 lies on a floor.
        color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    centres = np.array(_footprints_points(spec)["prints"])
    count, size, squash = len(centres), float(spec.get("size", 90)), float(spec.get("flat", 1))
    path = _curve(spec["points"], n=20)
    way = np.gradient(_at(path, np.linspace(0, 1, 200)), axis=0)[(np.linspace(0.02, 0.98, count) * 199).astype(int)]
    pen, walk = _Pen(kit, 0, 0, 1, size / 90 * squash**0.5 * (0.75 if spec.get("kind") == "bare" else 1)), _clip(spec.get("walk", 1)) * (count + 0.5)
    shape = _print_shape(spec.get("kind", "shoe"))
    for i, (centre, d) in enumerate(zip(centres, way, strict=True)):
        up = _ease(walk - i, 0, 0.6)
        mirror = np.array([1 if i % 2 else -1, 1])
        placed = [_turn(p * mirror * size / 100, np.arctan2(d[1] / squash, d[0]) + np.pi / 2) * (1, squash) + centre for p in shape]
        pen.fill(placed, spec.get("color", "grey_light"), -0.5, edge=-0.05, width=3.5, opacity=up)
    pad = 0.75 * size
    return pen.done((*(centres.min(0) - pad), *(centres.max(0) + pad)))


# ---------------------------------------------------------------- cash register, mousetrap, money


def _cash_register_points(spec: dict) -> dict:
    """``display``, ``drawer`` (its front now), ``keys`` (middle of the keyboard)."""
    s, out = float(spec.get("w", 700)) / 1000, 120 * _ease(_clip(spec.get("open", 0)))
    return _placed(spec, s, {"display": (0, -345), "drawer": (0, 330 + out), "keys": (0, 0)})


def cash_register(spec: dict, kit: Kit) -> m.Mobject:
    """An old cash register: keys, a display that shows the sum, and a drawer that slides out.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 700; it is 0.86 w tall and the open drawer adds 0.13 w.
        total: The number on the display; tween it to let it run. Default none.
        decimals: Digits after the point, default 2.
        display: A text instead of ``total``.
        press: Row and column of a key and how deep it is down, ``[row, column, 0-1]``, default none; 4 rows of 6 keys.
        open: 0-1, the drawer slides out, default 0.
        color: Default ``grey_light``.
        display_color: Default ``teal``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 700)) / 1000)
    metal, ink, out = spec.get("color", "grey_light"), spec.get("display_color", "teal"), _ease(_clip(spec.get("open", 0)))
    # display on its neck
    pen.fill([_box(-70, -262, 70, -200)], metal, -0.62, edge=-0.15)
    pen.fill([_box(-300, -430, 300, -258, 26)], metal, -0.55, -0.7, edge=0, width=6)
    pen.fill([_box(-268, -402, 268, -288, 12)], ink, -0.88, edge=-0.45, width=4)
    text = spec.get("display", f"{float(spec['total']):.{int(spec.get('decimals', 2))}f}" if "total" in spec else "")
    if str(text).strip():
        wide = np.ptp(_glyph(kit, str(text), "NORMAL")[:, 0])
        pen.text([(text, 244 - wide * 0.5 * 1.05, -345)], 105, ink, 0.25)
    # body: a sloping keyboard between two cheeks
    pen.fill([_curve([(-430, 235), (-425, 80), (-385, -90), (-330, -190), (-250, -212), (250, -212), (330, -190), (385, -90), (425, 80), (430, 235)], n=10)],
             metal, -0.55, -0.74, edge=0, width=6)
    pen.fill([_arr((-292, -172), (292, -172), (362, 205), (-362, 205))], metal, -0.86, edge=-0.35, width=4)
    down = spec.get("press")
    for i in range(4):
        y, half = -125 + 90 * i, 250 + 17 * i
        spots, r = np.linspace(-half, half, 6), 31 + 2 * i
        depth = [_clip(down[2]) if down and [int(down[0]), int(down[1])] == [i, j] else 0.0 for j in range(6)]
        pen.fill([_circle(x, y + 9, r, 0.82 * r, n=26) for x in spots], metal, -0.72)
        for tone, chosen in (("grey_light", range(5)), (ink, (5,))):
            pen.fill([_circle(spots[j], y - 5 + 11 * depth[j], r, 0.82 * r, n=30) for j in chosen], tone if tone == ink else metal, -0.25, edge=0.2, width=4)
            pen.line([_arc(spots[j], y - 5 + 11 * depth[j], 0.62 * r, 0.5 * r, np.pi * 1.1, np.pi * 1.6, 8) for j in chosen], tone if tone == ink else metal, 3.5, 0.6)
    # base and drawer
    pen.fill([_box(-490, 235, 490, 425, 14)], metal, -0.66, -0.8, edge=0, width=6)
    pen.fill([_box(-440, 262, 440, 400, 6)], metal, -0.95)
    grow, y0, y1 = 1 + 0.07 * out, 262 + 125 * out, 400 + 135 * out
    if out > 0.01:
        tray = _arr((-436, 264), (436, 264), (440 * grow, y0 + 3), (-440 * grow, y0 + 3))
        pen.fill([tray], metal, -0.84, edge=-0.35, width=4)
        walls = np.linspace(-0.6, 0.6, 4)
        pen.line([_arr((436 * q, 264), (440 * grow * q, y0)) for q in walls], metal, 5, -0.35)
        mid = (264 + y0) / 2
        pen.fill([_circle(436 * 1.03 * q, mid, 40, 40 * 0.3 * out, n=24) for q in (-0.8, -0.4)], metal, 0, edge=0.4, width=3, opacity=out)
        pen.fill([_box(436 * 1.03 * q - 62, mid - 24 * out, 436 * 1.03 * q + 62, mid + 24 * out) for q in (0.0, 0.4, 0.8)], "blue", -0.45, edge=-0.1, width=3, opacity=out)
    pen.fill([_box(-440 * grow, y0, 440 * grow, y1, 8)], metal, -0.52, -0.66, edge=0, width=5)
    pen.fill([_box(-80, (y0 + y1) / 2 - 12, 80, (y0 + y1) / 2 + 16, 14)], metal, -0.85, edge=-0.1, width=4)
    pen.fill([_circle(300, (y0 + y1) / 2, 14, n=22)], metal, -0.2, edge=0.2, width=3)
    return pen.done((-496, -436, 496, 430 if "open" not in spec else 545))


def _trap(x: float, depth: float, z: float) -> tuple[float, float]:
    """A place on the mousetrap (along, into the picture, up) on the drawing plane."""
    return x + 0.42 * depth, -z - 0.5 * depth


def _mousetrap_points(spec: dict) -> dict:
    """``cheese``, ``bar`` (middle of the moving bar), ``spring``."""
    s, a = float(spec.get("w", 700)) / 1000, np.radians(172 * (1 - _snap(spec)))
    return _placed(spec, s, {"cheese": _trap(215, 0, 60), "bar": _trap(300 * np.cos(a), 0, 34 + 300 * np.sin(a)), "spring": _trap(0, 0, 40)})


def _snap(spec: dict) -> float:
    """How far the bar has turned: slow to leave, fast to land."""
    return _clip(spec.get("snap", 0)) ** 2


def mousetrap(spec: dict, kit: Kit) -> m.Mobject:
    """A mousetrap: board, spring, bar, catch and a piece of cheese; the bar snaps over.

    Fields:
        x, y: Centre (px).
        w: Width (px), default 700; it is 0.6 w tall.
        snap: 0-1, 0 is set and 1 has gone off, default 0; tween it in about 0.3 s.
        cheese: 0-1, default 1.
        cheese_color: Default ``gold``.
        color: The board, default ``grey``.
        metal: Wire and spring, default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"] + 0.12 * float(spec.get("w", 700)), float(spec.get("w", 700)) / 1000)
    board, metal, snap = spec.get("color", "grey"), spec.get("metal", "grey_light"), _snap(spec)

    def path(*places: tuple[float, float, float]) -> np.ndarray:
        """Places on the trap as a polyline."""
        return _arr(*(_trap(*p) for p in places))

    pen.fill([path((-410, -165, 24), (410, -165, 24), (410, -165, -14), (-410, -165, -14))], board, -0.62, edge=0.05, width=5)
    pen.fill([path((410, -165, 24), (410, 165, 24), (410, 165, -14), (410, -165, -14))], board, -0.72, edge=0.05, width=5)
    pen.fill([path((-410, -165, 24), (410, -165, 24), (410, 165, 24), (-410, 165, 24))], board, -0.3, -0.48, edge=0.15, width=5)
    pen.line([path((-370, d, 24), (-90 + 40 * (i % 2), d, 24)) for i, d in enumerate((-110, -50, 20, 80, 130))]
             + [path((60 + 50 * (i % 2), d, 24), (370, d, 24)) for i, d in enumerate((-130, -80, 100, 135))], board, 3, -0.5)
    # pedal with the cheese
    pen.fill([path((150, -58, 30), (290, -58, 30), (290, 58, 30), (150, 58, 30))], metal, -0.35, edge=0.1, width=4)
    if spec.get("cheese", 1):
        level, bait = _clip(spec["cheese"]) if "cheese" in spec else 1.0, spec.get("cheese_color", "gold")
        low, high = 32, 92
        front = path((172, -34, low), (268, -34, low), (268, -34, high))
        side = path((268, -34, low), (262, 40, low), (262, 40, high), (268, -34, high))
        top = path((172, -34, low), (268, -34, high), (262, 40, high))
        pen.fill([top], bait, 0.35, edge=-0.35, width=3.5, opacity=level)
        pen.fill([side], bait, -0.25, edge=-0.35, width=3.5, opacity=level)
        pen.fill([front], bait, 0.05, edge=-0.35, width=3.5, opacity=level)
        pen.fill([_circle(*_trap(246, -34, 50), 8, n=18), _circle(*_trap(222, -34, 42), 5, n=14)], bait, -0.4, opacity=level)
    angle = np.radians(172 * (1 - snap))
    reach, c, s = 300.0, np.cos(angle), np.sin(angle)
    far, near = [path((0, d, 40), (reach * c, d, 40 + reach * s))[:] for d in (120, -120)]
    # the catch holds the bar down until it goes off
    behind = angle < np.pi / 2
    rod = path((-385, 0, 34), (150, 0, 62 - 34 * snap))
    pen.rod([_turn(rod, -0.75 * np.sin(np.pi * snap), tuple(rod[0]))], metal, 10, -0.2, 0.2)
    pen.fill([_circle(*_trap(-385, 0, 34), 11, n=18)], metal, -0.3, edge=0.2, width=3)
    bar = np.vstack([far, near[::-1]])
    if behind:
        pen.rod([bar], metal, 15, -0.2, 0.25)
    # the spring on its axle
    pen.rod([path((0, -140, 40), (0, 140, 40))], metal, 10, -0.5, -0.1)
    for lo, hi in ((-112, -30), (30, 112)):
        turns = np.linspace(0, 1, 70)
        coil = np.stack([_trap(26 * np.cos(a), d, 40 + 26 * np.sin(a)) for a, d in zip(turns * TAU * 6, lo + (hi - lo) * turns, strict=True)])
        pen.line([coil], metal, 6, 0.1)
    if not behind:
        pen.rod([bar], metal, 15, -0.2, 0.25)
    pen.fill([_circle(*_trap(0, d, 40), 12, n=18) for d in (-140, 140)], metal, -0.45, edge=0.1, width=3)
    return pen.done((-500, -405, 500, 180))


_MONEY = {"coin": (150.0, 150.0), "note": (190.0, 92.0), "cheque": (205.0, 96.0), "card": (150.0, 95.0)}


def _coins_and_cards_points(spec: dict) -> dict:
    """Centres of the pieces drawn, by kind."""
    kind, w = spec.get("kind", "all"), float(spec.get("w", 1500))
    if kind != "all":
        return {kind: [float(spec["x"]), float(spec["y"])]}
    s, open_ = w / 1600, _ease(_clip(spec.get("spread", 1)))
    table = {"coin": (-645, 0), "note": (-265, 0), "cheque": (170, 0), "card": (585, 0)}
    return _placed(spec, s, {k: (x * open_ + dx * (1 - open_), dy * (1 - open_))
                             for (k, (x, _)), dx, dy in zip(table.items(), (-30, 20, -10, 25), (30, -25, 10, 45), strict=True)})


def coins_and_cards(spec: dict, kit: Kit) -> m.Mobject:
    """Money in four bodies: a coin, a banknote, a cheque and a bank card.

    Fields:
        x, y: Centre (px).
        kind: ``all`` (default, side by side), ``coin``, ``note``, ``cheque`` or ``card``.
        w: Width (px), default 1500 for all, 360 for one.
        spread: 0-1, all four from one pile to a row, default 1.
        turn: The coin turns about its upright axis, in turns, default 0.
        color: Coin and card, default ``blue``.
        paper: Note and cheque, default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    kind = spec.get("kind", "all")
    if kind != "all" and kind not in _MONEY:
        raise ValueError(f"coins_and_cards: unknown kind {kind!r}")
    w = float(spec.get("w", 1500 if kind == "all" else 360))
    s = w / 1600 if kind == "all" else w / (2 * _MONEY[kind][0])
    color, paper = spec.get("color", "blue"), spec.get("paper", "grey_light")
    places = _coins_and_cards_points({**spec, "w": w})
    pen = _Pen(kit, 0, 0, s, s)
    centre = np.array([spec["x"], spec["y"]], dtype=float)
    for name in ("cheque", "note", "card", "coin"):
        if name not in places:
            continue
        pen.home = np.array(places[name], dtype=float)
        a, b = _MONEY[name]
        if name == "coin":
            turn = np.cos(TAU * float(spec.get("turn", 0)))
            wide = max(abs(turn), 0.05)
            thick = 16 * np.sqrt(1 - min(turn * turn, 1))
            pen.fill([_circle(thick, 0, a * wide, a, n=72)], color, -0.75, edge=-0.3, width=5)
            pen.fill([_circle(0, 0, a * wide, a, n=72)], color, -0.35, -0.55, edge=0.25, width=6)
            pen.line([_circle(0, 0, 0.84 * a * wide, 0.84 * a, n=64)], color, 3.5, -0.1, closed=True)
            ticks = np.arange(40) * TAU / 40
            pen.line([_arr((0.88 * a * wide * np.cos(q), 0.88 * a * np.sin(q)), (0.94 * a * wide * np.cos(q), 0.94 * a * np.sin(q))) for q in ticks], color, 2.5, -0.05)
            stem = _curve([(0, 78), (4, 30), (0, -20), (0, -84)]) * (wide, 1)
            leaves = [_curve([(0, y), (side * 26, y - 32), (side * 62, y - 44), (side * 44, y - 8), (side * 18, y + 6)], True) * (wide, 1)
                      for y in (62, 18, -26) for side in (-1, 1)]
            pen.fill([*leaves, _curve([(0, -50), (17, -78), (0, -112), (-17, -78)], True) * (wide, 1)], color, 0.1, edge=0.4, width=3)
            pen.line([stem], color, 5, 0.4)
        elif name == "note":
            pen.fill([_box(-a, -b, a, b, 8)], paper, -0.55, -0.68, edge=0, width=5)
            pen.line([_box(-a + 14, -b + 14, a - 14, b - 14, 4)], paper, 3, -0.3, closed=True)
            t = np.linspace(0, 1, 60)
            waves = [np.stack([-a + 24 + (2 * a - 48) * t, 34 * np.sin(TAU * (2 * t + k / 5)) * np.sin(np.pi * t)], axis=1) for k in range(5)]
            pen.line(waves, paper, 2.5, -0.38)
            pen.fill([_circle(0, 0, 46, 58, n=48)], paper, -0.72, edge=-0.05, width=4)
            pen.fill([_circle(0, -14, 17, 20, n=28), _curve([(-34, 40), (-24, 14), (0, 8), (24, 14), (34, 40), (0, 54)], True)], paper, -0.15)
            pen.fill([_circle(x, y, 17, n=24) for x in (-a + 44, a - 44) for y in (-b + 40, b - 40)], paper, -0.75, edge=-0.15, width=3.5)
            pen.fill([_circle(x, y, 6, n=14) for x in (-a + 44, a - 44) for y in (-b + 40, b - 40)], paper, -0.1)
        elif name == "cheque":
            pen.fill([_box(-a, -b, a, b, 5)], paper, -0.18, -0.3, edge=0.35, width=5)
            pen.fill([_box(-a + 3, -b + 3, a - 3, -b + 24)], color, -0.35)
            pen.line([_arr((-a + 22, -28), (62, -28)), _arr((-a + 22, 8), (a - 22, 8)), _arr((-a + 22, 58), (-40, 58)), _arr((36, 58), (a - 22, 58))], "black", 3, 0.25)
            pen.fill([_box(84, -52, a - 22, -16, 3)], paper, 0.6, edge=-0.6, width=3)
            sign = _curve([(48, 50), (62, 22), (70, 48), (82, 30), (92, 52), (104, 34), (112, 48), (130, 24), (138, 50), (158, 40), (180, 44)], n=6)
            pen.line([sign], color, 4.5, -0.45)
            scrawl = [_curve([(x + 11 * k, y - 7 - 6 * (k % 2)) for k in range(int((x1 - x) / 11))], n=4) for x, x1, y in ((-a + 26, 30, -28), (-a + 26, 120, 8))]
            pen.line(scrawl, color, 3, -0.45)
        else:
            pen.fill([_box(-a, -b, a, b, 18)], color, -0.42, -0.66, edge=0.15, width=5)
            pen.fill([_box(-a + 26, -38, -a + 78, 4, 8)], paper, -0.05, edge=-0.45, width=3)
            pen.line([_arr((-a + 26, -17), (-a + 78, -17)), _arr((-a + 52, -38), (-a + 52, 4))], paper, 2.5, -0.5)
            pen.line([_arc(-a + 90, -17, r, r, -0.75, 0.75, 10) for r in (14, 25, 36)], paper, 4, 0)
            dots = [(-a + 34 + 12.5 * j + 13 * (j // 4), 34) for j in range(16)]
            pen.fill([_circle(x, y, 4.4, n=12) for x, y in dots], paper, 0.2)
            pen.line([_arr((-a + 30, 66), (10, 66))], paper, 5, -0.25)
            pen.fill([_circle(a - 62, 62, 18, n=26)], paper, 0, opacity=0.75)
            pen.fill([_circle(a - 38, 62, 18, n=26)], paper, -0.45, opacity=0.75)
    pen.home = centre
    if kind == "all":
        return pen.done((-825, -185, 805, 185))
    a, b = _MONEY[kind]
    return pen.done((-a - 5, -b - 5, a + 5, b + 5))


# ---------------------------------------------------------------- hourglass


@lru_cache(maxsize=1)
def _glass() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Height from the neck, half-width of the glass there, and the volume up to there."""
    y = np.linspace(0, 385, 300)
    u = y / 385
    half = 13 + 212 * _ease(u, 0.02, 0.62) - 40 * _ease(u, 0.72, 1.12)
    return y, half, np.concatenate([[0], np.cumsum((half[1:] ** 2 + half[:-1] ** 2) / 2)])


def _sand(share: float, dent: float) -> tuple[np.ndarray, float]:
    """The sand that rests on the neck, as an outline with y up; ``dent`` is the depth of its funnel."""
    y, half, volume = _glass()
    level = float(np.interp(share * 0.62 * volume[-1], volume, y))
    ys = np.linspace(0, level, 40)
    xs = np.interp(ys, y, half) - 5
    dip = min(dent, 0.8 * level)
    return np.vstack([np.stack([-xs, ys], axis=1), [[0, level - dip]], np.stack([xs, ys], axis=1)[::-1]]), level


def _hourglass_points(spec: dict) -> dict:
    """``neck``, ``top`` and ``bottom`` (the plates)."""
    s, a = float(spec.get("h", 700)) / 1000, np.pi * _clip(spec.get("turn", 0))
    top = _turn(_arr((0, -470)), a)[0]
    return _placed(spec, s, {"neck": (0, 0), "top": tuple(top), "bottom": tuple(-top)})


def hourglass(spec: dict, kit: Kit) -> m.Mobject:
    """An hourglass with running sand that can be turned over.

    Fields:
        x, y: Centre (px).
        h: Height (px), default 700; it is 0.58 h wide.
        flow: 0-1, share of the sand that has run down, default 0.3; ``ease: linear``.
        phase: Movement of the grains in the stream, default ``40 flow``. Tween it alone for an hourglass that never ends.
        turn: 0-1, half a turn over; 1 with ``flow`` 1 is the same picture as 0 with ``flow`` 0. Default 0.
        color: Frame, default ``grey_light``.
        sand: Default ``teal``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("h", 700)) / 1000)
    metal, sand, flow = spec.get("color", "grey_light"), spec.get("sand", "teal"), _clip(spec.get("flow", 0.3))
    angle, phase = np.pi * _clip(spec.get("turn", 0)), float(spec.get("phase", 40 * flow))
    y, half, volume = _glass()

    def put(p: np.ndarray) -> np.ndarray:
        """Turn the whole thing."""
        return _turn(p, angle)

    pen.rod([put(_arr((x, -440), (x, 440))) for x in (-244, 244)], metal, 20, -0.5, -0.1)
    side = np.stack([half, y], axis=1)
    right = np.vstack([side[::-1] * (1, -1), side[1:]])
    body = np.vstack([right, right[::-1] * (-1, 1)])
    pen.fill([put(body)], "white", -0.88, opacity=0.9)
    turned = angle / np.pi
    running = _ease(flow, 0, 0.02) * (1 - _ease(flow, 0.975, 1)) * (1 - _ease(turned, 0.02, 0.12))
    left, calm = 1 - flow, 1 - _ease(turned, 0.1, 0.4)
    slide = _ease(turned, 0.45, 0.85)
    if slide > 0:
        # past the horizontal the sand slides to the other end of its bulb
        for share, sign, moved in ((left, -1, slide), (flow, 1, 1 - slide)):
            sand_volume = share * 0.62 * volume[-1]
            if share > 0.003:
                low = moved * float(np.interp(volume[-1] - sand_volume, volume, y))
                ys = np.linspace(low, float(np.interp(np.interp(low, y, volume) + sand_volume, volume, y)), 40)
                xs = np.interp(ys, y, half) - 5
                slab = np.vstack([np.stack([-xs, ys], axis=1), np.stack([xs, ys], axis=1)[::-1]]) * (1, sign)
                pen.fill([put(slab)], sand, -0.12, -0.35, edge=0.2, width=4)
    if left > 0.003 and not slide:
        heap, _ = _sand(left, 62 * _ease(flow, 0, 0.12) * calm)
        pen.fill([put(heap * (1, -1))], sand, -0.12, -0.35, edge=0.2, width=4)
    floor = 385.0
    if flow > 0.003 and not slide:
        # the lower heap: a level part and a cone that flattens when the last grains have come down
        store = np.cumsum((half[::-1][1:] ** 2 + half[::-1][:-1] ** 2) / 2)
        rise = 85 * _ease(flow, 0, 0.2) * (1 - _ease(flow, 0.94, 1)) * calm
        deep = float(np.interp(flow * 0.62 * volume[-1], np.concatenate([[0], store]), 385 - y[::-1]))
        level = max(deep - 0.36 * rise, 2.0)
        ys = np.linspace(385, 385 - level, 24)
        xs = np.interp(ys, y, half) - 5
        cone = np.stack([np.linspace(1, -1, 21) * xs[-1], ys[-1] - rise * (1 - np.abs(np.linspace(1, -1, 21)) ** 1.25)], axis=1)
        heap = np.vstack([np.stack([xs, ys], axis=1), cone, np.stack([-xs, ys], axis=1)[::-1]])
        pen.fill([put(heap)], sand, -0.12, -0.35, edge=0.2, width=4)
        floor = ys[-1] - rise
    if running > 0:
        pen.line([put(_arr((0, -8), (0, floor)))], sand, 8, -0.15, running)
        grains = -8 + (floor + 8) * ((np.arange(14) / 14 + phase) % 1.0)
        pen.fill([put(_circle(4 * np.sin(9.0 * i), g, 5, n=10)) for i, g in enumerate(grains)], sand, 0.55, opacity=running)
    pen.line([put(right), put(right * (-1, 1))], "white", 6, -0.1)
    shine = side[(y > 130) & (y < 330)] * (-0.8, -1)
    pen.line([put(shine * (i, j)) for i in (-1, 1) for j in (-1, 1)], "white", 8, 0, 0.22)
    for sign in (-1, 1):
        pen.fill([put(_box(-285, sign * 432 - 38, 285, sign * 432 + 38, 16))], metal, -0.5, -0.66, edge=0, width=6)
        pen.line([put(_arr((-262, sign * 446), (262, sign * 446)))], metal, 4, -0.2)
    if "turn" in spec:
        return pen.done((-555, -555, 555, 555))
    return pen.done((-290, -475, 290, 475))


# ---------------------------------------------------------------- campus and gloves


def _campus_points(spec: dict) -> dict:
    """``library``, ``tower``, ``hall``, ``lab``: a place just above each roof; ``gate``: the ground in the middle."""
    s = float(spec.get("w", 1600)) / 1800
    return _placed(spec, s, {"library": (-560, -330), "tower": (-140, -580), "hall": (250, -350), "lab": (700, -400), "gate": (0, 40)})


def campus(spec: dict, kit: Kit) -> m.Mobject:
    """A few college buildings: library, clock tower, lecture hall and laboratory. No building is the university.

    Fields:
        x, y: Middle of the ground line (px).
        w: Width (px), default 1600; it is 0.36 w tall, nearly all of it above y.
        lit: 0-1 per building (library, tower, hall, lab): its windows light up, default all 0.
        shown: 0-1 per building, default all 1.
        color: Stone, default ``grey_light``.
        light: Lit windows, default ``white``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("w", 1600)) / 1800)
    stone, glow = spec.get("color", "grey_light"), spec.get("light", "white")
    lit, shown = ([_clip(v) for v in spec.get(k) or [d] * 4] for k, d in (("lit", 0), ("shown", 1)))

    def windows(shapes: list[np.ndarray], level: float) -> None:
        """Panes, dark or lit."""
        if level > 0.01:
            pen.halo(shapes, glow, level, 26)
        pen.fill(shapes, stone, -0.88, edge=-0.25, width=3)
        pen.fill(shapes, glow, -0.12, opacity=0.9 * level)

    def tree(x: float, r: float, h: float) -> None:
        """A round tree."""
        pen.rod([_arr((x, 0), (x, -h))], stone, 9, -0.7, -0.45)
        crown = _union([_circle(x + dx * r, -h - dy * r, q * r) for dx, dy, q in ((-0.5, 0.2, 0.62), (0.5, 0.25, 0.6), (0, 0.75, 0.7), (0, 0.1, 0.6))], 2)
        pen.fill(crown, "green", -0.68, -0.8, edge=-0.25, width=4)

    tree(-845, 52, 80)
    # library: steps, columns and a pediment
    pen.level = shown[0]
    pen.fill([_box(-800, -215, -320, -30)], stone, -0.78, edge=-0.1)
    pen.fill([_box(-590, -150, -530, -30, 0)], stone, -0.92, edge=-0.25, width=3)
    windows([_box(x - 17, -170, x + 17, -80) for x in (-712, -638, -482, -408)], lit[0])
    pen.fill([_arr((x - 14, -30), (x - 11, -210), (x + 11, -210), (x + 14, -30)) for x in (-775, -675, -600, -520, -445, -345)], stone, -0.42, edge=0.05, width=3.5)
    pen.fill([_box(-815, -236, -305, -208, 3), _box(-815, -34, -305, -16), _box(-835, -18, -285, 0)], stone, -0.55, edge=0, width=4)
    pen.fill([_arr((-822, -236), (-560, -322), (-298, -236))], stone, -0.6, -0.72, edge=0, width=5)
    pen.line([_arr((-770, -246), (-560, -307), (-350, -246))], stone, 3, -0.35)
    pen.fill([_circle(-560, -268, 17, n=26)], stone, -0.8, edge=-0.15, width=3.5)
    # clock tower
    pen.level = shown[1]
    pen.fill([_box(-205, -390, -75, 0)], stone, -0.64, -0.78, edge=0, width=5)
    pen.fill([_arr((-222, -404), (-140, -570), (-58, -404))], stone, -0.5, -0.7, edge=0, width=5)
    pen.fill([_box(-222, -408, -58, -386, 3), _box(-216, -272, -64, -258)], stone, -0.5, edge=0, width=4)
    pen.fill([_circle(-140, -328, 43, n=44)], stone, -0.05, edge=0.3, width=4)
    pen.line([_arr((-140, -328), (-140, -358)), _arr((-140, -328), (-120, -318))], "black", 6, 0.05)
    door = np.vstack([_arr((-170, 0), (-170, -58)), _arc(-140, -58, 30, 34, np.pi, TAU, 14), _arr((-110, 0))])
    pen.fill([door], stone, -0.92, edge=-0.15)
    windows([_box(-152, -232, -128, -176, 12), _box(-152, -156, -128, -112, 12)], lit[1])
    # lecture hall: arches and a hipped roof
    pen.level = shown[2]
    pen.fill([_box(10, -215, 490, 0)], stone, -0.68, -0.8, edge=0, width=5)
    pen.fill([_arr((-8, -215), (62, -305), (438, -305), (508, -215))], stone, -0.55, -0.68, edge=0, width=5)
    pen.line([_arr((62 - 47 * q, -305 + 60 * q), (438 + 47 * q, -305 + 60 * q)) for q in (0.45, 0.95)], stone, 2.5, -0.45)
    pen.fill([_box(300, -338, 330, -290)], stone, -0.6, edge=-0.05)
    arches = [np.vstack([_arr((x - 25, -60), (x - 25, -135)), _arc(x, -135, 25, 32, np.pi, TAU, 12), _arr((x + 25, -60))]) for x in (60, 136, 364, 440)]
    windows(arches, lit[2])
    gate = np.vstack([_arr((206, 0), (206, -105)), _arc(250, -105, 44, 54, np.pi, TAU, 16), _arr((294, 0))])
    pen.fill([gate], stone, -0.9, edge=0, width=4)
    pen.line([_arr((250, 0), (250, -158))], stone, 3, -0.3)
    # laboratory: a plain modern block with a dome
    pen.level = shown[3]
    pen.fill([np.vstack([_arc(752, -300, 62, 62, np.pi, TAU, 24)])], stone, -0.5, -0.66, edge=0, width=4)
    pen.fill([_arr((748, -362), (772, -358), (768, -300), (744, -300))], stone, -0.9)
    pen.fill([_box(560, -300, 840, 0)], stone, -0.72, -0.82, edge=0, width=5)
    windows([_box(580 + 62 * i, -274 + 66 * j, 628 + 62 * i, -234 + 66 * j, 2) for i in range(4) for j in range(3 if i in (1, 2) else 4)], lit[3])
    pen.fill([_box(644, -62, 750, 0)], stone, -0.92, edge=-0.15)
    pen.level = 1.0
    tree(-265, 44, 72)
    tree(530, 40, 64)
    tree(872, 34, 56)
    pen.line([_arr((-900, 0), (910, 0))], stone, 6, -0.2)
    return pen.done((-910, -575, 912, 6))


@lru_cache(maxsize=1)
def _glove_shape() -> tuple[np.ndarray, ...]:
    """A left glove seen from the back, thumb to the right, wrist at the bottom."""
    fingers = [((-95, -10), (-138, -215), 40, 31), ((-35, -40), (-50, -300), 42, 33), ((30, -40), (38, -310), 42, 33), ((90, -10), (120, -258), 40, 31)]
    palm = _curve([(-128, -20), (-122, 100), (-96, 200), (96, 200), (124, 100), (130, -20), (0, -70)], True)
    thumb = [_capsule((70, 130), (172, 30), 58, 42), _capsule((172, 30), (214, -72), 42, 33)]
    return _union([palm, *(_capsule(*f) for f in fingers), *thumb], 5)[0], np.array(fingers, dtype=object)


def _gloves_points(spec: dict) -> dict:
    """``left``, ``right`` (palms) and ``middle``."""
    s = float(spec.get("h", 600)) / 700
    gap = 420 - 165 * _ease(_clip(spec.get("pair", 0)))
    return _placed(spec, s, {"left": (-gap, 40), "right": (gap, 40), "middle": (0, 40)})


def gloves(spec: dict, kit: Kit) -> m.Mobject:
    """A left-hand glove and a right-hand glove; brought together they are a pair, and nothing is added.

    Fields:
        x, y: Centre (px).
        h: Height (px), default 600.
        pair: 0-1, they move side by side, default 0; the width goes from 1.95 h to 1.45 h.
        left, right: 0-1, opacity of each, default 1.
        lit: 0-1, light around both, default 0.
        color: Default ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    pen = _Pen(kit, spec["x"], spec["y"], float(spec.get("h", 600)) / 700)
    color, pair, lit = spec.get("color", "blue"), _ease(_clip(spec.get("pair", 0))), _clip(spec.get("lit", 0))
    outline = _glove_shape()[0]
    for side, name in ((-1, "left"), (1, "right")):
        pen.level = _clip(spec.get(name, 1))
        shift = side * (420 - 165 * pair)
        lean = side * np.radians(7) * (1 - pair)

        def put(p: np.ndarray, side: int = side, shift: float = shift, lean: float = lean) -> np.ndarray:
            """Mirror for the right hand, lean and move."""
            return _turn(np.asarray(p, dtype=float) * (-side, 1), lean) + (shift, 20)

        pen.halo([put(outline)], color, lit, 60)
        pen.fill([put(outline)], color, -0.38, -0.6, edge=0.15, width=6)
        pen.line([put(_curve(q)) for q in ([(-50, -30), (-54, 40), (-46, 92)], [(6, -40), (4, 40), (4, 100)], [(60, -30), (60, 30), (50, 84)])], color, 4.5, -0.68)
        cuff = _curve([(-112, 178), (0, 190), (112, 178), (124, 236), (122, 292), (0, 306), (-122, 292), (-124, 236)], True)
        pen.fill([put(cuff)], color, -0.55, edge=0.15, width=6)
        pen.line([put(_arr((x, 202 - abs(x) * 0.06), (1.06 * x, 286 - abs(x) * 0.06))) for x in range(-90, 91, 30)], color, 4, -0.25)
        pen.line([put(_arc(172, 26, 60, 60, np.pi * 0.72, np.pi * 1.02, 10))], color, 4, -0.65)
    pen.level = 1.0
    return pen.done((-690, -345, 690, 345))


# ---------------------------------------------------------------- Marr's levels


def _levels_shape(spec: dict) -> tuple[float, float, float, float]:
    """Half width, half height, slant and distance of the sheets."""
    w, h = float(spec.get("w", 1100)), float(spec.get("h", 780))
    deep = float(spec.get("depth", 0.24 * w)) / 2
    gap = (h - 2 * deep) / 2
    return w / 2, deep, 0.55 * deep, gap * (0.12 + 0.88 * _ease(_clip(spec.get("spread", 1))))


def _levels_points(spec: dict) -> dict:
    """``sheets``: centres, top one first; ``left`` and ``right``: middles of the edges, for labels; ``corners`` of each sheet."""
    half, deep, slant, gap = _levels_shape(spec)
    ys = [spec["y"] + gap * k for k in (-1, 0, 1)]
    x = spec["x"]
    return {"sheets": [[x, y] for y in ys], "left": [[x - half + slant, y] for y in ys], "right": [[x + half - slant, y] for y in ys],
            "corners": [[[x - half + 2 * slant, y - deep], [x + half, y - deep], [x + half - 2 * slant, y + deep], [x - half, y + deep]] for y in ys]}


def levels(spec: dict, kit: Kit) -> m.Mobject:
    """Three translucent sheets, one above the other, to put things on: what and why, how, and in what.

    Place objects at ``points(spec)["sheets"]``, with a larger ``z``; flatten them to about a third of their height to let them lie.

    Fields:
        x, y: Centre of the middle sheet (px).
        w, h: Size of the whole stack (px), default 1100 by 780.
        depth: Height of one sheet on screen (px), default 0.24 w.
        spread: 0-1, from a pile to apart, default 1.
        lit: 0-1 per sheet, top first, default all 0.
        shown: 0-1 per sheet, default all 1; a sheet drops into place from above.
        threads: 0-1, faint lines that join the corners, default 1.
        colors: Default ``["white", "teal", "blue"]``: the task, the computation, the matter.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    half, deep, _, gap = _levels_shape(spec)
    pen = _Pen(kit, 0, 0, 1, float(spec.get("w", 1100)) / 1100)
    corners = np.array(_levels_points(spec)["corners"])
    lit, shown = ([_clip(v) for v in spec.get(k) or [d] * 3] for k, d in (("lit", 0), ("shown", 1)))
    colors = spec.get("colors") or ["white", "teal", "blue"]
    for k in (2, 1, 0):
        sheet = corners[k] - (0, 60 * (1 - _ease(shown[k])))
        pen.level = _ease(shown[k])
        if k < 2:
            tie = _clip(spec.get("threads", 1)) * min(shown[k], shown[k + 1])
            dots = [np.vstack([_at(_arr(sheet[c], corners[k + 1][c]), t) for t in (a, a + 0.03)]) for c in range(4) for a in np.linspace(0.02, 0.95, 14)]
            pen.line(dots, "grey", 3, -0.1, 0.8 * tie)
        pen.halo([sheet], colors[k], lit[k], 40)
        edge = np.vstack([sheet[3], sheet[2], sheet[1], sheet[1] + (0, 9), sheet[2] + (0, 9), sheet[3] + (0, 9)])
        pen.fill([edge], colors[k], -0.55)
        pen.fill([sheet], colors[k], -0.55, -0.72, edge=0, width=5, opacity=0.62 + 0.18 * lit[k])
        pen.fill([sheet], colors[k], 0, opacity=0.22 * lit[k])
        grid = [_arr(sheet[0] + (sheet[1] - sheet[0]) * q, sheet[3] + (sheet[2] - sheet[3]) * q) for q in np.linspace(0, 1, 9)[1:-1]]
        grid += [_arr(sheet[0] + (sheet[3] - sheet[0]) * q, sheet[1] + (sheet[2] - sheet[1]) * q) for q in (0.25, 0.5, 0.75)]
        pen.line(grid, colors[k], 2, -0.45, 0.35)
    pen.level = 1.0
    x, y = float(spec["x"]), float(spec["y"])
    gap = max(gap, float(spec.get("h", 780)) / 2 - deep) if "spread" in spec else gap
    rise = 60 if "shown" in spec else 0
    return pen.done((x - half - 24, y - gap - deep - 24 - rise, x + half + 24, y + gap + deep + 30))


# ---------------------------------------------------------------- attractor


def _hills(spec: dict) -> tuple[np.ndarray, np.ndarray]:
    """The landscape: x and height, both 0-1 (height 1 is the top)."""
    wells = spec.get("wells") or [[0.24, 0.55], [0.55, 0.95], [0.83, 0.7]]
    x = np.linspace(0, 1, 241)
    y = 0.62 + 0.5 * (2 * x - 1) ** 4
    for at, deep in wells:
        y = y - 0.6 * float(deep) * np.exp(-(((x - float(at)) / 0.085) ** 2))
    return x, y


@lru_cache(maxsize=64)
def _rolling(wells: tuple, start: float, aspect: float) -> np.ndarray:
    """Places (0-1 along x) of a ball with friction released at ``start``, evenly spaced in time until it rests."""
    x, y = _hills({"wells": [list(w) for w in wells] or None})
    slope = np.gradient(y * aspect, x)
    at, speed, out = float(np.clip(start, 0.01, 0.99)), 0.0, []
    for _ in range(4000):
        g = float(np.interp(at, x, slope))
        speed += (-1.1 * g / (1 + g * g) - 1.25 * speed) * 0.01
        at = float(np.clip(at + speed * 0.01, 0.01, 0.99))
        out.append(at)
    path = np.array(out)
    still = np.flatnonzero(np.abs(path - path[-1]) > 0.0015)
    return np.concatenate([[start], path[: still[-1] + 2 if len(still) else 2]])


def _rolls(spec: dict, rolls: np.ndarray) -> np.ndarray:
    """Centres of the ball in the landscape at several values of ``roll``, in canvas pixels."""
    w, h, r = float(spec.get("w", 1300)), float(spec.get("h", 560)), 0.028 * float(spec.get("w", 1300))
    track = _rolling(tuple(tuple(map(float, q)) for q in spec.get("wells") or ()), float(spec.get("start", 0.4)), h / w)
    at = np.interp(np.clip(rolls, 0, 1) * (len(track) - 1), np.arange(len(track)), track)
    xs, ys = _hills(spec)
    # the ball touches the ground without cutting into it, also where a valley is narrower than the ball
    lift = (h * ys + np.sqrt(np.maximum(r * r - ((xs - at[:, None]) * w) ** 2, 0)) - np.where(np.abs(xs - at[:, None]) * w < r, 0, 1e6)).max(1)
    return np.stack([float(spec["x"]) - w / 2 + w * at, float(spec["y"]) + h / 2 - lift], axis=1)


def _spiral(spec: dict, t: object) -> np.ndarray:
    """A damped turn in state space from ``start`` (a pair) to the rest point."""
    a = np.array(spec.get("start", [-0.85, 0.6]), dtype=float)
    t = np.asarray(t, dtype=float)
    fall, q = np.exp(-4.6 * t) * (1 - t**3), TAU * 2.6 * t
    c, s = np.cos(q), np.sin(q)
    return np.stack([fall * (a[0] * c - a[1] * s), fall * (a[0] * s + a[1] * c)], axis=-1)


def _attractor_points(spec: dict) -> dict:
    """``ball`` (its centre now), and ``wells`` (bottoms) for a landscape or ``rest`` for a phase portrait."""
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 1300)), float(spec.get("h", 560))
    if spec.get("kind", "landscape") == "phase":
        r, at = min(w, h) / 2, _spiral(spec, _clip(spec.get("roll", 0)))
        return {"ball": [x + r * at[0], y + r * at[1]], "rest": [x, y]}
    xs, ys = _hills(spec)
    low = np.flatnonzero((ys[1:-1] < ys[:-2]) & (ys[1:-1] <= ys[2:])) + 1
    return {"ball": _rolls(spec, np.array([float(spec.get("roll", 0))]))[0].tolist(),
            "wells": [[float(x - w / 2 + w * xs[i]), float(y + h / 2 - h * ys[i])] for i in low]}


def attractor(spec: dict, kit: Kit) -> m.Mobject:
    """Dynamics that come to rest: a ball rolling into a valley, or a state circling into its rest point.

    Fields:
        x, y: Centre (px).
        w, h: Size (px), default 1300 by 560.
        kind: ``landscape`` (default) or ``phase``, a phase portrait with flow arrows (square, side ``min(w, h)``).
        roll: 0-1, from the start to rest, default 0; ``ease: linear``, 3-6 s, for the true motion.
        start: Where it is let go: 0-1 along the landscape, default 0.4; ``[x, y]`` in -1 to 1 for ``phase``.
        wells: ``[place 0-1, depth 0-1]`` of each valley, default three.
        trail: 0-1, the path travelled so far, default 1.
        color: Default ``blue``.
        ball_color: Default ``white``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 1300)), float(spec.get("h", 560))
    color, ball, roll, trail = spec.get("color", "blue"), spec.get("ball_color", "white"), _clip(spec.get("roll", 0)), _clip(spec.get("trail", 1))
    spot = np.array(_attractor_points(spec)["ball"])
    if spec.get("kind", "landscape") == "phase":
        r = min(w, h) / 2
        pen = _Pen(kit, x, y, r, r / 420)
        pen.line([_arr((-1.04, 0), (1.04, 0)), _arr((0, -1.04), (0, 1.04))], "grey", 3, -0.35)
        side = np.linspace(-0.9, 0.9, 10)
        for band in range(5):
            shafts, tips = [], []
            for p in (np.array([a, b]) for a in side for b in side):
                far = float(np.hypot(*p))
                if int(min(far / 1.28 * 5, 4)) != band:
                    continue
                v = np.array([-0.3 * p[0] - 1.05 * p[1], 1.05 * p[0] - 0.3 * p[1]])
                v = v / np.hypot(*v) * (0.05 + 0.055 * min(far, 1))
                n = np.array([-v[1], v[0]])
                shafts.append(_arr(p - v, p + 0.3 * v))
                tips.append(_arr(p + v, p + 0.25 * v + 0.33 * n, p + 0.25 * v - 0.33 * n))
            pen.line(shafts, color, 4, -0.6 + 0.1 * band)
            pen.fill(tips, color, -0.6 + 0.1 * band)
        if roll > 0:
            pen.line([_spiral(spec, np.linspace(0, roll, 140))], ball, 5, 0, 0.75 * trail)
        pen.glow(0, 0, 0.13, color, 1.0)
        pen.fill([_circle(0, 0, 0.024, n=24)], color, 0.4)
        pen.glow(*_spiral(spec, roll), 0.11, ball, 0.7)
        pen.fill([_circle(*_spiral(spec, roll), 0.036, n=32)], ball, 0)
        return pen.done((-1.06, -1.06, 1.06, 1.06))
    pen = _Pen(kit, 0, 0, 1, w / 1300)
    xs, ys = _hills(spec)
    ground = np.stack([x - w / 2 + w * xs, y + h / 2 - h * ys], axis=1)
    base = y + h / 2 + 0.05 * h
    pen.fill([np.vstack([ground, [[x + w / 2, base], [x - w / 2, base]]])], color, -0.5, -0.88)
    # contour lines that follow the hills, fainter with depth
    for k in range(1, 5):
        deeper = ground + (0, 0.085 * h * k)
        flat = np.stack([deeper[:, 0], np.minimum(deeper[:, 1] + 0.12 * k * (base - deeper[:, 1]), base)], axis=1)
        pen.line([flat], color, 2.5, -0.42 - 0.1 * k)
    pen.line([ground], color, 7, 0.1)
    r = 0.028 * w
    if roll > 0 and trail > 0:
        pen.line([_rolls(spec, np.linspace(0, roll, 60))], ball, 5, -0.1, 0.55 * trail)
    pen.glow(*spot, 2.2 * r, ball, 0.5)
    pen.fill([_circle(*spot, r, n=44)], ball, -0.12, edge=0, width=4)
    pen.fill([_circle(spot[0] - 0.3 * r, spot[1] - 0.32 * r, 0.24 * r, n=18)], ball, 0)
    return pen.done((x - w / 2, y - 0.62 * h, x + w / 2, base))


# ---------------------------------------------------------------- places to attach things to


def points(spec: dict) -> dict:
    """Canvas points of the parts of any component of this module, for labels, arrows and other objects.

    Args:
        spec: The layout entry, with its ``name`` (``devices:frog`` or ``frog``) and its current field values.

    Returns:
        Named ``[x, y]`` points, or lists of them, in canvas pixels; the names are in the docstring of ``_<name>_points``.

    Raises:
        ValueError: If the module has no such component.
    """
    name = str(spec["name"]).split(":")[-1]
    find = globals().get(f"_{name}_points")
    if find is None:
        raise ValueError(f"devices has no component {name!r}")
    return find(spec)
