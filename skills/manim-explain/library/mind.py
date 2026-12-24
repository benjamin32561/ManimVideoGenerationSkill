"""Shape library: the recurring cast of "Four Seconds", always drawn the same.

Dana, the machine beside her, the rose and its thorn, the garden they meet in, Dana's head cut open,
and the octopus. Every component is ``name(spec, kit) -> Mobject`` in canvas pixels (y down) and
palette tokens, and places itself; every numeric field may be tweened. ``points(spec)`` gives the
places other drawings attach to (fingertip, head, lamp, bloom, thorn and so on).

Figures are drawn in their own units: a standing figure is 1000 tall with its feet at (0, 0), and it
faces +x. A ``_Pen`` carries them to the canvas.
"""

from functools import lru_cache

import manimgx as m
import numpy as np
import pathops
from explain.objects import Kit

KAPPA = 0.5522847498
SHOULDER = np.array([-6.0, -762.0])
UPPER_ARM, FOREARM, HAND = 170.0, 152.0, 112.0
HIP_Y, THIGH, SHIN, ANKLE_Y = -474.0, 225.0, 219.0, -34.0
STRIDE = 92.0
HEAD_AT, HEAD_SCALE = np.array([14.0, -906.0]), 0.79
LAMP = (-22.0, -128.0)
CYCLE = 2 * STRIDE / 0.6 / 1000


# ---------------------------------------------------------------- numbers and colours


def _ease(t: float, start: float = 0.0, end: float = 1.0) -> float:
    """Smoothstep of ``t`` between ``start`` and ``end`` (0 before, 1 after)."""
    u = min(max((float(t) - start) / (end - start), 0.0), 1.0)
    return u * u * (3 - 2 * u)


def _unit(spec: dict, field: str, default: float = 0.0) -> float:
    """A field limited to 0-1."""
    return float(min(max(float(spec.get(field, default)), 0.0), 1.0))


@lru_cache(4096)
def _mix(a: str, b: str, t: float) -> str:
    """Mix two hex colours."""
    ca, cb = ([int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb, strict=True))


def _dark(color: str, amount: float) -> str:
    """A colour mixed toward black."""
    return _mix(color, "#000000", round(amount, 3))


def _light(color: str, amount: float) -> str:
    """A colour mixed toward white."""
    return _mix(color, "#FFFFFF", round(amount, 3))


# ---------------------------------------------------------------- paths


def _arr(points: list | np.ndarray) -> np.ndarray:
    """Points as a float array."""
    return np.asarray(points, dtype=float)


def _smooth(points: list | np.ndarray, closed: bool = False, corners: tuple[int, ...] = ()) -> np.ndarray:
    """Cubic Bezier control points of a smooth curve through ``points``.

    Args:
        points: ``(n, 2)`` points.
        closed: Join the end to the start.
        corners: Indices of points where the line may turn sharply.

    Returns:
        ``(4k, 2)`` control points.
    """
    p = _arr(points)
    if closed:
        before, after = np.roll(p, 1, 0), np.roll(p, -1, 0)
    else:
        before, after = np.vstack([p[:1], p[:-1]]), np.vstack([p[1:], p[-1:]])
    way = after - before
    way = way / np.maximum(np.hypot(way[:, 0], way[:, 1]), 1e-9)[:, None]
    a, b = (p, after) if closed else (p[:-1], p[1:])
    ways_a, ways_b = (way, np.roll(way, -1, 0)) if closed else (way[:-1], way[1:])
    chord = b - a
    length = np.hypot(chord[:, 0], chord[:, 1])[:, None]
    straight = chord / np.maximum(length, 1e-9)
    if corners:
        sharp = np.zeros((len(p), 1), dtype=bool)
        sharp[list(corners)] = True
        ways_a = np.where(sharp if closed else sharp[:-1], straight, ways_a)
        ways_b = np.where(np.roll(sharp, -1, 0) if closed else sharp[1:], straight, ways_b)
    return np.stack([a, a + ways_a * length * 0.36, b - ways_b * length * 0.36, b], axis=1).reshape(-1, 2)


def _corners(points: list | np.ndarray, closed: bool = False) -> np.ndarray:
    """Bezier control points of a polyline."""
    p = _arr(points)
    if closed:
        p = np.vstack([p, p[:1]])
    a, b = p[:-1], p[1:]
    return np.stack([a, a + (b - a) / 3, a + 2 * (b - a) / 3, b], axis=1).reshape(-1, 2)


def _oval(cx: float, cy: float, rx: float, ry: float | None = None, turn: float = 0.0) -> np.ndarray:
    """Bezier control points of an ellipse turned by ``turn`` radians."""
    k = KAPPA
    ring = np.array([[1, 0], [1, k], [k, 1], [0, 1], [0, 1], [-k, 1], [-1, k], [-1, 0],
                     [-1, 0], [-1, -k], [-k, -1], [0, -1], [0, -1], [k, -1], [1, -k], [1, 0]], dtype=float)
    ring = ring * [rx, rx if ry is None else ry]
    return ring @ _turn(turn).T + [cx, cy]


def _box(x0: float, y0: float, x1: float, y1: float, r: float) -> np.ndarray:
    """Bezier control points of a rounded rectangle."""
    k = r * (1 - KAPPA)
    parts = []
    for corner in ([[x1 - r, y0], [x1 - k, y0], [x1, y0 + k], [x1, y0 + r]],
                   [[x1, y1 - r], [x1, y1 - k], [x1 - k, y1], [x1 - r, y1]],
                   [[x0 + r, y1], [x0 + k, y1], [x0, y1 - k], [x0, y1 - r]],
                   [[x0, y0 + r], [x0, y0 + k], [x0 + k, y0], [x0 + r, y0]]):
        if parts:
            parts.append(_corners([parts[-1][-1], corner[0]]))
        parts.append(_arr(corner))
    parts.append(_corners([parts[-1][-1], parts[0][0]]))
    return np.concatenate(parts)


def _turn(angle: float) -> np.ndarray:
    """Rotation matrix (y down: positive is clockwise on screen)."""
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, -s], [s, c]])


def _way(degrees: float) -> np.ndarray:
    """Unit vector of a limb angle: 0 hangs down, 90 points ahead, 180 up."""
    a = np.radians(degrees)
    return np.array([np.sin(a), np.cos(a)])


class _Pen:
    """Draws in a figure's own units: an affine map to canvas pixels, an opacity and a line width.

    Args:
        kit: Unit conversion and colours.
        matrix: 2 x 2 map from figure units to pixels.
        origin: Canvas position of the figure's origin (px).
        line: Normal line width (px).
        opacity: Opacity of everything drawn.
    """

    def __init__(self, kit: Kit, matrix: np.ndarray, origin: np.ndarray, line: float, opacity: float = 1.0) -> None:
        """Keep the map and the look."""
        self.kit, self.matrix, self.origin = kit, matrix, _arr(origin)
        self.line, self.opacity = line, opacity
        canvas = kit.style.canvas
        self.half = np.array([canvas.width / 2, canvas.height / 2])

    def sub(self, matrix: np.ndarray, origin: np.ndarray, line: float | None = None) -> "_Pen":
        """A pen for a part with its own units, placed inside this one's."""
        return _Pen(self.kit, self.matrix @ matrix, self.px(origin), line or self.line, self.opacity)

    def px(self, points: list | np.ndarray) -> np.ndarray:
        """Figure points to canvas pixels."""
        return _arr(points) @ self.matrix.T + self.origin

    def back(self, point: list | np.ndarray) -> np.ndarray:
        """A canvas point to figure units."""
        return np.linalg.solve(self.matrix, _arr(point) - self.origin)

    def draw(self, curves: np.ndarray | list[np.ndarray], fill: str | None = None, stroke: str | None = None,
             width: float = 1.0, opacity: float = 1.0, stroke_opacity: float | None = None) -> m.VMobject:
        """One mobject from Bezier control points in figure units.

        Args:
            curves: Control points, or several subpaths of them.
            fill: Hex colour or None.
            stroke: Hex colour or None.
            width: Line width as a share of the pen's (at least 2 px).
            opacity: Fill opacity.
            stroke_opacity: Defaults to ``opacity``.

        Returns:
            The mobject.
        """
        pts = self.px(np.concatenate(curves) if isinstance(curves, list) else curves)
        scene = np.zeros((len(pts), 3))
        scene[:, :2] = (pts - self.half) / self.kit.px_per_unit * [1, -1]
        line = opacity if stroke_opacity is None else stroke_opacity
        mob = m.VMobject(fill_color=fill or m.BLACK, fill_opacity=opacity * self.opacity if fill else 0.0,
                         stroke_color=stroke or m.BLACK,
                         stroke_width=self.kit.stroke(max(self.line * width, 2.0)) if stroke else 0.0,
                         stroke_opacity=line * self.opacity if stroke else 0.0)
        mob.set_points(scene)
        return mob


def _limb(a: np.ndarray, b: np.ndarray, c: np.ndarray, wa: float, wb: float, wc: float,
          swell: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """The two sides of a bending limb, from ``a`` over the joint ``b`` to ``c``.

    Args:
        a: Start joint.
        b: Middle joint.
        c: End joint.
        wa: Half width at ``a``.
        wb: Half width at ``b``.
        wc: Half width at ``c``.
        swell: Extra half width in the middle of the second part (a calf).

    Returns:
        Two point lists running from ``a`` to ``c``.
    """
    d1, d2 = (b - a) / max(np.hypot(*(b - a)), 1e-9), (c - b) / max(np.hypot(*(c - b)), 1e-9)
    n1, n2 = np.array([d1[1], -d1[0]]), np.array([d2[1], -d2[0]])
    nb = (n1 + n2) / max(np.hypot(*(n1 + n2)), 1e-9)
    bend = float(np.arctan2(d1[0] * d2[1] - d1[1] * d2[0], d1 @ d2))
    sides = []
    for s in (1.0, -1.0):
        start = [a + s * n1 * wa, a + (b - a) * 0.5 + s * n1 * (wa + wb) * 0.5]
        end = [b + (c - b) * 0.42 + s * n2 * (wb * 0.55 + wc * 0.45 + swell * (1.0 if s > 0 else 0.35)), c + s * n2 * wc]
        if s * bend > 0:
            joint = [b - d1 * wb * 0.7 + s * n1 * wb, b + s * nb * wb * 1.02, b + d2 * wb * 0.7 + s * n2 * wb]
        else:
            gap = wb * (np.tan(min(abs(bend), 2.6) / 2) + 0.35)
            joint = [b - d1 * gap + s * n1 * wb, b + d2 * gap + s * n2 * wb]
            if abs(bend) > 0.9:
                start, end = start[:1], end[1:]
        sides.append(_arr([*start, *joint, *end]))
    return sides[0], sides[1]


def _two_links(start: np.ndarray, goal: np.ndarray, l1: float, l2: float) -> tuple[float, float]:
    """Limb angles (degrees) that put the end of two links at ``goal``, elbow behind and below.

    A goal out of range is approached along a straight limb.
    """
    gap = goal - start
    far = float(np.clip(np.hypot(*gap), abs(l1 - l2) + 1e-3, (l1 + l2) * 0.9995))
    base = np.arctan2(gap[0], gap[1])
    at_start = np.arccos(np.clip((l1 ** 2 + far ** 2 - l2 ** 2) / (2 * l1 * far), -1, 1))
    at_end = np.arccos(np.clip((l2 ** 2 + far ** 2 - l1 ** 2) / (2 * l2 * far), -1, 1))
    return float(np.degrees(base - at_start)), float(np.degrees(base + at_end))


# ---------------------------------------------------------------- the pose both figures share


def _stand(spec: dict, kit: Kit) -> _Pen:
    """The pen of a standing figure: ``x``, ``y`` under its feet, ``h`` tall, facing left or right."""
    s = float(spec.get("h", 640.0)) / 1000
    way = -1.0 if spec.get("facing", "right") == "left" else 1.0
    return _Pen(kit, np.array([[s * way, 0.0], [0.0, s]]), np.array([spec["x"], spec["y"]], dtype=float),
                float(np.clip(6.2 * s, 2.0, 7.0)), _unit(spec, "opacity", 1.0))


def _tilt(points: np.ndarray, lean: float) -> np.ndarray:
    """Lean the body forward by ``lean`` degrees, bending over the hips."""
    p = _arr(points)
    if lean == 0:
        return p
    share = np.clip((-470.0 - p[..., 1]) / 200.0, 0.0, 1.0)
    angle = np.radians(lean) * share * share * (3 - 2 * share)
    dx, dy = p[..., 0], p[..., 1] + 500.0
    return np.stack([dx * np.cos(angle) - dy * np.sin(angle), dx * np.sin(angle) + dy * np.cos(angle) - 500.0], axis=-1)


def _arm(spec: dict, pen: _Pen) -> dict:
    """Joints of the arm: hanging, reaching for ``target``, pulled back.

    The three poses are blended as joint angles, so the hand swings on arcs and the elbow bends.

    Args:
        spec: ``target``, ``reach``, ``withdraw``, ``lean``, ``walk``, ``stride``.
        pen: The figure's pen.

    Returns:
        ``shoulder``, ``elbow``, ``wrist``, ``tip`` in figure units, ``hand`` (its angle), ``point`` (0-1, how
        far the index finger is out).
    """
    shoulder = _tilt(SHOULDER, float(spec.get("lean", 0.0)))
    swing = -np.cos(2 * np.pi * float(spec.get("walk", 0.0))) * _unit(spec, "stride") * 24
    rest = np.array([-5.0 + swing, 9.0 + swing * 1.15 + abs(swing) * 0.3, 12.0 + swing])
    reach, back = _unit(spec, "reach"), _unit(spec, "withdraw")
    angles = rest
    if reach > 0:
        goal = pen.back(spec["target"]) if "target" in spec else shoulder + [330.0, 20.0]
        gap = goal - shoulder
        hand = float(np.degrees(np.arctan2(gap[0], gap[1]))) + 8.0
        upper, fore = _two_links(shoulder, goal - HAND * _way(hand), UPPER_ARM, FOREARM)
        lift = reach + 0.10 * np.sin(np.pi * reach) * np.array([-1.0, 1.0, 0.4])
        angles = rest + (np.array([upper, fore, hand]) - rest) * lift
    angles = angles + (np.array([-7.0, 128.0, 168.0]) - angles) * np.array([1 - (1 - back) ** 2.2, back ** 1.7, back ** 1.7])
    elbow = shoulder + UPPER_ARM * _way(angles[0])
    wrist = elbow + FOREARM * _way(angles[1])
    return {"shoulder": shoulder, "elbow": elbow, "wrist": wrist, "tip": wrist + HAND * _way(angles[2]),
            "hand": float(angles[2]), "point": max(_ease(reach, 0.1, 0.7), _ease(back, 0.0, 0.5))}


def _mark(pen: _Pen, tip: np.ndarray, way: np.ndarray, prick: float, color: str) -> list[m.VMobject]:
    """The prick: a red bead on the fingertip and short rays around it."""
    if prick <= 0:
        return []
    side = np.array([way[1], -way[0]])
    k = float(np.clip(1.4 / abs(np.linalg.det(pen.matrix)) ** 0.5, 0.4, 1.0))
    rays = []
    for angle in (-100, -50, 0, 50, 100):
        ray = way * np.cos(np.radians(angle)) + side * np.sin(np.radians(angle))
        rays.append(_corners([tip + ray * (20 + 6 * prick) * k, tip + ray * (22 + 30 * prick) * k]))
    return [pen.draw(_oval(*tip, (16 * prick + 8) * k), color, opacity=0.25 * prick),
            pen.draw(_oval(*tip, (4 + 6 * prick) * k), color, opacity=min(1.0, prick * 3)),
            pen.draw(rays, stroke=color, width=0.9, opacity=prick)]


# ---------------------------------------------------------------- Dana's head, in units where chin to crown is 200


def _pair(profile: list, front: list, t: float) -> np.ndarray:
    """Points between their side-view and three-quarter positions."""
    a = _arr(profile)
    return a + (_arr(front) - a) * t


FACE = ([[40, -88], [58, -62], [64, -36], [60, -13], [67, 3], [79, 19], [76, 28], [64, 34], [69, 45], [63, 51.5], [67, 59],
         [60, 68], [62, 81], [50, 95], [22, 89], [-12, 70], [-26, 45], [-28, 0], [-30, -60], [0, -95]],
        [[40, -88], [56, -56], [58, -30], [53, -11], [56, 4], [58, 17], [57, 28], [55, 36], [52, 46], [50, 53], [47, 61],
         [43, 69], [35, 84], [16, 97], [-14, 89], [-43, 66], [-56, 36], [-60, 0], [-55, -60], [0, -98]])
NOSE = ([[67, 3], [74, 12], [79, 19], [76, 28], [64, 34]], [[37, 5], [42, 13], [47, 22], [43, 29], [34, 30]])
HAIR = ([[47, -80], [32, -64], [16, -48], [4, -28], [0, -10], [-14, -14], [-28, -4], [-32, 22], [-42, 46], [-58, 40], [-80, 12],
         [-92, -30], [-84, -74], [-50, -106], [-6, -118], [24, -113], [44, -98]],
        [[54, -64], [44, -77], [22, -88], [-4, -68], [-26, -44], [-40, -18], [-50, -10], [-60, 6], [-64, 34], [-76, 26], [-86, 2],
         [-91, -38], [-80, -82], [-46, -111], [0, -120], [34, -109], [52, -88]])
STRANDS = [([[38, -92], [0, -92], [-46, -74], [-80, -62]], [[22, -90], [-14, -96], [-46, -96], [-70, -88]]),
           ([[22, -56], [-14, -56], [-50, -54], [-82, -52]], [[2, -72], [-30, -72], [-58, -72], [-78, -66]]),
           ([[4, -22], [-28, -26], [-58, -34], [-84, -42]], [[-30, -36], [-52, -40], [-70, -44], [-84, -46]])]


def _head(pen: _Pen, look: dict, spec: dict, hole: np.ndarray | None = None,
          strands: float = 1.0) -> list[m.VMobject]:
    """Dana's head without the neck.

    Args:
        pen: A pen in head units (origin at the centre of the head).
        look: Hex colours ``line``, ``skin``, ``hair``, ``dark``.
        spec: ``turn``, ``gaze``, ``wince``.
        hole: A closed path to cut out of the face and the hair.
        strands: Opacity of the lines in the hair.

    Returns:
        The parts, back to front.
    """
    t, wince = _unit(spec, "turn"), _unit(spec, "wince")
    gx, gy = (float(np.clip(g, -1, 1)) for g in spec.get("gaze", [0.0, 0.0]))
    big = abs(np.linalg.det(pen.matrix)) ** 0.5 * 200
    line, parts = look["line"], []
    bx, by = _pair([-74, -108], [-46, -124], t)
    parts.append(pen.draw(_oval(bx, by, 36, 33, -0.5), look["hair"], line))
    if big > 90:
        parts.append(pen.draw(_smooth([[bx + 12, by + 22], [bx - 16, by + 14], [bx - 20, by - 10], [bx + 2, by - 20],
                                       [bx + 14, by - 4], [bx + 2, by + 6]]), stroke=line, width=0.6, opacity=0.6))
    face, cap = _smooth(_pair(*FACE, t), True), _smooth(_pair(*HAIR, t), True, (0, 8))
    if hole is not None:
        face, cap = _cut(face, hole), _cut(cap, hole)
    parts.append(pen.draw(face, look["skin"], line))
    # ear
    ex, ey = _pair([-13, 10], [-52, 14], t)
    parts.append(pen.draw(_smooth([[ex + 9, ey - 12], [ex, ey - 19], [ex - 11, ey - 10], [ex - 9, ey + 6], [ex - 1, ey + 18],
                                   [ex + 6, ey + 10]]), look["skin"], line, 0.8))
    if big > 200:
        parts.append(pen.draw(_smooth([[ex + 2, ey - 10], [ex - 5, ey - 7], [ex - 3, ey + 4], [ex + 1, ey + 8]]), stroke=line,
                              width=0.6, opacity=0.6))
    if t > 0:
        parts.append(pen.draw(_smooth(_pair(*NOSE, t)), stroke=line, width=0.8, opacity=_ease(t, 0.0, 0.3)))
    # eyes and brows
    open_ = 1 - _ease(wince) * 0.97
    eyes = [(_pair([42, -5], [6, -3], t), 11 + 4 * t, 1.0), (_pair([64, -5], [42, -4], t), 2 + 6.5 * t, _ease(t, 0.3, 0.7))]
    for i, ((cx, cy), w, shown) in enumerate(eyes):
        if shown <= 0:
            continue
        top = 10 * open_
        drop = 3.5 * wince
        lid = [[cx - w, cy + 3 - 2 * wince], [cx - w * 0.45, cy - top * 0.72 + drop], [cx + w * 0.25, cy - top + drop],
               [cx + w, cy - 1 + 3 * wince]]
        ix, iy = cx + 1.5 + gx * w * 0.38, cy - 2.4 * open_ + gy * 3 + drop
        seen = shown * _ease(open_, 0.05, 0.3)
        parts.append(pen.draw(_oval(ix, iy, 7.6 * (0.7 + 0.3 * t), 7.6 * open_ + 0.2), look["dark"], opacity=seen))
        if big > 90:
            parts.append(pen.draw(_oval(ix + 2.2, iy - 2.6 * open_, 2.0, 2.0 * open_ + 0.1), line, opacity=seen))
        parts.append(pen.draw(_smooth(lid), stroke=line, width=1.15, opacity=shown))
        inner = 9 * wince
        brow = [[cx - w * 1.15, cy - 21 - 3 * wince], [cx, cy - 27 + 4 * wince], [cx + w * 1.05, cy - 22 + inner]]
        if i == 1:
            brow = [[cx - w * 1.1, cy - 21 + inner], [cx, cy - 26 + 4 * wince], [cx + w * 0.9, cy - 20 - 2 * wince]]
        elif t > 0:
            brow[2][1] = cy - 22 + inner
        parts.append(pen.draw(_smooth(brow), stroke=line, width=1.0, opacity=shown))
        if i == 0 and wince > 0 and big > 90:
            x = cx - w - 5
            parts.append(pen.draw([_corners([[x, cy], [x - 9, cy - 5]]), _corners([[x, cy + 4], [x - 9, cy + 6]])], stroke=line,
                                  width=0.6, opacity=wince * 0.8))
    # mouth
    lips = _pair([[64, 53], [55, 54.5], [44, 51]], [[41, 55], [26, 57.5], [9, 53]], t)
    lips[2] += [-3 * wince, 5 * wince]
    lips[1] += [0, -3 * wince]
    gap = 9 * wince
    under = lips[::-1] + [0, gap]
    under[0] -= [0, gap * 0.8]
    under[2] -= [0, gap * 0.4]
    if wince > 0.05:
        parts.append(pen.draw(_smooth([lips[0], lips[1], lips[2], under[1]], True, (0, 2)), look["dark"], line, 0.8))
    else:
        parts.append(pen.draw(_smooth(lips), stroke=line, width=0.9))
    parts.append(pen.draw(cap, look["hair"], line))
    if big > 90 and strands > 0:
        parts.append(pen.draw([_smooth(_pair(a, b, t)) for a, b in STRANDS], stroke=line, width=0.6, opacity=0.5 * strands))
    return parts


# ---------------------------------------------------------------- Dana


def _dana_look(kit: Kit, color: str) -> dict:
    """Hex colours of Dana's parts, all tints of her line colour."""
    line = kit.color(color)
    return {"line": line, "skin": _dark(line, 0.62), "dress": _dark(line, 0.84), "shade": _dark(line, 0.91),
            "sleeve": _dark(line, 0.80), "hair": _dark(line, 0.82), "far": _dark(line, 0.78), "dark": _dark(line, 0.95),
            "shoe": _dark(line, 0.55)}


def _dana_pen(spec: dict, kit: Kit) -> _Pen:
    """The pen of Dana, standing on (x, y) or, as a bust, with her head centred there."""
    if spec.get("view", "full") != "bust":
        return _stand(spec, kit)
    s = float(spec.get("h", 480.0)) / (200 * HEAD_SCALE)
    way = -1.0 if spec.get("facing", "right") == "left" else 1.0
    origin = np.array([spec["x"], spec["y"]], dtype=float) - HEAD_AT * [s * way, s]
    return _Pen(kit, np.array([[s * way, 0.0], [0.0, s]]), origin, float(np.clip(6.2 * s, 2.0, 7.0)), _unit(spec, "opacity", 1.0))


def _step(phase: float, stride: float, rest: float) -> tuple[np.ndarray, float]:
    """Ankle position and foot angle (degrees) of one leg at a walking phase."""
    p = phase % 1.0
    if p < 0.6:
        u = p / 0.6
        x, lift = STRIDE * (1 - 2 * u), 0.0
        foot = -16 * (1 - _ease(u, 0.0, 0.2)) + 34 * _ease(u, 0.7, 1.0)
    else:
        u = (p - 0.6) / 0.4
        x, lift = STRIDE * (-1 + 2 * _ease(u)), 34 * np.sin(np.pi * u) ** 0.8
        foot = 34 * (1 - _ease(u, 0.0, 0.6)) - 16 * _ease(u, 0.6, 1.0)
    heel = 0.45 * max(foot, 0.0)
    return np.array([rest + (x - rest) * stride, ANKLE_Y - stride * (lift + heel)]), foot * stride


def _leg(pen: _Pen, look: dict, hip: np.ndarray, ankle: np.ndarray, foot: float, skin: str) -> tuple[list, np.ndarray]:
    """One bare leg from under the skirt to a flat shoe; also returns the knee."""
    upper, _ = _two_links(hip, ankle, THIGH, SHIN)
    # knees bend forward: mirror the elbow solution about the hip-ankle line
    gap = ankle - hip
    base = np.degrees(np.arctan2(gap[0], gap[1]))
    knee = hip + THIGH * _way(2 * base - upper)
    way = (ankle - knee) / max(np.hypot(*(ankle - knee)), 1e-9)
    top = knee - (knee - hip) / THIGH * 40
    n = np.array([way[1], -way[0]])
    calf = [top + n * 28, knee + n * 25, knee + way * 78 + n * 24, ankle - way * 28 + n * 12.5, ankle + n * 13 + way * 10,
            ankle - n * 13 + way * 10, ankle - way * 28 - n * 12.5, knee + way * 80 - n * 27, knee - n * 23, top - n * 26]
    shoe = _smooth([[-22, -4], [-25, 20], [-20, 33], [20, 33], [66, 34], [86, 31], [84, 20], [58, 8], [30, 0], [14, -10], [4, 2],
                    [-10, 2]], True, (1, 2))
    mat = _turn(np.radians(foot))
    return [pen.draw(_smooth(calf), skin, look["line"]),
            pen.draw(shoe @ mat.T + ankle, look["shoe"], look["line"], 0.9)], knee


HAND_REST = [[0, -14], [26, -19], [52, -18], [74, -12], [92, -4], [104, 5], [100, 13], [84, 14], [78, 17], [62, 20], [40, 20],
             [18, 16], [0, 13]]
HAND_POINT = [[0, -14], [26, -20], [50, -20], [74, -12], [96, -8], [111, -4], [111, 4], [92, 6], [68, 7], [70, 22], [50, 30],
              [22, 22], [0, 13]]


def _hand(pen: _Pen, look: dict, arm: dict, fill: str) -> list[m.VMobject]:
    """A hand from relaxed to pointing, at the end of an arm."""
    way = _way(arm["hand"])
    # hand units: x along the hand, y toward the palm
    mat = np.stack([way, np.array([-way[1], way[0]])], axis=1)
    q = pen.sub(mat, arm["wrist"])
    p = arm["point"]
    out = [q.draw(_smooth(_pair(HAND_REST, HAND_POINT, p), True, (0, 12)), fill, look["line"], 0.9)]
    thumb = _pair([[20, 4], [40, 14], [60, 20], [66, 25], [58, 29], [38, 25], [20, 18]],
                  [[18, 2], [38, 4], [56, 10], [62, 16], [55, 20], [36, 17], [18, 14]], p)
    out.append(q.draw(_smooth(thumb), fill, look["line"], 0.75))
    return out


def _sleeve(pen: _Pen, look: dict, arm: dict, fill: str) -> list[m.VMobject]:
    """A long sleeve from the shoulder to the wrist, open where it meets the body."""
    end = arm["wrist"] + (arm["wrist"] - arm["elbow"]) / FOREARM * 4
    left, right = _limb(arm["shoulder"], arm["elbow"], end, 33, 24, 18)
    cap = arm["shoulder"] - (arm["elbow"] - arm["shoulder"]) / UPPER_ARM * 30
    body = _smooth([*left, *right[::-1], cap], True, (len(left) - 1, len(left)))
    return [pen.draw(body, fill), pen.draw(_smooth([cap, *left, *right[::-1]], False, (len(left), len(left) + 1)), stroke=look["line"])]


@lru_cache(8)
def _ghost(walk: float) -> np.ndarray:
    """Dana's walking silhouette (bun, head, dress, legs) as overlapping filled paths, in figure units."""
    head = [_oval(-74, -108, 36, 33), _smooth(FACE[0], True), _smooth(HAIR[0], True)]
    parts = [c * HEAD_SCALE + HEAD_AT for c in head]
    parts.append(_smooth([[24, -860], [26, -800], [58, -712], [39, -596], [60, -420], [92, -262], [-86, -262], [-72, -430],
                          [-35, -598], [-52, -760], [-34, -870]], True, (5, 6)))
    for phase, rest in ((walk + 0.5, 16.0), (walk, -14.0)):
        ankle, _ = _step(phase, 1.0, rest)
        hip = np.array([0.0, -300.0])
        n = np.array([1.0, 0.0])
        parts.append(_smooth([hip - n * 26, ankle - n * 14, ankle + [-22, 32], ankle + [74, 33], ankle + n * 14, hip + n * 26], True,
                             (2, 3)))
    return np.concatenate([c if _area(c) > 0 else c[::-1] for c in parts])


def _area(curve: np.ndarray) -> float:
    """Signed area of a closed path (its winding)."""
    x, y = curve[:, 0], curve[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _history(pen: _Pen, look: dict, amount: float, length: float, count: int = 7) -> list[m.VMobject]:
    """A fading trail of her earlier selves, smaller (younger) the further back they are."""
    parts = []
    for i in range(count, 0, -1):
        share = i / count
        shown = _ease(amount * (count + 1), i - 0.5, i + 1.0)
        if shown <= 0:
            continue
        size = 1.0 - 0.62 * share ** 1.3
        x = -length * (share ** 0.85) * (0.75 + 0.25 * _ease(amount))
        parts.append(pen.draw(_ghost(0.12 * i) * size + [x, 0], _dark(look["line"], 0.62 + 0.28 * share), opacity=shown))
    return parts


def dana(spec: dict, kit: Kit) -> m.Mobject:
    """Dana, the woman of the series: a bun, a plain dress, one calm outline.

    She faces the rose in side view and can turn her head toward us. For a close-up of the head and
    shoulders set ``view`` to ``bust``.

    Fields:
        x, y: The ground under her feet (px); in a ``bust``, the centre of her head.
        h: Her height (px), default 640; in a ``bust``, chin to crown.
        view: ``full`` (default) or ``bust`` (cut below the chest; the arm shows only while it acts).
        facing: ``right`` (default) or ``left``.
        walk: Step phase in cycles, default 0; she covers 0.307 ``h`` per cycle.
        stride: 0-1, standing to full steps, default 0.
        turn: 0-1, head from side view to three-quarter toward us, default 0.
        nod: Head tilt in degrees, down positive, default 0.
        gaze: ``[across, down]``, each -1 to 1, default ``[0, 0]``.
        lean: Body lean in degrees, forward positive, default 0.
        target: ``[x, y]`` the fingertip goes to (px).
        reach: 0-1, arm from hanging to the target, default 0.
        withdraw: 0-1, arm pulled back to the chest, finger up, default 0.
        prick: 0-1, red flash at the fingertip, default 0.
        wince: 0-1, calm to wincing, default 0.
        history: 0-1, a trail of her earlier selves behind her, default 0.
        history_length: Length of the trail in heights, default 0.9.
        color: Palette token of the outline; the fills are dark tints of it. Default ``grey_light``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the figure.
    """
    pen, bust = _dana_pen(spec, kit), spec.get("view", "full") == "bust"
    look = _dana_look(kit, spec.get("color", "grey_light"))
    lean, stride, walk = float(spec.get("lean", 0.0)), _unit(spec, "stride"), float(spec.get("walk", 0.0))
    arm = _arm(spec, pen)
    past = _unit(spec, "history")
    parts = _history(pen, look, past, 1000 * float(spec.get("history_length", 0.9))) if past > 0 else []
    # far arm
    swing = np.cos(2 * np.pi * walk) * stride * 24
    s = _tilt(SHOULDER + [8.0, 2.0], lean)
    elbow = s + UPPER_ARM * _way(-6 + swing)
    wrist = elbow + FOREARM * _way(6 + swing * 1.15 + abs(swing) * 0.3)
    far = {"shoulder": s, "elbow": elbow, "wrist": wrist, "hand": 16 + swing, "point": 0.0}
    if not bust:
        parts += [*_hand(pen, look, far, look["far"])[:1], *_sleeve(pen, look, far, look["shade"])]
    # legs
    bob = (10.0 - 5.0 * np.cos(4 * np.pi * walk)) * stride
    knees = []
    for phase, rest, skin in ((walk + 0.5, 16.0, look["far"]), (walk, -14.0, look["skin"])):
        ankle, foot = _step(phase, stride, rest)
        leg, knee = _leg(pen, look, np.array([rest * 0.4, HIP_Y + bob]), ankle, foot, skin)
        parts += [] if bust else leg
        knees.append(knee)
    # head and neck
    nod = np.radians(float(spec.get("nod", 0.0)) + lean * 0.4)
    neck = _tilt(HEAD_AT + [-14.0, 60.0], lean)
    mat = _turn(nod) * HEAD_SCALE
    head = pen.sub(mat, neck + _turn(nod) @ np.array([14.0, -60.0]), pen.line * 0.95)
    t = _unit(spec, "turn")
    jaw, nape = (pen.back(head.px(p)) for p in (_pair([20, 84], [2, 88], t), _pair([-54, 30], [-52, 40], t)))
    low = _tilt(_arr([[26, -800], [-34, -806]]), lean)
    parts.append(pen.draw(_smooth([jaw, (jaw + low[0]) / 2 + [-2, 0], low[0], low[1], (nape + low[1]) / 2 + [5, 0], nape],
                                  False, (2, 3)), _dark(look["skin"], 0.25), look["line"]))
    # dress
    front, back = max(k[0] for k in knees), min(k[0] for k in knees)
    hf, hb = max(82.0, front + 40), min(-80.0, back - 48)
    top = _tilt(_arr([[22, -812], [40, -778], [58, -712], [50, -655], [39, -596], [50, -530]]), lean)
    rear = _tilt(_arr([[-62, -510], [-35, -598], [-50, -690], [-52, -760], [-34, -816]]), lean)
    hem = -262.0 + bob
    if bust:
        cut = _tilt(_arr([[44, -622], [6, -606], [-41, -634]]), lean)
        body = _arr([*top[:4], *cut, *rear[2:]])
        parts.append(pen.draw(_smooth(body, True, (0, 4, 6, 9)), look["dress"]))
        parts.append(pen.draw([_smooth([*rear[::-1][:3], cut[2]]), _smooth([*top[:4], cut[0]]), _corners([rear[-1], top[0]])],
                              stroke=look["line"]))
    else:
        dress = _arr([*top, [62 + (hf - 82) * 0.35, -420], [hf, hem], [(hf + hb) / 2, hem + 14], [hb, hem - 4],
                      [-72 + (hb + 80) * 0.35, -430], *rear])
        parts.append(pen.draw(_smooth(dress, True, (0, 7, 9, 15)), look["dress"], look["line"]))
        shade = _arr([[hb + 5, hem - 4], [hb * 0.55, hem + 5], [-34, -430], [-28, -520], [-14, -600], [-24, -690],
                      *rear[::-1][2:] + [3, 0], [-69 + (hb + 80) * 0.35, -430]])
        parts.append(pen.draw(_smooth(shade, True, (0, 1)), look["shade"], opacity=0.75))
    parts += _head(head, look, spec)
    acts = _ease(max(_unit(spec, "reach"), _unit(spec, "withdraw")), 0.0, 0.12) if bust else 1.0
    if acts < 1:
        stub = [_smooth(_tilt(_arr(q), lean)) for q in ([[-39, -735], [-36, -690], [-38, -636]], [[-4, -791], [20, -768], [25, -710], [16, -616]])]
        parts.append(pen.draw(stub, stroke=look["line"], opacity=1 - acts))
    if acts > 0:
        active = _Pen(kit, pen.matrix, pen.origin, pen.line, pen.opacity * acts)
        parts += _hand(active, look, arm, look["skin"]) + _sleeve(active, look, arm, look["sleeve"])
    parts += _mark(pen, arm["tip"], _way(arm["hand"]), _unit(spec, "prick"), kit.color("red"))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- the machine


def _slab(a: np.ndarray, b: np.ndarray, wa: float, wb: float) -> np.ndarray:
    """A rigid bar with round ends between two joints."""
    d = (b - a) / max(np.hypot(*(b - a)), 1e-9)
    n = np.array([d[1], -d[0]])
    k = KAPPA
    cap_b = [b + n * wb, b + n * wb + d * wb * k, b + d * wb + n * wb * k, b + d * wb,
             b + d * wb, b + d * wb - n * wb * k, b - n * wb + d * wb * k, b - n * wb]
    cap_a = [a - n * wa, a - n * wa - d * wa * k, a - d * wa - n * wa * k, a - d * wa,
             a - d * wa, a - d * wa + n * wa * k, a + n * wa - d * wa * k, a + n * wa]
    return np.concatenate([_corners([a + n * wa, b + n * wb]), _arr(cap_b), _corners([b - n * wb, a - n * wa]), _arr(cap_a)])


def machine(spec: dict, kit: Kit) -> m.Mobject:
    """The machine: a post on a heavy foot, a jointed arm, a sensor housing that turns, one teal lamp.

    It is as tall as Dana and its shoulder, reach and fingertip are hers, so the same ``target``,
    ``reach`` and ``withdraw`` give the same gesture. It has no face and never shows a feeling.

    Fields:
        x, y: The ground under it (px).
        h: Its height (px), default 640.
        facing: ``right`` (default) or ``left``.
        turn: 0-1, sensor from straight ahead to toward us, default 0.
        nod: Sensor tilt in degrees, down positive, default 0.
        lean: Tilt of the upper body in degrees, default 0.
        target, reach, withdraw: The arm, as in ``dana``.
        prick: 0-1, a pale contact flash at the fingertip, default 0.
        prick_color: Its palette token, default ``white``.
        lamp: 0-1, brightness of the lamp, default 1 (0 is switched off).
        color, lamp_color: Palette tokens, default ``grey_light`` and ``teal``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the machine.
    """
    pen = _stand(spec, kit)
    line, lamp_color = kit.color(spec.get("color", "grey_light")), kit.color(spec.get("lamp_color", "teal"))
    plate, deep, bright, black = _dark(line, 0.78), _dark(line, 0.88), _dark(line, 0.62), _dark(line, 0.95)
    lean = float(spec.get("lean", 0.0))
    arm = _arm({k: v for k, v in spec.items() if k not in ("walk", "stride")}, pen)
    big = float(spec.get("h", 640)) > 380
    parts = [
        # foot, sleeve and post
        pen.draw(_box(-19, -480, 19, -60, 6), deep, line),
        pen.draw(_box(-30, -300, 30, -50, 8), plate, line),
        pen.draw(_corners([[-30, -262], [30, -262]]), stroke=line, width=0.7),
        pen.draw(_smooth([[-44, -58], [44, -58], [66, -26], [-66, -26]], True, (0, 1, 2, 3)), bright, line),
        pen.draw(_box(-98, -28, 98, 0, 10), plate, line),
    ]
    # neck, housing and lens
    neck = _tilt(_arr([[2.0, -848.0]]), lean)[0]
    tilt = np.radians(float(spec.get("nod", 0.0)) + lean * 0.4)
    parts.append(pen.draw(_slab(_tilt(_arr([[2.0, -800.0]]), lean)[0], neck, 17, 14), deep, line))
    head = pen.sub(_turn(tilt), neck)
    a = np.radians(68) * _unit(spec, "turn")
    c, s = np.cos(a), np.sin(a)
    half = 66 * c + 60 * s
    back, front, r = half * 0.55 * c, 66 * c + 24, 31.0
    front = front * c + 4 * s
    wide = r * s
    face = -66.0
    lit, at = _unit(spec, "lamp", 1.0), np.array([*LAMP]) * [c, 1.0]
    if lit > 0:
        parts += [head.draw(_oval(*at, q), lamp_color, opacity=0.13 * lit) for q in (40, 30, 21)]
    dome = _smooth([at + q for q in ([-15, 8], [-13, -5], [0, -13], [13, -5], [15, 8])], True, (0, 4))
    parts.append(head.draw(dome, _mix(black, lamp_color, round(lit, 3)), _mix(line, lamp_color, round(lit, 3)), 0.8))
    parts.append(head.draw(_box(-half - 4, -122, half - 4, -14, 24), plate, line))
    if big:
        vent = -half * 0.62 - 4
        parts.append(head.draw([_corners([[vent + i * 13 * max(c, 0.5), -92], [vent + i * 13 * max(c, 0.5), -44]]) for i in range(3)],
                               stroke=line, width=0.6, opacity=0.65))
    barrel = _smooth([[back, face - r - 3], [front, face - r], [front + wide * 0.7, face - r * 0.7], [front + wide, face],
                      [front + wide * 0.7, face + r * 0.7], [front, face + r], [back, face + r + 3], [back - wide * 0.7, face + r * 0.75],
                      [back - wide, face], [back - wide * 0.7, face - r * 0.75]], True, (0, 1, 5, 6))
    parts.append(head.draw(barrel, bright, line))
    parts.append(head.draw(_oval(front, face, max(wide, 2.5), r), black, line))
    if wide > 3:
        parts.append(head.draw(_oval(front, face, wide * 0.6, r * 0.6), stroke=line, width=0.6, opacity=0.6))
    # body shell
    shell = _tilt(_arr([[-44, -806], [2, -816], [46, -806], [56, -770], [50, -640], [38, -520], [26, -468], [-28, -468], [-40, -520],
                        [-52, -640], [-56, -770]]), lean)
    parts.append(pen.draw(_smooth(shell, True, (6, 7)), plate, line))
    shade = _tilt(_arr([[-42, -802], [-26, -770], [-26, -640], [-20, -520], [-14, -471], [-26, -471], [-38, -520], [-50, -640],
                        [-54, -770]]), lean)
    parts.append(pen.draw(_smooth(shade, True, (4, 5)), deep))
    parts.append(pen.draw(_smooth(_tilt(_arr([[-41, -532], [0, -526], [40, -532]]), lean)), stroke=line, width=0.7))
    # arm: hand, forearm, upper arm, joints
    way = _way(arm["hand"])
    hand = pen.sub(np.stack([way, np.array([-way[1], way[0]])], axis=1), arm["wrist"])
    p = arm["point"]
    bend = np.radians(34 * (1 - p))
    knuckle = np.array([68.0, -5.0])
    tip = np.array([HAND - 6.0, 0.0]) if p >= 1 else knuckle + _turn(bend) @ np.array([HAND - 74.0, 5.0])
    thumb = np.array([30.0, 12.0]) + _turn(np.radians(20 + 26 * p)) @ np.array([44.0, 0.0])
    parts.append(hand.draw(_slab(np.array([26.0, 10.0]), thumb, 7.5, 5), plate, line, 0.8))
    parts.append(hand.draw(_slab(knuckle, tip, 7.5, 5.5), bright, line, 0.8))
    parts.append(hand.draw(_slab(np.array([12.0, 0.0]), knuckle, 13, 9), plate, line, 0.8))
    parts.append(pen.draw(_slab(arm["elbow"], arm["wrist"], 17, 11.5), plate, line))
    parts.append(pen.draw(_slab(arm["shoulder"], arm["elbow"], 23, 17), bright, line))
    parts.append(pen.draw([_oval(*arm["shoulder"], 12), _oval(*arm["elbow"], 8.5), _oval(*arm["wrist"], 5.5)], black, line, 0.8))
    prick = _unit(spec, "prick")
    if prick > 0:
        parts += _mark(pen, arm["tip"], way, prick, kit.color(spec.get("prick_color", "white")))[2:]
    return m.VGroup(*parts)


# ---------------------------------------------------------------- the rose


def _petal_profile(top: float, lip: float, length: float, bulge: float) -> tuple[np.ndarray, np.ndarray]:
    """Distance from the axis and height along a petal, from base to rim (12 samples).

    Args:
        top: Angle of the petal's upper half from the axis (radians, outward positive).
        lip: Extra outward curl of the rim (radians).
        length: Petal length.
        bulge: Angle of the base (radians).
    """
    s = np.linspace(0, 1, 12)
    settle = np.clip(s / 0.45, 0, 1)
    settle = settle * settle * (3 - 2 * settle)
    curl = np.clip((s - 0.7) / 0.3, 0, 1) ** 1.5
    angle = bulge + (top - bulge) * settle + lip * curl
    step = length / 11
    radius = 7 + np.concatenate([[0.0], np.cumsum(np.sin((angle[1:] + angle[:-1]) / 2))]) * step
    height = np.concatenate([[0.0], np.cumsum(np.cos((angle[1:] + angle[:-1]) / 2))]) * step
    return np.maximum(radius, 1.5), height


PETAL_U = np.array([-0.30, -0.80, -1.0, -0.86, -0.45, 0.0, 0.45, 0.86, 1.0, 0.80, 0.30])
PETAL_S = np.array([0.02, 0.32, 0.64, 0.88, 0.99, 0.96, 0.99, 0.88, 0.64, 0.32, 0.02])
LAYERS = ((5, 6, 80, 0.72, 118, 122), (5, 2, 56, 0.70, 116, 108), (4, -4, 36, 0.72, 112, 96), (3, -10, 14, 0.78, 106, 84))


@lru_cache(64)
def _petals(seed: int, wide: float, view: float, spin: float, plastic: float, detail: int) -> tuple[list, np.ndarray]:
    """Projected petals in drawing order: sort key, outline, rim, how much we see the outside, layer."""
    rng = np.random.default_rng(seed)
    jitter = rng.normal(0, 1, (4, 5, 4))
    offsets = rng.uniform(0, 2 * np.pi, 4)
    jitter = jitter * (1 - 0.8 * plastic)
    e = np.radians(12 + 72 * view)
    ce, se = np.cos(e), np.sin(e)
    middle = 62 + 6 * (1 - wide)
    size = 0.92 + 0.12 * (1 - wide)
    petals = []
    chosen = {4: (0, 1, 2, 3), 3: (0, 1, 3), 2: (0, 3)}[detail]
    for j in chosen:
        count, shut, full, width, len0, len1 = LAYERS[j]
        spread = shut + (full - shut) * wide ** (1 + 0.25 * j)
        lip = 0.15 + (1.0 - 0.16 * j) * wide
        for i in range(count):
            q = jitter[j, i]
            angle = np.radians(spread + 5 * q[0] * wide)
            phi = offsets[j] + np.radians(spin) + 2 * np.pi * (i + 0.10 * q[1]) / count
            radius, height = _petal_profile(angle, lip, (len0 + (len1 - len0) * wide) * (1 + 0.05 * q[2]), np.radians(74 - 5 * j))
            half = 2 * np.pi / count * width * (1.06 - 0.10 * wide) * (1 + 0.05 * q[3])
            index = PETAL_S * 11
            r_at, z_at = np.interp(index, np.arange(12), radius), np.interp(index, np.arange(12), height)
            around = phi + PETAL_U * half
            flat = np.stack([r_at * np.cos(around), r_at * np.sin(around) * se - (z_at - middle) * ce], axis=1) * size
            slope = np.arctan2(radius[8] - radius[5], height[8] - height[5])
            facing = np.cos(slope) * np.sin(phi) * ce - np.sin(slope) * se
            rim = np.stack([np.interp((PETAL_S[3:8] - 0.13) * 11, np.arange(12), radius) * np.cos(around[3:8]),
                            np.interp((PETAL_S[3:8] - 0.13) * 11, np.arange(12), radius) * np.sin(around[3:8]) * se
                            - (np.interp((PETAL_S[3:8] - 0.13) * 11, np.arange(12), height) - middle) * ce], axis=1) * size
            key = (0, j, np.sin(phi)) if facing < 0 else (1, -j, np.sin(phi))
            lens = np.concatenate([_smooth(flat[3:8]), _smooth(rim[::-1])]) if detail == 4 else None
            petals.append((key, _smooth(flat, True, (0, 10)), lens, float(facing), j))
    petals.sort(key=lambda petal: petal[0])
    return petals, offsets


def _bloom(pen: _Pen, spec: dict, color: str, detail: int) -> tuple[list[m.VMobject], np.ndarray]:
    """The petals of a bloom, back to front, and the point where the stem meets it.

    The petals are curved patches in space, projected; a petal seen from inside is drawn before those
    in front of it, so the bloom can be turned from side view to top view.

    Args:
        pen: A pen in bloom units (radius about 100, origin at the centre).
        spec: ``open``, ``view``, ``spin``, ``seed``, ``plastic``.
        color: Hex colour.
        detail: Layers of petals to draw, 2 to 4.
    """
    seed, spin = int(spec.get("seed", 1)), float(spec.get("spin", 0.0))
    wide, plastic, view = _unit(spec, "open", 0.7), _unit(spec, "plastic"), _unit(spec, "view", 0.25)
    petals, offsets = _petals(seed, wide, view, spin, plastic, detail)
    e = np.radians(12 + 72 * view)
    ce, se = np.cos(e), np.sin(e)
    middle, size = 62 + 6 * (1 - wide), 0.92 + 0.12 * (1 - wide)
    line = _light(color, 0.30)
    parts = [pen.draw(_oval(0, -20 * ce * size, 40 * (0.35 + 0.65 * wide), 40 * (0.35 + 0.65 * wide) * max(se, 0.3)), _dark(color, 0.75))]
    for _, outline, lens, facing, j in petals:
        lit = 0.5 + 0.5 * np.clip(facing * 1.6, -1, 1)
        fill = _dark(color, float(0.56 + 0.05 * j - 0.30 * lit + 0.04 * (j % 2)))
        parts.append(pen.draw(outline, fill, line, 0.8))
        if lens is not None:
            parts.append(pen.draw(lens, _dark(color, 0.16), opacity=0.55))
    # the heart: a small spiral that shows when we look into the bloom
    seen = _ease(_unit(spec, "view", 0.25), 0.25, 0.7) * _ease(wide, 0.1, 0.5)
    if seen > 0 and detail >= 3:
        turn = np.linspace(0, 3.4 * np.pi, 16) + offsets[3]
        out = np.linspace(3, 24, 16)
        parts.append(pen.draw(_smooth(np.stack([out * np.cos(turn), out * np.sin(turn) * se - 14 * ce], axis=1) * size), stroke=line,
                              width=0.7, opacity=seen))
    if plastic > 0 and detail == 4:
        parts.append(pen.draw([_oval(-34, -30, 15, 6, -0.9), _oval(-18, 26, 11, 4, -0.7), _oval(52, -6, 9, 3.5, 1.1)], "#FFFFFF",
                              opacity=0.5 * plastic))
        top = min(float(petal[1][np.abs(petal[1][:, 0] - 14) < 30, 1].min(initial=0.0)) for petal in petals)
        foot = middle * ce * size + 4
        seam = _arr([[12, top + 2], [23, top * 0.55 + foot * 0.45 - 8], [22, foot * 0.7 + top * 0.3], [8, foot]])
        parts.append(pen.draw([_smooth(seam), _smooth(seam + [6, 0])], stroke=_light(color, 0.72), width=0.6, opacity=plastic))
    return parts, np.array([0.0, middle * ce * size])


def _leaves(bases: np.ndarray, ways: np.ndarray, lengths: np.ndarray, widths: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Many pointed leaves at once.

    Args:
        bases: ``(n, 2)`` stalk ends.
        ways: ``(n,)`` directions (radians, y down).
        lengths: ``(n,)`` lengths.
        widths: ``(n,)`` half widths.

    Returns:
        Control points of the outlines and of the midribs.
    """
    d = np.stack([np.cos(ways), np.sin(ways)], axis=1)
    n = np.stack([-d[:, 1], d[:, 0]], axis=1)
    along = np.array([0, 0.12, 0.62, 1.0, 1.0, 0.62, 0.12, 0])
    across = np.array([0, 1.25, 1.15, 0, 0, -1.15, -1.25, 0])
    outline = (bases[:, None] + d[:, None] * (along[None, :, None] * lengths[:, None, None])
               + n[:, None] * (across[None, :, None] * widths[:, None, None]))
    rib = bases[:, None] + d[:, None] * (np.array([0, 0.3, 0.6, 0.88])[None, :, None] * lengths[:, None, None])
    return outline.reshape(-1, 2), rib.reshape(-1, 2)


def _plant(kit: Kit, spec: dict) -> dict:
    """Hex colours of stem, leaves and thorns: a grey green, so the token green keeps its meaning."""
    base = kit.color(spec["leaf_color"]) if "leaf_color" in spec else _mix(kit.color("grey"), kit.color("green"), 0.5)
    return {"line": _light(base, 0.08), "leaf": _dark(base, 0.62), "deep": _dark(base, 0.76), "dim": _dark(base, 0.35),
            "stem": _dark(base, 0.35), "thorn": kit.color(spec.get("thorn_color", "grey_light"))}


def _rose_frame(spec: dict) -> dict:
    """The stem and the bloom's place in canvas pixels, from ``x, y, r, stem, bend, sway, nod``."""
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec.get("r", 90.0))
    length, sway, nod = float(spec.get("stem", 5.0 * r)), float(spec.get("sway", 0.0)), float(spec.get("nod", 0.0))
    push = sway * 0.55 * r
    centre = np.array([x + push, y + 0.06 * abs(push)])
    turn = np.radians(nod + sway * 9)
    e = np.radians(12 + 72 * _unit(spec, "view", 0.25))
    neck = centre + _turn(turn) @ np.array([0.0, 62 * np.cos(e) * 0.95 * r / 100])
    ground = np.array([x + float(spec.get("bend", 0.12)) * length, y + length])
    down = _turn(turn) @ np.array([0.0, 1.0])
    span = np.hypot(*(ground - neck))
    ctrl = [neck, neck + down * span * 0.35, ground + (neck - ground) * [0.25, 0.4], ground]
    return {"centre": centre, "turn": turn, "ctrl": _arr(ctrl), "r": r, "span": span}


def _on_stem(ctrl: np.ndarray, share: float) -> tuple[np.ndarray, np.ndarray]:
    """Point and downward direction at a share of the stem, from the bloom."""
    u = 1 - share
    at = u ** 3 * ctrl[0] + 3 * u * u * share * ctrl[1] + 3 * u * share ** 2 * ctrl[2] + share ** 3 * ctrl[3]
    way = 3 * u * u * (ctrl[1] - ctrl[0]) + 6 * u * share * (ctrl[2] - ctrl[1]) + 3 * share ** 2 * (ctrl[3] - ctrl[2])
    return at, way / max(np.hypot(*way), 1e-9)


def _thorns(spec: dict, frame: dict) -> list[dict]:
    """Place, direction and tip of each thorn; the first is the main one."""
    side = {"left": (-1.0,), "right": (1.0,), "both": (-1.0, 1.0)}[spec.get("thorn_side", "left")]
    share, r = float(spec.get("thorn_at", 0.17)), frame["r"]
    size = 0.42 * r * _unit(spec, "thorn", 1.0)
    out = []
    for at, scale, sides in ((share, 1.0, side), (share + 0.24, 0.72, (-side[0],)), (share + 0.45, 0.8, side[:1])):
        if at > 0.95:
            continue
        spot, down = _on_stem(frame["ctrl"], at)
        for s in sides:
            out_way = np.array([down[1], -down[0]]) * s
            out.append({"base": spot, "down": down, "out": out_way, "size": size * scale,
                        "tip": spot + out_way * (size * scale + 0.04 * r) + down * size * scale * 0.12})
    return out


def _tag(pen: _Pen, neck: np.ndarray, r: float, amount: float, kit: Kit) -> list[m.VMobject]:
    """The price tag on its string, growing out from the stem."""
    line = kit.color("white")
    hole = neck + np.array([0.62, 0.62]) * r * amount
    tag = pen.sub(_turn(0.22) * r / 100 * amount, hole)
    digits = [[[0, 4], [4, 0], [11, 0], [14, 5], [13, 11], [0, 24], [15, 24]], [[20, 23], [21, 24]],
              [[42, 9], [38, 13], [31, 12], [28, 6], [32, 0], [39, 0], [42, 6], [41, 16], [36, 24]],
              [[62, 9], [58, 13], [51, 12], [48, 6], [52, 0], [59, 0], [62, 6], [61, 16], [56, 24]]]
    return [pen.draw(_smooth([neck, (neck + hole) / 2 + [r * 0.10, -r * 0.02], hole]), stroke=line, width=0.55, opacity=amount),
            tag.draw(_smooth([[-12, 0], [4, -24], [92, -24], [92, 24], [4, 24]], True, (0, 1, 2, 3, 4)), _dark(line, 0.86), line, 0.7, amount),
            tag.draw(_oval(5, 0, 4.5), "#000000", line, 0.5, amount),
            tag.draw([_corners(_arr(d) + [20, -12]) for d in digits], stroke=line, width=0.7, opacity=amount)]


def rose(spec: dict, kit: Kit) -> m.Mobject:
    """One rose: layered petals, a stem with leaves, and thorns you can see.

    Fields:
        x, y: Centre of the bloom when it is not swaying (px).
        r: Radius of the open bloom (px), default 90.
        open: 0-1, bud to full bloom, default 0.7.
        view: 0-1, seen from the side to looking down into it, default 0.25.
        spin: Turn about the stem in degrees, default 0.
        nod: Lean of the bloom in degrees, right positive, default 0.
        tint: 0-1, grey to red, default 1.
        color: Palette token of the full tint, default ``red``.
        sway: -1 to 1, bends the stem to the side, default 0; the root stays put.
        stem: Stem length (px), default 5 ``r``; 0 for the bloom alone.
        bend: How far aside the root stands, as a share of ``stem``, default 0.12.
        leaves: Number of leaves, 0 to 4, default 2.
        thorn: 0-1, size of the thorns, default 1.
        thorn_side: ``left`` (default), ``right`` or ``both`` for the main thorn.
        thorn_at: Its place, as a share of the stem from the bloom, default 0.17.
        cover: 0-1, a big leaf slides in front of the bloom, default 0.
        plastic: 0-1, mould seams, a hard shine and a price tag, default 0.
        seed: Which rose this is, default 1.
        detail: Layers of petals, 2 to 4; default 4, or 3 when ``r`` is under 40.
        leaf_color, thorn_color: Palette tokens, default a grey green and ``grey_light``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the rose.
    """
    frame = _rose_frame(spec)
    r, ctrl = frame["r"], frame["ctrl"]
    look, line = _plant(kit, spec), float(np.clip(r * 0.036, 2.0, 5.0))
    pen = _Pen(kit, np.eye(2), np.zeros(2), line, _unit(spec, "opacity", 1.0))
    color = _mix(kit.color("grey"), kit.color(spec.get("color", "red")), round(_unit(spec, "tint", 1.0), 3))
    plastic = _unit(spec, "plastic")
    parts = []
    if float(spec.get("stem", 1.0)) > 0:
        samples = [_on_stem(ctrl, u) for u in np.linspace(0, 1, 9)]
        half = np.linspace(0.042, 0.06, 9) * r
        sides = [_arr([p + np.array([d[1], -d[0]]) * w * s for (p, d), w in zip(samples, half, strict=True)]) for s in (1, -1)]
        for thorn in _thorns(spec, frame):
            b, d, o, size = thorn["base"], thorn["down"], thorn["out"], thorn["size"]
            if size > 0.5:
                hook = _smooth([b - d * size * 0.42, b + o * size * 0.42 - d * size * 0.12, thorn["tip"], b + o * size * 0.36 + d * size * 0.3,
                                b + d * size * 0.5], True, (0, 2, 4))
                parts.append(pen.draw(hook, _dark(look["thorn"], 0.35), look["thorn"], 0.8))
        rng = np.random.default_rng(int(spec.get("seed", 1)) + 77)
        for i in range(int(spec.get("leaves", 2))):
            at, _ = _on_stem(ctrl, 0.42 + 0.17 * i + 0.03 * rng.uniform(-1, 1))
            side = 1.0 if (i + int(spec.get("seed", 1))) % 2 else -1.0
            way = np.arctan2(-0.45, side) + 0.2 * rng.uniform(-1, 1) + 0.05 * float(spec.get("sway", 0.0))
            stalk = at + np.array([np.cos(way), np.sin(way)]) * r * 0.24
            long = r * rng.uniform(0.85, 1.05)
            bases = _arr([stalk, stalk, stalk + np.array([np.cos(way), np.sin(way)]) * r * 0.12])
            leaf, rib = _leaves(bases, _arr([way - 1.0, way + 1.0, way]), _arr([0.6, 0.6, 1.0]) * long, _arr([0.16, 0.16, 0.25]) * long)
            parts.append(pen.draw(_corners([at, stalk]), stroke=look["stem"], width=1.3))
            parts.append(pen.draw(leaf, look["leaf"], look["line"], 0.75))
            parts.append(pen.draw(rib, stroke=look["line"], width=0.5, opacity=0.6))
        parts.append(pen.draw(_smooth([*sides[0], *sides[1][::-1]], True, (0, 8, 9, 17)), look["leaf"], look["line"], 0.75))
        if plastic > 0:
            parts.append(pen.draw(_smooth([p for p, _ in samples]), stroke=_light(look["line"], 0.6), width=0.5, opacity=plastic))
    bloom = _Pen(kit, _turn(frame["turn"]) * r / 100, frame["centre"], line, pen.opacity)
    detail = int(spec.get("detail", 4 if r >= 40 else 3))
    petals, base = _bloom(bloom, spec, color, detail)
    sepals = []
    for angle, long in ((-2.8, 50), (-0.34, 50), (2.7, 44), (0.44, 44), (2.15, 34), (1.0, 34)):
        sepals.append((angle, long))
    outline, _ = _leaves(np.repeat(base[None], 6, 0), _arr([s[0] for s in sepals]), _arr([s[1] for s in sepals]) * 0.95, np.full(6, 8.5))
    hip = _oval(base[0], base[1] + 4, 14, 12)
    side_on = 1 - _ease(_unit(spec, "view", 0.25), 0.25, 0.5)
    if side_on > 0:
        parts.append(bloom.draw(outline[:32], look["leaf"], look["line"], 0.7, opacity=side_on))
    parts += petals
    side_on *= 1 - _ease(_unit(spec, "open", 0.7), 0.72, 0.95)
    if side_on > 0:
        parts.append(bloom.draw(outline[32:], look["leaf"], look["line"], 0.7, opacity=side_on))
        parts.append(bloom.draw(hip, look["leaf"], look["line"], 0.7, opacity=side_on))
    if plastic > 0:
        parts += _tag(pen, _on_stem(ctrl, 0.1)[0], r, plastic, kit)
    cover = _unit(spec, "cover")
    if cover > 0:
        root = frame["centre"] + np.array([1.5 - 0.35 * cover, 1.15 - 0.25 * cover]) * r
        leaf, rib = _leaves(root[None], _arr([-2.45]), _arr([1.75 * r * cover]), _arr([0.5 * r * cover]))
        parts.append(pen.draw(_smooth([_on_stem(ctrl, 0.55)[0], root + [0.05 * r, 0.3 * r], root]), stroke=look["stem"], width=1.4, opacity=cover))
        parts.append(pen.draw(leaf, look["leaf"], look["line"], 0.8))
        parts.append(pen.draw(rib, stroke=look["line"], width=0.6, opacity=0.7))
    return m.VGroup(*parts)


@lru_cache(16)
def _foliage(seed: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """Three layers of leaves of a bush 420 wide and 360 tall: outlines and midribs, back to front."""
    rng = np.random.default_rng(seed)
    layers = []
    for count, inside in ((46, 1.0), (40, 0.92), (26, 0.78)):
        spots = np.empty((0, 2))
        for _ in range(count):
            tries = np.stack([rng.uniform(-1, 1, 24), rng.uniform(0.05, 1, 24)], axis=1)
            top = np.sqrt(np.clip(1 - np.abs(tries[:, 0]) ** 2.6, 0, 1))
            tries[:, 1] = tries[:, 1] * top
            tries = tries * inside
            place = tries * [195, -325]
            gap = np.min(np.hypot(*(place[:, None] - spots[None]).transpose(2, 0, 1)), axis=1) if len(spots) else np.ones(24)
            spots = np.vstack([spots, place[np.argmax(gap)]])
        spots = spots[np.argsort(-spots[:, 1])[::-1]]
        ways = np.arctan2(spots[:, 1] - 45, spots[:, 0] * 1.1 + 1e-3) + rng.normal(0, 0.45, count)
        long = rng.uniform(50, 70, count)
        layers.append(_leaves(spots - np.stack([np.cos(ways), np.sin(ways)], axis=1) * long[:, None] * 0.35, ways, long, long * 0.26))
    return layers


BUSH_ROSES = ((-0.62, 0.66, 0.92, 0.75, 0.35, -16), (0.60, 0.72, 1.0, 0.85, 0.45, 14), (-0.22, 0.42, 0.86, 0.55, 0.30, -6),
              (0.34, 0.30, 0.9, 0.65, 0.55, 10), (-0.74, 0.26, 0.7, 0.15, 0.10, -20), (0.02, 0.86, 0.8, 0.25, 0.10, 4))


def bush(spec: dict, kit: Kit) -> m.Mobject:
    """A rose bush: a mound of leaves with a few smaller roses in it.

    Fields:
        x, y: The ground under its middle (px).
        w: Width (px), default 420.
        h: Height (px), default 0.8 ``w``.
        roses: How many roses it bears, 0 to 6, default 4.
        rose_r: Their radius (px), default 0.075 ``w``.
        tint, color: The roses' colour, as in ``rose``.
        sway: -1 to 1, the top moves to the side, default 0.
        seed: Default 3.
        leaf_color: Palette token, default a grey green.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of leaf layers and roses.
    """
    w = float(spec.get("w", 420.0))
    h = float(spec.get("h", 0.8 * w))
    sway, look = float(spec.get("sway", 0.0)), _plant(kit, spec)
    pen = _Pen(kit, np.array([[w / 420, 0.0], [0.0, h / 360]]), np.array([spec["x"], spec["y"]], dtype=float),
               float(np.clip(w * 0.0062, 2.0, 4.0)), _unit(spec, "opacity", 1.0))

    def moved(points: np.ndarray, share: float) -> np.ndarray:
        """Leaves pushed aside, more at the top and in front."""
        up = np.clip(-points[:, 1] / 360, 0, 1.2)
        return points + np.stack([sway * 26 * share * up ** 1.5, np.zeros(len(points))], axis=1)

    layers = _foliage(int(spec.get("seed", 3)))
    trunk = [_smooth([[x0, 0], [x1, -60], [x2, -150]]) for x0, x1, x2 in ((-34, -52, -120), (-12, -16, -30), (12, 20, 48), (34, 62, 130))]
    parts = [pen.draw(trunk, stroke=look["stem"], width=2.2)]
    for (leaf, rib), fill, line, share in zip(layers, (look["deep"], _mix(look["deep"], look["leaf"], 0.5), look["leaf"]),
                                              (_dark(look["line"], 0.5), _dark(look["line"], 0.25), look["line"]), (0.8, 0.95, 1.1),
                                              strict=True):
        parts.append(pen.draw(moved(leaf, share), fill, line, 0.8))
        parts.append(pen.draw(moved(rib, share), stroke=line, width=0.5, opacity=0.6))
    for i, (u, v, size, wide, view, nod) in enumerate(BUSH_ROSES[:int(spec.get("roses", 4))]):
        at = pen.px(moved(_arr([[u * 195, -v * 360]]), 1.1))[0]
        parts.append(rose({"x": at[0], "y": at[1], "r": float(spec.get("rose_r", 0.075 * w)) * size, "stem": 0, "open": wide, "view": view,
                           "nod": nod + 5 * sway, "seed": 11 + i, "detail": 3 if w > 700 else 2, "tint": spec.get("tint", 1.0),
                           "color": spec.get("color", "red"), "opacity": spec.get("opacity", 1.0)}, kit))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- speech and the glow


@lru_cache(32)
def _words(kit: Kit, text: str, size: float, color: str) -> m.Mobject:
    """Text built once; copies are cheap."""
    return kit.text(text, size, color)


def speech(spec: dict, kit: Kit) -> m.Mobject:
    """A small "ow" in a bubble whose pointer aims at the speaker; the same for Dana and the machine.

    Fields:
        x, y: Centre of the bubble (px).
        to: ``[x, y]`` the pointer aims at (px); default below left.
        size: Text size (px), default 44.
        say: 0-1, the bubble grows out of its pointer, default 1.
        text: Default ``ow``.
        color: Palette token of the outline and the word, default ``white``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the bubble and the word.
    """
    size, say = float(spec.get("size", 44.0)), _unit(spec, "say", 1.0)
    pen = _Pen(kit, np.eye(2), np.zeros(2), float(np.clip(size * 0.075, 2.0, 5.0)), _unit(spec, "opacity", 1.0) * _ease(say, 0.0, 0.35))
    centre = _arr([spec["x"], spec["y"]])
    goal = _arr(spec.get("to", centre + [-1.5 * size, 1.6 * size]))
    word = _words(kit, spec.get("text", "ow"), size, spec.get("color", "white")).copy()
    rx, ry = kit.px_per_unit * word.width / 2 + 0.62 * size, 0.82 * size
    way = goal - centre
    aim = float(np.arctan2(way[1] / ry, way[0] / rx))
    around = aim + np.linspace(0.24, 2 * np.pi - 0.24, 13)
    ring = centre + np.stack([rx * np.cos(around), ry * np.sin(around)], axis=1)
    edge = centre + [rx * np.cos(aim), ry * np.sin(aim)]
    gap = goal - edge
    far = np.hypot(*gap)
    tip = edge + gap / max(far, 1e-9) * min(far, 0.62 * size)
    grow = 0.25 + 0.75 * _ease(say)
    shape = (np.vstack([ring, tip]) - tip) * grow + tip
    line = kit.color(spec.get("color", "white"))
    kit.place(word, *((centre - tip) * grow + tip)).scale(grow)
    word.set_opacity(pen.opacity)
    return m.VGroup(pen.draw(_smooth(shape, True, (0, 12, 13)), _dark(line, 0.90), line), word)


def glow(spec: dict, kit: Kit) -> m.Mobject:
    """A soft light without an edge: the mind as a separate thing, when a view says it is one.

    Fields:
        x, y: Centre (px).
        r: Radius (px), default 90.
        level: 0-1, brightness, default 1.
        color: Palette token, default ``yellow``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of stacked discs.
    """
    pen = _Pen(kit, np.eye(2), _arr([spec["x"], spec["y"]]), 2.0, _unit(spec, "level", 1.0))
    r, color = float(spec.get("r", 90.0)), kit.color(spec.get("color", "yellow"))
    return m.VGroup(*(pen.draw(_oval(0, 0, r * (1 - i / 22)), _light(color, 0.025 * max(i - 10, 0)), opacity=0.012 + 0.0062 * i) for i in range(22)))


# ---------------------------------------------------------------- the garden

GROUND, DANA_X, MACHINE_X, FIGURE_H, DANA_WALK = 975.0, 650.0, 1270.0, 800.0, 260.0
ROSE = {"x": 960.0, "y": 404.0, "r": 74.0, "stem": 571.0, "bend": 0.0, "open": 0.75, "view": 0.3, "seed": 1, "thorn_side": "both",
        "thorn_at": 0.13, "leaves": 2}


def _acts(t: float) -> dict:
    """What a figure does at second ``t`` of the four: see, want, reach, get hurt."""
    t = float(np.clip(t, 0.0, 4.0))
    back = _ease(t, 3.14, 3.6)
    return {"turn": 1 - _ease(t, 0.35, 0.95), "nod": 9 * _ease(t, 0.5, 1.1) - 5 * back,
            "lean": 2.5 * _ease(t, 1.0, 1.8) + 3.5 * _ease(t, 2.0, 3.0) - 8 * back,
            "reach": 0.14 * _ease(t, 1.25, 2.0) + 0.86 * _ease(t, 2.0, 3.0), "withdraw": back,
            "prick": _ease(t, 3.0, 3.1) * (1 - 0.35 * _ease(t, 3.5, 4.0)), "wince": _ease(t, 3.05, 3.25) * (1 - 0.2 * _ease(t, 3.7, 4.0)),
            "say": _ease(t, 3.2, 3.5)}


def _garden(spec: dict) -> dict:
    """The entries of everything in the garden, in canvas pixels."""
    s = float(spec.get("scale", 1.0))
    cx, cy = float(spec.get("cx", 960.0)), float(spec.get("cy", 540.0))

    def at(x: float, y: float) -> list[float]:
        """A place in the full-size garden on the canvas."""
        return [cx + (x - 960) * s, cy + (y - 540) * s]

    sway, alpha = float(spec.get("sway", 0.0)), _unit(spec, "opacity", 1.0)
    plant = {"sway": sway, "tint": spec.get("tint", 1.0), "opacity": alpha * _unit(spec, "bush", 1.0)}
    flower = {**ROSE, **plant, "plastic": spec.get("plastic", 0.0), "open": spec.get("open", ROSE["open"]), "r": ROSE["r"] * s,
              "stem": ROSE["stem"] * s, "detail": 4}
    flower["x"], flower["y"] = at(ROSE["x"], ROSE["y"])
    thorns = _thorns(flower, _rose_frame(flower))
    low = at(960, GROUND)
    out = {"rose": flower, "bush": {"x": low[0], "y": low[1], "w": 400 * s, "h": 330 * s, "roses": 4, **plant}}
    t, tm = float(spec.get("t", 0.0)), float(spec.get("t_machine", 0.0))
    walked = 1 - (1 - min(max(t / 0.92, 0.0), 1.0)) ** 1.35
    acts = _acts(t)
    say = acts.pop("say")
    x, y = at(DANA_X - DANA_WALK * (1 - walked), GROUND)
    out["dana"] = {"x": x, "y": y, "h": FIGURE_H * s, "walk": 0.06 - DANA_WALK * (1 - walked) / (CYCLE * FIGURE_H),
                   "stride": 1 - _ease(t, 0.45, 0.92), "target": thorns[0]["tip"].tolist(), "gaze": [0.3 * acts["turn"], 0.35 * _ease(t, 0.5, 1.0)],
                   "opacity": alpha * _unit(spec, "dana", 1.0), **acts}
    acts = _acts(tm)
    say_machine = acts.pop("say")
    acts.pop("wince")
    x, y = at(MACHINE_X, GROUND)
    out["machine"] = {"x": x, "y": y, "h": FIGURE_H * s, "facing": "left", "target": thorns[1]["tip"].tolist(),
                      "opacity": alpha * _unit(spec, "machine", 1.0), "lamp": spec.get("lamp", 1.0), **acts}
    for name, share, who, way in (("speech", say, "dana", -1), ("speech_machine", say_machine, "machine", 1)):
        x, y = at((DANA_X if way < 0 else MACHINE_X) + way * 205, 205)
        out[name] = {"x": x, "y": y, "to": [x - way * 190 * s, y + 70 * s], "size": max(60 * s, 28.0), "say": share, "opacity": out[who]["opacity"]}
    return out


@lru_cache(8)
def _planted(name: str, fields: tuple, kit: Kit) -> m.Mobject:
    """The rose or the bush, kept while only the figures move; copy it before use."""
    return {"rose": rose, "bush": bush}[name](dict(fields), kit)


def garden(spec: dict, kit: Kit) -> m.Mobject:
    """The scene of the four seconds: Dana on the left, the machine on the right, the rose between them.

    Everything stands at fixed places, so every episode opens and closes on the same picture.
    ``t`` runs Dana's four seconds: 0-1 she walks in and sees the rose, 1-2 she wants it (leans, her
    hand lifts), 2-3 she reaches, 3-4 the thorn, "ow", hand pulled back. ``t_machine`` runs the same
    for the machine, which does not walk. At rest (0) the machine looks toward us.

    Fields:
        t: 0-4, Dana's seconds, default 0.
        t_machine: 0-4, the machine's seconds, default 0.
        dana, machine, bush: 0-1, opacity of each (``bush`` includes the rose), default 1.
        glow: 0-1, brightness of the yellow glow, the mind; default 0.
        glow_apart: 0-1, from inside her head to beside her body, default 0.
        sway: -1 to 1, wind in the bush; a hand that is reaching follows the rose. Default 0.
        tint: 0-1, the roses from grey to red, default 1.
        open: 0-1, how open the rose is, default 0.75.
        plastic: 0-1, the rose is plastic, default 0.
        lamp: 0-1, the machine's lamp, default 1.
        speech: 0-1, opacity of the "ow" marks, default 1.
        cx, cy, scale: Centre and size, default 960, 540, 1 (the full frame).
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the scene.
    """
    cast = _garden(spec)
    s = float(spec.get("scale", 1.0))
    pen = _Pen(kit, np.eye(2), np.zeros(2), max(3.0 * s, 2.0), _unit(spec, "opacity", 1.0))
    x0, y0, x1 = cast["bush"]["x"] - 790 * s, cast["bush"]["y"], cast["bush"]["x"] + 790 * s
    parts = [pen.draw(_corners([[x0, y0], [x1, y0]]), stroke=kit.color("grey_dark"))]
    if cast["bush"]["opacity"] > 0:
        parts += [_planted(name, tuple(cast[name].items()), kit).copy() for name in ("rose", "bush")]
    if cast["machine"]["opacity"] > 0:
        parts.append(machine(cast["machine"], kit))
    if cast["dana"]["opacity"] > 0:
        parts.append(dana(cast["dana"], kit))
    level = _unit(spec, "glow")
    if level > 0:
        parts.append(glow({**(soul := _glow_at(spec, cast, kit)), "level": soul["level"] * level * _unit(spec, "opacity", 1.0)}, kit))
    for name in ("speech", "speech_machine"):
        entry = cast[name]
        entry["opacity"] *= _unit(spec, "speech", 1.0)
        if entry["say"] > 0 and entry["opacity"] > 0:
            parts.append(speech(entry, kit))
    return m.VGroup(*parts)


def _dana_points(spec: dict, kit: Kit) -> dict:
    """Places on Dana, in canvas pixels."""
    pen, lean = _dana_pen(spec, kit), float(spec.get("lean", 0.0))
    arm = _arm(spec, pen)
    nod = np.radians(float(spec.get("nod", 0.0)) + lean * 0.4)
    neck = _tilt(HEAD_AT + [-14.0, 60.0], lean)
    skull = pen.sub(_turn(nod) * HEAD_SCALE, neck + _turn(nod) @ np.array([14.0, -60.0]))
    t = _unit(spec, "turn")
    found = {name: pen.px(arm[key]) for name, key in (("shoulder", "shoulder"), ("elbow", "elbow"), ("hand", "wrist"), ("fingertip", "tip"))}
    return {**found, "head": skull.px([-14, -40]), "eye": skull.px(_pair([42, -5], [6, -3], t)),
            "mouth": skull.px(_pair([64, 53], [26, 57], t)), "crown": skull.px([-14, -120]), "chest": pen.px(_tilt(_arr([4.0, -690.0]), lean)),
            "feet": pen.px([0, 0])}


def _glow_at(spec: dict, cast: dict, kit: Kit) -> dict:
    """Centre and radius of the glow: in her head, or beside her."""
    s, apart = float(spec.get("scale", 1.0)), _ease(_unit(spec, "glow_apart"))
    head = _dana_points(cast["dana"], kit)["head"]
    away = np.array([cast["dana"]["x"] - 300 * s, cast["dana"]["y"] - 640 * s])
    x, y = head + (away - head) * apart
    return {"x": float(x), "y": float(y), "r": (64 + 56 * apart) * s, "level": 0.6 + 0.4 * apart}


# ---------------------------------------------------------------- the head cut open

BRAIN = [[39, -48], [42, -66], [31, -85], [8, -97], [-24, -101], [-54, -90], [-75, -66], [-80, -40], [-70, -24], [-48, -20], [-30, -16],
         [-10, -9], [12, -10], [23, -21], [20, -33], [28, -37]]
FISSURE = [[21, -34], [8, -36], [-12, -41], [-32, -50], [-46, -52]]
SULCI = [[[-14, -99], [-10, -84], [-2, -74], [0, -60], [8, -48], [6, -39]], [[2, -97], [6, -82], [14, -72], [15, -58], [22, -46], [19, -36]],
         [[-32, -98], [-28, -85], [-20, -76], [-20, -62], [-12, -52]], [[24, -88], [23, -77], [30, -66], [29, -54], [36, -45]],
         [[-52, -90], [-46, -78], [-50, -68], [-38, -62], [-34, -54]], [[-70, -72], [-60, -66], [-62, -55], [-50, -50], [-52, -40]],
         [[-78, -46], [-66, -44], [-62, -34], [-50, -32]], [[14, -21], [0, -24], [-14, -26], [-28, -34], [-42, -36]],
         [[2, -14], [-14, -16], [-26, -24], [-40, -26]], [[41, -64], [34, -60], [37, -52]], [[8, -94], [16, -86], [24, -80]]]
CEREBELLUM = [[-34, -17], [-24, -6], [-30, 8], [-48, 13], [-64, 6], [-72, -8], [-68, -21], [-50, -19]]
CAVITY = [[45, -53], [48, -70], [36, -91], [10, -104], [-24, -108], [-58, -97], [-82, -70], [-88, -40], [-82, -8], [-66, 14], [-44, 20],
          [-26, 14], [-14, -1], [11, -4], [24, -17], [35, -39]]
CAVITY_AT = np.array([-18.0, -50.0])


def _cut(shape: np.ndarray, hole: np.ndarray, keep_inside: bool = False) -> np.ndarray:
    """A closed path with another cut out of it (or only what lies inside it), as Bezier control points."""
    def path(curves: np.ndarray) -> pathops.Path:
        """Control points as a pathops path."""
        out = pathops.Path()
        out.moveTo(*map(float, curves[0]))
        for a, b, c in zip(curves[1::4], curves[2::4], curves[3::4], strict=True):
            out.cubicTo(*map(float, (*a, *b, *c)))
        out.close()
        return out

    left = pathops.op(path(shape), path(hole), pathops.PathOp.INTERSECTION if keep_inside else pathops.PathOp.DIFFERENCE)
    out, start, now = [], None, None
    for verb, points in left.segments:
        p = _arr(points) if points else None
        if verb == "moveTo":
            start = now = p[0]
            continue
        if verb in ("closePath", "endPath"):
            if np.hypot(*(now - start)) > 1e-6:
                out.append(_corners([now, start]))
            continue
        if verb == "curveTo":
            out.append(np.vstack([now, p]))
        elif verb == "qCurveTo":
            hooks = p[:-1]
            for i, hook in enumerate(hooks):
                end = p[-1] if i == len(hooks) - 1 else (hook + hooks[i + 1]) / 2
                out.append(_arr([now, now + (hook - now) * 2 / 3, end + (hook - end) * 2 / 3, end]))
                now = end
        else:
            out.append(_corners([now, p[0]]))
        now = p[-1]
    return np.concatenate(out) if out else np.zeros((4, 2))


def _brain_px(places: list | np.ndarray) -> np.ndarray:
    """Places in the brain, given as shares of its width and height, in head units."""
    return _arr(places)[..., :2] * [124, 114] + [-80, -101]


def _brain(pen: _Pen, color: str, opacity: float) -> list[m.VMobject]:
    """The brain in side view: hemisphere with its folds, cerebellum and stem."""
    line, fill = color, _dark(color, 0.68)
    pen = _Pen(pen.kit, pen.matrix, pen.origin, pen.line, pen.opacity * opacity)
    stem = _smooth([[-28, -20], [-25, 0], [-26, 13], [-15, 13], [-9, 0], [-4, -18]], True, (2, 3))
    folds = [_smooth([[-70, y], [-52, y + 3], [-32, y + b]]) for y, b in ((-13, 1), (-4, 0), (5, -4))]
    return [pen.draw(stem, _dark(color, 0.78), line, 0.8), pen.draw(_smooth(CEREBELLUM, True), _dark(color, 0.76), line, 0.8),
            pen.draw(folds, stroke=line, width=0.5, opacity=0.6),
            pen.draw(_smooth(BRAIN, True, (14,)), fill, line),
            pen.draw([_smooth(c) for c in SULCI], stroke=line, width=0.6, opacity=0.65), pen.draw(_smooth(FISSURE), stroke=line, width=0.9)]


def _neuron_mark(pen: _Pen, at: np.ndarray, r: float, color: str, level: float) -> list[m.VMobject]:
    """One cell picked out: a soma with a few dendrites on a dark patch."""
    arms = []
    for angle, long in ((-1.75, 2.6), (-0.6, 1.9), (0.5, 2.2), (1.7, 2.7), (2.7, 1.8), (3.7, 2.2)):
        d, n = np.array([np.cos(angle), np.sin(angle)]), np.array([-np.sin(angle), np.cos(angle)])
        fork, end = at + d * r * long * 0.58 + n * r * 0.16, at + d * r * long + n * r * 0.42
        arms += [_smooth([at + d * r * 0.4, fork, end]), _smooth([fork, at + d * r * long * 0.92 - n * r * 0.5])]
    body = _light(color, 0.55 * level)
    halo = [pen.draw(_oval(*at, r * q), color, opacity=0.10 * level) for q in (3.4, 2.7, 2.0)] if level > 0 else []
    return [pen.draw(_oval(*at, r * 3.0), "#000000", opacity=0.72), pen.draw(_oval(*at, r * 3.0), stroke=color, width=0.5, opacity=0.7), *halo, pen.draw(arms, stroke=body, width=0.8),
            pen.draw(_smooth([at + np.array(q) * r for q in ((-0.75, 0.5), (-0.5, -0.45), (0.05, -0.95), (0.6, -0.35), (0.8, 0.45), (0, 0.7))], True),
                     _mix(_dark(color, 0.6), body, level), body, 0.7)]


def _rooms(pen: _Pen, count: int, search: float, light: str, line: str) -> list[m.VMobject]:
    """Empty rooms in two rows, one lit at a time as ``search`` runs from 0 to ``count``."""
    columns, window = -(-count // 2), _smooth(CAVITY, True)
    left, top, w, h = -89.0, -109.0, 141.0 / columns, 62.0
    parts = []
    for i in range(count):
        row, column = divmod(i, columns)
        if row:
            column = columns - 1 - column
        x, y = left + column * w, top + row * h
        last = i == count - 1
        gone = 0.0 if last else _ease(search, i + 0.75, i + 1.05)
        level = max(_ease(search, i, i + 0.3) - gone, 0.22 * gone)
        a, b, c, d = x + w * 0.2, y + h * 0.18, x + w * 0.8, y + h * 0.72
        near, far = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], [[a, b], [c, b], [c, d], [a, d]]
        for k, (dim, bright) in enumerate(((0.93, 0.50), (0.93, 0.40), (0.90, 0.28), (0.93, 0.40))):
            wall = _cut(_corners([near[k], near[(k + 1) % 4], far[(k + 1) % 4], far[k]], True), window, True)
            parts.append(pen.draw(wall, _dark(light, dim - bright * level), line, 0.6))
        parts.append(pen.draw(_cut(_corners(far, True), window, True), _dark(light, 0.90 - 0.62 * level), line, 0.6))
        door = [[a + w * 0.36, d], [a + w * 0.36, b + h * 0.16], [a + w * 0.55, b + h * 0.16], [a + w * 0.55, d]]
        parts.append(pen.draw(_cut(_corners(door, True), window, True), _dark(light, 0.95), line, 0.6))
    return parts


def _head_pen(spec: dict, kit: Kit) -> _Pen:
    """The pen of the cutaway head: origin at the centre of the head, chin to crown is 200."""
    s = float(spec.get("h", 620.0)) / 200
    way = -1.0 if spec.get("facing", "right") == "left" else 1.0
    return _Pen(kit, np.array([[s * way, 0.0], [0.0, s]]), _arr([spec["x"], spec["y"]]), float(np.clip(1.6 * s, 2.0, 6.0)),
                _unit(spec, "opacity", 1.0))


def head(spec: dict, kit: Kit) -> m.Mobject:
    """Dana's head, large and in side view, with a window that opens on what is inside.

    Fields:
        x, y: Centre of the head (px).
        h: Chin to crown (px), default 620; hair and bun reach 0.2 ``h`` higher, the neck 0.25 ``h`` lower.
        facing: ``right`` (default) or ``left``.
        open: 0-1, the window opens, default 0 (a closed head).
        light: 0-1, light comes out of the window, default 0.
        light_color: Default ``white``.
        empty: 0-1, the brain fades until nothing is inside, default 0.
        patches: Activity, a list of ``[u, v, r, level]``: place as shares of the brain's width and height
            (0, 0 is upper back; 1, 1 lower front), radius as a share of its width, brightness 0-1. Default none.
        patch_color: One palette token for all patches, or a list, one per patch; default ``blue`` (shown bright).
        cell: ``[u, v]``, one cell picked out; default none.
        cell_level: 0-1, how strongly it fires, default 1.
        cell_r: Its radius as a share of the brain's width, default 0.035.
        cell_color: Default ``blue``.
        rooms: 0-1, empty rooms instead of a brain, default 0.
        room_count: 2 to 8, default 6.
        search: 0 to ``room_count``, the light goes from room to room and stays in the last; default 0.
        gaze, wince: The face, as in ``dana``.
        color, brain_color: Default ``grey_light`` and ``blue``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the head.
    """
    pen = _head_pen(spec, kit)
    look = _dana_look(kit, spec.get("color", "grey_light"))
    line, wide = look["line"], _unit(spec, "open")
    inside = (1 - _unit(spec, "empty")) * (1 - _unit(spec, "rooms"))
    parts = []
    # neck and collar, as when she stands
    neck = _smooth([[14, 80], [13, 106], [17, 134], [-61, 127], [-55, 90], [-52, 34]], False, (2, 3))
    parts.append(pen.draw(neck, _dark(look["skin"], 0.25), line))
    hole = None
    if wide > 0:
        hole = (_smooth(CAVITY, True) - CAVITY_AT) * [wide, 0.25 * wide + 0.75 * wide ** 1.6] + CAVITY_AT
        parts.append(pen.draw(_smooth(CAVITY, True), look["dark"]))
        if inside > 0:
            parts += _brain(pen, kit.color(spec.get("brain_color", "blue")), inside)
            colors = spec.get("patch_color", "blue")
            for i, (u, v, r, level) in enumerate(spec.get("patches") or []):
                token = colors if isinstance(colors, str) else colors[i % len(colors)]
                at, shown = _brain_px([u, v]), float(np.clip(level, 0, 1)) * inside
                if shown > 0:
                    parts += [pen.draw(_oval(*at, 124 * r * q, 104 * r * q, 0.4), _light(kit.color(token), (0.13 if token == "blue" else 0.05) * k), opacity=shown * 0.24)
                              for k, q in enumerate((1.25, 1.08, 0.9, 0.7, 0.5, 0.3))]
        if _unit(spec, "rooms") > 0:
            room = _Pen(kit, pen.matrix, pen.origin, pen.line, pen.opacity * _unit(spec, "rooms"))
            parts += _rooms(room, int(spec.get("room_count", 6)), float(spec.get("search", 0.0)), kit.color("white"), _dark(line, 0.3))
        if spec.get("cell") is not None and inside > 0:
            parts += _neuron_mark(pen, _brain_px(spec["cell"]), 124 * float(spec.get("cell_r", 0.035)),
                                  kit.color(spec.get("cell_color", "blue")), _unit(spec, "cell_level", 1.0))
    parts += _head(pen, look, {k: spec[k] for k in ("gaze", "wince") if k in spec}, hole, 1 - _ease(wide, 0.0, 0.12))
    if hole is not None:
        rim = (hole - CAVITY_AT) * 1.045 + CAVITY_AT
        parts.append(pen.draw(np.concatenate([rim, hole[::-1]]), _dark(line, 0.35), opacity=1.0))
        parts.append(pen.draw([rim, hole], stroke=line, width=0.7))
    light = _unit(spec, "light") * _ease(wide, 0.0, 0.4)
    if light > 0:
        glowing = kit.color(spec.get("light_color", "white"))
        rays = []
        for angle in (-150, -122, -96, -70, -44):
            d = _way(180 - (angle + 90))
            n = np.array([-d[1], d[0]])
            start, end = CAVITY_AT + d * 64 * wide, CAVITY_AT + d * (120 + 80 * light)
            rays.append((start - n * 14, end - n * 30, end + n * 30, start + n * 14))
        for k in range(24):
            share = 1 - k / 24
            parts.append(pen.draw([_corners([a, a + (b - a) * share, d + (c - d) * share, d], True) for a, b, c, d in rays], glowing,
                                  opacity=0.012 * light))
        parts += [pen.draw((_smooth(CAVITY, True) - CAVITY_AT) * wide * q + CAVITY_AT, glowing, opacity=0.05 * light)
                  for q in (1.28, 1.18, 1.09, 1.0, 0.85, 0.65)]
    return m.VGroup(*parts)


# ---------------------------------------------------------------- the octopus

# base x, base y, first angle, angle on the way out, curl of the tip (degrees; 0 down, 90 right), length, layer
ARMS = ((-62, 58, -48, -102, -330, 560, 0), (62, 58, 46, 100, 330, 560, 0), (-22, 74, -14, -70, 300, 430, 0), (24, 74, 12, 66, -300, 430, 0),
        (-70, 40, -76, -84, 360, 640, 1), (-46, 72, -30, -92, -380, 520, 1), (46, 72, 30, 92, 380, 520, 1), (70, 40, 76, 84, -350, 640, 1))
SAMPLES = 34
MANTLE = [[-104, 44], [-120, -8], [-98, -64], [-128, -150], [-148, -258], [-108, -356], [-14, -398], [84, -362], [134, -266], [124, -152],
          [96, -64], [120, -8], [104, 44], [62, 84], [0, 98], [-62, 84]]


def _arm_line(shape: np.ndarray) -> np.ndarray:
    """Centre line of an arm from ``base x, base y, first angle, angle on the way, curl, length``."""
    x, y, first, on, curl, length = shape
    s = np.linspace(0, 1, SAMPLES)
    bend = np.clip(s / 0.45, 0, 1)
    tip = np.clip((s - 0.45) / 0.55, 0, 1)
    angle = np.radians(first + (on - first) * bend * bend * (3 - 2 * bend) + curl * tip ** 1.9)
    step = length * (1.35 - 0.7 * s) / SAMPLES
    dx = np.concatenate([[0.0], np.cumsum(np.sin(angle) * step)[:-1]])
    dy = np.concatenate([[0.0], np.cumsum(np.cos(angle) * step)[:-1]])
    return np.stack([x + dx, y + dy], axis=1)


@lru_cache(256)
def _reaching(x: float, y: float, goal_x: float, goal_y: float, length: float) -> tuple[float, ...]:
    """The arm that touches a goal: shape numbers as ``_arm_line`` takes them, found by Newton steps."""
    goal = np.array([goal_x, goal_y])
    far = float(np.hypot(goal_x - x, goal_y - y))
    base = float(np.degrees(np.arctan2(goal_x - x, goal_y - y)))
    side = 1.0 if goal_x >= x else -1.0
    long = float(np.clip(far * 1.12, 0.45 * length, 1.5 * length))
    state = np.array([base - side * 28.0, base + side * 14.0])

    def fixed(q: np.ndarray) -> np.ndarray:
        """Shape numbers for the two angles being searched."""
        return _arr([x, y, q[0], q[1], side * 18.0, long])

    for _ in range(25):
        miss = _arm_line(fixed(state))[-1] - goal
        if np.hypot(*miss) < 0.3:
            break
        jac = np.stack([(_arm_line(fixed(state + d))[-1] - goal - miss) / 0.5 for d in np.eye(2) * 0.5], axis=1)
        state = state - np.clip(np.linalg.lstsq(jac + np.eye(2) * 1e-6, miss, rcond=None)[0], -20, 20)
    return tuple(float(v) for v in fixed(state))


def _octopus_pen(spec: dict, kit: Kit) -> _Pen:
    """The octopus's pen: origin between its eyes; it is about 800 units tall and 1000 wide."""
    s = float(spec.get("h", 640.0)) / 800
    way = -1.0 if spec.get("facing", "right") == "left" else 1.0
    return _Pen(kit, np.array([[s * way, 0.0], [0.0, s]]), _arr([spec["x"], spec["y"]]), float(np.clip(5.4 * s, 2.0, 6.0)),
                _unit(spec, "opacity", 1.0))


def _octopus_arms(spec: dict, pen: _Pen) -> list[np.ndarray]:
    """Centre lines of the eight arms; the last one reaches and pulls back."""
    wave, curl = 2 * np.pi * float(spec.get("wave", 0.0)), _unit(spec, "curl", 0.6)
    lines = []
    for i, (x, y, first, on, turn, length, _) in enumerate(ARMS):
        drift = np.sin(wave + 1.7 * i) - np.sin(1.7 * i)
        shape = _arr([x, y, first + 3 * drift, on + 5 * drift, turn * (0.35 + 1.08 * curl) + 28 * drift, length])
        if i == 7:
            reach, back = _unit(spec, "reach"), _unit(spec, "withdraw")
            goal = pen.back(spec["target"]) if "target" in spec else np.array([430.0, -60.0])
            if reach > 0:
                shape = shape + (_arr(_reaching(float(x), float(y), *(round(float(v), 2) for v in goal), float(length))) - shape) * reach
            shape = shape + (_arr([x, y, 96.0, 150.0, 430.0, length * 0.86]) - shape) * back
        lines.append(_arm_line(shape))
    return lines


def _ribbon(line: np.ndarray, start: float, end: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Both edges and the half widths of a tapering arm along its centre line."""
    way = np.gradient(line, axis=0)
    way = way / np.maximum(np.hypot(way[:, 0], way[:, 1]), 1e-9)[:, None]
    n = np.stack([way[:, 1], -way[:, 0]], axis=1)
    half = end + (start - end) * (1 - np.linspace(0, 1, len(line))) ** 1.15
    return line + n * half[:, None], line - n * half[:, None], half


def _part_line(line: np.ndarray, start: float, end: float) -> np.ndarray | None:
    """The stretch of a line between two shares of its samples."""
    start, end = np.clip([start, end], 0, 1) * (len(line) - 1)
    if end - start < 0.05:
        return None
    index = np.concatenate([[start], np.arange(np.floor(start) + 1, np.ceil(end)), [end]])
    grid = np.arange(len(line))
    return np.stack([np.interp(index, grid, line[:, 0]), np.interp(index, grid, line[:, 1])], axis=1)


def octopus(spec: dict, kit: Kit) -> m.Mobject:
    """An octopus with eight curling arms and its nervous system, which lies mostly in the arms.

    Fields:
        x, y: The point between its eyes (px).
        h: Its height (px), default 640; it is about 1.3 ``h`` wide.
        facing: ``right`` (default; the arm that reaches is on the right) or ``left``.
        curl: 0-1, how tightly the arm tips curl, default 0.6.
        wave: Phase of a slow drift of the arms, whole numbers look the same; default 0.
        target: ``[x, y]`` the reaching arm's tip goes to (px).
        reach: 0-1, that arm stretches to the target, default 0.
        withdraw: 0-1, it curls up and away, default 0.
        prick: 0-1, red flash at that arm's tip, default 0.
        nerves: 0-1, the nervous system shows through the skin, default 0.
        active: 0-1, activity runs from that arm's tip to the brain (0.45) and out into every arm; default 0.
        color, nerve_color: Default ``grey_light`` and ``blue``.
        opacity: 0-1, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the octopus.
    """
    pen = _octopus_pen(spec, kit)
    line, nerve = kit.color(spec.get("color", "grey_light")), kit.color(spec.get("nerve_color", "blue"))
    skin, far, sucker = _dark(line, 0.72), _dark(line, 0.84), _dark(line, 0.40)
    nerves, active = _unit(spec, "nerves"), _unit(spec, "active")
    arms = _octopus_arms(spec, pen)
    parts = []
    for i, centre in enumerate(arms):
        front = ARMS[i][6]
        above, below, half = _ribbon(centre, 34.0, 4.0)
        parts.append(pen.draw(_smooth([*above[::2], centre[-1], *below[::-2]], True, (0, 2 * len(above[::2]))), skin if front else far,
                              line if front else _dark(line, 0.3)))
        if front:
            edge = below if ARMS[i][4] * ARMS[i][0] < 0 else above
            spots = centre + (edge - centre) * 0.52
            parts.append(pen.draw([_oval(*spots[k], half[k] * 0.27) for k in range(5, SAMPLES - 3, 2)], _dark(line, 0.82), sucker, 0.45))
    body = _smooth(MANTLE, True)
    parts.append(pen.draw(body, skin))
    parts.append(pen.draw(_smooth([[-124, -150], [-140, -258], [-102, -346], [-20, -388], [-66, -330], [-92, -240], [-84, -140], [-70, -60],
                                   [-94, -66]], True), _dark(line, 0.80), opacity=0.8))
    parts.append(pen.draw(_smooth(MANTLE[:13]), stroke=line))
    parts.append(pen.draw([_oval(*c) for c in ((40, -300, 15, 10, 0.4), (74, -240, 9, 7), (8, -250, 8, 6), (52, -196, 11, 8, -0.3), (-22, -318, 9, 7),
                                               (16, -170, 6, 5))], stroke=_dark(line, 0.45), width=0.6))
    if nerves > 0:
        inner = _Pen(kit, pen.matrix, pen.origin, pen.line, pen.opacity * nerves)
        lobes = [_oval(-52, -18, 17, 25, 0.25), _oval(52, -18, 17, 25, -0.25)]
        ring = [_oval(0, -14, 40, 31), _oval(0, -6, 11, 9)[::-1]]
        # travelled distance: 0 at the pricked tip, 1 at that arm's base, 1.25 through the brain, 2.25 at the other tips
        run = active * 2.25
        cords, beads, fired, hot = [], [], [], []
        for i, centre in enumerate(arms):
            cords += [_smooth(centre[:-1:2]), _corners([centre[0], [np.sign(centre[0][0]) * 26, 6]])]
            half = _ribbon(centre, 34.0, 4.0)[2]
            for k in range(2, SAMPLES - 4, 3):
                away = 1 - k / (SAMPLES - 1) if i == 7 else 1.25 + k / (SAMPLES - 1)
                (hot if run > away else beads).append(_oval(*centre[k], half[k] * 0.26 + 1.5))
            piece = _part_line(centre, 1 - run, 1.0) if i == 7 else _part_line(centre, 0.0, run - 1.25)
            if piece is not None:
                fired.append(_smooth(piece))
        lit = _ease(run, 1.0, 1.25)
        glowing = _light(nerve, 0.6)
        parts.append(inner.draw(cords, stroke=nerve, width=0.9))
        parts += [inner.draw(beads, nerve)] if beads else []
        if fired:
            parts += [inner.draw(fired, stroke=nerve, width=3.4, opacity=0.35), inner.draw(fired, stroke=glowing, width=1.1)]
        parts += [inner.draw(hot, glowing)] if hot else []
        if lit > 0:
            parts.append(inner.draw(_oval(0, -14, 84, 54), nerve, opacity=0.28 * lit))
        parts.append(inner.draw([*lobes, *ring], _mix(_dark(nerve, 0.45), glowing, round(lit, 3)), _light(nerve, 0.3 * lit), 0.8))
    for side in (-1, 1):
        x = 90 * side
        parts.append(pen.draw(_oval(x, -22, 25, 27, 0.2 * side), _dark(line, 0.62), line, 0.9))
        parts.append(pen.draw(_box(x - 15, -26, x + 15, -15, 5.4), _dark(line, 0.96)))
    tip, way = arms[7][-1], arms[7][-1] - arms[7][-3]
    parts += _mark(pen, tip, way / max(np.hypot(*way), 1e-9), _unit(spec, "prick"), kit.color("red"))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- places to attach things to


def points(spec: dict, kit: Kit) -> dict:
    """Canvas positions of the parts of any component here, for its current fields.

    ``dana``: head, eye, mouth, crown, chest, shoulder, elbow, hand, fingertip, feet.
    ``machine``: head, lamp, shoulder, elbow, hand, fingertip, feet.
    ``rose``: center, thorn, thorns (list), root. ``bush``: roses (list), top, root.
    ``head``: center, brain, eye, crown, patches (list), cell. ``octopus``: head, brain, tip, tips (list).
    ``garden``: ``dana``, ``machine``, ``rose``, ``glow``: one dict of the above for each.

    Args:
        spec: The layout entry, with its ``name`` (``mind:dana`` or ``dana``).
        kit: Unit conversion (``Kit(style)``).

    Returns:
        Name to ``[x, y]`` (px), or a list of them.
    """
    name = spec["name"].split(":")[-1]
    if name == "dana":
        found = _dana_points(spec, kit)
    elif name == "machine":
        pen, lean = _stand(spec, kit), float(spec.get("lean", 0.0))
        arm = _arm({k: v for k, v in spec.items() if k not in ("walk", "stride")}, pen)
        housing = pen.sub(_turn(np.radians(float(spec.get("nod", 0.0)) + lean * 0.4)), _tilt(_arr([2.0, -848.0]), lean))
        found = {"head": housing.px([0.0, -67.0]), "lamp": housing.px(np.array([*LAMP]) * [np.cos(np.radians(68) * _unit(spec, "turn")), 1.0]),
                 "shoulder": pen.px(arm["shoulder"]), "elbow": pen.px(arm["elbow"]), "hand": pen.px(arm["wrist"]),
                 "fingertip": pen.px(arm["tip"]), "feet": pen.px([0, 0])}
    elif name == "rose":
        frame = _rose_frame(spec)
        thorns = [t["tip"] for t in _thorns(spec, frame)]
        found = {"center": frame["centre"], "thorn": thorns[0], "thorns": thorns, "root": frame["ctrl"][3]}
    elif name == "bush":
        w = float(spec.get("w", 420.0))
        h, sway = float(spec.get("h", 0.8 * w)), float(spec.get("sway", 0.0))
        x, y = float(spec["x"]), float(spec["y"])
        found = {"roses": [np.array([x + (u * 195 + sway * 28.6 * v ** 1.5) * w / 420, y - v * h]) for u, v, *_ in BUSH_ROSES[:int(spec.get("roses", 4))]],
                 "top": np.array([x, y - h]), "root": np.array([x, y])}
    elif name == "head":
        pen = _head_pen(spec, kit)
        found = {"center": pen.px([0, 0]), "brain": pen.px(CAVITY_AT), "eye": pen.px([42, -5]), "crown": pen.px([-14, -120]),
                 "patches": [pen.px(_brain_px(p[:2])) for p in spec.get("patches") or []]}
        if spec.get("cell") is not None:
            found["cell"] = pen.px(_brain_px(spec["cell"]))
    elif name == "octopus":
        pen = _octopus_pen(spec, kit)
        tips = [pen.px(a[-1]) for a in _octopus_arms(spec, pen)]
        found = {"head": pen.px([0, -230]), "brain": pen.px([0, -14]), "tip": tips[7], "tips": tips}
    elif name == "garden":
        cast = _garden(spec)
        light = _glow_at(spec, cast, kit)
        return {**{part: points({**cast[part], "name": part}, kit) for part in ("dana", "machine", "rose", "bush")}, "glow": [light["x"], light["y"]]}
    else:
        raise ValueError(f"No attachment points for {spec['name']!r}")
    return {key: [p.tolist() for p in value] if isinstance(value, list) else value.tolist() for key, value in found.items()}
