# Notes: places where the text does not give the result, or can be read in more than one way

All 20 cases have a result in `results.json`. Code is in `evaluator/` (`cs.py`, `run.py`).

## A1. `a -4` and `10 -4`: subtraction or tuple (/req/cscss/expressions; clause 16 "Tuples and related implications"; grammar `NEGATIVE_NUMERIC_LITERAL`, `expression: tuple`)
- Words: "Where a tuple is expected, that is, as the value of one of the classes listed below that can be encoded as a tuple, a `-` that follows whitespace and comes directly before a number is also the sign ... Anywhere else, as in a selector, a function argument or the value of a numeric property, it is a subtraction"; "Whether a tuple is expected depends on the property, which the grammar does not show: a parse tree reads `a -4` as a tuple everywhere".
- Readings: (1) follow the grammar: tuple everywhere; (2) tuple only in tuple-valued properties, subtraction elsewhere; (3) a bare expression (check-01 to 04, no property at all) is neither a selector, an argument nor a property, so the prose list does not name it.
- Implemented: reading 2. A bare expression counts as "anywhere else", so `10 -4` is 6, `a -4` is 6, `max(a -4, 0)` is 6. `Huts[a -4 > 0]` is a selector, so `a - 4 > 0`.
- Relied on: "Anywhere else, as in a selector, a function argument or the value of a numeric property, it is a subtraction, as in CQL2-Text".
- Open: the text never says which properties are "tuple expected" as a complete list (the class list gives classes, not properties). I used: position, hotSpot, center, alignment, color, tint, blackTint, colorMap, opacityMap, dashPattern, colorChannels. `size` is not in the list for Dot (check-08), but an Image `size` accepts a point, so for Image it is unclear. A member whose class is unknown makes the rule undecidable for a parser that has no schema of property types.

## A2. `position: x -4` (check-07): a tuple whose first element is an identifier
- Words: "Each element of a tuple is an identifier, a variable ..., a hexadecimal color ..., or a number".
- Readings: (1) tuple (x, -4) -> point with x = property `x`, y = -4; (2) subtraction `x - 4` -> a single expression for a point-typed property (invalid or a type error).
- Implemented: (1), `{"x": {"property": "x"}, "y": -4}`. Relied on: "`position: 10 -4` is the point (10, -4)" and that identifiers are tuple elements.
- Open: the JSON form of a point. The schema (`unitPoint`) allows an array `[x, y]` and an object `{x, y}`. The examples in `examples/` use the object form, so I used it. A result written as `[10, -4]` would also validate.

## A3. JSON form of the result of `10 -4` as a numeric property (check-08) and in a selector
- Words: the JSON requirement says expressions are "based on the CQL2-JSON encoding"; clause 14: negation is `{"op": "-", "args": [a]}`; nothing says an implementation may fold constants.
- Readings: (1) `{"op":"-","args":[10,4]}` (no folding); (2) the folded number 6.
- Implemented: (1). Also: whether a plain numeric literal with unit and without is `6` or `{"px": 6}` is clear from schema (`unitValue`), but which operand order/shape the subtraction takes when one operand has a unit is not given.
- Also open: `/req/core/parameters` says that without a requirements class "specifying otherwise, only Literal Expressions ... are allowed as Parameter Values". `size: 10 -4` is then invalid unless the Parameter Values and Arithmetic classes are claimed. I assumed all classes are supported. Without that, check-08 would be an error.

## A4. The JSON form of a selector (check-05) when a layer name and an expression are combined
- Words: /req/cscss/selectors: "combining multiple expression selectors with a logical AND, ... short-hand data layer name selectors with a logical OR, and combining those two groups with a logical AND". Nothing says how a single name is encoded.
- Implemented: layer name -> `{"op":"=","args":[{"sysId":"dataLayer.id"},"Huts"]}` (taken from `examples/requirements/core-layers.cs.json`, which is an example, not normative text); two groups -> `{"op":"and","args":[layer, expr]}`. More than two expressions: one flat `and` with all args (could also be nested binary `and`s).
- Open: the order of args (layer first, as in the examples) is not stated in the text.

## A5. Color map entries (check-09, check-10): JSON form of the color, and of an invalid entry
- Words: "ValueColor (defining a value and color -- note that the color itself can be a tuple)"; schema `colorMap`: items are arrays of 2 to 3 with `prefixItems` number, color, string; `color` allows array `[r,g,b]`, web color name, or string `^#[0-9a-fA-F]{6}$`.
- Readings: `#000000` as the string `"#000000"` or as `[0,0,0]`. In `examples/5-coverage-dem.cs.json` and `14-coverage-rem.cs.json`, a hex color inside a colorMap stays a string, while `color: #b8322a` on a Dot becomes `[184,50,42]`. The text does not say when each form is used; both validate against the schema.
- Implemented: string in a colorMap (lower-cased), array for `color` members. Tuple `0 96 136 73` -> `[0, [96,136,73]]`.
- check-10: `100 -4` in a color map: in a tuple context, `-4` is a new tuple element, so the entry is (100, -4), whose color is the number -4, which is not a Color; reading with subtraction (100-4=96) leaves an entry with no color. Both give invalid; result is `{"error": ...}`. A third reading: a single number is a gray level for Color (not stated anywhere), which would give a valid result; I did not adopt it.

## A6. /req/json/array-element-update: update whose `index` is beyond the end (check-17)
- Words: "`index` property set to the zero-based index of an element of the array property, or to the number of elements of that array to add an element at its end". The text of the CSS side (/req/cscss/rules) says only "overriding only that portion of the property".
- Readings: index 3 on an array of 2: (1) invalid, so the style cannot be resolved -> error; (2) ignore the update, leaving the array unchanged; (3) pad/append at the end anyway.
- Implemented: (1) error. Relied on: the only two allowed indexes are "an element" or "the number of elements". But no sentence says what a Renderer does with any other index, so (2) and (3) are not excluded. Also unclear whether the error is for the whole style (all features) or only for the rule.
- Related: in check-12 `[2]` then `[3]` is valid because "the number of elements the array has when that update applies" has grown to 3 after the first (stated in the renderer part, good). In check-14 the update `[2]` comes from rule one and applies at index 2; the second rule changes it.

## A7. Array element update on an element that was just added, order within one rule, and across rules (check-13, check-14)
- Words: "applying the updates in the order of the array, so that when two updates have the same `index`, the later one applies"; NOTE: "Updates of the same array element in different styling rules, nested or not, apply in the order of the rules like any other property".
- Open: in CartoSym-CSS, `marker.elements[2]: Dot {...}; marker.elements[2].color: green;` in one rule. The text of the JSON says "All the updates of one array within a styling rule are written in the same array of updates, in the order in which they apply" (clause 17, not a requirement). It does not say how `marker.elements[2].color: green` is written in JSON. I used `{"index":2,"value":{"alter":true,"color":"green"}}`, and a full replace by the first update of the same index followed by the partial one. This is my construction.
- Whether a partial update (`alter: true`) of an element is a legal `value` is allowed by the schema (`graphic` has an `alter` branch) but the requirement says only that `value` is "the new value of that element".
- Implemented result: `[red 6px, white 3px, Dot 3px green]` for both 13 and 14.

## A8. Update of an element when the property is null or unset (check-18)
- Words: `Huts { marker: null; }` then `marker.elements[0].size: 4 px;`. /req/cscss/rules: "assignment of a value to a member of an object property ..., overriding only that portion of the property". /req/json/partial-update: "preserving the values of the properties not specified ... as set by earlier rules or by default values".
- Readings: (1) error: nothing to update (marker is null; element 0 would be a new element but only has a `size`, without a `type`, and a Dot/Text/Image is required by the schema); (2) the result is null (`/marker/elements` of a null marker); (3) a new marker is created from the default values (a default Dot, see the NOTE on the default Marker) with size 4 px; (4) the update starts from an empty object.
- Implemented: (1) `{"error": ...}`. No sentence in the text covers this case. The "default values" clause says an empty `marker: { }` yields the default Dot, which suggests (3) for some readers.

## A9. Resolved symbolizer: are expressions evaluated, are defaults added, what is the shape?
- Words (README): "the value found at `at` in the resolved symbolizer, written as CartoSym-JSON". /req/core/default-values: "A Renderer SHALL support using the default values ... for Symbolizer properties and object members which are not set by any selected StylingRule".
- Readings: (1) keep parameter value expressions as expressions (`"text": {"property":"name"}`); (2) evaluate them for the feature (`"text": "Hut"`). Also: (a) include default values of unset members (Dot `position`, Text `alignment`, `font`, ...); (b) leave unset members out.
- Implemented: (1) and (b). Relied on: "written as CartoSym-JSON" (an expression is a CartoSym-JSON value) and no list of which defaults a Dot has in the resolved form. The Dot defaults would be needed to resolve (a) and the text lists default values in a table I only partly read (Marker, Dot). The element order, the `type` member, and `alter` removal are also my choice: a resolved value has no `alter` member.
- For check-15/16: Text has no `font`, `alignment` etc. in my result.

## A10. Unit-less size and unit forms in the resolved Dots
- `size: 6 px` -> `{"px": 6}` (schema `unitValue`); a bare `6` -> `6`, and the table says "(none): For screen-space objects, defaults to pixels" but the JSON form of a unit-less size is not stated to equal `{"px": 6}`. I kept `{"px": ...}` only when written.
- Color names: `red` is stored as the web color name `"red"`, not as `[255,0,0]`, because the schema allows `webColorName`. The text says "Colors can also be expressed ... as an enumeration value" without saying a Producer should keep or expand it. A different reading expands to RGB; hex colors on Dots become `[r,g,b]` as in the examples, but remain strings in a colorMap (A5).

## A11. Unknown identifiers: `visualization.scaleDenominator` (check-20)
- Words: /req/core/scale: "the `sd` property of the `viz` System Identifier"; "This requirements class defines three System Identifiers"; /req/core/expressions-field-identifiers: "resolve an Identifier Expression to the value of the named feature property". Schema `knownSysId` lists `viz.sd` and no long name.
- Readings: (1) `visualization` is not a System Identifier, so `visualization.scaleDenominator` is a member access on a property `visualization`, which the feature does not have: NULL; (2) invalid expression (error); (3) a long alias of `viz.sd`: 25000.
- Implemented: (1) NULL. The text never says what a property that does not exist evaluates to, and `visualization.scaleDenominator` could be rejected at parse time. Relied on: CQL2 behaviour is not given in the folder, so I used NULL as for a NULL operand (/req/core/operations: "evaluating operation expressions with a null operand as specified by CQL2" - this does not say a missing property is NULL).
- Related: `viz.sd` with the system value 25000 gives 25000 (check-19); a missing system identifier value would also be undefined.

## A12. Operator priority details
- `^` is listed as one priority, "operators of the same priority are applied from left to right": so `2 ^ 3 ^ 2` is (2^3)^2 = 64, unlike the usual right grouping in mathematics. The same paragraph says "as in mathematics" for `-a ^ 2`. I implemented left-to-right (not covered by a case).
- `-2 ^ 2`: the grammar gives `(-2) ^ 2`, the prose says -4. Implemented -4 (prose, "applies on top of it"). A grammar-driven implementation gives 4.
- `div` is in the same row as `*`, `/`, `%`; `intDiv` is given as `div` in CSS but the JSON op name of `intDiv` and of `mod` is not stated (clause 14 gives only `neg` as `-`). I used `div` and `%`.
- `between` row says bounds are "numeric literals, identifiers, function calls or variables, combined with arithmetic operators" while the grammar `betweenBound` adds parentheses, member access and indexing.

## A13. Function call versus instance (`identifier ( ... )`)
- Grammar: `expCall: identifier LPAR arguments? RPAR` and `expInstance: identifier LPAR propertyAssignmentInferredList? SEMI? RPAR` accept the same text for `f(1, 2)`. The text does not say how to tell `Dot(size: 6)` from `max(a, b)` except through the name. I used a fixed list of class names (Dot, Text, Image, Color, ...) for instances. Any other identifier before `(` is a function call; a `{` always starts an instance.

## A14. Whitespace and the sign: `10 - 4`, `10-4`, `- 1`
- Not needed in the cases, but: "`-1` and `- 1` are one constant" yet "with whitespace after the `-`, as in `10 - 4`, ... the `-` is always a subtraction". `10 - 4` is "a number, minus, space, number": a sign needs "a value is expected", which I took to be the start of an expression or after an operator or an opening bracket.
- `a-4`: `a` followed by `-4` with no whitespace before: lexer rules give IDENTIFIER MINUS NUMERIC_LITERAL, which is a subtraction. The same for `a -4` outside tuple context (A1).

## A15. `$variables`, `variables` and `definitions`
- No case uses them. /req/variables/definition says the application may override a defined variable "at run time", but not whether an override of a variable used inside another variable's definition applies in that definition too. I implemented: override value wins over the definition, evaluated at the point of use.

## A16. Multiple rules, selector evaluation to NULL and top-level structure (resolved cases)
- Core clause: "A `selector` evaluating to null does not evaluate to true, so it does not select" (stated). A bare `[staffed]` with a boolean property true is a selector with a property operand; the text says selectors are "expressions" that evaluate to true or false, not that a property can be used directly as a boolean. I implemented: selected only if the value is exactly `true`.
- The style `Huts { ... }` rule at top level, then another `Huts { ... }` rule: later rules override earlier at the same level; the nested rules are applied after the parent's own properties (stated in /req/cscss/rules).

## Files read outside this folder
none
