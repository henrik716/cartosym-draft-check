# Notes: where the text does not give the result

Evaluator: `evaluator/` (lexer.py, parser.py, convert.py, evaluate.py, resolve.py; `run.py` writes results.json, `crosscheck.py` compares my CSS-to-JSON conversion with every `cql2_json` given in cases.json). For all cases that have both forms, my parse of `cql2_text` gives the same CartoSym-JSON as the given `cql2_json`, except `core-scale` (see N1).

All 224 cases have a result. 4 are errors: `core-scale`, `css-04`, `css-06`, `resolve-05`.

The entries are ordered by how much they change results, most first.

---

## A. Tuples, signs and subtraction (clause 16 "Tuples and related implications", grammar)

### A1. A tuple written as a whole expression (`minus-10`, `minus-14`)
- Requirement: /req/cscss/expressions (clause 16, cscss-tuples-sign)
- Words: "A `-` that follows whitespace and comes directly before a number is also the sign of that number, which then starts a new element of the tuple, as in CSS: `position: 10 -4` is the point (10, -4)." and, in the grammar, `NEGATIVE_NUMERIC_LITERAL : [ \t\r\n]+ '-' NUMERIC_LITERAL;`, with `tuple` an alternative of `expression`.
- What is open: the rule is lexical, so `10 -4` and `a -4` are tuples in any context, but the text only says what a tuple means "where a POINT is expected" / where a class "can be encoded as tuples" is expected. Nothing says what a tuple evaluates to when no type is expected, nor whether it is then allowed.
- Readings: (a) an array of the element values, `[10, -4]`; (b) an error (a tuple only where a tuple-able class is expected); (c) a subtraction, 6, as in CQL2-Text, where `10 -4` is `10 - 4`.
- Implemented: (a), `[10, -4]` for both (with `a` = 10).
- Relied on: "A tuple must be able to replace either: an array of coordinate values, ..." and the token rule above, which leaves no room for reading (c) in CartoSym-CSS.

### A2. A subtraction where a point is expected (`css-01` `position: 10 - 4`, `css-02` `position: 10-4`)
- Requirement: /req/cscss/expressions; /req/json/schema
- Words: "With whitespace after the `-`, as in `10 - 4`, or none before it, as in `10-4`, the `-` is a subtraction." The JSON Schema, `unitPoint`: `"if": isExpressionObject, "then": idOrFnExpression`, and `idOrFnExpression` with an `op` only allows `conditionalOrFunctionCall`, whose `op` excludes the numericOperators (`+`, `-`, ...).
- What is open: (1) the grammar itself is ambiguous here: `expConstant: (PLUS | MINUS)? NUMERIC_LITERAL`, with whitespace on a hidden channel, also matches `- 4` and `-4` as signed constants, so the parser rules allow `10 - 4` and `10-4` to be the tuple (10, -4); only the prose decides. (2) The subtraction is a number where a UnitPoint is expected, and its CartoSym-JSON (`{"op": "-", "args": [10, 4]}`) does not validate against the schema at `position`.
- Readings: (a) write the operation as it is; (b) error, because a Producer "SHALL generate CartoSym-JSON which validates against the ... JSON Schema"; (c) evaluate the constant to 6 and write that.
- Implemented: (a), `{"op": "-", "args": [10, 4]}`, because the style sheet is valid CartoSym-CSS (the README asks for an error only then) and /req/parameter-values/expressions allows "any type of Expression" for "any Symbolizer property".
- Relied on: the clause 16 sentence above (subtraction, not tuple), and /req/parameter-values/expressions.

### A3. A tuple where one value is expected (`css-04` `Dot { size: 10 -4 }`)
- Requirement: /req/cscss/expressions; /req/vector/dot
- Words: as A1 ("... which then starts a new element of the tuple"); Dot `size` is "a uom-qualified `size`", `unitValue` in the schema.
- Readings: (a) error, a tuple (two values) where a single unit value is expected; (b) write the tuple as an array `[10, -4]` (schema-invalid); (c) read the `-` as subtraction because no tuple is expected here (the sign rule only says "where a value is expected").
- Implemented: (a) error.
- Relied on: the token rule makes the tuple independent of context; the list of "classes ... that can be encoded as tuples" does not include a single length.

### A4. A parenthesized tuple element (`css-06` `position: 10 (-4)`)
- Requirement: /req/cscss/expressions; /req/cscss/grammar
- Words: "Each element of a tuple is an identifier, a variable (as in `position: @dx @dy`), a hexadecimal color such as `#ff0000`, or a number, which can have a sign and a unit"; grammar `tupleElement: idOrConstant | variable;`.
- Readings: (a) syntax error, `(-4)` is not a tuple element and nothing else juxtaposes two expressions; (b) the point (10, -4), taking `(-4)` as a grouped number.
- Implemented: (a) error.
- Relied on: the grammar rule and the sentence above.

### A5. A sign followed by whitespace at the start of a tuple (`css-07` `position: - 10 4`)
- Requirement: /req/cscss/expressions
- Words: "`-1` and `- 1` are one constant, the number -1, and not an operation on 1"; grammar comment "Above the unary operator, so that in `-4 2` the sign belongs to the first element".
- Readings: (a) the point (-10, 4); (b) a negation of the tuple (10, 4), which is not a number (error).
- Implemented: (a) `{"x": -10, "y": 4}`.
- Relied on: the two quotes above.

### A6. How a tuple for a UnitPoint is written in CartoSym-JSON (`cscss-tuple`, `cscss-tuple-negative`, `css-03`, `css-05`, `css-07`, `cscss-image-size-tuple`)
- Requirement: /req/json/schema, /req/vector/graphics, /req/vector/image
- Words: the schema `unitPoint` is `oneOf` an array of 2 or 3 `unitValue` or an object with `x`, `y`, `z`. No requirement says which form a CSS tuple becomes.
- The examples differ: `position: 10 0` is written `{"x": 10.0, "y": 0.0}` (vector-graphics, 4-vector-point, vector-fonts), while `hotSpot: 50 pc 100 pc` is written `[{"pc": 50}, {"pc": 100}]` (vector-image, 2-vector-polygon).
- Readings: (a) always an array; (b) always an object; (c) as in the examples: an object for numbers without units, an array when the values have units. Also: integers written as integers or as reals (`10` or `10.0`).
- Implemented: (c), with numbers as written (`{"x": 10, "y": -4}`; `[{"mm": 6}, {"mm": 4}]`).
- Relied on: the informative examples, the only text that shows a converter's output.

### A7. Signs in other positions (`minus-02`, `minus-04`, `minus-06`, `minus-12`, `minus-13`)
- Requirement: /req/arithmetic/neg, /req/arithmetic/pow, /req/cscss/expressions
- Words: "A `+` or `-` before a number, where a value is expected, is the sign of that number, with or without whitespace between them"; "When the base of `^` is a number with a `-` sign, the sign applies to the result".
- What is open: in `2 ^ -1` and `3 - -2` the ` -1` / ` -2` is lexed as `NEGATIVE_NUMERIC_LITERAL`, which the text describes as starting "a new element of the tuple". After an operator a value is expected, so I read it as the operand. In `- 2 ^ 2` the "sign applies to the result" rule is written for `-2 ^ 2`; I apply it also with whitespace, since `- 2` is "one constant".
- Implemented: `- 2 ^ 2` = -4, `2 ^ -1` = 0.5, `3 - -2` = 5, `+3` = 3, `2 + +3` = 5, `-2 ^ 0.5` = -(2^0.5) = -1.4142135623730951 (not NULL).
- Relied on: the quotes above, and "A `+` is only allowed as the sign of a number, as in CQL2: `+1` is the number 1".

---

## B. Array element updates and the cascade

### B1. An update past the end of the array (`resolve-05`: `marker.elements[3]` on 2 elements)
- Requirement: /req/json/array-element-update
- Words: "an `index` property set to the zero-based index of an element of the array property"; "updating only the array elements identified by `index`, preserving the other elements".
- What is open: index 3 is not an element, and the text says nothing about it. The example 4-vector-point already uses `marker.elements[2]` on a 2-element marker (index = length) to add a Text, so updates past the last element are used by the examples, but a gap (index > length) is not covered.
- Readings: (a) error, the value cannot be resolved; (b) ignore the update; (c) append at the end; (d) fill index 2 with a default Dot (or null) and set index 3.
- Implemented: index = length appends (as the example does); index > length is (a), an error.
- Relied on: "the zero-based index of an element of the array property" and the 4-vector-point example.

### B2. A partial update of a property set to null (`resolve-06`: `marker: null;` then `marker.elements[0].size: 4 px`)
- Requirement: /req/json/partial-update, /req/json/array-element-update, /req/core/default-values
- Words: "preserving the values of the properties not specified in an object whose `alter` property is `true`, as set by earlier rules or by default values"; clause 7 NOTE "An empty list of elements (`marker: { elements: [] }`) also unsets it"; parameter-values table "Marker or Label | `null`, emptying its graphical elements".
- Readings: (a) the marker stays null, there is no element 0 to update (result null); (b) error; (c) the update starts again from the default Marker ("Single default Dot"), giving `[{"type": "Dot", "size": {"px": 4}, "color": "white"}]`; (d) index 0 = length 0 of an empty list appends a Dot that has only a size.
- Implemented: (a), result `null`.
- Relied on: "the values ... as set by earlier rules": the earlier rule set null, which has no members or elements to preserve or update.

### B3. Two updates of the same element in one rule (`upd-03`)
- Requirement: /req/json/array-element-update, /rec/json/array-element-update-same-index
- Words: "All the updates of one array within a styling rule are written in the same array of updates, in the order in which they apply" and "when two updates have the same `index`, the later one applies"; the recommendation to warn.
- Readings: (a) write both updates in order; (b) merge them into one update (`size` 6 px), since in CartoSym-CSS the later assignment wins anyway.
- Implemented: (a) `[{"index": 1, "value": {"alter": true, "size": {"px": 4}}}, {"index": 1, "value": {"alter": true, "size": {"px": 6}}}]`.
- Relied on: "in the order in which they apply". Also open: whether `value` of a member-path update (`elements[1].size`) is `{"alter": true, "size": ...}`; the text only shows whole-element updates. I used `alter` because the element keeps its other members (/req/cscss/rules "overriding only that portion of the property").

### B4. Member assignment inside a new instance (`cscss-image-size-x`: `Image { ..., size.x: 6 mm }`)
- Requirement: /req/vector/image, /req/json/partial-update
- Words: "A UnitPoint sets the width (`x`) and the height (`y`), and if only one of them is set, the other follows the aspect ratio"; the JSON partial update uses `"alter": true`.
- Readings: (a) `{"x": {"mm": 6}}`; (b) `{"alter": true, "x": {"mm": 6}}`.
- Implemented: (a): the instance is new, so there is no earlier value to alter.
- Relied on: the clause 17 overview, where `alter` represents "a partial update to an object property of a symbolizer" set "by earlier rules or ... by defaults".

### B5. What a resolved symbolizer contains (`resolve-01` to `resolve-08`)
- Requirement: /req/core/symbolizer, /req/vector/dot
- Words: "using the default values for properties not set by any selected rule"; Dot `size` and `color` "are the same values as the `width` and the `color` of its stroke".
- Readings: write only the values the rules set, or also the defaults and the stroke members that mirror `size` and `color`.
- Implemented: only what the rules set (`{"type": "Dot", "size": {"px": 6}, "color": "red"}`), colors kept as written (`"red"`, not `[255, 0, 0]`).
- Relied on: README ("the value found at `at` in the resolved symbolizer, written as CartoSym-JSON"); none of the resolved values depends on a default here.

---

## C. Expression semantics

### C1. Associativity of `^` (`prio-05`: `2 ^ 3 ^ 2`)
- Requirement: /req/cscss/expressions (Operator priority), /req/arithmetic/pow
- Words: "Operators of the same priority are applied from left to right, except `? :`, which groups to the right."
- What is open: mathematics groups `^` to the right (512), and the text invokes mathematics for `-a ^ 2` ("as in mathematics"); the table names only `? :` as the exception.
- Implemented: left to right, `(2 ^ 3) ^ 2` = 64.
- Relied on: the sentence above.

### C2. `substitute` replaces which occurrences (`textfn-substitute`)
- Requirement: /req/text-manipulation/substitute
- Words: requirement "replacing a substring with another string"; table "`s` with occurrences of `a` replaced by `b`".
- Readings: all occurrences (`a+b+c`) or the first one (`a+b-c`).
- Implemented: all, `"a+b+c"`.
- Relied on: "occurrences" (plural) in the table.

### C3. `accenti` folding table (`textfn-accenti-tajik`, `textfn-accenti-cyrillic-seven`, `textfn-accenti-o-stroke`)
- Requirement: /req/text-manipulation/accent-insensitize
- Words: "evaluating the `accenti` function as the CQL2 `accenti` function, implementing accent stripping and diacritic folding"; NOTE "CQL2 does not name a folding table, so implementations can differ on individual letters. Diacritic folding also folds letters that Unicode does not decompose, such as `Ø` to `O` and `Ł` to `L` ... The closest published table is `DiacriticFolding.txt` of Unicode Technical Report #30" (not in this folder).
- What is open: whether Cyrillic letters with a descender, vertical stroke or hook (ҳ, Ҷ, ҷ, Ҹ, ҿ) and the Khakassian Che (Ӌ, ӌ) fold to х, Ч, ч, ҽ. The text admits implementations differ.
- Implemented: NFD, remove combining marks (except U+3099/U+309A, the dakuten and handakuten), and fold a letter whose Unicode name is "<base letter> WITH <mark>" to that base letter. This folds Ø, Ł, ҳ, Ҷ, ҷ, Ҹ, ҿ but not Ӌ/ӌ (their names have no "WITH"), nor ß or Æ. Results: o-stroke true, café true, Tajik true, seven-letter case false.
- Relied on: the NOTE's examples (Ø, Ł folded; ß, Æ kept; dakuten kept).

### C4. Wrong number or type of arguments (`fn-wrong-arity`, `fn-wrong-type`, `fn-standard-wrong-arity`)
- Requirement: /req/functions/call-expressions, /per/functions/type-casts
- Words: "A Renderer SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters of the Function, in number or type, after these conversions, to NULL"; "A Renderer MAY convert arguments of other types ... How such arguments are converted is not specified."
- What is open: the README asks for an error "where the text says the expression is invalid"; the text says NULL here, so it is not invalid. For `pow('a', 2)`, the permission lets a Renderer convert `'a'`, with an unspecified result.
- Implemented: NULL for all three; no type casts.
- Relied on: the requirement part quoted above.

### C5. Integer or real results (`arith-pow` 1024, `prio-06` 2.0, `math-sqrt` 4.0, `math-log10` 3.0, ...)
- Requirement: /req/arithmetic/*, /req/math/*; clause 7 Data Types
- Words: the arithmetic table gives every operator the type `number`; "Every `integer` value is also a `number` value"; only `div` is said to give "the real-valued quotient ... including when both operands are integers", and `round`, `floor`, `ceil` "return an `integer`".
- Readings: `2 ^ 10` is 1024 (integer) or 1024.0; `1 + 2` is 3 or 3.0.
- Implemented: `+`, `-`, `*`, `%`, `^` (with a non-negative integer exponent), `abs`, `min`, `max` keep integers; `/` and the other math functions give reals; `round`/`floor`/`ceil`/`div` integers. In JSON 1024 and 1024.0 are the same number, so this changes only the form.
- Relied on: the quotes above.

### C6. Indexing an array expression (`group-10`: `(1, 2)[1]`)
- Requirement: /req/cscss/expressions (priority table "indexing `[ ]`"), /req/core/arrays
- Words: the table lists indexing; nothing defines it (base, out of range, NULL).
- Readings: zero-based (2) or one-based (1).
- Implemented: zero-based, 2; out of range gives NULL.
- Relied on: "the zero-based index of an element" (/req/json/array-element-update), and `marker.elements[0]` in the CSS examples, which addresses the first element.

### C7. A property that the feature does not have (`null-property-missing-is-null`, `null-property-missing-compare`)
- Requirement: /req/core/expressions-field-identifiers
- Words: "resolving an Identifier Expression to the value of the named feature property".
- Readings: NULL, or an error (unknown property).
- Implemented: NULL: `"null" is null` is true, `"null" > 1` is NULL.
- Relied on: nothing explicit; NULL is "an unset value" (clause 7, literals), which a missing property is.

### C8. `null`, `true` and `false` in CartoSym-CSS (`null-*`, `null-property-named-*`)
- Requirement: /req/core/literals, /req/cscss/grammar
- Words: the lexer has no NULL, TRUE or FALSE token (they lex as IDENTIFIER); clause 7 "A null literal ... (CSCSS example: `null`)", "Boolean literals are a specialized type of enumeration literals"; clause 16 "In order to explicitly refer to the identifier, the identifier can be enclosed in double-quotes."
- What is open: the grammar alone makes `null` an identifier; whether `NULL`/`True` (other case) are literals too.
- Implemented: unquoted `null`, `true`, `false`, in any letter case, are literals; double-quoted they are properties (`"null"` = 5, `"true"` = false, `"false"` = true).
- Relied on: the quotes above.

### C9. A System Identifier this Part does not define (`core-scale`: `{"sysId": "visualization.scaleDenominator"}`)
- Requirement: /req/core/scale, /req/core/expressions-system-identifiers
- Words: "defining expressions using the `sd` property of the `viz` System Identifier"; the schema `knownSysId` lists `viz.sd` but not `visualization.*`, and rejects other identifiers ("so that a misspelled identifier is rejected"). But clause 7 itself writes `visualization.pass` in a NOTE ("A style can select on `visualization.pass`"), and the UML names the class `Visualization`.
- Readings: (a) error, unknown System Identifier; (b) an alias of `viz.sd`, giving 25000; (c) NULL. In CartoSym-CSS, `visualization.scaleDenominator` would also parse as a member of a feature property `visualization`, since only `viz`, `dataLayer`, `capabilities` (and `feature`, `vendor`) are named as System Identifiers.
- Implemented: (a) error.
- Relied on: /req/core/scale and the schema's `knownSysId`.

### C10. Backslash before a quote in a CSS text literal (not in a case, but in the text of /req/text-relation/like)
- Requirement: /req/text-relation/like, lexer `ESCAPED_QUOTE : '\'\'' | '\\\''`
- Words: "the pattern `'\\'` matches a single backslash".
- What is open: written in CartoSym-CSS, `'\\'` lexes as a backslash followed by the escaped quote `\'`, leaving the literal unterminated, so the example pattern cannot be written as shown. `text-like-escape` (`'50\%'`) is not affected.
- Implemented: the lexer as written; `'50%' like '50\%'` is true.

---

## D. Smaller points

- D1. `random()` (`math-random`) and `seededRandom` (`math-seeded-random-*`): the generator is "not prescribed"; I use SHA-256 of (seed, n) for `seededRandom`. The cases only test the range and repeatability, which any generator meeting /req/math/seeded-random passes.
- D2. `casei` (/req/text-manipulation/case-insensitize): "as the CQL2 `casei` function" without saying lower case or case folding; I use Unicode case folding. `textfn-casei` does not depend on it.
- D3. Font `size` without a unit (`cscss-font-size`): "(in pixels when no unit is given ...)" could be written `12` or `{"px": 12}`; I write `12`, as the schema's `unitValue` allows a plain number.
- D4. Style cases without `at` (`neq-selector*`): I return the whole CartoSym-JSON document (an empty JSON Pointer). The selector is written as CQL2-JSON (`{"op": "<>", ...}`).
- D5. Layer-name selectors combined with expressions (`Huts[kind = 'cabin']`) are written `{"op": "and", "args": [<dataLayer.id = 'Huts'>, <expr>]}` as in example 4-vector-point; this only matters for whole-document output.
- D6. `Image { image: { uri: 'hut.png' } }`: the schema's resource has `url`, not `uri`; since the resource object does not forbid other members, I keep it and do not report an error (no case looks at it).
- D7. `-7 div 2` and `-7 % 3`: `-7` is one constant, so `-(7 div 2)` and `(-7) div 2` agree (-3, and -1 for `%`); no ambiguity in the result.

---

## Files read outside this folder

none

(The tool harness saved the output of one of my commands, a listing of `spec/1-core/schemas/CartoSym-JSON.schema.json`, to a file outside this folder; I did not open that file and read the schema from this folder instead.)
