# Run b5: independent rendering from the requirement text

Renderer: `renderer/render.py` (Python, numpy, Pillow, shapely). Run with
`uv run --no-project --with numpy --with pillow --with shapely python renderer/render.py`
(all 21 cases, about 6 s). Images: `out/case-NN-1.png`, sizes as in each `view-1.json`.

Only the files in this folder were read. I checked my own output by eye (contact sheets and
enlarged crops). There are no reference images, so nothing here is checked against an
implementation of the standard.

Requirement identifiers below are those in `spec/1-core/requirements/*.adoc` and clause 7
(`/req/core/...`). "Clause N" means `spec/1-core/sections/clause_N_*.adoc`.

## 1. Places where the text does not say what to draw

### 1.1 Repetition of line labels: no default for maxSpacing (`/req/labels/placement`)

- Text: "repeating a label so that the distance between repetitions of that label is at least
  `minSpacing` and, where space allows, at most `maxSpacing`". Clause 10 lists `maxSpacing`
  but gives no default, and the default-values table in clause 7 has no LabelPlacement entry.
- Readings: (a) no maxSpacing means no upper bound, so repeat as often as minSpacing allows;
  (b) no maxSpacing means one label per line; (c) default maxSpacing equals minSpacing.
- Implemented: (a). maxSpacing is read but not used. Cases 12 to 15 have no maxSpacing.
- Start position of the first repetition is not stated. Implemented: the run of repetitions is
  centred on the (joined) line.
- "Distance between repetitions is measured between their bounds": the text does not say
  whether a text's bounds are its advance box or its ink box. Implemented: advance width
  (PIL getlength) by the font's em-box height; a Dot's bounds are its diameter.

### 1.2 Alternate labels (`/req/labels/line`, `alternate`)

- Text: "each element placed by its own `position` and counted as a repetition of the label for
  `minSpacing` and `maxSpacing`".
- Readings: the gap is measured between element bounds (implemented), or between repetition
  origins, or between element positions.
- Implemented: the elements cycle in order (Dot, Text, Dot, ...). Each element's own `position.x`
  is its offset from its repetition origin, and the gap is measured from the bounds of one element to the bounds of the next. Case 15 depends on this.

### 1.3 Label collisions and priority (`/rec/labels/overlap`, `/req/labels/placement`)

- Text: "`priority` decides which of two conflicting labels is placed". No default is given. The
  source has `TODO(review): confirm that a higher priority value means a higher priority (see #148)`.
- The rec says labels that would overlap "SHOULD" be omitted, but does not say how bounds
  are measured for a rotated label.
- Implemented: priority is ignored (no case sets it). Repetitions are placed in layer order, and
  a repetition is dropped if its axis-aligned box (around its glyph origins, plus half the text
  size) overlaps an earlier one. This is my choice of box shape.

### 1.4 Which lines are "the same label" (`/req/labels/line`, joining)

- Text: "joining ... the line geometries of a data layer that have the same label and meet at
  their end points". "Same label" is not defined.
- Implemented: same layer and same evaluated text (the Text elements' strings), joined with
  shapely `linemerge` (exact coincident end points). Other symbolizer properties of the label
  are ignored. In cases 12 to 15 the joined pieces are the county and European roads with the same number.

### 1.5 Text along a curved line (`/req/labels/line`, `curvesWithLine`)

- Text: "each Text element ... following the curve of the line" and "each other graphical element
  turned to the direction of the line where it is placed". It does not say how characters are placed along a curve.
- Implemented: each character is placed at its advance along the line, with its baseline offset
  along the normal, and rotated to the tangent at the character's centre. No kerning. With
  `curvesWithLine: false` the whole element is rotated to the direction at the middle of the text
  (this part is specified and implemented as written).

### 1.6 Drawing order across layers and within a zOrder (`/req/vector/stroke`, `/req/vector/marker`, `/req/core/z-order`)

- `/req/vector/stroke` says: "within a single visualization pass, the strokes of all features
  with the same `zOrder` on top of the fills of all those features". `/req/vector/marker` and
  `/req/casing/casing` say the same for markers and casings. None of these says whether the
  features are of one data layer.
- Clause 7's "painter's algorithm" (For each viz.pass / For each distinct zOrder / For each data layer / For each feature) is inside a `////` comment block, so it is not normative. Read as normative, it orders layer by layer, which conflicts with the phase rule above.
- Implemented: phases across layers (all fills of a zOrder group first, then casings, strokes,
  markers, in layer order within each phase). Cases 7 and 8 are affected (lake fills, road
  strokes and Dot markers of Huts and lakes). The result is the same here, but the reading is
  not forced by the text.

### 1.7 Feature passes (`/rc-vector` feature passes, clause 7 "Rendering Order")

- The text gives no default for `feature.pass`, and does not say whether a feature with no
  pass-specific rule is drawn once or once per pass.
- Clause 7's CartoSym-CSS note says "Each feature is drawn with the black stroke, then with the
  white one, before the next feature is drawn". `/req/vector/stroke` phases the same zOrder
  across features. These two readings conflict once features use several passes.
- Implemented: a feature is drawn at pass 0, plus at each pass value that a selected rule refers to.
  Within a zOrder group I process pass slots in increasing order, and within a slot I use the
  phase order across features. Case 2 (bridge white line at feature.pass -1, zOrder 3z) is
  unaffected, because its zOrder group differs from the railway group.

### 1.8 Visualization passes: default value (clause 8, `viz.pass`)

- The text says a later visualization pass starts after all layers of the earlier pass are
  drawn, but gives no default for `viz.pass`.
- Implemented: features are drawn at viz pass 0 and at each other value only when a selected rule
  refers to `viz.pass` (case 1 uses 4 * z_order + k, k = 0..3). Features with no viz-specific rule
  and visibility true are drawn at pass 0.

### 1.9 Coverage: pixels coarser than cells (`/req/coverage/single-channel`, `/per/coverage/interpolation`)

- Text: "portraying each coverage cell over the area of that cell". `/per/coverage/interpolation`
  says "MAY portray a coverage from overviews ... where one pixel of the map covers several
  cells", but does not say how such a pixel is coloured.
- Cases 9 to 11 are 50 m cells at 150 m per pixel (3 x 3 cells per pixel).
- Implemented: the cell under the centre of each pixel, no averaging and no interpolation between cells.
  Other readings: mean of cells, majority, or interpolation of values (allowed for a continuous variable).
- "Continuous": the text says that where nothing indicates whether a variable is continuous,
  "this Standard does not require a behavior". The cases give no indication (no
  `x-ogc-variableType`), so I did not interpolate values. Only the colour map is interpolated.

### 1.10 Colour map interpolation (`/req/coverage/color-map`, `/rec/coverage/map-interpolation`, `/per/coverage/linear-light`)

- The requirement says "interpolating between the colors of the two closest entries". The
  interpolation space is not fixed: sRGB linear (implemented), or linear light (MAY).
- Breaks (two equal values): the second entry's colour at the break, as the text says.

### 1.11 NODATA in the ASC grids (not in the text)

- The text read here does not mention NODATA, and does not define the ESRI ASCII format. The
  cases use `NODATA_value -9999`.
- Implemented: cells equal to NODATA_value are not drawn (transparent).

### 1.12 Anchoring of stipple and random-dot fills (`/req/stipple-fills/stipple`, `/rec/random-dot-fills/same-dots`)

- Stipple: "Where the bitmask is anchored on the map is left to the Renderer." Implemented:
  anchored to the top-left pixel of the image. In case 19 (4 px period) a different anchor would shift the dots by up to 3 px.
- Random dots: `/rec/random-dot-fills/same-dots` (SHOULD) gives a 256 x 256 seeded tile as an example, but no seed. Implemented: `numpy.random.default_rng(20261207)`, tile repeated from the image origin. Another seed gives different dots, which is expected.

### 1.13 Marker placement: centroid of a polygon (`/req/vector/marker`)

- "at the centroid of polygons" (also clause 8). The centroid of a concave polygon can lie
  outside it. Implemented: shapely `centroid`, not a point guaranteed inside.

### 1.14 Opacity of casing and stroke (`/rec/core/opacity-together`)

- The rec says opacity should apply "to the fill, the stroke and the graphics of markers together".
  That cannot be done when the casing is drawn in a separate phase before the stroke. Implemented:
  opacity applied per phase (casing, then stroke). No case has opacity below 1 on a feature that also has a casing, so this does not affect the output.

### 1.15 Time interval (`/req/core/time`)

- The view's visualization interval (1980 to 2026-11-14) is not stated to filter features, and
  no selector uses `validDate`. Implemented: no filtering. Every `validDate` in the cases falls
  inside the interval, so the choice does not change any image.

## 2. Contradictions or undefined terms noticed

- `/req/labels/placement`: "A higher `priority` ..." with a TODO (#148) on the direction.
- `/req/vector/marker` and clause 8: markers "at each point of line geometry" (clause 8) versus
  "for points and line strings" (`/req/vector/marker`). Clause 7's default-values NOTE settles
  it as every vertex, and that is what I did.
- `/req/hatches/angle` table: a TODO says the table and the figure disagree on the direction of
  the angle. Hatches are not used by any case, so this was not exercised.
- The `cases/icons/` folder named in the README is not in the folder. No case uses an image, so
  nothing was lost, but the README lists it.
- The text read does not define the JSON shape of `colorMap` entries or of a text alignment. The
  schema (`schemas/CartoSym-JSON.schema.json`) gives `[value, color, name?]` pairs and
  `[horizontal, vertical]` arrays (or objects with `horizontal`/`vertical`). The renderer accepts both.
- `em` units and the 12 pt default font size are in the text, but no case uses `em`; my
  approximation for `em` is the default font size.
- `pc` (percent) units: the renderer does not support them. No case uses them.
- `maxSpacing`, `priority`, `marker` `Image`/`Text` elements, `hillshading`, `hatch`, `alpha` channel
  and `opacityMap`: not used by the cases, not implemented.
- Null propagation in `concatenate` (`"Road " + number`): the rule gives NULL, then an empty
  string for a Text. No selected road lacks a number in cases 12 to 15, so this path is not exercised.

## 3. What the renderer does not implement

- Hatch fills, hill shading, images (`Image` graphics), Text and Image markers, `pc` and ground
  units, `opacityMap`, the alpha channel, `maxSpacing`, label priority, `em` in context.
- Labels are placed on lines only. No case labels a point or polygon.
- Coverage: nearest cell per pixel, colour map only.

## 4. Per-case table

Sizes are in pixels (px), the standard pixel of 0.28 mm. Text and outline sizes are in px. There are no images.

| Case | What the renderer draws | Sizes used |
|---|---|---|
| 01 | Oslo S roads and railways, 4 viz passes per z level. Tunnels at opacity 0.4. Bridge railways: dark 8 px line, then white 6 px, then dark 3 px line, then white 1.5 px dashes. Roads: municipal and private 4.5 px, county 6 px, national 8 px, European 9 px outer line, with the inner pass narrower. | Widths 1.5 to 9 px; dashes 5 px on, 5 px off |
| 02 | Same data as 01 with casings. Roads: 3 to 7.5 px with 0.75 px casings on each side. Railways: 3 px dark line with 1.5 px white dashes (5/5 px) over a 0.75 px dark casing. Bridge railways at feature.pass -1: white 6 px line with a 1 px dark casing, at zOrder 3z. | Casings 0.75 px (1 px on bridges); dashes 5/5 px |
| 03 | Height above river, coverage on 4 m cells at 7 m per pixel. Colour map with 9 stops (sRGB linear interpolation). Portrait image 600 x 900. | No text or outline |
| 04 | Landcover polygons: fill (236,233,224), 0.5 px outline (201,196,184), forest in green (94,143,82) by alter. | Outline 0.5 px |
| 05 | As 04, plus forests with area below 50000 in yellow (232,200,106) by a nested rule (alter keeps the other fill properties). | Outline 0.5 px |
| 06 | As 05, but the area rule is a sibling of the forest rule, so any polygon below 50000 is yellow, including forests. | Outline 0.5 px |
| 07 | Layer hidden by default. Lakes above 20000 in light blue (226,237,244), no outline. Marked paths in red (184,68,47), 1 px. Huts are not drawn (marker null). | Path 1 px |
| 08 | As 07, with Dot markers on every vector feature (white 7 px dot under red 4.5 px dot): Huts, lake centroids, and vertices of marked paths. | Dots 7 px and 4.5 px |
| 09 | Elevation coverage, 2-stop colour map (dark green 500 m to light 2100 m), 50 m cells at 150 m per pixel, nearest cell per pixel. | No text |
| 10 | Elevation, 3-stop colour map (green, sand, grey-brown). | No text |
| 11 | Elevation, 5-stop colour map. | No text |
| 12 | Roads: European, national and county roads in red (208,72,58) 2 px. Labels "Road N" along the line (curvesWithLine true), Arial bold 8 px, text (184,50,42), white halo 3 px, minSpacing 80 px. Only 3 labels, since 3 roads have numbers. | Road 2 px; text 8 px; halo 3 px; spacing 80 px |
| 13 | As 12 with curvesWithLine false: each label straight, turned to the line direction at the middle of the text. | Text 8 px; halo 3 px; spacing 80 px |
| 14 | Roads as 12. Label = red Dot 7 px at the line, then text at x = 7 px, left/middle aligned, minSpacing 40 px, alternate false (both drawn together). | Dot 7 px; text 8 px at x = 7 px; halo 3 px; spacing 40 px |
| 15 | As 14 with alternate true: the Dot and the text alternate as repetitions, each with its own position. | As 14 |
| 16 | Forest polygons only: random dots at density 0.1, 1 px, in forest green, 0.5 px outline. | Outline 0.5 px |
| 17 | As 16 with density 0.3. | As 16 |
| 18 | As 16 with density 0.6. | As 16 |
| 19 | Forest polygons with a stipple of 0x88888888 in every 4th row (dots every 4 px), anchored at the image origin. | Outline 0.5 px; stipple period 4 px |
| 20 | Forest polygons with a single-pixel checkerboard stipple (0xAAAAAAAA / 0x55555555), period 2 px. | Outline 0.5 px; period 2 px |
| 21 | Forest polygons with a diagonal single-pixel stipple (four rows of 0x88888888, 0x44444444, 0x22222222, 0x11111111). | Outline 0.5 px; period 4 px |

## 5. Files read outside this folder

none
