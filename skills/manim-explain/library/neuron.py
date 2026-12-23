"""Shape library: neurons, glia, synapses, organelles, transport motors and the knee reflex.

Every component is ``name(spec, kit) -> Mobject`` in canvas pixels (y down) and palette tokens.
Numeric fields are meant for the ``tween`` action. Outlines that do not depend on the moving
fields are cached, so a tween only redraws what moves.

Helpers for planners (no drawing, plain pixel positions): ``cell_points``, ``axon_points``,
``synapse_points``, ``body_cell_points``, ``motor_points``, ``muscle_points``, ``leg_points``.
"""

import json
from dataclasses import dataclass
from functools import lru_cache

import manimgx as m
import numpy as np
import pathops

from explain.objects import Kit

TAU = 2 * np.pi
UP = -np.pi / 2


# ---------------------------------------------------------------- colour and mobject helpers


def _hex(kit: Kit, token: str) -> str:
    """Resolve a palette token; a ``#rrggbb`` colour passes through."""
    return token if token.startswith("#") else kit.color(token)


def _mix(kit: Kit, a: str, b: str, t: float) -> str:
    """The colour a share ``t`` of the way from ``a`` to ``b`` (tokens or hex), as hex."""
    pair = [[int(_hex(kit, c)[i:i + 2], 16) for i in (1, 3, 5)] for c in (a, b)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(*pair, strict=True))


@dataclass(frozen=True)
class _Path:
    """Path segments worked out ahead of time: ``(n, 4, 2)`` cubic control points in px."""

    curves: np.ndarray


def _path(polys: "list[np.ndarray] | np.ndarray | _Path", closed: bool = True) -> _Path:
    """Straight cubic segments through polygons: a list of them, or an ``(n, corners, 2)`` array."""
    if isinstance(polys, _Path):
        return polys
    if isinstance(polys, np.ndarray):
        p = np.concatenate([polys, polys[:, :1]], axis=1) if closed else polys
        a, b = p[:, :-1].reshape(-1, 2), p[:, 1:].reshape(-1, 2)
    elif polys:
        rows = [np.vstack([q, q[:1]]) if closed else np.asarray(q, dtype=float) for q in polys]
        p = np.concatenate(rows)
        inner = np.ones(len(p), dtype=bool)
        inner[np.cumsum([len(q) for q in rows]) - 1] = False
        a, b = p[inner], p[np.flatnonzero(inner) + 1]
    else:
        return _Path(np.zeros((0, 4, 2)))
    step = b - a
    real = np.abs(step).sum(axis=1) > 1e-3
    a, b, step = a[real], b[real], step[real] / 3
    return _Path(np.stack([a, a + step, a + 2 * step, b], axis=1))


def _mob(kit: Kit, polys: "list[np.ndarray] | np.ndarray | _Path", fill: str | None = None, stroke: str | None = None,
         width: float = 0.0, fill_opacity: float = 1.0, stroke_opacity: float = 1.0,
         closed: bool = True) -> m.Mobject:
    """One path mobject from many px polygons (or open lines); overlaps fill once (nonzero rule).

    An empty list gives a point-free mobject, so a component always has the same parts.
    """
    mob = m.VMobject(fill_color=_hex(kit, fill or "black"), fill_opacity=fill_opacity if fill else 0.0,
                     stroke_color=_hex(kit, stroke or fill or "black"),
                     stroke_width=kit.stroke(width) if stroke else 0.0,
                     stroke_opacity=stroke_opacity if stroke else 0.0)
    px = _path(polys, closed).curves.reshape(-1, 2)
    if len(px):
        canvas = kit.style.canvas
        points = np.zeros((len(px), 3))
        points[:, 0] = (px[:, 0] - canvas.width / 2) / kit.px_per_unit
        points[:, 1] = (canvas.height / 2 - px[:, 1]) / kit.px_per_unit
        mob.set_points(points)
    return mob


def _key(spec: dict, names: tuple[str, ...]) -> str:
    """A hashable key of the fields a cached outline depends on."""
    return json.dumps({n: spec[n] for n in names if n in spec}, sort_keys=True)


def _unit(share: float) -> float:
    """Clip to 0-1."""
    return float(np.clip(share, 0.0, 1.0))


def _smoothstep(t: np.ndarray | float) -> np.ndarray | float:
    """Ease 0-1 with flat ends."""
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- curves and outlines


def _curve(points: list | np.ndarray, closed: bool = False, step: float = 6.0) -> np.ndarray:
    """A smooth curve through waypoints (centripetal tangents), sampled about every ``step`` px."""
    p = np.asarray(points, dtype=float)
    if not closed and len(p) == 2:
        n = max(int(np.hypot(*(p[1] - p[0])) / step), 2)
        return p[0] + np.linspace(0, 1, n + 1)[:, None] * (p[1] - p[0])
    q = np.vstack([p[-1], p, p[0], p[1]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    t = np.concatenate([[0.0], np.cumsum(np.maximum(np.hypot(*np.diff(q, axis=0).T), 1e-6) ** 0.5)])
    slope = (q[2:] - q[:-2]) / (t[2:] - t[:-2])[:, None]
    parts = []
    for i in range(1, len(q) - 2):
        span = t[i + 1] - t[i]
        n = max(int(np.hypot(*(q[i + 1] - q[i])) / step), 2)
        u = np.arange(n)[:, None] / n
        parts.append((2 * u**3 - 3 * u**2 + 1) * q[i] + (u**3 - 2 * u**2 + u) * span * slope[i - 1]
                     + (3 * u**2 - 2 * u**3) * q[i + 1] + (u**3 - u**2) * span * slope[i])
    return np.vstack(parts if closed else [*parts, p[-1:]])


def _lengths(path: np.ndarray) -> np.ndarray:
    """Distance along a polyline at each of its points."""
    return np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])


def _at(path: np.ndarray, dist: np.ndarray | float) -> np.ndarray:
    """Points at given distances along a polyline."""
    s = _lengths(path)
    return np.stack([np.interp(dist, s, path[:, 0]), np.interp(dist, s, path[:, 1])], axis=-1)


def _tangents(path: np.ndarray) -> np.ndarray:
    """Unit tangents of a polyline."""
    d = np.gradient(path, axis=0)
    return d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]


def _normal(tangent: np.ndarray) -> np.ndarray:
    """Turn directions a quarter: for a path running right (y down) this points down."""
    return np.stack([-tangent[..., 1], tangent[..., 0]], axis=-1)


def _ribbon(path: np.ndarray, half: np.ndarray | float, caps: tuple[bool, bool] = (True, True)) -> np.ndarray:
    """The outline of a band of varying half-width around a path, with round or flat ends."""
    half = np.broadcast_to(np.asarray(half, dtype=float), len(path))
    tan = _tangents(path)
    side = _normal(tan) * half[:, None]
    parts = [path + side]
    turn = np.linspace(np.pi / 2, -np.pi / 2, 15)[1:-1, None]
    if caps[1]:
        parts.append(path[-1] + half[-1] * (np.cos(turn) * tan[-1] + np.sin(turn) * _normal(tan[-1])))
    parts.append((path - side)[::-1])
    if caps[0]:
        parts.append(path[0] - half[0] * (np.cos(turn) * tan[0] + np.sin(turn) * _normal(tan[0])))
    return np.vstack(parts)


def _slice(path: np.ndarray, half: np.ndarray, a: float, b: float, step: float = 7.0) -> np.ndarray | None:
    """The part of a band between two distances along its path, or None if it is empty."""
    s = _lengths(path)
    a, b = max(a, 0.0), min(b, s[-1])
    if b - a < 0.5:
        return None
    at = np.linspace(a, b, max(int((b - a) / step), 1) + 1)
    return _ribbon(_at(path, at), np.interp(at, s, half), (False, False))


def _oval(x: float, y: float, rx: float, ry: float | None = None, angle: float = 0.0, n: int = 40) -> np.ndarray:
    """An ellipse outline, turned by ``angle`` radians."""
    t = np.arange(n) / n * TAU
    return _turn(np.stack([rx * np.cos(t), (rx if ry is None else ry) * np.sin(t)], axis=1), angle) + (x, y)


def _turn(points: np.ndarray, angle: float) -> np.ndarray:
    """Rotate points about the origin (positive is clockwise on screen, as y points down)."""
    c, s = np.cos(angle), np.sin(angle)
    return np.asarray(points, dtype=float) @ np.array([[c, s], [-s, c]])


def _dots(centres: list | np.ndarray, r: float, n: int = 10) -> np.ndarray:
    """Small discs, as an ``(count, n, 2)`` array of polygons."""
    return np.asarray(centres, dtype=float).reshape(-1, 1, 2) + _oval(0, 0, r, n=n)


def _blob(x: float, y: float, rx: float, ry: float, seed: int, bump: float = 0.05, n: int = 72) -> np.ndarray:
    """An ellipse with a few soft seeded bumps."""
    rng = np.random.default_rng(seed)
    t = np.arange(n) / n * TAU
    k = np.arange(2, 6)
    wave = (np.sin(np.outer(t, k) + rng.uniform(0, TAU, 4)) * rng.uniform(0.4, 1, 4) / k * 2).sum(axis=1)
    return np.stack([x + rx * np.cos(t) * (1 + bump * wave), y + ry * np.sin(t) * (1 + bump * wave)], axis=1)


def _aligned(polys: list[np.ndarray]) -> list[np.ndarray]:
    """The same polygons, all running the same way round, so that overlaps add up instead of cancelling."""
    return [p if _area(p) > 0 else p[::-1] for p in map(np.asarray, polys)]


def _pathop(polys: list[np.ndarray]) -> pathops.Path:
    """Polygons as one pathops path."""
    path = pathops.Path()
    pen = path.getPen()
    for poly in _aligned(polys):
        pen.moveTo(tuple(map(float, poly[0])))
        for q in poly[1:]:
            pen.lineTo((float(q[0]), float(q[1])))
        pen.closePath()
    return path


def _contours(path: pathops.Path) -> list[np.ndarray]:
    """The polygons of a pathops path."""
    out: list[list] = []
    for verb, pts in path.segments:
        if verb == "moveTo":
            out.append([pts[0]])
        elif verb == "lineTo":
            out[-1].append(pts[0])
    return [np.array(c) for c in out if len(c) > 2]


def _soften(poly: np.ndarray, sigma: float, step: float) -> np.ndarray:
    """Resample a closed outline and round its corners with a Gaussian of ``sigma`` px."""
    loop = np.vstack([poly, poly[:1]])
    s = _lengths(loop)
    n = max(int(np.ceil(s[-1] / step / 32)) * 32, 32)  # a round count keeps the transform fast
    p = _at(loop, np.arange(n) / n * s[-1])
    if sigma > 0:
        freq = np.fft.fftfreq(n, d=s[-1] / n)
        gain = np.exp(-2 * (np.pi * sigma * freq) ** 2)[:, None]
        p = np.fft.ifft(np.fft.fft(p, axis=0) * gain, axis=0).real
    return p


def _union(polys: list[np.ndarray], sigma: float = 0.0, step: float = 3.0) -> list[np.ndarray]:
    """Merge overlapping polygons into one outline, corners softened by ``sigma`` px."""
    merged = _pathop(polys)
    merged.simplify(fix_winding=True)
    out = [c for c in _contours(merged) if abs(_area(c)) > 12]
    return [_soften(c, sigma, step) for c in out] if sigma else out


def _area(poly: np.ndarray) -> float:
    """Signed polygon area."""
    x, y = poly.T
    return float(x[:-1] @ y[1:] - y[:-1] @ x[1:] + x[-1] * y[0] - y[-1] * x[0]) / 2


# ---------------------------------------------------------------- light that runs along things


def _ramp(layers: int, peak: float) -> list[float]:
    """Opacities of nested layers, widest first, that add up to a smooth ramp from 0 to ``peak``."""
    total = peak * _smoothstep(np.arange(layers + 1) / layers)
    return (1 - (1 - total[1:]) / (1 - total[:-1])).tolist()


def _strips(limbs: list[dict]) -> list[tuple]:
    """Limbs resampled to equal steps and stacked by sample count, so that many can be cut at once."""
    groups: dict[int, list] = {}
    for limb in limbs:
        n = 2 ** int(np.clip(np.ceil(np.log2(max((limb["d1"] - limb["d0"]) / 11, 1))), 3, 8)) + 1
        at = np.linspace(0, limb["d1"] - limb["d0"], n)
        path = _at(limb["path"], at)
        half = np.interp(at, _lengths(limb["path"]), limb["half"])
        groups.setdefault(n, []).append((path, _normal(_tangents(path)), half, limb["d0"], limb["d1"]))
    return [tuple(np.array(column) for column in zip(*rows, strict=True)) for rows in groups.values()]


def _cut(strips: list[tuple], grow: float, a: float, b: float) -> _Path:
    """The part of all limbs between distances ``a`` and ``b`` from the root, widened by ``grow`` px."""
    curves = []
    for path, side, half, d0, d1 in strips:
        hit = (d0 < b) & (d1 > a)
        if not hit.any():
            continue
        path, side, half, d0, d1 = path[hit], side[hit], half[hit], d0[hit, None], d1[hit, None]
        n = path.shape[1]
        spot = np.clip(np.linspace(0, 1, n)[None], (a - d0) / (d1 - d0), (b - d0) / (d1 - d0)).clip(0, 1) * (n - 1)
        low = np.minimum(spot.astype(int), n - 2)
        part, row = (spot - low)[..., None], np.arange(len(path))[:, None]
        centre = path[row, low] * (1 - part) + path[row, low + 1] * part
        reach = side * (half + grow)[..., None]
        reach = reach[row, low] * (1 - part) + reach[row, low + 1] * part
        curves.append(_path(np.concatenate([centre + reach, (centre - reach)[:, ::-1]], axis=1)).curves)
    return _Path(np.concatenate(curves) if curves else np.zeros((0, 4, 2)))


def _pulse(kit: Kit, strips: list[tuple], head: float, tail: float, lead: float, color: str, strength: float,
           layers: int = 14, halo: float = 5.0) -> list[m.Mobject]:
    """A bright region around distance ``head`` on a tree of limbs, fading over ``tail`` and ``lead`` px.

    Nested slices of low opacity add up to a soft gradient; each slice follows the limbs' own width.
    A ``halo`` of 0 leaves out the wide glow around it.
    """
    mobs = []
    for grow, peak, count in ((halo, 0.45, layers // 2), (0.0, 0.97, layers)) if halo else ((0.0, 0.97, layers),):
        for j, each in zip(range(count, 0, -1), _ramp(count, peak * strength), strict=True):
            cut = _cut(strips, grow, head - tail * j / count - 0.6, head + lead * j / count + 0.6)
            mobs.append(_mob(kit, cut, _mix(kit, color, "white", 0.0 if grow else 0.45 * (1 - j / count)), fill_opacity=each))
    return mobs


def _halo(kit: Kit, poly: np.ndarray, reach: float, color: str, strength: float, layers: int = 10) -> list[m.Mobject]:
    """A soft glow around an outline, as nested wide strokes behind it."""
    return [_mob(kit, [poly], color, color, 2 * reach * j / layers, each, each)
            for j, each in zip(range(layers, 0, -1), _ramp(layers, 0.6 * strength), strict=True)]


# ---------------------------------------------------------------- branching trees


def _limb(path: np.ndarray, half: np.ndarray, d0: float) -> dict:
    """One limb of a tree: path, half-widths, and its distance range from the root."""
    return {"path": path, "half": half, "d0": d0, "d1": d0 + _lengths(path)[-1]}


def _grow(rng: np.random.Generator, start: np.ndarray, heading: float, length: float, half: float, depth: int,
          d0: float, limbs: list[dict], tips: list, flare: float = 0.0, flare_len: float = 1.0,
          wiggle: float = 0.35, split: float = 0.5, thin: float = 1.5) -> None:
    """Grow one wandering limb and, recursively, the two it splits into."""
    n = max(int(length / 7), 5)
    s = np.linspace(0, 1, n + 1)
    bend = rng.uniform(-1, 1, 3) * wiggle
    angle = heading + bend[0] * s + bend[1] * np.sin(np.pi * s) + bend[2] * 0.6 * np.sin(TAU * s)
    path = start + np.vstack([[0, 0], np.cumsum(np.stack([np.cos(angle), np.sin(angle)], axis=1)[1:], axis=0)]) * length / n
    end = max(half * 0.62, thin)
    limbs.append(_limb(path, half + (end - half) * s + flare * np.exp(-s * length / flare_len), d0))
    if depth <= 0:
        tips.append((path[-1], d0 + length))
        return
    lean = rng.choice([-1, 1])
    for side, share in ((lean, rng.uniform(0.55, 0.75)), (-lean, rng.uniform(0.7, 0.95))):
        tries = angle[-1] + side * split * rng.uniform(0.6, 1.6, 5)
        near = np.vstack([limb["path"][::3] for limb in limbs])
        ends = path[-1] + length * share * np.stack([np.cos(tries), np.sin(tries)], axis=1)
        room = np.min(np.hypot(*(ends[:, None] - near[None]).transpose(2, 0, 1)), axis=1)
        _grow(rng, path[-1], tries[int(np.argmax(room))], length * share,
              max(end * (0.85 if share > 0.7 else 0.72), thin), depth - 1, d0 + length, limbs, tips,
              wiggle=wiggle, split=split, thin=thin)


def _spines(rng: np.random.Generator, limbs: list[dict], size: float, gap: float, clear: float) -> list[np.ndarray]:
    """Mushroom spines standing on both sides of dendrites, away from the soma."""
    polys = []
    for limb in limbs:
        total = limb["d1"] - limb["d0"]
        side = 1
        for at in np.arange(max(clear - limb["d0"], gap * 0.5), total - gap * 0.2, gap):
            at = at + rng.uniform(-0.25, 0.25) * gap
            i = int(np.clip(at / total * (len(limb["path"]) - 1), 0, len(limb["path"]) - 1))
            out = _normal(_tangents(limb["path"])[i]) * side
            root, h = limb["path"][i], limb["half"][i]
            reach = size * rng.uniform(1.5, 2.3)
            neck = np.array([root, root + out * (h + reach)])
            polys += [_ribbon(neck, size * 0.32), _oval(*neck[1], size * rng.uniform(0.7, 0.95), n=14)]
            side = -side
    return polys


# ---------------------------------------------------------------- cell

_PYRAMID = [(0, -1.5), (0.42, -0.55), (0.8, 0.25), (0.98, 0.72), (0.5, 0.86), (0, 0.98),
            (-0.5, 0.86), (-0.98, 0.72), (-0.8, 0.25), (-0.42, -0.55)]
_CELL_FIELDS = ("x", "y", "r", "kind", "seed", "axon", "targets", "terminals", "arbor", "spread", "bouton_r", "axon_w",
                "dendrites", "reach", "depth", "spines", "angle", "segments")


@lru_cache(maxsize=256)
def _cell_geometry(key: str) -> dict:
    """Everything about a cell that does not move: limbs, outline, tips, terminals, sheaths."""
    s = json.loads(key)
    kind, r, seed = s.get("kind", "pyramidal"), float(s["r"]), int(s.get("seed", 1))
    if kind not in ("pyramidal", "interneuron", "sensory", "motor"):
        raise ValueError(f"cell: unknown kind {kind!r}")
    rng = np.random.default_rng(seed)
    centre = np.array([s["x"], s["y"]], dtype=float)
    fine = max(r / 60, 0.35)
    axon_half = float(s.get("axon_w", max(r * 0.2, 5.0))) / 2
    bouton = float(s.get("bouton_r", max(r * 0.2, axon_half * 1.9)))
    way = np.array(s.get("axon") or ([[s["x"] - 7 * r, s["y"] + 1.9 * r], [s["x"], s["y"] + 1.8 * r],
                                      [s["x"] + 7 * r, s["y"] + 1.9 * r]] if kind == "sensory"
                                     else [[s["x"], s["y"] + 3 * r], [s["x"], s["y"] + 8 * r]]), dtype=float)
    out = way[0] - centre
    away = float(np.arctan2(out[1], out[0])) + np.pi
    apical = np.radians(float(s["angle"])) if "angle" in s else away
    reach = float(s.get("reach", {"pyramidal": 6.0, "interneuron": 3.6, "motor": 4.0, "sensory": 1.6}[kind])) * r
    depth = int(s.get("depth", 2 if kind != "sensory" else 1))
    dendrites: list[dict] = []
    tips: list = []
    branch = {"flare": 0.3 * r, "flare_len": 0.42 * r, "thin": max(1.5 * fine, 1.2)}

    # the soma, and the dendrites that leave it
    share = 1 / sum(0.78**i for i in range(depth + 1))
    if kind == "pyramidal":
        soma = _turn(_curve(np.array(_PYRAMID) * r, closed=True, step=max(r / 10, 2)), apical - UP) + centre
        trunk_dir = np.array([np.cos(apical), np.sin(apical)])
        height, wave = reach * 0.62, rng.uniform(-0.05, 0.05, 3) * reach
        trunk = _curve([centre + trunk_dir * r * 0.5, *(centre + trunk_dir * (r + height * q) + _normal(trunk_dir) * o
                                                       for q, o in zip((0.35, 0.7, 1.0), wave, strict=True))])
        t = np.linspace(0, 1, len(trunk))
        dendrites.append(_limb(trunk, r * (0.2 - 0.09 * t) + 0.3 * r * np.exp(-((_lengths(trunk) / (0.95 * r)) ** 2)), 0.0))
        span = dendrites[0]["d1"]
        for i, q in enumerate(np.linspace(0.36, 0.84, 5)):
            j = int(q * (len(trunk) - 1))
            _grow(rng, trunk[j], apical + (1 if i % 2 else -1) * rng.uniform(0.85, 1.15), reach * rng.uniform(0.17, 0.24),
                  r * 0.075, max(depth - 1, 0), span * q, dendrites, tips, wiggle=0.35, split=0.45, thin=branch["thin"])
        for lean in (-0.5, 0.08, 0.55):
            _grow(rng, trunk[-1], apical + lean, reach * 0.2, r * 0.09, depth - 1 if depth else 0, span, dendrites,
                  tips, wiggle=0.3, split=0.5, thin=branch["thin"])
        basal = np.radians([112, -112, 142, -142, 90, -90][:int(s.get("dendrites", 4))])
        for a in basal:
            a = a + apical + rng.uniform(-0.1, 0.1)
            _grow(rng, centre + 0.6 * r * np.array([np.cos(a), np.sin(a)]), a, reach * 0.62 * share, r * 0.15, depth,
                  0.6 * r, dendrites, tips, **branch)
    elif kind in ("interneuron", "motor"):
        count = int(s.get("dendrites", 5 if kind == "interneuron" else 7))
        gap = np.radians(48)
        angles = away - np.pi + gap + (np.arange(count) + 0.5) / count * (TAU - 2 * gap)
        t = np.arange(72) / 72 * TAU
        lobes = sum(np.exp(-((((t - a + np.pi) % TAU) - np.pi) / 0.3) ** 2) for a in angles)
        soma = centre + (r * (0.92 + (0.16 if kind == "motor" else 0.05) * lobes))[:, None] * np.stack(
            [np.cos(t), np.sin(t)], axis=1)
        for a in angles:
            a = a + rng.uniform(-0.12, 0.12)
            _grow(rng, centre + 0.6 * r * np.array([np.cos(a), np.sin(a)]), a, reach * share * rng.uniform(0.9, 1.15),
                  r * (0.17 if kind == "motor" else 0.12), depth, 0.6 * r, dendrites, tips, **branch)
    else:
        soma = _blob(*centre, r, r * 0.94, seed, 0.025)

    # the axon, its hillock, and the terminals
    axon: list[dict] = []
    if kind == "sensory":
        main = _curve(way)
        j = int(np.argmin(np.hypot(*(main - centre).T)))
        lift = main[j] - centre
        j2 = min(j + max(int(1.1 * r / 6), 1), len(main) - 2)
        stalk = _curve([centre + 0.6 * lift / np.hypot(*lift) * r, centre + lift * 0.8, main[j2]])
        q = _lengths(stalk) / _lengths(stalk)[-1]
        stem = _limb(stalk, axon_half * 1.1 + 0.35 * r * np.exp(-q * 7), 0.0)
        ends: list = []
        for i, lean in enumerate((-0.6, 0.0, 0.6)):
            start = _tangents(main)[0]
            _grow(rng, main[0], float(np.arctan2(-start[1], -start[0])) + lean, reach * (0.8 + 0.2 * (i == 1)),
                  axon_half * 0.7, depth, 0.0, dendrites, ends, wiggle=0.35, split=0.45, thin=branch["thin"])
        tips, begin, stem_limbs = ends, 0.0, [stem]
        half = np.full(len(main), axon_half)
    else:
        main = _curve(np.vstack([centre, way]))
        d = _lengths(main)
        half = axon_half + 0.5 * r * np.exp(-np.maximum(d - 0.7 * r, 0) / (0.36 * r))
        begin, stem_limbs = 1.75 * r, []
    axon.append(_limb(main, half, 0.0))
    total, run = axon[0]["d1"], _tangents(main)[-1]
    count = int(s.get("terminals", 5))
    arbor, spread = float(s.get("arbor", 2.4 * r)), float(s.get("spread", 2.6 * r))
    ends = np.array(s["targets"], dtype=float) if s.get("targets") else np.array(
        [main[-1] + run * arbor * (1 - 0.22 * u * u + 0.1 * rng.uniform(-1, 1)) + _normal(run) * u * spread / 2
         for u in (np.linspace(-1, 1, count) if count > 1 else [0.0] * count)]).reshape(-1, 2)
    order = np.argsort(-np.abs((ends - main[-1]) @ _normal(run))) if len(ends) else []
    for rank, i in enumerate(order):
        back = min(total * 0.25, arbor * 0.32) * (1 - rank / max(len(ends) - 1, 1))
        root = _at(main, total - back)
        far = float(np.hypot(*(ends[i] - root)))
        aim = ends[i] - root - run * far * 0.35
        stop = ends[i] - aim / max(np.hypot(*aim), 1e-6) * bouton
        path = _curve([root, root + run * far * 0.3 + (stop - root) * 0.12, root + (stop - root) * 0.62 + run * far * 0.1, stop], step=4)
        d = _lengths(path)
        thin = max(axon_half * 0.55, 1.4 * fine)
        axon.append(_limb(path, thin + (bouton - thin) * _smoothstep((d - d[-1] + 1.7 * bouton) / (1.6 * bouton)), total - back))

    # one outline around everything
    every = [*dendrites, *axon, *stem_limbs]
    polys = [soma, *(_ribbon(limb["path"], limb["half"]) for limb in every)]
    if float(s.get("spines", 0)):
        polys += _spines(np.random.default_rng(seed + 7), dendrites, max(r * 0.075, 3.0),
                         max(r * 0.42, 16.0) / float(s["spines"]), 1.9 * r)
    outline = _union(polys, sigma=max(r * 0.05, 1.0), step=float(np.clip(r * 0.05, 2.2, 5)))
    shine = [_ribbon(limb["path"], limb["half"] * 0.42) for limb in every]

    # myelin segments on the main axon
    first = begin + 1.2 * r if kind != "sensory" else 0.4 * r
    last = total - (0.35 * arbor if len(ends) else 0) - 0.1 * r
    pieces = int(s.get("segments", max(round((last - first) / (3.2 * r)), 1)))
    gap = max(0.45 * r, 7.0)
    size = (last - first - gap * (pieces - 1)) / pieces
    sheaths = [(first + i * (size + gap), first + i * (size + gap) + size) for i in range(pieces)] if size > gap else []
    return {"soma": soma, "outline": outline, "shine": shine, "dendrites": dendrites, "axon": axon, "tips": tips,
            "ends": ends, "begin": begin, "sheaths": sheaths, "axon_half": axon_half, "main": main,
            "far": max(limb["d1"] for limb in axon), "deep": max([limb["d1"] for limb in dendrites] or [1.0]),
            "apical": apical, "axon_strips": _strips(axon), "dendrite_strips": _strips(dendrites),
            "body": _path(outline), "light": _path(_aligned([*shine, centre + (soma - centre) * 0.76 - r * 0.05])),
            "lit": _path([centre + (_soften(soma, 0.22 * r, max(r * 0.08, 2)) - centre) * 0.95])}


def cell_points(spec: dict) -> dict:
    """Where the parts of a ``cell`` are, for attaching labels, synapses and electrodes.

    Args:
        spec: The same fields as the ``cell`` component.

    Returns:
        ``soma`` [x, y]; ``initial_segment`` [x, y] (its middle; on a sensory neuron the first
        point of the axon, where the spike starts); ``terminals`` and ``dendrite_tips``, lists of
        [x, y]; ``axon`` the smooth main axon path; ``nodes`` the gaps between myelin segments;
        ``box`` [x0, y0, x1, y1].
    """
    g = _cell_geometry(_key(spec, _CELL_FIELDS))
    r, main = float(spec["r"]), g["main"]
    start = _at(main, 0.0 if spec.get("kind") == "sensory" else g["begin"] + 0.45 * r)
    nodes = [_at(main, (a[1] + b[0]) / 2) for a, b in zip(g["sheaths"], g["sheaths"][1:], strict=False)]
    every = np.vstack(g["outline"])
    return {"soma": [float(spec["x"]), float(spec["y"])], "initial_segment": start.tolist(),
            "terminals": g["ends"].tolist(), "dendrite_tips": [p.tolist() for p, _ in g["tips"]],
            "axon": main.tolist(), "nodes": [n.tolist() for n in nodes],
            "box": [*every.min(axis=0).tolist(), *every.max(axis=0).tolist()]}


def cell(spec: dict, kit: Kit) -> m.Mobject:
    """A whole neuron: soma, branching dendrites, axon and boutons in one organic outline.

    Raise ``spike`` to send an action potential down the axon, ``input`` to run synaptic
    potentials along the dendrites to the soma. ``cell_points(spec)`` gives the positions.

    Fields:
        x, y: Centre of the soma (px).
        r: Soma radius (px); every other size follows it.
        kind: ``pyramidal`` (default), ``interneuron``, ``motor`` or ``sensory`` (pseudo-unipolar:
            the axon passes by and the soma hangs on a stalk).
        axon: Waypoints of the axon (px), away from the soma; default 8 r straight down. For
            ``sensory``: the whole fibre, from the sense organ to the last branch point.
        targets: Exact bouton tips (px); overrides ``terminals``, ``arbor`` and ``spread``.
        terminals: Number of boutons, default 5 (0 for a cut axon).
        arbor, spread: Length and width of the terminal fan (px), default 2.4 r and 2.6 r.
        bouton_r, axon_w: Bouton radius and axon width (px), default 0.2 r each.
        dendrites: Number of basal (pyramidal, up to 6) or primary dendrites; default 4, 5, 7.
        reach: Dendrite length in soma radii, default 6 / 3.6 / 4 / 1.6 by kind.
        depth: How many times each dendrite splits, default 2 (sensory 1).
        angle: Direction of the apical dendrite in degrees (0 right, 90 down); default opposite the axon.
        spines: Spine density, 0 (default) for none, 1 for normal.
        seed: Shape seed, default 1.
        color: Outline, default ``grey_light``.
        fill: Colour the dark body tint is mixed from, default the outline colour.
        nucleus: Nucleus colour, default ``blue``.
        myelin: 0-1, sheath grows on the axon; default 0.
        segments: Number of myelin segments; default by length.
        myelin_color: Default ``blue``.
        spike: 0-1, the action potential from initial segment to boutons; nothing shows at 0 and 1.
        spike_color: Default ``yellow``.
        glow: 0-1, the soma lights up; default 0.
        glow_color: Default the spike colour.
        input: 0-1, pulses from the dendrite tips to the soma; nothing shows at 0 and 1.
        input_color: Default ``red`` (excitatory); use ``green`` for inhibitory.
        input_tips: Indices into ``dendrite_tips`` that carry the input; default all.
        ais: 0-1, tints the initial segment in the spike colour; default 0.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The neuron.
    """
    g = _cell_geometry(_key(spec, _CELL_FIELDS))
    r, x, y = float(spec["r"]), float(spec["x"]), float(spec["y"])
    color, spike_color = spec.get("color", "grey_light"), spec.get("spike_color", "yellow")
    tint = spec.get("fill", color)
    body, light = _mix(kit, tint, "black", 0.72), _mix(kit, tint, "black", 0.52)
    line = float(np.clip(r * 0.05, 2.0, 5.0))
    glow, glow_color = _unit(spec.get("glow", 0)), spec.get("glow_color", spike_color)
    parts = _halo(kit, g["soma"], 0.55 * r, glow_color, glow)
    parts.append(_mob(kit, g["body"], body, color, line))
    parts.append(_mob(kit, g["light"], light, fill_opacity=0.6))
    parts.append(_mob(kit, g["lit"], glow_color, fill_opacity=0.85 * glow))

    ais = _unit(spec.get("ais", 0))
    zone = _slice(g["main"], g["axon"][0]["half"] * 1.05, g["begin"], g["begin"] + 0.95 * r)
    parts.append(_mob(kit, [zone], spike_color, fill_opacity=0.85 * ais))

    myelin = _unit(spec.get("myelin", 0))
    wraps, seams = [], []
    if myelin > 0:
        for a, b in g["sheaths"]:
            mid, reach = (a + b) / 2, (b - a) / 2 * _smoothstep(myelin * 1.6)
            at = np.linspace(mid - reach, mid + reach, max(int(2 * reach / 6), 9))
            end = np.minimum(at - at[0], at[-1] - at) / max(0.22 * r, 4)
            bulge = np.sqrt(np.clip(1 - (1 - np.clip(end, 0, 1)) ** 2, 0, 1))
            half = g["axon_half"] + (0.17 * r * myelin) * bulge
            path = _at(g["main"], at)
            wraps.append(_ribbon(path, half, (False, False)))
            seams.append(path[2:-2] - _normal(_tangents(path))[2:-2] * (half[2:-2] * 0.45)[:, None])
    shell = spec.get("myelin_color", "blue")
    parts.append(_mob(kit, wraps, _mix(kit, shell, "black", 0.45), shell, max(line * 0.8, 2)))
    parts.append(_mob(kit, seams, None, _mix(kit, shell, "white", 0.35), max(line * 0.7, 2), closed=False, stroke_opacity=0.6))

    signal = _unit(spec.get("input", 0))
    chosen, deep = g["dendrite_strips"], g["deep"]
    if spec.get("input_tips") is not None:
        limbs, deep = _routes(g, spec["input_tips"])
        chosen = _strips(limbs)
    size = 1.5 * r
    if 0 < signal < 1:
        parts += _pulse(kit, chosen, deep - signal * (deep - 0.4 * r), 0.35 * size, size, spec.get("input_color", "red"),
                        float(min(1, signal / 0.06, (1 - signal) / 0.06)), halo=max(0.07 * r, 2.5))
    parts.append(_mob(kit, [_oval(x, y + 0.12 * r, 0.4 * r, 0.38 * r)], _mix(kit, spec.get("nucleus", "blue"), "black", 0.5),
                      spec.get("nucleus", "blue"), max(line * 0.8, 2)))
    parts.append(_mob(kit, [_oval(x + 0.08 * r, y + 0.06 * r, 0.13 * r)], _mix(kit, spec.get("nucleus", "blue"), "white", 0.25)))
    spike = _unit(spec.get("spike", 0))
    if 0 < spike < 1:
        tail = min(2.6 * r, 0.4 * g["far"])
        head = g["begin"] + spike * (g["far"] - g["begin"] + tail)
        parts += _pulse(kit, g["axon_strips"], head, min(tail, head - g["begin"]),
                        0.45 * r, spike_color, float(min(1, spike / 0.05, (1 - spike) / 0.05)), halo=max(0.11 * r, 3.5))
    return m.VGroup(*parts)


def _routes(g: dict, chosen: list[int]) -> tuple[list[dict], float]:
    """The dendrite limbs that lead from the chosen tips to the soma, and the farthest tip's distance."""
    keep, far = [], 1.0
    for index in chosen:
        point, dist = g["tips"][int(index)]
        far = max(far, dist)
        while True:
            limb = next((limb for limb in g["dendrites"] if np.hypot(*(limb["path"][-1] - point)) < 0.01), None)
            if limb is None:  # a side branch of the apical trunk: go down the trunk from there
                trunk = g["dendrites"][0]
                cut = int(np.argmin(np.hypot(*(trunk["path"] - point).T)))
                if np.hypot(*(trunk["path"][cut] - point)) < 0.01 and cut > 1:
                    keep.append(_limb(trunk["path"][:cut + 1], trunk["half"][:cut + 1], trunk["d0"]))
                break
            keep.append(limb)
            point = limb["path"][0]
    return keep, far


# ---------------------------------------------------------------- axon close-up

_AXON_FIELDS = ("points", "w", "w_end", "segments", "node", "thickness")


@lru_cache(maxsize=128)
def _axon_geometry(key: str) -> dict:
    """The tube of an axon close-up and where its sheaths and nodes sit."""
    s = json.loads(key)
    path = _curve(s["points"], step=8)
    d = _lengths(path)
    w = float(s.get("w", 90))
    half = (w + (float(s.get("w_end", w)) - w) * d / d[-1]) / 2
    n, gap = int(s.get("segments", 3)), float(s.get("node", 0.55 * w))
    size = (d[-1] - gap * (n + 1)) / max(n, 1)
    sheaths = [(gap + i * (size + gap), gap + i * (size + gap) + size) for i in range(n)] if n and size > 0 else []
    nodes = [gap / 2 + i * (size + gap) for i in range(n + 1)] if sheaths else [0.0, d[-1]]
    return {"path": path, "half": half, "total": d[-1], "w": w, "gap": gap, "sheaths": sheaths, "nodes": nodes,
            "thickness": float(s.get("thickness", 0.42 * w))}


def axon_points(spec: dict) -> dict:
    """Where the nodes and edges of an ``axon`` close-up are.

    Args:
        spec: The same fields as the ``axon`` component.

    Returns:
        ``nodes`` (centres of the nodes of Ranvier, both ends included), ``sheaths`` (centres of the
        segments), ``upper`` and ``lower`` (the membrane lines, as point lists along the path;
        ``upper`` is on the left of the direction of travel, i.e. above for a path running right).
    """
    g = _axon_geometry(_key(spec, _AXON_FIELDS))
    side = _normal(_tangents(g["path"])) * g["half"][:, None]
    return {"nodes": [_at(g["path"], s).tolist() for s in g["nodes"]],
            "sheaths": [_at(g["path"], (a + b) / 2).tolist() for a, b in g["sheaths"]],
            "upper": (g["path"] - side).tolist(), "lower": (g["path"] + side).tolist()}


def axon(spec: dict, kit: Kit) -> m.Mobject:
    """An axon close-up: a tube with membrane edges, growing myelin and a travelling active region.

    Fields:
        points: Path of the axis (px), two or more waypoints, in the direction of travel.
        w: Tube diameter at the start (px), default 90.
        w_end: Diameter at the end, default ``w``.
        color: Membrane, default ``grey_light``.
        fill: Colour the dark tube tint is mixed from, default the membrane colour.
        ends: ``open`` (default; cut tube with an oval mouth) or ``none``.
        myelin: 0-1, the sheath grows from nothing to its full thickness; default 0.
        segments: Number of sheaths, default 3. There is a node before, between and after them.
        node: Length of a node of Ranvier (px), default 0.55 w.
        thickness: Full sheath thickness on each side (px), default 0.42 w.
        cutaway: 1 (default) cuts the sheath open so the axon shows inside; 0 closes it.
        myelin_color: Default ``blue``.
        wave: 0-1, the active region travels the length; nothing shows at 0 and 1.
        mode: ``continuous`` (default) or ``saltatory`` (nodes fire in turn, a streak runs between).
        wave_len: Length of the active region (px), default 1.6 w.
        wave_color: Depolarized membrane, default ``red``.
        wake_color: Refractory wake behind it, default ``yellow``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The axon.

    Raises:
        ValueError: For an unknown ``mode``.
    """
    g = _axon_geometry(_key(spec, _AXON_FIELDS))
    path, half, total, w = g["path"], g["half"], g["total"], g["w"]
    color = spec.get("color", "grey_light")
    dark, light = (_mix(kit, spec.get("fill", color), "black", q) for q in (0.8, 0.6))
    line = float(np.clip(w * 0.045, 2.5, 5))
    shell = spec.get("myelin_color", "blue")
    myelin, cutaway = _unit(spec.get("myelin", 0)), _unit(spec.get("cutaway", 1))
    parts = []

    sheath, lines = [], []
    if myelin > 0:
        for a, b in g["sheaths"]:
            mid, reach = (a + b) / 2, (b - a) / 2 * (0.35 + 0.65 * _smoothstep(myelin * 1.5))
            for k in range(1, 5):
                extra = g["thickness"] * myelin * k / 4
                inset = g["thickness"] * myelin * (4 - k) * 0.22
                at = np.linspace(mid - reach + inset, mid + reach - inset, max(int(2 * reach / 8), 24))
                end = np.clip(np.minimum(at - at[0], at[-1] - at) / max(extra * 1.1, 1), 0, 1)
                band = _ribbon(_at(path, at), np.interp(at, _lengths(path), half) + extra * np.sqrt(1 - (1 - end) ** 2),
                               (False, False))
                (sheath if k == 4 else lines).append(band)
    parts.append(_mob(kit, sheath, _mix(kit, shell, "black", 0.55), shell, line))
    parts.append(_mob(kit, lines, None, _mix(kit, shell, "black", 0.15), max(line * 0.6, 2)))

    parts.append(_mob(kit, [_ribbon(path, half, (False, False))], dark))
    side = _normal(_tangents(path)) * half[:, None]
    for q, o in ((0.72, 0.4), (0.4, 0.5)):
        parts.append(_mob(kit, [_ribbon(path - side * 0.18, half * q, (False, False))], light, fill_opacity=o))

    spec_wave, mode = _unit(spec.get("wave", 0)), spec.get("mode", "continuous")
    if mode not in ("continuous", "saltatory"):
        raise ValueError(f"axon: unknown mode {mode!r}")
    limb = _strips([_limb(path, half, 0.0)])
    size = float(spec.get("wave_len", 1.6 * w))
    hot, wake = spec.get("wave_color", "red"), spec.get("wake_color", "yellow")
    if 0 < spec_wave < 1:
        if mode == "continuous":
            head = -0.5 * size + spec_wave * (total + 3.2 * size)
            parts += _pulse(kit, limb, head - 0.9 * size, 1.7 * size, 0.5 * size, wake, 0.7, 18, 0)
            parts += _pulse(kit, limb, head, 0.75 * size, 0.6 * size, hot, 1.0, 14, w * 0.14)
        else:
            nodes = g["nodes"]
            clock = spec_wave * (len(nodes) + 1.2) - 0.6
            for i, s in enumerate(nodes):
                fire = float(np.clip(1 - abs(clock - i) / 0.6, 0, 1))
                rest = float(np.clip(1 - abs(clock - i - 0.95) / 0.75, 0, 1))
                if rest > 0:
                    parts += _pulse(kit, limb, s, g["gap"] * 0.75, g["gap"] * 0.75, wake, 0.65 * rest, 6, 0)
                if fire > 0:
                    parts += _pulse(kit, limb, s, g["gap"] * 0.95, g["gap"] * 0.95, hot, _smoothstep(fire), 7, w * 0.16)
            i = int(np.floor(clock))
            hop = float(np.clip((clock - i - 0.2) / 0.6, 0, 1))
            if 0 <= i < len(nodes) - 1 and 0 < hop < 1:
                at = nodes[i] + _smoothstep(hop) * (nodes[i + 1] - nodes[i])
                core = _strips([_limb(path, half * 0.42, 0.0)])
                parts += _pulse(kit, core, at, min(at - nodes[i], 0.6 * (nodes[i + 1] - nodes[i])), 0.35 * w, hot,
                                0.9 * float(np.sin(np.pi * hop)) ** 0.5, 16, w * 0.06)
    parts.append(_mob(kit, [path - side, path + side], None, color, line, closed=False))
    if spec.get("ends", "open") == "open":
        for i, shade in ((0, dark), (-1, light)):
            tan = _tangents(path)[i]
            parts.append(_mob(kit, [_oval(*path[i], half[i] * 0.3, half[i], float(np.arctan2(tan[1], tan[0])))], shade, color, line))
    front = 1 - cutaway
    parts.append(_mob(kit, sheath, _mix(kit, shell, "black", 0.5), shell, line, front, front))
    gleam = []
    for a, b in g["sheaths"] if myelin > 0 else []:
        at = np.linspace(a + 0.12 * (b - a), b - 0.12 * (b - a), 24)
        p = _at(path, at)
        gleam.append(p - _normal(_tangents(p)) * (np.interp(at, _lengths(path), half) * 0.55 + g["thickness"] * myelin * 0.5)[:, None])
    parts.append(_mob(kit, gleam, None, _mix(kit, shell, "white", 0.45), line * 1.4, closed=False, stroke_opacity=0.7 * front))
    return m.VGroup(*parts)


def myelin_section(spec: dict, kit: Kit) -> m.Mobject:
    """A cross-section of an axon with a glial sheet spiralling around it.

    The glial cell body stays on its side while the inner tongue advances around the axon.

    Fields:
        x, y: Centre of the axon (px).
        r: Axon radius (px).
        wraps: Number of turns, continuous from 0; tween it to wrap the axon.
        pitch: Thickness of one turn (px), default 0.16 r.
        angle: Side of the glial cell body in degrees (0 right, 90 down), default -50.
        cell: Draw the glial cell body, default true.
        color: Axon membrane, default ``grey_light``.
        myelin_color: Default ``blue``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The section.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec["r"])
    wraps, pitch = max(float(spec.get("wraps", 4)), 0.0), float(spec.get("pitch", 0.16 * r))
    shell, color = spec.get("myelin_color", "blue"), spec.get("color", "grey_light")
    side = np.radians(float(spec.get("angle", -50)))
    line = float(np.clip(r * 0.03, 2.5, 5))
    turn = np.linspace(-max(wraps, 0.04) * TAU, 0.0, max(int(max(wraps, 0.04) * 60), 8))
    radius = r + 0.75 * pitch + pitch * (turn - turn[0]) / TAU
    spiral = np.array([x, y]) + radius[:, None] * np.stack([np.cos(side + turn), np.sin(side + turn)], axis=1)
    out = np.array([np.cos(side), np.sin(side)])
    parts = []
    if spec.get("cell", True):
        seat = spiral[-1] + out * (0.3 * r + 0.4 * pitch)
        lump = _turn(_curve(np.array([(-0.42, 0), (-0.3, 0.42), (-0.33, 0.85), (0, 0.72), (0.3, 0.42), (0.42, 0),
                                      (0.3, -0.42), (0, -0.72), (-0.33, -0.85), (-0.3, -0.42)]) * r, closed=True), side) + seat
        parts.append(_mob(kit, [lump], _mix(kit, shell, "black", 0.7), shell, line))
        parts.append(_mob(kit, [_oval(*(seat + out * 0.03 * r), 0.16 * r, 0.26 * r, side)], _mix(kit, shell, "black", 0.35),
                          _mix(kit, shell, "white", 0.2), line * 0.8))
    half = pitch * 0.4 * np.minimum(1, np.linspace(0, len(turn) / 6, len(turn)) + 0.35)
    parts.append(_mob(kit, [_ribbon(spiral, half + pitch * 0.12)], _mix(kit, shell, "black", 0.75)))
    parts.append(_mob(kit, [_ribbon(spiral, half)], _mix(kit, shell, "black", 0.12)))
    parts.append(_mob(kit, [_oval(*spiral[0], pitch * 0.62)], _mix(kit, shell, "white", 0.35)))
    parts.append(_mob(kit, [_blob(x, y, r, r, 3, 0.012)], _mix(kit, color, "black", 0.8), color, line))
    parts.append(_mob(kit, [_oval(x - 0.1 * r, y - 0.12 * r, 0.7 * r)], _mix(kit, color, "black", 0.66), fill_opacity=0.5))
    rng = np.random.default_rng(5)
    spots = np.array([x, y]) + np.array([[q * np.cos(a), q * np.sin(a)] for q, a in
                                         zip(np.sqrt((np.arange(22) + 0.5) / 22) * 0.78 * r, np.arange(22) * 2.4, strict=True)])
    spots = spots + rng.uniform(-0.04, 0.04, spots.shape) * r
    parts.append(_mob(kit, _dots(spots, max(0.035 * r, 2)), None, _mix(kit, color, "black", 0.25), 2))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- synapse

_SYNAPSE_FIELDS = ("x", "y", "w", "h", "cleft", "kind", "vesicles", "docked", "vesicle_r", "seed", "clear", "mito")


@lru_cache(maxsize=128)
def _synapse_geometry(key: str) -> dict:
    """Outlines of the two sides of a synapse and where its vesicles sit."""
    s = json.loads(key)
    kind = s.get("kind", "spine")
    if kind not in ("spine", "shaft", "nmj"):
        raise ValueError(f"synapse: unknown kind {kind!r}")
    x, y, w = float(s["x"]), float(s["y"]), float(s["w"])
    h, cleft = float(s.get("h", 1.3 * w)), float(s.get("cleft", 0.07 * w))
    top, bottom = y - cleft / 2, y + cleft / 2
    up, down = h * 0.55, h * 0.45
    zone = 0.34 * w
    right = np.array([(0.115, -1.0), (0.12, -0.86), (0.19, -0.7), (0.38, -0.56), (0.49, -0.36), (0.485, -0.15), (0.43, -0.03)])
    side = _curve(right * (w, up) + (x, top), step=6)
    flat = np.array([[x + zone, top], [x - zone, top]])
    curve_in = _curve([side[-1], [x + 0.395 * w, top - 0.004 * up], flat[0]], step=5)
    half = np.vstack([side, curve_in[1:]])
    pre = np.vstack([half, (half * (-1, 1) + (2 * x, 0))[::-1]])
    folds = []
    if kind == "spine":
        right = np.array([(0.43, 0.03), (0.475, 0.16), (0.45, 0.36), (0.3, 0.52), (0.17, 0.66), (0.13, 0.82), (0.13, 1.0)])
        side = _curve([[x + zone, bottom], [x + 0.395 * w, bottom + 0.004 * down], *(right * (w, down) + (x, bottom))], step=6)
        post = np.vstack([side, (side * (-1, 1) + (2 * x, 0))[::-1]])
        post_open = post
    elif kind == "shaft":
        wide = 0.95 * w
        edge = _curve([[x + zone, bottom], [x + 0.48 * w, bottom + 0.012 * down], [x + 0.66 * w, bottom + 0.05 * down], [x + wide, bottom + 0.06 * down]], step=8)
        under = _curve([[x + wide, bottom + 0.74 * down], [x + 0.45 * w, bottom + 0.71 * down], [x + 0.1 * w, bottom + 0.69 * down], [x, bottom + 0.69 * down]], step=8)
        post = np.vstack([edge, under, (np.vstack([edge, under[:-1]]) * (-1, 1) + (2 * x, 0))[::-1]])
        post_open = np.vstack([edge * (-1, 1) + (2 * x, 0)][::-1])[::-1]
        post_open = [np.vstack([post_open, edge]), np.vstack([under, (under[:-1] * (-1, 1) + (2 * x, 0))[::-1]])]
    else:
        wide = 0.95 * w
        crest = np.linspace(-zone, zone, 5)
        line = [[x - wide, bottom - 0.42 * down], [x - 0.68 * w, bottom - 0.36 * down], [x - 0.54 * w, bottom - 0.12 * down], [x - 0.45 * w, bottom - 0.01 * down]]
        pitch, deep = crest[1] - crest[0], 0.5 * down
        for i, c in enumerate(crest):
            line += [[x + c - pitch * 0.26, bottom], [x + c + pitch * 0.26, bottom]]
            if i < len(crest) - 1:
                line += [[x + c + pitch * 0.38, bottom + deep * 0.3], [x + c + pitch * 0.32, bottom + deep * 0.85],
                         [x + c + pitch * 0.5, bottom + deep], [x + c + pitch * 0.68, bottom + deep * 0.85],
                         [x + c + pitch * 0.62, bottom + deep * 0.3]]
                folds.append([x + c + pitch * 0.5, bottom + deep])
        line += [[x + 0.45 * w, bottom - 0.01 * down], [x + 0.54 * w, bottom - 0.12 * down], [x + 0.68 * w, bottom - 0.36 * down], [x + wide, bottom - 0.42 * down]]
        surface = _curve(line, step=4)
        post = np.vstack([surface, [[x + wide, bottom + down], [x - wide, bottom + down]]])
        post_open = [surface]
    if not isinstance(post_open, list):
        post_open = [np.vstack([post[len(post) // 2:], post[:len(post) // 2]])]

    # vesicles: a few docked at the active zone, the rest scattered above, none in the clear band
    size, rng = float(s.get("vesicle_r", 0.042 * w)), np.random.default_rng(int(s.get("seed", 1)))
    docked = int(s.get("docked", 0))
    dock = [[x + c, top - size - 0.012 * w] for c in (np.linspace(-0.7, 0.7, docked) * zone if docked > 1 else [0.0] * docked)]
    clear = float(s.get("clear", 0.2 * w))
    free: list = []
    pool = np.vstack([pre, pre[:1]])
    for _ in range(4000):
        if len(free) >= int(s.get("vesicles", 14)):
            break
        p = np.array([x + rng.uniform(-0.45, 0.45) * w, top - rng.uniform(clear + size, 0.68 * up)])
        if s.get("mito", True) and abs(p[0] - x) < 0.075 * w + size and p[1] < top - 0.76 * up + 0.12 * w + size:
            continue
        if np.min(np.hypot(*(pool - p).T)) < 1.7 * size or not _inside(p, pre):
            continue
        if all(np.hypot(*(p - q)) > 2.5 * size for q in [*free, *map(np.array, dock)]):
            free.append(p)
    return {"pre": pre, "post": post, "post_open": post_open, "top": top, "bottom": bottom, "zone": zone, "folds": folds,
            "docked": dock, "free": [p.tolist() for p in free], "vesicle_r": size, "up": up, "down": down, "w": w, "x": x}


def _inside(p: np.ndarray, poly: np.ndarray) -> bool:
    """Whether a point lies in a polygon."""
    a, b = poly, np.roll(poly, -1, axis=0)
    cross = (a[:, 1] > p[1]) != (b[:, 1] > p[1])
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (p[1] - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
    return bool(np.count_nonzero(cross & (p[0] < at)) % 2)


def synapse_points(spec: dict) -> dict:
    """The membrane lines and vesicle positions of a ``synapse``.

    Args:
        spec: The same fields as the ``synapse`` component.

    Returns:
        ``pre_y`` and ``post_y`` (the flat membrane lines, px), ``zone`` [x0, x1] where both are flat,
        ``vesicles`` and ``docked`` centres, ``vesicle_r``, ``folds`` (bottoms of the muscle folds,
        ``nmj`` only), ``bouton`` and ``post`` (centres of the two interiors).
    """
    g = _synapse_geometry(_key(spec, _SYNAPSE_FIELDS))
    return {"pre_y": g["top"], "post_y": g["bottom"], "zone": [g["x"] - g["zone"], g["x"] + g["zone"]],
            "vesicles": g["free"], "docked": g["docked"], "vesicle_r": g["vesicle_r"], "folds": g["folds"],
            "bouton": [g["x"], g["top"] - 0.33 * g["up"]], "post": [g["x"], g["bottom"] + 0.3 * g["down"]]}


def synapse(spec: dict, kit: Kit) -> m.Mobject:
    """A synapse close-up: the bouton above, the cleft, and a spine, dendrite shaft or muscle below.

    The membranes are flat lines at ``y - cleft / 2`` and ``y + cleft / 2`` for x within 0.34 w of
    the centre, so channels, vesicles and receptors can be placed on them. ``synapse_points(spec)``
    returns the exact coordinates.

    Fields:
        x, y: Centre of the cleft (px).
        w: Width of the bouton (px).
        h: Height of the whole drawing (px), default 1.3 w; 55 % is above the cleft.
        cleft: Width of the cleft (px), default 0.07 w.
        kind: ``spine`` (default), ``shaft`` or ``nmj`` (folded muscle membrane).
        vesicles: Number of free vesicles, default 14.
        docked: Number of vesicles at the active zone, default 0.
        vesicle_r: Radius (px), default 0.042 w.
        clear: Height above the active zone kept free (px), default 0.2 w.
        mito: Draw a mitochondrion in the bouton, default true.
        density: 0-1 opacity of the active zone and postsynaptic density, default 1.
        pre_color, post_color: Outlines, default ``grey_light`` (``red`` below for ``nmj``).
        transmitter: Vesicle colour, default ``purple``.
        glow, post_glow: 0-1, the bouton or the lower cell lights up; default 0.
        glow_color: Default ``yellow``.
        seed: Vesicle seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The synapse.
    """
    g = _synapse_geometry(_key(spec, _SYNAPSE_FIELDS))
    w, x, zone = g["w"], g["x"], g["zone"]
    above = spec.get("pre_color", "grey_light")
    below = spec.get("post_color", "red" if spec.get("kind") == "nmj" else "grey_light")
    light, line = spec.get("glow_color", "yellow"), float(np.clip(w * 0.009, 2.5, 6))
    parts = []
    centre = np.array([x, g["top"] - 0.4 * g["up"]])
    parts.append(_mob(kit, [g["post"]], _mix(kit, below, "black", 0.82)))
    parts.append(_mob(kit, [g["post"]], light, fill_opacity=0.35 * _unit(spec.get("post_glow", 0))))
    parts.append(_mob(kit, g["post_open"], None, below, line, closed=False))
    parts.append(_mob(kit, [g["pre"]], _mix(kit, above, "black", 0.8)))
    parts.append(_mob(kit, [centre + (g["pre"] - centre) * (0.86, 0.8)], _mix(kit, above, "black", 0.72), fill_opacity=0.7))
    parts.append(_mob(kit, [g["pre"]], light, fill_opacity=0.35 * _unit(spec.get("glow", 0))))
    parts.append(_mob(kit, [g["pre"]], None, above, line, closed=False))
    dense = _unit(spec.get("density", 1))
    thick = 0.012 * w
    bar = [_ribbon(np.array([[x - zone * 0.95, g["top"] - thick * 1.2], [x + zone * 0.95, g["top"] - thick * 1.2]]), thick)]
    parts.append(_mob(kit, bar, _mix(kit, above, "white", 0.2), fill_opacity=0.75 * dense))
    if spec.get("kind") == "nmj":
        crest, pitch = np.linspace(-zone, zone, 5), zone / 2
        under = [_ribbon(np.array([[x + c - pitch * 0.2, g["bottom"] + thick], [x + c + pitch * 0.2, g["bottom"] + thick]]), thick)
                 for c in crest]
    else:
        under = [_ribbon(np.array([[x - zone * 0.95, g["bottom"] + thick * 2], [x + zone * 0.95, g["bottom"] + thick * 2]]), thick * 1.8)]
    parts.append(_mob(kit, under, _mix(kit, below, "white", 0.2), fill_opacity=0.75 * dense))
    ink, size = spec.get("transmitter", "purple"), g["vesicle_r"]
    balls = np.array([*g["docked"], *g["free"]]).reshape(-1, 2)
    if len(balls):
        parts.append(_mob(kit, _dots(balls, size, 24), _mix(kit, ink, "black", 0.65), _mix(kit, ink, "white", 0.35), max(size * 0.16, 2)))
        inner = np.concatenate([[[0.0, 0.0]], _oval(0, 0, 0.5, n=6)]) * size
        parts.append(_mob(kit, _dots((balls[:, None] + inner[None]).reshape(-1, 2), size * 0.17, 7), _mix(kit, ink, "white", 0.25)))
    if spec.get("mito", True):
        parts += _mitochondrion(kit, x - 0.02 * w, g["top"] - 0.76 * g["up"], 0.2 * w, 0.085 * w, -78, "red", 3)
    return m.VGroup(*parts)


# ---------------------------------------------------------------- glia


@lru_cache(maxsize=128)
def _astrocyte_geometry(key: str) -> dict:
    """The star-shaped outline of an astrocyte and its end-feet."""
    s = json.loads(key)
    x, y, r = float(s["x"]), float(s["y"]), float(s["r"])
    rng, centre = np.random.default_rng(int(s.get("seed", 1))), np.array([x, y])
    limbs, tips, polys = [], [], []
    feet = [np.array(f, dtype=float) for f in s.get("feet", [])]
    taken = [float(np.arctan2(*(f - centre)[::-1])) for f in feet]
    count, reach = int(s.get("arms", 10)), float(s.get("reach", 3.6)) * r
    for a in np.arange(count) / count * TAU + 0.2 + rng.uniform(-0.13, 0.13, count):
        if any(abs((a - b + np.pi) % TAU - np.pi) < 0.33 for b in taken):
            continue
        _grow(rng, centre + 0.45 * r * np.array([np.cos(a), np.sin(a)]), a, reach * rng.uniform(0.33, 0.45), r * 0.11, 3 if count < 12 else 2,
              0.0, limbs, tips, flare=0.3 * r, flare_len=0.5 * r, wiggle=0.28, split=0.42, thin=max(r * 0.028, 1.2))
    for foot in feet:
        run = foot - centre
        far = np.hypot(*run)
        run = run / far
        path = _curve([centre, centre + run * far * 0.5 + _normal(run) * far * 0.05, foot])
        d = _lengths(path)
        polys.append(_ribbon(path, r * 0.12 + 0.35 * r * np.exp(-np.maximum(d - 0.5 * r, 0) / (0.4 * r))
                             + 0.25 * r * np.exp(-(d[-1] - d) / (0.25 * r)), (True, False)))
        across = _normal(run)
        plate = _curve([foot - across * 0.85 * r - run * 0.02 * r, foot, foot + across * 0.85 * r - run * 0.02 * r], step=5)
        polys.append(_ribbon(plate, 0.13 * r * np.sqrt(np.linspace(0.12, 1, len(plate)) * np.linspace(1, 0.12, len(plate))) * 1.9))
    soma = _blob(x, y, 0.72 * r, 0.68 * r, int(s.get("seed", 1)), 0.05)
    outline = _union([soma, *polys, *(_ribbon(limb["path"], limb["half"]) for limb in limbs)], max(r * 0.03, 1), max(r * 0.05, 2.2))
    return {"outline": _path(outline), "soma": soma, "shine": _path(_aligned(
        [*(_ribbon(limb["path"], limb["half"] * 0.4) for limb in limbs), centre + (soma - centre) * 0.76 - 0.04 * r]))}


def astrocyte(spec: dict, kit: Kit) -> m.Mobject:
    """An astrocyte: a star of fine bushy arms, some ending in flat end-feet.

    Fields:
        x, y: Centre (px).
        r: Radius of the cell body (px).
        feet: List of [x, y] points where an end-foot presses flat (a vessel, a synapse); default none.
        arms: Number of arms, default 10.
        reach: Arm length in radii, default 3.6.
        glow: 0-1, the body lights up; default 0.
        color: Default ``purple``.
        seed: Shape seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The astrocyte.
    """
    g = _astrocyte_geometry(_key(spec, ("x", "y", "r", "feet", "arms", "reach", "seed")))
    return _glia(kit, spec, g["outline"], g["soma"], g["shine"],
                 spec.get("color", "purple"), 0.68)


def _glia(kit: Kit, spec: dict, outline: list[np.ndarray] | _Path, soma: np.ndarray, shine: list[np.ndarray] | _Path, color: str,
          size: float) -> m.Mobject:
    """Body, tint and nucleus shared by the glial cells."""
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec["r"])
    line, glow = float(np.clip(r * 0.05, 2, 5)), _unit(spec.get("glow", 0))
    centre = np.array([x, y])
    lit = spec.get("glow_color", "yellow")
    return m.VGroup(*_halo(kit, soma, 0.5 * r, lit, glow), _mob(kit, outline, _mix(kit, color, "black", 0.66), color, line),
                    _mob(kit, shine if isinstance(shine, _Path) else _aligned([*shine, centre + (soma - centre) * 0.76 - 0.04 * r]), _mix(kit, color, "black", 0.42), fill_opacity=0.6),
                    _mob(kit, [soma], lit, fill_opacity=0.5 * glow),
                    _mob(kit, [_oval(x, y, 0.5 * size * r, 0.44 * size * r, 0.4)], _mix(kit, color, "black", 0.25),
                         _mix(kit, color, "white", 0.45), max(line * 0.8, 2)),
                    _mob(kit, [_oval(x + 0.1 * r, y - 0.04 * r, 0.09 * r, n=16)], _mix(kit, color, "white", 0.6)))


def oligodendrocyte(spec: dict, kit: Kit) -> m.Mobject:
    """An oligodendrocyte: arms reach several axons and wrap a myelin segment on each.

    Fields:
        x, y: Centre of the cell body (px).
        r: Radius of the cell body (px).
        sheaths: List of [x, y, angle, length, axon width]: centre (px), direction of the axon
            (degrees), sheath length and axon diameter (px). Default: four, on an axon above and one below.
        axons: Draw a short piece of axon through every sheath, default true.
        wrap: 0-1: the arms reach out, then the sheaths spread; default 1.
        glow: 0-1, the body lights up; default 0.
        color: Default ``blue``.
        axon_color: Default ``grey_light``.
        seed: Shape seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The oligodendrocyte.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec["r"])
    sheaths = spec.get("sheaths") or [[x + sx * 2.7 * r, y + sy * 3.1 * r, 0, 4.2 * r, 0.5 * r] for sy in (-1, 1) for sx in (-1, 1)]
    wrap, color, nerve = _unit(spec.get("wrap", 1)), spec.get("color", "blue"), spec.get("axon_color", "grey_light")
    reach, spread = _smoothstep(wrap / 0.5), _smoothstep((wrap - 0.4) / 0.6)
    line, centre = float(np.clip(r * 0.05, 2, 5)), np.array([x, y])
    tubes, edges, wraps, seams, arms = [], [], [], [], []
    for i, (sx, sy, angle, length, width) in enumerate(sheaths):
        way = np.array([np.cos(np.radians(angle)), np.sin(np.radians(angle))])
        mid, half = np.array([sx, sy], dtype=float), width / 2
        ends = np.array([mid - way * length * 0.66, mid + way * length * 0.66])
        tubes.append(_ribbon(ends, half, (False, False)))
        edges += [ends + _normal(way) * half, ends - _normal(way) * half]
        thick = 0.42 * width
        toward = centre - mid
        lean = float(np.sign(toward @ _normal(way)) or 1)
        dock = mid + _normal(way) * lean * (half + thick * 0.25)
        run = dock - centre
        bow = _normal(run / np.hypot(*run)) * 0.06 * np.hypot(*run) * (1 if i % 2 else -1)
        path = _curve([centre, centre + run * 0.5 + bow, dock + _normal(way) * lean * 0.55 * r, dock])
        d = _lengths(path)
        now = np.linspace(0, d[-1] * max(reach, 0.12), 40)
        arms.append(_ribbon(_at(path, now), r * 0.13 + 0.38 * r * np.exp(-np.maximum(now - 0.5 * r, 0) / (0.4 * r))
                            + spread * 0.42 * r * np.exp(-(d[-1] - now) / (0.3 * r))))
        if spread > 0:
            at = np.linspace(-1, 1, 40) * length / 2 * spread
            end = np.clip((at[-1] - np.abs(at)) / max(thick * 1.3, 1), 0, 1)
            wraps.append(_ribbon(mid + at[:, None] * way, half + thick * np.sqrt(1 - (1 - end) ** 2) * min(1, spread * 2), (False, False)))
            for q in (-0.5, 0.35):
                seams.append(mid + at[5:-5, None] * way + _normal(way) * q * (half + thick))
    soma = _blob(x, y, 0.95 * r, 0.85 * r, int(spec.get("seed", 1)), 0.04)
    parts = []
    if spec.get("axons", True):
        parts += [_mob(kit, tubes, _mix(kit, nerve, "black", 0.72)), _mob(kit, edges, None, nerve, line, closed=False)]
    body = _union([soma, *arms, *wraps], max(0.05 * r, 1.0), 4)
    parts += [_glia(kit, spec, body, soma, [], color, 0.85),
              _mob(kit, seams, None, _mix(kit, color, "white", 0.2), max(line * 0.7, 2), closed=False, stroke_opacity=0.55 * float(spread))]
    return m.VGroup(*parts)


@lru_cache(maxsize=64)
def _microglia_arms(r: float, reach: float, count: int, seed: int) -> list[tuple[float, list[dict]]]:
    """The resting arms of a microglial cell: direction, and limbs starting at the origin."""
    turns = np.arange(count) / count * TAU + np.random.default_rng(seed).uniform(-0.15, 0.15, count)
    arms = []
    for i, a in enumerate(turns):
        limbs: list[dict] = []
        _grow(np.random.default_rng(seed * 100 + i), np.zeros(2), a, (0.4 * reach + 0.1) * r, r * 0.13, 2, 0.0, limbs, [],
              flare=0.28 * r, flare_len=0.45 * r, wiggle=0.6, split=0.75, thin=max(r * 0.05, 1.4))
        arms.append((float(a), [_limb(limb["path"][::2], limb["half"][::2], 0.0) if len(limb["path"]) % 2 else limb for limb in limbs]))
    return arms


def microglia(spec: dict, kit: Kit) -> m.Mobject:
    """A microglial cell, from resting (thin branched arms) to reactive (round, short spikes).

    Fields:
        x, y: Centre (px).
        r: Radius of the resting cell body (px).
        reactive: 0-1, default 0.
        arms: Number of arms, default 7.
        reach: Length of the resting arms in radii, default 3.2.
        glow: 0-1, the body lights up; default 0.
        color: Default ``gold``.
        seed: Shape seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The microglial cell.
    """
    x, y, r = float(spec["x"]), float(spec["y"]), float(spec["r"])
    act, seed, count = float(_smoothstep(_unit(spec.get("reactive", 0)))), int(spec.get("seed", 1)), int(spec.get("arms", 7))
    centre, size = np.array([x, y]), r * (0.8 + 0.62 * act)
    polys, shine = [], []
    for a, limbs in _microglia_arms(r, float(spec.get("reach", 3.2)), count, seed):
        way = np.array([np.cos(a), np.sin(a)])
        start = centre + way * size * 0.55
        first = limbs[0]["path"]
        spike = np.linspace(0, 1, len(first))[:, None] * way * 1.3 * r
        arm = start + first * (1 - act) + spike * act
        for k, limb in enumerate(limbs):
            path = arm if k == 0 else arm[-1] + (limb["path"] - first[-1]) * (1 - act)
            if k == 0 or act < 0.97:
                half = limb["half"]
                if k == 0:
                    half = half + 0.12 * r * act * (1 + np.exp(-_lengths(first) / (0.45 * r)))
                half = half * (1 - (0.75 * act * np.linspace(0, 1, len(path)) if k == 0 else act * 0.5))
                polys.append(_ribbon(path, half))
                shine.append(_ribbon(path, half * 0.4))
    soma = _blob(x, y, size * (1.12 - 0.12 * act), size * (0.88 + 0.1 * act), seed, 0.05)
    return _glia(kit, spec, _union([soma, *polys], max(r * 0.05, 1), max(r * 0.07, 3)), soma, shine, spec.get("color", "gold"),
                 0.75 + 0.35 * act)


# ---------------------------------------------------------------- organelles


@lru_cache(maxsize=64)
def _mito_shape(ratio: float, seed: int) -> tuple:
    """A mitochondrion of unit height: outer outline, matrix with its cristae cut out."""
    half, length = 0.5, ratio
    bend = 0.035 * length
    axis = np.array([[t * (length / 2 - half), bend * (4 * t * t - 1) * 0.5] for t in np.linspace(-1, 1, 24)])
    outer = _ribbon(axis, half)
    inner = _ribbon(axis, half * 0.8)
    rng = np.random.default_rng(seed)
    count = max(int(length / 0.27), 4)
    fingers = []
    for i, t in enumerate(np.linspace(-1, 1, count + 2)[1:-1]):
        side = 1 if i % 2 else -1
        px = t * (length / 2 - 0.12)
        py = bend * (4 * min(1, px / (length / 2 - half)) ** 2 - 1) * 0.5
        deep = 0.92 * np.sqrt(max(0.05, 1 - max(0, (abs(px) - length / 2 + half) / half) ** 2)) * rng.uniform(0.82, 1.0)
        lean = rng.uniform(-0.05, 0.05)
        fingers.append(_ribbon(_curve([[px, py + side * 0.62], [px + lean, py + side * 0.1], [px + lean * 0.4, py + side * (0.42 - deep * 0.8)]],
                                      step=0.05), 0.042))
    path = pathops.op(_scaled(inner), _scaled(*fingers), pathops.PathOp.DIFFERENCE)
    matrix = [_soften(c, 1.6, 3.0) / 100 for c in _contours(path) if abs(_area(c)) > 60]
    return outer, matrix


def _scaled(*polys: np.ndarray) -> pathops.Path:
    """Unit-size polygons as a merged pathops path at 100 units per unit."""
    path = _pathop([p * 100 for p in polys])
    path.simplify(fix_winding=True)
    return path


def _mitochondrion(kit: Kit, x: float, y: float, w: float, h: float, angle: float, color: str, seed: int,
                   opacity: float = 1.0) -> list[m.Mobject]:
    """The two parts of a mitochondrion, placed."""
    outer, matrix = _mito_shape(round(max(w / h, 1.2), 2), seed)
    place = [_turn(p * h, np.radians(angle)) + (x, y) for p in (outer, *matrix)]
    line = float(np.clip(h * 0.035, 2, 5))
    return [_mob(kit, place[:1], _mix(kit, color, "black", 0.68), color, line, opacity, opacity),
            _mob(kit, place[1:], _mix(kit, color, "black", 0.18), _mix(kit, color, "white", 0.4), max(line * 0.6, 1.5), opacity, opacity)]


def mitochondrion(spec: dict, kit: Kit) -> m.Mobject:
    """A mitochondrion cut open: outer membrane, folded inner membrane (cristae) and matrix.

    Fields:
        x, y: Centre (px).
        w, h: Length and thickness (px); default h is 0.45 w.
        angle: Degrees clockwise, default 0.
        color: Default ``red``.
        glow: 0-1, the matrix lights up in gold (making ATP); default 0.
        seed: Cristae seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The mitochondrion.
    """
    w = float(spec["w"])
    h, angle = float(spec.get("h", 0.45 * w)), float(spec.get("angle", 0))
    parts = _mitochondrion(kit, spec["x"], spec["y"], w, h, angle, spec.get("color", "red"), int(spec.get("seed", 1)))
    _, matrix = _mito_shape(round(max(w / h, 1.2), 2), int(spec.get("seed", 1)))
    place = [_turn(p * h, np.radians(angle)) + (spec["x"], spec["y"]) for p in matrix]
    return m.VGroup(*parts, _mob(kit, place, "gold", fill_opacity=0.8 * _unit(spec.get("glow", 0))))


@lru_cache(maxsize=64)
def _nucleus_shape(x: float, y: float, w: float, h: float, seed: int) -> tuple[_Path, _Path]:
    """The envelope pieces between the pores, and the chromatin threads."""
    rx, ry, rng, pores = w / 2, h / 2, np.random.default_rng(seed), 14
    arcs, threads = [], []
    for i in range(pores):
        t = (np.linspace(0.09, 0.91, 9) + i) / pores * TAU
        arcs.append(_ribbon(np.stack([x + 0.965 * rx * np.cos(t), y + 0.965 * ry * np.sin(t)], axis=1), 0.035 * min(rx, ry)))
    for i in range(9):
        a, q = i / 9 * TAU + rng.uniform(-0.2, 0.2), rng.uniform(0.5, 0.68)
        base = np.array([x + q * rx * np.cos(a), y + q * ry * np.sin(a)])
        turn = np.cumsum(rng.uniform(0.5, 1.5, 7) * rng.choice([-1, 1], 7)) + a
        walk = np.cumsum(np.stack([np.cos(turn), np.sin(turn)], axis=1), axis=0)
        walk = (walk - walk.mean(axis=0)) / np.abs(walk - walk.mean(axis=0)).max() * 0.2 * min(rx, ry)
        threads.append(_curve(base + walk, step=max(0.012 * h, 1.5)))
    return _path(arcs), _path(threads, closed=False)


def _nucleus(kit: Kit, x: float, y: float, w: float, h: float, color: str, seed: int, opacity: float = 1.0) -> list[m.Mobject]:
    """The parts of a nucleus: envelope with pores, chromatin, nucleolus."""
    rx, ry, line = w / 2, h / 2, float(np.clip(h * 0.012, 2, 5))
    arcs, threads = _nucleus_shape(float(x), float(y), w, h, seed)
    core = (x + 0.12 * rx, y - 0.08 * ry)
    return [_mob(kit, [_oval(x, y, rx * 0.965, ry * 0.965, n=64)], _mix(kit, color, "black", 0.72), fill_opacity=opacity),
            _mob(kit, [_oval(x - 0.07 * rx, y - 0.09 * ry, rx * 0.74, ry * 0.74)], _mix(kit, color, "black", 0.6), fill_opacity=0.6 * opacity),
            _mob(kit, threads, None, _mix(kit, color, "black", 0.12), max(line, 0.022 * h), stroke_opacity=0.85 * opacity),
            _mob(kit, [_blob(*core, 0.24 * rx, 0.24 * ry, seed, 0.05)], _mix(kit, color, "white", 0.25), fill_opacity=opacity),
            _mob(kit, arcs, _mix(kit, color, "black", 0.35), color, line * 0.8, opacity, opacity)]


def nucleus(spec: dict, kit: Kit) -> m.Mobject:
    """A cell nucleus: double envelope with pores, chromatin threads and a nucleolus.

    Fields:
        x, y: Centre (px).
        w, h: Size (px); default h is 0.9 w.
        color: Default ``blue`` (DNA).
        seed: Chromatin seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The nucleus.
    """
    w = float(spec["w"])
    return m.VGroup(*_nucleus(kit, spec["x"], spec["y"], w, float(spec.get("h", 0.9 * w)), spec.get("color", "blue"), int(spec.get("seed", 1))))


def _sheets(kit: Kit, path: np.ndarray, half: float, color: str, grain: str, opacity: float, rough: bool) -> list[m.Mobject]:
    """Endoplasmic reticulum: one folded flat sac along a path, with ribosomes on its outside."""
    line = float(np.clip(half * 0.3, 2, 4))
    size = max(half * 0.3, 2.2)
    d = _lengths(path)
    at = np.arange(size * 2, d[-1] - size, size * 4.4)
    p = _at(path, at)
    out = _normal(np.stack([np.interp(at, d, c) for c in _tangents(path).T], axis=1))
    studs = np.vstack([p + out * (half + size * 0.6), p + np.roll(out, 0, axis=0) * -(half + size * 0.6)]) if rough else np.zeros((0, 2))
    return [_mob(kit, [_ribbon(path, half)], _mix(kit, color, "black", 0.6), color, line, opacity, opacity),
            _mob(kit, _dots(studs, size, 7), grain, fill_opacity=opacity)]


def _fold(rows: list[np.ndarray], turn: float) -> np.ndarray:
    """Join rows (each drawn left to right) into one path that runs back and forth with round turns."""
    parts = []
    for i, row in enumerate(rows):
        row = row if i % 2 == 0 else row[::-1]
        if parts:
            a, b = parts[-1][-1], row[0]
            way = _normal((b - a) / np.hypot(*(b - a)))
            way = way * np.sign(way @ (parts[-1][-1] - parts[-1][-2]))
            t = np.linspace(0, np.pi, 13)[1:-1, None]
            parts.append((a + b) / 2 + (a - b) / 2 * np.cos(t) + way * turn * np.sin(t))
        parts.append(row)
    return np.vstack(parts)


def er(spec: dict, kit: Kit) -> m.Mobject:
    """Endoplasmic reticulum: a stack of flat folded sacs, studded with ribosomes when rough.

    Fields:
        x, y: Centre (px).
        w, h: Size (px); default h is 0.6 w.
        folds: Number of layers, default 5.
        rough: Draw ribosomes, default true.
        angle: Degrees clockwise, default 0.
        color: Default ``teal``.
        ribosome_color: Default ``gold``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The endoplasmic reticulum.
    """
    w, n = float(spec["w"]), int(spec.get("folds", 5))
    h = float(spec.get("h", 0.6 * w))
    gap = h * 0.86 / max(n, 1)
    t = np.linspace(-1, 1, 40)
    rows = []
    for i in range(n):
        full = 0.5 * w - gap * 0.8
        left, right = (full * (0.87 + 0.13 * np.sin(2.4 * ((i + k) // 2) + k)) for k in (0, 1))
        rows.append(np.stack([-left + (t + 1) / 2 * (left + right), (i - (n - 1) / 2) * gap + 0.05 * h * np.cos(t * 2.6) + 0.025 * h * np.sin(t * 6 + i * 0.5)], axis=1))
    path = _turn(_fold(rows, gap * 0.5), np.radians(float(spec.get("angle", 0)))) + (spec["x"], spec["y"])
    return m.VGroup(*_sheets(kit, path, gap * 0.24, spec.get("color", "teal"), spec.get("ribosome_color", "gold"), 1.0, spec.get("rough", True)))


def _golgi(kit: Kit, x: float, y: float, w: float, h: float, angle: float, color: str, opacity: float = 1.0) -> list[m.Mobject]:
    """The stacked crescents of a Golgi apparatus, and vesicles budding from their rims."""
    n, turn = 5, np.radians(angle)
    gap = h * 0.15
    sacs, buds = [], []
    t = np.linspace(-1, 1, 30)
    for i in range(n):
        wide = 0.5 * w * (0.62, 0.8, 0.86, 0.74, 0.56)[i]
        row = np.stack([t * wide, (i - 1.75) * gap - 0.2 * h * (t * wide / (0.5 * w)) ** 2], axis=1)
        sacs.append(_ribbon(row, gap * (0.22 + 0.16 * np.abs(t) ** 6)))
        if i in (2, 3, 4):
            for side in ((-1, 1) if i != 2 else (1,)):
                end = row[-1 if side > 0 else 0]
                buds.append(end + (side * gap * (1.15 + 0.3 * (i % 2)), -gap * 0.05))
    buds += [np.array([-0.16 * w, 2.95 * gap]), np.array([0.1 * w, 3.15 * gap])]
    line = float(np.clip(h * 0.014, 2, 4.5))
    place = [_turn(s, turn) + (x, y) for s in sacs]
    spots = _turn(np.array(buds), turn) + (x, y)
    return [_mob(kit, place, _mix(kit, color, "black", 0.5), color, line, opacity, opacity),
            _mob(kit, _dots(spots, gap * 0.34, 18), _mix(kit, color, "black", 0.5), color, line, opacity, opacity)]


def golgi(spec: dict, kit: Kit) -> m.Mobject:
    """A Golgi apparatus: a stack of curved flat sacs with budding vesicles.

    Fields:
        x, y: Centre (px).
        w, h: Size (px); default h is 0.7 w.
        angle: Degrees clockwise, default 0 (the shipping side faces down).
        color: Default ``gold``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The Golgi apparatus.
    """
    w = float(spec["w"])
    return m.VGroup(*_golgi(kit, spec["x"], spec["y"], w, float(spec.get("h", 0.7 * w)), float(spec.get("angle", 0)), spec.get("color", "gold")))


_ORGANELLES = {"nucleus": [[-0.13, 0.0]], "er": [[0.1, 0.02]], "golgi": [[0.27, -0.02]],
               "mitochondria": [[-0.35, -0.13], [0.12, -0.36], [-0.21, 0.35], [0.24, 0.32]],
               "vesicles": [[0.385, -0.17], [0.41, -0.05], [0.4, 0.09], [0.355, 0.2], [0.32, -0.26]],
               "lysosomes": [[-0.37, 0.14], [-0.12, -0.38], [0.04, 0.38]]}


def body_cell_points(spec: dict) -> dict:
    """Where the organelles of a ``body_cell`` are.

    Args:
        spec: The same fields as the ``body_cell`` component.

    Returns:
        ``nucleus``, ``er`` and ``golgi`` as [x, y]; ``mitochondria``, ``vesicles`` and ``lysosomes`` as
        lists of [x, y]; ``membrane``, the points of the outline at the right, bottom, left and top.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    h = float(spec.get("h", 0.72 * w))
    out = {name: [[x + a * w, y + b * h] for a, b in spots] for name, spots in _ORGANELLES.items()}
    for name in ("nucleus", "er", "golgi"):
        out[name] = out[name][0]
    skin = _blob(x, y, w / 2, h / 2, int(spec.get("seed", 1)), 0.03, 96)
    out["membrane"] = [skin[i].tolist() for i in (0, 24, 48, 72)]
    return out


def body_cell(spec: dict, kit: Kit) -> m.Mobject:
    """A generic animal cell with its organelles; each one has its own visibility field.

    Fields:
        x, y: Centre (px).
        w, h: Size (px); default h is 0.72 w.
        nucleus, er, golgi, mitochondria, vesicles, lysosomes: 0-1 visibility of each, default 1.
            Tween to 0.15 to dim one, to 0 to hide it.
        color: Cell membrane, default ``grey_light``.
        seed: Outline seed, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The cell.
    """
    x, y, w = float(spec["x"]), float(spec["y"]), float(spec["w"])
    h, seed, color = float(spec.get("h", 0.72 * w)), int(spec.get("seed", 1)), spec.get("color", "grey_light")
    show = {name: _unit(spec.get(name, 1)) for name in _ORGANELLES}
    at = body_cell_points(spec)
    skin, line = _blob(x, y, w / 2, h / 2, seed, 0.03, 96), float(np.clip(w * 0.007, 2.5, 6))
    centre = np.array([x, y])
    parts = [_mob(kit, [skin], _mix(kit, color, "black", 0.86), color, line),
             _mob(kit, [centre + (skin - centre) * 0.955], None, _mix(kit, color, "black", 0.55), max(line * 0.5, 2)),
             _mob(kit, [centre + (skin - centre) * 0.8 - 0.015 * w], _mix(kit, color, "black", 0.8), fill_opacity=0.6)]
    nx, ny = at["nucleus"]
    rx, ry = 0.145 * w, 0.2 * h
    rows = []
    for i in range(4):
        grow = 0.03 * w + 0.027 * w * i
        t = np.radians(np.linspace(-72 + 5 * i, 96 - 9 * i, 40))
        wave = 1 + 0.012 * np.sin(t * 7 + i)
        rows.append(np.stack([nx + (rx + grow) * wave * np.cos(t), ny + (ry + grow) * wave * np.sin(t)], axis=1))
    parts += _sheets(kit, _fold(rows, 0.012 * w), 0.0068 * w, "teal", "gold", show["er"], True)
    parts += _nucleus(kit, nx, ny, 2 * rx, 2 * ry, "blue", seed, show["nucleus"])
    parts += _golgi(kit, *at["golgi"], 0.23 * w, 0.17 * w, -90, "gold", show["golgi"])
    for (px, py), angle in zip(at["mitochondria"], (-58, 8, 22, -24), strict=True):
        parts += _mitochondrion(kit, px, py, 0.115 * w, 0.052 * w, angle, "red", 2, show["mitochondria"])
    size = 0.0125 * w
    balls = np.array(at["vesicles"])
    parts.append(_mob(kit, _dots(balls, size, 20), _mix(kit, "purple", "black", 0.6), _mix(kit, "purple", "white", 0.3), max(line * 0.6, 2),
                      show["vesicles"], show["vesicles"]))
    parts.append(_mob(kit, _dots(balls, size * 0.35, 9), _mix(kit, "purple", "white", 0.4), fill_opacity=show["vesicles"]))
    acid = np.array(at["lysosomes"])
    parts.append(_mob(kit, _dots(acid, 0.02 * w, 22), _mix(kit, "green", "black", 0.6), "green", max(line * 0.6, 2), show["lysosomes"], show["lysosomes"]))
    grains = (acid[:, None] + np.array([(-0.35, -0.2), (0.3, -0.3), (0.05, 0.35)])[None] * 0.02 * w).reshape(-1, 2)
    parts.append(_mob(kit, _dots(grains, 0.0042 * w, 8), "green", fill_opacity=show["lysosomes"]))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- transport


@lru_cache(maxsize=64)
def _tubulin(key: str) -> tuple:
    """Beads of a microtubule: for each shade, the bead centres and their distance along it."""
    s = json.loads(key)
    path, w = _curve(s["points"], step=6), float(s.get("w", 44))
    bead = w / 4.4
    d = _lengths(path)
    rows = []
    for row in range(5):
        lift = np.sin((row - 2) / 2 * np.radians(66)) / np.sin(np.radians(66)) * (w - bead) / 2
        at = np.arange(bead / 2 + (row * 0.3 % 1) * bead, d[-1] - bead / 2 + 0.01, bead)
        p = _at(path, at)
        way = np.stack([np.interp(at, d, c) for c in _tangents(path).T], axis=1)
        rows.append((abs(row - 2), at, p + _normal(way) * lift, np.arange(len(at)) % 2))
    return path, bead, rows


def microtubule(spec: dict, kit: Kit) -> m.Mobject:
    """A microtubule: rows of tubulin beads along a path, plus end at the last point.

    Fields:
        points: Path of the axis (px), from the minus end to the plus end.
        w: Diameter (px), default 44.
        grow: 0-1, share of the length that has been assembled from the minus end; default 1.
        ends: Draw the − and + signs past the ends, default true; + rides on the growing end.
        color: Default ``green``.
        sign_color: Default ``text``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The microtubule.
    """
    path, bead, rows = _tubulin(_key(spec, ("points", "w")))
    color, w, share = spec.get("color", "green"), float(spec.get("w", 44)), _unit(spec.get("grow", 1))
    total = _lengths(path)[-1]
    groups: dict[tuple, list] = {(depth, tone): [np.zeros((0, 9, 2))] for depth in (2, 1, 0) for tone in (0, 1)}
    ring = _oval(0, 0, bead * 0.52, n=9)
    for depth, at, centres, tones in rows:
        for tone in (0, 1):
            groups[depth, tone].append(centres[(tones == tone) & (at <= share * total)][:, None] + ring[None])
    core = _slice(path, np.full(len(path), w * 0.44), 0, share * total)
    parts = [_mob(kit, [core] if core is not None else [], _mix(kit, color, "black", 0.78))]
    for (depth, tone), polys in groups.items():
        parts.append(_mob(kit, np.concatenate(polys), _mix(kit, _mix(kit, color, "white", 0.3) if tone else _mix(kit, color, "black", 0.3), "black", 0.2 * depth)))
    if spec.get("ends", True):
        way = _tangents(path)
        tip = _at(path, share * total)
        front = way[int(np.argmin(np.hypot(*(path - tip).T)))]
        for glyph, p in (("−", path[0] - way[0] * w * 0.95), ("+", tip + front * w * 0.95)):
            parts.append(kit.symbol(glyph, *p, w * 0.7, spec.get("sign_color", "text")))
    return m.VGroup(*parts)


def _stance(spec: dict) -> dict:
    """Positions of the feet, hip and cargo of a motor at its current step."""
    kind = spec.get("kind", "kinesin")
    if kind not in ("kinesin", "dynein"):
        raise ValueError(f"motor: unknown kind {kind!r}")
    path = _curve(spec["points"], step=6)
    total = _lengths(path)[-1]
    size = float(spec.get("size", 60))
    stride, step = float(spec.get("stride", 0.8 * size)), float(spec.get("step", 0))
    if kind == "dynein":
        path = path[::-1]
    start = float(spec.get("start", stride))
    n = int(np.floor(step))
    f = float(_smoothstep(step - n))
    side = (-1 if spec.get("above", True) else 1) * (1 if kind == "kinesin" else -1)
    tan = _tangents(path)

    def on(dist: float, lift: float) -> np.ndarray:
        """A point ``lift`` px off the track's surface at a distance along it (straight on past the ends)."""
        s = _lengths(path)
        way = np.array([np.interp(dist, s, tan[:, 0]), np.interp(dist, s, tan[:, 1])])
        way = way / np.hypot(*way)
        over = min(dist, 0.0) + max(dist - total, 0.0)
        return _at(path, dist) + way * over + _normal(way) * side * (float(spec.get("track_w", 44)) / 2 + lift)

    foot_r = (0.27 if kind == "kinesin" else 0.2) * size
    still, moving = start + n * stride, start + (n - 1 + 2 * f) * stride
    feet = [on(still, foot_r * 0.8), on(moving, foot_r * 0.8 + 0.42 * size * np.sin(np.pi * f))]
    if n % 2:
        feet = feet[::-1]
    body = start + (n - 0.5 + f) * stride
    bob = 0.04 * size * np.sin(np.pi * f)
    return {"kind": kind, "size": size, "feet": feet, "foot_r": foot_r, "hip": on(body, 0.95 * size + bob),
            "seat": on(body - 0.12 * size, 2.05 * size + bob), "on": on, "body": body, "bob": bob,
            "way": on(body + 1, 0) - on(body - 1, 0)}


def motor_points(spec: dict) -> dict:
    """Where a ``motor`` is at its current ``step``.

    Args:
        spec: The same fields as the ``motor`` component.

    Returns:
        ``feet`` (two [x, y]), ``hip`` and ``cargo`` (centre of the vesicle).
    """
    g = _stance(spec)
    r = float(spec.get("cargo_r", 0.95 * g["size"]))
    up = (g["seat"] - g["hip"]) / np.hypot(*(g["seat"] - g["hip"]))
    return {"feet": [f.tolist() for f in g["feet"]], "hip": g["hip"].tolist(), "cargo": (g["seat"] + up * r * 0.92).tolist()}


def motor(spec: dict, kit: Kit) -> m.Mobject:
    """A motor protein walking hand over hand along a microtubule, carrying a cargo.

    Kinesin walks to the plus end (the last point), dynein to the minus end (the first point).
    Give it the same ``points`` as its ``microtubule`` and tween ``step`` with ``ease: linear``.

    Fields:
        points: The track (px), minus end first.
        step: Steps taken so far, continuous; each whole number is a rest with both feet down.
        kind: ``kinesin`` (default) or ``dynein``.
        size: Leg length scale (px), default 60; the motor with cargo is about 4 sizes tall.
        stride: Distance covered per step (px), default 0.8 size.
        start: Distance of the first standing foot from the end it starts at (px), default one stride.
        track_w: Diameter of the microtubule (px), default 44.
        above: Walk on the upper side of a track running right, default true.
        cargo: ``vesicle`` (default), ``mitochondrion`` or ``none``.
        cargo_r: Cargo radius (px), default 0.95 size.
        color: Default ``teal`` for kinesin, ``gold`` for dynein.
        cargo_color: Default ``purple`` (``red`` for a mitochondrion).

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The motor.
    """
    g = _stance(spec)
    size, hip, seat = g["size"], g["hip"], g["seat"]
    color = spec.get("color", "teal" if g["kind"] == "kinesin" else "gold")
    line = float(np.clip(size * 0.045, 2, 5))
    ahead = g["way"] / np.hypot(*g["way"])
    shades = (_mix(kit, color, "black", 0.45), _mix(kit, color, "black", 0.1))
    legs = []
    for foot, shade, back in zip(g["feet"], shades, (True, False), strict=True):
        rim = color if back else _mix(kit, color, "white", 0.45)
        lift = (hip - foot) / np.hypot(*(hip - foot))
        if g["kind"] == "kinesin":
            knee = (foot + hip) / 2 + ahead * 0.13 * size
            legs.append(_mob(kit, [_ribbon(_curve([foot, knee, hip], step=4), 0.075 * size)], shade, rim, line * 0.7))
            toe = _turn(_curve(np.array([(-1.15, 0.35), (-0.7, -0.75), (0.25, -0.95), (1.15, -0.2), (1.0, 0.7), (0, 0.85)]) * g["foot_r"],
                               closed=True, step=3), float(np.arctan2(ahead[1], ahead[0])))
            legs.append(_mob(kit, [toe + foot], shade, rim, line))
        else:
            ring = foot + lift * 0.52 * size
            legs.append(_mob(kit, [_ribbon(np.array([foot, ring]), 0.045 * size)], shade, rim, line * 0.7))
            legs.append(_mob(kit, [_oval(*foot, 0.11 * size, 0.08 * size, n=16)], shade, rim, line * 0.7))
            legs.append(_mob(kit, [_ribbon(_curve([ring, (ring + hip) / 2 + ahead * 0.16 * size, hip + (seat - hip) * 0.15], step=4), 0.06 * size)],
                             shade, rim, line * 0.7))
            petals = [_oval(*(ring + 0.2 * size * np.array([np.cos(a), np.sin(a)])), 0.115 * size, n=14) for a in np.arange(6) / 6 * TAU]
            legs.append(_mob(kit, _union(petals, 1.0, 3), shade, rim, line * 0.8))
            legs.append(_mob(kit, [_oval(*ring, 0.075 * size, n=12)], "black"))
    t = np.linspace(0, 1, 36)
    rod, run = seat - hip, (seat - hip) / np.hypot(*(seat - hip))
    coil = [hip + t[:, None] * rod + _normal(run) * (np.sin(t * TAU * 2.5 + p) * 0.06 * size)[:, None] for p in (0, np.pi)]
    parts = [legs[i] for i in range(len(legs) // 2)]
    parts.append(_mob(kit, coil, None, color, max(line * 1.3, 2.5), closed=False))
    parts += legs[len(legs) // 2:]
    parts.append(_mob(kit, [_oval(*hip, 0.1 * size, n=16)], _mix(kit, color, "black", 0.1), _mix(kit, color, "white", 0.4), line * 0.7))
    r, cargo = float(spec.get("cargo_r", 0.95 * size)), spec.get("cargo", "vesicle")
    centre = seat + run * r * 0.92
    if cargo == "vesicle":
        ink = spec.get("cargo_color", "purple")
        parts.append(_mob(kit, [_oval(*centre, r, n=48)], _mix(kit, ink, "black", 0.68), _mix(kit, ink, "white", 0.3), max(line, 3)))
        parts.append(_mob(kit, [_oval(*centre, r * 0.88, n=48)], None, _mix(kit, ink, "black", 0.2), 2))
        q = np.sqrt((np.arange(16) + 0.5) / 16) * 0.7 * r
        a = np.arange(16) * 2.4
        parts.append(_mob(kit, _dots(centre + np.stack([q * np.cos(a), q * np.sin(a)], axis=1), 0.085 * r, 10), _mix(kit, ink, "white", 0.25)))
    elif cargo == "mitochondrion":
        centre = seat + run * r * 0.52
        parts += _mitochondrion(kit, *centre, 2.5 * r, 1.1 * r, float(np.degrees(np.arctan2(ahead[1], ahead[0]))), spec.get("cargo_color", "red"), 2)
    feet = [hip + rod * 0.96 + _normal(run) * s * 0.17 * size for s in (-1, 1)]
    if cargo != "none":
        parts.append(_mob(kit, [_ribbon(np.array([hip + rod * 0.8, f]), 0.05 * size) for f in feet], color))
    return m.VGroup(*parts)


# ---------------------------------------------------------------- muscle, leg, tools, brain


def muscle_points(spec: dict) -> dict:
    """Where the ends and the surface of a ``muscle`` are at its current ``contract``.

    Args:
        spec: The same fields as the ``muscle`` component.

    Returns:
        ``left`` and ``right`` ends, ``top`` and ``bottom`` of the belly, and ``centre``, as [x, y].
    """
    x, y, w, h, turn = _muscle_size(spec)
    spots = {"left": (-w / 2, 0), "right": (w / 2, 0), "top": (0, -h / 2), "bottom": (0, h / 2), "centre": (0, 0)}
    return {name: (_turn(np.array([p]), turn)[0] + (x, y)).tolist() for name, p in spots.items()}


def _muscle_size(spec: dict) -> tuple[float, float, float, float, float]:
    """Current centre, length, thickness and angle of a muscle (volume is kept)."""
    c = _unit(spec.get("contract", 0))
    w0, turn = float(spec["w"]), np.radians(float(spec.get("angle", 0)))
    w = w0 * (1 - 0.28 * c)
    hold = {"center": 0.0, "left": -1.0, "right": 1.0}[spec.get("fixed", "center")]
    off = _turn(np.array([[hold * (w0 - w) / 2, 0.0]]), turn)[0]
    return float(spec["x"]) + off[0], float(spec["y"]) + off[1], w, float(spec.get("h", 0.26 * w0)) * (w0 / w), turn


def muscle(spec: dict, kit: Kit) -> m.Mobject:
    """Striated muscle: a tapered bundle with tendons, or one cut fibre.

    Fields:
        x, y: Centre at rest (px).
        w, h: Length and thickness at rest (px); default h is 0.26 w.
        contract: 0-1, shortens by 28 % and thickens; default 0.
        shape: ``belly`` (default; spindle with tendons) or ``fibre`` (a cylinder with a cut end).
        fixed: End that stays put: ``center`` (default), ``left`` or ``right``.
        angle: Degrees clockwise, default 0.
        fibres: Number of fibres across, default 6 (belly only).
        color: Default ``red``.
        tendon_color: Default ``grey_light``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The muscle.

    Raises:
        ValueError: For an unknown ``shape``.
    """
    x, y, w, h, turn = _muscle_size(spec)
    color, shape = spec.get("color", "red"), spec.get("shape", "belly")
    if shape not in ("belly", "fibre"):
        raise ValueError(f"muscle: unknown shape {shape!r}")
    return m.VGroup(*_muscle(kit, x, y, w, h, turn, color, spec.get("tendon_color", "grey_light"), shape, int(spec.get("fibres", 6))))


def _muscle(kit: Kit, x: float, y: float, w: float, h: float, turn: float, color: str, tendon: str, shape: str, fibres: int,
            bands: int = 34) -> list[m.Mobject]:
    """The parts of a muscle at its current size."""
    line = float(np.clip(h * 0.025, 2, 5))

    def put(p: np.ndarray) -> np.ndarray:
        """From the muscle's own frame to the canvas."""
        return _turn(p, turn) + (x, y)

    t = np.linspace(-1, 1, 61)
    dark, mid, light = _mix(kit, color, "black", 0.62), _mix(kit, color, "black", 0.4), _mix(kit, color, "white", 0.25)
    if shape == "fibre":
        edge = np.stack([t * w / 2, np.full(61, h / 2)], axis=1)
        body = np.vstack([edge * (1, -1), _oval(w / 2, 0, 0.13 * h, h / 2, n=40)[np.r_[30:40, 0:11]], edge[::-1]])
        a = np.linspace(-np.pi / 2, np.pi / 2, 15)
        rows = [np.stack([c + 0.13 * h * np.cos(a), h / 2 * np.sin(a)], axis=1) for c in np.linspace(-w / 2, w / 2, bands + 2)[1:-1]]
        rng = np.random.default_rng(2)
        q, b = np.sqrt((np.arange(18) + 0.5) / 18) * 0.82, np.arange(18) * 2.4 + rng.uniform(0, 0.2)
        ends = np.stack([-w / 2 + 0.13 * h * q * np.cos(b), h / 2 * q * np.sin(b)], axis=1)
        return [_mob(kit, [put(body)], mid, color, line),
                _mob(kit, [put(np.stack([t * w / 2 * 0.98 + 0.05 * h, np.full(61, -0.2 * h)], axis=1))], None, light, 0.14 * h, stroke_opacity=0.22, closed=False),
                _mob(kit, [put(r) for r in rows[::2]], None, dark, max(w / bands * 0.42, 2), closed=False),
                _mob(kit, [put(r) for r in rows[1::2]], None, light, 2, closed=False, stroke_opacity=0.55),
                _mob(kit, [put(_oval(-w / 2, 0, 0.13 * h, h / 2))], dark, color, line),
                _mob(kit, [put(_oval(*e, 0.018 * h, 0.05 * h, n=10)) for e in ends], light, fill_opacity=0.8)]
    span = 0.74 * w / 2
    belly = h / 2 * (0.2 + 0.8 * np.cos(t * np.pi / 2) ** 0.75)
    cords = np.stack([np.linspace(-w / 2, w / 2, 40), np.zeros(40)], axis=1)
    away = np.abs(np.linspace(-1, 1, 40))
    thick = h * (0.055 + 0.13 * (1 - _smoothstep((away - 0.62) / 0.3)) + 0.03 * away**12)
    lanes = np.linspace(-1, 1, fibres + 1)
    seams = [np.stack([t * span, q * belly], axis=1) for q in lanes[1:-1]]
    lane = np.arange(fibres)[:, None]
    at = (np.arange(bands)[None] + 0.5 + 0.35 * (lane % 2)) / bands * 2 - 1
    reach, a, b = np.interp(at, t, belly), lanes[:-1, None], lanes[1:, None]
    rows = np.stack([np.stack([at * span + bow, share * reach], axis=-1) for bow, share in
                     ((0, a + 0.12 * (b - a)), (0.012 * h, (a + b) / 2), (0, b - 0.12 * (b - a)))], axis=2)[np.abs(at) < 0.97]
    body = np.vstack([np.stack([t * span, -belly], axis=1), np.stack([t * span, belly], axis=1)[::-1]])
    return [_mob(kit, [put(_ribbon(cords, thick))], _mix(kit, tendon, "black", 0.3), tendon, line * 0.8),
            _mob(kit, [put(_soften(body, 0.02 * h, 4))], mid, color, line),
            _mob(kit, [put(np.stack([t * span * 0.8, np.interp(t * 0.8, t, belly) * q], axis=1)) for q in (-0.5,)], None, light, 0.16 * h, stroke_opacity=0.2,
                 closed=False),
            _mob(kit, put(rows), None, dark, max(0.74 * w / bands * 0.36, 2), closed=False),
            _mob(kit, [put(s) for s in seams], None, dark, line, closed=False)]


def _pose(spec: dict) -> dict:
    """Joint positions of the leg at its current ``kick``, in px."""
    size, kick = float(spec["size"]), _unit(spec.get("kick", 0))
    knee = np.array([spec["x"], spec["y"]], dtype=float)
    a = np.radians(98 - float(spec.get("swing", 55)) * kick)
    shin = np.array([np.cos(a), np.sin(a)])
    front = np.array([np.sin(a), -np.cos(a)])
    bisect = front + (0, -1)
    bisect = bisect / np.hypot(*bisect)
    cap = knee + bisect * 0.165 * size
    return {"size": size, "kick": kick, "knee": knee, "shin": shin, "front": front, "cap": cap, "bisect": bisect,
            "tuber": knee + shin * 0.27 * size + front * 0.085 * size, "ankle": knee + shin * 0.98 * size,
            "quad": knee + (-0.47 * size, -0.115 * size), "ham": knee + (-0.5 * size, 0.125 * size)}


def leg_points(spec: dict) -> dict:
    """Where the parts of a ``leg`` are at its current ``kick``.

    Args:
        spec: The same fields as the ``leg`` component.

    Returns:
        ``knee``, ``kneecap``, ``tendon`` (where the hammer taps, on the skin), ``extensor`` and ``flexor``
        (middles of the two thigh muscles), ``ankle`` and ``hip``, as [x, y].
    """
    g = _pose(spec)
    tap = (g["cap"] + g["tuber"]) / 2 + (g["bisect"] + g["front"]) * 0.042 * g["size"]
    return {"knee": g["knee"].tolist(), "kneecap": g["cap"].tolist(), "tendon": tap.tolist(), "extensor": g["quad"].tolist(),
            "flexor": g["ham"].tolist(), "ankle": g["ankle"].tolist(), "hip": (g["knee"] - (g["size"], 0)).tolist()}


def leg(spec: dict, kit: Kit) -> m.Mobject:
    """A seated leg from the side: thigh to the left, shin hanging, with bones, kneecap and muscles.

    Fields:
        x, y: Centre of the knee joint (px).
        size: Length of the thigh (px); the shin is as long.
        kick: 0-1, the shin swings forward (right) and the extensor muscle thickens; default 0.
        swing: Full kick angle in degrees, default 55.
        color: Skin outline, default ``grey_light``.
        muscle_color: Default ``red``.
        bone_color: Default ``text``.
        extensor, flexor: 0-1 visibility of the front and back thigh muscles, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The leg.
    """
    g = _pose(spec)
    size, knee, shin, front, ankle = g["size"], g["knee"], g["shin"], g["front"], g["ankle"]
    skin, bone = spec.get("color", "grey_light"), spec.get("bone_color", "text")
    line = float(np.clip(size * 0.008, 2.5, 5))
    t = np.linspace(0, 1, 30)
    thigh = _ribbon(knee + (t[:, None] - 1) * (size, 0), size * (0.255 - 0.075 * _smoothstep(t)), (False, True))
    calf = 0.135 - 0.065 * _smoothstep((t - 0.35) / 0.6) + 0.03 * np.exp(-((t - 0.3) / 0.16) ** 2)
    lower = _ribbon(knee + t[:, None] * shin * size * 0.98 - front * (0.02 * size * np.sin(np.pi * t))[:, None], size * calf)
    heel, toe = ankle + shin * 0.07 * size - front * 0.045 * size, ankle + shin * 0.1 * size + front * 0.33 * size
    foot = _ribbon(_curve([heel, (heel + toe) / 2 - shin * 0.012 * size, toe], step=5), np.interp(np.linspace(0, 1, len(_curve([heel, (heel + toe) / 2 - shin * 0.012 * size, toe], step=5))), [0, 0.35, 1], [0.075 * size, 0.07 * size, 0.035 * size]))
    cover = _oval(*(knee + g["bisect"] * 0.055 * size), 0.17 * size)
    outline = _union([thigh, lower, foot, cover], 0.018 * size, 5)
    contour = outline[0]
    left = contour[:, 0] < knee[0] - 0.985 * size
    parts = [_mob(kit, outline, _mix(kit, skin, "black", 0.86))]
    keep = np.roll(contour, -int(np.flatnonzero(left)[-1]) - 1, axis=0)[:int((~left).sum())] if left.any() and not (left[0] and left[-1]) else contour[~left]
    parts.append(_mob(kit, [keep], None, skin, line, closed=False))

    def long_bone(a: np.ndarray, b: np.ndarray, thick: float, head: float, tail: float) -> np.ndarray:
        """A shaft with two knuckles."""
        q = np.linspace(0, 1, 40)
        far = np.hypot(*(b - a))
        return _ribbon(a + q[:, None] * (b - a), size * (thick + head * np.exp(-(q * far / (0.055 * size)) ** 2) + tail * np.exp(-((1 - q) * far / (0.055 * size)) ** 2)))

    ivory = _mix(kit, bone, "black", 0.35)
    parts.append(_mob(kit, [long_bone(knee + (-0.97 * size, 0.0), knee + (-0.045 * size, 0), 0.034, 0.0, 0.045),
                            long_bone(knee + shin * 0.075 * size, ankle, 0.03, 0.045, 0.012)], ivory, bone, line * 0.8))
    cord = _mix(kit, "white", skin, 0.3)
    show_front, show_back = _unit(spec.get("extensor", 1)), _unit(spec.get("flexor", 1))
    behind = knee + shin * 0.16 * size - front * 0.06 * size
    ribbons = [_ribbon(_curve([knee + (-0.24 * size, -0.115 * size), knee + (-0.08 * size, -0.135 * size), g["cap"]], step=5), 0.024 * size),
               _ribbon(_curve([g["cap"], (g["cap"] + g["tuber"]) / 2 + g["front"] * 0.012 * size, g["tuber"]], step=5), 0.021 * size)]
    parts.append(_mob(kit, [_ribbon(_curve([knee + (-0.27 * size, 0.125 * size), knee + (-0.09 * size, 0.115 * size), behind], step=5), 0.016 * size)],
                      _mix(kit, cord, "black", 0.25), cord, line * 0.6, show_back, show_back))
    parts.append(_mob(kit, ribbons, _mix(kit, cord, "black", 0.25), cord, line * 0.6))
    flesh = spec.get("muscle_color", "red")
    for name, spot, long, thick, seen in (("quad", g["quad"], 0.92 - 0.1 * g["kick"], 0.155 + 0.035 * g["kick"], show_front),
                                          ("ham", g["ham"], 0.86 + 0.05 * g["kick"], 0.13 - 0.02 * g["kick"], show_back)):
        group = m.VGroup(*_muscle(kit, spot[0] - (0.02 if name == "quad" else 0) * size, spot[1], long * size, thick * size, 0.0, flesh, skin, "belly", 3, 22))
        for part in group:
            part.set_opacity(part.get_fill_opacity() * seen) if part.get_stroke_width() == 0 else part.set_fill(opacity=part.get_fill_opacity() * seen).set_stroke(opacity=part.get_stroke_opacity() * seen)
        parts.append(group)
    tilt = float(np.arctan2(g["bisect"][1], g["bisect"][0]))
    parts.append(_mob(kit, [_oval(*g["cap"], 0.038 * size, 0.07 * size, tilt)], ivory, bone, line))
    return m.VGroup(*parts)


def hammer(spec: dict, kit: Kit) -> m.Mobject:
    """A reflex hammer whose rubber head lands on a point.

    Fields:
        x, y: Point that is hit (px), e.g. ``leg_points(spec)["tendon"]``.
        size: Length of the handle (px).
        swing: 0-1: 0 is drawn back, 1 touches the point; default 1. Tween with ``there_and_back``.
        angle: Direction of the blow in degrees (180, default, hits toward the left).
        color: Rubber head, default ``gold``.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The hammer.
    """
    size, blow = float(spec["size"]), np.radians(float(spec.get("angle", 180)))
    line = float(np.clip(size * 0.012, 2, 5))
    way = np.array([np.cos(blow), np.sin(blow)])
    grip = np.array([spec["x"], spec["y"]], dtype=float) - way * 0.17 * size + _normal(way) * size * (1 if way[0] > 0 else -1)
    back = np.radians(38) * (1 - _unit(spec.get("swing", 1))) * (-1 if way[0] > 0 else 1)
    head = np.array([(0.185, 0.0), (-0.09, 0.125), (-0.09, -0.125)]) * size
    base = np.array([spec["x"], spec["y"]], dtype=float) - way * 0.17 * size
    rubber = _turn(_soften(head, 0.016 * size, max(0.01 * size, 1.5)), blow) + base
    shaft = _ribbon(np.array([base, base + (grip - base) * 0.6, grip]), np.array([0.018, 0.02, 0.034]) * size)
    turned = [_turn(p - grip, back) + grip for p in (shaft, rubber)]
    color = spec.get("color", "gold")
    return m.VGroup(_mob(kit, turned[:1], _mix(kit, "grey_light", "black", 0.45), "grey_light", line),
                    _mob(kit, turned[1:], _mix(kit, color, "black", 0.35), color, line))


def electrode(spec: dict, kit: Kit) -> m.Mobject:
    """A glass micropipette with electrolyte and a wire inside; its open tip is at (x, y).

    Fields:
        x, y: The tip (px).
        angle: Direction from the tip to the back end in degrees (0 right, -90 up), default -55.
        length: Default 420 px.
        w: Barrel diameter (px), default 0.13 length.
        tip_w: Opening of the tip (px), default 0.1 w.
        color: Glass, default ``grey_light``.
        fluid: Electrolyte, default ``teal``.
        glow: 0-1, the tip lights up (current passes); default 0.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The electrode.
    """
    length = float(spec.get("length", 420))
    w = float(spec.get("w", 0.13 * length))
    tip, turn = float(spec.get("tip_w", max(0.1 * w, 5))), np.radians(float(spec.get("angle", -55)))
    color, fluid, line = spec.get("color", "grey_light"), spec.get("fluid", "teal"), float(np.clip(w * 0.05, 2.5, 5))
    t = np.linspace(0, 1, 50)
    half = tip / 2 + (w - tip) / 2 * (0.42 * np.clip(t / 0.42, 0, 1) + 0.58 * _smoothstep(t / 0.55) ** 1.3)

    def put(p: np.ndarray) -> np.ndarray:
        """From the pipette's frame (axis to the right) to the canvas."""
        return _turn(p, turn) + (spec["x"], spec["y"])

    axis = np.stack([t * length, np.zeros(50)], axis=1)
    glow = _unit(spec.get("glow", 0))
    fill = axis[:42]
    wire = np.array([[0.36 * length, 0], [1.12 * length, 0]])
    return m.VGroup(*(_mob(kit, [put(_oval(0, 0, tip * 0.5 + w * 0.3 * j / 5))], "yellow", fill_opacity=0.22 * glow) for j in range(5, 0, -1)),
                    _mob(kit, [put(_ribbon(axis, half, (False, False)))], _mix(kit, color, "black", 0.82), fill_opacity=0.9),
                    _mob(kit, [put(_ribbon(fill, half[:42] * 0.72, (False, False)))], _mix(kit, fluid, "black", 0.45), fill_opacity=0.85),
                    _mob(kit, [put(wire)], None, "white", max(w * 0.06, 2.5), closed=False),
                    _mob(kit, [put(np.stack([axis[:, 0], s * half], axis=1)) for s in (-1, 1)], None, color, line, closed=False),
                    _mob(kit, [put(np.stack([axis[26:46, 0], -0.55 * half[26:46]], axis=1))], None, "white", max(w * 0.07, 2), closed=False, stroke_opacity=0.5),
                    _mob(kit, [put(_oval(length, 0, w * 0.14, w / 2))], _mix(kit, color, "black", 0.7), color, line))


_CEREBRUM = [(-0.5, 0.0), (-0.475, -0.15), (-0.39, -0.28), (-0.24, -0.37), (-0.05, -0.41), (0.14, -0.39), (0.31, -0.31),
             (0.43, -0.18), (0.49, -0.03), (0.475, 0.09), (0.4, 0.15), (0.29, 0.15), (0.17, 0.165), (0.07, 0.225), (-0.06, 0.265),
             (-0.2, 0.25), (-0.275, 0.185), (-0.3, 0.125), (-0.39, 0.115), (-0.47, 0.085)]
_SULCI = [[(-0.3, 0.125), (-0.2, 0.085), (-0.08, 0.055), (0.05, 0.02), (0.15, -0.04), (0.19, -0.1)],
          [(0.045, -0.405), (0.03, -0.32), (0.055, -0.25), (0.01, -0.17), (0.02, -0.1), (-0.03, -0.03)],
          [(-0.06, -0.34), (-0.05, -0.26), (-0.09, -0.19), (-0.07, -0.11), (-0.1, -0.04)],
          [(0.14, -0.33), (0.12, -0.25), (0.15, -0.18), (0.11, -0.12)],
          [(-0.42, -0.19), (-0.34, -0.21), (-0.27, -0.17), (-0.18, -0.2), (-0.13, -0.27)],
          [(-0.46, -0.07), (-0.38, -0.09), (-0.31, -0.04), (-0.22, -0.07), (-0.16, -0.02)],
          [(-0.32, -0.28), (-0.24, -0.27), (-0.19, -0.33)], [(-0.44, 0.04), (-0.35, 0.03), (-0.28, 0.06), (-0.2, 0.02)],
          [(-0.22, 0.17), (-0.12, 0.13), (0.0, 0.135), (0.11, 0.085), (0.22, 0.05), (0.28, -0.02)],
          [(-0.12, 0.215), (-0.02, 0.19), (0.08, 0.17), (0.17, 0.12)], [(0.22, -0.32), (0.21, -0.23), (0.27, -0.17), (0.25, -0.09)],
          [(0.36, -0.22), (0.32, -0.13), (0.37, -0.06), (0.34, 0.02), (0.28, 0.08)], [(0.46, -0.04), (0.41, 0.0), (0.42, 0.07)]]


def brain(spec: dict, kit: Kit) -> m.Mobject:
    """A brain from the side (front to the left) with cerebellum, brainstem and spinal cord.

    Fields:
        x, y: Centre of the cerebrum (px).
        w: Width of the cerebrum (px).
        cord: Length of the spinal cord below the brainstem (px), default 0.7 w; 0 for none.
        color: Default ``pink``.
        cord_color: Brainstem and cord, default ``grey_light``.
        glow: 0-1, the cerebrum lights up; default 0.
        cord_glow: 0-1, the cord lights up; default 0.
        flip: Face right, default false.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        The brain.
    """
    w, cord = float(spec["w"]), float(spec.get("cord", 0.7 * float(spec["w"])))
    color, nerve = spec.get("color", "pink"), spec.get("cord_color", "grey_light")
    sign, line = (-1 if spec.get("flip") else 1), float(np.clip(w * 0.007, 2.5, 6))

    def put(points: list | np.ndarray) -> np.ndarray:
        """From brain widths to the canvas."""
        return np.asarray(points, dtype=float) * (sign * w, w) + (spec["x"], spec["y"])

    skin = _curve(_CEREBRUM, closed=True, step=0.008)
    s = _lengths(np.vstack([skin, skin[:1]]))
    ripple = 0.0075 * np.abs(np.sin(s[:-1] / s[-1] * np.pi * 25)) ** 0.7
    skin = skin - _normal(_tangents(skin)) * ripple[:, None]
    end = 0.43 + cord / w
    stem = _curve([(0.06, 0.12), (0.095, 0.24), (0.135, 0.34), (0.15, 0.43), *([(0.155, 0.43 + (end - 0.43) * 0.5), (0.15, end)] if cord > 0 else [])], step=0.02)
    d = _lengths(stem)
    half = 0.03 + 0.032 * np.exp(-((d - 0.15) / 0.075) ** 2) + 0.012 * np.exp(-d / 0.3)
    half = half * (1 - 0.45 * _smoothstep((d - d[-1] + 0.12) / 0.12) * (cord > 0))
    little = _curve([(0.13, 0.2), (0.2, 0.14), (0.33, 0.13), (0.42, 0.19), (0.41, 0.28), (0.31, 0.335), (0.2, 0.32), (0.14, 0.27)], closed=True, step=0.01)
    leaves = [_curve([(0.15, 0.23 + q * 0.4), (0.27, 0.225 + q), (0.4, 0.215 + q * 0.9)], step=0.02) for q in (-0.055, -0.02, 0.015, 0.05, 0.08)]
    lit, cord_lit = _unit(spec.get("glow", 0)), _unit(spec.get("cord_glow", 0))
    trunk = put(_ribbon(stem, half))
    return m.VGroup(_mob(kit, [trunk], _mix(kit, nerve, "black", 0.65), nerve, line * 0.9),
                    _mob(kit, [trunk], "yellow", fill_opacity=0.55 * cord_lit),
                    _mob(kit, [put(stem[4:])], None, _mix(kit, nerve, "black", 0.3), max(line * 0.6, 2), closed=False),
                    _mob(kit, [put(little)], _mix(kit, color, "black", 0.72), _mix(kit, color, "black", 0.1), line),
                    _mob(kit, [put(q) for q in leaves], None, _mix(kit, color, "black", 0.3), max(line * 0.6, 2), closed=False),
                    _mob(kit, [put(skin)], _mix(kit, color, "black", 0.62), color, line),
                    _mob(kit, [put(skin * 0.8 + (-0.02, -0.035))], _mix(kit, color, "black", 0.5), fill_opacity=0.45),
                    _mob(kit, [put(skin)], "yellow", fill_opacity=0.45 * lit),
                    _mob(kit, [put(_curve(q, step=0.012)) for q in _SULCI], None, _mix(kit, color, "black", 0.05), line * 0.8, closed=False))
