# Notes: rendering CartoSym Part 1 (draft) from the requirement text only

Renderer: `renderer/render.py` (numpy, Pillow, shapely). All 21 cases are rendered to `out/case-NN-1.png` at the exact `width` x `height` of `view-1.json`. Nothing was left out except what is listed under "Not implemented" (no case needs it).

Pixel ground size: 1 px = `scaleDenominator` x `pixelSize_mm` = 3.5 m in cases 1 and 2, and so on. This matches bbox / size in every case, so I used bbox / size for the map transform and the same figure for ground units.

## Ambiguities and choices (most important first)

Format per entry: requirement / words that leave it open / readings considered / reading implemented / words relied on.

### A1. Which visualization passes and feature passes exist, and which pass a feature takes part in
- Requirement: clause 7 "Visualization pass", `/req/core/z-order`, "Rendering Order" table; `feature.pass` in clause 8 "Feature Rendering Passes".
- Words: "Setting up symbolization rules for a selector on a visualization pass allows to render all data of the map using different set of symbolizers. A later pass will only begin after all data layers ... have been rendered with the symbolizers set for earlier visualization passes." and "Current rendering pass for the same feature | integer". Nowhere is it said which integers are passes (range, start value), what `viz.pass` or `feature.pass` is when a style never mentions it, or whether a feature is drawn once per pass in which any rule selects it.
- Readings: (a) every integer is a pass, every feature is drawn in every pass where it is visible (a style that never mentions `viz.pass` would then draw every feature many times, and 0.4 opacity would stack); (b) only the passes named in selectors exist; (c) a feature is drawn in pass p only when a selected rule depends on p, with pass 0 as the default pass in which everything selected is drawn.
- Implemented (c): the passes tried are 0 and, if the style mentions `viz.pass`, the integers -16..63 (arbitrary range; the text gives none). For `feature.pass` the passes tried are 0 and the integer literals compared with `feature.pass` in the style. A feature is drawn in pass p (not 0) only if at least one selected rule (or one of its ancestors) has a selector that mentions that identifier; in pass 0 it is drawn whenever its resolved `visibility` is true. Examples 12 and 13 (cases 1, 2) show this is the intent, but the requirement text does not state it.
- Relied on: "A later pass will only begin after all data layers and their features / coverage cells have been rendered", "Render feature geometry / coverage cell more than once potentially with different symbolization before rendering next data point", and the narrative of Annex C ("white line of the railway bridges, in feature pass -1, before the railway itself is drawn in pass 0").

### A2. Draw order inside one visualization pass: zOrder vs. phases vs. layers vs. feature passes
- Requirement: `/req/core/z-order`, `/req/vector/stroke`, `/req/vector/marker` (NOTE), `/req/casing/casing`, `/req/casing/center`, "Rendering Order" (including the commented pseudo-code), Annex C.
- Words: "portraying features ... of a single rendering pass in increasing order of their resolved `zOrder`"; "within a single visualization pass, the strokes of all features with the same `zOrder` on top of the fills of all those features"; NOTE "the features with the same `zOrder` are drawn in this order: the fills of all features, then their casings, main strokes, center lines and markers". The two pseudo-codes disagree: clause 7 has zOrder > layer > feature > feature.pass, Annex C has zOrder > casing pass > feature pass. Where the feature pass sits relative to the fill/casing/stroke/center/marker phases is not said. Neither is the order of equal zOrder features inside a phase ("`/req/core/z-order` doesn't order features with the same zOrder", says Annex C itself).
- Implemented sort key: (viz.pass, zOrder, phase [fill, casing, stroke, center, marker], layer order of the view, feature order in the file, feature.pass). Equal-zOrder features are therefore in file order.
- Relied on: the NOTE under `/req/vector/marker`; "Render all selected geometry features / coverage cells of data layers more than once".

### A3. Is a casing drawn as a full-width line beneath the stroke, or only the two bands outside it? And does it follow the dashes?
- Requirement: `/req/casing/casing`.
- Words: "drawing the casing ... along the same geometry as the stroke, using the StrokeStyling specified by the `casing` property, beneath the main stroke"; "extends the `width` of the casing beyond each side of the main stroke, for a total width of the main stroke's `width` plus twice the casing's `width`".
- Readings: (a) a solid line of width w + 2c under the main stroke; (b) only two bands of width c beside the stroke; (c) same dash pattern as the main stroke.
- Implemented (a), undashed (the casing is a StrokeStyling, which has no `dashPattern`). It matters for a dashed railway (case 2: white 1.5 px dashes, 0.75 px casing): with (a) the gaps between the dashes are dark, which is the look of example 12 (3 px dark line with white dashes). With a translucent stroke (tunnels, opacity 0.4) the casing shows through the stroke. `/rec/core/opacity-together` suggests avoiding that, but a ring-only casing would break the dashed railway; I did not combine fill/stroke/casing into one group.
- Relied on: "for a total width of the main stroke's width plus twice the casing's width", "StrokeStyling".

### A4. `opacity` of a casing/center and the symbolizer opacity together; `opacity` on the tunnels
- Requirement: `/req/core/opacity`, `/rec/core/opacity-together`.
- Words: "multiplying it with the opacity of the fill, the stroke, the graphics of markers"; the recommendation to apply to fill, stroke and marker "together, so that they do not show through each other".
- Implemented: opacity multiplied into the alpha of each painted element separately (fill, casing, stroke, center line, each marker dot), because that is the requirement and the recommendation is a SHOULD. The casing and center are not named in the requirement; I included them. Result in cases 1 and 2: tunnel lines drawn in two passes at 0.4 each are visible through each other (the outer line shows through the inner line).

### A5. Reading `visibility` of features no rule selects; default marker on lines and polygons
- Requirement: `/req/core/symbolizer`, "Default class member values", NOTE below `/req/core/default-values`.
- Words: "A style that sets no marker therefore draws a Dot at each point, at each vertex of a line and at the centroid of each polygon." Stated clearly, but its consequence in case 8 is surprising: `[dataLayer.type = vector] { marker: { ... } }` puts the two-dot marker on every vertex of the visible path and at the centroid of the visible lake, not only on the huts. I drew it that way (it follows from `/req/vector/marker`: "at the points of vector geometry (for points and line strings) and at the centroid of polygons"). A line's "points": I took all vertices, not just end points.
- In case 7 the huts layer has no rule except `marker: null` for vector layers, so nothing is drawn for it.
- The default Dot is white, 10 px, and `/per/vector/dot-outline` (hairline outline) is a permission: I did not draw one.

### A6. Colour map interpolation and what a pixel shows when it covers several coverage cells
- Requirement: `/req/coverage/color-map`, `/req/coverage/single-channel`, `/per/coverage/interpolation`, `/rec/coverage/map-interpolation`, `/per/coverage/linear-light`.
- Words: "portraying each coverage cell over the area of that cell"; "interpolating between the colors of the two closest entries"; the interpolation method "is not specified". The permission "MAY portray a coverage from overviews ... where one pixel of the map covers several cells".
- Case 3 has 4 m cells at 7 m per pixel; cases 9 to 11 have 50 m cells at 150 m per pixel (3 x 3 cells per pixel). Readings: (a) take the cell under the pixel centre; (b) average the cell colours over the pixel area; (c) average the values.
- Implemented (b): 3 x 3 sub-samples per pixel, each looked up in its own cell (nearest cell, no interpolation between cells), mapped to a colour, then averaged in sRGB (NODATA cells count as not painted; coverage lowers alpha over the white background). Interpolation between colour map entries: linear in sRGB (not linear light); the colour of the second entry at a break; the first or last colour outside the range.
- Whether `heightAboveRiver` and `elevation` are continuous is not given; I did not interpolate between cells because the text only permits it.

### A7. Where the stipple bit mask and random dots are anchored; random dot selection
- Requirement: `/req/stipple-fills/stipple` (NOTE), `/req/random-dot-fills/density`, `/rec/random-dot-fills/same-dots`.
- Words: "Where the bitmask is anchored on the map is left to the Renderer." For dots: "dots of one pixel placed at random ... covering the `density` fraction of the area".
- Implemented: stipple anchored to the top-left corner of the image: pixel (x, y) tests bit (31 - x mod 32) of row (y mod 32), with the top row first and the most significant bit leftmost (that part is exact in the text). Random dots: one uniform random number (fixed seed) per output pixel of the map; a pixel is a dot if the number is below `density`, so about `density` of the pixels, not exactly; the polygon edge anti-aliasing multiplies the dot's alpha. Dots at 1 px x 1 px, full fill colour and opacity. Readings that exact density per polygon would need a different algorithm; the text does not decide.
- `stipple` is given with `fill.color`; the text says "painting the pixels of the bits that are set". Polygon edges are anti-aliased on top of this, so a bit on the edge is partly painted.

### A8. Text placement: what the label's own position is, spacing between repetitions, and the start of the repetitions
- Requirements: `/req/labels/placement`, `/req/labels/line`, `/req/vector/text`, `/req/vector/graphics`.
- Words: "repeating a label so that the distance between repetitions of that label is at least `minSpacing` and, where space allows, at most `maxSpacing`"; "measuring the distance ... between their bounds"; nothing says where the first repetition is, whether repetitions are spread evenly, or what the position of a label is on a line.
- Implemented: lines of one data layer with the same label elements are merged where they touch (`linemerge`); the merged line is clipped to the map rectangle (a static map; the text leaves labels beyond the edge to the Renderer) and each visible piece is labelled separately. On a piece of length L and a label of length l (bounds of all elements together) there are n = max(1, floor(L / (l + minSpacing))) repetitions, centred at L (i + 0.5) / n. Candidate positions are moved along the line in 3 px steps within their slot when the label would collide, bend too sharply or be upside down. `maxSpacing` is not used by any case and is ignored. A label shorter than the line piece is required (`/rec/labels/line`). Labels must lie fully inside the map. Labels whose bounds intersect an already placed label are dropped; higher `priority` first (value 0 when absent; I took "higher number = higher priority", the text has an open TODO on that).
- Dot + Text group (cases 14 and 15): the group origin is the anchor of the elements' positions; the group's bounds (Dot -3.5..3.5, Text 7..7+length) are centred on the repetition. With `alternate: true` (case 15) the elements are placed one per repetition in turn, each centred with its own bounds, but then its `position` x of 7 is only a shift inside the bounds, not an offset from the line point, since the bounds are recentred; this is my guess at "each element placed by its own position".

### A9. How sharp a bend may a curved label follow; which way a label reads on a vertical line
- Requirement: `/req/labels/line` and its NOTE ("How sharp a bend a label along a line may follow is left to the Renderer").
- Implemented: a candidate is refused when the tangents of two successive glyphs differ by more than 0.30 rad, or when a glyph would be turned more than 90 degrees + 0.1 rad from horizontal ("never upside down"). The reading direction is the one in which the tangent at the label centre points right; for an exactly vertical tangent I chose reading from bottom to top (the text says "left to right" only).
- Glyphs are placed one by one (advance widths from the font, no kerning), each rotated by the chord angle over its advance and standing on the line with its baseline offset as described under A10.

### A10. Text anchoring, font sizes, outline size
- Requirements: `/req/vector/text`, `/req/vector/fonts`, `/req/vector/font-inheritance`, `/req/font-outlines/size`.
- Words: "`top` the top of the font's ascent, `bottom` the bottom of its descent, and `middle` the point halfway between them"; "`size` ... in pixels when no unit is given"; the outline "extending outward from the glyph contours by the thickness specified by the `size` property, in pixels".
- Implemented: font size 8 means em size 8 px (Pillow font size); ascent and descent are the font's own (hhea-style, as Pillow returns them): for Arial Bold 8 px ascent 7.25 px, descent 1.75 px. "center middle" puts the horizontal centre of the advance sum and the vertical midpoint of ascent/descent on the line. The outline extends 3 px outward in all directions (Pillow `stroke_width`, round), painted in white before the glyphs of that Text, and anti-aliased. Alternative reading: size = total thickness (1.5 px each side); the phrase "extending outward ... by the thickness" made me take the full 3 px.
- Face: "Arial" resolved to arial.ttf / arialbd.ttf in the Windows font folder. Underline and italic are not drawn (not used). Default font when nothing is set: 12 pt = 15.1 px at 0.28 mm per pixel (the text gives "12 pt" but not how a point converts: 1 pt = 25.4 / 72 mm).
- Inheritance label.font > symbolizer.font > defaults is implemented property by property; the cases only set the Text's own font.

### A11. The text of `concatenate('Road ', number)` where `number` is an integer
- Requirement: `/req/text-manipulation/concatenate`; `concatenate(string a, string b) string` in clause 15 table.
- Words: arguments are strings, but the data has `number` as an integer (6, 2618). No text conversion of a number is defined (`/req/text-manipulation/format` exists but is not used).
- Implemented: integers become their decimal digits ("Road 2618"), floats with no fractional part likewise, booleans "true"/"false", null the empty string. Null handling in `concatenate` is not specified.
- Used but not defined: the property `number` is missing on the other roads (they are not selected).

### A12. A selector on a boolean property alone: `[marked]`
- Requirement: `/req/core/selector` ("an Expression evaluating to a boolean value"); the CSS grammar and JSON both give `{"property": "marked"}` alone as an `and` argument.
- Implemented: the property value itself is the truth value; a missing property is NULL, hence not true. The text does not say that an identifier can stand alone as a predicate (case 7, 8 rely on it). Same for a comparison `tunnel = true` where `tunnel` is a boolean.

### A13. The cascade when a nested rule replaces an object property
- Requirement: `/req/core/nested`, `/req/json/partial-update`, NOTE under `/req/vector/font-inheritance`.
- Words: "inherit from, and override" the parent Symbolizer; an object without `alter: true` replaces ("`font: { size: 8 pt }` replaces a `font` that an earlier rule set"), with `alter` it changes members.
- Implemented: a property object without `alter` replaces the whole earlier object, members left out take defaults (case 7: `stroke: { width: 0 }` has a black default colour but nothing is drawn since width 0). With `alter: true` the members are merged recursively. Case 5, 6: `fill.color` is encoded with `alter: true`, so the fill opacity etc. is kept.
- Case 6: the selectors `[area < 50000]` outside the forest rule recolour all features with small area (also those that are not forest), because a later rule overrides an earlier one. Nothing to decide, just a check.

### A14. Dash patterns and dash offset
- Requirement: `/req/dashes/dash-pattern`, `/req/dashes/dash-offset`.
- Words: "starting the dash pattern again at the beginning of each line of a feature, and continuing it across the vertices of that line". Not said: an odd number of lengths (not used); polygon rings (each ring of a polygon boundary is a separate line starting at its first vertex; not used in the cases); how dashes meet caps (butt in case 2).
- Implemented: the pattern is cut along the geometry in pixel space, `[on, off, on, off...]`, restarting at the start of every line string.

### A15. Stroke on polygons, joins and caps
- Requirement: `/req/vector/stroke`, `/req/vector/stroke-cap`.
- Words: "round joins at their vertices"; caps for open lines. For a polygon ring (closed) no cap applies; I drew rings as closed lines with round joins everywhere. A stroke of `width: 0` is not drawn; width 0.5 px is drawn with partial alpha through anti-aliasing (the text says nothing about anti-aliasing or sub-pixel widths).
- The stroke of a polygon is drawn inside one polygon and across a neighbour's fill when the neighbour has a higher draw position, because strokes of all features with the same zOrder are above all the fills (`/req/vector/stroke` last part).

### A16. Coverage selectors
- A rule whose selector uses cell values would need a per-cell evaluation: `/req/core/selector` says "for that feature or coverage cell". No case needs it; I resolve coverage rules once per layer with an empty property set and read `singleChannel` as a band identifier only (`{"property": "elevation"}`).
- The relation between a band name and the file (`Layer.band.asc`) and the use of `dataLayer.type = coverage` is by the README, not by the standard.

### A17. Anti-aliasing, colour space, joins of seams
- Nothing in the text defines the pixel coverage of an edge. I anti-alias all vector edges with 8 x 8 (4 x 4 for large boxes) sub-samples and blend in sRGB without gamma. Polygons that share an edge may show a faint seam.

### A18. Colour component range in CartoSym-JSON
- `Color` in clause 8 is "r, g, b: number" with no range; the JSON schema (`colorComponent0to255`) allows 0 to 255, while `/req/coverage/color-channels` says "in the range 0 to 1". I used 0 to 255 for JSON arrays and `#rrggbb` text and did not need `colorChannels`.

## Contradictions or used-but-undefined things

- Two different pseudo-code orders for the painter's algorithm (clause 7, Annex C), see A2.
- `/req/vector/stroke` says strokes of all same-zOrder features are above all fills; the Annex C text about example 13 says "as <<req-core-z-order>> doesn't order features with the same zOrder", while `/req/vector/marker` and the NOTE do order the phases. Consistent, but easy to misread.
- Clause 8 Text table names the alignment members `horzAlignment` / `vertAlignment`, the requirement and the JSON schema say `horizontal` / `vertical`. The JSON in the cases uses an array `["center", "middle"]`, which the schema allows but the text of clause 8 does not mention.
- The `Font` table lists `face, size, bold, italic`; the UML and the requirements of the font outline class add `color`, `opacity`, `underline`. The text colour default is not given; I used black.
- The Dot has `size` and `color` in JSON, but also `stroke` (via Shape): the case JSON only uses `size` and `color`. `/req/json/dot-size-color` is for producers only.
- `dashPattern`/`width` in a bare number (`"width": 0.0`) without `px`: "pixel is the default unit"; fine, but the schema form is `{"px": ...}` for the other widths.
- "4 * z_order + 0" selectors in JSON are `viz.pass = (4 * z_order) + 0`, comparing an integer system identifier to an arithmetic expression: needs the Arithmetic Operators class (the JSON uses `+`, `*`, `?:`). The core class says "right-hand operands ... limited to LiteralExpressions" unless the Any right-hand class is supported; I supported all of it.
- `opacity: tunnel = true ? 0.4 : 1` needs the Conditional class (`?:`). Used but outside core.
- `Dot` default `color` is white (default table) while the Fill default colour is also white: a default marker is invisible on the white background (the `/per/vector/dot-outline` permission is the stated remedy).

## Not implemented (no case needs it)
Image graphics, `hatch` fills (a hatch function exists but is untested, no case), hill shading, `opacityMap`, `alphaChannel`/`colorChannels`, `dashOffset` beyond the basics, text decoration, Marker `Text` elements, `maxSpacing`, variables, `$include`, time system identifiers other than as plain values, per-cell selectors.

## Case table

Scale: 1 px = 0.28 mm; widths are in pixels as the style gives them (no unit = px).

| Case | What the renderer draws (sizes in px) |
|---|---|
| 01 | Transport lines in viz passes 0..11 (4 per z_order); roads: outer line 4.5/6/8/9 butt, inner line 3/4.5/6.5/7.5 round; railway bridges 8 dark + 6 white, railway 3 dark + 1.5 white dashes 5/5; tunnels at opacity 0.4; no markers, no labels |
| 02 | Same data with casings (0.75 px each side, so 3 -> 4.5 px etc.), railway 1.5 px white dashes 5/5 on a 3 px casing, bridge white 6 px on casing 1 px (feature pass -1); zOrder 3*z_order+{0,1,2}; tunnels 0.4 |
| 03 | Coverage heightAboveRiver, 9 stop colour map (0..18, linear sRGB), cell lookup with 3x3 sub-pixel averaging, NODATA transparent -> white; 600 x 900 |
| 04 | Landcover polygons fill #ece9e0, forest #5e8f52, stroke 0.5 px #c9c4b8 |
| 05 | As 04, forests with area < 50000 coloured #e8c86a (nested rule) |
| 06 | As 04, every polygon with area < 50000 (forest or not) coloured #e8c86a (later rule overrides) |
| 07 | Only lakes with area > 20000 (fill #e2edf4, stroke width 0) and the marked path (stroke 1 px #b8442f); marker null so no dots; huts hidden by marker null |
| 08 | As 07 plus the marker (white dot 7 px under red dot 4.5 px) at every vertex of the path, at the lake centroid and at the hut |
| 09 | Elevation 2-stop colour map 500..2100 (#4f7a4a -> #f4f1ee), 50 m cells averaged per pixel |
| 10 | Elevation 3-stop colour map |
| 11 | Elevation 5-stop colour map |
| 12 | Road lines 2 px #d0483a; labels "Road N" on european/national/county roads, Arial Bold 8 px #b8322a, 3 px white outline, curved with the line, spacing 80 px, no label where the line is too sharp or the label would overlap |
| 13 | As 12 with straight text rotated to the line direction at the middle of the text |
| 14 | Road lines 2 px; label = dot 7 px at the repetition + text at +7 px, left/middle aligned, same font as 12, minSpacing 40, both elements at each repetition |
| 15 | As 14 with `alternate: true`: dot and text in turn, one per repetition |
| 16 | Forest polygons: random 1 px dots, density 0.1, #5e8f52; stroke 0.5 px |
| 17 | As 16, density 0.3 |
| 18 | As 16, density 0.6 |
| 19 | Forest: stipple 32x32, every 4th column and every 4th row, set pixels #5e8f52 (bits 0x88888888 on rows 0, 4, 8, ...), anchored top left; stroke 0.5 px |
| 20 | Forest: stipple checkerboard (1 px), stroke 0.5 px |
| 21 | Forest: stipple diagonal lines (rows shifted one bit each), stroke 0.5 px |

## Files read outside this folder

none (apart from the system fonts `arial.ttf` and `arialbd.ttf`, loaded by the renderer as README allows; the tool output file of a large `cat` of clause_7_core.adoc was opened by the tool harness only, not by me)
