# Notes: where the text leaves the result open

Evaluator: `evaluator/` (`lexer.py`, `parser.py`, `convert.py`, `evaluate.py`, `run.py`), run with
`uv run --no-project python -I evaluator/run.py <this folder>`. No case has `cql2_json`, so every expression was parsed from `cql2_text`, converted to CartoSym-JSON and evaluated from that JSON. All 20 cases have a result in `results.json`.

The parser is typed: it knows which property expects a class that can be written as a tuple (UnitPoint, Color, ValueColor, ValueOpacity, TextAlignment, dashPattern). There a `NEGATIVE_NUMERIC_LITERAL` token (whitespace, `-`, number) starts a new tuple element. Everywhere else the token is split into a binary `-` and a number.

---

## 1. A bare expression: is a tuple expected? (check-01, check-02)

- Requirement: `/req/cscss/expressions`; clause 16, "Tuples and related implications" (`cscss-tuples-sign`); grammar comment in `CartoSymCSSParser.g4`.
- Words: "Where a tuple is expected, that is, as the value of one of the classes listed below that can be encoded as a tuple, a `-` that follows whitespace and comes directly before a number is also the sign of that number … Anywhere else, as in a selector, a function argument or the value of a numeric property, it is a subtraction". The grammar comment adds: "`a -4` parses as a tuple everywhere".
- Open point: an expression evaluated on its own, as in these cases, is none of the listed places. It is not a selector, an argument or a property value.
- Readings: (a) "Anywhere else" covers it, so `10 -4` is 6; (b) the parse tree is a tuple, so the result is the array `[10, -4]`; (c) for `a -4`, the array `[10, -4]` after evaluation.
- Implemented: (a), so check-01 is `6` and check-02 is `6`. Relied on: "Anywhere else … it is a subtraction, as in CQL2-Text", and "Whether a tuple is expected depends on the property": with no property, no tuple is expected.

## 2. Subtraction reading: token rewrite or tree rewrite? (check-03, check-05; affects any `a -4 * 2`)

- Requirement: `/req/cscss/expressions`; clause 16 `cscss-tuples-sign`.
- Words: "a parse tree reads `a -4` as a tuple everywhere, and the rule in this paragraph applies on top of it"; "`[a -4 > 0]` is `[a - 4 > 0]`".
- Open point: the tuple binds tighter than every operator in the grammar (it comes before the operations in `expression`). If the rule is applied "on top of" the parse tree, the tuple node `(a, -4)` becomes `a - 4` as one unit, so `a -4 * 2` would be `(a - 4) * 2`. If it is applied as CQL2-Text reads it, the result is `a - (4 * 2)`. For `>` both readings agree, which is why check-03 and check-05 are not affected.
- Readings: (a) token level: `-` is a binary minus with normal priority; (b) tree level: replace the tuple node by a subtraction node.
- Implemented: (a). Relied on: "it is a subtraction, as in CQL2-Text" and the operator priority table (priority 4 `*` before priority 5 `-`).

## 3. A sign at the start of a tuple element vs the start of an expression (check-09)

- Requirement: `/req/cscss/expressions`; lexer `NEGATIVE_NUMERIC_LITERAL`.
- Words: "A `+` or `-` before a number, where a value is expected, is the sign of that number".
- In `colorMap: [ -10 #000000, …]`, the lexer produces `NEGATIVE_NUMERIC_LITERAL` (` -10`) right after `[`. Nothing comes before it to subtract from, so it is the constant -10. This is not ambiguous, but it relies on the `expConstant: … | NEGATIVE_NUMERIC_LITERAL UNIT?` alternative.

## 4. How a converter writes values in CartoSym-JSON (check-06, -07, -09, -11 … -16)

- Requirement: `/req/json/schema` and the examples in clause 17 and `examples/`.
- Open point: the schema allows several forms for the same value, and the text doesn't say which one a converter writes:
  - UnitPoint: an array `[10, -4]` or an object `{"x": 10, "y": -4}` (`$defs/unitPoint`, `oneOf`).
  - Color: `"#b8322a"`, `[184, 50, 42]`, `{"r":…}` or a web colour name (`$defs/color`).
  - Numbers: the examples write `position: 10 -4` as `{"x": 10.0, "y": -4.0}` (`11-natural_earth_continents.cs.json`) and colour-map values `0` as `0.0` (`14-coverage-rem.cs.json`), but `size: 7 px` as `{"px": 7}`.
  - The examples aren't consistent among themselves: `#b8322a` becomes `[184, 50, 42]` in a marker (`4-vector-point.cs.json`), while `#32127a` stays `"#32127a"` in a colour map (`14-coverage-rem.cs.json`).
- Implemented: UnitPoint as `{"x", "y"}` (the form in every example that has `position`); hex colours kept as the hex string, as written (valid under `^#[0-9a-fA-F]{6}$`); web colour names as strings; numbers kept as written, as integers (`10`, not `10.0`). Units as `{"px": 6}`, as in the examples and `$defs/unitValue`.
- Consequence: check-06 is `{"x": 10, "y": -4}`. A reader who copies the examples exactly gets `{"x": 10.0, "y": -4.0}`, and one who takes the array form gets `[10, -4]`. Check-09 and the resolved cases could have `[0, 0, 0]` and `[184, 50, 42]` instead of hex strings.

## 5. A tuple element that is an identifier (check-07)

- Requirement: `/req/cscss/expressions`; clause 16.
- Words: "Each element of a tuple is an identifier, a variable …, a hexadecimal color such as `#ff0000`, or a number"; "a `-` that follows whitespace and comes directly before a number is also the sign of that number, which then starts a new element of the tuple".
- Readings: (a) `position: x -4` is the point (x, -4), with `x` a feature property; (b) since `x` isn't a number, `x -4` is the expression `x - 4`, which is not a point (an error, or a UnitPoint-valued expression); (c) `x` is an enumeration value.
- Implemented: (a), giving `{"x": {"property": "x"}, "y": -4}`. Relied on: the rule depends only on the expected class ("Where a tuple is expected"), not on the element before the `-`. UnitPoint has no enumeration values, so the identifier is a property ("Identifier Expression … referring to feature properties", `/req/core/expressions-field-identifiers`).

## 6. Is Dot `size` a "numeric property"? Should a converter fold constants? (check-08)

- Requirement: `/req/cscss/expressions`; schema `$defs/dot` (`size`: `unitValue`).
- Words: "Anywhere else, as in … the value of a numeric property, it is a subtraction".
- Open points: (1) Dot `size` is a `unitValue`, which isn't one of the tuple classes, so I treat it as numeric. Image `size` may be a UnitPoint, though, so the answer depends on the graphic's class. (2) The text doesn't say whether a converter writes `10 - 4` as an operation or as its value.
- Implemented: `{"op": "-", "args": [10, 4]}`, with no constant folding. A converter that folds constants gives `6`.

## 7. `100 -4` in a colour map (check-10)

- Requirement: `/req/cscss/expressions`; clause 16; schema `$defs/colorMap`.
- Words: the tuple classes include "_ValueColor_ (defining a value and color -- note that the color itself can be a tuple)".
- Open point: is an element of the `colorMap` array a place "where a tuple is expected"? The property's value is an array, not a ValueColor. Example 14 (`0 #32127a, …`) only works if the answer is yes.
- Readings: (a) yes, so `100 -4` is the tuple (100, -4) and `-4` is not a colour, which makes the style invalid; (b) no, so `100 -4` is `96`, a ValueColor without a colour, which is also invalid; (c) take `-4` as a single colour component, which isn't valid either (a colour has three components from 0 to 255).
- Implemented: (a), giving `{"error": "… the number -4 is not a color"}`. Every reading gives an error, but the reason differs.

## 8. Two updates of the same index in one rule (check-13)

- Requirement: `/req/json/array-element-update`, part 3; `/rec/json/array-element-update-same-index`.
- Words: "applying the updates in the order of the array, so that when two updates have the same `index`, the later one applies".
- Open point: `marker.elements[2]: Dot {…blue}; marker.elements[2].color: green;` becomes two updates with index 2. The first adds an element and the second is a partial update (`alter`) of it. "The later one applies" can mean: (a) apply both in order, so the later one changes only `color` of the element the earlier one added; or (b) only the later one counts. Under (b), the partial update has no element 2 to alter (the array has 2 elements), so the result is an error or a typeless element.
- Implemented: (a), so the third Dot is `{size 3 px, color green}`. Relied on: "applying the updates in the order of the array" and "An update whose `index` is the number of elements the array has when that update applies adds its `value`". The text also doesn't say how the CSS member path after an index (`elements[2].color`) is written in JSON. I assumed `{"index": 2, "value": {"alter": true, "color": "green"}}`, from the clause 17 sentence "This mechanism can be combined with the partial update of objects".
- The recommendation says a Consumer SHOULD warn here. That doesn't change the result.

## 9. Should the resolved symbolizer evaluate expressions and fill in defaults? (check-15, and every resolved case)

- Requirement: `/req/core/symbolizer`, `/req/core/default-values`, `/req/parameter-values/expressions`.
- Words: "portraying data using the Symbolizer properties resulting from all selected StylingRules, using the default values for properties not set by any selected rule"; "evaluating Expressions used as Parameter Values for each feature".
- Open points: (1) Is `text: name` in the resolved symbolizer `"Hut"` (evaluated for this feature) or `{"property": "name"}`? (2) Should members left unset (Text `alignment` default `left top`, Dot `opacity` …) appear in the result?
- Implemented: expressions are evaluated with the feature's properties, so `"text": "Hut"`. Defaults are not added: the result holds only what the rules set. The README asks for "the symbolizer that this feature is drawn with", which supports evaluating. Nothing says whether defaults belong in that value.

## 10. An index past the end of the array (check-17)

- Requirement: `/req/json/array-element-update`, parts 1 and 3; `/req/cscss/rules`, part 2.
- Words: "`index` property set to the zero-based index of an element of the array property, or to the number of elements of that array to add an element at its end".
- Open point: `marker.elements[3]` on a two-element array is neither. The text doesn't say what happens: an invalid style, an update that is ignored, or padding. The array length depends on which rules are selected, so this can only be found when the style is resolved, not when it is parsed.
- Readings: (a) error; (b) ignore the update, leaving 2 elements; (c) append at the end anyway, giving 3 elements; (d) pad with default or null elements.
- Implemented: (a), `{"error": "cannot be resolved: … index 3 is neither an element … nor its number of elements (2)"}`. Relied on: the requirement defines only those two meanings of `index`.

## 11. Updating an element of a marker that was set to null (check-18)

- Requirement: `/req/json/array-element-update`, `/req/json/partial-update`, `/req/cscss/rules` part 2; clause 7 NOTE after `/req/core/default-values`.
- Words: "preserving the values of the properties not specified in an object whose `alter` property is `true`, as set by earlier rules or by default values"; "`[…] { marker: null; }` … An empty list of elements (`marker: { elements: [] }`) also unsets it, while an empty `marker: { }` still yields the default Dot".
- Readings: (a) the earlier rule set `marker` to null, so there's no element 0 to update: error; (b) the update is ignored and the marker stays null, so `/marker/elements` is `null`; (c) the partial update falls back to the default values (the default Marker is a "Single default Dot"), giving `[{"type": "Dot", "size": {"px": 4}, "color": "white"}]`; (d) a null marker has 0 elements, index 0 equals that count, so the update appends an element. That element would be only `{size: 4 px}` with no `type`, which can't be resolved.
- Implemented: (a), `{"error": "cannot be resolved: cannot set marker.elements: its parent was set to null"}`. Relied on: "as set by earlier rules or by default values". An earlier rule did set the value (to null), so the defaults don't come back, and a member of null can't be altered.

## 12. `visualization.scaleDenominator` (check-20); how CSS tells System Identifiers from properties (check-19, check-05)

- Requirement: `/req/core/scale`, `/req/core/expressions-system-identifiers`; clause 7 "System Identifiers"; schema `$defs/knownSysId`.
- Words: "This requirements class defines three System Identifiers, each referring to an object: `viz`, the Visualization being rendered …"; "A Renderer SHALL support resolving the `sd` property of the `viz` System Identifier".
- Open points: (1) The UML class is called `Visualization`, and the `sd` row reads "Current visualization scale denominator", so a reader could take `visualization.scaleDenominator` as an alias. The text doesn't define one. (2) Otherwise it is an ordinary identifier, so a feature property. The text doesn't say what an identifier that names no property of the feature evaluates to (NULL or an error). (3) CartoSym-CSS has no marker telling `viz.sd` (a `sysId`) apart from `a` (a `property`). I used the roots listed in `knownSysId` (`viz`, `dataLayer`, `feature`, `capabilities`, `vendor`). The text doesn't say what happens when a feature has a property called `viz`.
- Readings for check-20: (a) NULL (absent feature property); (b) error (unknown identifier); (c) 25000 (alias).
- Implemented: (a), `null`. The property name is the dotted name `visualization.scaleDenominator`: CartoSym-JSON has no member-access operation, so the dotted name goes into `{"property": …}`. Check-19 is `25000`.

## 13. Selector of a rule with a layer name and an expression (check-05)

- Requirement: `/req/cscss/selectors`; clause 7 example ("the `<layerid>` syntax is equivalent to `[dataLayer.id = '<layerid>']`").
- Open point: the text gives the logic (layer names OR, expressions AND, the two groups AND) but not the JSON shape: the argument order, and whether three or more selectors become a nested binary `and` or one n-ary `and`.
- Implemented: `{"op": "and", "args": [<dataLayer.id = 'Huts'>, <expression>]}`, the shape used in the `.cs.json` examples (layer test first).

## 14. Smaller points

- check-04: `max` belongs to the Math Functions class (`/req/math/max`), not to the class the case names. Its arguments are "a function argument", so `a -4` is a subtraction (clause 16 says this explicitly).
- Integer vs number: `10 - 4` gives the integer 6. The arithmetic table types `sub` as `number`, and every integer is also a number (clause 7 "Data Types"), so `6` and `6.0` are the same value.
- The spec's own example sheets: my parser reads 79 of the 82 `.cscss` files. It fails on the other three only because I didn't model the classes they use (`DATE(...)`, some instances whose class is inferred). That doesn't affect the cases.

---

Files read outside this folder: none.
