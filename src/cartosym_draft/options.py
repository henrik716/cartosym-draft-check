"""Switchable behaviors for judgement calls in the draft requirements.

Each field corresponds to a decision the requirements make where the spec text
did not settle it. The defaults follow the requirement text of the snapshot
(main, which has #133, plus the wording changes of #192).
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Options:
    # /req/core/opacity: the Symbolizer opacity multiplies the opacity of the
    # fill, the stroke and the marker graphics, not labels. "whole" applies it
    # to these parts together, as a group (/rec/core/opacity-together);
    # "per-element" multiplies it into each part separately, which meets the
    # requirement but lets them show through each other.
    opacity: str = "whole"
    # With visualization passes and "whole": one group per visualization pass ("per-pass", draft: each pass
    # is drawn after the whole map of the earlier ones), or one group for all passes of a data layer and
    # zOrder ("all-passes"), so a layer's passes don't show through each other.
    opacity_passes: str = "per-pass"

    # /req/casing/casing: "below" draws the casing beneath the main stroke.
    casing: str = "below"
    # Casing width: "extra" means it extends that much beyond each side of the
    # stroke (draft, per Jérôme); "total" means casing.width is the full width
    # of the casing band.
    casing_width: str = "extra"
    # Casing at crossings: "all-first" draws the casings of all features with
    # the same zOrder before their strokes, so crossings and junctions merge
    # (draft, per Jérôme and the painter's algorithm in clause 7);
    # "with-feature" draws each line's casing with its own stroke. Either way,
    # the fills of all features with the same zOrder are drawn first (Jérôme's
    # order on #198: fill, casing, main stroke, center line).
    casing_pass: str = "all-first"
    # Which features the casings of a zOrder cover: "per-layer" (draft) draws each data layer's fills, casings,
    # main strokes, center lines and markers before the next layer's, as /req/casing/casing says ("the casings
    # of all features of a data layer with the same zOrder") and the Rendering Order of clause 7 (for each
    # zOrder, for each data layer); also what separate QGIS or MapLibre layers do. "all" is the earlier reading,
    # where the casings of all data layers with the same zOrder merge; the text no longer allows it.
    casing_layers: str = "per-layer"
    # Feature passes and the drawing order: "per-element" draws, within a zOrder, the fills of all features,
    # then their casings, main strokes, center lines and markers, each feature's passes in turn within each
    # step (the requirement parts on drawing order and the painter's algorithm on main); "whole-feature"
    # draws each data layer of a zOrder on its own, and a data layer with a rule that tests `feature.pass`
    # feature by feature, all passes of a feature (fill, casing, stroke, center line, marker in each) before
    # the next, at the zOrder of its feature pass 0 (agreed on #198, Nov 18; Jérôme's outline on #233, Dec 9).
    # "whole-feature-per-zorder" does so only for the features of a data layer with the same zOrder as one
    # that a rule testing `feature.pass` selects, so the other zOrders of that data layer keep merged casings.
    # "per-feature" (proposed on #229, Dec 15): in each data layer and zOrder, first the features that no rule
    # testing `feature.pass` selects, element by element, then those it selects, each drawn whole.
    feature_pass_order: str = "per-element"
    # The order of drawing within a visualization pass and zOrder (proposed on #357): "data-layer" (draft) draws
    # each data layer on its own, one after the other (/req/casing/casing, the Rendering Order of clause 7);
    # "rules" (agreed with Jérôme on #357, Dec 18-20) draws the features of all data layers together, in the
    # order of the rules: starting in the order given, each rule that sets a Symbolizer property other than
    # `label`, taken in the order written, each nested rule after its parent, moves the features it selects to
    # the end, keeping their order. First the grid cells, then the fills of all features, their casings, main
    # strokes, center lines and markers, each step in that order; then the features drawn whole
    # (feature_pass_order), one after the other in that order. The agreed text (#229, option 3) is "rules"
    # with feature_pass_order "per-feature".
    # "rules-by-type" (an earlier proposal on #357, Dec 18, 17:37 UTC; superseded by "rules"): the data layers
    # of a pass and zOrder are still drawn one after the other, each on its own as with "data-layer", but in the order that results
    # from the order given, then the rules in the order written (nested after the parent): a rule whose
    # selector, with those of its parents, tests the data layer and no property of a feature, and that sets a
    # Symbolizer property other than `label`, moves the data layers it selects in the pass to the end. The
    # features of a data layer are ordered the same way by the rules that test a property of a feature
    # (selected with feature pass 0): each step takes them in that order, or, drawn whole, each feature in it.
    rule_order: str = "data-layer"

    # /req/vector/fonts: the unit of a font `size` given without one: "pt" (main: "a `size` specified in
    # points") or "px", like every other length (agreed on #100; the font-size PR writes `pt` in the
    # examples, so their figures are the same either way).
    font_size_unit: str = "pt"

    # /req/font-outlines/outline: "below" draws the outline beneath the glyphs.
    font_outline: str = "below"

    # /req/core/default-values: the default Marker is "Single default Dot"
    # (white, 10 px). "dot" applies it to every feature that sets no marker,
    # as the table says (and as intended, per Jérôme); "none" leaves it out,
    # which the gallery cards use to stay readable.
    default_marker: str = "dot"

    # /req/core/z-order: "higher-on-top" draws higher zOrder later.
    z_order: str = "higher-on-top"

    # Hatch angle direction from horizontal lines: "counter-clockwise" (the
    # figure of the default 45 degree hatch, and the tightened table), or
    # "clockwise" (the table before it was tightened).
    hatch_angle: str = "counter-clockwise"

    # /req/dashes/dash-pattern: unqualified dashPattern lengths in "px"
    # (draft), or as multiples of the stroke width ("stroke-width", as
    # MapLibre). Qualified lengths always follow their unit; `pc` is percent
    # of the stroke width (/per/dashes/dash-pattern-units).
    dash_units: str = "px"

    # /req/vector/image: default hot spot of an Image graphic, as a fraction
    # of its width and height: the centre (draft and libCartoSym; Jérôme
    # confirmed it after first saying top-left).
    image_hotspot: tuple[float, float] = (0.5, 0.5)

    # /req/arithmetic/div: "real" always returns a real quotient (draft);
    # "integer-if-both-integers" follows libCartoSym.
    division: str = "real"

    # Values where a string is expected, as proposed for #267 (spec branch `text-functions`). "main": Python's
    # own str() for a Text's `text` and in `concatenate` (`2614.0`, `True`), the other text functions give NULL
    # for an argument that is not a string, and a NULL `text` draws nothing. "as-text": the proposed
    # table-values-as-text (/req/core/text-conversion): whole numbers without a decimal point, the shortest
    # form for other numbers, `true`/`false`, arrays and instances unquoted, instance members sorted by name,
    # `[ ]`/`{ }` only around nested ones, `<geometry>`, `<null>` inside them; the same for the `string`
    # parameters of the text functions and for `%s` in `format`; and a NULL `text` shows `<null>`.
    text_values: str = "main"
    # /req/core/selector: "true-only" selects a feature only for `true` (main); "falsy", as proposed for #267,
    # for any value other than NULL, `false`, 0, the empty string and an empty array, so `[name]` works.
    selector_values: str = "true-only"

    # /req/stipples/ratio, /req/dot-patterns/*: how the dots look (#84).
    # "fill-1px": 1 px squares in the fill color; "dot-defaults": the Dot
    # class defaults (white, 10 px).
    dots: str = "fill-1px"

    # /req/labels/placement: "higher-wins" places the higher priority value
    # first; "lower-wins" treats 1 as the most important.
    label_priority: str = "higher-wins"
    # minSpacing / maxSpacing in "px" or in map units ("m").
    label_spacing_units: str = "px"
    # /req/labels/label: "on-top" draws labels in a separate pass above all
    # features; "with-feature" draws each label with its own feature.
    # /rec/labels/overlap: labels that would overlap are always omitted.
    label_pass: str = "on-top"
    # With "on-top" and visualization passes: the labels pass comes after all visualization passes
    # ("after-all", draft: "on top of all styled vector features") or at the end of the visualization pass
    # that sets the label ("own-pass"), under later passes. A feature's label comes from the first pass
    # in which it is drawn with one.
    label_viz_pass: str = "after-all"
    # Labels on lines: "straight" places each one as a whole, turned to the line's direction at its
    # position (draft); "curved" lays it along the line, Text bent glyph by glyph, other graphics turned to
    # the line where they are, kept upright, and left out where the line is shorter than the label or bends
    # too sharply (the proposal for #142: Jérôme on #142 and #241, "labels curving along the road").
    label_lines: str = "straight"
    # Labels on a polygon of several parts: at the centroid of "every" part (the draft says nothing, clause 10),
    # or at the "largest" part in view, plus the other parts in view of a similar area (at least
    # LABEL_PARTS_SIMILAR of it), at the centroid of what is in view (Jérôme on #311, 2026-12-08: "the largest
    # polygon in view of the feature", several "if 2+ disconnected regions of the same feature are of relatively
    # similar and significant area"; he would leave it open to the label placement engine).
    label_parts: str = "every"
    # /req/vector/marker: where a marker whose `placement` has no `at` is drawn: "all", at each point, each vertex
    # of a line and the centroid of each polygon (main), or "points" only, the default `[ points ]` of the
    # Marker `placement` proposed for #241. A marker with `placement: { at: [...] }` is drawn where it says in
    # both: `points`, `lineVertices`, `polygonVertices` (of rings), `lineInnerVertices`, `lineStart`, `lineEnd`
    # and `insidePolygon` (of each polygon), or their names before #324 (`vertices` for both kinds of vertices,
    # `interior`, `first`, `last`, `centroids`); an empty `at` or `at: null` places nothing.
    marker_at_default: str = "all"

    # /req/coverage/color-map, /req/coverage/opacity-map: "interpolate"
    # between entries, or "step" (each entry applies up to the next one).
    map_mode: str = "interpolate"
    # Values outside the map: "clamp" to the first/last entry, or "transparent".
    map_outside: str = "clamp"

    # /req/coverage/color-channels: how band values become 0..1 color
    # components. "as-given" uses them unscaled (draft: colorChannels is 0..1,
    # and the style scales the bands, as example 6 does); "reflectance" divides
    # Sentinel-2 L2A digital numbers by 10000; "display" divides by 3000, a
    # common true-color stretch.
    color_channels_scale: str = "as-given"

    # /req/coverage/gamma: "exponent" applies c ** gamma (draft); "inverse"
    # applies c ** (1 / gamma), as SE GammaValue does (> 1 brightens).
    gamma: str = "exponent"

    # /req/hill-shading/factor: "exaggeration" multiplies the horizontal
    # components of the surface normal by factor before normalizing it (draft,
    # as in Jérôme's renderer); "intensity" multiplies the darkening by factor
    # (the earlier draft text); "percent" uses factor / 100 as the intensity.
    hillshade_factor: str = "exaggeration"
    # /req/hill-shading/sun: azimuth "clockwise-from-north" (compass bearing)
    # or "counter-clockwise-from-east" (mathematical angle).
    hillshade_azimuth: str = "clockwise-from-north"  # draft: a compass bearing, per Jérôme

    # /req/gradients/angle: "math" (0 = towards the right, counter-clockwise;
    # draft, per Jérôme) or "css" (0 = towards the top, clockwise).
    gradient_angle: str = "math"
    # /req/gradients/position, /req/gradients/size: relative to the feature's
    # bounding box ("feature") or to the whole map ("map").
    gradient_frame: str = "feature"

    def with_(self, **changes) -> Options:
        return replace(self, **changes)
