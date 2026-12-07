# Notes: independent renderer from the CartoSym 2.0 Part 1 draft text

Renderer: `renderer/render.py` (with `expr.py`, `style.py`, `raster.py`, `text.py`).
Run: `uv run --no-project --with numpy --with pillow --with shapely --with fonttools python renderer/render.py cases out`.
Libraries: numpy, Pillow (glyph rasterization, PNG), shapely (buffers for strokes, dashes, clipping, line merging), fontTools (reading font vertical metrics). The polygon rasterizer (anti-aliased coverage, even-odd) is my own (`raster.py`).
All 21 cases render (`out/case-NN-1.png`, at exactly `width` x `height`). Nothing in the 21 styles was left out. Hatch fills, hill shading and variables are not implemented, but no case uses them.

Each entry gives: the requirement or clause, the words that leave the choice open, the readings I considered, what I implemented, and the words I relied on. The entries are ordered roughly by how much they change the images.

---

## A. Rendering order: passes, zOrder, stages, layers

### A1. Which visualization passes exist (`viz.pass`)
- **Where:** clause 7, "Visualization pass" and "Rendering Order"; the table "Cartographic Symbology Visual Ordering Constructs".
- **Words:** "Setting up symbolization rules for a selector on a visualization pass allows to render all data of the map using different set of symbolizers. A later pass will only begin after all data layers and their features / coverage cells have been rendered with the symbolizers set for earlier visualization passes." `pass` is defined only as "Current visualization rendering pass | integer".
- **What's open:** nothing says which pass numbers a Renderer runs, where they start, or when it stops. Nothing says whether data that no `viz.pass` selector mentions is drawn once or in every pass. The only algorithm is the painter's algorithm in a commented-out block (`////`) of clause 7 and of Annex C, so it isn't part of the published text.
- **Readings:** (a) run the passes 0..N, with N taken from the literal values in the selectors. That doesn't work here, because case 01 compares `viz.pass` with `4 * z_order + k`, which depends on the feature. (b) Run every integer pass in some range and draw all data in each pass. Data that no `viz.pass` rule mentions would then be drawn N times, and that changes the result as soon as there is opacity. (c) Pass 0 is the normal pass. A pass p other than 0 draws a feature or coverage only if the cascade for it, at that pass, selected at least one rule whose selector refers to `viz.pass`.
- **Implemented:** (c). The candidate passes are -16..64 when any selector refers to `viz.pass`, and only 0 otherwise. They run in increasing order. In case 01, passes 0, 2, 3, 4, 6..11 draw something.
- **Relied on:** "render all selected geometry features ... more than once with different symbolization" (table), and "Setting up symbolization rules for a selector on a visualization pass".

### A2. Which feature passes exist (`feature.pass`)
- **Where:** clause 8, "Feature Rendering Passes"; clause 7 table; Annex C ("in feature pass -1, before the railway itself is drawn in pass 0").
- **Words:** "Render feature geometry / coverage cell more than once potentially with different symbolization before rendering next data point." Only Annex C (informative) says that pass 0 exists and that -1 comes before it.
- **What's open:** the same as A1. In case 02 the roads are selected by rules that don't test `feature.pass`. If every feature were drawn in pass -1 as well as in pass 0, every road would be drawn twice, and the tunnel roads at opacity 0.4 would come out darker.
- **Implemented:** the same rule as in A1: pass 0 always, and a pass other than 0 only for a feature whose cascade at that pass selected a rule whose selector refers to `feature.pass`. The candidates are -16..16, in increasing order. In case 02 only the railway bridges get pass -1.
- **Relied on:** Annex C, Z-ordering example: "The railway bridges get a wider white line ... in feature pass -1, before the railway itself is drawn in pass 0".

### A3. How zOrder, stages, layers, features and feature passes nest
- **Where:** /req/core/z-order, /req/vector/stroke (last part), /req/vector/marker (last part and NOTE), /req/casing/casing (last part), /req/casing/center, /req/labels/label; clause 7 "Rendering Order".
- **Words:** "portraying features and coverage cells of a single rendering pass in increasing order of their resolved `zOrder`"; "the strokes of all features with the same `zOrder` on top of the fills of all those features"; NOTE: "the fills of all features, then their casings, main strokes, center lines and markers". The table entry for zOrder reads "modify default order of features / layers".
- **What's open:** (1) whether zOrder is global across data layers or applies inside each layer. (2) Whether "all features with the same zOrder" means across all layers, so that the fill / casing / stroke / marker stages run over all layers, or only within one layer. (3) Where feature passes fit, since "before rendering next data point" conflicts with "all casings beneath all main strokes" when one feature has passes with the same zOrder. (4) Whether zOrder is resolved for each feature pass. (5) What "rendering pass" means in /req/core/z-order: the viz pass, or the viz pass and the feature pass.
- **Implemented:** for each viz pass, then each distinct zOrder (ascending, across all layers), then each opacity group (A4), then each stage (fill, casing, stroke, center, marker), then layers in view order, then features in file order, then feature passes in increasing order. zOrder is resolved separately for each (feature, feature pass). Coverages are drawn in the fill stage of their zOrder. Labels come after everything else.
- **Relied on:** "the strokes of all features with the same `zOrder`" (read as all features of the map); the commented-out pseudo-code ("For each distinct zOrder: ... For each data layer"). I used it only as a hint, since it isn't normative.
- **Effect in these cases:** small. In case 08 the lake-centroid marker is drawn over the path stroke of another layer, because markers come after the strokes of all layers.

### A4. How the Symbolizer `opacity` is applied (/rec/core/opacity-together)
- **Words:** /req/core/opacity: "multiplying it with the opacity of the fill, the stroke, the graphics of markers". /rec: "either for each feature or for all features of a data layer with the same `zOrder` drawn at once". The NOTE says "Which of these to recommend is still under consideration."
- **Readings:** multiply each paint operation (casing and stroke then show through each other); composite each feature as a group; composite each (layer, zOrder) as a group.
- **Implemented:** inside one viz pass and zOrder, I group the drawables by their resolved opacity value. Each group with opacity below 1 is drawn at full opacity into a separate layer and then composited once with that opacity. Fill, casing, stroke and marker of one tunnel feature therefore don't show through each other, and neither do tunnel features crossing each other. Groups are composited in the order in which they first appear.
- **Visible effect:** in case 01, the outer and inner lines of a tunnel road are in different viz passes, so each is faded separately and the road looks darker than in case 02, where casing and stroke are faded together.

### A5. Default zOrder, and zOrder that isn't an integer
- Clause 7 default table: `zOrder` = 1. /req/parameter-values/null: NULL becomes 0. Implemented. A non-integer result is rounded (the property is "integer", but no rule converts other values).

---

## B. Cascade and expressions

### B1. Partial updates (`alter`) on a property that no earlier rule set
- **Where:** /req/json/partial-update.
- **Words:** "preserving the values of the properties not specified in an object whose `alter` property is `true`, as set by earlier rules or by default values."
- **Implemented:** an alter object merges into the value already in the cascade, or into the default object if there is none (Fill: `color` white, `opacity` 1; Stroke: black, 1 px, opacity 1). An object without `alter` replaces the property completely. For example, case 07's `stroke: { width: 0 }` gives a black stroke of width 0, so nothing is drawn.

### B2. A property identifier used directly as a selector (`[marked]`, cases 07 and 08)
- The JSON has `{"property": "marked"}` as an operand of `and`. /req/core/selector says the selector is "an Expression evaluating to a boolean value". A feature without `marked` evaluates to NULL, and "A `selector` evaluating to null does not evaluate to true". Implemented: selected only when the value is exactly `true`.

### B3. Comparing values of different types; equality with booleans
- /req/core/relational refers to CQL2 and doesn't say what `=` gives for operands of different types. Implemented: numbers compare with numbers, strings with strings, booleans with booleans. Otherwise `=` is false, `<>` is true, and ordering gives NULL. `true` is never equal to 1. The cases only compare like with like, so this has no visible effect.

### B4. `concatenate('Road ', number)` where `number` is an integer (cases 12 to 15)
- **Where:** /req/text-manipulation/concatenate; the function table gives `concatenate(string a, string b)`.
- **What's open:** the data's `number` is an integer, and nothing says how a number is converted to a string: no implicit conversion is defined, and nothing says whether `2618.0` becomes "2618.0" or "2618". If there is no conversion, the call is a type error.
- **Implemented:** implicit conversion. An integer becomes its decimal digits, a float that is a whole number is written without ".0", and booleans become `true` / `false`. If an argument is NULL the result is NULL, as in CQL2's propagation of NULL. The text property then resolves to the empty string (/req/parameter-values/null: "`string` | the empty string"), and I don't place an empty Text. In these cases every selected road has a `number`.

### B5. Conditional `?:` with a NULL condition
- /req/conditional/else-exp: "to the value of its `elseExp` expression when its `condition` does not evaluate to true". Implemented as written. Case 01/02: `tunnel = true ? 0.4 : 1`.

---

## C. Geometry, units and the pixel grid

### C1. Map extent to pixel grid
- **What's open:** `view-1.json` gives `bbox`, `width` and `height`, but the text doesn't say whether the bbox is the outer edge of the edge pixels or passes through their centres, and it doesn't say where the y axis points. (The view file is outside the standard, but the result depends on it.)
- **Implemented:** the bbox is the outer edge of the image. Pixel (0, 0) covers the top-left corner, and x = (X - minX) / res, y = (maxY - Y) / res. The resolution, 3.5, 4, 7 or 150 m/px, matches `scaleDenominator` x 0.28 mm in every case.

### C2. Anti-aliasing
- The text never mentions anti-aliasing or pixel coverage, though it matters a lot for 0.5 px and 1.5 px strokes. Implemented: everything is anti-aliased by exact area coverage horizontally and 16 sub-rows vertically. Text is rendered 4x supersampled.

### C3. Polygon strokes: which rings
- **Words:** "Stroke to render geometry outlines"; "drawing an outline (e.g., for linear geometries or the exterior of a polygon geometry)".
- **What's open:** "the exterior of a polygon" could mean that holes are not stroked. Implemented: exterior and interior rings are stroked, which is the usual meaning of "outline". Closed rings have round joins and no caps.

### C4. Bare numbers for widths
- /req/vector/fonts says a bare number is in pixels "as for any uom-qualified property"; the CSS units table says "(none) ... For screen-space objects, defaults to pixels." Implemented: a bare number is in pixels (case 07: `"width": 0.0`).

### C5. Polygon centroid for markers
- /req/vector/marker says "at the centroid of polygons". The text doesn't say whether that is the area centroid (which can lie outside a concave polygon) or a point guaranteed to be inside, nor how to treat a multi-polygon. Implemented: the area centroid of the whole geometry, computed before clipping to the map.

### C6. Markers on line vertices
- "at the points of vector geometry (for points and line strings)". Implemented: one marker at every vertex of every line, including both ends. Where two lines share an end point, two markers are drawn there.

### C7. Dashes and caps; casings of dashed strokes
- **Where:** /req/dashes/dash-pattern, /req/vector/stroke-cap, /req/casing/casing.
- **What's open:** (1) Is the cap applied to each dash, as in SVG, or only at the ends of the line? (2) A casing is "drawn along the same geometry ... using the StrokeStyling specified by the `casing`", and StrokeStyling has no `dashPattern`. So is the casing of a dashed stroke solid or dashed? (3) Is a dash that runs across a vertex joined round?
- **Implemented:** the cap applies to each dash (case 01/02 railways: butt). Casings and center lines are solid. Dashes continue across vertices with round joins, and the pattern restarts at each line (/req/dashes/dash-offset: "starting the dash pattern again at the beginning of each line of a feature").

### C8. Cap of the casing
- /req/vector/stroke-cap: "drawing the casing ... with the cap of the main stroke when their own StrokeStyling has no `cap` property." Implemented as written. In case 02 the road casings are butt while their main strokes are round, so the white round end sticks out past the casing at dead ends.

### C9. Dot drawing order and size
- /req/vector/dot: "a filled circle whose diameter is its `size`". The text doesn't say outright that the elements of a MultiGraphic are drawn in array order. That only follows from the NOTE "A Dot with an outline is drawn with two concentric Dots, the larger one first." Implemented: array order. I didn't use /per/vector/dot-outline.

---

## D. Fills: random dots and stipples

### D1. How random dots are placed
- **Where:** /req/random-dot-fills/density and /rec/random-dot-fills/same-dots.
- **Words:** "dots of one pixel placed at random ... covering the `density` fraction of the area".
- **What's open:** (a) whether each pixel is set independently with probability `density`, so that exactly the density fraction is covered on average, or whether density x area dots are placed at random points, so that overlaps cover less than the density. (b) Whether a dot is a whole map pixel on the pixel grid, or a 1 px square at a sub-pixel position. (c) What happens in pixels on the polygon edge that are only partly inside. (d) The random generator and seed, which means two conforming Renderers can never match pixel for pixel.
- **Implemented:** a 256 x 256 tile of independent per-pixel draws with a fixed seed (numpy `default_rng(20261114)`), anchored at the top-left corner of the map. A pixel is set where the draw is below `density`. Dots are aligned to the pixel grid. On the edge, the dot is weighted by the polygon's coverage.
- **Relied on:** the NOTE: "repeat one tile of dots placed at random with a fixed seed, for example of 256 × 256 pixels".

### D2. Is the plain fill colour also painted under random dots or stipples?
- "without painting the area between the dots" / "without painting the pixels of the bits that are not set". Implemented: only the dots or bits are painted, never the plain fill. The polygon's stroke is drawn on top as usual.

### D3. Where the stipple is anchored
- NOTE: "Where the bitmask is anchored on the map is left to the Renderer." Implemented: map pixel (x, y) uses bit (x mod 32, y mod 32) of the mask, with the most significant bit leftmost and the top row first, as the requirement says. The image depends on this choice, so two conforming Renderers can differ by a shift of the pattern.

---

## E. Coverages

### E1. Resampling cells to pixels
- **Words:** /req/coverage/single-channel: "portraying each coverage cell over the area of that cell". /per/coverage/interpolation allows interpolation, and allows overviews "where one pixel of the map covers several cells". The NOTE: "The method of portraying cells on the map is not prescribed".
- **What's open:** here a pixel covers several cells (case 03: 7 m pixels over 4 m cells; cases 09 to 11: 150 m pixels over 50 m cells). The text doesn't say whether to take the cell at the pixel centre, to average the cells' values, or to average the cells' colours.
- **Implemented:** the value of the cell under the pixel centre (nearest cell, no averaging, no interpolation), then the colour map. In cases 09 to 11 this picks the middle cell of each 3 x 3 block.

### E2. Interpolating the colour map
- /rec/coverage/map-interpolation and its NOTE leave the method open ("linear interpolation, or a smoother one"), and /per/coverage/linear-light allows linear light. Implemented: linear interpolation of the sRGB components, clamped to the first and last entries, with breaks per the requirement (`searchsorted` with side='right' takes the second entry at a break). Cases 09, 10, 11 and 03 depend directly on this choice.

### E3. Coverage `zOrder`, `visibility`, NODATA
- The cascade for a coverage is evaluated once per layer, with the band values as arrays. Selectors that depend on cell values are therefore not supported; no case uses them. NODATA cells are transparent, which the text doesn't say. No case has NODATA cells.

---

## F. Text, fonts and outlines

### F1. What a font `size` in pixels measures
- **Where:** /req/vector/fonts: "a uom-qualified `size` (in pixels when no unit is given ...)".
- **What's open:** whether `size` is the em size (as in CSS `font-size`), the cap height, or the ascent plus the descent.
- **Implemented:** the em size. Cases 12 to 15 use `size: 8`, which is Arial Bold with an em of 8 px: tiny, but as specified. (The requirement vignettes in `examples/requirements` use `8 pt`, which is about 10.1 px.)

### F2. Ascent and descent for vertical alignment
- **Where:** /req/vector/text: "`top` the top of the font's ascent, `bottom` the bottom of its descent, and `middle` the point halfway between them".
- **What's open:** a font carries three sets of vertical metrics (hhea, OS/2 typo, OS/2 win). For Arial Bold, hhea and win give an ascent of 1854/2048 and a descent of 434/2048, while typo gives 1491 and 431. "Middle" therefore differs by about 0.9 px at 8 px.
- **Implemented:** hhea. Middle = baseline - (ascent - descent) / 2, i.e. the baseline sits 2.77 px below the label's line at 8 px (ascent 7.24 px, descent 1.70 px).

### F3. Where the text "starts" for left alignment
- "`left` puts the start of the text there". This could be the pen origin (advance box) or the left edge of the ink. Implemented: the pen origin and advance width (Pillow layout, which includes kerning).

### F4. The font outline
- /req/font-outlines/size: "extending outward from the glyph contours by the thickness specified by the `size` property, in pixels." The join shape of the outline (round or mitre) isn't given. FontOutline `color` and `opacity` have no defaults in the default-values table. Implemented: Pillow/FreeType stroking with `stroke_width = size`, which gives round joins. The defaults I used are white and opacity 1; the cases set the colour anyway. Within one Text, all outlines are drawn first, then all glyphs ("beneath the glyphs themselves"), so the outline of one glyph never covers its neighbour.

### F5. Defaults for the font face and colour
- Clause 7's default table gives no Font defaults. /req/vector/font-inheritance gives only "the default font, whose `size` is 12 pt". Implemented: Arial and black, but no case relies on them. Face names are mapped to Windows font files by hand (Arial → arial.ttf / arialbd.ttf ...).

---

## G. Labels (cases 12 to 15): the largest source of differences

### G1. How many repetitions there are when there is no `maxSpacing`
- **Where:** /req/labels/placement.
- **Words:** "repeating a label so that the distance between repetitions of that label is at least `minSpacing` and, where space allows, at most `maxSpacing`". `maxSpacing` has no default.
- **What's open:** with `minSpacing` 80 or 40 and no `maxSpacing`, both "one label per line" and "as many as minSpacing allows" conform. Nothing says whether to repeat densely, or at all.
- **Implemented:** the largest number n of repetitions such that, with the items spread evenly along the visible line, the gap between neighbours is at least `minSpacing`, with half a gap at each end. With one repetition, the line only has to be as long as the label (/rec/labels/line).
- **Relied on:** "repeating a label".

### G2. Where along the line the labels go
- The text doesn't say. Implemented: evenly spaced, centred on the visible part of the line (as in G1). If an item collides, it may slide within its slot by up to (gap - minSpacing) / 2, in 2 px steps, before it is dropped.

### G3. What the "bounds" of a label are, for spacing and collisions
- "measuring the distance between two repetitions between their bounds (the gap between them)". The text doesn't say whether the bounds include the font outline, or whether they are the advance box or the ink box. Implemented: advance box x [ascent + descent], grown by the outline size, and the Dot circles. Along the line, the extent of an item is [min, max] of its elements' x extents.

### G4. Joining lines with the same label
- "joining, before placing their labels, the line geometries of a data layer that have the same label and meet at their end points". The text doesn't say what happens where three or more lines meet at one point (case 12 has such a fork on road 2618). Implemented: shapely `linemerge`, which joins only where exactly two ends meet and leaves the lines at forks separate. "Same label" is read as the same element types, texts and positions.

### G5. Lines leaving the map, and labels at the map edge
- NOTE: "Whether labels that would extend beyond the edges of the map are placed is left to the Renderer". Implemented: the joined lines are clipped to the map frame before placement, so the spacing is computed on the visible pieces. A label that doesn't fit entirely inside the map is dropped.

### G6. Labels that overlap and priorities
- /rec/labels/overlap (SHOULD), and /req/labels/placement on priority. The TODO(review) note says "confirm that a higher `priority` value means a higher priority". `priority` has no default value. Implemented: overlapping labels are omitted, a higher number is placed first, the default priority is 0, ties go in the order in which the features first appear, and the longest visible pieces of a line are labelled first. The NOTE accepts that "Which of two conflicting labels of the same `priority` is left out may differ between Renderers."

### G7. How sharp a bend a curved label may follow
- NOTE: "How sharp a bend a label along a line may follow is left to the Renderer." Implemented: each glyph is rotated to the chord of the line under it (from the start of its advance to its end). An item is rejected (or slides, G2) where two neighbouring glyphs differ by more than 45°. In case 12 this limit drops one item on the zig-zag part of road 2618. Without it, that item is drawn with overlapping glyphs.

### G8. "Reads from left to right"
- "so that it reads from left to right and is never upside down, whatever the direction in which the line is defined". For a vertical or zig-zag stretch the test isn't defined (left to right measured where?). Implemented: compare the x of the two ends of the item's span on the line, and reverse the line if the end lies to the left of the start. A vertical label can then read top-to-bottom or bottom-to-top depending on a fraction of a pixel.

### G9. `curvesWithLine: false`
- "turned to the direction of the line at the middle of the text". Implemented: the direction of the segment at the middle of the text's advance. The straight text is centred on that point of the line, and its baseline is offset perpendicular to it by the vertical alignment.

### G10. `alternate: true` and element positions
- "each element placed by its own `position` and counted as a repetition of the label for `minSpacing`". Because spacing is measured between bounds, an element's own `x` offset (the Text's `position: 7 0`) only moves its anchor. The element's bounds are what get spaced, so in the alternating layout the 7 px offset has no visible effect. The other reading, offsetting the Text by 7 px from a repetition point, would give different spacing. The cycle starts with the Dot on every line piece. When an item is dropped, the cycle isn't shifted.

### G11. Labels from several passes
- Labels are drawn "as a separate pass on top of all styled vector features". The text doesn't say whether a feature drawn in several viz or feature passes gets a label request in each of them. Implemented: one request per (layer, feature, label content); duplicates are ignored. No label case uses passes.

---

## H. Contradictions, and terms used without a definition

- **Rendering order algorithm** (clause 7 "Rendering Order"): the section names three constructs but gives no normative order. The only algorithm sits in comments (`////`) in clause 7 and Annex C, and the two versions differ: clause 7 has "For each distinct zOrder: (casing pass) For each data layer: For each feature: For each feature.pass", while Annex C has "For each distinct zOrder: For each built-in Casing pass: For each feature pass" with no layer loop.
- **TextAlignment member names:** the table in clause 8 names them `horzAlignment` / `vertAlignment`, the UML says `horizontal` / `vertical`, and /req/vector/text says `horizontal` / `vertical`. The JSON schema allows the array `[h, v]` or `{horizontal, vertical}`.
- **MultiGraphic `elements` multiplicity:** the table says `1..*`, while the UML and the NOTE under the default values allow an empty list (`marker: { elements: [] }` "unsets it").
- **Color components:** clause 8 gives `r`, `g`, `b` as "number" with no range. /req/coverage/color-channels uses 0 to 1, while the JSON schema uses 0 to 255 for colour literals (`colorComponent0to255`) and 0 to 1 only for `colorChannels`. I used 0..255 for literal colours and 0..1 for `colorChannels`.
- **`singleChannel` in the JSON schema** refers to `zeroToOne`, but elevations (500 to 2100) are expected. I didn't validate against the schema.
- **Units list:** /req/vector/units includes "centimeter" in the list of units, while clause 8's prose list ("pixel, millimeter, inch, point, em, percentage; ... meter, foot") leaves it out. The GraphicalUnit enumeration has `screenCM`.
- **FontOutline `size`** is a plain "number" in pixels, while Font `size` is uom-qualified.
- **Default font `color`, `face`, and outline `color`:** not defined (F5).
- **`viz.timeInterval`, `viz.dateTime`, `viz.timeOfDay`:** the view gives only a date and an interval of dates, and the time of day isn't given. Unused by the cases.
- **"feature pass" for coverage cells:** the table mentions "coverage cell" for the feature pass, but the `feature` System Identifier belongs to the vector class only. Not implemented for coverages.

---

## Summary table

| Case | What my renderer draws (sizes in pixels) |
|---|---|
| 01 | Transport lines in 12 candidate viz passes (0, 2, 3, 4, 6..11 used). Outer lines butt-capped: municipal/private 4.5, county 6, national 8, european 9, railway-bridge dark 8. Bridge white 6. Railway dark 3, then white 1.5 dashed 5/5 butt. Inner lines round-capped: 3, 4.5, 6.5, 7.5. Tunnels composited at 0.4 per (pass, zOrder) group. Cycleways/paths hidden. No markers. |
| 02 | The same lines with built-in casings; zOrder 3*z_order + {0 bridge white (feature pass -1), 1 railway, 2 roads}. Totals: roads 3+2x0.75=4.5, 4.5→6, 6.5→8, 7.5→9 (casing butt, main stroke round); railway 1.5 white dashed 5/5 over a 3 solid casing (butt); bridge white 6 inside a 1 casing (total 8). Tunnel groups at 0.4 with casing and stroke faded together. |
| 03 | Height-above-river coverage, cell under each pixel centre (4 m cells, 7 m pixels), 9-entry colour map interpolated linearly in sRGB, clamped. |
| 04 | Land cover fill #ece9e0, forest #5e8f52, 0.5 stroke #c9c4b8 on all rings, drawn after all fills. No markers. |
| 05 | As 04; forests with area < 50000 are #e8c86a (nested rule). |
| 06 | As 04; any polygon with area < 50000 is #e8c86a (sibling rule after forest). |
| 07 | Lakes > 20000 m² filled #e2edf4, no stroke (width 0); marked path stroke 1 px #b8442f, round caps and joins; hut not drawn (marker null). |
| 08 | As 07, plus marker Dots 7 white then 4.5 #b8322a: on the hut, at every vertex of the marked path, and at the lake's area centroid. Markers after all fills/strokes of zOrder 1. |
| 09 | Elevation, 2-entry colour map, cell under each pixel centre (50 m cells, 150 m pixels). |
| 10 | As 09 with 3 entries. |
| 11 | As 09 with 5 entries. |
| 12 | Roads (european/county) stroke 2 px #d0483a; labels "Road 2618" (3 placed) and "Road 6" (1) curved along joined lines. Arial Bold em 8 px (ascent 7.24, descent 1.70), centre-middle, fill #b8322a, white outline 3 px; evenly spaced with gaps >= 80 px; 2 items dropped (one at a bend > 45°, one by overlap or the map edge). |
| 13 | As 12 with straight text turned to the line at its middle: 4 placed, 2 dropped (overlap/outside). |
| 14 | Stroke 2 px; label = Dot 7 px #b8322a + Text at x=+7 px along the line (left-middle, same font as 12), together; gaps >= 40 px: 3 x Road 2614, 2 x Road 6. |
| 15 | As 14 with `alternate`: Dot, Text, Dot, ... each its own repetition with gaps >= 40 px: 5 Dots, 3 Texts placed. |
| 16 | Forest only: random 1-pixel dots, density 0.1 (fixed-seed 256 tile anchored at the map's top-left), no plain fill; stroke 0.5 px #5e8f52. |
| 17 | As 16, density 0.3. |
| 18 | As 16, density 0.6. |
| 19 | Forest only: stipple 0x88888888 every 4th row → one pixel every 4 px across and down, anchored at the map's top-left; stroke 0.5 px. |
| 20 | Stipple checkerboard (AAAAAAAA/55555555); stroke 0.5 px. |
| 21 | Stipple diagonal (88888888/44444444/22222222/11111111) → down-right diagonals every 4 px; stroke 0.5 px. |

## Files read outside this folder

None. (Besides the files in this folder, the renderer loads the Windows system fonts `C:/Windows/Fonts/arialbd.ttf` (and maps other faces to Windows fonts), as the README allows. I read no other files outside this folder.)
