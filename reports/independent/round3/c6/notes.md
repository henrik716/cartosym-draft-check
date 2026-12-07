# Notes: independent evaluation of the expression requirements (c6)

## How the results were made

- `evaluator/cql.py`: tokenizer and parser for CartoSym-CSS / CQL2-Text expressions. The precedence follows the table in clause 16 ("Operator priority"). It also has the tuple rule, the signed-number rule and the `in (x)` rule. The evaluator works on the CQL2-JSON shape.
- For the 108 expression cases that have `cql2_json`, the JSON is evaluated. For the other 85, my parse of `cql2_text` is evaluated. For all 108, my parse of `cql2_text` gives exactly the given `cql2_json` (see `evaluator/crosscheck.txt`, which is empty). That agreement is a check on the parser, not on the spec reading.
- `evaluator/cscss.py`: CartoSym-CSS statement parser, the CartoSym-JSON encoding of style cases (clause 17: `alter` for partial updates, `{index, value}` for array updates), and the resolver for resolved cases (rules in order, nested rules after their parent's own properties, layer names and `[ ]` selectors).
- `evaluator/run.py` writes `results.json`: 224 entries. Five are `{"error": ...}`: `core-scale`, `css-04`, `css-06`, `resolve-05`, `resolve-06`.
- No CQL2 implementation was used. The CQL2 rules that clause 7 cites ("as specified by CQL2") are not in this folder, so the null rules below are my own reading.

## Open points

Each entry gives the requirement, the words that leave it open, the readings I considered, what I implemented, and the words I relied on.

### 1. `10 -4` and `a -4`: tuple or subtraction (minus-10, minus-14; also cscss-tuple-negative, css-03)

- Requirement: `/req/cscss/expressions`. The case minus-10 is filed under `/req/arithmetic/sub`.
- Open words: clause 16, "Tuples": "`10 -4` is the point (10, -4)", and "With whitespace after the `-`, as in `10 - 4`, or none before it, as in `10-4`, the `-` is a subtraction." The lexer token NEGATIVE_NUMERIC_LITERAL does the same.
- Readings: (a) subtraction, 6; (b) tuple, [10, -4]; (c) an error, because a bare tuple has no type outside a class.
- Implemented: (b). minus-10 gives [10, -4] and minus-14 (`a -4`, a = 10) gives [10, -4].
- Relied on: the clause 16 tuple paragraph and the lexer comment. The clause does not say what a bare tuple evaluates to as an expression. I used the array form.

### 2. Sign separated from the number by a space: `- 10 4` (css-07), `- 2 ^ 2` (minus-02), `- 1` (minus-11)

- Requirement: `/req/cscss/expressions`.
- Open words: clause 16 says "`-1` and `- 1` are one constant". The lexer's NEGATIVE token needs the digit right after `-`. The parser rule `expConstant: (PLUS | MINUS)? NUMERIC_LITERAL` covers both.
- Implemented: the space is allowed, so `- 10 4` is the tuple (-10, 4).
- Low risk. The prose and the parser agree; only the lexer token is narrower.

### 3. `-2 ^ 2` (minus-01, minus-02, minus-05, and `-a ^ 2` in minus-03)

- Requirement: `/req/arithmetic/pow` with `/req/arithmetic/neg`.
- Open words: `rc-arithmetic` says negation is "applied after `pow`". Clause 16 says "`-2 ^ 2` is -4", and the grammar alone reads (-2)^2 = 4.
- Implemented: -4, following clause 16. `(-2) ^ 2` gives 4.

### 4. Associativity of `^` (prio-05, `2 ^ 3 ^ 2`)

- Requirement: clause 16 "Operator priority".
- Open words: "Operators of the same priority are applied from left to right". `^` has its own row.
- Readings: left to right, (2^3)^2 = 64; or mathematical right to left, 2^9 = 512.
- Implemented: 64. Note that it is the opposite of usual maths notation.

### 5. Null operands: which results are NULL (core-operations, many cases)

- Requirement: `/req/core/operations`: "A Renderer SHALL support evaluating operation expressions with a null operand as specified by CQL2."
- Open words: CQL2 is not in the folder. Clause 7 states only: `false and null` is false, `true or null` is true, `not null`, `true and null`, `false or null` and `null and null` are NULL.
- Implemented, from my own knowledge of CQL2 and not checked: `null + 1`, `null = 1`, `null <> 1`, `null > 1` and `null like 'a%'` are NULL. `null` in `(1, null)` is NULL (stated in clause 7). `null is null` is true.
- Cases: null-arithmetic, null-equal, null-not-equal, null-compare, null-like, null-not, null-or-false, null-in-null-element. These need a check against CQL2.

### 6. A property missing from `properties`

- Requirement: `/req/core/expressions-field-identifiers`.
- Open words: the text says only that the identifier is resolved "to the value of the named feature property".
- Implemented: NULL. So `"null" is null` with no such property is true and `"null" > 1` is NULL (null-property-missing-is-null, null-property-missing-compare).

### 7. Function call with the wrong number or type of arguments: NULL or error (fn-wrong-arity, fn-wrong-type, fn-standard-wrong-arity)

- Requirement: `/req/functions/call-expressions`: "A Renderer SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters of the Function, in number or type, after these conversions, to NULL."
- Open words: the README asks for `error` where the text says an expression is "invalid or cannot be evaluated".
- Implemented: NULL, because the requirement says so for this case.
- Readings: error, as for a syntax error.

### 8. `a_equals` on arrays: order (array-equals-order)

- Requirement: `/req/array-relations/a-equals`.
- Open words: the text says "in the same order". The file has a TODO(review) that cites #154: CQL2 treats arrays as sets, and Jérôme prefers ordered arrays.
- Implemented: ordered. `a_equals((1, 2), (2, 1))` is false. The text is explicit, so I followed it.
- Readings: set semantics, true.

### 9. Accent folding for `accenti` (textfn-accenti-tajik, textfn-accenti-cyrillic-seven, textfn-accenti-o-stroke)

- Requirement: `/req/text-manipulation/accent-insensitize`.
- Open words: the NOTE says folding follows Unicode TR30 DiacriticFolding.txt, "a withdrawn draft with a few known errors", and that letters such as Ø and Ł are folded. The table is not in the folder.
- Implemented: NFKD, combining marks removed (Japanese dakuten and handakuten kept), a small table for Ø Ł Đ Ħ Ŧ ı, and a table for Cyrillic letters with descenders written from memory.
- Confidence: Ø→O is clear and gives true. The two Cyrillic cases depend on my guessed table, so treat them as unknown. textfn-accenti-tajik gives true (ҷ→ч); textfn-accenti-cyrillic-seven gives false (ҿ→х but ҽ→ч).

### 10. `casei`

- Requirement: `/req/text-manipulation/case-insensitize`.
- Open words: "two strings differing only in letter case compare as equal once `casei` is applied".
- Implemented: Python `casefold()`. Only ABC/abc is tested.

### 11. `visualization.scaleDenominator` (core-scale)

- Requirement: `/req/core/scale`. The clause text says "using the `sd` property of the `viz` System Identifier".
- Open words: the case uses a name that Part 1 does not define. The case's `system` supplies a value for it, and `cql2_json` gives `{"sysId": ...}`, which the schema's knownSysId rule rejects.
- Implemented: error (unknown system identifier), even though `system` supplies 25000. The alternative is 25000.

### 12. Tuples in style JSON: array or object (cscss-tuple, cscss-tuple-negative, css-03, css-05, css-07, cscss-image-size-tuple)

- Requirement: `/req/cscss/expressions` with clause 17.
- Open words: the schema's `unitPoint` is `oneOf` an array of 2 or 3 unitValues or an object `{x, y, z}`. Clause 17 does not say which form a tuple becomes.
- Implemented: array. For example position `10 -4` gives [10, -4] and `size: 6 mm 4 mm` gives [{"mm": 6}, {"mm": 4}].
- Alternative: `{"x": 10, "y": -4}`.

### 13. Expressions as style parameter values (css-01, css-02, css-08)

- Requirement: `/req/json/expressions`: "A Producer SHALL encode Selector and Symbolizer Parameter Value expressions based on the CQL2-JSON encoding".
- Open words: the case asks for "the CartoSym-JSON value found at `at`". Is that the encoded expression or its evaluated value?
- Implemented: the encoded expression, e.g. css-01 gives `{"op": "-", "args": [10, 4]}` and css-08 gives the `*` of `+`. The evaluated values would be 6 and 12.
- Schema note: for `position` (unitPoint) the schema accepts an expression only if it is a function call or property; arithmetic ops are excluded. So css-01 and css-02 are not schema-valid as written, even though the CSS is.

### 14. `size: 10 -4` on a Dot (css-04)

- Requirement: `/req/cscss/expressions`; clause 16 lists the classes that a tuple may replace (UnitPoint, TextAlignment, Point, Color and others).
- Open words: whether a tuple given where a unitValue is expected is a syntax error, a type error, or a list.
- Implemented: error. Dot's `size` is a unitValue and that class is not on the list.

### 15. `10 (-4)` (css-06)

- Requirement: `/req/cscss/expressions`. The grammar has no rule for a value followed by a parenthesised group inside a tuple.
- Implemented: error (syntax). Low risk.

### 16. Style cases with no `at` (neq-selector, neq-selector-no-spaces, neq-selector-and)

- Requirement: `/req/core/relational` with `/req/cscss/selectors`.
- Open words: the README says the result is "the CartoSym-JSON value found at `at`", but these cases have no `at`.
- Implemented: the whole CartoSym-JSON style document, which includes the selector in CQL2-JSON form.
- Readings: error (the case is malformed). The case should be fixed or the expected result stated.

### 17. Encoding of partial and index updates (cscss-image-size-x, upd-02, upd-03)

- Requirement: `/req/json/partial-update` and `/req/json/array-element-update`.
- Open words: clause 17 shows `alter` for `fill.color.r` and for `marker.elements[1]` with a whole value. It says the mechanisms "can be combined" but gives no example of an index update that also has an `alter` element.
- Implemented:
  - `size.x: 6 mm` gives `{"alter": true, "x": {"mm": 6}}`.
  - `marker.elements[0].size: 8 px` in an array of updates gives `{"index": 0, "value": {"alter": true, "size": {"px": 8}}}`.
- upd-03 has two updates to the same index in one rule. I kept both entries in order. `rec-json-array-element-update-same-index` says a consumer SHOULD warn, and nothing says to merge them.

### 18. Array update at an index past the end (resolve-05)

- Requirement: `/req/json/array-element-update`.
- Open words: "A Producer SHALL NOT mix updates and new elements in the same array" suggests that an update can add a new element, but no text says how an index equal to or past the length is handled.
- Readings: append at the end; error; fill with null.
- Implemented: error.

### 19. Setting a member of a null marker (resolve-06)

- Requirement: `/req/json/array-element-update` and `/req/core/default-values`.
- Open words: `marker: null` is "unset", but nothing says whether a later `marker.elements[0].size` starts again from the default marker.
- Readings: error (my choice); or restart from the default Dot with size 4 px and default colour white.
- Implemented: error.

### 20. Order of nested and parent rules (resolve-04, resolve-07, resolve-08)

- Requirement: `/req/core/nested`: "the Symbolizer of a selected nested rule inheriting from, and overriding, the Symbolizer properties of its parent rule."
- Implemented: a rule's own assignments come first, then its nested rules, whatever the textual order. The cases do not test a parent assignment after a nested block, so the choice has no effect on the results.

### 21. Indexing an array expression (group-10, `(1, 2)[1]`)

- Requirement: none directly. Clause 16 gives member access and indexing priority 1 but no base.
- Implemented: zero-based, as in the array update rule. Result 2.

### 22. Equal-precedence chains (prio-13, `a = 1 = true`)

- Requirement: clause 16, "All the comparisons have the same priority", applied left to right.
- Implemented: ((a = 1) = true) gives true. Boolean operands are allowed by clause 7's NOTE.

### 23. Seeded random values (math-seeded-random-*)

- Requirement: `/req/math/seeded-random`. "The generator is not prescribed."
- Implemented: a SplitMix-style counter hash. The cases only compare equality and range, so the results do not depend on the generator.

## Files read outside this folder

none
