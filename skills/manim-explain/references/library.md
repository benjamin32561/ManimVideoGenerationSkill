# Shape library

Animated shapes (biology; people, a garden and philosophical devices), usable in every style as `component` objects named `<module>:<name>`.
Preview them with `scripts/gallery.py`; move them with the `tween` action.

# flow

## flow:stream
Particles streaming along a path. Fields: `points`, `phase` (tween it, `ease: linear`; 1 = one full trip),
`count`, `r`, `color`, `spread` (0), `seed` (1).

## flow:trace
A plotted line that draws itself. Fields: `points` (sampled curve), `progress` 0-1, `stroke`,
`stroke_width` (4), `dot_r` (0, playhead while drawing).

# membrane

Lipid membranes and the machines in them. Outside is up, inside is down. `x, y` is the centre of the
membrane at the protein, unless noted. Draw the `bilayer` first and the protein over it (higher `z`).
Every 0-1 field is made for `tween`; the component's box stays the same while it runs, and it already
includes the space that arriving and leaving molecules need. A `tween` can only move a field that is
written in the object, so write its start value (`"open": 0`).

Gap to leave in the bilayer, as `[centre, width]`: channel 0.74 w, pump `[x - 0.12 w, 1.0 w]`, carrier
0.76 w, gpcr 0.96 w, enzyme_membrane 0.92 w, vesicle exactly `patch`.

## membrane:bilayer
Two rows of round heads with two wavy tails per lipid, straight, curved or closed.

| field | default | meaning |
|---|---|---|
| x0, x1, y | required without `points` | straight strip, `y` is its centre line |
| points | - | instead: smooth path through these points |
| closed | false | join the path into a ring |
| thickness | 90 | head to head (px) |
| gaps | none | `[centre, width]` pairs left empty: x on a strip, distance along a path |
| head_r | 0.115 thickness | head radius |
| color, tail_color | grey, grey | heads; tails (drawn darker) |
| core | 1 | opacity of the dark oily core |

```json
{"type": "component", "name": "membrane:bilayer", "x0": 100, "x1": 1820, "y": 540, "thickness": 130, "gaps": [[960, 126]]}
```

## membrane:channel
A channel cut open: two halves, a dark pore, two gate leaves that swing on hinges.

| field | default | meaning |
|---|---|---|
| x, y, w, h | w 170, h 240 | centre and size |
| color | teal | body; use the ion's colour |
| kind | leak | `leak` (no gate, always open), `voltage`, `ligand` |
| open | 0 | 0 gate shut, 1 folded down against the walls |
| sensor | = open | voltage: charged helices down (0) or up (1); set it to move sensor before gate |
| inactivated | absent | voltage: 0 ball hangs on its chain, 1 plugs the pore from inside; no ball unless given |
| sites | 1 | ligand: 1 (right) or 2 notches |
| bound, bound2 | 0, = bound | ligand: transmitter flies in and docks; `bound2` is the left site |
| ligand_color, ligand2_color | purple, same | transmitters (NMDA: glutamate and glycine) |
| block | absent | 1 Mg2+ sits in the pore, 0 thrown out upward and gone |
| block_color | grey_light | that ion |
| gate_color | light tint | gate leaves |

```json
{"type": "component", "name": "membrane:channel", "x": 960, "y": 540, "w": 360, "h": 480, "kind": "voltage", "color": "red", "open": 0, "inactivated": 0}
```
Recipes: sodium channel in a spike = tween `open` 0→1, then `inactivated` 0→1, then both →0 (ball leaves
last: tween `open` first). With the ball in, the gate stays propped open whatever `open` says. Coincidence
detector = `kind: ligand, open: 0, bound: 0, block: 1`; tween `bound` and `open` →1 (still blocked), then `block` →0.
An ion of radius up to 0.07 w passes the narrowest part: run a `flow:stream` straight down `x`.

## membrane:pentamer_top
The five-subunit receptor from above; the two alpha subunits differ in colour.

| field | default | meaning |
|---|---|---|
| x, y, r | r 170 | centre, outer radius |
| color, alpha_color | teal, blue | three subunits; the two alphas |
| open | 0 | lobes twist, central pore dilates |
| bound | 0 | two transmitters dock at the alpha interfaces |
| ligand_color | purple | |

```json
{"type": "component", "name": "membrane:pentamer_top", "x": 960, "y": 540, "r": 300, "open": 0, "bound": 0}
```

## membrane:pump
Na+/K+ ATPase: 3 Na+ out, 2 K+ in, one ATP per `cycle`. 0 and 1 are the same picture.

| field | default | meaning |
|---|---|---|
| x, y, w, h | w 180, h 230 | centre and size of the membrane part; lobes reach 0.62 h lower |
| cycle | 0 | 0-0.14 Na+ in · 0.14-0.25 ATP docks · 0.25-0.36 phosphate stays, ADP leaves · 0.36-0.48 flips out · 0.48-0.6 Na+ leaves · 0.6-0.71 K+ in · 0.71-0.78 phosphate leaves · 0.78-0.88 flips back · 0.88-1 K+ leaves |
| color | pink | alpha subunit |
| beta, beta_color | true, blue_dark | small subunit on the left |
| na_color, k_color, atp_color | red, yellow, gold | |
| ion_r | 0.068 w | |

```json
{"type": "component", "name": "membrane:pump", "x": 960, "y": 420, "w": 300, "h": 380, "cycle": 0}
```
Recipe: narrate step by step with tweens to 0.14, 0.25, 0.36, 0.48, 0.6, 0.71, 0.78, 0.88, 1 (`ease: linear`).

## membrane:carrier
A transporter that rocks: open out, shut, open in. Never open on both sides.

| field | default | meaning |
|---|---|---|
| x, y, w, h | w 170, h 220 | centre and size |
| cycle | 0 | boarding 0-0.2, rock 0.24-0.42, leaving 0.44-0.6, rock back 0.7-0.86; antiport: driver leaves 0.4-0.52, cargo boards 0.52-0.66 and leaves 0.86-1 |
| mode | symport | `symport`, `antiport`, `uniport` |
| direction | in | way of the driver (uniport: of the cargo): `in` = down, `out` = up; antiport cargo goes the other way |
| color | teal | |
| driver_color, cargo_color | red, purple | |
| driver_count, cargo_count | 1, 1 | 1 or 2 |
| cargo_shape | ball | or `hexagon` for a sugar |
| ion_r, cargo_r | 0.07 w, 0.085 w | |

```json
{"type": "component", "name": "membrane:carrier", "x": 960, "y": 540, "w": 300, "h": 390, "mode": "symport", "driver_count": 2, "cycle": 0}
```

## membrane:gpcr
Seven helices threaded by one chain, pocket on top.

| field | default | meaning |
|---|---|---|
| x, y, w, h | w 230, h 190 | centre, size of the helix bundle; loops add 0.2 h |
| bound | 0 | ligand drops into the pocket |
| active | 0 | right-hand helices swing out below |
| color, ligand_color | blue, purple | |
| tail | true | long chain ends |

```json
{"type": "component", "name": "membrane:gpcr", "x": 700, "y": 400, "bound": 0, "active": 0}
```

## membrane:g_protein
Alpha (hook with a nucleotide cleft), beta (propeller), gamma (helix), hung by lipid anchors.
Here `y` is the membrane's INNER FACE: bilayer y + thickness / 2.

| field | default | meaning |
|---|---|---|
| x, y, w | w 260 | centre of the trimer, inner face, width (0.55 w tall) |
| swap | 0 | GDP leaves (0-0.5), GTP enters (0.45-1) |
| split | 0 | alpha and beta-gamma slide apart |
| alpha_dx, bg_dx | -0.4 w, 0.4 w | how far each slides |
| hydrolyse | 0 | last phosphate leaves, GTP fades to grey GDP; only visible after `swap` |
| anchor | 0.16 w | length of the lipid anchors |
| alpha_color, beta_color, gamma_color | teal, blue_dark, blue | |
| gtp_color, gdp_color | gold, grey | GTP has three phosphates, GDP two |

```json
{"type": "component", "name": "membrane:g_protein", "x": 740, "y": 445, "swap": 0, "split": 0, "hydrolyse": 0}
```
Recipe: gpcr `bound` →1, `active` →1; g_protein `swap` →1, `split` →1, `hydrolyse` →1, `split` →0. That end
picture equals the start.

## membrane:enzyme_membrane
Adenylate cyclase: two helix bundles over two catalytic lobes that clasp an active site.

| field | default | meaning |
|---|---|---|
| x, y, w, h | w 230, h 170 | centre and size of the helix part; the lobes reach y + 0.6 h + 0.5 w |
| active | 0 | lobes close, brighten, the site glows |
| made | 0 | second messengers leave one by one and scatter below |
| count, r, seed | 14, 0.036 w, 1 | molecules, radius, scatter |
| spread, drop | 0.95 w, 0.8 h | half width and depth of the cloud |
| color, product_color, glow_color | green, gold, gold | |

```json
{"type": "component", "name": "membrane:enzyme_membrane", "x": 1200, "y": 400, "active": 0, "made": 0}
```

## membrane:vesicle
A synaptic vesicle and its patch of plasma membrane: docks, fuses, spills, flattens. `y` is the plasma
membrane's centre line.

| field | default | meaning |
|---|---|---|
| x, y, r | r 110 | point on the plasma membrane under the vesicle; outer radius |
| thickness | 0.4 r | both membranes; give the `bilayer` the same |
| patch | 4.8 r | width of plasma membrane drawn here; bilayer gap `[x, patch]` |
| side | above | side of the cytoplasm: `above` or `below` |
| gap | 0.42 r | free space before docking; tween from a large value to bring the vesicle in |
| zip | 0 | SNAREs splayed (0) or coiled (1), which pulls the vesicle down |
| fuse | 0 | 0-0.15 contact, 0.28 pore opens, about 0.5 omega, 1 flat with everything spilled |
| calcium | absent | Ca2+ docks on synaptotagmin; no synaptotagmin unless given |
| snares | true | draw the SNAREs |
| count, dot_r, seed | 26, 0.062 r, 1 | transmitter |
| cleft, spread | 1.5 r, 1.7 r | depth and half width of the spill |
| color, tail_color, vesicle_color | grey, grey, = color | membranes |
| transmitter_color | purple | |
| v_snare_color, t_snare_color, snap_color | blue, red, green | synaptobrevin, syntaxin, SNAP-25 |
| sensor_color, calcium_color | teal, blue | synaptotagmin, Ca2+ |

```json
{"type": "component", "name": "membrane:vesicle", "x": 960, "y": 500, "r": 150, "thickness": 60, "patch": 760, "zip": 0, "calcium": 0, "fuse": 0}
```
Recipes: tween `zip` →1, `calcium` →1, `fuse` →1. Running `fuse` backwards also pulls the transmitter back in, so do not use it for recycling. The pore opens in one
frame at `fuse` 0.28, so stop at 0.27 or 0.33, not in between. Cut SNAREs (botulinum): hold `zip` at 0.

## membrane:ions
A seeded crowd in a rectangle, evenly spread.

| field | default | meaning |
|---|---|---|
| x0, y0, x1, y1 | required | rectangle; no ion crosses it |
| count | required | may be tweened: ions grow in one by one, the others stay |
| r | 13 | radius |
| color | red | |
| sign, sign_color | none, black | `+`, `−` or `2+`, drawn as strokes |
| jitter_phase | 0 | Brownian drift; whole numbers give the same picture |
| jitter | 0.6 r | size of the drift |
| spacing | 2.8 r | how strongly ions keep off the edges; ions always go to the widest hole left |
| seed | 1 | |

```json
{"type": "component", "name": "membrane:ions", "x0": 200, "y0": 100, "x1": 1720, "y1": 380, "count": 24, "color": "red", "sign": "+", "jitter_phase": 0}
```

# neuron

Use as `{"type": "component", "name": "neuron:<component>", ...}`. Canvas px, y down. Tween the fields marked 0-1, plus `wraps` and `step`; the 0-1 ones are safe at both ends. Do not tween counts or seeds, nor the position, size or shape of `cell` and `astrocyte` (their outline is rebuilt, 130 ms or more a frame): use a move action instead. Write a field you want to tween into the layout with its start value (`tween` reads it from there). Required fields have default `-`.

## Position helpers

Plain Python, no drawing: `from explain.objects import library_module; n = library_module("neuron")`, then `n.cell_points(spec)` with the same dict as the component. All points are px.

- `cell_points`: `soma` [x, y]; `initial_segment` [x, y] (its middle; on a sensory neuron the first point of the axon, where the spike starts); `terminals` and `dendrite_tips`, lists of [x, y]; `axon` the smooth main axon path; `nodes` the gaps between myelin segments; `box` [x0, y0, x1, y1].
- `axon_points`: `nodes` (centres of the nodes of Ranvier, both ends included), `sheaths` (centres of the segments), `upper` and `lower` (the membrane lines, as point lists along the path; `upper` is on the left of the direction of travel, i.e. above for a path running right).
- `synapse_points`: `pre_y` and `post_y` (the flat membrane lines, px), `zone` [x0, x1] where both are flat, `vesicles` and `docked` centres, `vesicle_r`, `folds` (bottoms of the muscle folds, `nmj` only), `bouton` and `post` (centres of the two interiors).
- `body_cell_points`: `nucleus`, `er` and `golgi` as [x, y]; `mitochondria`, `vesicles` and `lysosomes` as lists of [x, y]; `membrane`, the points of the outline at the right, bottom, left and top.
- `motor_points`: `feet` (two [x, y]), `hip` and `cargo` (centre of the vesicle).
- `muscle_points`: `left` and `right` ends, `top` and `bottom` of the belly, and `centre`, as [x, y].
- `leg_points`: `knee`, `kneecap`, `tendon` (where the hammer taps, on the skin), `extensor` and `flexor` (middles of the two thigh muscles), `ankle` and `hip`, as [x, y].

Synapse membranes: flat lines at `y - cleft/2` (bouton) and `y + cleft/2` (lower cell) for x within 0.34 w of `x`; `cleft` is 0.07 w unless set.

## neuron:`cell`

A whole neuron: soma, branching dendrites, axon and boutons in one organic outline.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the soma (px). |
| `r` | - | Soma radius (px); every other size follows it. |
| `kind` | `pyramidal` | `pyramidal` (default), `interneuron`, `motor` or `sensory` (pseudo-unipolar: the axon passes by and the soma hangs on a stalk). |
| `axon` | 8 r straight down | Waypoints of the axon (px), away from the soma; default 8 r straight down. For `sensory`: the whole fibre, from the sense organ to the last branch point. |
| `targets` | none | Exact bouton tips (px); overrides `terminals`, `arbor` and `spread`. |
| `terminals` | 5 | Number of boutons, default 5 (0 for a cut axon). |
| `arbor, spread` | 2.4 r and 2.6 r | Length and width of the terminal fan (px), default 2.4 r and 2.6 r. |
| `bouton_r, axon_w` | 0.2 r each | Bouton radius and axon width (px), default 0.2 r each. |
| `dendrites` | 4, 5, 7 | Number of basal (pyramidal, up to 6) or primary dendrites; default 4, 5, 7. |
| `reach` | 6 / 3.6 / 4 / 1.6 by kind | Dendrite length in soma radii, default 6 / 3.6 / 4 / 1.6 by kind. |
| `depth` | 2 | How many times each dendrite splits, default 2 (sensory 1). |
| `angle` | opposite the axon | Direction of the apical dendrite in degrees (0 right, 90 down); default opposite the axon. |
| `spines` | 0 | Spine density, 0 (default) for none, 1 for normal. |
| `seed` | 1 | Shape seed, default 1. |
| `color` | `grey_light` | Outline, default `grey_light`. |
| `fill` | the outline colour | Colour the dark body tint is mixed from, default the outline colour. |
| `nucleus` | `blue` | Nucleus colour, default `blue`. |
| `myelin` | 0 | 0-1, sheath grows on the axon; default 0. |
| `segments` | by length | Number of myelin segments; default by length. |
| `myelin_color` | `blue` | Default `blue`. |
| `spike` | 0 | 0-1, the action potential from initial segment to boutons; nothing shows at 0 and 1. |
| `spike_color` | `yellow` | Default `yellow`. |
| `glow` | 0 | 0-1, the soma lights up; default 0. |
| `glow_color` | the spike colour | Default the spike colour. |
| `input` | 0 | 0-1, pulses from the dendrite tips to the soma; nothing shows at 0 and 1. |
| `input_color` | `red` | Default `red` (excitatory); use `green` for inhibitory. |
| `input_tips` | all | Indices into `dendrite_tips` that carry the input; default all. |
| `ais` | 0 | 0-1, tints the initial segment in the spike colour; default 0. |

```json
{"type": "component", "name": "neuron:cell", "x": 500, "y": 500, "r": 80, "kind": "motor", "axon": [[700, 520], [1000, 560], [1400, 520]], "spike": 0, "glow": 0, "input": 0, "myelin": 0}
```

Tween: `glow` 0→1 (`there_and_back`), then `spike` 0→1 with `ease: linear` over 1.5-3 s; one synaptic input: set `input_tips: [3]` and tween `input` 0→1; `myelin` 0→1 to wrap the axon. Connect two neurons: put one cell's `cell_points(...)["dendrite_tips"][i]` into the other's `targets`. Reset `spike` to 0 (nothing shows at 0 or 1) with a `change` before firing again.

## neuron:`axon`

An axon close-up: a tube with membrane edges, growing myelin and a travelling active region.

| field | default | meaning |
|---|---|---|
| `points` | - | Path of the axis (px), two or more waypoints, in the direction of travel. |
| `w` | 90 | Tube diameter at the start (px), default 90. |
| `w_end` | `w` | Diameter at the end, default `w`. |
| `color` | `grey_light` | Membrane, default `grey_light`. |
| `fill` | the membrane colour | Colour the dark tube tint is mixed from, default the membrane colour. |
| `ends` | `open` | `open` (default; cut tube with an oval mouth) or `none`. |
| `myelin` | 0 | 0-1, the sheath grows from nothing to its full thickness; default 0. |
| `segments` | 3 | Number of sheaths, default 3. There is a node before, between and after them. |
| `node` | 0.55 w | Length of a node of Ranvier (px), default 0.55 w. |
| `thickness` | 0.42 w | Full sheath thickness on each side (px), default 0.42 w. |
| `cutaway` | 1 | 1 (default) cuts the sheath open so the axon shows inside; 0 closes it. |
| `myelin_color` | `blue` | Default `blue`. |
| `wave` | 0 | 0-1, the active region travels the length; nothing shows at 0 and 1. |
| `mode` | `continuous` | `continuous` (default) or `saltatory` (nodes fire in turn, a streak runs between). |
| `wave_len` | 1.6 w | Length of the active region (px), default 1.6 w. |
| `wave_color` | `red` | Depolarized membrane, default `red`. |
| `wake_color` | `yellow` | Refractory wake behind it, default `yellow`. |

```json
{"type": "component", "name": "neuron:axon", "points": [[200, 540], [1720, 540]], "w": 130, "myelin": 1, "mode": "saltatory", "wave": 0}
```

Tween: `wave` 0→1 `ease: linear`; same path twice, `continuous` above `saltatory`, for the race; `myelin` 0→1; `cutaway` 0→1 to open the sheath. `myelin` changes the box by up to 0.42 w per side: keep labels clear.

## neuron:`myelin_section`

A cross-section of an axon with a glial sheet spiralling around it.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the axon (px). |
| `r` | - | Axon radius (px). |
| `wraps` | 4 | Number of turns, continuous from 0; tween it to wrap the axon. |
| `pitch` | 0.16 r | Thickness of one turn (px), default 0.16 r. |
| `angle` | -50 | Side of the glial cell body in degrees (0 right, 90 down), default -50. |
| `cell` | true | Draw the glial cell body, default true. |
| `color` | `grey_light` | Axon membrane, default `grey_light`. |
| `myelin_color` | `blue` | Default `blue`. |

```json
{"type": "component", "name": "neuron:myelin_section", "x": 960, "y": 560, "r": 190, "wraps": 0}
```

Tween: `wraps` 0→5, linear. The drawing grows outward by `pitch` per turn.

## neuron:`synapse`

A synapse close-up: the bouton above, the cleft, and a spine, dendrite shaft or muscle below.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the cleft (px). |
| `w` | - | Width of the bouton (px). |
| `h` | 1.3 w | Height of the whole drawing (px), default 1.3 w; 55 % is above the cleft. |
| `cleft` | 0.07 w | Width of the cleft (px), default 0.07 w. |
| `kind` | `spine` | `spine` (default), `shaft` or `nmj` (folded muscle membrane). |
| `vesicles` | 14 | Number of free vesicles, default 14. |
| `docked` | 0 | Number of vesicles at the active zone, default 0. |
| `vesicle_r` | 0.042 w | Radius (px), default 0.042 w. |
| `clear` | 0.2 w | Height above the active zone kept free (px), default 0.2 w. |
| `mito` | true | Draw a mitochondrion in the bouton, default true. |
| `density` | 1 | 0-1 opacity of the active zone and postsynaptic density, default 1. |
| `pre_color, post_color` | `grey_light`, `red` for nmj | Outlines, default `grey_light` (`red` below for `nmj`). |
| `transmitter` | `purple` | Vesicle colour, default `purple`. |
| `glow, post_glow` | 0 | 0-1, the bouton or the lower cell lights up; default 0. |
| `glow_color` | `yellow` | Default `yellow`. |
| `seed` | 1 | Vesicle seed, default 1. |

```json
{"type": "component", "name": "neuron:synapse", "x": 960, "y": 580, "w": 760, "kind": "spine", "docked": 3, "glow": 0}
```

Tween: `glow` 0→1 when the spike arrives, `post_glow` for the response. To animate release, set `vesicles`/`docked` to 0 and place membrane-module vesicles at `synapse_points(...)["docked"]`; channels go at y = `pre_y`, receptors at y = `post_y`, x inside `zone`.

## neuron:`astrocyte`

An astrocyte: a star of fine bushy arms, some ending in flat end-feet.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `r` | - | Radius of the cell body (px). |
| `feet` | none | List of [x, y] points where an end-foot presses flat (a vessel, a synapse); default none. |
| `arms` | 10 | Number of arms, default 10. |
| `reach` | 3.6 | Arm length in radii, default 3.6. |
| `glow` | 0 | 0-1, the body lights up; default 0. |
| `color` | `purple` | Default `purple`. |
| `seed` | 1 | Shape seed, default 1. |

```json
{"type": "component", "name": "neuron:astrocyte", "x": 960, "y": 540, "r": 90, "feet": [[1450, 540]]}
```

Tween: `glow` 0→1 `there_and_back`.

## neuron:`oligodendrocyte`

An oligodendrocyte: arms reach several axons and wrap a myelin segment on each.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the cell body (px). |
| `r` | - | Radius of the cell body (px). |
| `sheaths` | four | List of [x, y, angle, length, axon width]: centre (px), direction of the axon (degrees), sheath length and axon diameter (px). Default: four, on an axon above and one below. |
| `axons` | true | Draw a short piece of axon through every sheath, default true. |
| `wrap` | 1 | 0-1: the arms reach out, then the sheaths spread; default 1. |
| `glow` | 0 | 0-1, the body lights up; default 0. |
| `color` | `blue` | Default `blue`. |
| `axon_color` | `grey_light` | Default `grey_light`. |
| `seed` | 1 | Shape seed, default 1. |

```json
{"type": "component", "name": "neuron:oligodendrocyte", "x": 960, "y": 540, "r": 90, "wrap": 0}
```

Tween: `wrap` 0→1 over 2-4 s: the arms reach the axons by 0.5, the sheaths spread after 0.4.

## neuron:`microglia`

A microglial cell, from resting (thin branched arms) to reactive (round, short spikes).

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `r` | - | Radius of the resting cell body (px). |
| `reactive` | 0 | 0-1, default 0. |
| `arms` | 7 | Number of arms, default 7. |
| `reach` | 3.2 | Length of the resting arms in radii, default 3.2. |
| `glow` | 0 | 0-1, the body lights up; default 0. |
| `color` | `gold` | Default `gold`. |
| `seed` | 1 | Shape seed, default 1. |

```json
{"type": "component", "name": "neuron:microglia", "x": 960, "y": 540, "r": 110, "reactive": 0}
```

Tween: `reactive` 0→1 over 2 s.

## neuron:`mitochondrion`

A mitochondrion cut open: outer membrane, folded inner membrane (cristae) and matrix.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `w, h` | 0.45 w (h) | Length and thickness (px); default h is 0.45 w. |
| `angle` | 0 | Degrees clockwise, default 0. |
| `color` | `red` | Default `red`. |
| `glow` | 0 | 0-1, the matrix lights up in gold (making ATP); default 0. |
| `seed` | 1 | Cristae seed, default 1. |

```json
{"type": "component", "name": "neuron:mitochondrion", "x": 960, "y": 540, "w": 640, "glow": 0}
```

Tween: `glow` 0→1 when it makes ATP.

## neuron:`nucleus`

A cell nucleus: double envelope with pores, chromatin threads and a nucleolus.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `w, h` | 0.9 w (h) | Size (px); default h is 0.9 w. |
| `color` | `blue` | Default `blue` (DNA). |
| `seed` | 1 | Chromatin seed, default 1. |

```json
{"type": "component", "name": "neuron:nucleus", "x": 960, "y": 540, "w": 420}
```

Tween: Static; `x`, `y`, `w`, `h` can be tweened to zoom.

## neuron:`er`

Endoplasmic reticulum: a stack of flat folded sacs, studded with ribosomes when rough.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `w, h` | 0.6 w (h) | Size (px); default h is 0.6 w. |
| `folds` | 5 | Number of layers, default 5. |
| `rough` | true | Draw ribosomes, default true. |
| `angle` | 0 | Degrees clockwise, default 0. |
| `color` | `teal` | Default `teal`. |
| `ribosome_color` | `gold` | Default `gold`. |

```json
{"type": "component", "name": "neuron:er", "x": 960, "y": 540, "w": 640}
```

Tween: Static.

## neuron:`golgi`

A Golgi apparatus: a stack of curved flat sacs with budding vesicles.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `w, h` | 0.7 w (h) | Size (px); default h is 0.7 w. |
| `angle` | 0 | Degrees clockwise, default 0 (the shipping side faces down). |
| `color` | `gold` | Default `gold`. |

```json
{"type": "component", "name": "neuron:golgi", "x": 960, "y": 540, "w": 560}
```

Tween: Static.

## neuron:`body_cell`

A generic animal cell with its organelles; each one has its own visibility field.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre (px). |
| `w, h` | 0.72 w (h) | Size (px); default h is 0.72 w. |
| `nucleus, er, golgi, mitochondria, vesicles, lysosomes` | 1 | 0-1 visibility of each, default 1. Tween to 0.15 to dim one, to 0 to hide it. |
| `color` | `grey_light` | Cell membrane, default `grey_light`. |
| `seed` | 1 | Outline seed, default 1. |

```json
{"type": "component", "name": "neuron:body_cell", "x": 960, "y": 540, "w": 1300, "er": 1, "golgi": 1}
```

Tween: Focus on one organelle: tween the others to 0.15. Follow a protein: ER, then Golgi, then a vesicle, using `body_cell_points`.

## neuron:`microtubule`

A microtubule: rows of tubulin beads along a path, plus end at the last point.

| field | default | meaning |
|---|---|---|
| `points` | - | Path of the axis (px), from the minus end to the plus end. |
| `w` | 44 | Diameter (px), default 44. |
| `grow` | 1 | 0-1, share of the length that has been assembled from the minus end; default 1. |
| `ends` | true | Draw the − and + signs past the ends, default true; + rides on the growing end. |
| `color` | `green` | Default `green`. |
| `sign_color` | `text` | Default `text`. |

```json
{"type": "component", "name": "neuron:microtubule", "points": [[300, 850], [1600, 850]], "w": 90, "grow": 1}
```

Tween: `grow` 0→1 linear to assemble, 1→0.4 fast for catastrophe.

## neuron:`motor`

A motor protein walking hand over hand along a microtubule, carrying a cargo.

| field | default | meaning |
|---|---|---|
| `points` | - | The track (px), minus end first. |
| `step` | 0 | Steps taken so far, continuous; each whole number is a rest with both feet down. |
| `kind` | `kinesin` | `kinesin` (default) or `dynein`. |
| `size` | 60 | Leg length scale (px), default 60; the motor with cargo is about 4 sizes tall. |
| `stride` | 0.8 size | Distance covered per step (px), default 0.8 size. |
| `start` | one stride | Distance of the first standing foot from the end it starts at (px), default one stride. |
| `track_w` | 44 | Diameter of the microtubule (px), default 44. |
| `above` | true | Walk on the upper side of a track running right, default true. |
| `cargo` | `vesicle` | `vesicle` (default), `mitochondrion` or `none`. |
| `cargo_r` | 0.95 size | Cargo radius (px), default 0.95 size. |
| `color` | `teal`, dynein `gold` | Default `teal` for kinesin, `gold` for dynein. |
| `cargo_color` | `purple` | Default `purple` (`red` for a mitochondrion). |

```json
{"type": "component", "name": "neuron:motor", "points": [[300, 850], [1600, 850]], "size": 150, "track_w": 90, "kind": "kinesin", "step": 0}
```

Tween: `step` 0→8 `ease: linear` (about 0.4 s per step). Same `points` as the track, `track_w` = its `w`, larger `z`.

## neuron:`muscle`

Striated muscle: a tapered bundle with tendons, or one cut fibre.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre at rest (px). |
| `w, h` | 0.26 w (h) | Length and thickness at rest (px); default h is 0.26 w. |
| `contract` | 0 | 0-1, shortens by 28 % and thickens; default 0. |
| `shape` | `belly` | `belly` (default; spindle with tendons) or `fibre` (a cylinder with a cut end). |
| `fixed` | `center` | End that stays put: `center` (default), `left` or `right`. |
| `angle` | 0 | Degrees clockwise, default 0. |
| `fibres` | 6 | Number of fibres across, default 6 (belly only). |
| `color` | `red` | Default `red`. |
| `tendon_color` | `grey_light` | Default `grey_light`. |

```json
{"type": "component", "name": "neuron:muscle", "x": 960, "y": 540, "w": 1200, "contract": 0}
```

Tween: `contract` 0→1, or `there_and_back` for a twitch; `fixed: left` for a muscle anchored on the left.

## neuron:`leg`

A seated leg from the side: thigh to the left, shin hanging, with bones, kneecap and muscles.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the knee joint (px). |
| `size` | - | Length of the thigh (px); the shin is as long. |
| `kick` | 0 | 0-1, the shin swings forward (right) and the extensor muscle thickens; default 0. |
| `swing` | 55 | Full kick angle in degrees, default 55. |
| `color` | `grey_light` | Skin outline, default `grey_light`. |
| `muscle_color` | `red` | Default `red`. |
| `bone_color` | `text` | Default `text`. |
| `extensor, flexor` | 1 | 0-1 visibility of the front and back thigh muscles, default 1. |

```json
{"type": "component", "name": "neuron:leg", "x": 1000, "y": 320, "size": 600, "kick": 0}
```

Tween: Reflex: hammer `swing` 0→1, then `kick` 0→1 `there_and_back` 1 s later. The kick changes the box: keep the lower right free.

## neuron:`hammer`

A reflex hammer whose rubber head lands on a point.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Point that is hit (px), e.g. `leg_points(spec)["tendon"]`. |
| `size` | - | Length of the handle (px). |
| `swing` | 1 | 0-1: 0 is drawn back, 1 touches the point; default 1. Tween with `there_and_back`. |
| `angle` | 180 | Direction of the blow in degrees (180, default, hits toward the left). |
| `color` | `gold` | Rubber head, default `gold`. |

```json
{"type": "component", "name": "neuron:hammer", "x": 1105, "y": 387, "size": 300, "swing": 0}
```

Tween: `swing` 0→1 in 0.3 s.

## neuron:`electrode`

A glass micropipette with electrolyte and a wire inside; its open tip is at (x, y).

| field | default | meaning |
|---|---|---|
| `x, y` | - | The tip (px). |
| `angle` | -55 | Direction from the tip to the back end in degrees (0 right, -90 up), default -55. |
| `length` | 420 px | Default 420 px. |
| `w` | 0.13 length | Barrel diameter (px), default 0.13 length. |
| `tip_w` | 0.1 w | Opening of the tip (px), default 0.1 w. |
| `color` | `grey_light` | Glass, default `grey_light`. |
| `fluid` | `teal` | Electrolyte, default `teal`. |
| `glow` | 0 | 0-1, the tip lights up (current passes); default 0. |

```json
{"type": "component", "name": "neuron:electrode", "x": 700, "y": 800, "length": 600, "glow": 0}
```

Tween: `glow` 0→1 while current passes; tween `x`, `y` to bring it in.

## neuron:`brain`

A brain from the side (front to the left) with cerebellum, brainstem and spinal cord.

| field | default | meaning |
|---|---|---|
| `x, y` | - | Centre of the cerebrum (px). |
| `w` | - | Width of the cerebrum (px). |
| `cord` | 0.7 w | Length of the spinal cord below the brainstem (px), default 0.7 w; 0 for none. |
| `color` | `pink` | Default `pink`. |
| `cord_color` | `grey_light` | Brainstem and cord, default `grey_light`. |
| `glow` | 0 | 0-1, the cerebrum lights up; default 0. |
| `cord_glow` | 0 | 0-1, the cord lights up; default 0. |
| `flip` | false | Face right, default false. |

```json
{"type": "component", "name": "neuron:brain", "x": 960, "y": 400, "w": 700, "cord_glow": 0}
```

Tween: `glow` or `cord_glow` 0→1.

# molecule: DNA, RNA, proteins and their machines

`library/molecule.py`. Pixels, y down, palette tokens.

- **Write out the fields you will tween** (`tween` needs a start value) and leave out the ones you will not.
  A component gets an invisible frame that covers the full motion of every moving field in its spec, so its box
  stays constant during the tween. A field you list but never use only makes the box larger.
- The first build with a new set of fields measures that frame (0.01 to 1 s, most for `fork` and `proteasome`); later builds use the
  stored one. Tweening a size (`w`, `h`, `r`) measures it again at every frame and is slow: use a scale action.
- Helpers are plain functions: `from explain.objects import library_module; library_module("molecule").ribosome_sites(spec)`.

## molecule:helix

DNA double helix along an axis; spins, flattens to a ladder, unzips.

| field | default | meaning |
|---|---|---|
| x, y | required | centre (px) |
| w | required | length along the axis |
| r | w/10 | radius |
| pitch | 4.6 r | length of one turn |
| pairs | 10 | base pairs per turn |
| angle | 0 | tilt in degrees, clockwise |
| sequence | filler | bases of the first strand from the left |
| twist | 1 | 1 helix, 0 flat ladder |
| phase | 0 | turns about the axis |
| unzip | 0 | 0-1, share opened from one end; the helix spins as it opens |
| unzip_from | right | `right` or `left` |
| spread | 1.3 r | how far each opened strand moves out |
| letters | 0 | 0-1, letters on the rungs; use with twist 0 |
| band | 0.3 r | ribbon width |
| color, color2 | blue, = color | the two backbones |

```json
{"type": "component", "name": "molecule:helix", "x": 960, "y": 540, "w": 1500, "r": 120, "sequence": "ATGCGTAC", "twist": 1, "phase": 0, "unzip": 0}
```

Tweens: spin `phase` 0→1 (`ease: linear`); flatten `twist` 1→0, then `letters` 0→1; open `unzip` 0→0.6.

## molecule:strand

One readable strand: letters on tiles standing on a backbone. Tile tips fit their partner (A-T/U pointed, G-C round); purines are longer.

| field | default | meaning |
|---|---|---|
| x, y | required | middle of the backbone |
| sequence | required | letters, left to right |
| kind | dna | `dna` or `rna` (gold backbone) |
| side | up | where the bases point, `up` or `down` |
| direction | right | `right` puts 5' at the left |
| ends | false | 5' and 3' marks; the mark follows the growing end |
| pitch | 48 | width of one base |
| h | 2.1 pitch | length of a whole base pair |
| shown | 1 | 0-1, bases added one by one |
| grow_from | 5 | `5`, `left` or `right` |
| pair_bonds | 0 | 0-1, 2 dots (A-T/U) or 3 dots (G-C) at the tips; set it on one strand only |
| letters | 1 | 0-1 |
| mark, glow | none, 1 | indices of lit bases, and the strength 0-1 |
| band | 0.3 pitch | backbone width |
| color | blue / gold | backbone |

```json
{"type": "component", "name": "molecule:strand", "x": 960, "y": 640, "sequence": "ATGCCGTA", "pitch": 90, "side": "up", "ends": true, "shown": 0, "pair_bonds": 0}
```

Helper: `strand_partner_y(spec)` gives the partner's y (= y ∓ (h + band)); `strand_sites(spec)` gives base centres.

Tweens: copy a template: partner strand with `side: down`, `direction: left`, y from the helper, `shown` 0→1 (`ease: linear`), then `pair_bonds` 0→1.

## molecule:fork

Replication fork moving right. Top: leading strand, 5'→3' towards the fork. Bottom: Okazaki fragments, each from an RNA primer near the fork, growing 5'→3' away from it.

| field | default | meaning |
|---|---|---|
| x, y | required | centre |
| w | required | width; the drawing is about 0.32 w tall |
| r | 0.036 w | helix radius |
| progress | 0.6 | 0-1, how far the fork has moved |
| machines | 1 | 0-1, opacity of helicase and polymerases |
| ligate | 0 | 0-1, primers become DNA and gaps close |
| ends | false | 5' and 3' marks; leave 0.05 w free at the left |
| mirror | false | fork moves left (do not combine with `ends`) |
| sequence | filler | bases of the top old strand |
| color, new_color | blue, pale blue | old and new strands |
| primer_color, polymerase_color, helicase_color | gold, teal, pink |  |

```json
{"type": "component", "name": "molecule:fork", "x": 980, "y": 540, "w": 1650, "progress": 0, "machines": 1, "ligate": 0, "ends": true}
```

Helper: `fork_sites(spec)`: helicase, leading_polymerase, lagging_polymerase, leading_strand, lagging_strand, parent.

Tweens: `progress` 0→1 with `ease: linear`, 6 s or longer; the lagging polymerase hops to each new primer. Then `machines` 1→0.2 and `ligate` 0→1.

## molecule:enzyme

Protein machine with a groove that closes, lights up, binds and is phosphorylated.

| field | default | meaning |
|---|---|---|
| x, y | required | centre |
| w, h | required, 0.86 w | size |
| variant | generic | `generic` (pocket on top, allosteric notch lower right), `polymerase` (hand), `helicase` (ring), `nuclease` (jaws) |
| closed | 0 | 0-1, conformational change |
| pocket | 1 | 0-1, depth of the active site |
| glow, glow_color | 0, yellow | light around the body |
| phosphate | 0 | 0-1, P tag flies in and attaches, upper left |
| substrate | 0 | 0-1, substrate enters the pocket (`generic`) |
| product | 0 | 0-1, docked substrate splits and leaves (needs substrate 1) |
| ligand | 0 | 0-1, regulator docks in the allosteric site (`generic`) |
| color, substrate_color, ligand_color | teal, gold, purple |  |
| seed | 4 | surface folds |

```json
{"type": "component", "name": "molecule:enzyme", "x": 960, "y": 580, "w": 560, "closed": 0, "substrate": 0, "product": 0}
```

Helper: `enzyme_sites(spec)`: pocket, allosteric, phosphate.

Tweens: catalysis: `substrate` 0→1, `closed` 0→1, `closed` 1→0 with `product` 0→1. Switch on: `phosphate` 0→1, then `closed` and `glow` 0→1. Allostery: `ligand` 0→1 with `closed` 0→1.

## molecule:transcription

RNA polymerase moving right on DNA with an open bubble. Bottom strand is the template; the RNA leaves upwards, 5' end first.

| field | default | meaning |
|---|---|---|
| x, y | required | centre of the DNA |
| w | required | length of DNA |
| r | 0.045 w | helix radius; the drawing reaches 5 r above and 3.5 r below |
| progress | 0.5 | 0-1, position along the gene; RNA length follows it |
| bubble | 1 | 0-1, 0 is closed DNA |
| machine, rna | 1, 1 | 0-1, opacity of the polymerase and the RNA |
| ends | false | 5' on the RNA |
| sequence | filler | coding (top) strand |
| color, rna_color, machine_color | blue, gold, teal |  |

```json
{"type": "component", "name": "molecule:transcription", "x": 960, "y": 640, "w": 1600, "progress": 0, "bubble": 0}
```

Helper: `transcription_sites(spec)`: polymerase, coding, template, rna, rna_end.

Tweens: `bubble` 0→1 (initiation), then `progress` 0→1 with `ease: linear`.

## molecule:mrna

Transcript with exons and introns: cap, tail, splicing, alternative splicing.

| field | default | meaning |
|---|---|---|
| x, y | required | centre; it stays centred as it shortens |
| blocks | required | 5'→3' list of `{kind: exon/intron/utr, w, color}` |
| h | 46 | exon height |
| cap, tail | 0, 0 | 0-1, cap arrives, poly-A grows (adds about 5 h on the right) |
| tail_n | 8 | number of A's |
| splice | 0 | 0-1: to 0.55 introns loop out and exons meet; then lariats leave |
| keep | all 1 | one weight per exon; an exon below 0.5 leaves inside its introns' loop |
| side | down | `down` or `up`, where loops go |
| color, cap_color, tail_color | gold, purple, green |  |

```json
{"type": "component", "name": "molecule:mrna", "x": 900, "y": 480, "h": 60, "blocks": [{"kind": "utr", "w": 80}, {"kind": "exon", "w": 190}, {"kind": "intron", "w": 240}, {"kind": "exon", "w": 150}, {"kind": "intron", "w": 300}, {"kind": "exon", "w": 210}, {"kind": "utr", "w": 80}], "cap": 0, "tail": 0, "splice": 0}
```

Tweens: `cap` 0→1, `tail` 0→1, `splice` 0→1 (4 s or longer). Two isoforms: two copies with different `keep`, both tweening `splice`. At `splice` 1, `keep` [1,1,1]→[1,0,1] drops an exon.

## molecule:trna

Transfer RNA: anticodon at the bottom, amino acid on top.

| field | default | meaning |
|---|---|---|
| x, y | required | middle of the anticodon tips (the point that touches the mRNA) |
| h | required | height without the amino acid |
| shape | cloverleaf | `cloverleaf`, `solid` (silhouette, for small sizes), `L` (folded) |
| anticodon | UAC | three letters, left to right |
| amino | 1 | 0-1, the amino acid |
| letters | 1 | 0-1 |
| color, amino_color | gold, pink |  |

```json
{"type": "component", "name": "molecule:trna", "x": 960, "y": 900, "h": 640, "anticodon": "UAC", "amino": 0}
```

Tweens: charging: `amino` 0→1.

## molecule:ribosome

Ribosome reading an mRNA: tRNAs enter at A, move to P, leave from E; the chain grows out of the top.

| field | default | meaning |
|---|---|---|
| x, y | required | P site, on the mRNA backbone |
| w | required | width; 0.66 w above y (0.92 w with `assemble` or a long chain) and 0.26 w below |
| codons | required | list of triplets, start codon first |
| step | 0 | codons read, continuous. k→k+1: tRNA enters A (to .45), chain moves over (to .62), shift (to 1). Stops at 0.6 past the last sense codon if there is a stop codon |
| moves | mrna | `mrna` slides left, or `ribosome` travels right |
| mrna_w | 1.9 w | length of mRNA shown |
| assemble | 1 | 0-1, large subunit lands |
| release | 0 | 0-1, chain floats off |
| letters | 1 | 0-1 |
| amino_colors | pink, gold, purple, green, blue, red | one per codon, repeated |
| color, small_color, rna_color, trna_color | teal, teal, gold, gold |  |

```json
{"type": "component", "name": "molecule:ribosome", "x": 960, "y": 820, "w": 760, "codons": ["AUG", "GCU", "UAC", "GGA", "UAA"], "step": 0, "assemble": 0, "release": 0}
```

Helper: `ribosome_sites(spec)`: E, P, A, tunnel, large, small, codon (A-site codon, below the mRNA). With `moves: mrna` they stay put.

Tweens: `assemble` 0→1; `step` 0→3 (`ease: linear`, 2 s or longer per codon); stop: `step` 3→3.6 brings the release factor; `release` 0→1; `assemble` 1→0.

## molecule:chain

Amino acid beads that collapse into a globule, hydrophobic beads inside (a precomputed collapse).

| field | default | meaning |
|---|---|---|
| x, y | required | centre |
| r | 16 | bead radius; for 32 beads the open chain is about 36 r wide, 11 r tall, the globule about 13 r across |
| kinds | 32 beads | `H` hydrophobic, `P` polar, `C` charged. Other sequences fold too, but check that the core is clean |
| fold | 0 | 0-1 |
| colors | H gold, P pink, C purple | token per kind |
| thread | grey_light | backbone |
| skin, skin_color | 0, pink | 0-1, translucent surface; use with fold 1 |

```json
{"type": "component", "name": "molecule:chain", "x": 960, "y": 540, "r": 36, "fold": 0, "skin": 0}
```

Tweens: `fold` 0→1 over 3-6 s; denature with 1→0; `skin` 0→1 after folding.

## molecule:alpha_helix

Alpha helix ribbon.

| field | default | meaning |
|---|---|---|
| x, y, w | required | centre, length |
| r | 0.16 w | radius |
| turns | 4 |  |
| angle | 0 | degrees, 90 is upright |
| coil | 1 | 0-1, straight thread to coil |
| phase | 0 | turns about the axis |
| band | 0.62 r | ribbon width |
| color | pink |  |

```json
{"type": "component", "name": "molecule:alpha_helix", "x": 960, "y": 540, "w": 900, "coil": 0}
```

Tweens: `coil` 0→1.

## molecule:beta_sheet

Antiparallel beta sheet of flat arrows.

| field | default | meaning |
|---|---|---|
| x, y, w | required | centre, strand length |
| h | 0.62 w | height |
| strands | 4 | number of arrows |
| form | 1 | 0-1, loose thread to arrows |
| bonds | 1 | 0-1, hydrogen bonds |
| angle | 0 | degrees |
| color | pink |  |

```json
{"type": "component", "name": "molecule:beta_sheet", "x": 960, "y": 540, "w": 800, "h": 560, "form": 0}
```

Tweens: `form` 0→1.

## molecule:complex

Quaternary structure: folded subunits that fit together.

| field | default | meaning |
|---|---|---|
| x, y, w | required | centre, assembled width |
| subunits | 4 | 2 to 6 |
| colors | pink, purple | repeated around the ring |
| assemble | 1 | 0-1, apart (about 1.7 w) to fitted |
| ribbon | 1 | 0-1, folded chain inside each subunit |
| core, core_color | 0, red | 0-1, bound group such as heme |

```json
{"type": "component", "name": "molecule:complex", "x": 960, "y": 540, "w": 520, "assemble": 0}
```

Tweens: `assemble` 0→1.

## molecule:nucleosomes

DNA wound on histone beads, packed fibre to open string.

| field | default | meaning |
|---|---|---|
| x, y | required | centre |
| w | required | full width; the DNA always spans it |
| n | 6 | number of beads |
| r | min(0.3 w/n, 0.09 w) | bead radius |
| open | 1 | 0-1 |
| tails | 1 | 0-1, histone tails |
| acetyl, methyl | 0, 0 | 0-1, flags on the tails (green, red) |
| dna_methyl | 0 | 0-1, methyl pins on the linker DNA |
| acetyl_color, methyl_color, color, dna_color | green, red, pink, blue |  |

```json
{"type": "component", "name": "molecule:nucleosomes", "x": 960, "y": 540, "w": 1600, "n": 7, "open": 0, "acetyl": 0, "methyl": 1}
```

Helper: `nucleosomes_sites(spec)`: beads, linkers (lists).

Tweens: activate: `methyl` 1→0, `acetyl` 0→1, then `open` 0→1. Silence: the reverse.

## molecule:chromosome

Condensed chromosome: X of two sisters, or a single chromatid.

| field | default | meaning |
|---|---|---|
| x, y | required | centromere |
| h | required | height |
| kind | double | `double` or `single` |
| parent | maternal | `maternal` red, `paternal` blue; `color` overrides |
| centromere | 0.42 | share of the height above it |
| bands, seed | 1, 1 | band strength 0-1 and pattern; same seed for homologues |
| marks | [] | gene bands `[[share from the top, token], ...]` |
| split | 0 | 0-1, sisters separate |
| apart | 0.42 h | distance each travels |
| cross, cross_color | 0, blue | 0-1, swapped tip on the right sister (crossing over) |
| thick | 0.15 h | arm width |
| angle | 0 | degrees |

```json
{"type": "component", "name": "molecule:chromosome", "x": 960, "y": 500, "h": 600, "parent": "maternal", "marks": [[0.7, "yellow"]], "split": 0}
```

Tweens: `split` 0→1; recombination: `cross` 0→1 on both homologues with opposite colours.

## molecule:loop_dna

Enhancer, promoter and gene on DNA that bends so the first two meet.

| field | default | meaning |
|---|---|---|
| x, y | required | centre of the straight DNA |
| w | required | width; the loop rises about 0.17 w above y |
| r | 0.013 w | DNA radius |
| loop | 0 | 0-1 |
| activator, polymerase | 0, 0 | 0-1, protein lands under the enhancer / promoter and rides along |
| glow | 0 | 0-1, light around both proteins |
| rna | 0 | 0-1, RNA leaves the gene |
| colors | enhancer green, promoter gold, gene purple | tokens |
| color, activator_color, polymerase_color | blue, pink, teal |  |

```json
{"type": "component", "name": "molecule:loop_dna", "x": 960, "y": 640, "w": 1650, "loop": 0, "activator": 0, "polymerase": 0, "glow": 0, "rna": 0}
```

Helper: `loop_dna_sites(spec)`: enhancer, promoter, gene, top, for the given `loop`.

Tweens: `activator` 0→1, `loop` 0→1, `polymerase` 0→1, `glow` 0→1, `rna` 0→1.

## molecule:cas9

Cas9 with guide RNA on DNA: R-loop, then a cut through both strands 3 bases from the PAM.

| field | default | meaning |
|---|---|---|
| x, y | required | centre of the DNA |
| w | required | length of DNA |
| r | 0.04 w | helix radius |
| bind | 1 | 0-1: to 0.45 Cas9 lands, then the DNA opens. At 0 it floats, reaching 0.43 w above y |
| cut | 0 | 0-1: to 0.25 nicks, then the halves move 0.085 w apart each and Cas9 lifts off |
| sequence | filler | top strand; the guide copies it |
| color, guide_color, pam_color, dna_color | teal, gold, yellow, blue |  |

```json
{"type": "component", "name": "molecule:cas9", "x": 960, "y": 760, "w": 1450, "bind": 0, "cut": 0}
```

Helper: `cas9_sites(spec)`: protein, guide, pam, cut.

Tweens: `bind` 0→1, then `cut` 0→1. Keep w at 1600 or less so the halves stay in frame.

## molecule:nanopore

Protein pore in a membrane reading a strand base by base; a motor unzips the DNA above.

| field | default | meaning |
|---|---|---|
| x, y | required | centre of the membrane |
| h | required | pore height; the drawing spans 1.2 h above to 0.8 h below y |
| w | 2.4 h | membrane shown |
| sequence | GATTACAGCT | bases read, in order |
| pass | 0 | 0-1, share of the sequence that has passed |
| letters | 1 | 0-1 |
| color, motor_color, dna_color | teal, pink, blue |  |

```json
{"type": "component", "name": "molecule:nanopore", "x": 560, "y": 620, "h": 440, "w": 900, "sequence": "GATTACAGCT", "pass": 0}
```

Helper: `nanopore_signal(spec, x0, x1, y0, y1)` returns points for `flow:trace`, one level per base.

Tweens: `pass` 0→1 with `ease: linear`, together with the trace's `progress` 0→1.

## molecule:proteasome

Barrel that unfolds a ubiquitin-tagged protein and releases short peptides.

| field | default | meaning |
|---|---|---|
| x, y | required | centre of the barrel |
| h | required | barrel height; the drawing spans about 1.05 h above to 1.0 h below y |
| eat | 0 | 0-1: to 0.25 the ubiquitins leave; the chain runs in from 0.12 and comes out in pieces |
| tags | 1 | 0-1, ubiquitins on the protein |
| color, ring_colors | teal, [purple, gold] | lids; outer and inner rings |
| chain_color, tag_color | pink, green |  |

```json
{"type": "component", "name": "molecule:proteasome", "x": 960, "y": 540, "h": 460, "eat": 0, "tags": 0}
```

Tweens: `tags` 0→1, then `eat` 0→1 over 5 s or longer.

## molecule:pea

Mendel's pea: a seed or an open pod.

| field | default | meaning |
|---|---|---|
| x, y | required | centre |
| r | required | seed radius |
| form | seed | `seed` or `pod` |
| color | yellow | `yellow` or `green` |
| wrinkle | 0 | 0-1 |
| peas | 5 yellow, smooth | for a pod: `[color, wrinkle]` per pea |
| pod_color, angle | green, 0 | pod only |
| seed | 1 | wrinkle pattern |

```json
{"type": "component", "name": "molecule:pea", "x": 960, "y": 540, "r": 90, "form": "pod", "peas": [["yellow", 0], ["green", 0], ["yellow", 1], ["green", 1]]}
```

Tweens: `wrinkle` 0→1 (rarely needed).

# story

## story:our_neuron
The series' recurring character: one motor neuron, its long axon, and the foot whose big toe it moves. Always
use it for "our neuron", so it looks the same in every episode.

| field | default | meaning |
|---|---|---|
| cx, cy, scale | 960, 540, 1 | centre and size; 1 fills the frame |
| spike, glow, input, input_tips, input_color, myelin, ais | 0 | as in `neuron:cell`; the spike is teal |
| toe | 0 | the big toe curls |
| foot | 1 | opacity of the foot |

`library_module("story").points(spec)` gives `soma`, `axon_start`, `terminal`, `toe` and dendrite `tips`.

# mind

The recurring cast of "Four Seconds". Canvas px, y down. A tween can only move a field written in the object, so write its start value.

## mind:garden

The scene of the four seconds: Dana on the left, the machine on the right, the rose between them.

Everything stands at fixed places, so every episode opens and closes on the same picture.
`t` runs Dana's four seconds: 0-1 she walks in and sees the rose, 1-2 she wants it (leans, her
hand lifts), 2-3 she reaches, 3-4 the thorn, "ow", hand pulled back. `t_machine` runs the same
for the machine, which does not walk. At rest (0) the machine looks toward us.

| field | meaning |
|---|---|
| t | 0-4, Dana's seconds, default 0. |
| t_machine | 0-4, the machine's seconds, default 0. |
| dana, machine, bush | 0-1, opacity of each (`bush` includes the rose), default 1. |
| glow | 0-1, brightness of the yellow glow, the mind; default 0. |
| glow_apart | 0-1, from inside her head to beside her body, default 0. |
| sway | -1 to 1, wind in the bush; a hand that is reaching follows the rose. Default 0. |
| tint | 0-1, the roses from grey to red, default 1. |
| open | 0-1, how open the rose is, default 0.75. |
| plastic | 0-1, the rose is plastic, default 0. |
| lamp | 0-1, the machine's lamp, default 1. |
| speech | 0-1, opacity of the "ow" marks, default 1. |
| cx, cy, scale | Centre and size, default 960, 540, 1 (the full frame). |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:garden", "t": 0, "t_machine": 0, "glow": 0, "glow_apart": 0, "sway": 0}
```

Tweens: Four seconds: `t` 0→4, `ease: linear`, `seconds` 6 or more; or one tween per phrase: →1 sees, →2 wants, →3 touches the thorn, →4 hurt. Then the machine: `t_machine` 0→4. Closing picture: both at 0. End of ep01: `t` 2.5, `machine` 0 or 1, tween `glow` 0→1 and `glow_apart` 0→1. Ep03: `t` and `t_machine` 4, tween `bush` 1→0. Ep10/11: `t` 2.95, tween `sway` -0.8→0.8; her hand follows. Four small frames: `scale` 0.24, `cx`, `cy`.

## mind:dana

Dana, the woman of the series: a bun, a plain dress, one calm outline.

She faces the rose in side view and can turn her head toward us. For a close-up of the head and
shoulders set `view` to `bust`.

| field | meaning |
|---|---|
| x, y | The ground under her feet (px); in a `bust`, the centre of her head. |
| h | Her height (px), default 640; in a `bust`, chin to crown. |
| view | `full` (default) or `bust` (cut below the chest; the arm shows only while it acts). |
| facing | `right` (default) or `left`. |
| walk | Step phase in cycles, default 0; she covers 0.307 `h` per cycle. |
| stride | 0-1, standing to full steps, default 0. |
| turn | 0-1, head from side view to three-quarter toward us, default 0. |
| nod | Head tilt in degrees, down positive, default 0. |
| gaze | `[across, down]`, each -1 to 1, default `[0, 0]`. |
| lean | Body lean in degrees, forward positive, default 0. |
| target | `[x, y]` the fingertip goes to (px). |
| reach | 0-1, arm from hanging to the target, default 0. |
| withdraw | 0-1, arm pulled back to the chest, finger up, default 0. |
| prick | 0-1, red flash at the fingertip, default 0. |
| wince | 0-1, calm to wincing, default 0. |
| history | 0-1, a trail of her earlier selves behind her, default 0. |
| history_length | Length of the trail in heights, default 0.9. |
| color | Palette token of the outline; the fills are dark tints of it. Default `grey_light`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:dana", "x": 500, "y": 980, "h": 800, "walk": 0, "stride": 0, "turn": 1, "reach": 0, "withdraw": 0, "prick": 0, "wince": 0, "target": [780, 500]}
```

Tweens: Walk: tween `x` and `walk` together with `ease: linear`; feet stay planted when `walk` grows by dx / (0.307 h); then `stride` 1→0. Notice something: `turn` 1→0, `nod` 0→8. Hurt: `reach` 0→1, then `prick` and `wince` 0→1 in 0.3 s, then `withdraw` 0→1. Swampman: two Danas with the same fields, tween `history` 0→1 on one. Close-up: `"view": "bust", "x": 960, "y": 480, "h": 520`. The arm is about 0.43 h long; a target farther off is pointed at, not touched.

## mind:machine

The machine: a post on a heavy foot, a jointed arm, a sensor housing that turns, one teal lamp.

It is as tall as Dana and its shoulder, reach and fingertip are hers, so the same `target`,
`reach` and `withdraw` give the same gesture. It has no face and never shows a feeling.

| field | meaning |
|---|---|
| x, y | The ground under it (px). |
| h | Its height (px), default 640. |
| facing | `right` (default) or `left`. |
| turn | 0-1, sensor from straight ahead to toward us, default 0. |
| nod | Sensor tilt in degrees, down positive, default 0. |
| lean | Tilt of the upper body in degrees, default 0. |
| target, reach, withdraw | The arm, as in `dana`. |
| prick | 0-1, a pale contact flash at the fingertip, default 0. |
| prick_color | Its palette token, default `white`. |
| lamp | 0-1, brightness of the lamp, default 1 (0 is switched off). |
| color, lamp_color | Palette tokens, default `grey_light` and `teal`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:machine", "x": 1420, "y": 980, "h": 800, "facing": "left", "turn": 1, "reach": 0, "withdraw": 0, "prick": 0, "lamp": 1, "target": [1140, 500]}
```

Tweens: Same as Dana, without `walk`, `wince` and `history`. Turn to something: `turn` 1→0. Switch off: `lamp` 1→0, `nod` 0→12.

## mind:rose

One rose: layered petals, a stem with leaves, and thorns you can see.

| field | meaning |
|---|---|
| x, y | Centre of the bloom when it is not swaying (px). |
| r | Radius of the open bloom (px), default 90. |
| open | 0-1, bud to full bloom, default 0.7. |
| view | 0-1, seen from the side to looking down into it, default 0.25. |
| spin | Turn about the stem in degrees, default 0. |
| nod | Lean of the bloom in degrees, right positive, default 0. |
| tint | 0-1, grey to red, default 1. |
| color | Palette token of the full tint, default `red`. |
| sway | -1 to 1, bends the stem to the side, default 0; the root stays put. |
| stem | Stem length (px), default 5 `r`; 0 for the bloom alone. |
| bend | How far aside the root stands, as a share of `stem`, default 0.12. |
| leaves | Number of leaves, 0 to 4, default 2. |
| thorn | 0-1, size of the thorns, default 1. |
| thorn_side | `left` (default), `right` or `both` for the main thorn. |
| thorn_at | Its place, as a share of the stem from the bloom, default 0.17. |
| cover | 0-1, a big leaf slides in front of the bloom, default 0. |
| plastic | 0-1, mould seams, a hard shine and a price tag, default 0. |
| seed | Which rose this is, default 1. |
| detail | Layers of petals, 2 to 4; default 4, or 3 when `r` is under 40. |
| leaf_color, thorn_color | Palette tokens, default a grey green and `grey_light`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:rose", "x": 960, "y": 360, "r": 180, "stem": 620, "open": 0.7, "view": 0.25, "tint": 1, "sway": 0, "plastic": 0}
```

Tweens: Bloom: `open` 0→1. Turn to look inside: `view` 0.1→0.9. Seen red: `tint` 0→1. It is plastic: `spin` 0→40 with `plastic` 0→1. Ten roses: ten seeds with different `open`, `view`, `nod` (80 is sideways) and one with `cover` 1. Do not tween `seed`, `leaves` or `detail`.

## mind:bush

A rose bush: a mound of leaves with a few smaller roses in it.

| field | meaning |
|---|---|
| x, y | The ground under its middle (px). |
| w | Width (px), default 420. |
| h | Height (px), default 0.8 `w`. |
| roses | How many roses it bears, 0 to 6, default 4. |
| rose_r | Their radius (px), default 0.075 `w`. |
| tint, color | The roses' colour, as in `rose`. |
| sway | -1 to 1, the top moves to the side, default 0. |
| seed | Default 3. |
| leaf_color | Palette token, default a grey green. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:bush", "x": 960, "y": 980, "w": 700, "roses": 4, "sway": 0}
```

Tweens: Wind: `sway` 0→0.7 `there_and_back`.

## mind:head

Dana's head, large and in side view, with a window that opens on what is inside.

| field | meaning |
|---|---|
| x, y | Centre of the head (px). |
| h | Chin to crown (px), default 620; hair and bun reach 0.2 `h` higher, the neck 0.25 `h` lower. |
| facing | `right` (default) or `left`. |
| open | 0-1, the window opens, default 0 (a closed head). |
| light | 0-1, light comes out of the window, default 0. |
| light_color | Default `white`. |
| empty | 0-1, the brain fades until nothing is inside, default 0. |
| patches | Activity, a list of `[u, v, r, level]`: place as shares of the brain's width and height (0, 0 is upper back; 1, 1 lower front), radius as a share of its width, brightness 0-1. Default none. |
| patch_color | One palette token for all patches, or a list, one per patch; default `blue` (shown bright). |
| cell | `[u, v]`, one cell picked out; default none. |
| cell_level | 0-1, how strongly it fires, default 1. |
| cell_r | Its radius as a share of the brain's width, default 0.035. |
| cell_color | Default `blue`. |
| rooms | 0-1, empty rooms instead of a brain, default 0. |
| room_count | 2 to 8, default 6. |
| search | 0 to `room_count`, the light goes from room to room and stays in the last; default 0. |
| gaze, wince | The face, as in `dana`. |
| color, brain_color | Default `grey_light` and `blue`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:head", "x": 960, "y": 560, "h": 700, "open": 0, "light": 0, "empty": 0, "patches": [[0.45, 0.3, 0.13, 0]], "patch_color": "blue"}
```

Tweens: Open: `open` 0→1, with `light` 0→1. A patch fires: tween the whole list, `patches` [[0.45, 0.3, 0.13, 0]]→[[0.45, 0.3, 0.13, 1]] (same length). Search: `open` 1, `rooms` 1, `search` 0→6 `ease: linear`; the last room stays lit and empty. One cell: `cell` [0.3, 0.4], tween `cell_level` 0→1.

## mind:octopus

An octopus with eight curling arms and its nervous system, which lies mostly in the arms.

| field | meaning |
|---|---|
| x, y | The point between its eyes (px). |
| h | Its height (px), default 640; it is about 1.3 `h` wide. |
| facing | `right` (default; the arm that reaches is on the right) or `left`. |
| curl | 0-1, how tightly the arm tips curl, default 0.6. |
| wave | Phase of a slow drift of the arms, whole numbers look the same; default 0. |
| target | `[x, y]` the reaching arm's tip goes to (px). |
| reach | 0-1, that arm stretches to the target, default 0. |
| withdraw | 0-1, it curls up and away, default 0. |
| prick | 0-1, red flash at that arm's tip, default 0. |
| nerves | 0-1, the nervous system shows through the skin, default 0. |
| active | 0-1, activity runs from that arm's tip to the brain (0.45) and out into every arm; default 0. |
| color, nerve_color | Default `grey_light` and `blue`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:octopus", "x": 960, "y": 600, "h": 800, "nerves": 0, "active": 0, "reach": 0, "withdraw": 0, "prick": 0, "target": [1500, 480]}
```

Tweens: Touch: `reach` 0→1, `prick` 0→1, then `withdraw` 0→1 with `prick` 1→0. Look inside: `nerves` 0→1, then `active` 0→1 `ease: linear`. The reaching arm covers about 0.8 h from the eyes.

## mind:speech

A small "ow" in a bubble whose pointer aims at the speaker; the same for Dana and the machine.

| field | meaning |
|---|---|
| x, y | Centre of the bubble (px). |
| to | `[x, y]` the pointer aims at (px); default below left. |
| size | Text size (px), default 44. |
| say | 0-1, the bubble grows out of its pointer, default 1. |
| text | Default `ow`. |
| color | Palette token of the outline and the word, default `white`. |
| opacity | 0-1, default 1. |

```json
{"type": "component", "name": "mind:speech", "x": 520, "y": 200, "to": [650, 280], "size": 60, "say": 0}
```

Tweens: `say` 0→1 in 0.4 s.

## mind:glow

A soft light without an edge: the mind as a separate thing, when a view says it is one.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| r | Radius (px), default 90. |
| level | 0-1, brightness, default 1. |
| color | Palette token, default `yellow`. |

```json
{"type": "component", "name": "mind:glow", "x": 700, "y": 250, "r": 110, "level": 0}
```

Tweens: `level` 0→1; move it with `x`, `y`.

## Places to attach things to

`library_module("mind").points(spec, kit)` with the object's own entry (its `name` included) and `kit = Kit(load_style("3b1b"))`:

`dana`: head, eye, mouth, crown, chest, shoulder, elbow, hand, fingertip, feet.
`machine`: head, lamp, shoulder, elbow, hand, fingertip, feet.
`rose`: center, thorn, thorns (list), root. `bush`: roses (list), top, root.
`head`: center, brain, eye, crown, patches (list), cell. `octopus`: head, brain, tip, tips (list).
`garden`: `dana`, `machine`, `rose`, `glow`: one dict of the above for each.

# devices: the things the arguments are made of

`library/devices.py`. Pixels, y down, palette tokens.

- Write out every field you will tween with its start value (`tween` needs one). 0-1 fields are clipped. Lists tween element by element.
- Phases (`phase`, `flow`, `roll`, `walk`, `forward`, `backward`) want `ease: linear`.
- Except for `mill` (`scale`) and tweens of positions or sizes, the object's box stays the same during a tween: it includes the room the motion needs.
- `library_module("devices").points(spec)` takes the layout entry (with `name`) and returns canvas points for labels and arrows, at the entry's current field values.
- Colours: physical blue and grey, computation teal, replies green, what a gauge says gold, a network's error pink (red belongs to the rose and to pain).


## devices:tape

A Turing machine: a paper strip in squares, and a head that slides over it, reads and writes.

| field | meaning |
|---|---|
| y | Centre line of the strip (px). |
| symbols | What the squares hold from square 0 on, a string or list; ``_`` or a space is a blank square. |
| x0, x1 | Ends of the strip (px), default 160 and 1760. Beyond the frame (-100, 2020) it runs off the picture; tween ``x1`` to unroll it. |
| cell | Size of a square (px), default 110. |
| origin | Canvas x of square 0, default such that the symbols are centred. |
| scroll | Squares the strip has slid to the left, continuous, default 0. |
| head | Square under the head, continuous, default 0. |
| show_head | 0-1, default 1. |
| writes | ``[square, symbol]`` pairs in the order they are written, default none. |
| written | How many of them are done, continuous, default 0; during each one the pencil dips. |
| states | Names of the state lamps on the head, default none. |
| lit | One 0-1 level per lamp, default the first lamp on. |
| fade | 0-1, the ends of the strip fade out, default 0. |
| color | The strip and its symbols, default ``teal``. |
| head_color | Default ``grey_light``. |

```json
{"type": "component", "name": "devices:tape", "y": 600, "symbols": "1011", "x0": -100, "x1": 2020, "head": 3, "writes": [[3, "0"], [2, "0"], [1, "1"]], "written": 0, "states": ["A", "B"], "lit": [1, 0]}
```
Points: ``cells`` (centres of the written cells), ``head``, ``lamps``, ``left``, ``right``.

Tween: Write one symbol: `written` 0→1 (about 0.8 s), then move: `head` 3→2. Step by step, never both in one tween, or the pencil writes between squares. Change state: `lit` [1,0]→[0,1]. Unroll: `x1` 200→2020. Universal/endless tape: `scroll` with `ease: linear`.

## devices:state_graph

States as circles and transitions as arrows, with a token that walks along them; also a web of mental states.

| field | meaning |
|---|---|
| nodes | ``[x, y]`` centres (px); tween the whole list to rearrange the web. |
| edges | ``[from, to]`` or ``[from, to, bend]`` with node indices. ``bend`` bows the arrow to its left, as a share of its length (0.15 is gentle); for a loop ``[i, i, degrees]`` it turns the loop clockwise from straight up. |
| r | Radius, one number or one per node, default 60. |
| labels | Short text per node, default none. |
| colors | Token per node, default ``color`` for all. |
| color | Default ``teal`` (use ``yellow`` for mental states). |
| path | Node indices the token visits, default none. |
| travel | Steps taken along ``path``, continuous, default 0; the node it stands on lights up. |
| lit | One 0-1 level per node, added to the token's light, default none. |
| accept | Indices drawn with a double ring, default none. |
| grow | 0-1, nodes and then their arrows appear in order, default 1. |
| arrows | false draws plain links, default true. |
| stroke | Line width (px), default 5. |

```json
{"type": "component", "name": "devices:state_graph", "nodes": [[500, 540], [960, 300], [1420, 540]], "edges": [[0, 1, 0.12], [1, 1, 0], [1, 2, 0.12], [2, 0, 0.2]], "r": 80, "labels": ["A", "B", "C"], "path": [0, 1, 1, 2], "travel": 0}
```
Points: ``nodes`` (centres), ``edges`` (midpoints) and ``token``.

Tween: `travel` 0→1→2, one whole number per step. Build up: `grow` 0→1. Web to machine table: tween `nodes` (same count) and `r`; change `color` with `recolor` or a second object. Every pair in `path` needs an edge.

## devices:network

A layered neural network: brightness is activation, line strength is weight. It really computes its activations.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w, h | Size (px), default 1200 by 700. |
| layers | Nodes per layer, default ``[4, 6, 6, 3]``. |
| r | Node radius (px), default fitted. |
| input | Input activations 0-1, default seeded. |
| activations | One list per layer, instead of the computed ones. |
| weights, weights2 | Matrices ``[from][to]`` in -1 to 1 per gap, before and after learning; default seeded. |
| learn | 0-1, the weights move from the first set to the second and the activations follow, default 0. |
| forward | 0-1, a pulse runs from the input to the output and lights the nodes; default 1 (all lit). |
| backward | 0-1, an error runs from the output back; nothing shows at 0 and 1, default 0. |
| numbers | 0-1, the activations as numbers in the nodes, default 0. |
| lines | 0-1, opacity of the connections, default 1. |
| seed | Default 1. |
| color | Nodes and positive weights, default ``teal``. |
| negative_color | Negative weights, default ``grey``. |
| error_color | Default ``pink``. |

```json
{"type": "component", "name": "devices:network", "x": 960, "y": 540, "layers": [4, 6, 6, 3], "forward": 0, "backward": 0, "learn": 0}
```
Points: ``layers``: the node centres, layer by layer.

Tween: One learning step: `forward` 0→1 (2 s, linear), `backward` 0→1 (2 s, linear), then `learn` 0→0.3; for the next step set `forward` and `backward` back to 0 with a `change`. Bare numbers: `numbers` 0→1 and `lines` 1→0.2.

## devices:logic_box

A plain closed box with two wires in and one out. Each wire carries a level, shown by its light and by a small meter.

| field | meaning |
|---|---|
| x, y | Centre of the box (px). |
| w | Width from wire end to wire end (px), default 1000; the drawing is 0.44 w tall. |
| in1, in2 | Levels 0-1 of the upper and lower input, default 0. |
| out | Level 0-1 of the output, default worked out by ``kind``. |
| kind | ``and`` (default), ``or`` or ``three`` (low, medium, high: the mean of the inputs). |
| meters | 0-1, the level meters on the wires, default 1. |
| cut | 0-1, height of a dashed cut line on every meter, default none. |
| color | The levels, default ``teal``. |
| box_color | Default ``grey_light``. |

```json
{"type": "component", "name": "devices:logic_box", "x": 960, "y": 540, "w": 1000, "in1": 0, "in2": 0, "kind": "and"}
```
Points: ``in1``, ``in2``, ``out`` (wire ends), ``box``.

Tween: `in1` 0→1: the output follows by itself. Three-level device: `kind: three`; show the two readings with `cut` 0.75 (AND) →0.25 (OR). Keep `kind` fixed: the box never changes, only the table's words do.

## devices:logic_table

The behaviour of a ``logic_box`` as a small table, whose entries can be renamed in place.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 520. |
| row_h | Row height (px), default 0.15 w. |
| rows | Lists of short texts, the output last, e.g. ``[["LOW", "LOW", "LOW"], ...]``. |
| rows2 | The same table in other words; ``relabel`` turns the first into the second. |
| relabel | 0-1, default 0. |
| head | Column titles, default ``["in", "in", "out"]``. |
| row | Index of the lit row, continuous, default none. |
| shown | Rows shown so far, continuous, default all. |
| color | The output column, default ``teal``. |

```json
{"type": "component", "name": "devices:logic_table", "x": 1450, "y": 540, "rows": [["LOW", "LOW", "LOW"], ["LOW", "HIGH", "LOW"], ["HIGH", "LOW", "LOW"], ["HIGH", "HIGH", "HIGH"]], "rows2": [["1", "1", "1"], ["1", "0", "1"], ["0", "1", "1"], ["0", "0", "0"]], "relabel": 0, "row": 0}
```
Points: ``rows``: centres of the body rows, and ``columns``: centres of the head cells.

Tween: AND becomes OR: `relabel` 0→1. Walk through: `row` 0→3 in whole steps. For the numbers of AND use rows 0/1 and rows2 1/0.

## devices:governor

Watt's centrifugal governor: a spindle with two swinging balls, a collar, a lever, and the throttle valve in the steam pipe. The linkage is a true mechanism: as the balls rise the collar rises, the lever tips and the valve closes.

| field | meaning |
|---|---|
| x, y | Centre of the spindle (px). |
| h | Height (px), default 900; the drawing reaches 0.38 h to the left and 0.74 h to the right. |
| lift | 0-1, how far the balls have swung out and up, default 0.3. |
| phase | Turns of the spindle, default 0; tween it with ``ease: linear``. |
| valve | 0-1, how open the throttle is, default ``1 - lift``. Give it only to break the coupling. |
| steam | Flow of the steam, default ``phase``; behind the valve it thins out as the valve closes. |
| belt_to | ``[x, y, r]`` (px) of a pulley on the engine that drives the governor by a belt, default none. |
| pipe_to | ``[x, y]`` (px) where the steam pipe ends, below the drawing, default a short stub. |
| color | Balls and linkage, default ``blue``. |
| metal | Spindle, pipe and frame, default ``grey_light``. |
| steam_color | Default ``white``. |

```json
{"type": "component", "name": "devices:governor", "x": 800, "y": 540, "h": 900, "lift": 0.3, "phase": 0}
```
Points: ``balls`` (left, right at phase 0), ``collar``, ``valve``, ``pulley``, ``steam_in``, ``steam_out``, ``top``.

Tween: Spin: `phase` 0→6, `ease: linear`. Speed up: `phase` and `lift` 0.2→0.8 in the same tween; collar, lever, valve and steam follow.

## devices:flywheel_engine

A steam engine: a piston drives a crank and a heavy flywheel.

| field | meaning |
|---|---|
| x, y | Height of the shaft, middle of the drawing (px). |
| w | Width (px), default 1000; the drawing is 0.62 w tall. |
| phase | Turns of the wheel, default 0; tween it with ``ease: linear``. |
| load | 0-1, a brake block is pressed on the rim, default 0. |
| color | Wheel and moving parts, default ``blue``. |
| metal | Frame and cylinder, default ``grey_light``. |

```json
{"type": "component", "name": "devices:flywheel_engine", "x": 960, "y": 540, "w": 1300, "phase": 0, "load": 0}
```
Points: ``hub``, ``pulley`` (``[x, y, r]``, for ``belt_to``), ``steam_in`` (for ``pipe_to``), ``piston``, ``rim``.

Tween: `phase` 0→3 linear. Load jumps: `load` 0→1. To couple it by hand: `belt_to` = `points(engine)['pulley']`, `pipe_to` = `points(engine)['steam_in']`; or use `governed_engine`.

## devices:governed_engine

The governor coupled to its engine: wheel, belt, balls, lever, valve and steam pipe in one closed loop.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 1300; the drawing is 0.77 w tall. |
| phase | Turns of the flywheel, default 0; the governor turns 1.5 times as fast. |
| lift | 0-1, how far the balls are out, default 0.3; the valve follows. |
| valve | 0-1, only to break the coupling, default ``1 - lift``. |
| load | 0-1, a brake on the wheel, default none. |
| color, metal | As in ``governor``. |

```json
{"type": "component", "name": "devices:governed_engine", "x": 960, "y": 540, "w": 1300, "phase": 0, "lift": 0.4, "load": 0}
```
Points: The points of the ``governor`` and the ``flywheel_engine`` together.

Tween: The load jumps: `load` 0→1 with little `phase`; then `lift` 0.4→0.15 (the valve opens); then `phase` faster and `lift`→0.4. Always `ease: linear` for `phase`; keep turns per second equal between neighbouring tweens.

## devices:mill

Leibniz's mill: a machine cut open, all wheels, levers and pistons, that grows from the size of a head to a building.

| field | meaning |
|---|---|
| x, y | Middle of the floor (px). |
| w | Full width (px), default 1560; the drawing is 0.57 w tall. |
| w0 | Width at ``scale`` 0, default 150. |
| scale | 0-1, from head size to building size, default 1. |
| phase | Turns of the great wheel, default 0; 1 is a full cycle and looks like 0. |
| case | 0-1, the walls and the doorway, default 1. |
| color | The works, default ``blue``. |
| case_color | Default ``grey_light``. |

```json
{"type": "component", "name": "devices:mill", "x": 960, "y": 980, "w": 1560, "scale": 0, "phase": 0}
```
Points: ``door`` (foot of the doorway), ``inside`` (floor, middle), ``wheel`` (hub), ``top``.

Tween: Grow: `scale` 0→1 (3-5 s) with `phase` 0→1. Someone walks in at `points(spec)['door']`, foot on the floor line. At `scale` 0 it is 150 px wide; raise `w0` for a bigger start.

## devices:mary_room

Mary's black, white and grey room: desk, monitor, books, and a door that opens on a world in colour.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 1500; the drawing is 0.56 w tall. |
| open | 0-1, the door swings outwards and light falls in, default 0. |
| screen | 0-1, brightness of the monitor, default 1. |
| sky, hill, sun | Colours outside, default ``blue``, ``green``, ``yellow``. |
| flower | The colour of the flowers outside, default ``red``. |

```json
{"type": "component", "name": "devices:mary_room", "x": 960, "y": 540, "w": 1500, "open": 0}
```
Points: ``stand`` (floor, middle), ``door`` (foot of the doorway), ``outside`` (in the doorway), ``monitor``, ``desk``, ``lamp``.

Tween: `open` 0→1 in 2-3 s. Mary stands at `points(spec)['stand']`; walk her to `door`. `screen` 1→0 turns the monitor off. All colour comes from outside; keep Mary grey while the door is shut.

## devices:answer_tree

Blockhead's tree: everything the examiner might say, and under each line the one reply stored for it. Grey cards are the examiner's lines, green cards the stored replies.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w, h | Size (px), default 1700 by 900. |
| branches | How many lines the examiner might say at each level, default ``[3, 3, 3]``; at most about 60 in all. |
| grow | Levels grown so far, continuous, default all. |
| path | Which branch is taken at each level (0 is the left one), default none. |
| walk | Levels of ``path`` lit so far, continuous, default all. |
| rest | 0-1, opacity of everything off the path, default 1. |
| stubs | 0-1, short lines below the last level that say it goes on, default 1. |
| color | Replies and the lit path, default ``green``. |
| line_color | The examiner's lines, default ``grey_light``. |

```json
{"type": "component", "name": "devices:answer_tree", "x": 960, "y": 540, "grow": 0, "path": [1, 0, 2], "walk": 0, "rest": 1}
```
Points: ``root``, and ``lines`` and ``replies``: the centres, level by level.

Tween: `grow` 0→1→2→3 level by level; then `walk` 0→3 with `rest` 1→0.35.

## devices:drawers

A huge wall of drawers, one of which slides out and gives up a card.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w, h | Size (px), default 1920 by 1080, a full frame. |
| cols, rows | Default 16 and 11. |
| pick | ``[column, row]`` of the drawer that opens, default the middle one. |
| open | 0-1, it slides towards us, default 0. |
| card | 0-1, a card rises out of it (needs ``open``), default 0. |
| ladder | Position 0-1 of the ladder along the wall, default none. |
| dark | 0-1, the wall sinks into shadow towards its edges, default 0.7. |
| color | The wall, default ``grey_light``. |
| card_color | Default ``green``. |

```json
{"type": "component", "name": "devices:drawers", "x": 960, "y": 540, "pick": [9, 5], "open": 0, "card": 0, "ladder": 0.7}
```
Points: ``pick`` (centre of the chosen drawer) and ``card`` (where its card ends up).

Tween: `ladder` 0.1→0.6 to roll it; `open` 0→1, then `card` 0→1. Zoom by tweening `w`, `h` or with fewer `cols`, `rows`.

## devices:frog

A sitting frog that shoots out its tongue at a small dark dot.

| field | meaning |
|---|---|
| x, y | Centre of the frog (px). |
| w | Its length (px), default 700; it is 0.65 w tall. The dot and the tongue reach outside it. |
| dot | ``[x, y]`` of the dot (px), default up and to the right of the mouth; tween it to let it move. The eye follows it. |
| dot_r | Radius (px), default 0.016 w. |
| show_dot | 0-1, default 1. |
| fly | 0-1, wings and legs turn the dot into a fly, default 0. |
| strike | 0-1: the tongue hits the dot at 0.45, brings it back, and the mouth is shut again at 1; default 0. |
| color | Default ``green``. |
| tongue_color | Default ``pink``. |

```json
{"type": "component", "name": "devices:frog", "x": 700, "y": 640, "w": 700, "dot": [1500, 300], "strike": 0}
```
Points: ``mouth``, ``eye``, ``feet`` (ground under the frog) and ``dot``.

Tween: Move `dot` first (the eye follows), then `strike` 0→1 in 0.5-0.8 s, `ease: linear`. Fly or pellet: `fly` 1 or 0. Dot and strike in separate tweens.

## devices:gauge

A fuel gauge whose needle can stick, so that it says something false.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 600; it is 0.64 w tall. |
| level | 0-1, the fuel in the tank, default 0.7. |
| stuck | 0-1, how far the needle has gone from ``level`` to ``stuck_at``, default 0. At 1 it ignores the level. |
| stuck_at | The reading it sticks at, default 0. |
| letters | 0-1, E, F and the little pump, default 1. |
| needle_color | Default ``gold``, what the gauge says. |
| color | Default ``grey_light``. |

```json
{"type": "component", "name": "devices:gauge", "x": 500, "y": 540, "w": 600, "level": 0.9, "stuck": 0, "stuck_at": 0.9}
```
Points: ``hub``, ``needle`` (tip), ``empty``, ``full``.

Tween: True reading: `level` 0.9→0.1 on gauge and `tank` together. Stuck: set `stuck` 1, `stuck_at` 0.9 and tween `level` →0.1: only the tank changes. Unstick: `stuck` 1→0.

## devices:tank

The fuel tank behind the gauge, cut open: the level really is what it is, and a float rides on it.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 600; it is 0.55 w tall. |
| level | 0-1, default 0.7. |
| color | Tank, default ``grey_light``. |
| fuel_color | Default ``blue``. |

```json
{"type": "component", "name": "devices:tank", "x": 1350, "y": 540, "w": 600, "level": 0.9}
```
Points: ``surface``, ``float`` and ``pipe`` (top, where a wire to the gauge starts).

Tween: Tween with the gauge's `level`.

## devices:barometer

A wall barometer, a natural sign of the storm: the needle falls with the pressure.

| field | meaning |
|---|---|
| x, y | Centre of the dial (px). |
| w | Width (px), default 520; the ring for hanging adds 0.1 w on top. |
| pressure | 0-1, storm to fair weather, default 0.7. |
| color | Case, default ``grey_light``. |
| needle_color | Default ``blue``. |

```json
{"type": "component", "name": "devices:barometer", "x": 960, "y": 540, "w": 520, "pressure": 0.8}
```
Points: ``hub``, ``needle`` (tip), ``storm`` and ``fair`` (ends of the scale).

Tween: `pressure` 0.8→0.1: the storm is coming.

## devices:footprints

A trail of footprints, a natural sign that somebody walked there.

| field | meaning |
|---|---|
| points | The way walked, two or more ``[x, y]`` (px). |
| count | Number of prints, default 9. |
| size | Length of a print (px), default 90. |
| walk | 0-1, the prints appear one after another, default 1. |
| kind | ``shoe`` (default), ``bare`` or ``dino``. |
| flat | Height of a print on screen as a share of its length, default 1 (seen from above); 0.45 lies on a floor. |
| color | Default ``grey_light``. |

```json
{"type": "component", "name": "devices:footprints", "points": [[200, 900], [700, 600], [1200, 650], [1750, 250]], "walk": 0}
```
Points: ``prints``: the centre of every print, in walking order.

Tween: `walk` 0→1, linear. Fake dinosaur feet: `kind: dino`, `size` 180.

## devices:cash_register

An old cash register: keys, a display that shows the sum, and a drawer that slides out.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 700; it is 0.86 w tall and the open drawer adds 0.13 w. |
| total | The number on the display; tween it to let it run. Default none. |
| decimals | Digits after the point, default 2. |
| display | A text instead of ``total``. |
| press | Row and column of a key and how deep it is down, ``[row, column, 0-1]``, default none; 4 rows of 6 keys. |
| open | 0-1, the drawer slides out, default 0. |
| color | Default ``grey_light``. |
| display_color | Default ``teal``. |

```json
{"type": "component", "name": "devices:cash_register", "x": 960, "y": 540, "w": 700, "total": 0, "open": 0, "press": [1, 2, 0]}
```
Points: ``display``, ``drawer`` (its front now), ``keys`` (middle of the keyboard).

Tween: `total` 0→12.5; key: `press` [1,2,0]→[1,2,1] `there_and_back`; `open` 0→1. For decimal against binary use `display` with a text and `change`.

## devices:mousetrap

A mousetrap: board, spring, bar, catch and a piece of cheese; the bar snaps over.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w | Width (px), default 700; it is 0.6 w tall. |
| snap | 0-1, 0 is set and 1 has gone off, default 0; tween it in about 0.3 s. |
| cheese | 0-1, default 1. |
| cheese_color | Default ``gold``. |
| color | The board, default ``grey``. |
| metal | Wire and spring, default ``grey_light``. |

```json
{"type": "component", "name": "devices:mousetrap", "x": 960, "y": 540, "w": 700, "snap": 0}
```
Points: ``cheese``, ``bar`` (middle of the moving bar), ``spring``.

Tween: `snap` 0→1 in 0.3 s, `ease: linear` (it already accelerates).

## devices:coins_and_cards

Money in four bodies: a coin, a banknote, a cheque and a bank card.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| kind | ``all`` (default, side by side), ``coin``, ``note``, ``cheque`` or ``card``. |
| w | Width (px), default 1500 for all, 360 for one. |
| spread | 0-1, all four from one pile to a row, default 1. |
| turn | The coin turns about its upright axis, in turns, default 0. |
| color | Coin and card, default ``blue``. |
| paper | Note and cheque, default ``grey_light``. |

```json
{"type": "component", "name": "devices:coins_and_cards", "x": 960, "y": 540, "spread": 0}
```
Points: Centres of the pieces drawn, by kind.

Tween: `spread` 0→1. One piece: `kind: coin`, `w: 300`; flip the coin with `turn` 0→1.

## devices:hourglass

An hourglass with running sand that can be turned over.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| h | Height (px), default 700; it is 0.58 h wide. |
| flow | 0-1, share of the sand that has run down, default 0.3; ``ease: linear``. |
| phase | Movement of the grains in the stream, default ``40 flow``. Tween it alone for an hourglass that never ends. |
| turn | 0-1, half a turn over; 1 with ``flow`` 1 is the same picture as 0 with ``flow`` 0. Default 0. |
| color | Frame, default ``grey_light``. |
| sand | Default ``teal``. |

```json
{"type": "component", "name": "devices:hourglass", "x": 960, "y": 540, "h": 700, "flow": 0, "turn": 0}
```
Points: ``neck``, ``top`` and ``bottom`` (the plates).

Tween: Run: `flow` 0→1 linear. Turn over: at `flow` 1, `turn` 0→1 (1 s), then `change` to `flow` 0, `turn` 0 (the same picture). Never-ending: tween `phase` only, at a fixed `flow`.

## devices:campus

A few college buildings: library, clock tower, lecture hall and laboratory. No building is the university.

| field | meaning |
|---|---|
| x, y | Middle of the ground line (px). |
| w | Width (px), default 1600; it is 0.36 w tall, nearly all of it above y. |
| lit | 0-1 per building (library, tower, hall, lab): its windows light up, default all 0. |
| shown | 0-1 per building, default all 1. |
| color | Stone, default ``grey_light``. |
| light | Lit windows, default ``white``. |

```json
{"type": "component", "name": "devices:campus", "x": 960, "y": 850, "w": 1600, "lit": [0, 0, 0, 0]}
```
Points: ``library``, ``tower``, ``hall``, ``lab``: a place just above each roof; ``gate``: the ground in the middle.

Tween: Visit one after another: `lit` [1,0,0,0]→[0,1,0,0]→... Reveal: `shown`.

## devices:gloves

A left-hand glove and a right-hand glove; brought together they are a pair, and nothing is added.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| h | Height (px), default 600. |
| pair | 0-1, they move side by side, default 0; the width goes from 1.95 h to 1.45 h. |
| left, right | 0-1, opacity of each, default 1. |
| lit | 0-1, light around both, default 0. |
| color | Default ``blue``. |

```json
{"type": "component", "name": "devices:gloves", "x": 960, "y": 540, "h": 600, "pair": 0, "lit": 0}
```
Points: ``left``, ``right`` (palms) and ``middle``.

Tween: `pair` 0→1, then `lit` 0→1. Show one alone: `right` 0.

## devices:levels

Three translucent sheets, one above the other, to put things on: what and why, how, and in what. Place objects at ``points(spec)["sheets"]``, with a larger ``z``; flatten them to about a third of their height to let them lie.

| field | meaning |
|---|---|
| x, y | Centre of the middle sheet (px). |
| w, h | Size of the whole stack (px), default 1100 by 780. |
| depth | Height of one sheet on screen (px), default 0.24 w. |
| spread | 0-1, from a pile to apart, default 1. |
| lit | 0-1 per sheet, top first, default all 0. |
| shown | 0-1 per sheet, default all 1; a sheet drops into place from above. |
| threads | 0-1, faint lines that join the corners, default 1. |
| colors | Default ``["white", "teal", "blue"]``: the task, the computation, the matter. |

```json
{"type": "component", "name": "devices:levels", "x": 960, "y": 540, "shown": [0, 0, 0], "spread": 1, "lit": [0, 0, 0]}
```
Points: ``sheets``: centres, top one first; ``left`` and ``right``: middles of the edges, for labels; ``corners`` of each sheet.

Tween: Drop in one at a time: `shown` [1,0,0]→[1,1,0]→[1,1,1]. Pick one: `lit`. Put things at `points(spec)['sheets']`.

## devices:attractor

Dynamics that come to rest: a ball rolling into a valley, or a state circling into its rest point.

| field | meaning |
|---|---|
| x, y | Centre (px). |
| w, h | Size (px), default 1300 by 560. |
| kind | ``landscape`` (default) or ``phase``, a phase portrait with flow arrows (square, side ``min(w, h)``). |
| roll | 0-1, from the start to rest, default 0; ``ease: linear``, 3-6 s, for the true motion. |
| start | Where it is let go: 0-1 along the landscape, default 0.4; ``[x, y]`` in -1 to 1 for ``phase``. |
| wells | ``[place 0-1, depth 0-1]`` of each valley, default three. |
| trail | 0-1, the path travelled so far, default 1. |
| color | Default ``blue``. |
| ball_color | Default ``white``. |

```json
{"type": "component", "name": "devices:attractor", "x": 960, "y": 560, "roll": 0, "start": 0.4}
```
Points: ``ball`` (its centre now), and ``wells`` (bottoms) for a landscape or ``rest`` for a phase portrait.

Tween: `roll` 0→1, `ease: linear`, 3-5 s. Another start, another valley: `start` 0.36 goes left. Phase portrait: `kind: phase`, `h: 900`, `start: [-0.85, 0.6]`.
