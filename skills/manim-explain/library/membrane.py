"""Shape library: the cell membrane and the machines that sit in it.

Every component is ``name(spec, kit) -> Mobject`` in canvas pixels and palette tokens, and
places itself. ``x, y`` is the centre of the membrane at the protein unless a docstring says
otherwise; outside is up, inside is down. Fields described as 0-1 are made for ``tween``.
"""

from functools import lru_cache

import manimgx as m
import numpy as np

from explain.objects import Kit

KAPPA = 0.5522847498
RIM = 0.45


# ---------------------------------------------------------------- numbers and colours


def _ease(t: float | np.ndarray, start: float = 0.0, end: float = 1.0) -> float | np.ndarray:
    """Smoothstep of ``t`` between ``start`` and ``end`` (0 before, 1 after)."""
    u = np.clip((np.asarray(t, dtype=float) - start) / (end - start), 0.0, 1.0)
    out = u * u * (3 - 2 * u)
    return float(out) if out.ndim == 0 else out


def _unit(spec: dict, field: str, default: float) -> float:
    """A field limited to 0-1."""
    return float(np.clip(spec.get(field, default), 0.0, 1.0))


def _tint(color: str, amount: float) -> str:
    """Mix a hex colour toward white (``amount`` > 0) or black (< 0)."""
    rgb = np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
    goal = 255.0 if amount > 0 else 0.0
    return "#" + "".join(f"{round(float(c)):02X}" for c in rgb + (goal - rgb) * abs(amount))


def _mix(a: str, b: str, t: float) -> str:
    """Mix two hex colours."""
    ca, cb = (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], dtype=float) for c in (a, b))
    return "#" + "".join(f"{round(float(c)):02X}" for c in ca + (cb - ca) * t)


# ---------------------------------------------------------------- paths


def _smooth(points: list | np.ndarray, closed: bool = False) -> np.ndarray:
    """Cubic Bezier control points of a smooth curve through ``points`` (Catmull-Rom).

    Args:
        points: ``(n, 2)`` points (px).
        closed: Join the end to the start.

    Returns:
        ``(4k, 2)`` control points.
    """
    p = np.asarray(points, dtype=float)
    if closed:
        before, a, b, after = np.roll(p, 1, 0), p, np.roll(p, -1, 0), np.roll(p, -2, 0)
    else:
        q = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
        before, a, b, after = q[:-3], q[1:-2], q[2:-1], q[3:]
    return np.stack([a, a + (b - before) / 6, b - (after - a) / 6, b], axis=1).reshape(-1, 2)


def _corners(points: np.ndarray) -> np.ndarray:
    """Bezier control points of a polyline."""
    p = np.asarray(points, dtype=float)
    a, b = p[:-1], p[1:]
    return np.stack([a, a + (b - a) / 3, a + 2 * (b - a) / 3, b], axis=1).reshape(-1, 2)


def _discs(centres: np.ndarray, r: float | np.ndarray, squash: float = 1.0) -> np.ndarray:
    """Bezier control points of many circles, one subpath each.

    Args:
        centres: ``(n, 2)`` centres (px).
        r: One radius, or one per circle.
        squash: Height over width.

    Returns:
        ``(16n, 2)`` control points.
    """
    k = KAPPA
    ring = np.array([[1, 0], [1, k], [k, 1], [0, 1], [0, 1], [-k, 1], [-1, k], [-1, 0],
                     [-1, 0], [-1, -k], [-k, -1], [0, -1], [0, -1], [k, -1], [1, -k], [1, 0]]) * [1, squash]
    centres = np.asarray(centres, dtype=float).reshape(-1, 2)
    radii = np.broadcast_to(np.asarray(r, dtype=float), (len(centres),))
    return (centres[:, None] + ring[None] * radii[:, None, None]).reshape(-1, 2)


def _draw(kit: Kit, curves: np.ndarray | list[np.ndarray], fill: str | list[str] | None = None,
          opacity: float = 1.0, stroke: str | None = None, width: float = 0.0,
          stroke_opacity: float | None = None, toward: tuple[float, float] = (1, 0)) -> m.VMobject:
    """One mobject from Bezier control points in pixels.

    Args:
        kit: Unit conversion.
        curves: Control points, or several subpaths of them.
        fill: Hex colour, or several for a gradient; None for no fill.
        opacity: Fill opacity.
        stroke: Hex colour or None.
        width: Stroke width (px).
        stroke_opacity: Defaults to ``opacity``.
        toward: Direction (x right, y down) the gradient runs.

    Returns:
        The mobject.
    """
    pts = np.concatenate(curves) if isinstance(curves, list) else curves
    canvas = kit.style.canvas
    scene = np.zeros((len(pts), 3))
    scene[:, 0] = (pts[:, 0] - canvas.width / 2) / kit.px_per_unit
    scene[:, 1] = (canvas.height / 2 - pts[:, 1]) / kit.px_per_unit
    mob = m.VMobject()
    mob.set_points(scene)
    if isinstance(fill, list):
        mob.set_sheen_direction(np.array([toward[0], -toward[1], 0.0]))
    mob.set_fill(fill if fill is not None else m.BLACK, opacity=opacity if fill is not None else 0.0)
    shown = opacity if stroke_opacity is None else stroke_opacity
    mob.set_stroke(stroke or m.BLACK, width=kit.stroke(width) if stroke else 0.0, opacity=shown if stroke else 0.0)
    return mob


def _span(kit: Kit, x0: float, y0: float, x1: float, y1: float) -> m.VMobject:
    """An undrawable hairline that keeps the component's box constant while its parts move."""
    return _draw(kit, _corners(np.array([[x0, y0], [x1, y1]])))


def _balls(kit: Kit, centres: np.ndarray | list, r: float | np.ndarray, color: str,
           opacity: float = 1.0) -> list[m.VMobject]:
    """Shaded balls of one colour: a dark rim, the body and a glint, as three paths."""
    c = np.asarray(centres, dtype=float).reshape(-1, 2)
    if not len(c) or opacity <= 0.003:
        return []
    radii = np.broadcast_to(np.asarray(r, dtype=float), (len(c),))[:, None]
    return [_draw(kit, _discs(c, radii[:, 0]), _tint(color, -0.42), opacity),
            _draw(kit, _discs(c - 0.07 * radii, radii[:, 0] * 0.87), color, opacity),
            _draw(kit, _discs(c - 0.34 * radii, radii[:, 0] * 0.24), _tint(color, 0.7), opacity * 0.9)]


def _plus(centres: np.ndarray | list, size: float) -> np.ndarray:
    """Control points of plus signs."""
    c = np.asarray(centres, dtype=float).reshape(-1, 2)
    h = size / 2
    bars = np.array([[[-h, 0], [h, 0]], [[0, -h], [0, h]]])
    ends = (c[:, None, None] + bars[None]).reshape(-1, 2, 2)
    return np.concatenate([_corners(e) for e in ends])


def _body(kit: Kit, outline: np.ndarray, color: str, toward: tuple[float, float] = (1, 0),
          light: float = 0.12, dark: float = -0.45, rim: float = 3.0, opacity: float = 1.0) -> m.VMobject:
    """A protein lobe: a smooth closed outline, lit on the side the gradient starts from."""
    return _draw(kit, _smooth(outline, closed=True), [_tint(color, light), _tint(color, -0.12), _tint(color, dark)],
                 opacity, _tint(color, RIM), rim, toward=toward)


def _rod(kit: Kit, top: tuple, bottom: tuple, width: float, color: str, shade: float = 0.0) -> list[m.VMobject]:
    """A transmembrane alpha helix: a lit cylinder with the coil's bands across it.

    Args:
        kit: Unit conversion.
        top: Upper end of the axis (px).
        bottom: Lower end of the axis (px).
        width: Diameter (px).
        color: Hex colour.
        shade: Extra darkness for a helix that stands behind, 0 to 1.

    Returns:
        The cylinder and its bands.
    """
    a, b = np.asarray(top, dtype=float), np.asarray(bottom, dtype=float)
    length = float(np.hypot(*(b - a)))
    along = (b - a) / length
    side = np.array([along[1], -along[0]])
    side = side if side[0] > 0 else -side
    h, k = width / 2, KAPPA
    cap = h * 0.8
    local = np.array([[-h, cap], [-h, cap * (1 - k)], [-h * k, 0], [0, 0], [0, 0], [h * k, 0], [h, cap * (1 - k)], [h, cap],
                      [h, cap], [h, length / 3], [h, length * 2 / 3], [h, length - cap],
                      [h, length - cap], [h, length - cap * (1 - k)], [h * k, length], [0, length],
                      [0, length], [-h * k, length], [-h, length - cap * (1 - k)], [-h, length - cap],
                      [-h, length - cap], [-h, length * 2 / 3], [-h, length / 3], [-h, cap]])
    world = a + local[:, :1] * side + local[:, 1:] * along
    pitch = width * 0.62
    starts = np.arange(cap + pitch * 0.2, length - cap - pitch * 0.45, pitch)
    base = _tint(color, -shade) if shade else color
    out = [_draw(kit, world, [_tint(base, 0.3), base, _tint(base, -0.5)], 1.0, _tint(base, RIM), 2.0,
                 toward=tuple(side))]
    if len(starts):
        band = np.array([[-h * 0.92, 0], [-h * 0.3, pitch * 0.42], [h * 0.3, pitch * 0.5], [h * 0.92, pitch * 0.38]])
        bands = band[None] + np.stack([np.zeros_like(starts), starts], axis=1)[:, None]
        bands = bands.reshape(-1, 2)
        out.append(_draw(kit, a + bands[:, :1] * side + bands[:, 1:] * along, stroke=_tint(base, -0.55),
                         width=max(2.0, width * 0.09), stroke_opacity=0.65))
    return out


def _nucleotide(kit: Kit, at: tuple, size: float, phosphates: int, color: str, angle: float = 0.0,
                opacity: float = 1.0) -> list[m.VMobject]:
    """ATP, GTP or their spent forms: a base-and-sugar body with a tail of phosphates.

    Args:
        kit: Unit conversion.
        at: Centre of the body (px).
        size: Body radius (px).
        phosphates: 3 for a charged nucleotide, 2 for a spent one.
        color: Hex colour.
        angle: Direction of the tail, radians clockwise from rightward.
        opacity: Overall opacity.

    Returns:
        The parts.
    """
    if opacity <= 0.003:
        return []
    centre, along = np.asarray(at, dtype=float), np.array([np.cos(angle), np.sin(angle)])
    turn = angle + np.arange(6) * np.pi / 3 + np.pi / 6
    hexagon = centre + size * np.stack([np.cos(turn), np.sin(turn)], axis=1)
    tail = [_phosphate(centre, size, i, angle) for i in range(phosphates)]
    parts = [_draw(kit, _corners(np.array([centre, tail[-1]])), stroke=_tint(color, -0.3), width=max(2.0, size * 0.3),
                   stroke_opacity=opacity),
             _draw(kit, _corners(np.vstack([hexagon, hexagon[:1]])), [_tint(color, 0.3), _tint(color, -0.25)], opacity,
                   _tint(color, 0.55), 2.0, toward=tuple(along))]
    return parts + _balls(kit, tail, size * 0.46, color, opacity)


def _phosphate(at: np.ndarray, size: float, index: int, angle: float) -> np.ndarray:
    """Centre of the ``index``-th phosphate of a nucleotide."""
    return np.asarray(at) + size * (1.35 + 0.86 * index) * np.array([np.cos(angle), np.sin(angle)])


def _glide(points: list, t: float) -> np.ndarray:
    """A point a share ``t`` along the smooth Bezier with these control points (3 or 4)."""
    p = np.asarray(points, dtype=float)
    while len(p) > 1:
        p = p[:-1] + (p[1:] - p[:-1]) * t
    return p[0]


# ---------------------------------------------------------------- lipids


def _tail_shapes(r: float, depth: float) -> np.ndarray:
    """Two wavy tails of one lipid as Bezier points ``(sideways, inward)`` from its head's centre."""
    s = np.linspace(0, 1, 5)
    reach = r * 0.8 + (depth - r * 0.8) * s
    wave = r * 0.2 * np.sin(s * 2 * np.pi * 1.25)
    straight = np.stack([-0.45 * r + wave, reach], axis=1)
    kinked = np.stack([0.45 * r + wave + r * 0.2 * s, r * 0.8 + (depth * 0.94 - r * 0.8) * s], axis=1)
    return np.concatenate([_smooth(straight), _smooth(kinked)])


def _frame(path: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Unit tangents and left-hand normals (screen up for a path running right) along a dense path."""
    d = np.gradient(path, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    return d, np.stack([d[:, 1], -d[:, 0]], axis=1)


def _leaflets(path: np.ndarray, thickness: float, r: float, spacing: float, closed: bool = False,
              from_ends: bool = False) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Heads and tails of both leaflets along a dense mid-line.

    Args:
        path: ``(n, 2)`` dense mid-line (px).
        thickness: Membrane thickness, head to head (px).
        r: Head radius (px).
        spacing: Distance between heads (px).
        closed: The path is a ring (its last point repeats the first).
        from_ends: Count lipids from both ends at a fixed spacing and squeeze the ones that meet
            in the middle, so a path that changes length does not make every lipid jump.

    Returns:
        Head centres, head radii and tail control points.
    """
    if closed:
        wrapped = np.vstack([path[-2], path, path[1]])
        _, normal = _frame(wrapped)
        normal = normal[1:-1]
    else:
        _, normal = _frame(path)
    shape = _tail_shapes(r, thickness / 2 - r - 1.0)
    heads, radii, tails = [], [], []
    for sign in (1, -1):
        line = path + sign * normal * (thickness / 2 - r)
        lengths = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])
        total = lengths[-1]
        if from_ends:
            whole = int(total / 2 / spacing + 1e-6)
            rest = total / 2 / spacing - whole
            half, size = (np.arange(whole) + 0.5) * spacing, np.ones(whole)
            if rest > 0.05:
                half, size = np.append(half, (whole + rest / 2) * spacing), np.append(size, rest)
            at, size = np.concatenate([half, total - half]), np.concatenate([size, size])
            order = np.concatenate([np.arange(len(half)), np.arange(len(half))])
        else:
            count = max(round(total / spacing), 1)
            order = np.arange(count)
            at, size = (order + 0.5) * total / count, np.ones(count)
        spot = np.stack([np.interp(at, lengths, line[:, i]) for i in (0, 1)], axis=1)
        inward = -sign * np.stack([np.interp(at, lengths, normal[:, i]) for i in (0, 1)], axis=1)
        inward /= np.hypot(inward[:, 0], inward[:, 1])[:, None]
        flip = np.where((order * 7 + (sign > 0) * 3) % 5 < 2, -1.0, 1.0)
        side = np.stack([-inward[:, 1], inward[:, 0]], axis=1) * flip[:, None]
        scale = size[:, None, None]
        tails.append((spot[:, None] + scale * shape[None, :, :1] * side[:, None]
                      + shape[None, :, 1:] * inward[:, None]).reshape(-1, 2))
        heads.append(spot)
        radii.append(r * size)
    return np.concatenate(heads), np.concatenate(radii), np.concatenate(tails)


def _band(path: np.ndarray, thickness: float) -> np.ndarray:
    """Outline of the strip a membrane covers between its two rows of heads."""
    _, normal = _frame(path)
    off = normal * thickness / 2
    ring = np.vstack([path + off, (path - off)[::-1]])
    return _corners(np.vstack([ring, ring[:1]]))


def _membrane(kit: Kit, paths: list[tuple[np.ndarray, bool, bool]], thickness: float, r: float, spacing: float,
              color: str, tail_color: str, core: float, opacity: float = 1.0) -> list[m.VMobject]:
    """Draw lipids along several dense mid-lines as four paths: core, tails, heads and glints.

    Args:
        kit: Unit conversion.
        paths: ``(mid-line, closed, count from both ends)`` each.
        thickness: Membrane thickness (px).
        r: Head radius (px).
        spacing: Distance between heads (px).
        color: Hex colour of the heads.
        tail_color: Hex colour of the tails.
        core: Opacity of the dark oily core behind the tails.
        opacity: Overall opacity.

    Returns:
        The parts, back to front.
    """
    if not paths or opacity <= 0.003:
        return []
    drawn = [_leaflets(p, thickness, r, spacing, closed, ends) for p, closed, ends in paths]
    heads, radii = np.concatenate([d[0] for d in drawn]), np.concatenate([d[1] for d in drawn])
    parts = [_draw(kit, [_band(p, thickness - 2 * r) for p, _, _ in paths], _tint(tail_color, -0.72), core * opacity)] \
        if core > 0 else []
    return [*parts,
            _draw(kit, np.concatenate([d[2] for d in drawn]), stroke=tail_color, width=max(2.0, r * 0.2),
                  stroke_opacity=opacity),
            *_balls(kit, heads, radii, color, opacity)]


def bilayer(spec: dict, kit: Kit) -> m.Mobject:
    """A lipid bilayer in cross-section: two rows of round heads, two wavy tails per lipid.

    Fields:
        x0, x1, y: A straight strip from ``x0`` to ``x1`` centred on ``y`` (px).
        points: Instead of those, a smooth path through these ``[x, y]`` points (px).
        closed: Join the path's end to its start (a cell or an organelle), default false.
        thickness: Head to head (px), default 90.
        gaps: ``[centre, width]`` pairs (px) left empty for proteins: x positions on a strip,
            distances along the path when ``points`` is used. Default none.
        head_r: Head radius (px), default 0.115 of the thickness.
        color: Heads, default ``grey``.
        tail_color: Tails, default ``grey``, drawn darker than the heads.
        core: Opacity of the dark oily core, default 1 (hides what lies behind).

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of five paths.
    """
    thickness = float(spec.get("thickness", 90))
    r = float(spec.get("head_r", thickness * 0.115))
    closed = bool(spec.get("closed", False))
    if "points" in spec:
        curve = _smooth(spec["points"], closed).reshape(-1, 4, 2)
        t = np.linspace(0, 1, 24, endpoint=False)[None, :, None]
        a, b, c, d = (curve[:, i][:, None] for i in range(4))
        path = ((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * c + t ** 3 * d).reshape(-1, 2)
        path = np.vstack([path, curve[-1, 3]])
        start = 0.0
    else:
        path = np.stack([np.linspace(spec["x0"], spec["x1"], 200), np.full(200, float(spec["y"]))], axis=1)
        start = float(spec["x0"])
    at = start + np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
    gaps = sorted((float(c) - float(w) / 2, float(c) + float(w) / 2) for c, w in spec.get("gaps") or [] if w > 0)
    pieces, left = [], at[0]
    for lo, hi in [*gaps, (at[-1], at[-1])]:
        if lo - left > r:
            pieces.append((left, min(lo, at[-1])))
        left = max(left, hi)
    if closed and not gaps:
        paths = [(path, True, False)]
    else:
        paths = []
        for lo, hi in pieces:
            s = np.linspace(lo, hi, max(int((hi - lo) / 4), 8))
            paths.append((np.stack([np.interp(s, at, path[:, i]) for i in (0, 1)], axis=1), False, False))
    return m.VGroup(*_membrane(kit, paths, thickness, r, r * 2.15, kit.color(spec.get("color", "grey")),
                               _tint(kit.color(spec.get("tail_color", "grey")), -0.25), float(spec.get("core", 1.0))))


# ---------------------------------------------------------------- channels


def channel(spec: dict, kit: Kit) -> m.Mobject:
    """An ion channel cut open: two rounded halves around a pore, with gates that swing.

    Fields:
        x, y: Centre of the protein (px); put ``y`` on the membrane's centre line.
        w, h: Width and height (px), default 170 and 240. The part inside the membrane is about
            0.78 w wide, so leave a bilayer gap of 0.74 w.
        color: Palette token, default ``teal``.
        kind: ``leak`` (always open, no gate), ``voltage`` (charged sensors in the walls) or
            ``ligand`` (docking notches on the outer face). Default ``leak``.
        open: 0 gate shut across the pore, 1 swung down against the walls. Default 0.
        sensor: ``voltage``: 0 sensors pulled down (rest), 1 pushed up. Default: follows ``open``.
        inactivated: ``voltage``: 0 the ball hangs below on its chain, 1 it plugs the pore from
            the inside (and props the gate open). The ball exists only if this field is given.
        sites: ``ligand``: 1 or 2 docking notches, default 1.
        bound: ``ligand``: 0 no transmitter, 1 docked. Default 0.
        bound2: ``ligand``: the same for the second site, default ``bound``.
        ligand_color, ligand2_color: Transmitters, default ``purple`` and the same.
        block: 1 a Mg2+ ion sits in the pore, 0 it has been thrown out upward and is gone.
        block_color: That ion, default ``grey_light``.
        gate_color: Gate leaves, default a light tint of ``color``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 170)), float(spec.get("h", 240))
    a, b = w / 2, h / 2
    color, kind = kit.color(spec.get("color", "teal")), spec.get("kind", "leak")
    ball_in = _unit(spec, "inactivated", 0)
    opened = max(_unit(spec, "open", 0), _ease(ball_in, 0.35, 0.6)) if kind != "leak" else 1.0
    has_ball = kind == "voltage" and "inactivated" in spec
    sites = int(spec.get("sites", 1)) if kind == "ligand" else 0
    notched = {1: sites >= 1, -1: sites >= 2}
    notch, notch_r = np.array([0.67 * a, -0.92 * b]), 0.19 * a

    def half(side: int) -> np.ndarray:
        """Outline of the right (1) or left (-1) half (px)."""
        crest = [[0.38, -0.93], [0.6, -1.0], [0.86, -0.92]]
        outline = [[p * a, q * b] for p, q in crest]
        if notched[side]:
            turn = np.radians([165, 128, 90, 52, 15])
            rim = [notch + notch_r * np.array([np.cos(t), np.sin(t)]) for t in turn]
            outline = [[0.32 * a, -0.92 * b], [0.4 * a, -b], *rim, [0.95 * a, -0.985 * b], [1.04 * a, -0.88 * b]]
        rest = [[1.0, -0.66], [0.94, -0.38], [0.8, -0.12], [0.77, 0.2], [0.8, 0.55], [0.79, 0.82], [0.62, 0.99],
                [0.43, 0.93], [0.37, 0.72], [0.36, 0.48], [0.27, 0.3], [0.18, 0.14], [0.17, -0.06], [0.24, -0.32],
                [0.31, -0.6]]
        points = np.array(outline + [[p * a, q * b] for p, q in rest])
        return points * [side, 1] + [x, y]

    back = np.array([[-0.5, -0.84], [-0.2, -0.79], [0.2, -0.79], [0.5, -0.84], [0.5, 0.86], [0.2, 0.9], [-0.2, 0.9],
                     [-0.5, 0.86]]) * [a, b] + [x, y]
    parts = [_draw(kit, _corners(np.vstack([back, back[:1]])),
                   [_tint(color, -0.62), _tint(color, -0.84), _tint(color, -0.62)])]
    if "block" in spec:
        parts += _plug(kit, x, y, a, b, _unit(spec, "block", 0), kit.color(spec.get("block_color", "grey_light")))
    if has_ball and ball_in > 0.02:
        parts += _ball_and_chain(kit, x, y, a, b, ball_in, color)
    if kind != "leak":
        gate = kit.color(spec["gate_color"]) if "gate_color" in spec else _tint(color, 0.62)
        parts += _gate(kit, x, y, a, b, opened, gate)
    parts += [_body(kit, half(-1), color, toward=(1, 0)), _body(kit, half(1), color, toward=(1, 0), light=-0.02, dark=-0.5)]
    shine = np.array([[-0.8, -0.72], [-0.66, -0.84], [-0.56, -0.6], [-0.66, -0.4], [-0.82, -0.52]])
    if notched[-1]:
        shine = shine * [1, 0.6] + [0, -0.16]
    shine = shine * [a, b] + [x, y]
    parts.append(_draw(kit, _smooth(shine, closed=True), "#FFFFFF", 0.16))
    if has_ball and ball_in <= 0.02:
        parts += _ball_and_chain(kit, x, y, a, b, ball_in, color)
    if kind == "voltage":
        parts += _sensors(kit, x, y, a, b, _unit(spec, "sensor", spec.get("open", 0)), color)
    if sites:
        rows = [(1, _unit(spec, "bound", 0), "ligand_color"),
                (-1, _unit(spec, "bound2", spec.get("bound", 0)), "ligand2_color")]
        for side, bound, field in rows[:sites]:
            dye = kit.color(spec.get(field, spec.get("ligand_color", "purple")))
            dock = np.array([x + side * notch[0], y + notch[1] - 0.02 * a])
            spot = _glide([dock + [side * 0.55 * a, -0.62 * b], dock + [side * 0.1 * a, -0.45 * b], dock], _ease(bound))
            parts += _balls(kit, [spot], notch_r * 0.88, dye, _ease(bound, 0, 0.25))
    top = b * (1.72 if sites else 1.42 if "block" in spec else 1.0)
    reach = a * (1.42 if sites else 1.13 if has_ball else 1.0)
    parts.append(_span(kit, x - (reach if sites == 2 else a), y - top, x + reach, y + b + (0.86 * a if has_ball else 0)))
    return m.VGroup(*parts)


def _gate(kit: Kit, x: float, y: float, a: float, b: float, opened: float, color: str) -> list[m.VMobject]:
    """The two gate leaves, hinged in the walls below the narrow part of the pore."""
    length, thick = 0.38 * a, 0.095 * a
    turn = np.radians(8 + 80 * opened)
    leaf = np.array([[-0.1, 0], [0.0, -0.9], [0.5, -0.75], [0.95, -0.45], [1.0, 0.1], [0.92, 0.6], [0.5, 0.85], [0.0, 0.9]])
    curves = []
    for side in (-1, 1):
        px = leaf * [length, thick]
        px = np.stack([px[:, 0] * np.cos(turn) - px[:, 1] * np.sin(turn),
                       px[:, 0] * np.sin(turn) + px[:, 1] * np.cos(turn)], axis=1)
        curves.append(_smooth(px * [-side, 1] + [x + side * 0.38 * a, y + 0.45 * b], closed=True))
    return [_draw(kit, curves, color, 1.0, _tint(color, -0.6), 2.0)]


def _sensors(kit: Kit, x: float, y: float, a: float, b: float, up: float, color: str) -> list[m.VMobject]:
    """The charged helices that slide in the walls, linked to the gate's hinges."""
    half, wide = 0.3 * b, 0.125 * a
    centre = y + b * (0.1 - 0.36 * up)
    spots = np.array([[x + s * 0.55 * a, centre] for s in (-1, 1)])
    slot = [_capsule(x + s * 0.55 * a, y - 0.08 * b, wide * 1.35, 0.5 * b) for s in (-1, 1)]
    link = [_smooth([[px, centre + half], [px - s * 0.03 * a, (centre + half + y + 0.46 * b) / 2 + 0.02 * b],
                     [x + s * 0.41 * a, y + 0.46 * b]]) for s, (px, _) in zip((-1, 1), spots, strict=True)]
    marks = np.array([[px, centre + half * k] for px, _ in spots for k in (-0.66, -0.22, 0.22, 0.66)])
    light = _tint(color, 0.7)
    return [_draw(kit, slot, _tint(color, -0.72)),
            _draw(kit, link, stroke=light, width=max(2.0, 0.045 * a)),
            _draw(kit, [_capsule(px, centre, wide, half) for px, _ in spots], light, 1.0, _tint(color, -0.5), 2.0),
            _draw(kit, _plus(marks, wide * 1.15), stroke=kit.color("red"), width=max(2.0, wide * 0.32))]


def _capsule(cx: float, cy: float, half_w: float, half_h: float) -> np.ndarray:
    """A vertical capsule's closed outline."""
    turn = np.linspace(0, np.pi, 9)
    arc = np.stack([np.cos(turn), -np.sin(turn)], axis=1) * half_w
    points = np.vstack([arc + [0, half_w - half_h], -arc + [0, half_h - half_w]]) + [cx, cy]
    return _corners(np.vstack([points, points[:1]]))


def _ball_and_chain(kit: Kit, x: float, y: float, a: float, b: float, inside: float, color: str) -> list[m.VMobject]:
    """The inactivation ball on its chain, somewhere between hanging free and plugging the pore."""
    r = 0.255 * a
    anchor = np.array([x + 0.66 * a, y + 0.93 * b])
    rest, plug = np.array([x + 0.86 * a, y + b + 0.42 * a]), np.array([x, y + 0.36 * b])
    at = _glide([rest, [x + 0.3 * a, y + b + 0.62 * a], [x, y + b + 0.3 * a], plug], _ease(inside))
    sag = np.array([(anchor[0] + at[0]) / 2 + 0.1 * a * (1 - inside), max(anchor[1], at[1]) + (0.12 + 0.2 * inside) * a])
    chain = np.stack([anchor, (anchor + sag) / 2 + [0.1 * a, 0], sag, at + [0, r * 0.6]])
    dye = _tint(color, 0.25)
    return [_draw(kit, _smooth(chain), stroke=dye, width=max(2.5, 0.055 * a)), *_balls(kit, [at], r, dye)]


def _plug(kit: Kit, x: float, y: float, a: float, b: float, block: float, color: str) -> list[m.VMobject]:
    """The Mg2+ ion: lodged above the narrow part of the pore, or on its way out."""
    r, shown = 0.225 * a, _ease(block, 0.0, 0.35)
    at = np.array([[x, y + b * (-0.17 - 1.05 * (1 - _ease(block)))]])
    parts = _balls(kit, at, r, color, shown)
    if r > 9 and shown > 0:
        marks = at + np.array([[-0.38 * r, 0.05 * r], [0.38 * r, 0.05 * r]])
        parts.append(_draw(kit, _plus(marks, r * 0.55), stroke="#222222", width=max(2.0, r * 0.14), stroke_opacity=shown))
    return parts


def pentamer_top(spec: dict, kit: Kit) -> m.Mobject:
    """The five-subunit receptor seen from outside: five lobes around a pore that dilates.

    Fields:
        x, y: Centre (px).
        r: Outer radius (px), default 170.
        color: Subunits, default ``teal``.
        alpha_color: The two subunits that hold the binding sites, default ``blue``.
        open: 0 pore pinched shut, 1 wide open (the lobes twist as it opens). Default 0.
        bound: 0 sites empty, 1 a transmitter in each of the two sites. Default 0.
        ligand_color: Transmitters, default ``purple``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec.get("r", 170))
    opened, bound = _ease(_unit(spec, "open", 0)), _unit(spec, "bound", 0)
    base, alpha = kit.color(spec.get("color", "teal")), kit.color(spec.get("alpha_color", "blue"))
    pore = r * (0.06 + 0.17 * opened)
    twist = np.radians(16 * opened)
    centre = np.array([x, y])
    parts = [_draw(kit, _discs(centre[None], r * 0.6), _tint(base, -0.88))]

    def polar(radius: float | np.ndarray, angle: float | np.ndarray) -> np.ndarray:
        """Points at a radius and clockwise angle from the top."""
        return centre + np.stack([radius * np.sin(angle), -radius * np.cos(angle)], axis=-1)

    # one subunit as (share of its half sector, radius): a wedge with a bulging outer face
    lobe = np.array([[0.0, 0.0], [-0.62, 0.02], [-0.93, 0.13], [-0.97, 0.4], [-0.98, 0.65], [-0.86, 0.87], [-0.48, 0.985],
                     [0.0, 1.0], [0.5, 0.97], [0.88, 0.85], [0.98, 0.63], [0.97, 0.4], [0.93, 0.13], [0.62, 0.02]])
    radii = pore + (r - pore) * lobe[:, 1]
    angles = lobe[:, 0] * (np.pi / 5 - 0.012 * r / radii)
    helices = np.array([[0.0, 0.17], [-0.42, 0.45], [0.42, 0.45], [0.0, 0.68]])
    for i in range(5):
        middle = i * 2 * np.pi / 5
        dye = alpha if i in (0, 2) else base
        points = polar(radii, middle + angles + twist * (1 - lobe[:, 1]))
        way = (float(np.sin(middle)), float(-np.cos(middle)))
        parts.append(_draw(kit, _smooth(points, closed=True), [_tint(dye, -0.55), _tint(dye, -0.15), _tint(dye, 0.1)], 1.0,
                           _tint(dye, RIM), 3.0, toward=way))
        reach = pore + (r - pore) * helices[:, 1]
        rings = polar(reach, middle + helices[:, 0] * np.pi / 5 + twist * (1 - helices[:, 1]))
        size = r * np.array([0.062, 0.075, 0.075, 0.075])
        parts += [_draw(kit, _discs(rings, size), _tint(dye, -0.5)),
                  _draw(kit, _discs(rings - 0.012 * r, size * 0.8), _tint(dye, 0.3))]
    for i in (0, 2):
        dock = i * 2 * np.pi / 5 + np.pi / 5
        site = polar(r * 0.79, dock)
        parts.append(_draw(kit, _discs(site[None], r * 0.095), "#000000", 0.75))
        spot = polar(r * (0.79 + 0.32 * (1 - _ease(bound))), dock)
        parts += _balls(kit, [spot], r * 0.085, kit.color(spec.get("ligand_color", "purple")), _ease(bound, 0, 0.3))
    edge = r * (1.21 if "bound" in spec else 1.03)
    parts.append(_span(kit, x - edge, y - edge, x + edge, y + edge))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- pumps and carriers

DEPTHS = np.array([-0.86, -0.58, -0.3, 0.0, 0.3, 0.58, 0.86])
OCCLUDED = np.array([0.025, 0.05, 0.21, 0.27, 0.21, 0.05, 0.025])
OUTWARD = np.array([0.5, 0.42, 0.33, 0.27, 0.13, 0.03, 0.025])


def _rocker(kit: Kit, x: float, y: float, a: float, b: float, facing: float, color: str) -> list[m.VMobject]:
    """Two bundles that rock around a central pocket.

    Args:
        kit: Unit conversion.
        x: Centre x (px).
        y: Centre y (px).
        a: Half width (px).
        b: Half height (px).
        facing: -1 open to the inside, 0 shut on both sides, 1 open to the outside.
        color: Hex colour.

    Returns:
        The dark back wall and the two halves.
    """
    goal = OUTWARD if facing > 0 else OUTWARD[::-1]
    gap = OCCLUDED + (goal - OCCLUDED) * abs(facing)
    outer = np.array([[0.62, -1.0], [0.88, -0.86], [0.97, -0.5], [0.88, -0.12], [0.88, 0.22], [0.95, 0.56], [0.86, 0.88],
                      [0.6, 1.0]])
    outer[:, 0] += 0.09 * facing * -outer[:, 1] - 0.05
    inner = np.stack([gap, DEPTHS], axis=1)[::-1]
    # rounded lips: the ends of each half close halfway between its two faces
    face = outer[[0, -1], 0].copy()
    outer[0], outer[-1] = [max(0.72 * face[0] + 0.28 * gap[0], gap[0] + 0.2), -0.99], [max(0.72 * face[1] + 0.28 * gap[-1], gap[-1] + 0.2), 0.99]
    outer[1, 0], outer[-2, 0] = max(outer[1, 0], outer[0, 0] + 0.14), max(outer[-2, 0], outer[-1, 0] + 0.14)
    lips = np.array([[gap[-1] + 0.07, 0.95]]), np.array([[gap[0] + 0.07, -0.95]])
    half = np.vstack([outer, lips[0], inner, lips[1]])
    back = np.vstack([[[0.0, -0.76]], np.stack([gap + 0.12, DEPTHS], axis=1), [[0.0, 0.76]],
                      np.stack([-gap - 0.12, DEPTHS], axis=1)[::-1]])
    place = np.array([x, y])
    return [_draw(kit, _smooth(back * [a, b] + place, closed=True), _tint(color, -0.8)),
            _body(kit, half * [-a, b] + place, color),
            _body(kit, half * [a, b] + place, color, light=-0.02, dark=-0.5)]


def _travel(t: float, start: float, end: float, points: list, arriving: bool) -> tuple[np.ndarray, float]:
    """Where a passenger is on its way in or out, and how visible.

    Args:
        t: Cycle position.
        start: When it sets off.
        end: When it arrives.
        points: Bezier control points of the way.
        arriving: Fade in at the start (else fade out at the end).

    Returns:
        The point (px) and the opacity.
    """
    share = _ease(t, start, end)
    linear = float(np.clip((t - start) / (end - start), 0, 1))
    return _glide(points, share), _ease(linear, 0, 0.3) if arriving else 1 - _ease(linear, 0.65, 1.0)


def pump(spec: dict, kit: Kit) -> m.Mobject:
    """The Na+/K+ ATPase. One ``cycle`` moves 3 Na+ out and 2 K+ in for one ATP.

    The turn: 0-0.14 three Na+ enter from below, 0.14-0.25 ATP docks, 0.25-0.36 it leaves its
    phosphate on the pump and goes as ADP, 0.36-0.48 the pump flips outward, 0.48-0.6 Na+
    leaves above, 0.6-0.71 two K+ enter, 0.71-0.78 the phosphate drops off, 0.78-0.88 the pump
    flips back, 0.88-1 K+ leaves below. 0 and 1 are the same picture.

    Fields:
        x, y: Centre of the part inside the membrane (px).
        w, h: Width and height of that part (px), default 180 and 230; the inner lobes reach
            another 0.62 h below. Leave a bilayer gap of 0.8 w, or of 1.0 w centred 0.12 w to the
            left when the beta subunit is shown.
        cycle: 0 to 1, tween it with ``ease: linear``. Default 0.
        color: Palette token, default ``pink``.
        beta: Show the small beta subunit on the left, default true.
        beta_color: Default ``blue_dark``.
        na_color, k_color, atp_color: Default ``red``, ``yellow``, ``gold``.
        ion_r: Ion radius (px), default 0.068 w.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 180)), float(spec.get("h", 230))
    a, b, t = w / 2, h / 2, _unit(spec, "cycle", 0)
    color, gold = kit.color(spec.get("color", "pink")), kit.color(spec.get("atp_color", "gold"))
    r = float(spec.get("ion_r", 0.068 * w))
    facing = -1 + 2 * _ease(t, 0.36, 0.48) - 2 * _ease(t, 0.78, 0.88)
    flip = (facing + 1) / 2

    def at(p: float, q: float) -> np.ndarray:
        """A point in half widths and half heights from the centre."""
        return np.array([x + p * a, y + q * b])

    def blob(cx: float, cy: float, rx: float, ry: float, seed: float) -> np.ndarray:
        """An organic lobe outline."""
        turn = np.linspace(0, 2 * np.pi, 10, endpoint=False)
        bump = 1 + 0.06 * np.sin(2 * turn + seed) + 0.04 * np.sin(3 * turn + 2 * seed)
        return at(cx, cy) + np.stack([rx * a * np.cos(turn) * bump, ry * a * np.sin(turn) * bump], axis=1)

    parts = []
    if spec.get("beta", True):
        beta = np.array([[-1.2, -1.12], [-0.98, -1.2], [-0.8, -1.02], [-0.84, -0.72], [-0.96, -0.5], [-0.96, 0.2],
                         [-0.98, 0.82], [-1.1, 0.96], [-1.22, 0.82], [-1.24, 0.2], [-1.25, -0.5], [-1.38, -0.78]])
        parts.append(_body(kit, beta * [a, b] + [x, y], kit.color(spec.get("beta_color", "blue_dark")), light=0.25))
    actuator = blob(-0.66 + 0.1 * flip, 1.16, 0.4, 0.42, 1.0)
    binder = blob(1.12 - 0.12 * flip, 1.4 - 0.05 * flip, 0.42, 0.45, 2.2)
    phospho = blob(0.62, 1.14, 0.38, 0.4, 0.4)
    parts += [_body(kit, binder, color, light=-0.12, dark=-0.6), _body(kit, actuator, color, light=0.0, dark=-0.5)]

    rows = _rocker(kit, x, y, a, b, facing, color)
    parts.append(rows[0])
    site = {"na": [at(0, -0.24), at(0, 0.0), at(0, 0.24)], "k": [at(0, -0.13), at(0, 0.13)]}
    cargo = []
    for i, home in enumerate(site["na"]):
        if t < 0.48:
            lag = 0.02 * i
            way = [at(-0.35 + 0.3 * i, 2.15), at(-0.02, 1.6), at(0, 0.8), home]
            cargo.append(("na_color", "red", *_travel(t, lag, 0.1 + lag, way, True)))
        elif t < 0.605:
            lag = 0.02 * i
            way = [home, at(0, -0.8), at(0.05 * (i - 1), -1.3), at(-0.45 + 0.45 * i, -1.75)]
            cargo.append(("na_color", "red", *_travel(t, 0.48 + lag, 0.56 + lag, way, False)))
    for i, home in enumerate(site["k"]):
        lag = 0.02 * i
        if 0.6 < t < 0.88:
            way = [at(-0.4 + 0.8 * i, -1.75), at(0, -1.3), at(0, -0.8), at(0, 0.13 - 0.26 * i)]
            cargo.append(("k_color", "yellow", *_travel(t, 0.6 + lag, 0.69 + lag, way, True)))
        elif t >= 0.88:
            way = [at(0, 0.13 - 0.26 * i), at(0, 0.8), at(-0.02, 1.6), at(-0.25 + 0.4 * i, 2.15)]
            cargo.append(("k_color", "yellow", *_travel(t, 0.88 + lag, 0.98 + lag, way, False)))
    for field, default, spot, shown in cargo:
        parts += _balls(kit, [spot], r, kit.color(spec.get(field, default)), shown)
    parts += rows[1:]
    parts.append(_body(kit, phospho, color, light=0.05, dark=-0.45))

    size, tail = 0.175 * a, np.radians(205)
    dock = at(1.14, 1.42)
    held = at(0.62, 1.18)
    if 0.14 < t < 0.29:
        spot, shown = _travel(t, 0.14, 0.24, [at(1.75, 2.1), at(1.6, 1.8), dock], True)
        parts += _nucleotide(kit, spot, size, 3, gold, tail, shown)
    elif 0.29 <= t < 0.37:
        spot, shown = _travel(t, 0.3, 0.37, [dock, at(1.6, 1.8), at(1.75, 2.1)], False)
        parts += _nucleotide(kit, spot, size, 2, _tint(gold, -0.35), tail, shown)
    if 0.29 <= t < 0.79:
        moved = _ease(t, 0.29, 0.33)
        spot = _phosphate(dock, size, 2, tail) * (1 - moved) + held * moved
        shown = 1.0
        if t > 0.71:
            spot, shown = _travel(t, 0.71, 0.78, [held, at(0.55, 1.6), at(0.5, 2.1)], False)
        parts.append(_draw(kit, _discs(spot[None], size * 1.45), gold, 0.32 * moved * shown))
        parts += _balls(kit, [spot], size * (0.46 + 0.32 * moved), gold, shown)
    parts.append(_span(kit, x - (1.42 if spec.get("beta", True) else 1.08) * a, y - 1.88 * b, x + 1.95 * a, y + 2.3 * b))
    return m.VGroup(*parts)


def carrier(spec: dict, kit: Kit) -> m.Mobject:
    """A transporter that rocks between facing out and facing in; never open on both sides.

    ``symport``: driver and cargo board together, cross together, leave together, and the empty
    carrier rocks back. ``antiport``: the driver crosses, then the cargo rides the return trip.
    ``uniport``: the cargo crosses alone. 0 and 1 are the same picture. Boarding 0-0.2, rock
    0.24-0.42, leaving 0.44-0.6 (antiport: driver leaves 0.4-0.52, cargo boards 0.52-0.66),
    rock back 0.7-0.86, antiport cargo leaves 0.86-1.

    Fields:
        x, y: Centre (px), on the membrane's centre line.
        w, h: Size (px), default 170 and 220. Leave a bilayer gap of 0.76 w.
        cycle: 0 to 1, tween it with ``ease: linear``. Default 0.
        mode: ``symport``, ``antiport`` or ``uniport``. Default ``symport``.
        direction: Which way the driver (the cargo in a uniport) travels: ``in`` (down) or ``out``
            (up). Default ``in``. In an antiport the cargo goes the other way.
        color: Palette token, default ``teal``.
        driver_color, cargo_color: Default ``red`` and ``purple``.
        driver_count, cargo_count: 1 or 2 each, default 1.
        cargo_shape: ``ball`` or ``hexagon`` (a sugar), default ``ball``.
        ion_r, cargo_r: Radii (px), default 0.07 w and 0.085 w.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 170)), float(spec.get("h", 220))
    a, b, t = w / 2, h / 2, _unit(spec, "cycle", 0)
    mode, sign = spec.get("mode", "symport"), 1 if spec.get("direction", "in") == "in" else -1
    facing = sign * (1 - 2 * _ease(t, 0.24, 0.42) + 2 * _ease(t, 0.7, 0.86))
    rows = _rocker(kit, x, y, a, b, facing, kit.color(spec.get("color", "teal")))

    def at(p: float, q: float) -> np.ndarray:
        """A point in half widths and half heights, ``q`` positive toward the driver's goal."""
        return np.array([x + p * a, y + sign * q * b])

    def trip(home: tuple, lane: float, forward: bool, lag: float) -> tuple[np.ndarray, float] | None:
        """Where a passenger is now: ``forward`` rides the first rock, else the return."""
        way = 1 if forward else -1
        enter = [at(lane, -1.7 * way), at(0, -1.2 * way), at(0, -0.6 * way), at(*home)]
        leave = [at(*home), at(0, 0.6 * way), at(0, 1.2 * way), at(lane, 1.7 * way)]
        if forward:
            on, off = (0.0, 0.16), (0.4, 0.5) if mode == "antiport" else (0.44, 0.58)
        else:
            on, off = (0.51, 0.64), (0.86, 0.97)
        on, off = [v + lag for v in on], [v + lag for v in off]
        if t < off[0]:
            return _travel(t, *on, enter, True) if t > on[0] else None
        return _travel(t, *off, leave, False) if t < off[1] else None

    r, big = float(spec.get("ion_r", 0.07 * w)), float(spec.get("cargo_r", 0.085 * w))
    drivers = 0 if mode == "uniport" else int(spec.get("driver_count", 1))
    cargos = int(spec.get("cargo_count", 1))
    together = mode == "symport"
    riders = []
    for i in range(drivers):
        home = (0.115 * (2 * i - 1) if drivers > 1 else 0.0, -0.13 if together else 0.0)
        riders.append((trip(home, -0.45 + 0.4 * i, True, 0.02 * i), r, "driver_color", "red", False))
    for i in range(cargos):
        home = (0.0, (0.17 if together else 0.0) + 0.24 * (i - (cargos - 1) / 2))
        riders.append((trip(home, 0.45 - 0.4 * i, mode != "antiport", 0.02 * i + (0.02 if together else 0)), big,
                       "cargo_color", "purple", spec.get("cargo_shape", "ball") == "hexagon"))
    parts = [rows[0]]
    for place, radius, field, default, sugar in riders:
        if place is None:
            continue
        dye, (spot, shown) = kit.color(spec.get(field, default)), place
        if sugar:
            turn = np.arange(7) * np.pi / 3
            ring = spot + radius * 1.12 * np.stack([np.cos(turn), np.sin(turn)], axis=1)
            parts.append(_draw(kit, _corners(ring), [_tint(dye, 0.3), _tint(dye, -0.3)], shown, _tint(dye, 0.55), 2.0,
                               toward=(1, 1)))
        else:
            parts += _balls(kit, [spot], radius, dye, shown)
    parts += rows[1:]
    parts.append(_span(kit, x - a, y - 1.85 * b, x + a, y + 1.85 * b))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- metabotropic signalling


def gpcr(spec: dict, kit: Kit) -> m.Mobject:
    """A G-protein-coupled receptor: one chain that crosses the membrane seven times.

    Fields:
        x, y: Centre (px), on the membrane's centre line.
        w, h: Width and height of the seven helices (px), default 230 and 190; loops add about
            0.2 h above and below. Leave a bilayer gap of 0.96 w.
        bound: 0 pocket empty, 1 the ligand sits in the pocket on top. Default 0.
        active: 0 at rest, 1 the right-hand helices have swung out and the lower side is open for a
            G protein. Default 0.
        color: Palette token, default ``blue``.
        ligand_color: Default ``purple``.
        tail: Draw the long chain ends, default true.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 230)), float(spec.get("h", 190))
    bound, active = _unit(spec, "bound", 0), _ease(_unit(spec, "active", 0))
    color = kit.color(spec.get("color", "blue"))
    wide = w * 0.15
    top_x = np.array([-0.42, -0.29, -0.155, 0.0, 0.15, 0.285, 0.42])
    low_x = np.array([-0.4, -0.27, -0.15, -0.02, 0.12, 0.255, 0.4])
    top_y = np.array([-0.47, -0.5, -0.44, -0.2, -0.45, -0.5, -0.46])
    low_y = np.array([0.46, 0.5, 0.47, 0.44, 0.5, 0.5, 0.46])
    low_x = low_x + active * np.array([-0.05, -0.05, -0.05, -0.03, 0.12, 0.15, 0.08])
    low_y = low_y + active * np.array([0, 0, 0, -0.05, -0.02, -0.06, 0])
    top = np.stack([x + top_x * w, y + top_y * h], axis=1)
    low = np.stack([x + low_x * w, y + low_y * h], axis=1)

    def loop(p: np.ndarray, q: np.ndarray, rise: float) -> np.ndarray:
        """A loop between two helix ends."""
        mid = (p + q) / 2
        lift = np.array([0, rise * h])
        return _smooth([p, p + [(q[0] - p[0]) * 0.02, lift[1] * 0.6], mid + lift, q + [(p[0] - q[0]) * 0.02, lift[1] * 0.6], q])

    inset = np.array([0, 0.06 * h])
    loops = [loop(top[i] + inset, top[i + 1] + inset, -rise) for i, rise in ((1, 0.2), (3, 0.34), (5, 0.2))]
    loops += [loop(low[i] - inset, low[i + 1] - inset, rise) for i, rise in ((0, 0.18), (2, 0.18), (4, 0.24))]
    if spec.get("tail", True):
        nose, end = top[0], low[6]
        loops.append(_smooth([nose + inset, nose + [-0.02 * w, -0.12 * h], nose + [-0.11 * w, -0.17 * h],
                              nose + [-0.1 * w, -0.3 * h], nose + [0.02 * w, -0.33 * h]]))
        loops.append(_smooth([end - inset, end + [0.01 * w, 0.12 * h], end + [0.1 * w, 0.17 * h], end + [0.09 * w, 0.29 * h],
                              end + [-0.03 * w, 0.33 * h]]))
    lit = _tint(color, 0.18 * active) if active else color
    parts = [_draw(kit, loops, stroke=_tint(lit, -0.45), width=max(4.0, w * 0.034)),
             _draw(kit, loops, stroke=_tint(lit, 0.3), width=max(2.0, w * 0.018))]
    for i in (1, 3, 5):
        parts += _rod(kit, tuple(top[i]), tuple(low[i]), wide, lit, 0.32)
    dock = np.array([x + 0.0 * w, y - 0.33 * h])
    spot = _glide([dock + [0.25 * w, -0.6 * h], dock + [0.02 * w, -0.5 * h], dock], _ease(bound))
    ligand = _balls(kit, [spot], w * 0.075, kit.color(spec.get("ligand_color", "purple")), _ease(bound, 0, 0.25))
    parts += ligand
    for i in (0, 2, 4, 6):
        parts += _rod(kit, tuple(top[i]), tuple(low[i]), wide, lit)
    parts.append(_span(kit, x - 0.6 * w, y - 1.02 * h, x + 0.66 * w, y + 0.82 * h))
    return m.VGroup(*parts)


def g_protein(spec: dict, kit: Kit) -> m.Mobject:
    """The G protein: alpha, beta and gamma hanging from the membrane's inner face by lipids.

    Fields:
        x: Centre of the assembled trimer (px).
        y: Inner face of the membrane (px); the protein hangs below, its anchors reach up.
        w: Width of the assembled trimer (px), default 260; it is about 0.55 w tall.
        swap: 0 GDP in alpha's pocket, 1 GTP in its place (GDP leaves first). Default 0.
        split: 0 together, 1 alpha and beta-gamma have slid apart. Default 0.
        alpha_dx, bg_dx: How far each slides (px), default -0.4 w and 0.4 w.
        hydrolyse: 0 GTP, 1 its last phosphate has left and it is GDP again. Default 0. With
            ``split`` back at 0 the picture equals the start.
        anchor: Length of the lipid anchors (px), default 0.16 w.
        alpha_color, beta_color, gamma_color: Default ``teal``, ``blue_dark``, ``blue``.
        gtp_color, gdp_color: Default ``gold`` and ``grey``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec.get("w", 260))
    swap, split, spent = _unit(spec, "swap", 0), _unit(spec, "split", 0), _unit(spec, "hydrolyse", 0)
    alpha, beta, gamma = (kit.color(spec.get(f, d)) for f, d in
                          (("alpha_color", "teal"), ("beta_color", "blue_dark"), ("gamma_color", "blue")))
    gold, grey = kit.color(spec.get("gtp_color", "gold")), kit.color(spec.get("gdp_color", "grey"))
    dx_a, dx_b = float(spec.get("alpha_dx", -0.4 * w)), float(spec.get("bg_dx", 0.4 * w))
    left, right = np.array([x + dx_a * split, y]), np.array([x + dx_b * split, y])
    reach = float(spec.get("anchor", 0.16 * w))

    def lipid(at: np.ndarray, px: float) -> np.ndarray:
        """A wavy lipid anchor going up from the protein."""
        s = np.linspace(0, 1, 9)
        return _smooth(np.stack([at[0] + px * w + 0.012 * w * np.sin(s * 5 * np.pi), y + 0.06 * w - s * (reach + 0.06 * w)],
                                axis=1))

    parts = [_draw(kit, [lipid(left, -0.36), lipid(left, -0.32), lipid(right, 0.43), lipid(right, 0.47)],
                   stroke=kit.color("grey_light"), width=max(2.5, 0.013 * w))]
    # gamma: a slim helix along the outside of beta
    parts += _rod(kit, tuple(right + [0.445 * w, 0.03 * w]), tuple(right + [0.37 * w, 0.5 * w]), 0.085 * w, gamma)
    # beta: a seven-bladed propeller
    hub, turn = right + [0.235 * w, 0.275 * w], np.linspace(0, 2 * np.pi, 56, endpoint=False)
    edge = 0.165 * w * (1 + 0.075 * np.cos(7 * turn))
    parts.append(_body(kit, hub + np.stack([edge * np.cos(turn), edge * np.sin(turn)], axis=1), beta, (1, 1), 0.3, -0.35))
    spokes = np.arange(7) * 2 * np.pi / 7 + np.pi / 7
    blades = []
    for s in spokes:
        way, side = np.array([np.cos(s), np.sin(s)]), np.array([-np.sin(s), np.cos(s)])
        blades.append(_smooth([hub + 0.045 * w * way, hub + 0.095 * w * way + 0.018 * w * side, hub + 0.145 * w * way]))
    parts.append(_draw(kit, blades, stroke=_tint(beta, -0.55), width=max(2.0, 0.012 * w)))
    parts.append(_draw(kit, _discs(hub[None], 0.035 * w), _tint(beta, -0.65), 1.0, _tint(beta, 0.3), 2.0))
    # alpha: a globule with a nucleotide cleft and an arm that reaches over beta
    lit = _tint(alpha, 0.2 * _ease(swap, 0.7, 1) * (1 - _ease(spent, 0.5, 1)))
    outline = np.array([[-0.42, 0.045], [-0.25, 0.03], [-0.05, 0.035], [0.12, 0.03], [0.215, 0.05], [0.21, 0.095], [0.1, 0.115],
                        [0.055, 0.17], [0.065, 0.28], [0.06, 0.4], [-0.01, 0.5], [-0.14, 0.53], [-0.28, 0.52], [-0.38, 0.465],
                        [-0.415, 0.395], [-0.35, 0.35], [-0.24, 0.352], [-0.165, 0.33], [-0.14, 0.275], [-0.17, 0.215],
                        [-0.26, 0.195], [-0.38, 0.2], [-0.475, 0.185], [-0.51, 0.115]]) * w
    cleft = np.array([[-0.4, 0.17], [-0.12, 0.17], [-0.11, 0.38], [-0.38, 0.38], [-0.44, 0.28]]) * w
    parts.append(_draw(kit, _smooth(left + cleft, closed=True), _tint(alpha, -0.75)))
    parts.append(_body(kit, left + outline, lit, (0.6, 1), 0.18, -0.45))
    pocket = left + np.array([-0.365, 0.275]) * w
    size = 0.05 * w
    seat, rise = pocket, 0.0
    if swap < 0.5:
        away = _glide([seat, seat + [-0.2 * w, 0.0], seat + [-0.22 * w, 0.32 * w]], _ease(swap, 0, 0.5))
        parts += _nucleotide(kit, away, size, 2, grey, rise, 1 - _ease(swap, 0.3, 0.5))
    if swap > 0.45:
        spot = _glide([seat + [0.05 * w, 0.48 * w], seat + [-0.32 * w, 0.42 * w], seat + [-0.28 * w, 0.0], seat], _ease(swap, 0.45, 1.0))
        shown = _ease(swap, 0.45, 0.65)
        if spent > 0:
            parts += _nucleotide(kit, spot, size, 2, _mix(gold, grey, _ease(spent, 0.3, 1.0)), rise, shown)
            last = _phosphate(spot, size, 2, rise)
            free = _glide([last, last + [-0.1 * w, 0.0], last + [-0.36 * w, 0.02 * w], last + [-0.3 * w, 0.42 * w]], _ease(spent))
            parts += _balls(kit, [free], size * 0.46, gold, shown * (1 - _ease(spent, 0.65, 1.0)))
        else:
            parts += _nucleotide(kit, spot, size, 3, gold, rise, shown)
    parts.append(_span(kit, x - 0.72 * w + min(dx_a, 0), y - reach, x + 0.52 * w + max(dx_b, 0), y + 0.84 * w))
    return m.VGroup(*parts)


def enzyme_membrane(spec: dict, kit: Kit) -> m.Mobject:
    """A membrane enzyme such as adenylate cyclase: two helix bundles over two catalytic lobes.

    Fields:
        x, y: Centre of the part inside the membrane (px).
        w, h: Width (px) and height of the helices (px), default 230 and 170; the lobes hang
            another 0.75 h below. Leave a bilayer gap of 0.92 w.
        active: 0 lobes apart and dim, 1 closed around a glowing active site. Default 0.
        made: 0 no product, 1 all ``count`` second messengers made and scattered. Default 0.
        count: Product molecules, default 14.
        spread: Half width of the product cloud (px), default 0.95 w.
        drop: Depth of the cloud below the lobes (px), default 0.8 h.
        r: Product radius (px), default 0.036 w.
        color: Palette token, default ``green``.
        product_color, glow_color: Default ``gold`` both.
        seed: Scatter seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, w, h = float(spec["x"]), float(spec["y"]), float(spec.get("w", 230)), float(spec.get("h", 170))
    active, made = _ease(_unit(spec, "active", 0)), _unit(spec, "made", 0)
    base, gold = kit.color(spec.get("color", "green")), kit.color(spec.get("product_color", "gold"))
    color = _tint(base, -0.22 * (1 - active))
    wide = 0.135 * w
    parts = []
    for side in (-1, 1):
        links = [_smooth([[x + side * p * w, y - 0.44 * h], [x + side * (p + 0.055) * w, y - 0.62 * h],
                          [x + side * (p + 0.11) * w, y - 0.44 * h]]) for p in (0.13, 0.27)]
        parts.append(_draw(kit, links, stroke=_tint(color, 0.3), width=max(2.5, 0.02 * w)))
        for p, shade in ((0.25, 0.32), (0.13, 0.0), (0.38, 0.0)):
            parts += _rod(kit, (x + side * p * w, y - (0.5 if shade else 0.46) * h),
                          (x + side * (p - 0.01) * w, y + 0.52 * h), wide, color, shade)
    lobe = np.array([[0.02, 0.0], [0.12, -0.1], [0.3, -0.12], [0.43, 0.02], [0.46, 0.22], [0.38, 0.42], [0.22, 0.5],
                     [0.08, 0.43], [0.015, 0.31], [0.075, 0.2], [0.06, 0.09]]) * w
    shift = 0.06 * w * (1 - active)
    mouth = np.array([x, y + 0.6 * h + 0.2 * w])
    for side in (-1, 1):
        points = lobe * [side, 1] + [x + side * shift, y + 0.6 * h]
        parts.append(_body(kit, points, color, light=0.14 if side < 0 else 0.0, dark=-0.4 if side < 0 else -0.52))
    glow = kit.color(spec.get("glow_color", "gold"))
    for radius, strength in ((0.1, 0.22), (0.065, 0.4), (0.035, 0.9)):
        parts.append(_draw(kit, _discs(mouth[None], radius * w), glow, strength * active))
    count, rng = int(spec.get("count", 14)), np.random.default_rng(int(spec.get("seed", 1)))
    spread, drop = float(spec.get("spread", 0.95 * w)), float(spec.get("drop", 0.8 * h))
    floor, r = y + 0.6 * h + 0.56 * w, float(spec.get("r", 0.036 * w))
    goals = _scatter(count, x - spread, floor, x + spread, floor + drop, 2.6 * r, int(spec.get("seed", 1)))
    goals = goals[rng.permutation(len(goals))]
    seen: dict[float, list] = {}
    for i, goal in enumerate(goals):
        t = float(np.clip(made * (count + 5) - i, 0, 6)) / 6 if count else 0.0
        if made >= 1:
            t = 1.0
        if t > 0:
            exit_ = np.array([x, y + 0.6 * h + 0.48 * w])
            spot = _glide([mouth, exit_, exit_ * 0.6 + goal * 0.4, goal], 1 - (1 - t) ** 2)
            seen.setdefault(round(_ease(t, 0, 0.25), 2), []).append(spot)
    for shown, spots in seen.items():
        parts += _balls(kit, spots, r, gold, shown)
    side_reach = max(spread + r, 0.54 * w)
    parts.append(_span(kit, x - side_reach, y - 0.66 * h, x + side_reach, floor + drop + r))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- vesicle


def _omega(crest: float, neck: float, fillet: float, patch: float) -> tuple[np.ndarray, float, float, float]:
    """Mid-line of a membrane whose vesicle has opened: flat, up around the vesicle, flat.

    Args:
        crest: Height of the vesicle's top above the plasma membrane (px).
        neck: Distance from the axis to where the flat part starts to bend (px).
        fillet: Radius of that bend (px).
        patch: Half width of the flat part (px).

    Returns:
        The dense path ``(x, height)``, the vesicle's radius, its centre height and the angle
        at which the bend meets it.
    """
    crest = max(crest, 0.4)
    radius = (neck ** 2 + crest ** 2) / (2 * crest) - fillet
    centre = crest - radius
    lean = float(np.arctan2(centre - fillet, neck))
    bend = np.linspace(-np.pi / 2, lean, 30)
    rise = np.stack([-neck + fillet * np.cos(bend), fillet + fillet * np.sin(bend)], axis=1)
    sweep = np.linspace(np.pi + lean, np.pi / 2, 90)[1:]
    dome = np.stack([radius * np.cos(sweep), centre + radius * np.sin(sweep)], axis=1)
    flat = np.stack([np.linspace(-patch, -neck, 30)[:-1], np.zeros(29)], axis=1)
    left = np.vstack([flat, rise, dome])
    return np.vstack([left, (left * [-1, 1])[::-1][1:]]), radius, centre, lean


def vesicle(spec: dict, kit: Kit) -> m.Mobject:
    """A synaptic vesicle over its patch of plasma membrane: it docks, fuses, spills and flattens.

    ``fuse``: 0-0.15 the vesicle is pulled into contact, 0.28 the two membranes join and a narrow
    pore opens, about 0.5 an omega shape, 1 flat with all transmitter in the cleft.

    Fields:
        x, y: Point on the plasma membrane's centre line, under the vesicle (px).
        r: Outer radius (px), default 110.
        thickness: Of both membranes (px), default 0.4 r; use the same in the ``bilayer``.
        patch: Width of plasma membrane drawn here (px), default 4.8 r. Give the ``bilayer`` a gap
            ``[x, patch]`` and the seam disappears.
        side: Where the cytoplasm (and the vesicle) is: ``above`` or ``below``. Default ``above``.
        gap: Free distance between vesicle and membrane before docking (px), default 0.42 r.
            Tween it from a large value to bring the vesicle in.
        fuse: 0 to 1, see above. Default 0.
        snares: Draw the SNARE coils, default true.
        zip: 0 SNAREs splayed apart, 1 coiled together, pulling the vesicle down. Default 0;
            fusing zips them in any case.
        calcium: 0 to 1, Ca2+ arrives from the sides and docks on synaptotagmin. Synaptotagmin
            exists only if this field is given.
        count: Transmitter molecules, default 26.
        dot_r: Their radius (px), default 0.062 r.
        cleft: How deep they spill (px), default 1.5 r.
        spread: How far sideways they spill (px), default 1.7 r.
        color, tail_color: Membranes, default ``grey`` both; vesicle_color: the free vesicle's heads,
            default ``color``.
        transmitter_color: Default ``purple``.
        v_snare_color, t_snare_color, snap_color: Synaptobrevin ``blue``, syntaxin ``red``,
            SNAP-25 ``green``.
        sensor_color, calcium_color: Synaptotagmin ``teal``, Ca2+ ``blue``.
        seed: Scatter seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup, back to front.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec.get("r", 110))
    thick = float(spec.get("thickness", 0.4 * r))
    head, patch = thick * 0.115, float(spec.get("patch", 4.8 * r)) / 2
    fuse = _unit(spec, "fuse", 0)
    up = -1 if spec.get("side", "above") == "above" else 1
    zipped = max(_unit(spec, "zip", 0), _ease(fuse, 0.0, 0.12))
    ring, fillet = r - thick / 2, 0.78 * thick
    free = float(spec.get("gap", 0.42 * r))
    lift = free * (1 - 0.8 * _ease(zipped)) * (1 - _ease(fuse, 0.0, 0.16))
    neck0 = fillet + thick / 2
    crest0 = ring + fillet + np.sqrt((ring + fillet) ** 2 - neck0 ** 2)
    late, joined = float(np.clip((fuse - 0.28) / 0.72, 0, 1)), fuse >= 0.28
    settle = _ease(fuse, 0.14, 0.28)
    centre = (ring + thick + lift) * (1 - settle) + (crest0 - ring) * settle
    crest = crest0 * (1 - _ease(late, 0.12, 1.0))
    neck = neck0 + (1.05 * r - neck0) * _ease(late, 0.0, 0.85) ** 0.8
    path, radius, middle, lean = _omega(crest, neck, fillet, patch)

    def place(points: np.ndarray | list) -> np.ndarray:
        """From (sideways, height into the cytoplasm) to canvas pixels."""
        return np.asarray(points, dtype=float) * [1, up] + [x, y]

    grey = kit.color(spec.get("color", "grey"))
    own = kit.color(spec["vesicle_color"]) if "vesicle_color" in spec else grey
    tails = _tint(kit.color(spec.get("tail_color", "grey")), -0.25)
    parts = []
    spacing = patch / max(round(patch / (head * 2.15)), 1)
    if joined:
        dye = _mix(own, grey, _ease(late, 0.3, 1.0))
        parts += _membrane(kit, [(place(path), False, True)], thick, head, spacing, dye, tails, 1.0)
    else:
        turn = np.linspace(0, 2 * np.pi, 181)
        circle = np.stack([ring * np.cos(turn), centre + ring * np.sin(turn)], axis=1)
        flat = np.stack([np.linspace(-patch, patch, 200), np.zeros(200)], axis=1)
        parts += _membrane(kit, [(place(flat), False, True)], thick, head, spacing, grey, tails, 1.0)
        parts += _membrane(kit, [(place(circle), True, False)], thick, head, spacing, own, tails, 1.0)

    # transmitter: packed inside, then out through the neck
    count, dot = int(spec.get("count", 26)), float(spec.get("dot_r", 0.062 * r))
    room, depth = r - thick - dot * 1.4, float(spec.get("cleft", 1.5 * r))
    inside = _packed(count, int(spec.get("seed", 1))) * room
    spread = float(spec.get("spread", 1.7 * r))
    goals = _scatter(count, -spread, -thick / 2 - depth, spread, -thick / 2 - 2.5 * dot, 2.6 * dot, int(spec.get("seed", 1)) + 7)
    if not joined:
        spots = inside + [0, centre]
    else:
        order = np.argsort(np.argsort(inside[:, 1] + 0.35 * np.abs(inside[:, 0])))
        begin = 0.02 + 0.42 * order / max(count - 1, 1)
        t = np.clip((late - begin) / 0.5, 0, 1)
        squeeze = crest / crest0
        home = inside * [1, squeeze] + [0, (crest0 - ring) * squeeze]
        width = max(neck - fillet - thick / 2 - dot, 0.0)
        gate = np.stack([np.clip(inside[:, 0] / room, -1, 1) * width, np.zeros(count)], axis=1)
        inner, outer = np.clip(t / 0.4, 0, 1)[:, None], np.clip((t - 0.4) / 0.6, 0, 1)[:, None]
        exits = goals[_partner(gate, goals)]
        first = home + (gate - home) * inner ** 1.5
        spots = np.where(t[:, None] < 0.4, first, gate + (exits - gate) * (1 - (1 - outer) ** 2))
    parts += _balls(kit, place(spots), dot, kit.color(spec.get("transmitter_color", "purple")))

    # where the vesicle's proteins are rooted: on its flank, then on the shoulder of the pore
    low = np.radians(-52)
    if not joined:
        root = np.array([r * np.cos(low), centre + r * np.sin(low)])
        flank = np.array([r * np.cos(np.radians(-20)), centre + r * np.sin(np.radians(-20))])
        inner_x = 0.62 * r
    else:
        shell = radius + thick / 2
        angle = max(low, -lean)
        root = np.array([shell * np.cos(angle), middle + shell * np.sin(angle)])
        angle = max(np.radians(-20), -lean)
        flank = np.array([shell * np.cos(angle), middle + shell * np.sin(angle)])
        inner_x = max(0.62 * r, neck + 0.12 * r)
    floor = thick / 2 + 0.13 * r
    if spec.get("snares", True):
        parts += _snares(kit, spec, place, r, thick, root, inner_x, floor, zipped)
    if "calcium" in spec:
        parts += _synaptotagmin(kit, spec, place, r, flank, inner_x, floor + 0.75 * lift, _unit(spec, "calcium", 0), patch)
    height = 2 * r + thick / 2 + free
    parts.append(_span(kit, x - patch, y + up * height, x + patch, y - up * (thick / 2 + depth + dot)))
    return m.VGroup(*parts)


def _snares(kit: Kit, spec: dict, place: object, r: float, thick: float, root: np.ndarray, inner_x: float,
            floor: float, zipped: float) -> list[m.VMobject]:
    """The SNARE bundle on both sides of the vesicle, zipping from its far end inward.

    Args:
        kit: Unit conversion.
        spec: The vesicle's entry (colours).
        place: Maps (sideways, height) to canvas pixels.
        r: Vesicle radius (px).
        thick: Membrane thickness (px).
        root: Where synaptobrevin leaves the vesicle.
        inner_x: Where syntaxin leaves the plasma membrane.
        floor: Height of the zipped bundle.
        zipped: 0 apart, 1 coiled.

    Returns:
        One dark and one bright path per strand.
    """
    s = np.linspace(0, 1, 49)
    length, swing = 0.92 * r, 0.062 * r
    joint = _ease(zipped * 1.7 - (1 - s) * 0.7) if zipped < 1 else np.ones_like(s)
    joint = np.clip(joint, 0, 1)[:, None]
    base = np.array([inner_x, thick / 2])
    axis = np.stack([inner_x + 0.1 * r + s * length, np.full_like(s, floor)], axis=1)
    curl = np.sin(s * np.pi / 2)
    apart = {"v": root + np.stack([length * 0.95 * curl, 0.1 * r * np.sin(s * 5) + 0.1 * r * s], axis=1),
             "t": base + np.stack([length * (0.45 * s + 0.5 * s ** 2), length * 0.42 * curl], axis=1),
             "p": base + np.stack([0.24 * r + length * (0.3 * s + 0.62 * s ** 2), length * 0.2 * curl], axis=1)}
    start = {"v": root, "t": base, "p": base + [0.24 * r, 0]}
    rows = [("p", "snap_color", "green", 0.0), ("t", "t_snare_color", "red", 2.1), ("v", "v_snare_color", "blue", 4.2)]
    behind, front = [], []
    for key, field, default, phase in rows:
        angle = s * 2 * np.pi * 2.4 + phase
        coil = axis + np.stack([np.zeros_like(s), swing * np.sin(angle)], axis=1)
        grip = _ease(s, 0.0, 0.16)[:, None]
        coil = start[key] * (1 - grip) + coil * grip
        line = apart[key] + (coil - apart[key]) * joint
        dye = kit.color(spec.get(field, default))
        near = np.cos(angle) > 0
        curves = [[], []]
        cut = np.flatnonzero(np.diff(near.astype(int))) + 1
        for lo, hi in zip([0, *cut], [*cut, len(s) - 1], strict=True):
            if hi > lo:
                for side in (-1, 1):
                    curves[int(near[lo])].append(_smooth(place(line[lo:hi + 1] * [side, 1])))
        wide = max(3.0, 0.062 * r)
        full = [_smooth(place(line * [side, 1])) for side in (-1, 1)]
        behind += [_draw(kit, full, stroke=_tint(dye, -0.55), width=wide + 2.5), _draw(kit, full, stroke=_tint(dye, -0.15), width=wide)]
        if curves[1]:
            front += [_draw(kit, curves[1], stroke=_tint(dye, -0.55), width=wide + 2.5),
                      _draw(kit, curves[1], stroke=_tint(dye, 0.15), width=wide)]
    return behind + front


def _synaptotagmin(kit: Kit, spec: dict, place: object, r: float, flank: np.ndarray, inner_x: float, floor: float,
                   calcium: float, patch: float) -> list[m.VMobject]:
    """The calcium sensor: a stalk from the vesicle with two C2 lobes, and the Ca2+ that docks there."""
    dye, blue = kit.color(spec.get("sensor_color", "teal")), kit.color(spec.get("calcium_color", "blue"))
    hold = _ease(calcium, 0.55, 1.0)
    first = np.array([inner_x + 0.62 * r, floor + (0.52 - 0.2 * hold) * r])
    second = first + [0.36 * r, (0.12 - 0.2 * hold) * r]
    stalk = [flank, flank + [0.18 * r, 0.05 * r], first + [-0.2 * r, 0.14 * r], first]
    parts = [_draw(kit, [_smooth(place(np.array(stalk) * [s, 1])) for s in (-1, 1)], stroke=_tint(dye, -0.1),
                   width=max(2.5, 0.035 * r)),
             _draw(kit, [_smooth(place(np.array([first, second]) * [s, 1])) for s in (-1, 1)], stroke=_tint(dye, -0.1),
                   width=max(2.5, 0.035 * r))]
    turn = np.linspace(0, 2 * np.pi, 10, endpoint=False)
    blob = np.stack([0.165 * r * np.cos(turn), 0.15 * r * np.sin(turn)], axis=1) * (1 + 0.05 * np.cos(2 * turn + 0.8))[:, None]
    lobes = [_smooth(place((spot + blob) * [s, 1]), closed=True) for s in (-1, 1) for spot in (first, second)]
    parts.append(_draw(kit, lobes, _tint(dye, -0.05 + 0.2 * hold), 1.0, _tint(dye, 0.5), 2.5))
    seen: dict[float, list] = {}
    for i, (spot, px) in enumerate(((first, -0.07), (first, 0.08), (second, -0.07), (second, 0.08))):
        home = spot + np.array([px, -0.145]) * r
        far = np.array([min(patch, inner_x + 1.55 * r) - 0.12 * r * (i % 2), floor + (0.1 + 0.27 * i) * r])
        t = float(np.clip((calcium - 0.06 * i) / 0.76, 0, 1))
        way = _glide([far, far + [-0.2 * r, -0.1 * r], home + [0.12 * r, -0.12 * r], home], _ease(t))
        seen.setdefault(round(_ease(t, 0, 0.25), 2), []).extend([way * [-1, 1], way])
    for shown, spots in seen.items():
        parts += _balls(kit, place(np.array(spots)), 0.066 * r, blue, shown)
    return parts


@lru_cache(maxsize=64)
def _packed(count: int, seed: int) -> np.ndarray:
    """Evenly but not regularly spaced points in the unit disc."""
    rng = np.random.default_rng(seed)
    i = np.arange(count) + 0.5
    radius, angle = np.sqrt(i / max(count, 1)), i * 2.39996 + rng.uniform(0, 6)
    points = np.stack([radius * np.cos(angle), radius * np.sin(angle)], axis=1)
    return points * (1 - 0.06 * rng.random((count, 1))) + rng.normal(0, 0.025, (count, 2))


def _partner(gate: np.ndarray, goals: np.ndarray) -> np.ndarray:
    """Give each dot a goal on its own side: left ones land left, right ones land right."""
    pick = np.empty(len(gate), dtype=int)
    pick[np.argsort(gate[:, 0], kind="stable")] = np.argsort(goals[:, 0], kind="stable")
    return pick


# ---------------------------------------------------------------- ions


@lru_cache(maxsize=256)
def _scatter(count: int, x0: float, y0: float, x1: float, y1: float, spacing: float, seed: int) -> np.ndarray:
    """A crowd of points in a rectangle, each new one placed in the widest hole left (the best of
    many tries), so any first n of them are spread evenly.

    Args:
        count: How many.
        x0: Left edge.
        y0: Top edge.
        x1: Right edge.
        y1: Bottom edge.
        spacing: Wanted distance; the edges push half as hard as that.
        seed: Random seed.

    Returns:
        ``(count, 2)`` points; the first n are the same whatever the count.
    """
    rng = np.random.default_rng(seed)
    low, high = np.array([x0, y0]), np.array([x1, y1])
    points = np.empty((0, 2))
    for _ in range(count):
        tries = rng.uniform(low, high, (24 + 2 * len(points), 2))
        wall = np.minimum(tries - low, high - tries).min(axis=1)
        room = 2.2 * wall + 0.5 * spacing
        if len(points):
            room = np.minimum(room, np.min(np.hypot(*(tries[:, None] - points[None]).transpose(2, 0, 1)), axis=1))
        points = np.vstack([points, tries[int(np.argmax(room))]])
    return points


def ions(spec: dict, kit: Kit) -> m.Mobject:
    """A crowd of ions scattered in a rectangle, with room between them.

    Fields:
        x0, y0, x1, y1: The rectangle (px); no ion crosses its edge.
        count: How many; may be tweened, ions then grow in one by one.
        r: Radius (px), default 13.
        color: Palette token, default ``red``.
        sign: ``+``, ``−`` or ``2+`` drawn on each ion, or none (default).
        sign_color: Default ``black``.
        jitter_phase: Gentle Brownian drift: tween it with ``ease: linear``; every whole number is
            the same picture. Default 0.
        jitter: How far they drift (px), default 0.6 r.
        spacing: How strongly ions keep off the edges (px), default 2.8 r. Each ion goes to the
            widest hole left, so they only touch when the rectangle is overfull.
        seed: Scatter seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of a few paths.
    """
    x0, y0, x1, y1 = (float(spec[f]) for f in ("x0", "y0", "x1", "y1"))
    count, r, seed = max(float(spec["count"]), 0.0), float(spec.get("r", 13)), int(spec.get("seed", 1))
    drift = float(spec.get("jitter", 0.6 * r))
    pad = r + drift
    whole = int(np.ceil(count - 1e-6))
    spots = _scatter(whole, min(x0 + pad, x1), min(y0 + pad, y1), max(x1 - pad, x0), max(y1 - pad, y0),
                     float(spec.get("spacing", 2.8 * r)), seed)
    parts = [_span(kit, x0, y0, x1, y1)]
    if not whole:
        return m.VGroup(*parts)
    rng = np.random.default_rng(seed + 1000)
    phase = rng.uniform(0, 2 * np.pi, (whole, 2, 2))
    speed = rng.integers(1, 4, (whole, 2, 2))
    now = 2 * np.pi * float(spec.get("jitter_phase", 0))
    sway = (np.sin(speed * now + phase) - np.sin(phase)).sum(axis=2) / 4 * drift
    size = np.clip(count - np.arange(whole), 0, 1)
    spots = spots + sway
    parts += _balls(kit, spots, r * size, kit.color(spec.get("color", "red")))
    sign = spec.get("sign")
    if sign:
        full = spots[size > 0.6]
        ink, width = kit.color(spec.get("sign_color", "black")), max(2.0, r * 0.17)
        if sign == "+":
            curves = [_plus(full, r * 0.95)] if len(full) else []
        elif sign == "2+":
            curves = [_plus(full + [dx * r, 0], r * 0.62) for dx in (-0.4, 0.4)] if len(full) else []
        else:
            curves = [_corners(np.array([p - [r * 0.48, 0], p + [r * 0.48, 0]])) for p in full]
        if curves:
            parts.append(_draw(kit, curves, stroke=ink, width=width))
    return m.VGroup(*parts)
