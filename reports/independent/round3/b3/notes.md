# notes.md: independent rendering from the requirement text (run b3)

Renderer: `renderer/render.py` (Python, numpy + Pillow + shapely for buffers, line merging and arc-length interpolation; no library that implements CartoSym, SLD/SE or CQL2). Run: `uv run --no-project --with numpy --with pillow --with shapely python renderer/render.py [case-NN ...]`. Output: `out/case-NN-1.png`, all 21 cases rendered at exactly `width` x `height`.

General method: every group of drawn items is painted on a canvas supersampled 4x (3x for the 900x600 and 600x900 cases) and averaged down (premultiplied box filter). 1 px is `pixelSize_mm` = 0.28 mm; metres per pixel = (bbox width) / width (this equals scaleDenominator x 0.00028 in every case, so no conflict arises).

Not implemented (no case needs them): `hatch` fills, `pattern` fills and strokes, `hillShading`, `colorChannels` / `alphaChannel`, variables (`$ref`), `$include`, Image graphics with a missing file (implemented, but `cases/icons/` does not exist in this folder, so untested), array-element updates (`index`/`value`).

## Ambiguities and choices

Format of each entry: requirement or clause | words that leave it open | readings considered | reading implemented | words relied on.

### A1. Which passes exist (viz.pass and feature.pass)
- Clause 7 "Visualization pass", `rendering-order`; clause 8 "Feature Rendering Passes".
- Open words: "`pass` | Current visualization rendering pass | integer", "A later pass will only begin after all data layers ... have been rendered with the symbolizers set for earlier visualization passes", "Render feature geometry / coverage cell more than once potentially with different symbolization". Nothing says which integer values a pass takes, how many passes there are, or what the pass is when no selector mentions it.
- Readings: (a) pass 0 only, (b) the integers that appear as constants in selectors, (c) probe a range of integers and draw wherever the style selects something, (d) every integer (infinite).
- Implemented: (c) with deduplication. If no selector mentions `viz.pass` (resp. `feature.pass`) the pass is 0 only. Otherwise I evaluate the cascade for `viz.pass` in -16..64 and `feature.pass` in -8..8 (ranges are my invention). A feature is drawn in the pass (0,0) if visible, and in any other pass only if its resolved symbolizer differs from the most common (modal) result over all probed passes, and is visible. This stops a feature that no pass-rule singles out (e.g. a plain railway in case 02) from being drawn 17 times, while still drawing the railway bridge in feature pass -1 and in pass 0. Case 01's passes are `4 * z_order + k` (expressions, not constants), so reading (b) would not work there.
- Relied on: "A later pass will only begin after all data layers and their features / coverage cells have been rendered with the symbolizers set for earlier visualization passes"; Annex C "drawn in four visualization passes"; "before the railway itself is drawn in pass 0" (so the default pass is 0).

### A2. Order of features with the same zOrder, and of layers
- `/req/core/z-order`: "portraying features and coverage cells of a single rendering pass in increasing order of their resolved `zOrder` property". Annex C says the requirement "doesn't order features with the same `zOrder`".
- Readings: (a) file order, then layer order; (b) layer order, then file order; (c) draw phases (all fills, casings, strokes, centers, markers) across all layers of the same zOrder (as `/req/vector/stroke` says "all features with the same `zOrder`") versus per layer (the commented painter's algorithm "For each distinct zOrder: For each data layer: For each feature").
- Implemented: viz pass, then zOrder, then data layer (view order), then groups of equal `opacity`, and inside one group the phases of the NOTE in `/req/vector/marker` (fills of all features, casings, main strokes, center lines, markers), features in file order. So casings and fills merge only within one data layer, one zOrder and one opacity value. Ties: file order.
- Relied on: "the features with the same `zOrder` are therefore drawn in this order: the fills of all features, then their casings, main strokes, center lines and markers"; the painter's algorithm comment in clause 7 (a comment block, so it is not normative: noted).
- Related contradiction: the normative text says "all features with the same zOrder", the commented algorithm nests by data layer. Both give the same result in the 21 cases except where two layers have different symbols overlapping at equal zOrder (case 07/08: not visible in the result).

### A3. Group opacity: `/rec/core/opacity-together`
- "SHOULD apply the Symbolizer `opacity` to the fill, the stroke and the graphics of markers together ... either for each feature or for all features of a data layer with the same `zOrder` drawn at once", with the NOTE "Which of these to recommend is still under consideration".
- Readings: per feature group, or per (layer, zOrder) group. Implemented: per (pass, zOrder, layer, opacity value) group, which is the second reading generalised (features with different resolved opacity values go to separate groups, in order of first appearance). Effect: overlapping tunnels of the same zOrder do not show through each other. Cases 01 and 02 (tunnels 0.4) depend on this; the two readings differ visibly only where two tunnel features overlap.
- The `opacity` of the symbolizer multiplies the opacity of fill, stroke, casing, center and marker graphics (`/req/core/opacity`), done by compositing the group once with the multiplied alpha, so the element opacities multiply too.

### A4. Default marker: where and when
- Core NOTE after `/req/core/default-values`: "A style that sets no marker therefore draws a Dot at each point, at each vertex of a line and at the centroid of each polygon". `/req/vector/marker`: "at the points of vector geometry (for points and line strings) and at the centroid of polygons". Clause 8 overview: "at each point of line geometry".
- Open: "centroid" (area centroid vs. a point guaranteed inside); whether vertices means every vertex of a LineString or only its end points; the default Dot is white 10 px (so invisible on white, `/per/vector/dot-outline` permits a hairline outline).
- Implemented: every vertex of every LineString (including the end points, with repeated points repeated), `shapely` area centroid of each Polygon (not of each ring, no holes handling), every Point. No outline around dots (a permission, not a requirement). Case 08 therefore shows red dots at the lake centroid, on the marked path vertices and at the hut. In case 07 `marker: null` removes them.
- Also: "An empty list of elements also unsets it, while an empty `marker: {}` still yields the default Dot": implemented as written.

### A5. Dot size 7 and 4.5 px with white under red (case 08)
- `/req/vector/dot` "filled circle whose diameter is its `size`". Two dots in `elements` are drawn in array order (the NOTE says "drawn with two concentric Dots, the larger one first": there is no stated rule that elements are drawn in order, I assumed it).

### A6. Stroke defaults and replacement
- Clause 7 default tables: stroke default black, 1 px; fill default white. The core default-values table lists `stroke: default Stroke`, `fill: default Fill`. Polygons with no `fill` property are therefore white-filled and black-outlined, lines get a 1 px black stroke, points get none.
- `"stroke": { "width": 0.0 }` (cases 07, 08): bare number, no unit: pixels (`/req/vector/fonts` says "in pixels when no unit is given, as for any uom-qualified property"; `graphical-units-of-measure` says pixel is the default). A stroke object without `alter` replaces the earlier stroke object entirely (so its colour becomes the default black), but with width 0 nothing is drawn (`/req/vector/stroke`).
- `fill: { alter: true, color }` (cases 04-06) changes only the colour and keeps `opacity` and other members (`/req/json/partial-update`). The text does not say what `alter` means on an object that was never set earlier by any rule (I treat it as a normal set).
- Open: rule 2 in case 06 (`area < 50000` with `alter` colour) overrides the forest colour for forests under 50000: this follows from "overriding all Symbolizer properties set by earlier rules". Case 05 (nested) gives the same here.
- A `null` value for `marker` unsets it. For `stroke: null` and `fill: null` I assumed the same (nothing drawn); the text defines `null` only for marker and label (`/req/parameter-values/null`).

### A7. Selector evaluation with NULL (case 07, 08)
- `{ "op": "and", ["class = path", { "property": "marked" }] }` where `marked` is null for some features. Core: "A `selector` evaluating to null does not evaluate to true" and CQL2 logic table: false and null = false, true and null = NULL. Implemented that way: a bare property used as a boolean is its value (true / false / null). Not defined: a selector whose property is a non-boolean (number, text) used as a boolean. I return not-true.
- `=` with operands of different types (e.g. a number and a text) returns NULL in my implementation; the text does not define comparisons between types.
- `dataLayer.type = "coverage"`: the JSON writes the enumeration value as a string. Compared as a string.

### A8. Rule cascade across rules with different selectors vs nested
- `/req/core/rules`, `/req/core/nested`: clear. One gap: a symbolizer without a selector at the root of `stylingRules` applies to everything (no wording for a rule with neither selector nor `visibility`). Assumed: selected.
- Case 01: nested rules inside nested rules: parent not selected means children not considered (`/req/core/nested`); implemented.

### A9. Pixel sampling of coverage cells (cases 03, 09, 10, 11)
- `/req/coverage/single-channel`: "portraying each coverage cell over the area of that cell"; `/per/coverage/interpolation`: "MAY interpolate between the values of neighbouring cells of a continuous variable"; "MAY portray a coverage from overviews ... where one pixel of the map covers several cells". Case 09 has 50 m cells at 150 m pixels (9 cells per pixel), case 03 4 m cells at 7 m pixels.
- Readings: sample the cell at the pixel centre (nearest); average the cell values in the pixel footprint; average the cell colours; area-weighted.
- Implemented: nearest cell at the pixel centre, no interpolation, then the colour map. The result differs (aliasing versus smoothing) between the readings, and the text allows all of them. Not stated: whether the variable `elevation` is continuous (no `x-ogc-variableType` is present in the cases).
- NODATA (-9999 in the ASCII grid) and cells outside the grid extent: transparent (white background shows). The text never says what a cell without data looks like. Also undefined: the ESRI ASCII grid origin (`xllcorner` = lower-left corner of the lower-left cell, not its centre): I used the corner reading, since the header says "corner".

### A10. colorMap interpolation
- `/req/coverage/color-map` "interpolating between the colors of the two closest entries"; `/rec/coverage/map-interpolation` and its NOTE: method not specified; `/per/coverage/linear-light` permits linear light.
- Implemented: linear interpolation of the sRGB components in sRGB space (not linear light), the colour of the first / last entry outside the range, exact entries take their own colour, breaks (two equal values) handled but not used in the cases. Linear light would give visibly different mid tones in cases 09-11; this is a choice the text leaves open.
- The colours are written `"#rrggbb"`: 8-bit integers. Map between colour component (0-1 in the UML text) and 0-255 (JSON schema `colorComponent0to255`): the JSON schema says 0-255, `clause 8` says "red, green and blue components ... sRGB" without a range; I used the schema.

### A11. Random dot fill (cases 16-18)
- `/req/random-dot-fills/density`: "dots of one pixel placed at random, ... covering the `density` fraction of the area". Not defined: pixel of the map (output) or of the supersampled canvas; whether coverage means expected value or exact count; random generator; whether overlapping dots count; anchoring.
- Implemented: each output pixel of the map is set independently with probability `density` (numpy `default_rng(12345)` over the whole map), and the polygon mask (at 4x) selects it, so the dot is one output pixel (a 4 x 4 block of the supersampled canvas). This makes the coverage of a polygon approximately `density` (expected value) but with sampling noise and with partially covered edge pixels drawn as partial dots. `/rec/random-dot-fills/same-dots` is met only for the full map, not tiled. The "tile of 256 x 256" NOTE was not used.
- Also: the dots are drawn in the colour and `opacity` of the Fill; the 0.5 px stroke is drawn after the fill (`/req/vector/stroke`).

### A12. Stipple fill (cases 19-21)
- `/req/stipple-fills/stipple`: bit layout given (top row first, MSB leftmost). Open: "Where the bitmask is anchored on the map is left to the Renderer" (NOTE). I anchored the 32 x 32 tile at the top-left corner of the map image, one bit per output pixel (not per supersampled pixel). Case 19 (0x88888888 every fourth row) and case 21 (a diagonal) depend on this anchoring and on the tile being 1 bit = 1 output pixel (the text says "one pixel for each bit": pixel of the map).
- The row array order: "the top row first". Taken literally.
- Stipple fill and `randomDots` on the same polygon: neither case combines them.

### A13. Casing, centerline (case 02)
- `/req/casing/casing`: "extends the `width` of the casing beyond each side of the main stroke, for a total width of the main stroke's `width` plus twice the casing's `width`". Implemented exactly. Casing colour defaults black, `cap` of the casing = cap of the main stroke when absent (`/req/vector/stroke-cap`).
- Dash and casing: the casing is drawn solid (it has no `dashPattern`; `StrokeStyling` has no dash property in the class table, even though the case-02 railway casing has none). The text does not say whether the casing follows the main stroke's dash pattern; I drew it solid, which is what gives the railway its dark line with white dashes.
- A casing of width 0 draws nothing ("`width` 0 (no casing)").
- Order inside a group: all casings before all main strokes of the group (`/req/casing/casing` "casings of all features with the same `zOrder` beneath the main strokes of all those features"). Because of A2/A3 the casings of different layers or different opacity groups are not merged.

### A14. Dashes (cases 01, 02)
- `/req/dashes/dash-pattern`: lengths in pixels. Open: odd-length arrays (SVG duplicates the array; the text says nothing: I duplicated), dash caps (each dash is a separate stroke piece and takes the stroke's `cap`; case uses `butt`), whether the dash pattern runs through the casing (no), dashes at line vertices ("continuing it across the vertices of that line": implemented as a continuous arc-length pattern along each LineString; for rings of polygons, one pattern from the ring's first vertex).
- `dashOffset` default 0.

### A15. Caps and joins
- Case 01 uses `butt` on all outer lines and the default (round) on the inner lines of roads. `/req/vector/stroke-cap`: round caps by default: implemented, joins always round (`/req/vector/stroke`).
- Polygon outlines are closed rings: no caps. Not stated in the text. A line that is closed (first = last vertex) is still an open LineString for caps; I draw the caps for it (matters only with butt/square caps).

### A16. Units
- `/req/vector/units` lists pixel, millimeter, centimeter, inch, point, em, percentage, meter, foot, but the JSON schema `unitValue` uses the keys `px mm cm inch pt em pc m ft`. `pc` ("percentage") has no defined base for most properties (it is only defined for `hotSpot`). Implemented: mm, cm, inch, pt via 0.28 mm per pixel; m, ft via the ground resolution (metres per pixel). `em`: the font size in effect, 12 pt default.
- A bare number means pixels (also for `fontOutline.size` = pixels: "in pixels").
- `Font.size` and `fontOutline.size` in the cases are bare numbers: font size 8 = 8 px per em (`/req/vector/fonts`: "in pixels when no unit is given"). The default font size when none is given is 12 pt = 15.12 px (`/req/vector/font-inheritance`).

### A17. Text drawing: metrics
- `/req/vector/text`: "`top` the top of the font's ascent, `bottom` the bottom of its descent, and `middle` the point halfway between them". "Ascent" and "descent" of the font are font-file metrics (hhea / OS/2 values differ: typographic versus Windows metrics). I used Pillow/FreeType `getmetrics()` of Arial (ascent 0.905 em, descent 0.212 em). The text does not name which table; a different choice shifts a "middle" aligned label by up to 1 px at 8 px size. Related: whether line height or the glyph extent is used for `top`.
- Face names: `face` "Arial" maps to `C:/Windows/Fonts/arial.ttf` (`arialbd.ttf` for bold). The text does not define font matching, fallbacks, or the default face (when `face` is unset I use Arial, the default colour black, default opacity 1, none of which is given).
- Kerning and hinting are not specified: curved text is laid out glyph by glyph without kerning; straight text uses Pillow basic layout (no kerning with the basic layout engine).
- Text outline (cases 12-15): `/req/font-outlines/size` "extending outward from the glyph contours by the thickness specified by the `size` property, in pixels". Implemented as FreeType stroking of the glyph with `stroke_width` = 3 px (round joins, an assumption: the text says nothing about outline joins), drawn first, beneath all glyphs of the label (`/req/font-outlines/outline`: "beneath the glyphs themselves"). For several glyphs of one label all outlines are drawn before all glyph fills so an outline never covers the neighbouring glyph. The outline colour is "white" (a name, see A19).

### A18. Labels along lines (cases 12-15)
The text under-specifies the placement algorithm; the following are my choices.
- Joining: lines of one data layer with the same label text are merged with `shapely.linemerge` where they meet at end points (`/req/labels/line`). Case 12: Road 2618 is one feature plus a closed loop; Road 6 is split. Features with the same text but not meeting stay separate pieces. Not specified: the tolerance for "meet at end points" (I use exact coordinate equality), and whether features with the same text from different rules join (key = layer + text).
- Clipping: a label must lie fully inside the map (`NOTE`: "Whether labels that would extend beyond the edges of the map are placed is left to the Renderer"). Implementation: lines are clipped to the map rectangle first; a label is placed only where its whole outline is inside the map; so no label is cut by the edge.
- Number and position of repetitions: `/req/labels/placement` says distance between repetitions is "at least `minSpacing` and, where space allows, at most `maxSpacing`", measured "between their bounds (the gap between them)". Neither case has `maxSpacing`. Readings: one label per line; as many as fit with gap = `minSpacing`; with a larger gap. Implemented: gap exactly `minSpacing`, as many labels as fit in each visible piece, the group centred on the piece (so the first label is not at the start of the line). When `minSpacing` is absent: one label per piece. `maxSpacing` is ignored (no case needs it).
- Distance measured along the line for repetitions on the same piece; for repetitions on different pieces of the same text (after clipping or a loop), the Euclidean distance between the label shapes must be at least `minSpacing` (shortest distance on the map). Implemented as written. Collision test along a single piece uses the shape intersection only; the along-line gap is guaranteed by construction (equal pitch), unless a label was shifted (see next).
- Collision: labels are placed by decreasing `priority` (default 0, not defined by the text; `TODO(review)` in the text asks whether higher means more important, so I assumed higher first), then layer, then feature order. A label that intersects an already placed label (the union of its glyph boxes plus 0.5 px, not including the outline) is shifted along the line in steps of 4 px up to +-60 px; if it never fits it is omitted (`/rec/labels/overlap`: "SHOULD omit labels which cannot be placed without overlapping other labels"). The shifting is my invention.
- Lines shorter than the label: omitted (`/rec/labels/line`).
- Direction: each piece is oriented so that it reads left to right (end x >= start x; for a vertical line, downwards). The spec says "reads from left to right and is never upside down, whatever the direction": for a curved line that runs both ways (a line whose start is left of its end but which doubles back) a part of the text can still be steep or nearly upside down; I decide by the chord of the whole piece, not per label. That is why some labels in case 12 near the winding Road 6 are rotated steeply. The alternatives: decide per label from the chord of the label's own span (probably better): not done.
- Bend limit: left to the Renderer (NOTE); I do not limit it, so labels on tight bends show glyphs overlapping inside the bend (visible at the left edge of case 12).
- `curvesWithLine: true`: each glyph is placed at the arc-length centre of its advance, rotated by the chord of its own advance, with the baseline at the distance given by the alignment below the line (y positive downwards = towards the bottom of the label). `curvesWithLine: false`: the whole text is straight, rotated by the direction of the line segment that contains the text's middle (this is my reading of "turned to the direction of the line at the middle of the text"; a longer chord would give a different angle on a winding line).
- Reference point of a label: "with the `x` of each element's `position` measured along the line". The text does not say where on the line the label's own origin is. Implemented: the union of the bounds of all elements along the line is the label's extent; the extent is put where the pitch grid says; the origin is then `extent start - min(x)`. For the single centred text of cases 12/13 the origin is the text centre; for cases 14/15 (dot at 0, text starting at x = 7) the dot is at the origin.
- Vertical placement: `y` of `position` is perpendicular to the line, positive towards the bottom of the label (`/req/labels/line`); `alignment` "middle" centres the font box (ascent+descent) on the line.
- `alternate: true` (case 15): each repetition holds one element, taken in turn, starting again with the first: dot, text, dot, text ... The first element goes where? I centre the whole sequence on the piece, with gaps of `minSpacing` between the bounds of consecutive elements. The number of repetitions is "as many as fit". A Dot and the text that follows are separate repetitions, so the distance between them is 40 px, while with `alternate: false` (case 14) they are next to each other.
- Dot in a label: a circle with its centre on the line shifted by `position`. Not drawn for lines shorter than the element.
- Labels are drawn after all passes of all layers, on top (`/req/labels/label`), not affected by the symbolizer `opacity` (NOTE).
- Which features' labels are considered: the cascade at pass (0, 0). Visible features only (a feature with `visibility: false` has no label: assumed, the text does not say).
- Features with a label whose geometry is not a line: placed horizontally at the point or the centroid, no case needs it.

### A19. Colour names
- The JSON schema lists `webColorName` values (e.g. "white") but no RGB values. I used Pillow's CSS colour table (`ImageColor.getrgb`), case-insensitive. The text never says which table defines the names, nor whether they are case-insensitive (the schema is camelCase).

### A20. `visibility`, `opacity`, `zOrder` as expressions and NULL
- Handled with `/req/parameter-values/null` (numeric NULL = 0, boolean NULL = false). The style of case 01 uses `?:` with `{ "property": "tunnel" } = true`. `tunnel` is a JSON boolean, `true` literal is a JSON boolean. For `zOrder` a non-integer result (e.g. 4.5): rounded to the nearest integer; the text says integer but `zOrder` expressions can return reals.

### A21. Visualization time, `viz.date`
- Not used by any rule in the cases; the `validDate` property of features and the `timeInterval` of the view are never used for filtering. The text does not say features outside the visualization time are hidden, and no requirement links a property to time. I do not filter. I only provide `viz.date` etc. as ISO strings (not as a Date/Month instance with `year`/`month`/`day`).

### A22. `viz.sd`, `pixelSize_mm`, `scaleDenominator`
- `viz.sd` = `scaleDenominator` of the view. Not used by any case. Scale and bbox are consistent with 0.28 mm in all cases (checked), so no conflict arises.

### A23. Order of rules and of fields inside `stylingRules`: "later rules override earlier ones" (core) versus "the same as top-level rules with the same selector": clear. One gap: the root rule `dataLayer.type = vector` in cases 07/08 sets only `marker`; the root rule for layers sets `visibility: false`: later rules for the same layer override it only where their selectors match (as implemented).

## Contradictions and undefined terms noticed
- `/req/core/z-order` says the order is by increasing zOrder but does not say what happens inside a zOrder; Annex C says so itself. The painter's algorithm that fills the gap is inside a comment block (`////`) in both `clause_7_core.adoc` and the annex, and the two comments differ (clause 7 has "(if applicable, for each built-in Casing pass:)", Annex C has "For each built-in Casing pass: For each feature pass"), while the normative NOTE of `/req/vector/marker` gives a third description (phases of all features).
- Clause 7 default values give `zOrder` default 1, but a zOrder of an expression may be 0 or negative; nothing about negative values (I sort by integer, so negative first).
- `Font` has `underline`, `color`, `opacity` in the UML (clause 8) but the Font table lists only `face`, `size`, `bold`, `italic`; the schema has them. Used: `color`, `opacity`, `outline`; not `underline` (not stated how to draw it).
- Clause 8 `TextAlignment` table names the members `horzAlignment`/`vertAlignment`, `/req/vector/text` and the JSON schema use `horizontal`/`vertical`; the cases use the array form `["center","middle"]`, which the clause 8 table does not mention (only the schema does).
- `graphicSize`/`GraphicalUnit` list `percent`, `screenInches`, `screenCM`, `screenMM`, `feet`, `meters`, `pixels`, `points` (UML) but `/req/vector/units` and the schema use other names (`pc`, `ft`, `m`, `px`, `pt`, `mm`, `cm`, `inch`, `em`). I implemented the schema names.
- Dot: `size`/`color` are "the same values as" `stroke.width`/`stroke.color`: both exist, and the schema forbids both together. A Dot's stroke (if given) is not drawn as an outline in my implementation (only `size`, `color`; the stroke `width` is taken as the size when `size` is missing).
- Annex C text for case 01 says "the outer line of a road stops square where the road changes level, under the round end of its inner line"; this depends on drawing order inside a pass and on equal-zOrder ordering (A2): the white inner line of a lower-level road is not covered by a higher-level road's outer line, since the levels are separate passes.
- The abbreviated names `unitValue` / `UnitPoint` are used in the schema but `UnitValue` is not defined in the clauses I read.
- `Symbolizer.font` exists (`/req/vector/font-inheritance`); the cases use only per-Text fonts.

## Per-case results

| Case | What my renderer draws (sizes in output pixels) |
|---|---|
| case-01 | Oslo roads and railways in 4 viz passes per z_order level (passes -16..64 probed, 0..11 used). Outer road lines 4.5-9 px butt, white railway-bridge line 6 px, railway 3 px dark with 1.5 px white dashes 5/5 px, inner lines 3-7.5 px round cap. Tunnels at opacity 0.4 (group composite). No fills, no markers, no text. |
| case-02 | Same area with casings: roads 3-7.5 px fill + 0.75 px casing each side; railway 1.5 px white dashed 5/5 over a 3 px dark casing; bridge railways drawn in feature pass -1 as 6 px white with a 1 px casing at zOrder 3z, railways 3z+1, roads 3z+2. Tunnels 0.4. |
| case-03 | Height-above-river grid (4 m cells, 7 m per pixel) as a 9-stop sRGB-interpolated colour map, nearest cell per pixel, NODATA transparent (white). |
| case-04 | Landcover polygons: fill (236,233,224), 0.5 px stroke (201,196,184); forests green (94,143,82). No markers. |
| case-05 | As case 04, plus forests with area < 50000 yellow (232,200,106) (nested rule). |
| case-06 | As case 05 but the small-area rule is a sibling and overrides colour of every polygon with area < 50000 (not only forests). |
| case-07 | Only lakes with area > 20000 filled pale blue (226,237,244) with no stroke; only the marked path (red 1 px line); marker null so the hut is not drawn. |
| case-08 | As case 07 plus the marker: a white 7 px dot under a red 4.5 px dot at each vertex of the marked path, at the lake centroid and at the hut point. |
| case-09 | Elevation grid (50 m cells, 150 m per pixel), 2-stop colour map 500 m green to 2100 m off-white, nearest cell. |
| case-10 | Same grid, 3-stop map. |
| case-11 | Same grid, 5-stop map. |
| case-12 | Roads of class european, national, county as 2 px red lines (208,72,58); label "Road N" (Arial bold 8 px, red, 3 px white outline), centred on the line, curved with the line, joined per road number, gaps of 80 px between labels. |
| case-13 | As case 12 with `curvesWithLine: false`: each label straight, rotated to the local direction at its middle. |
| case-14 | Red 2 px roads; label = 7 px red dot plus text starting 7 px along the line (Arial bold 8 px, 3 px white outline), repeated with at least 40 px gap; all elements together. |
| case-15 | As case 14 with `alternate: true`: dot, text, dot, text ... in turn along the road, each 40 px or more apart. |
| case-16 | Forest polygons: 1 px random dots, probability 0.1 per pixel, colour (94,143,82), seed 12345, plus 0.5 px stroke of the same colour; other classes hidden. |
| case-17 | As case 16, density 0.3. |
| case-18 | As case 16, density 0.6. |
| case-19 | Forest stipple, 32 x 32 bit tile anchored at the map's top-left pixel (one set pixel in every 4 columns, every 4th row), 0.5 px stroke. |
| case-20 | Forest stipple checkerboard of single pixels, 0.5 px stroke. |
| case-21 | Forest stipple diagonal lines (bits 1000/0100/0010/0001 repeating), 0.5 px stroke. |

## Files read outside this folder

None. (Notes for completeness: the renderer loads the Windows system fonts `C:/Windows/Fonts/arial.ttf` and `arialbd.ttf` through Pillow, as the README allows, and Pillow's built-in CSS colour table. One Bash output of my own `cat` of files inside this folder was truncated by the tool and saved by the harness to a tool-results file outside the folder; I did not open that file.)
