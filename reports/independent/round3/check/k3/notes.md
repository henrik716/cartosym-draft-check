# Notes: where the draft text leaves the results open

Evaluator: `evaluator/cartosym_eval.py` (run with `uv run --no-project python evaluator/cartosym_eval.py`).
Results: `results.json`, 20 of 20 cases have a result (3 are `{"error": ...}`: check-10, check-17, check-18; check-20 is `null`).

Scope of the evaluator: the operators and functions the cases use (arithmetic `- * / div % ^`, comparisons, `and`/`or`/`not`, `in`, `like`, `between`, `is null`, `max`, `min`, `abs`), the tuple and sign rules of clause 16, instances, arrays, `Dot` and `Text` graphics, array-element updates, and the rule cascade. Not implemented: the `a_*` array operators, the other math functions, `.include`, variables beyond the case values, and the `Color(...)` instance. The web colour names were read from the table in clause 16.

Each entry gives the requirement, the words that leave the result open, the readings considered, the reading implemented, and the words relied on.

---

## 1. A bare `a -4` outside any property (check-01 to check-04)

- Requirement: `/req/cscss/expressions`, and clause 16 "Tuples and related implications", paragraph beginning "A `+` or `-` before a number, where a value is expected".
- Open words: "Whether a tuple is expected depends on the property, which the grammar does not show". A case gives a bare expression with no property, so the text does not say whether a tuple is expected.
- Readings considered:
  (a) subtraction, `10 -4` is 6 (the "anywhere else" reading);
  (b) a tuple value `[10, -4]`, because the parse tree reads it as a tuple "everywhere";
  (c) an error, because a tuple is not a scalar expression.
- Implemented: (a). check-01 = 6, check-02 = 6, check-03 = true, check-04 = 6.
- Words relied on: "Anywhere else, as in a selector, a function argument or the value of a numeric property, it is a subtraction"; "`[a -4 > 0]` is `[a - 4 > 0]`". The bare top-level case is not named in the text; I took it as "anywhere else".

## 2. `visualization.scaleDenominator` (check-20)

- Requirement: `/req/core/scale`, and `/req/core/expressions-system-identifiers`.
- Open words: "defining expressions using the `sd` property of the `viz` System Identifier". The text does not say what an unknown identifier, or a member access on an unknown name, evaluates to.
- Readings considered: (a) NULL, because it is a feature property that is absent and member access on NULL is NULL; (b) an error, because the name is not a System Identifier.
- Implemented: (a), result `null`. The JSON schema's `knownSysId` rejects unknown `sysId` values, but the CartoSym-CSS grammar accepts any identifier, and the text sets no rule for the CSS case.
- Words relied on: `/req/core/scale`, "using the `sd` property of the `viz` System Identifier"; the schema comment "a misspelled identifier is rejected" (clause 17) covers JSON `sysId` only.

## 3. Array index beyond the end (check-17) and index equal to the length (check-11 to check-14, check-12)

- Requirement: `/req/json/array-element-update`. Clause 16 says only "overriding only that portion of the property" (`/req/cscss/rules`).
- Open words: the requirement defines the JSON form (`index`, `value`), and says an index equal to the number of elements "adds its `value` as a new element at the end". The CartoSym-CSS form `marker.elements[2]: ...` is not given a clause of its own. An index larger than the length is not mentioned.
- Readings considered: (a) index = length appends; index < length replaces; index > length is an error; (b) index > length appends or pads; (c) index > length is ignored.
- Implemented: (a). check-11, check-13, check-14 append at index 2; check-12 appends at 2 and 3; check-17 is an error.
- Words relied on: `/req/json/array-element-update`: "or to the number of elements of that array to add an element at its end"; "An update whose `index` is the number of elements the array has when that update applies adds its `value` as a new element at the end of the array"; and "applying the updates in the order of the array".

## 4. `marker: null` followed by `marker.elements[0].size: 4 px` (check-18)

- Requirements: `/req/parameter-values/null` (table: "Marker or Label | `null`, emptying its graphical elements"), `/req/core/default-values` (NOTE: "`marker: { elements: [] }` also unsets it").
- Open words: the table gives the NULL value of a parameter whose expression evaluates to NULL. It does not say what a literal `marker: null` does, and whether a partial update of element 0 of an empty list creates a new element.
- Readings considered: (a) `marker` is empty; the update of element 0 appends a graphic with only `size`, which has no `type`, so the result is an error; (b) `marker: null` removes the marker, and the update is a no-op; (c) `marker: null` gives `null` for `/marker/elements`.
- Implemented: (a), result `{"error": "a graphic in elements has no type"}`.
- Words relied on: the `/req/json/array-element-update` index rule (index = 0 = length appends); the JSON schema for `graphic` (a graphic without `alter` needs `type`).

## 5. Which properties take a tuple (check-06, check-07, check-08, check-15, check-09, check-10)

- Requirement: clause 16, "Tuples and related implications", and the sign rule in the same clause.
- Open words: the text gives the classes that can be written as tuples (`Point`, `UnitPoint`, `TextAlignment`, `Color`, `ValueColor`, `ValueOpacity`, `Quaternion`, `Vector3D`, `dashPattern`). It does not list the properties, and it says the choice "depends on the property, which the grammar does not show".
- Implemented: the tuple context is set by property name: `position`, `colorMap`, `color`, `hotSpot`, `alignment`, `dashPattern`, `tint`, `blackTint`, `center`. `size` is not a tuple, so `size: 10 -4` is a subtraction (check-08 gives `{"op":"-","args":[10,4]}`).
- Words relied on: "Where a tuple is expected, that is, as the value of one of the classes listed below ... a `-` that follows whitespace ... starts a new element of the tuple"; "Anywhere else, as in a selector, a function argument or the value of a numeric property, it is a subtraction".
- Note: `position` on a `Dot` is a `UnitPoint`, so `10 -4` is `[10, -4]` (check-06). `x -4` (check-07) gives `[{"property":"x"}, -4]`.

## 6. The colour map entry `100 -4` (check-10)

- Requirement: clause 16 ("ValueColor (defining a value and color -- note that the color itself can be a tuple)"), clause 17 `colorMap` schema (`{ "$ref": "#/$defs/color" }` as the second item).
- Open words: the text does not say whether an entry whose colour is a bare number is an error or is read another way.
- Implemented: error, `{"error": "colorMap colour -4 is not a Color"}`, because `-4` is not a `Color` (a colour name, hex string, three components, or an object).
- Words relied on: JSON schema `colorMap` items (second item a `color`); the `color` definition lists names, hex, three components and objects only.

## 7. Resolved output: are expression values evaluated? (check-15, check-16)

- Requirement: the case type "resolved" in the README, and `/req/parameter-values/expressions` ("resolving the result to the data type expected by the Symbolizer property").
- Open words: "the value found at `at` in the resolved symbolizer, written as CartoSym-JSON". The text does not say whether a parameter whose value is a feature expression (`text: name`) is written as the expression or as its value for the feature.
- Readings considered: (a) evaluate per feature (`"text": "Hut"`); (b) keep the expression (`{"property":"name"}`).
- Implemented: (a). check-15 gives `{"type":"Text","text":"Hut","position":[12,0]}`.
- Words relied on: "once every rule of the style that selects it has been applied"; `/req/parameter-values/expressions`.

## 8. Unit-less positions and sizes in CartoSym-JSON (check-06, check-07, check-15)

- Requirement: `/req/vector/units` ("A Renderer SHALL support applying the appropriate unit transformation"), and clause 16 "Units of measure" table: "(none) ... For screen-space objects, defaults to pixels".
- Open words: whether a number without a unit is written as a bare number or as `{"px": n}` in CartoSym-JSON.
- Implemented: a bare number (`[10, -4]`), because the JSON `unitValue` allows a numeric expression. A unit is written as `{"px": 6}`, as in clause 17's `unitValue`.
- Words relied on: JSON schema `unitValue` (a `numericExpression` or an object with one unit key); clause 16 table "(none)" row.

## 9. Data-layer shorthand in the selector (check-05)

- Requirement: `/req/cscss/selectors` ("combining those two groups with a logical AND"), and clause 7 `dataLayer` section: "In CSCSS, the <layerid> syntax is equivalent to [dataLayer.id = '<layerid>']".
- Open words: the JSON schema has one `selector` expression per rule. It does not show how a layer name plus an expression is written.
- Implemented: `{"op":"and","args":[{"op":"=","args":[{"sysId":"dataLayer.id"},"Huts"]}, <expression>]}`.
- Alternative: write only the expression (the layer name then has no JSON form).

## 10. Negative sign before a number and the `^` operator (not exercised, recorded for the record)

- Requirement: clause 16 "Operator priority" and the paragraph "When the base of `^` is a number with a `-` sign, the sign applies to the result". The grammar (`expConstant`) reads `-2 ^ 2` as `(-2) ^ 2`, and the text says the result is -4. The evaluator follows the text (-4). No case uses it.

## 11. Smaller points

- `intDiv` (`/req/arithmetic/int-div`) versus `div` (clause 14 table; clause 16 priority table lists `div`): the CartoSym-CSS name is `div`, the requirement name is `intDiv`. No case uses it.
- `a_equals` is in-order in the requirement, with a TODO in the source about CQL2 sets (`rc-array-relations.adoc`, "see #154"). No case uses it; the evaluator does not implement `a_*`.
- The default `marker` is a single `Dot` (clause 7 default values). It is used when no rule sets `marker`.

---

## Reading list

Files read outside this folder: none.
