# Notes: where the text leaves the result open

The evaluator is in `evaluator/`: `lexer.py` and `parser.py` (from the two `.g4` files and clause 16), `tojson.py` (CartoSym-CSS to CartoSym-JSON, from clause 17, the schema and the examples), `evaluate.py` (expression evaluation), and `run.py`, which writes `results.json`. All 224 cases have a result. Where a case has `cql2_json`, that JSON is what I evaluated. As a check I also converted each such `cql2_text` with my own parser. The two agree for every case except `core-scale` (see A1).

Each entry gives the requirement, the words that leave the result open, the readings I considered, what I implemented, and the words I relied on. The most consequential entries come first.

## A. Expressions

### A1. `visualization.scaleDenominator` is not a System Identifier of this Part (case core-scale)
- Requirement: /req/core/scale (also /req/core/expressions-system-identifiers)
- Open words: Annex B (informative) lists `visualization.scaleDenominator`, `visualization.pass` and others in its System Identifier table, and a NOTE in clause 7 says "A style can select on `visualization.pass`". The normative text and the schema use only `viz`: "the `sd` property of the `viz` System Identifier" (/req/core/scale) and "`viz`, the Visualization being rendered" (clause 7).
- Readings: (a) `visualization.*` is an alias of `viz.*`, giving 25000; (b) it is not a System Identifier, so the expression is invalid; (c) in CSS it parses as member access on a feature property `visualization`, giving NULL.
- Implemented: (b), `{"error": ...}`.
- Relied on: clause 17, "checks it against the identifiers it knows (`$defs/knownSysId`) ... so that a misspelled identifier is rejected". `knownSysId` lists `viz.sd` and has no `visualization.*` entry. Also clause 7: "This requirements class defines three System Identifiers ... `viz` ... `dataLayer` ... `capabilities`".

### A2. Is `^` left- or right-associative? (prio-05, `2 ^ 3 ^ 2`)
- Requirement: /req/arithmetic/pow, /req/core/operations
- Open words: the priority table in clause 16 doesn't single out `^`. Mathematics, and many languages, group it to the right.
- Readings: left, `(2^3)^2 = 64`; right, `2^(3^2) = 512`.
- Implemented: left, 64.
- Relied on: clause 16, "Operators of the same priority are applied from left to right, except `? :`, which groups to the right." The ANTLR rule `expression arithmeticOperatorExp expression` has no `<assoc=right>` either, while the `?:` rule does.

### A3. A `-` sign on the base of `^` (minus-01, minus-02, minus-09)
- Requirement: /req/arithmetic/pow, /req/arithmetic/neg
- Open words: "When the base of `^` is a number with a `-` sign, the sign applies to the result, as a negation would" (clause 16). The grammar comment says the opposite of the parse tree: "So `-2 ^ 2` is read as `(-2) ^ 2` here; clause 16 makes it -4."
- Readings for `-2 ^ 0.5`: (a) `-(2 ^ 0.5)` = -1.4142…; (b) `(-2) ^ 0.5`, which /req/arithmetic/pow makes NULL. For `- 2 ^ 2` (whitespace after the sign) the readings are -4 and 4. Also open: whether the rule covers a sign that came from `NEGATIVE_NUMERIC_LITERAL` (`3 * -2 ^ 2`), and how far "applies to the result" reaches in `-2 ^ 2 ^ 2`.
- Implemented: the sign moves outside the `^` whenever the base is a signed number constant that isn't in parentheses. With whitespace after the sign too: `- 2 ^ 2` is -4 and `-2 ^ 0.5` is -1.4142135623730951. For chained `^`, only the first `^` is wrapped; no case tests this.
- Relied on: clause 16, "`-1` and `- 1` are one constant, the number -1" together with the paragraph quoted above, and the JSON it gives: `{"op": "-", "args": [{"op": "^", "args": [2, 2]}]}`.

### A4. A tuple used as a whole expression (minus-10 `10 -4`, minus-14 `a -4`)
- Requirement: the cases cite /req/arithmetic/sub. The text that decides them is the tuple paragraph of clause 16 (/req/cscss/expressions).
- Open words: "A `-` that follows whitespace and comes directly before a number is also the sign of that number, which then starts a new element of the tuple ... `position: 10 -4` is the point (10, -4)." The text never says what a tuple's value is outside a property that expects a Point, Color or similar.
- Readings: (a) the array `[10, -4]`; (b) the point `{"x": 10, "y": -4}`; (c) invalid, since no tuple type is expected; (d) subtraction, 14 and 6, which the text excludes. For `a -4`, the element `a` could be the property `a` (10) or the enumeration value `"a"`.
- Implemented: (a). `10 -4` gives `[10, -4]`. `a -4` gives `[10, -4]`, with `a` resolved as a property.
- Relied on: clause 16, "A tuple must be able to replace ... an array of coordinate values", and "Each element of a tuple is an identifier, a variable ..., a hexadecimal color ..., or a number". The tuples-sign paragraph rules out subtraction.

### A5. NULL operands: the text defers to CQL2, which isn't in the folder
- Requirement: /req/core/operations ("evaluating operation expressions with a null operand as specified by CQL2"), /req/core/logical
- Open words: "as specified by CQL2". Clause 7 spells out only the logical operators: "`false and null` is false, `true or null` is true, and `not null`, `true and null`, `false or null` and `null and null` are NULL". Nothing in the folder says what `null + 1`, `null = 1`, `null <> 1`, `null > 1` or `null like 'a%'` give.
- Readings: NULL (SQL three-valued logic); false; error.
- Implemented: NULL for arithmetic, comparisons (`=` and `<>` included), `like` and `between` whenever an operand is NULL. `isNull` gives true or false. The logical operators follow the clause 7 sentence.
- Relied on: the clause 7 sentence on logical operators, and the NOTE "An unknown value cannot be one of no elements ... As in SQL, `5 in (1, null)` is NULL". These treat NULL as an unknown value, in the SQL manner.
- A related conflict: the JSON Schema has no `null` among the operands of `=`, `+`, `like` and `isNull` (`scalarExpression`, `numericExpression`, `isNullOperand`), nor among the list elements of `in`. So `{"op": "+", "args": [null, 1]}`, `{"op": "isNull", "args": [null]}` and `{"op": "in", "args": [5, [1, null]]}` don't validate, although the text uses `5 in (1, null)` as an example. I evaluated them anyway, not as errors.

### A6. A property missing from the feature (null-property-missing-is-null, null-property-missing-compare)
- Requirement: /req/core/expressions-field-identifiers, /req/core/operations
- Open words: "resolving an Identifier Expression to the value of the named feature property". The text doesn't cover a property the feature doesn't have.
- Readings: NULL; error.
- Implemented: NULL. `"null" is null` is true and `"null" > 1` is NULL.
- Relied on: the example for /req/parameter-values/null, "a Dot size computed from the elevation, which only the mountains and peaks have", which expects features without the property to give NULL.

### A7. `accenti` folding table (textfn-accenti-tajik, textfn-accenti-cyrillic-seven)
- Requirement: /req/text-manipulation/accent-insensitize
- Open words: "implementing accent stripping and diacritic folding". The NOTE says: "CQL2 does not name a folding table, so implementations can differ on individual letters. Diacritic folding also folds letters that Unicode does not decompose, such as `Ø` to `O` and `Ł` to `L` ..., while letters that would need a one-to-many folding ... stay as they are."
- Readings: (a) NFD plus removal of combining marks only; then `Ø` doesn't fold, which contradicts the NOTE. (b) (a) plus a fixed list of Latin letters. (c) (a) plus every letter whose Unicode name is "<base> WITH <mark>", folded to <base> when that letter exists. (d) A full folding table such as UTR #30's `DiacriticFolding.txt`, which can't be read here.
- Implemented: (c). Japanese dakuten and handakuten (U+3099, U+309A) are kept. `ҷ` (CHE WITH DESCENDER) folds to `ч`, so the Tajik case is true. `Ӌ`/`ӌ` (KHAKASSIAN CHE, with no "WITH" in the name) don't fold, so `ҳҶҷҸҿӋӌ` vs `хЧчЧҽЧч` is false. A table that treats Khakassian che as a che with a diacritic would make it true. The text doesn't decide this, and says outright that implementations can differ.
- Relied on: the NOTE quoted above. Ø and Ł are "WITH STROKE" letters, so I took "letter with a diacritic part" to be the general rule.

### A8. Function arguments that don't match: NULL or error? (fn-wrong-arity, fn-wrong-type, fn-standard-wrong-arity)
- Requirement: /req/functions/call-expressions; also /per/functions/type-casts
- Open words: "SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters ... to NULL". This doesn't settle whether such a call is a valid expression in the first place: /req/math/pow says "An Encoding SHALL support defining a call to the `pow` standard function taking two numeric arguments". The permission allows a Renderer to convert other types, but "How such arguments are converted is not specified".
- Readings: NULL; invalid, giving an error; with type casts, `pow('a', 2)` could convert `'a'`.
- Implemented: NULL for all three, with no casts.
- Relied on: the requirement part quoted above, which is the only text that names a result.

### A9. Base of the indexing operator (group-10, `(1, 2)[1]`)
- Requirement: /req/cscss/expressions (the operator table lists "indexing `[ ]`")
- Open words: clause 16 names indexing in the priority table and gives no base and no rule for an index out of range.
- Readings: zero-based, giving 2; one-based, giving 1.
- Implemented: zero-based (2). An index out of range gives NULL.
- Relied on: /req/json/array-element-update, "the zero-based index of an element of the array property". CSS `marker.elements[1]` maps to `"index": 1` there (clause 17 example).

### A10. `a_equals` order (array-equals-order)
- Requirement: /req/array-relations/a-equals
- Open words: the requirement is clear ("each element of `a` is equal to the element of `b` at the same position"). The TODO after it says the choice against CQL2's set semantics "is not settled (see #154)".
- Implemented: ordered, so `a_equals((1, 2), (2, 1))` is false.

### A11. `casei` and `like` case sensitivity
- Requirement: /req/text-manipulation/case-insensitize, /req/text-relation/like
- Open words: "as the CQL2 `casei` function", and CQL2 isn't available here. `like` doesn't say whether it is case-sensitive.
- Implemented: Unicode case folding (`str.casefold`) for `casei`, and a case-sensitive `like`. A backslash escapes the next character, as the requirement states. The CSS lexer keeps `\` in `'50\%'`, because `ESCAPED_QUOTE` only covers `\'`.

### A12. `substitute`: every occurrence or the first only (textfn-substitute)
- Requirement: /req/text-manipulation/substitute
- Open words: "replacing a substring with another string" (requirement) against "`s` with occurrences of `a` replaced by `b`" (table in clause 15).
- Implemented: every occurrence, `'a+b+c'`, following the plural "occurrences".

### A13. `format`: what "match the conversion specifiers" means (textfn-format)
- Requirement: /req/text-manipulation/format and the NOTE in /req/functions/call-expressions
- Open words: "uses the conversion specifiers of the C `printf` function (ANSI C)" and "The arguments of `format` match when they match the conversion specifiers". The text doesn't say whether `%d` accepts 3.0, or `%s` accepts a number.
- Implemented: `%d`/`%i`/`%x`… need an integer, `%f`/`%e`/`%g` a number, and `%s` a string. A wrong number of arguments or a mismatch gives NULL. `format('%d items', 3)` is `'3 items'`.

### A14. Integer or real results
- Requirement: /req/arithmetic/*, /req/math/*, clause 7 Data Types
- Open words: the text says only that `/` is "real-valued", that `round`/`floor`/`ceil` return `integer`, and that `div` gives "the integer quotient". For `+ - * ^` on integers, and for `sqrt(16)` or `log10(1000)`, it doesn't say whether the result is an integer.
- Implemented: `+ - *` and `^` (with a non-negative integer exponent) keep integers. `/` and the other math functions return reals: `7 / 2` = 3.5, `8 / 2 / 2` = 2.0, `sqrt(16)` = 4.0. In JSON these compare equal to the integers in any case.

### A15. `seededRandom` and `random` values (math-seeded-random-*, math-random)
- Requirement: /req/math/seeded-random, /req/math/random
- Open words: "The generator is not prescribed".
- Implemented: SHA-256 of `seed:n`, mapped to [0, 1). The cases only test the range and repeatability, so they don't depend on the generator.

### A16. `true`, `false` and `null` are identifiers in the grammar
- Requirement: /req/core/literals, /req/core/expressions-field-identifiers
- Open words: the lexer has no token for boolean or null literals, so `null`, `true` and `false` lex as `IDENTIFIER`. Clause 7 gives `null` and `false` as literal examples.
- Implemented: unquoted `null`/`true`/`false` (any case) are literals. Double-quoted `"null"`, `"true"`, `"false"` are properties (null-property-named-*).
- Relied on: clause 16, Enumeration values: "the enumeration value takes precedence over an identifier ... In order to explicitly refer to the identifier, the identifier can be enclosed in double-quotes", and "Boolean literals are a specialized type of enumeration literals" (clause 7).

### A17. A ternary whose condition is NULL (not tested directly)
- Requirement: /req/conditional/else-exp, "when its `condition` does not evaluate to true".
- Implemented: NULL selects `elseExp`.

### A18. Variables defined by an expression and overridden at run time (var-override, var-defined-by-expression)
- Requirement: /req/variables/definition, /req/variables/expression
- Open words: "allowing an application to override the value of a defined variable at run time". The text doesn't say whether a definition that refers to another variable sees the overridden value, or when a definition is evaluated.
- Implemented: a run-time value replaces the definition. A definition is evaluated each time it is referenced, in the current context, so it does see overrides of the variables it refers to.

## B. Parsing CartoSym-CSS

### B1. The grammar is ambiguous for `10 - 4` and `10-4`
- Requirement: /req/cscss/grammar, /req/cscss/expressions
- Open words: `expConstant: (PLUS | MINUS)? NUMERIC_LITERAL ...` lets `10 - 4` parse both as a subtraction and as the tuple `10` `-4`. Only ANTLR's tie-break (the first alternative wins) settles it.
- Implemented: subtraction (css-01 and css-02 give `{"op": "-", "args": [10, 4]}`). A tuple starts only when the next token can only begin an element: a number, `NEGATIVE_NUMERIC_LITERAL`, a hex colour, an identifier or a variable. A `-` followed by a number after an element is a binary minus.
- Relied on: clause 16, "With whitespace after the `-`, as in `10 - 4`, or none before it, as in `10-4`, the `-` is a subtraction."

### B2. `- 10 4` (css-07)
- Open words: the grammar allows `tuple(-10, 4)` and also `-(10 4)`.
- Implemented: `{"x": -10, "y": 4}`.
- Relied on: the grammar comment, "Above the unary operator, so that in `-4 2` the sign belongs to the first element", and clause 16, "`-1` and `- 1` are one constant".

### B3. `10 (-4)` (css-06)
- Implemented: syntax error, since a parenthesised expression can't be a tuple element.
- Relied on: clause 16, "Each element of a tuple is an identifier, a variable ..., a hexadecimal color ..., or a number", and `tupleElement: idOrConstant | variable`.

### B4. An identifier followed by `(`: call or instance?
- Open words: `expCall` and `expInstance` both match `name(...)`.
- Implemented: a call, unless a `:` or `;` occurs at the top level of the parentheses. Only calls occur in the cases.

## C. CartoSym-JSON produced from CartoSym-CSS (style cases)

### C1. How a tuple is written for a UnitPoint (cscss-tuple, cscss-tuple-negative, css-03, css-05, css-07, cscss-image-size-tuple)
- Requirement: /req/cscss/expressions, /req/json/schema, /req/vector/graphics
- Open words: the schema's `unitPoint` accepts both an array (`minItems` 2) and an object `{x, y}`. The examples use both: every `position` is `{"x": 10.0, "y": -4.0}`, while every `hotSpot` is `[{"pc": 50}, {"pc": 100}]`. No text picks one.
- Readings: array `[10, -4]`; object `{"x": 10, "y": -4}`. Also integers against the examples' `10.0`.
- Implemented: `position` as an object (as in all the examples), `hotSpot` as an array, and Image `size` as an object (`{"x": {"mm": 6}, "y": {"mm": 4}}`). For the Image size I relied on the schema comment, "a point sets the width (x) and the height (y), either of which can be left out", which reads as the object form. Numbers keep their literal type (10, not 10.0).

### C2. A tuple for a Dot `size` (css-04, `size: 10 -4`)
- Requirement: /req/vector/dot, /req/cscss/expressions
- Open words: the grammar accepts it. The Dot `size` is a single uom-qualified number (schema `unitValue`), and the text doesn't say whether that makes the style sheet invalid.
- Readings: error; write the array `[10, -4]` and leave it to schema validation.
- Implemented: error.
- Relied on: /req/vector/dot, "a uom-qualified `size` property", and /req/json/schema, "A Producer SHALL generate CartoSym-JSON which validates against the CartoSym-JSON JSON Schema". `[10, -4]` wouldn't validate as `unitValue`.

### C3. An arithmetic expression where a UnitPoint is expected (css-01, css-02 `position: 10 - 4`; css-08 `size: (4 + 2) * 2`)
- Requirement: /req/parameter-values/expressions
- Open words: "resolving the result to the data type expected by the Symbolizer property". `10 - 4` gives a number, and the text never says how a number becomes a UnitPoint.
- Readings: write the operation `{"op": "-", "args": [10, 4]}`; fold it to `6`; reject it.
- Implemented: the operation is written unchanged, without folding constants.
- Relied on: clause 16 shows converters writing operations as they are: "A converter writes it to CartoSym-JSON as `{"op": "-", "args": [{"op": "^", "args": [2, 2]}]}`". The schema's `unitPoint` accepts an expression object (`isExpressionObject` → `idOrFnExpression`).

### C4. A member assignment inside a new instance (cscss-image-size-x, `Image { ..., size.x: 6 mm }`)
- Requirement: /req/cscss/rules, /req/json/partial-update, /req/vector/image
- Open words: the partial-update mechanism (`"alter": true`) is described for overriding "values ... set by earlier rules or by default values". The text doesn't say whether a dotted member in an instance initializer is also an alter.
- Readings: `{"x": {"mm": 6}}`; `{"alter": true, "x": {"mm": 6}}`.
- Implemented: `{"x": {"mm": 6}}`.
- Relied on: /req/vector/image, "if only one of them is set, the other follows the aspect ratio of the image", and the NOTE "`size.x` or `size.y` alone sets its size without changing its aspect ratio". An `alter` would instead preserve the default (the image's own size) for `y`.

### C5. A font size without a unit (cscss-font-size)
- Requirement: /req/vector/fonts
- Readings: `12`; `{"px": 12}`.
- Implemented: `12`.
- Relied on: "in pixels when no unit is given, as for any uom-qualified property". The schema `unitValue` accepts a plain number, and the examples write a unitless width as a plain number (`"width": 0.0`).

### C6. Two updates of the same element in one rule (upd-03)
- Requirement: /req/json/array-element-update
- Open words: whether a converter keeps both updates or merges them into one.
- Implemented: both kept, in order: `[{"index": 1, "value": {"alter": true, "size": {"px": 4}}}, {"index": 1, "value": {"alter": true, "size": {"px": 6}}}]`.
- Relied on: clause 17, "All the updates of one array within a styling rule are written in the same array of updates, in the order in which they apply", and the requirement, "when two updates have the same `index`, the later one applies". The recommendation to warn about such pairs implies they can occur.

### C7. Partial update of one member of an element (upd-02, `marker.elements[0].size: 8 px`)
- Open words: "This mechanism can be combined with the partial update of objects to only modify some properties of an object array element". No example shows the resulting JSON.
- Implemented: `{"index": 0, "value": {"alter": true, "size": {"px": 8}}}` inside `"marker": {"alter": true, "elements": [...]}`. The schema `graphic` has an `alter: true` branch that doesn't require `type`.

### C8. Named colours and other enumeration words
- Implemented: `red`, `blue` and other web colour names become the string (`"color": "blue"`), as in the examples (`"color": "white"`). A hex colour becomes `[r, g, b]`. Other bare identifiers in values become `{"property": ...}`.
- Relied on: clause 16, "In a context where an enumeration is expected, the enumeration value takes precedence over an identifier".

### C9. A style case without `at` (neq-selector, neq-selector-no-spaces, neq-selector-and)
- The README says the result is "the CartoSym-JSON value found at `at`". These cases have no `at`, so I returned the whole document (an empty JSON pointer).

## D. Resolving the symbolizer for one feature (resolved cases)

### D1. An update whose index is past the end of the array (resolve-05, `marker.elements[3]` on a 2-element array)
- Requirement: /req/json/array-element-update, /req/cscss/rules
- Open words: "an `index` property set to the zero-based index of an element of the array property". Index 3 isn't an element. Example 4 (`4-vector-point`) still sets `marker.elements[2]` on a 2-element marker, which can only mean appending.
- Readings: error; ignore the update; append at index 2; pad index 2 (with null or a default Dot) and set index 3.
- Implemented: index = length appends; index > length gives an error ("cannot be resolved").
- Relied on: the requirement text above (an index has to name an element) together with example 4 (the next position is allowed).

### D2. A partial update of a marker that an earlier rule set to `null` (resolve-06)
- Requirement: /req/json/partial-update, /req/core/default-values
- Open words: "preserving the values of the properties not specified in an object whose `alter` property is `true`, as set by earlier rules or by default values". The earlier rule set the whole marker to `null`.
- Readings: (a) start from the default Marker (a single default Dot, 10 px, white) and set `size` to 4 px; (b) the marker stays null, so there are no elements (result `null`); (c) a new marker whose only element is a partial Dot with `size` 4 px; (d) error.
- Implemented: (a), `[{"type": "Dot", "size": {"px": 4}, "color": "white"}]`.
- Relied on: the requirement words "or by default values", and clause 7, "Marker class default values: elements — Single default Dot" and "Dot class default values: size 10 px, color white".

### D3. How the resolved symbolizer is written
- Open words: a Dot's `size` and `color` "are the same values as the `width` and `color` of its stroke". The text doesn't say whether a resolved symbolizer "written as CartoSym-JSON" should also show `stroke`, or include defaults for properties nobody set.
- Implemented: only the properties set by the rules (plus the defaults D2 needs), without `stroke`.

### D4. Nested rules without a selector (resolve-04) and the order of nested and later rules (resolve-07, resolve-08)
- Not ambiguous: /req/core/nested ("a later selected nested rule overriding") and /req/core/rules give green, then size 9 px with colour blue (cabin) or red (hut). The layer selector `Huts` is `[dataLayer.id = 'Huts']`, as in clause 7: "the <layerid> syntax is equivalent to [dataLayer.id = '<layerid>']".

## E. Smaller points decided by the text (listed for completeness)

- `a in (1 + 2)` is a list of one element (clause 16, quoted). `5 in ()` is false, `null in ()` is false, `5 in (1, null)` is NULL, and `1 in (1, null)` is true (/req/core/relational).
- `round` rounds half away from zero (`round(-2.5)` = -3). `ceil`/`floor`/`round` return integers.
- `div` truncates toward zero (`-7 div 2` = -3), and `%` takes the sign of the first operand (`-7 % 3` = -1). Here it doesn't matter whether `-7` is a constant or a negation.
- Division, `div` and `%` by 0 give NULL. `pow` and `^` with base 0 and a negative exponent, or a negative base and a non-integer exponent, give NULL. `(0 - 2) ^ 3` = -8.
- `between` bounds stop at `and`: `a between 1 and 1 + 2 and b = 1` is `(a between 1 and 3) and (b = 1)` (clause 16, priority 7).
- `not a = 1 and b = 2` is `(not (a = 1)) and (b = 2)`; `not` is priority 8.
- `a = 1 = true` is `(a = 1) = true`, left to right. Clause 7's NOTE allows boolean operands of comparisons.
- `+3` is 3 and `2 + +3` is 5. A `+` is only a sign (clause 16).
- `max`/`min` take one or more arguments (`min(7)` = 7).
- The `is` / `is not` operators are accepted only with the `null` literal on the right ("Only used with `null` literal for second operand").

## Files read outside this folder

None. I opened, searched and imported only files inside this folder, plus the Python standard library. Two side effects outside it, neither of which was a read:
- the tool harness saved a preview of a command's output (`cat cases.json`) in its own folder outside this one. I didn't open that file.
- by mistake I once redirected output to `../c2_cases_expr.txt`, one level above this folder, and deleted it at once. I never read it.
