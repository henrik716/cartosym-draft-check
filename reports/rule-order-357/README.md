# Rule order (#357): drawing by the style's rules instead of by data layer

`Options.rule_order="rules"` against the default `"data-layer"`, on kits 12 and 13 of `passes.py`, with the data layers given in both orders. Run `uv run python reports/rule-order-357/make.py reports/rule-order-357`.

| Composite | Panels |
|---|---|
| `rule-order-12-shared-zorder.png` | Text now, Roads first / Rails first; Rule order, Roads first / Rails first |
| `rule-order-13-translucent-passes.png` | Text now, Zones first / Roads first; Rule order, Zones first / Roads first |
| `annex-c-feature-passes-whole-feature-per-zorder.png`, `annex-c-feature-passes-per-feature.png` | Annex C "feature passes" example, N50 Oslo data (identical SVGs apart from ids) |

The single panels are `<kit>-<data-layer|rules>-<first layer>-first.png`.

Simplifications: the drawing rule compares a property's value as a whole (`stroke`, not `stroke.width`) before expressions are evaluated; grid cells are drawn first in data order, not by drawing rule; a translucent group (opacity "whole") is still drawn as one unit, at the place of its first feature by drawing rule.
