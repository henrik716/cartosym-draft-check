# Notes: rendering the 21 cases from the text of CartoSym 2.0 Part 1 (draft)

The renderer is in `renderer/`: `render.py` is the main program, with `expr.py` for expressions, `raster.py` for coverage masks and compositing, and `text.py` for glyphs. Run it with `uv run --no-project --with numpy --with pillow python renderer/render.py`. It reads `style.cs.json`, the data and `view-1.json` of each case and writes `out/<case>-1.png` at the view's size. All 21 cases render. The only libraries are numpy and Pillow, plus the Arial fonts in `C:/Windows/Fonts`.

Common conventions in the renderer (my choices, not from the text):

- Map pixel (i, j) has its centre at (i + 0.5, j + 0.5). The top-left corner of the map is (minx, maxy) of `bbox`.
- Vector edges are anti-aliased by area or distance coverage. Strokes use an analytic distance to segments, polygons a 4 × 4 supersampled fill. Colours are composited "over" in sRGB with 8-bit output.
- A bare number for a uom-qualified length is in pixels, as clause 8 says: "The portrayal unit "pixel" is the default unit of measure". Units: pt = 25.4/72 mm, mm = 1/0.28 px, m = 1000 / (scaleDenominator × 0.28) px.

Each entry below gives: where the gap is (requirement or clause), the words that leave it open, the readings I considered, what I implemented, and the words I relied on. The entries are roughly in order of how much they change the image.

---

## A. Passes and drawing order

### A1. Which visualization passes are rendered (cases 01, 02)

- **Where:** clause 7, "Visualization pass", and "Rendering Order" (table *Cartographic Symbology Visual Ordering Constructs*).
- **Words:** "`pass` | Current visualization rendering pass | integer"; "A later pass will only begin after all data layers and their features / coverage cells have been rendered with the symbolizers set for earlier visualization passes." The table says "Render all selected geometry features / coverage cells of data layers more than once with different symbolization".
- **Open:** the text never says which pass numbers a Renderer runs, where it starts or where it stops. Case 01 compares `viz.pass` with `4 * z_order + k`, an expression of feature properties, so the passes in use are only known by evaluating it for the data.
- **Readings:**
  - (a) Only pass 0 unless the Renderer is configured otherwise. Case 01 would then draw only the tunnel outer lines.
  - (b) Passes 0 … N, with N taken from literals in the style.
  - (c) Every integer value that any expression compared with `viz.pass` takes for any feature, plus 0, in increasing order.
- **Implemented:** (c). The renderer finds every `=` comparison with `viz.pass` in the style and evaluates the other operand for every feature. Case 01 gets passes 0 to 11; every other case gets pass 0.
- **Relied on:** "A later pass will only begin after …", which implies that passes are ordered by increasing number, and Annex C: "Each `z_order` level is drawn in four visualization passes … so that each level is drawn whole after the levels below it".
- **Not defined:** the value of `viz.pass` for a Renderer that runs a single pass. I used 0.

### A2. Which feature passes are rendered, and negative passes (case 02)

- **Where:** clause 8, Feature class (`pass` | Current rendering pass for the same feature | integer), and clause 7, Rendering Order.
- **Words:** "Render feature geometry / coverage cell more than once potentially with different symbolization before rendering next data point."
- **Open:** the same problem as A1. Case 02 uses `feature.pass = -1`, and nothing says that negative passes exist or that they come before pass 0.
- **Implemented:** the same discovery as A1, giving feature passes {-1, 0} in increasing order.
- **Relied on:** Annex C: "The railway bridges get a wider white line with a dark casing in feature pass -1, before the railway itself is drawn in pass 0."

### A3. Is a feature drawn in a feature pass that none of its selectors mention? (case 02)

- **Where:** /req/core/selector and /req/core/symbolizer, together with feature passes.
- **Words:** "A Renderer SHALL support applying the Symbolizer of a StylingRule to a feature … only if the rule has no `selector` or if its `selector` evaluates to true". Annex C: "only the railway bridges need a pass of their own".
- **Open:** in feature pass -1 every road and railway of case 02 is still selected by the rules that don't test `feature.pass`, so on a literal reading each one is drawn twice: once in pass -1 and once in pass 0. Annex C suggests that only the bridges are drawn in pass -1.
- **Readings:**
  - (a) Literal: draw every visible feature in every pass.
  - (b) In a pass other than 0, draw a feature only if a selector mentioning `feature.pass` selected it.
  - (c) The literal reading, but draw a feature only once when its resolved Symbolizer in a later pass is identical to one already drawn for it in the same visualization pass.
- **Implemented:** (c). Under (a), the duplicate strokes would differ only at anti-aliased edges, and through the tunnel opacity.
- **Relied on:** the literal selector rule, and the Annex C description of the result.

### A4. zOrder of the same feature in different feature passes (case 02)

- **Where:** /req/core/z-order and clause 7, Rendering Order.
- **Words:** "portraying features and coverage cells of a single rendering pass in increasing order of their resolved `zOrder`". The table describes a feature pass as rendering the feature "more than once … before rendering next data point".
- **Open:** a railway bridge has `zOrder` 6 in feature pass -1 and 7 in pass 0. The words "before rendering next data point" say that both passes of a feature are drawn back to back, while `zOrder` says that they are sorted apart. Is "a single rendering pass" a visualization pass or a feature pass?
- **Readings:**
  - (a) Feature passes are nested inside `zOrder`: each (feature, feature pass) is a draw item, sorted by its own `zOrder`.
  - (b) `zOrder` sorts features, and all feature passes of a feature are drawn together. This needs a single `zOrder` per feature, which is undefined when the passes disagree.
- **Implemented:** (a).
- **Relied on:** Annex C: "So each `z_order` level takes three `zOrder` values: the white line of the railway bridges, in feature pass -1, then the railways, then the roads." This only works under (a). The painter's algorithm in clause 7 and Annex C, which puts zOrder outside feature passes, is in a `////` comment block, so it is not part of the published text. I didn't treat it as normative, but it agrees with (a).

### A5. Do fills, strokes and markers of one zOrder span all data layers? (cases 07, 08)

- **Where:** /req/vector/stroke part 5, /req/vector/marker part 3, /req/casing/casing part 4, /req/casing/center part 3, and the NOTE after /req/vector/marker.
- **Words:** "drawing, within a single visualization pass, the strokes of all features with the same `zOrder` on top of the fills of all those features"; "the markers of all features with the same `zOrder` on top of the fills and strokes of all those features".
- **Open:** "all features" could mean all features of a data layer, or all features of every data layer. The commented painter's algorithm has "For each data layer" inside "For each distinct zOrder", and /rec/core/opacity-together speaks of "all features of a data layer with the same `zOrder`".
- **Readings:**
  - (a) Across layers: all fills of all layers with zOrder z, then all casings, strokes, centre lines and markers.
  - (b) Per layer: within zOrder z, each layer drawn completely (fill … marker) before the next.
- **Implemented:** (a), because the requirement says "all features" without "of a data layer". Within a stage, items follow layer order (`view-1.json`), then feature order in the file, then feature pass.
- **Effect:** in case 08, the lake's centroid marker (Landcover) is drawn after the path's stroke (Roads). Under (b) it would be drawn before it. Here they don't overlap, so the image is the same, but in general the two readings differ.

### A6. Order of features with the same zOrder

- **Where:** /req/core/z-order.
- **Words:** Annex C: "as <<req-core-z-order>> doesn't order features with the same `zOrder`".
- **Implemented:** layer order from `view-1.json`, then the order of features in the GeoJSON file.
- **Relied on:** the `layers` "in drawing order" of `view-1.json`. This is outside the standard.

### A7. How Symbolizer `opacity` is applied (cases 01, 02: tunnels at 0.4)

- **Where:** /req/core/opacity, /rec/core/opacity-together and the NOTE after it.
- **Words:** "applying the resolved `opacity` property by multiplying it with the opacity of the fill, the stroke, the graphics of markers"; SHOULD apply them "together … either for each feature or for all features of a data layer with the same `zOrder` drawn at once"; NOTE: "Which of these to recommend is still under consideration."
- **Open:**
  - Per feature or per group?
  - Are casings and centre lines part of "the stroke"? They aren't listed.
  - In what order are groups with different opacities drawn within one zOrder?
- **Readings:**
  - (a) Multiply each paint operation's alpha, so overlapping parts show through.
  - (b) Group per feature.
  - (c) Group per layer and zOrder.
- **Implemented:** a variant of (c). Within one visualization pass and one zOrder, all items with the same opacity value, across layers, are drawn (fills, casings, strokes, centre lines, markers in stage order) into an offscreen layer, which is then composited once with that opacity. Casings and centre lines are included as part of the stroke. Groups within one zOrder are composited in order of first appearance; in these cases no zOrder mixes opacities.
- **Effect:**
  - In case 01, a tunnel's outer line (pass 0) and inner line (pass 3) are composited separately at 0.4, so the inner line shows over a faded outer line.
  - In case 02, the casing and main stroke of a tunnel are composited together at 0.4, so case 02's tunnels look paler than case 01's.
  - Under (a), the casing would show through the main stroke.

### A8. Labels and visualization or feature passes

- **Where:** /req/labels/label.
- **Words:** "drawing the graphical elements of the labels as a separate pass on top of all styled vector features and coverages".
- **Open:** a feature can resolve a different `label` in each visualization or feature pass.
- **Implemented:** label candidates are collected from every pass, with identical labels of the same feature kept once, and placed after the last visualization pass. No label case uses passes.

## B. Strokes

### B1. Strokes thinner than a pixel (cases 04–06, 16–21: 0.5 px)

- **Where:** /req/vector/stroke.
- **Open:** nothing says how a width below one pixel is drawn. Aliased, it would be either invisible or 1 px fully opaque. Anti-aliased, the result depends on the filter.
- **Implemented:** coverage from the distance to the line, with a minimum width of 1 px whose alpha is scaled by width / 1 px. A 0.5 px line is therefore a 1 px line at alpha 0.5. Two implementations can differ in brightness here.

### B2. Casing of a dashed stroke (case 02 railways)

- **Where:** /req/casing/casing and /req/dashes/dash-pattern.
- **Words:** "drawing the casing of a stroke along the same geometry as the stroke, using the StrokeStyling specified by the `casing` property". `dashPattern` is a property of Stroke, not of StrokeStyling.
- **Readings:**
  - (a) The casing is solid.
  - (b) The casing is dashed with the main stroke.
- **Implemented:** (a). The railway becomes a continuous 3 px slate line with white dashes, as Annex C describes: "Thin slate line with white dashes".

### B3. Caps of dashes

- **Where:** /req/vector/stroke-cap, /req/dashes/dash-pattern.
- **Open:** whether each dash gets the line's cap, as `stroke-linecap` does in SVG, which /req/vector/stroke-cap cites.
- **Implemented:** each dash is drawn as its own open line with the cap. All dashed strokes in the cases use `cap: butt`, so this is not visible.

### B4. Which rings of a polygon are stroked (cases 04–06, 16–21)

- **Where:** clause 8, Strokes.
- **Words:** "drawing an outline (e.g., for linear geometries or the exterior of a polygon geometry)".
- **Open:** whether the rings of holes are stroked. The Landcover polygons have many holes, and adjacent polygons share edges.
- **Implemented:** every ring, exterior and interior, is stroked. Rings are closed, so they have no caps and use round joins all round.

### B5. Stroke and fill on points; fill on lines

- **Where:** /req/core/symbolizer with the default Stroke and Fill.
- **Open:** in case 07 and 08 the Huts layer has the default stroke and fill. The text doesn't say that a point draws nothing for them.
- **Implemented:** points get only markers, lines only strokes and markers, polygons fill, stroke and marker.

### B6. Main stroke with round caps over a casing with butt caps (case 02 roads)

- **Where:** /req/vector/stroke-cap part 4.
- **Words:** "drawing the casing and the center line of a stroke … with the cap of the main stroke when their own StrokeStyling has no `cap` property".
- **Implemented:** the roads set `casing.cap: butt` and no main cap, so the main stroke is round and the casing butt. The main stroke's round end sticks out past the casing by half its width. This is what Annex C describes for example 12.

### B7. Joins

/req/vector/stroke requires round joins, and that is what is implemented. It is clear.

## C. Markers

### C1. The order of marker elements over several positions (case 08: path vertices close together)

- **Where:** /req/vector/marker.
- **Words:** "drawing the graphical elements of a marker at the points of vector geometry (for points and line strings) and at the centroid of polygons".
- **Readings:**
  - (a) Position-major: the whole marker (white Dot, then red Dot) at vertex 1, then at vertex 2, …
  - (b) Element-major: all white Dots, then all red Dots.
- **Effect:** where vertices are closer than about 6 px, (a) lets a later white Dot cut into an earlier red Dot.
- **Implemented:** (a), so the marker is one symbol stamped at each point.

### C2. The centroid of a polygon (case 08 lake)

- **Where:** /req/vector/marker.
- **Words:** "at the centroid of polygons".
- **Open:** "centroid" is not defined: area centroid, mean of vertices, or a point inside? It is also unclear whether holes count.
- **Implemented:** the area-weighted centroid of the exterior minus the holes, computed in pixel coordinates.

### C3. The Dot hairline outline

/per/vector/dot-outline is a MAY. I don't use it: no case draws a default white Dot.

### C4. Markers on line vertices

- **Words:** clause 7 NOTE: "draws a Dot at each point, at each vertex of a line and at the centroid of each polygon".
- **Implemented:** every vertex, including both end points. In case 08 the marked path has 72 vertices, and those inside the map each get a marker.

## D. Pattern fills

### D1. Random dots (cases 16–18)

- **Where:** /req/random-dot-fills/density, /rec/random-dot-fills/same-dots and the NOTE after it.
- **Words:** "dots of one pixel placed at random … covering the `density` fraction of the area, without painting the area between the dots".
- **Open:**
  - the random generator and seed
  - whether density is exact per tile or a probability per pixel
  - anchoring
  - what happens at polygon edges
- **Implemented:**
  - One 256 × 256 tile with exactly round(density × 65536) distinct pixels, drawn by numpy's default_rng with seed 20261114, repeated from the map's top-left pixel. This follows the NOTE: "repeat one tile of dots placed at random with a fixed seed, for example of 256 × 256 pixels".
  - Each dot is multiplied by the polygon's anti-aliased coverage and painted in the fill colour and opacity.
  - No solid fill is drawn under the dots.
- **Effect:** two independent implementations can only agree on the density, never on the dots.

### D2. Stipple anchor (cases 19–21)

- **Words:** NOTE: "Where the bitmask is anchored on the map is left to the Renderer."
- **Implemented:** bit (row 0, most significant bit) at map pixel (0, 0), the pattern repeated every 32 pixels. Bit ordering follows /req/stipple-fills/stipple ("the top row first, with the most significant bit of each integer as the leftmost bit"). Pixels at polygon edges are painted with the polygon's anti-aliased coverage.
- **Effect:** another anchor shifts the pattern, which is visible in all three cases.

### D3. A patterned fill replacing the solid fill

- **Implemented:** "without painting the area between the dots" and "without painting the pixels of the bits that are not set" are read as: no solid colour under the pattern. Within the forest only the dots or bits are painted, and white shows between them.

## E. Labels (cases 12–15)

### E1. Font size and metrics

- **Where:** /req/vector/fonts and /req/vector/text.
- **Words:** "a uom-qualified `size` (in pixels when no unit is given …)"; `top` is "the top of the font's ascent", `bottom` "the bottom of its descent", `middle` "the point halfway between them".
- **Open:**
  - What measure of the font is `size`: the em, the cap height, or the line height?
  - Which ascent and descent: hhea, OS/2 typo, or OS/2 win?
- **Implemented:** `size` is the em size, so 8 → an 8 px em. Ascent and descent are FreeType's (as Pillow reports them, at 4× supersampling): Arial Bold at 8 px has ascent 7.25 px and descent 1.75 px. `middle` therefore puts the baseline 2.75 px below the line.

### E2. Font outline

- **Where:** /req/font-outlines/size and /req/font-outlines/outline.
- **Words:** "extending outward from the glyph contours by the thickness specified by the `size` property, in pixels"; "beneath the glyphs themselves".
- **Open:** the outline's join and miter style. It is also unclear whether "beneath the glyphs" covers only the same Text element or the whole label.
- **Implemented:** FreeType's stroker through Pillow (`stroke_width` = 3 px, round), drawn for all glyphs of a Text element before its fills. Opacity defaults to 1.

### E3. How many repetitions, and where along the line (minSpacing without maxSpacing)

- **Where:** /req/labels/placement part 3.
- **Words:** "repeating a label so that the distance between repetitions of that label is at least `minSpacing` and, where space allows, at most `maxSpacing`".
- **Open:**
  - Without `maxSpacing` there is no upper limit, so a single label satisfies the requirement as well as a densely packed row.
  - Nothing says where the first repetition goes: line start, middle, or a fixed offset.
- **Readings:** one label at the middle; as many as fit; one per minSpacing + label length …
- **Implemented:**
  - As many repetitions as fit in each part of the joined line that lies inside the map, separated by exactly `minSpacing`, with the row centred on that part.
  - A repetition that collides or bends too much (E5) may slide by up to max(minSpacing/2, 10) px, as long as it stays at least `minSpacing` from the previous one.
  - Two repetitions on different joined lines must also be at least `minSpacing` apart on the map, measured between corners of their boxes.
- **Effect:** this choice decides the number and position of every label in cases 12–15. Other readings give a completely different image.

### E4. Labels at the edge of the map

- **Words:** NOTE: "Whether labels that would extend beyond the edges of the map are placed is left to the Renderer".
- **Implemented:** only labels entirely inside the map are drawn.

### E5. Sharp bends for `curvesWithLine: true` (case 12)

- **Words:** NOTE: "How sharp a bend a label along a line may follow is left to the Renderer."
- **Implemented:** a repetition is rejected (or slid, as in E3) if two neighbouring glyphs differ in direction by more than 45°. Each glyph's direction is the chord of the line over the glyph's advance, and the glyph's advance centre sits on the line at its arc length.
- **Effect:** the hairpins of county road 2618 in case 12 would otherwise get unreadable labels.

### E6. "Reads from left to right and is never upside down"

- **Where:** /req/labels/line part 4.
- **Open:** whether the direction is measured at the middle, along the chord, or for each glyph. Also how a vertical line reads.
- **Implemented:**
  - For curved text, the chord from the start to the end of the label decides: if it points left, the line is reversed for that label.
  - For straight text, the line direction at the middle of the label decides.
  - A vertical line reads bottom to top.

### E7. Straight text along a line (case 13)

- **Words:** "turned to the direction of the line at the middle of the text".
- **Implemented:** the exact segment direction at the arc length of the text's middle, so a vertex just there decides the angle.

### E8. Joining lines before labelling (case 12: two features of road 2618)

- **Where:** /req/labels/line part 5.
- **Words:** "joining … the line geometries of a data layer that have the same label and meet at their end points".
- **Open:** the tolerance for "meet", and the order of joins where three or more ends meet.
- **Implemented:** exact coordinates (tolerance 1e-6 m), joined greedily in file order.

### E9. "Same content"

- **Where:** /req/labels/placement part 4.
- **Words:** "all labels with the same content from the same data layer".
- **Open:** content could mean the text, or the whole label (elements, fonts, placement).
- **Implemented:** the whole resolved label definition must be identical.

### E10. "Bounds" of a repetition

- **Words:** "measuring the distance between two repetitions between their bounds".
- **Open:** whether the bounds include the font outline and the Dot.
- **Implemented:** the boxes include the outline (3 px) and the Dot.

### E11. `alternate: true` (case 15)

- **Where:** /req/labels/line part 7.
- **Words:** "one at each repetition, in the order of the elements and starting again with the first after the last, each element placed by its own `position`".
- **Open:**
  - whether the cycle restarts on each joined line or on each visible part of it
  - whether a slot left out because of a collision still advances the cycle
  - the "bounds" of a Text that keeps its `position: 7 0` when alone
- **Implemented:** the cycle starts with the Dot on each visible part of each joined line, and a left-out slot still advances it. The Text alone keeps its x offset of 7 px from its anchor.

### E12. `concatenate('Road ', number)` with an integer property

- **Where:** clause 15, `concatenate(string a, string b) string`, and /req/text-manipulation/concatenate.
- **Open:** `number` is an integer (2618, 6, 2614), and nothing says how a number becomes a string.
- **Implemented:** the decimal form without a fraction, giving "Road 2618".

### E13. Overlaps and priority

- **Implemented:** /rec/labels/overlap. A label is omitted if its glyph boxes (with the outline), rotated, overlap any label already placed. `priority` is not set, so labels are placed in feature order. Labels don't avoid the lines.

## F. Coverages (cases 03, 09–11)

### F1. Cells smaller than pixels

- **Where:** /req/coverage/single-channel and /per/coverage/interpolation.
- **Words:** "portraying each coverage cell over the area of that cell"; "MAY portray a coverage from overviews … that combine several cells, for example where one pixel of the map covers several cells".
- **Open:** in case 09–11, one map pixel (150 m) covers 3 × 3 cells (50 m), and in case 03 one pixel (7 m) covers about 1.75 × 1.75 cells (4 m). The first part cannot hold literally, and the method of combining cells is open (nearest, mean, or mean of colours).
- **Implemented:** the value of the cell containing the pixel centre, with no averaging or interpolation, then the colour map.
- **Effect:** the output is noisier than an averaged one.

### F2. Colour map interpolation

- **Where:** /req/coverage/color-map, /rec/coverage/map-interpolation, /per/coverage/linear-light.
- **Words:** NOTE: "The interpolation method is not specified".
- **Implemented:** linear interpolation in sRGB components, the second entry at a break, the first or last entry outside the range. Linear light, which is permitted, would give different mid-tones in cases 03, 09–11.

### F3. NODATA

- **Open:** the text doesn't say what a cell without a value draws.
- **Implemented:** nothing (transparent). The grids here have no NODATA cells.

### F4. Coverage within a zOrder

- **Open:** where a coverage goes relative to vector fills with the same zOrder.
- **Implemented:** before the fills. No case mixes them.

### F5. Cell-dependent selectors

The renderer resolves a coverage Symbolizer once per layer and evaluates `singleChannel`, `colorChannels` and `alphaChannel` per cell. A selector that depends on cell values is not supported. No case needs it.

## G. Cascade, defaults, encoding

### G1. Partial updates

`"alter": true` is honoured (/req/json/partial-update), as in cases 04–06 (`fill.color`). An object without `alter` replaces the whole property, and its missing members take the default values (/req/core/instances, /req/core/default-values). In case 07/08, `stroke: { width: 0 }` therefore gives a black stroke of width 0, which draws nothing (/req/vector/stroke part 4).

### G2. NULL in selectors and parameters

A selector that is NULL doesn't select (clause 7 NOTE), as for `[marked]` with a missing `marked` in case 07/08. `?:` takes the else branch when the condition is not true (/req/conditional/else-exp), as for `tunnel = true ? 0.4 : 1`.

### G3. Contradictions and terms used but not defined

- **TextAlignment member names.** The table in clause 8 names them `horzAlignment` and `vertAlignment`, but /req/vector/text and the JSON schema use `horizontal` and `vertical`; the UML uses `horizontal`/`vertical` too. I accept both.
- **Empty `elements`.** The MultiGraphic table gives `elements` multiplicity `1..*`, but the clause 7 NOTE says "An empty list of elements (`marker: { elements: [] }`) also unsets it". These contradict each other.
- **Font members.** The Font class table lists only `face`, `size`, `bold` and `italic`. The UML and the JSON schema add `color`, `opacity`, `underline` and `outline`. The default font colour is not given in the default-value tables; I used black. No case relies on it.
- **Symbolizer default values.** The "Default class member values" table says "The following default values are defined by this encoding", in clause 7 (the core, not an encoding).
- **Font size units.** /req/font-outlines/size gives the outline `size` "in pixels" as a plain number, while Font `size` is uom-qualified. With a unit (e.g. `size: 1 mm`) it is unclear whether the outline size would scale.
- **"Rendering pass".** /req/core/z-order says "of a single rendering pass" without saying whether a feature pass is a "rendering pass" (see A4).
- **JSON schema `singleChannel`.** The schema types it as `zeroToOne`, while the coverage clause says it takes the cell value (`number`). The case 03 values are metres (0–418) and case 09 values are 284–2174. I treated it as a number.
- **The painter's algorithm.** The pseudo-code that would resolve A1–A5 appears only inside `////` comment blocks, in clause 7 and Annex C, so it is not published text.

### G4. Things implemented without needing a choice

Selector and nested-rule cascade; `dataLayer.id` and `dataLayer.type`; dash patterns in pixels restarting at each line; casing total width = width + 2 × casing width; Dot as a filled circle of diameter `size`; stipple bit order; colour map breaks and clamping; label `opacity` not affected by Symbolizer `opacity`.

---

## Per-case summary

Sizes are in map pixels (1 px = 0.28 mm). "AA" means anti-aliased.

| Case | What the renderer draws |
|---|---|
| case-01 | 12 visualization passes (0–11, from `4*z_order+k`). Per level: butt outer lines (railway bridge 8 px #3d4450; municipal/private 4.5, county 6, national 8, european 9 px), white bridge band 6 px butt, railway 3 px #3d4450 butt, then white dashes 1.5 px [5, 5] butt and round-capped inner lines (3 / 4.5 / 6.5 / 7.5 px). zOrder 1–4 within a pass. Tunnels: each pass group composited at 0.4. Cycleways and paths are hidden. |
| case-02 | Feature passes -1 and 0. zOrder 3·z_order + {0 bridge band, 1 railway, 2 roads}. Roads are round-capped strokes (3 / 4.5 / 6.5 / 7.5 px) over butt casings 0.75 px each side, merged per zOrder. Railway: solid casing 3 px total (cap butt, inherited) with white 1.5 px dashes [5, 5] butt. Bridges in pass -1: white 6 px with a 1 px casing (8 px total) butt. Tunnels: casing and stroke composited together at 0.4. |
| case-03 | `heightAboveRiver`, nearest cell (4 m cells, 7 m pixels), 9-entry colour map, linear sRGB, clamped at 0 and 18 m. |
| case-04 | All Landcover: fill #ece9e0, forest #5e8f52 (partial update), 0.5 px stroke #c9c4b8 on all rings (1 px wide at alpha 0.5). |
| case-05 | As 04; forest with area < 50000 is #e8c86a (nested rule). |
| case-06 | As 04; any class with area < 50000 (bog, farmland, forest, lake) is #e8c86a (sibling rule after forest). |
| case-07 | Lakes with area > 20000: fill #e2edf4, no stroke (width 0). Marked path: 1 px #b8442f, round caps and joins. Huts and all markers are hidden (marker null). |
| case-08 | As 07, plus a marker of two concentric Dots (7 px white, then 4.5 px #b8322a) at the hut, at every vertex of the marked path (position-major) and at the area centroid of each visible lake. |
| case-09 | Elevation, nearest cell (50 m cells, 150 m pixels), 2-entry colour map 500–2100, clamped. |
| case-10 | Same, 3-entry map. |
| case-11 | Same, 5-entry map. |
| case-12 | European, national and county roads 2 px #d0483a. Label "Road <number>" Arial Bold 8 px em (ascent 7.25, descent 1.75), #b8322a, white outline 3 px, centred on the line (`center middle`), glyphs following the curve. Repeated with gaps of exactly 80 px, centred on the visible part of the joined line. Max 45° bend between glyphs. Upright by chord. |
| case-13 | As 12 but each label straight, turned to the segment direction at its middle. |
| case-14 | As 12 for the text; label = Dot 7 px #b8322a at the anchor, plus Text at x + 7 px, `left middle`, curved. Repeated together with 40 px gaps. |
| case-15 | As 14 but `alternate`: Dot, Text, Dot, Text … each a repetition, 40 px gaps, the Text keeping its 7 px offset. |
| case-16 | Forest only: random 1 px dots at density 0.1 (6554 per 256² tile, seed 20261114, anchored top-left) in #5e8f52, plus a 0.5 px stroke in the same colour. |
| case-17 | Same at density 0.3 (19661 per tile). |
| case-18 | Same at density 0.6 (39322 per tile). |
| case-19 | Forest: stipple 0x88888888 on every 4th row (one pixel every 4 across and down), anchored at map pixel (0, 0); 0.5 px stroke. |
| case-20 | Forest: checkerboard stipple (AAAAAAAA / 55555555). |
| case-21 | Forest: diagonal stipple (88888888, 44444444, 22222222, 11111111). |

Nothing in the cases was left unimplemented. Image graphics are not implemented; no case uses one, and there is no `icons/` folder.

## Files read outside this folder

None of the standard, notes, repositories or websites. The only files outside this folder that were used are:

- the system fonts `C:/Windows/Fonts/arialbd.ttf`, loaded by the renderer (`arial.ttf`, `ariali.ttf` and `arialbi.ttf` are mapped but unused). The README allows system fonts.
- the installed numpy and Pillow packages.
