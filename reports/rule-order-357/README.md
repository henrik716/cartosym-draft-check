# Rule order (#357): drawing by the style's rules instead of by data layer

## The agreed text (Dec 20)

`rule_order="rules"` with `feature_pass_order="per-feature"` draws what was agreed on #357 and #229: in each visualization pass and `zOrder`, all data layers together, first the grid cells, then the features that no rule testing `feature.pass` selects, element by element, then those that such a rule selects, each drawn whole. Within each step the order is that of the rules: each rule that sets a Symbolizer property other than `label` moves the features it selects to the end. Only selectors count. Until Dec 20 the option followed our first proposal (Dec 18, 15:54 UTC): a rule counted only if it changed a value, `zOrder`, `opacity` and `visibility` were left out too, and whole features were drawn among the fills. The pictures below that use `"rules"` are the same with the fixed option.

`make_steps.py <spec checkout> <output image>` draws the spec's figure of the steps (`core-rule-order`).

Pixels that differ between the text on `main` (`feature_pass_order="whole-feature-per-zorder"`) and the agreed order, at zoom 1 for Annex C and 2 for the kits: 2-vector-polygon 6662, 3-vector-line 134, 4-vector-point 423, protected-areas 11273, rondane-overview 1081, visualization-passes 4143, feature-passes 4432, kit 12 574; the other kits and the coverage examples 0. The default options draw the same SVGs as before the fix.

Simplifications: a grid is one image, so its cells are not ordered by rules that test their values; a translucent group (opacity "whole") is still drawn as one unit, at the place of its first feature in the rule order (an open question on #357).

## The first proposal (Dec 18, 15:54 UTC)

`Options.rule_order="rules"` against the default `"data-layer"`, on kits 12 and 13 of `passes.py`, with the data layers given in both orders. Run `uv run python reports/rule-order-357/make.py reports/rule-order-357`.

| Composite | Panels |
|---|---|
| `rule-order-12-shared-zorder.png` | Text now, Roads first / Rails first; Rule order, Roads first / Rails first |
| `rule-order-13-translucent-passes.png` | Text now, Zones first / Roads first; Rule order, Zones first / Roads first |
| `annex-c-feature-passes-whole-feature-per-zorder.png`, `annex-c-feature-passes-per-feature.png` | Annex C "feature passes" example, N50 Oslo data (identical SVGs apart from ids) |

The single panels are `<kit>-<data-layer|rules>-<first layer>-first.png`.

## Rule order by feature type (the requirement as posted on #357, Dec 18, 17:37 UTC; superseded)

`Options.rule_order="rules-by-type"`: the data layers of a visualization pass and `zOrder` are still drawn one after the other, each on its own as with `"data-layer"`, but in the order that results from the order given, then the rules in the order written (nested after the parent): a rule whose selector, with those of its parents, tests the data layer and no property of a feature, and that sets a Symbolizer property other than `label`, moves the data layers it selects in the pass to the end. The features of a data layer are ordered the same way by the rules that test a property of a feature (a feature attribute or a `feature.*` identifier other than `feature.pass`), selected with feature pass 0. Run `uv run python reports/rule-order-357/make_by_type.py reports/rule-order-357` (about 8 minutes, most of it the Annex C examples).

| File | Content |
|---|---|
| `rule-order-by-type-12-shared-zorder.png` | Text now / Rule order by feature type, Roads first / Rails first: with the new rule order both layer orders give the Text-now "Roads first" picture (the `Rails` rule is written after the `Roads` rule, so Rails is drawn on top) |
| `rule-order-by-type-13-translucent-passes.png` | The same for kit 13, Zones first / Roads first: both give the Text-now "Zones first" picture |
| `<kit>-rules-by-type-<first layer>-first.png` | The single panels |
| `annex-c-<example>-data-layer.png`, `-rules-by-type.png`, `-side-by-side.png` | The Annex C examples of `doc_examples.py` that differ (2-vector-polygon, 3-vector-line, 4-vector-point, protected-areas, rondane-overview, visualization-passes, feature-passes) |

Pixels that differ (zoom 2 for the kits, zoom 1 for Annex C), `"data-layer"` against `"rules-by-type"`: kits 1 to 13 in the default layer order, none (0). Annex C: 1-core, 5 to 9 coverage examples 0; 2-vector-polygon 6662; 3-vector-line 134; 4-vector-point 423; protected-areas 11273; rondane-overview 1081; visualization-passes 4143; feature-passes 4432. `height-above-river` is not in this checkout of the spec. In visualization-passes the difference is in the order of the features inside the one data layer, `Transport` (rules on `class` and similar properties put the features they select later in the written order on top, where `"data-layer"` keeps the data order); the other examples were not checked one by one.

Simplifications: "selects in that pass" is tested by evaluating the combined selector with that `viz.pass` and feature pass 0 on a feature of the layer (a data layer without features, and a grid, move nothing); a rule counts as setting a Symbolizer property if its `symbolizer` has any key other than `label` (so `zOrder`, `opacity` and `visibility` count, unlike for `"rules"`); "tests the data layer" means any `dataLayer.*` or `featureType.*` identifier in the selectors; a property used only in a style `$variables` definition is not seen; the rules of included style sheets are taken in the place where the converter put them; a rule that tests the layer and a property moves only the features; with `casing_layers="all"` the layers are not drawn separately, so there the layer order only breaks ties; translucent whole-layer groups (opacity "whole") follow the order of the data layers.
