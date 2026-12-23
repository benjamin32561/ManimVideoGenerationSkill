# Shape library

Animated biology shapes, usable in every style as `component` objects named `<module>:<name>`.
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

`library/molecule.py`. Pixels, y down, palette tokens. Sheets: `/tmp/opencode/lib-molecule/final_*.png`.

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
