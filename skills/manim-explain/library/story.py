"""Shape library: the recurring character of a series, always drawn the same.

``our_neuron`` is one motor neuron with its axon running to a foot whose big toe curls. Every episode of
"From Molecule to Neuron" opens and closes on it, so the viewer recognises it at once.
"""

import manimgx as m
import numpy as np

from explain.objects import Kit, library_module

SOMA = (330.0, 470.0)
AXON = [[470, 480], [760, 545], [1090, 500], [1330, 520]]
FOOT = [[1500, 250], [1496, 420], [1470, 520], [1462, 585], [1486, 618], [1560, 624], [1660, 626], [1716, 622],
        [1722, 596], [1716, 566], [1660, 532], [1606, 480], [1590, 400], [1592, 250]]
TOE = [[1700, 566], [1742, 562], [1784, 572], [1800, 596], [1786, 620], [1742, 625], [1700, 622]]
HINGE = (1706.0, 594.0)


def spec_of(spec: dict) -> dict:
    """The ``neuron:cell`` entry behind ``our_neuron``, for ``neuron.cell_points``.

    Args:
        spec: The ``our_neuron`` layout entry.

    Returns:
        A ``neuron:cell`` spec in unscaled canvas pixels.
    """
    return {"x": SOMA[0], "y": SOMA[1], "r": 74, "kind": "motor", "seed": 4, "axon": AXON,
            "targets": [[1476, 470], [1474, 520], [1476, 572]], "spike": spec.get("spike", 0),
            "glow": spec.get("glow", 0), "input": spec.get("input", 0), "input_tips": spec.get("input_tips"),
            "input_color": spec.get("input_color", "red"), "myelin": spec.get("myelin", 0),
            "ais": spec.get("ais", 0), "spike_color": "teal"}


def place(spec: dict, x: float, y: float) -> list[float]:
    """Where a point of the full-size drawing lands for this entry's ``cx``, ``cy`` and ``scale``.

    Args:
        spec: The layout entry.
        x: Full-size x (px).
        y: Full-size y (px).

    Returns:
        ``[x, y]`` on the canvas.
    """
    s = float(spec.get("scale", 1.0))
    return [spec.get("cx", 960) + (x - 960) * s, spec.get("cy", 540) + (y - 480) * s]


def points(spec: dict) -> dict:
    """Canvas positions of the parts, for attaching labels, boutons and close-ups.

    Args:
        spec: The ``our_neuron`` layout entry.

    Returns:
        ``soma``, ``axon_start``, ``terminal``, ``toe`` as ``[x, y]`` and ``tips``, the dendrite tips.
    """
    found = library_module("neuron").cell_points(spec_of(spec))
    return {"soma": place(spec, *SOMA), "axon_start": place(spec, *found["initial_segment"]),
            "terminal": place(spec, 1474, 520), "toe": place(spec, 1760, 594),
            "tips": [place(spec, *tip) for tip in found["dendrite_tips"]]}


def our_neuron(spec: dict, kit: Kit) -> m.Mobject:
    """The series' neuron: soma on the left, long axon, and the foot it moves on the right.

    Fields:
        cx, cy, scale: Where the drawing's centre goes and its size, default 960, 540, 1 (full frame).
        spike, glow, input, input_tips, input_color, myelin, ais: As in ``neuron:cell``.
        toe: 0-1, the big toe curls down.
        foot: 0-1, opacity of the foot, default 1.

    Args:
        spec: The layout entry.
        kit: Unit conversion and builders.

    Returns:
        A VGroup of the foot, the toe and the neuron.
    """
    cell = {k: v for k, v in spec_of(spec).items() if v is not None}
    neuron = library_module("neuron").cell(cell, kit)
    shown = float(spec.get("foot", 1.0))
    look = {"fill_color": kit.color("grey_dark"), "fill_opacity": 0.45 * shown, "stroke_color": kit.color("grey_light"),
            "stroke_width": kit.stroke(4), "stroke_opacity": shown}

    def outline(corners: list, close: bool) -> m.VMobject:
        """A smooth outline through corners.

        Args:
            corners: ``[x, y]`` points (px).
            close: Whether to join the ends.

        Returns:
            The shape.
        """
        path = [kit.pt(*p) for p in corners]
        return m.VMobject(**look).set_points_smoothly([*path, path[0]] if close else path)

    foot = outline(FOOT, False)
    angle = np.radians(34) * float(spec.get("toe", 0.0))
    turn = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    toe = outline([(turn @ (np.array(p) - HINGE) + HINGE).tolist() for p in TOE], False)
    group = m.VGroup(toe, foot, neuron)
    scale = float(spec.get("scale", 1.0))
    group.scale(scale, about_point=kit.pt(960, 480))
    for part in group.family_members_with_points() if scale != 1 else ():
        part.set_stroke(width=part.get_stroke_width() * scale, family=False)
    return group.shift(kit.pt(spec.get("cx", 960), spec.get("cy", 540)) - kit.pt(960, 480))
