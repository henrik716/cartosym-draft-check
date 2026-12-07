# Run b6: independent rendering from the requirement text

Renderer: `renderer/render.py` (Python, numpy, Pillow, shapely). Run it with
`uv run --no-project --with numpy --with pillow --with shapely python renderer/render.py`
(no arguments renders all 21 cases; case names give a subset). Output: `out/case-NN-1.png`,
all at the view's width and height. Every case renders. Nothing was compared with any reference.

What the text gives and what it leaves open is recorded below. Each entry gives the requirement
or clause, the words that leave the choice open, the readings I considered, what I implemented,
and the words I relied on. Entries are grouped by topic and roughly ordered by how much they
change the pictures.

Notation: "R:" is the reading I implemented. "Alt:" are the other readings.

---

## A. Passes and the order of drawing

### A1. How the renderer finds the visualization passes (clause 7 "Visualization pass"; `/req/core/selector`)

- Words that leave it open: "A later pass will only begin after all data layers ... have been rendered
  with the symbolizers set for earlier visualization passes." The text never says which values of
  `viz.pass` exist, or how a renderer finds them. Case 01 selects `viz.pass` by the expression `4*z + k`,
  which no static scan of literals can find.
- Alt: (a) only the literal integers compared with `viz.pass` in the style; (b) only pass 0 plus the
  values the renderer is given; (c) every integer that some feature selects.
- R: pass set = {0} plus every integer p in -16..63 for which some selector that mentions `viz.pass`
  evaluates to true for some feature, with `viz.pass` set to p. Case 01 gives passes 0..11.
  Cases without `viz.pass` have a single pass 0.
- Relied on: `/req/core/selector` ("applying the Symbolizer of a StylingRule ... only if the rule has no
  `selector` or if its `selector` evaluates to true"), which means a rule without a pass condition
  is selected in every pass.

### A2. Feature passes (`feature.pass`): the default value and which rules run in which pass

- Words that leave it open: the feature-pass table says "Render feature geometry ... more than once ...
  before rendering next data point". The text gives no default value of `feature.pass`, and it
  does not say what happens to a rule with no `feature.pass` condition.
- R: feature pass set = {0} plus the integers that some selector compares with `feature.pass`
  (case 02 gives {-1, 0}). Every rule is evaluated in every feature pass, so in case 02 the
  unconditional road and railway rules are drawn in pass -1 and again in pass 0.
- Consequence: the drawing is visually the same as intended (the extra copy sits on top of an
  identical copy), but it is a double draw. The text does not say whether it is intended.
- Alt: an unconditional rule runs only in the default pass 0. That is what the case description
  seems to intend ("the white line of the railway bridges in feature pass -1, the railways, then
  the roads"), and it would avoid the double draw.

### A3. Order inside one zOrder value: fills, casings, strokes, markers (`/req/vector/stroke`, `/req/vector/marker`, `/req/casing/casing`; rc-vector NOTE)

- Words that leave it open: `/req/vector/stroke` says "within a single visualization pass, the strokes
  of all features with the same `zOrder` on top of the fills of all those features". The NOTE in
  `/req/vector/marker` gives the order "the fills of all features, then their casings, main strokes,
  center lines and markers". `rendering-order` (clause 7) says "For each feature / cell ... For each
  feature.pass: Render feature symbolizer", i.e. feature by feature. That painter's algorithm sits
  inside a `////` comment block, so it is not normative.
- R: the normative NOTE: for each viz pass, then each zOrder, then each element kind (fills, casings,
  strokes, centres, markers) across all features, then each feature pass, then layer and feature
  order.
- Alt: feature by feature (the comment block).
- Relied on: the NOTE in `/req/vector/marker` and `/req/vector/stroke` (quoted above).

### A4. Labels as "a separate pass" (`/req/labels/label`)

- Words that leave it open: "drawing the graphical elements of the labels as a separate pass on top
  of all styled vector features and coverages". "Pass" could mean a visualization pass.
- R: labels are drawn once, after all visualization passes, on top of everything.
- Alt: labels drawn at the end of each visualization pass.

### A5. Opacity applied per element, not per feature (`/rec/core/opacity-together`, SHOULD)

- Words: "A Renderer SHOULD apply the Symbolizer opacity to the fill, the stroke and the graphics of markers
  together, so that they do not show through each other ... either for each feature or for all features
  ... with the same zOrder drawn at once." The NOTE says which to recommend "is still under consideration".
- R: each element (fill, casing, stroke, centre, marker) is composited with its own alpha. Fill and
  stroke of one feature can therefore show through each other. This departs from the SHOULD.
  Case 01 and case 02 tunnel lines (opacity 0.4) show the overlap of casing, stroke and centre.
- Alt: group each feature's elements into one layer and composite it once with the opacity.

---

## B. Labels

### B1. Where a label's origin sits on the line and how repetitions are spread (`/req/labels/placement`, `/req/labels/line`)

- Words: "repeating a label so that the distance between repetitions ... is at least `minSpacing` and,
  where space allows, at most `maxSpacing`". The text does not say where on the line the first
  repetition goes, nor how the spare length is distributed.
- R: the label's extent (from its elements' positions and alignments) is laid out from the start of
  the line. The repetitions form a block centred on the line, with gap exactly `minSpacing` between
  label extents. Whole line lengths shorter than the label are omitted (`/rec/labels/line`).
- Gap: `maxSpacing` is not implemented. None of the 21 cases sets it, but `/req/labels/placement`
  requires support for it.

### B2. Lines joined for labelling (`/req/labels/line`)

- Words: "joining, before placing their labels, the line geometries of a data layer that have the same
  label and meet at their end points". "Same label" is not defined: I took it as identical resolved
  label content (the text) in the same data layer.
- R: features with the same resolved label in one data layer are merged with `linemerge` before
  placement. Two features with the same text but far apart are placed separately.

### B3. Reading direction on a line (`/req/labels/line`)

- Words: "reads from left to right and is never upside down, whatever the direction in which the line is defined".
  The rule is per label, but the spec gives no algorithm.
- R: a line whose overall direction runs right to left (end x < start x) is reversed before placement.
  The check is per line, not per label. A winding line can therefore still give a label upside down at
  one bend.

### B4. Curved text (`/req/labels/line`: "each Text element ... following the curve")

- R: each glyph is placed at its advance centre along the line and rotated to the tangent there.
  Vertical alignment of the element and its `y` offset apply perpendicular to the line.
- Words: "with each Text element of a label whose `curvesWithLine` is `false` ... turned to the direction
  of the line at the middle of the text". For straight text I rotate to the tangent at the element's
  origin, not at the middle. This is a small departure.

### B5. Overlap and the priority of labels (`/rec/labels/overlap`; `/req/labels/placement`)

- Words: "A Renderer SHOULD omit labels which cannot be placed without overlapping other labels". The spec says
  `priority` decides between two conflicting labels, but gives no default for `priority`.
- R: a label is omitted if its box overlaps a placed box. Labels are placed in feature order. Priority is
  not used (no case sets it).
- Spec TODO: `rc-labels.adoc` has `// TODO(review): confirm that a higher priority value means a higher
  priority (see #148).`
- Label boxes are approximations: rotated rectangles for straight text, a buffered line for curved text,
  circles for dots. The spacing check allows 1 px of slack.

### B6. Label on a point or polygon

- Not in any case. The code places a label at a point, or at a polygon centroid, with no repetition, but it is untested.

---

## C. Symbolizer defaults and values the text leaves open

### C1. Font face, colour and italic (clause 8 `Font`; `/req/vector/font-inheritance`)

- Words: the default font "whose `size` is 12 pt" is the only default named. `face` is "system-dependent"
  in the commented-out table. Text colour has no default.
- R: face Arial (Arial Bold for `bold`), 12 pt default size (15.12 px at 0.28 mm), text colour black,
  no italic (no case uses it).

### C2. Font size rounding

- Glyphs are drawn at SS (4x) with the PIL pixel size rounded to an integer at that scale. A 15.12 px
  size becomes 60/4 = 15.0 px. The 8 px and 3 px outline sizes used in cases 12–15 are exact.

### C3. Default fill, stroke and marker (`/req/core/default-values`)

- R: a polygon or line with no `fill` gets a white fill; no `stroke` gets a black 1 px stroke; no
  `marker` gets one white Dot of 10 px. A marker of `null` or `elements: []` removes it.
  All of these follow the defaults table.
- Note: the default Dot is drawn at every vertex of a line and at the centroid of a polygon (the NOTE
  to `/req/core/default-values`). It also applies to coverages in principle; not relevant here.

### C4. Dots: `size`, `color`, outline (`/req/vector/dot`, `/per/vector/dot-outline`)

- R: a Dot is a filled circle of diameter `size`, colour `color`. No outline is drawn (the
  `/per/vector/dot-outline` permission is optional).

### C5. Null-valued properties (`rc-parameter-values` table)

- R: visibility null → false; opacity null → 0; zOrder null → 0; colour null → black. Used in the
  code, but no case produces a null in a drawn property.

### C6. Time: validDate and timeInterval

- The data carry `validDate`, and the view carries a `timeInterval`. No requirement hides a feature
  whose date falls outside the interval. `/req/core/time` only says the renderer resolves `viz.date`
  and friends.
- R: no filtering by date. No selector uses dates in these cases.

### C7. Units (`/req/vector/units`; clause 8 "Graphical Units of Measure")

- Pixel = `pixelSize_mm` from the view (0.28 mm). mm, cm, inch, pt, em, m and ft are converted
  (pt = 1/72 in). `pc` (percent) is not implemented; no case uses it.
- Minor inconsistency: the clause 8 list omits centimetres, while `/req/vector/units` and the schema include them.

---

## D. Coverage

### D1. From cells to pixels (`/req/coverage/single-channel`: "portraying each coverage cell over the area of that cell")

- Words: the requirement gives the cell's area. It does not say how a pixel that covers several
  cells is coloured. Cases 09–11 have 50 m cells on a 150 m pixel, so 9 cells fall on each pixel.
- R: 4x4 sub-samples per pixel, each sub-sample takes the cell under it, the mapped colours are
  averaged in sRGB, and the coverage alpha is averaged.
- Alt: nearest cell at the pixel centre (aliased); averaging in linear light (`/per/coverage/linear-light`, MAY).

### D2. Colour map interpolation (`/req/coverage/color-map`, `/rec/coverage/map-interpolation`)

- R: linear interpolation in sRGB between the two closest entries; a break (two entries with the
  same value) uses the second entry at that value; values below the first or above the last entry
  take the end colour (the text says so explicitly).
- The `colorMap` colours use the 0–255 range of the schema (`colorComponent0to255`), while
  `colorChannels` uses 0–1 (`color0to1`). The clause 9 colour table gives no range. The schema is
  the only place that says so.

### D3. Values outside the map range and NULL

- Case 03: the band has values down to -1.2 and the first colour entry is at 0.0, so those cells take
  the first colour. Case 09–11: the band has values from 284.5 and the first entry is at 500, so the
  lower cells take the first colour. The text gives this clamping explicitly.
- Nodata cells: none inside any view (checked), so the NULL-to-0 rule (rc-parameter-values) is never triggered.

### D4. Band access

- Only `singleChannel: { property: <band> }` is supported. Expressions per cell are not.

---

## E. Dashes, casings and strokes

### E1. Dash pattern restarts per line (`/req/dashes/dash-offset`: "starting the dash pattern again at the beginning of each line of a feature, and continuing it across the vertices")

- R: the pattern restarts at each line part (for a merged or multi-part geometry, each part) and
  continues across vertices. Each dash ends with the stroke's cap (butt in cases 01/02).

### E2. Casing does not inherit the dash pattern

- R: the casing is solid, because `casing` is a StrokeStyling with its own properties
  (`/req/casing/casing`). The main stroke's dash pattern draws over it.
- Words: `/req/casing/casing` says the casing uses "the StrokeStyling specified by the `casing` property".

### E3. Caps and joins

- Cap of casing and centre line: the main stroke's cap when they have none (`/req/vector/stroke-cap`, quoted).
- Joins: round (`/req/vector/stroke`).

---

## F. Fills: random dots and stipples

### F1. Random dots (`/req/random-dot-fills/density`: "covering the `density` fraction of the area")

- "Fraction of the area" is read as the expected fraction of pixels. The realised fraction is
  approximate, not exact.
- R: pixel dots where a fixed 256 × 256 tile of random numbers (seed 20261207, repeated across the
  whole map from the map origin) is below the density. `/rec/random-dot-fills/same-dots` is met
  because the tile is aligned to the map pixel grid.

### F2. Stipple anchor (`/req/stipple-fills/stipple`, NOTE: "Where the bitmask is anchored on the map is left to the Renderer")

- R: anchored to the map origin (canvas pixel 0, 0), so the pattern does not move with the features.
- Bit order: top row first, most significant bit leftmost, as in `/req/stipple-fills/stipple`.
- Cases 19–21 use no-AA pixels (inside test at pixel centre).

---

## G. Contradictions and gaps in the text

1. Painter's algorithm (clause 7) is in a `////` comment, while the rc-vector NOTE gives a different
   order. See A3.
2. "Feature pass" has no default, and the text says nothing about whether rules without a
   `feature.pass` condition run in every feature pass. See A2.
3. The `priority` ordering is marked TODO(review) (#148) in `rc-labels.adoc`.
4. `colorChannels` default ("uses the first three fields unscaled, while `colorChannels` is 0 to 1")
   is marked `TODO(review)` (#150) in clause 7. Not used here.
5. `accenti` folding: TODO(review) (#152) in `rc-text-manipulation.adoc`. Not used here.
6. `maxSpacing`: required by `/req/labels/placement` but not implemented. No case sets it.
7. `Image` graphics: the icons folder is absent and no case uses an image. Not implemented, though
   `/req/vector/image` exists.
8. Hatch fills (clause 12): not used in any case and not implemented.
9. Array index updates (JSON `index`/`value`) and `"$include"` are not used in any case and not
   implemented.
10. The `alter` rule for objects (`/req/json/partial-update`) is implemented. A non-alter object
    replaces the earlier one (as for CSS `font: {...}`).

---

## H. Notes on the implementation (not requirement readings)

- Anti-aliasing: vector geometry is rasterised at 4x and averaged. Text is rendered at 4x with PIL.
- Strokes: shapely `buffer` with round joins, and the requested caps for lines.
- Outlines of text: PIL stroke (round), width = the outline `size` in px.
- Rotation of text: the glyph or string patch is rotated about its anchor, which is placed at the
  curve point. Text is not warped along the curve.
- The per-pass loop in the code: it sorts draw operations by (viz pass, zOrder, element kind,
  feature pass, layer, feature) and then executes them in that order.

---

## Per-case table

Sizes: text, outlines and dots are in px (1 px = 0.28 mm). Stroke widths are the values in the style.
"Feature pass" and "viz pass" are the passes my renderer runs for the case.

| Case | Viz passes / feature passes | What the renderer draws | Sizes used (px) |
|---|---|---|---|
| case-01 | 0..11 / 0 | Transport lines in 12 viz passes per z_order: bridge railways (dark, white centre), municipal/private grey with white inner lines, county/national/European orange lines, railway dashes. Tunnels at opacity 0.4. | Strokes 3.0–9.0; bridge rail 8.0 dark and 6.0 white; rail dashes 5/5 (1.5 wide white) |
| case-02 | 0 / -1, 0 | Same network, with casings and a feature pass -1 white bridge line with a 1 px dark casing. Railways dashed, casing solid. Tunnels at 0.4. | Main strokes 3.0–7.5; casings 0.75, bridge casing 1.0; railway dash 5/5 |
| case-03 | 0 / 0 | Coverage `heightAboveRiver` (1055 × 1580 cells of 4 m, 600 × 900 px view), 9-stop colour map from #32127a to #ffffff, end colours outside the range. | Cell 4 m, 7 m per px (4x4 sub-samples) |
| case-04 | 0 / 0 | Landcover: fill #ece9e0 for all polygons, forest #5e8f52, outline #c9c4b8 on all polygons. No markers. | Outline 0.5 |
| case-05 | 0 / 0 | As 04, plus forest polygons with area < 50 000 are yellow (#e8c86a), nested under forest. | Outline 0.5 |
| case-06 | 0 / 0 | As 04, but area < 50 000 is a sibling rule, so every polygon with that area turns yellow, not only forest. | Outline 0.5 |
| case-07 | 0 / 0 | Only lakes > 20 000 m² (fill #e2edf4, no outline) and marked paths (#b8442f). Huts draw nothing (no marker, no fill). | Path 1.0 |
| case-08 | 0 / 0 | Dots at every vertex of marked paths and at the centroid of lakes and at the hut point: white Dot 7, red Dot 4.5 (#b8322a). | Dots 7.0 and 4.5 |
| case-09 | 0 / 0 | Elevation coverage, two-stop colour map 500 #4f7a4a to 2100 #f4f1ee, end colours outside. | Cell 50 m, 150 m per px |
| case-10 | 0 / 0 | Elevation coverage, three stops (500, 1300, 2100). | As 09 |
| case-11 | 0 / 0 | Elevation coverage, five stops (500, 900, 1300, 1700, 2100). | As 09 |
| case-12 | 0 / 0 | European/national/county roads, red (#d0483a) lines, labels "Road N" on curves, Arial bold, colour #b8322a, white outline. Labels on the merged lines, minSpacing 80. | Lines 2.0; text 8; outline 3; minSpacing 80 |
| case-13 | 0 / 0 | As 12 with straight text (curvesWithLine false), rotated to the tangent at the origin. | As 12 |
| case-14 | 0 / 0 | As 12, but each label is a Dot (#b8322a) plus text at x = 7, left middle, minSpacing 40. | Dot 7; text 8; x offset 7; outline 3; minSpacing 40 |
| case-15 | 0 / 0 | As 14 with alternate true: Dot and text alternate along the line, each a repetition. | As 14 |
| case-16 | 0 / 0 | Forest polygons with one-pixel dots at density 0.1 (#5e8f52), 0.5 px forest outline. | Outline 0.5; dots 1 px |
| case-17 | 0 / 0 | As 16 at density 0.3. | As 16 |
| case-18 | 0 / 0 | As 16 at density 0.6. | As 16 |
| case-19 | 0 / 0 | Forest filled by a stipple (row 0 0x88888888, rows 4, 8, … repeating; 32 rows) from the map origin. | Outline 0.5; stipple 1 px bits |
| case-20 | 0 / 0 | Forest filled by a checkerboard stipple (rows alternate AAAAAAAA and 55555555). | Outline 0.5; stipple 1 px bits |
| case-21 | 0 / 0 | Forest filled by a diagonal stipple (rows 88888888, 44444444, 22222222, 11111111 repeated). | Outline 0.5; stipple 1 px bits |

Images: none in these cases (the icons folder is absent). Hatches and random dot outlines are not used.

---

## Files read outside this folder

none
