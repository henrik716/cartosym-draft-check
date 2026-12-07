# Third round of independent readings (2026-12-07)

Like round 2 ([`../round2/README.md`](../round2/README.md)), this round read only text that no independent reader had seen yet. The text was `main` at 4adfc94 with our open pull requests #233, #295, #300 and #301 merged onto it, as a local test merge (472f3b9, never pushed). Figures and images were left out.

- **Round B:** 21 rendering cases, one per panel: Annex C examples 12, 13 (#233) and 14 (#295), and the requirement examples for nested rules (#200), `[marked]` (#286), colorMap breaks (#288), labels along lines (`curvesWithLine`, `alternate`), random dot fills and stipple fills (#301).
- **Round C:** 224 expression cases: the 166 cases of [`../../../cases/`](../../../cases/) without `expect`, `note` and `disputed`, and 58 probes for unary minus and signs, operator priority (#225), grouping in parentheses (#300), minus signs in CartoSym-CSS values, updates of array elements written in CartoSym-CSS (#285), and symbolizers resolved after array updates and nested rules (#285, #200).

Each round had six runs, two each of Claude Opus (`b1`, `b2`, `c1`, `c2`), Claude Sonnet (`b3`, `b4`, `c3`, `c4`) and Claude Haiku (`b5`, `b6`, `c5`, `c6`). Two runs of the same model show whether a split comes from the text rather than from a difference between models. Each run was a fresh session given a sealed folder with the requirement text and the cases, under the instructions in `README-given-round-*.md`. A run could not see this repository, pycartosym, libCartoSym, the web or the other runs. Each run listed the files it read outside its folder: none (the Python packages and system fonts apart; one run, c4, opened the tool's saved copy of one of its own outputs). The case folders used neutral names (`case-NN`), and comments were removed from the styles. [`round-b-mapping.json`](round-b-mapping.json) maps the cases back to the examples. The scripts that built the folders and compared the results are in [`tools/`](tools/).

Every reader was a Claude model. A split between them is evidence that the text is open; agreement may also come from a bias the models share.

## Round B: rendering

[`compare-b/report.md`](compare-b/report.md) gives the share of pixels that differ clearly between each run and the draft renderer, and between the two runs of each model; [`compare-b/strips/`](compare-b/strips/) shows them side by side.

- **Same picture:** example 12 (visualization passes), example 14 (height above the river), nested rules, `[marked]`, colorMap breaks and the three stipples agree with the draft renderer to 0.2 % of pixels or better in all six runs.
- **Random dot fills:** the dots fall in different places in every run, as the text allows, but they cover the same share of the fill: 3.9–4.0 % at density 0.1, 11.4–11.8 % at 0.3, 23.0–23.6 % at 0.6.
- **Labels along lines:** 2–3 % differences, from fonts and label positions. Where repetitions start without `maxSpacing`, how sharp a bend curved text may follow, and the font metrics behind `middle` are open.
- **Example 13 (feature passes) splits:** three runs (b4, b5, b6) draw the tunnels darker than the other three and the draft renderer ([`compare-b/strips/case-02.png`](compare-b/strips/case-02.png)). Two causes:
  - *Opacity per element.* b4, b5 and b6 apply the tunnels' `opacity: 0.4` to the casing and the stroke one after the other, so the casing shows through the stroke. `/rec/core/opacity-together` recommends applying it to them together, and its NOTE says the choice is still under consideration.
  - *Rules without a pass condition in feature pass −1.* b6 applies every rule in every feature pass, so the roads and railways are also drawn in feature pass −1, under their own copy in pass 0. b1 and b2 note the same gap and draw a feature once only by a rule of their own. The text does not yet say that a rule without a `feature.pass` condition draws in pass 0 only (#207).
- **Rendering order:** five of the six runs note that the phases of `/req/vector/stroke` and `/req/vector/marker` (fills, then casings, strokes, centre lines and markers of all features with the same `zOrder`) do not say whether they span data layers, and that they conflict with the painter's algorithms in the commented-out text of clause 7 and Annex C, which also differ from each other.

## Round C: expressions

[`compare-c.md`](compare-c.md) lists the harness cases where a run differs from the expected value, and every probe.

- **Same result:** all six runs give the expected value in 147 of the 166 harness cases. Most of the rest differ in form only (`3` against `3.0`, a string with or without quotes).
- **Operator priority (#225), grouping (#300), signs:** every probe gives the same result in all six runs: `-2 ^ 2` is −4, `-2 ^ 0.5` is −1.414, `not a = 1 and b = 2` is `(not a = 1) and b = 2`, `(1 + 2) * 3` is 9, `(1, 2)` and `()` are arrays, `a in (1 + 2)` tests for 3, `position: 10 - 4` is a subtraction.
- **`2 ^ 3 ^ 2` is 64 in all six runs:** the priority table says operators of the same priority apply from left to right. Mathematics and most languages give 512.
- **`10 -4` and `a -4` are the tuple `[10, -4]` in all six runs,** also as a whole expression and with a property: clause 16's rule that a `-` after whitespace and before a number starts a new element of the tuple is not limited to tuple-valued properties. CQL2-Text reads both as subtractions.
- **`index` past the end of an array:** `/req/json/array-element-update` says `index` is "the zero-based index of an element of the array property", but example 4 writes `marker.elements[2]` on a marker of two elements, to add a Text (found by c1). An update with an index further out is an error in all six runs. An update of a marker that an earlier rule set to `null` gives three different readings (`null`, the default Dot updated, an error).
- **`visualization.scaleDenominator`** (harness case `core-scale`) is an error for four runs and the scale denominator for two. Clause 7 defines only `viz`, but Annex B's mapping table still writes `visualization.*`.
- **Tuples in CartoSym-JSON:** the schema allows `{x, y}` and `[x, y]`, and the examples use the object for `position` and the array for `hotSpot`. One run writes arrays throughout, another writes arrays when the values have units.
- Also noted: `accenti` on Cyrillic and Tajik letters still splits (no folding table); NULL in comparisons and arithmetic is only "as specified by CQL2".

## Check of the fixes

After this round, three changes were drafted: in #300, a `-` after whitespace and before a number starts a new tuple element only where a tuple can be given (elsewhere `a -4` is `a - 4`, as in CQL2-Text); `/req/json/array-element-update` lets `index` be the length of the array, to add an element at its end (as example 4 does); Annex B writes `viz.*`. [`check/`](check/) holds a check of them: three more sealed runs (`k1` Opus, `k2` Sonnet, `k3` Haiku) on the round's text with the two patches applied ([`check/p300.patch`](check/p300.patch), [`check/pfix.patch`](check/pfix.patch)), and 20 cases whose intended results were written down before the runs ([`check/check-intended.json`](check/check-intended.json)).

- All three runs give the intended result in every case the changed text settles: `10 -4`, `a -4` and `max(a -4, 0)` are 6, `[a -4 > 0]` is a subtraction, `position: 10 -4` and `position: x -4` are points, `size: 10 -4` on a Dot is a subtraction, `-10` stays a value in a `colorMap`; one or two appends, an update of the appended element in the same or a later rule, and example 4 at 1:4000 and 1:20000; `viz.sd`.
- The cases the text still leaves open got the same answer from all three: an `index` past the length and an update of a marker set to `null` are errors, `visualization.scaleDenominator` is NULL.
- k1 (Opus) found that "the rule applies on top of the parse tree" could make `a -4 * 2` `(a - 4) * 2`. The wording now says the `-` is read as if written `a - 4`, with the usual priorities, so `a -4 * 2` is `a - (4 * 2)`; and it names `position`, the `size` of an Image, a `color` and a `colorMap` entry as places where a tuple can be given, which k2 and k3 had to work out themselves. These two wording changes came after the check and have not been read by a run.
