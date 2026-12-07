# Notes: where the text leaves the result open (c5)

Evaluator: `evaluator/evaluate.py`. Results: `results.json` (224 cases, every id has a result).
Two things checked: for the 108 expression cases with both `cql2_text` and `cql2_json`, my text parser gives the same JSON as the given `cql2_json` (0 mismatches). Cases with `cql2_json` were evaluated from that JSON. The readings below are mine; nothing was checked against another implementation.

Each entry gives: identifier, the words that leave it open, the readings I considered, the reading implemented, the words relied on, and the cases affected.

---

## 1. Tuple and unit-point encoding in CartoSym-JSON (most cases affected)

- Identifier: `/req/cscss/expressions`, `/req/json/schema` (clause 17), clause 16 "Tuples and related implications".
- Open words: clause 16 says a tuple "can replace an array of coordinate values" and "`position: 10 4` ... is the point (10, -4)" but never says which JSON form a tuple takes. The schema's `unitPoint` accepts both `[x, y]` and `{"x": ..., "y": ...}`. The JSON examples (`examples/4-vector-point.cs.json`) use the object form.
- Readings considered: `{"x":10,"y":4}` (object) or `[10,4]` (array).
- Implemented: object form, `{"x":10,"y":4}`, for a tuple of two or three numbers.
- Relied on: clause 17 example `"position": {"x": 0.0, "y": 0.0}`; schema `unitPoint` oneOf both forms.
- Cases: `cscss-tuple`, `cscss-tuple-negative`, `cscss-image-size-tuple`, `css-03`, `css-04`, `css-05`, `css-07`.

## 2. Unitless length: bare number or `{"px": n}`

- Identifier: clause 16 "Units of measure"; schema `unitValue`.
- Open words: the units table says "(none) ... For screen-space objects, defaults to pixels." The schema's `unitValue` accepts a bare `numericExpression` and also `{"px": ...}`. Nothing says which one a converter writes for `size: 12`.
- Readings: bare `12`, or `{"px": 12}`.
- Implemented: bare number.
- Cases: `cscss-font-size` (`12`), `css-04` (`10 -4` tuple, see 1), `cscss-tuple` (`size: 6`).

## 3. Function arity and type mismatch: NULL or error

- Identifier: `/req/functions/call-expressions`, `/per/functions/type-casts`.
- Open words: "A Renderer SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters of the Function, in number or type, after these conversions, to NULL." The task README says that an invalid expression gives `{"error": ...}`. The requirement says NULL for a mismatch. The permission says "How such arguments are converted is not specified."
- Readings: NULL (the requirement's own words), or error ("invalid").
- Implemented: NULL for a wrong number of arguments or a wrong type. Syntax errors (`10 (-4)`-style) stay errors.
- Relied on: "to NULL" in `/req/functions/call-expressions`.
- Cases: `fn-wrong-arity` (`pow(2)`), `fn-wrong-type` (`pow('a', 2)`), `fn-standard-wrong-arity` (`atan2(1, 1, 1)`).

## 4. Bare tuples in an expression (`10 -4`, `a -4`) and `-` after whitespace

- Identifier: clause 16 "Tuples and related implications"; grammar `NEGATIVE_NUMERIC_LITERAL`, `expConstant`.
- Open words: "`10 -4` is the tuple (10, -4)" and "`10 - 4` ... the `-` is a subtraction". A tuple is described for tuple-typed properties, and clause 16 does not say what a tuple outside those contexts evaluates to. The grammar's `expConstant` also lets `10 - 4` parse as a tuple, so the grammar alone conflicts with the text.
- Readings: error (no value for an untyped tuple), an array `[10, -4]`, or subtraction (`6`).
- Implemented: `10 -4` and `a -4` (a = 10) give the array `[10, -4]`. `10 - 4` and `10-4` are subtraction (6), following the text, not the grammar.
- Cases: `minus-10` (`10 -4`), `minus-14` (`a -4`, a = 10). The subtraction readings apply to `css-01` (`10 - 4`), `css-02` (`10-4`), and `minus-06` (`3 - -2`, which is 5 either way).

## 5. Associativity of `^` and the other operators of one priority

- Identifier: clause 16 "Operator priority"; `/req/arithmetic/pow`.
- Open words: "Operators of the same priority are applied from left to right, except `? :`". The table puts `^` at priority 2.
- Readings: left to right, `(2 ^ 3) ^ 2 = 64`, or the mathematical right-to-left, `2 ^ (3 ^ 2) = 512`.
- Implemented: left to right, 64, as the text says. The same rule gives `8 / 2 / 2 = 2.0`, `7 - 3 - 2 = 2` and `2 * 3 % 4 = 2`.
- Cases: `prio-05` (64), `prio-06`, `prio-07`, `prio-08`.

## 6. Sign of a negative literal under `^`

- Identifier: clause 16 "Tuples and related implications" (the sign rule).
- Open words: the grammar comment says `-2 ^ 2` reads as `(-2) ^ 2`. Clause 16 says "`-2 ^ 2` is -4" and "`(-2) ^ 2` is 4".
- Implemented: the text, so -4. Parenthesised `(-2) ^ 2` gives 4.
- Cases: `minus-01` (-4), `minus-02` (`- 2 ^ 2`, -4), `minus-09` (`-2 ^ 0.5`, -1.414...), `minus-04` (`2 ^ -1`, 0.5).

## 7. Accent folding (`accenti`): the table is not in the spec

- Identifier: `/req/text-manipulation/accent-insensitize`, and the requirement's NOTE.
- Open words: "Diacritic folding also folds letters that Unicode does not decompose, such as `Ø` to `O` and `Ł` to `L` ... while letters that would need a one-to-many folding, such as `ß` and `Æ`, stay as they are." The NOTE names `DiacriticFolding.txt` of UTR #30 ("a withdrawn draft with a few known errors") as the closest table. The spec does not list the Cyrillic folds that the cases need.
- Readings: the UTR #30 table (not consulted here; I may not open files outside this folder); decomposition only (no `Ø`, no Cyrillic); or a table of my own.
- Implemented: NFD with combining marks removed (dakuten U+3099/U+309A kept), plus my own fold table: `Ø ø Ł ł Đ đ Ħ ħ Ŧ ŧ ı`, and the Cyrillic letters with a descender or stroke (Ҳ Ҷ Ҹ Ҽ Ҿ Ӌ and their lower-case forms) folded to Х, Ч, ч, etc. I wrote this table from the Unicode letter names, not from DiacriticFolding.txt.
- Consequence: `textfn-accenti-tajik` and `textfn-accenti-cyrillic-seven` are `true` because of my table. Whether Ҷ to Ч or Ҳ to Х is "diacritic folding" at all is itself open (the spec says folding removes diacritics; a descender turns the letter into a different base letter). Treat these two results as unverified.
- Cases: `textfn-accenti-o-stroke` (true, by the Ø rule in the text), `textfn-accenti-tajik`, `textfn-accenti-cyrillic-seven`.

## 8. Array equality is ordered or set-based

- Identifier: `/req/array-relations/a-equals`.
- Open words: "True if and only if arrays `a` and `b` have the same number of elements and each element of `a` is equal to the element of `b` at the same position." The spec also has a `TODO(review)` that says CQL2 evaluates arrays as sets, and that which one CartoSym follows is not settled (#154).
- Implemented: ordered, so `a_equals((1, 2), (2, 1))` is false, as the requirement's own words say.
- Cases: `array-equals-order`.

## 9. Missing `at` in three style cases

- Identifier: task README ("a JSON pointer (`at`) into the CartoSym-JSON").
- Open words: `neq-selector`, `neq-selector-no-spaces` and `neq-selector-and` have `kind: style` and no `at`.
- Readings: the whole style as CartoSym-JSON, or an error (no pointer).
- Implemented: the whole `{"stylingRules": [...]}` document.
- Cases: `neq-selector`, `neq-selector-no-spaces`, `neq-selector-and`.

## 10. Unknown System Identifier

- Identifier: `/req/core/expressions-system-identifiers`, and the JSON schema `knownSysId`.
- Open words: "referring to the System Identifiers defined in this requirements class". `visualization.scaleDenominator` is not one of them (the defined one is `viz.sd`). The case supplies a value under `system`, but the JSON encodes it as `sysId`, and the schema "rejects" misspelled identifiers.
- Readings: error (unknown System Identifier); a property lookup of a field with a dotted name, giving NULL; or the value 25000 from `system`.
- Implemented: error. Any dotted name is read as a System Identifier, which is then checked against the schema's list.
- Cases: `core-scale`.

## 11. A nested rule with no selector

- Identifier: `/req/core/nested`, `/req/cscss/selectors`, clause 16 "Styling rules".
- Open words: the grammar is `( selector )*`, so zero selectors is valid. "A styling rule applies ... if its Selector is evaluated to true", and "nested rules ... are only evaluated when the parent rule itself is selected". The text does not say what a rule without selectors evaluates to.
- Readings: always selected (true); never selected.
- Implemented: always selected. With "never", `resolve-04` would be red, not green.
- Cases: `resolve-04`. Also used in `resolve-07` and `resolve-08`, which have a selector on the nested rule.

## 12. An index outside the array in an element update

- Identifier: `/req/json/array-element-update`.
- Open words: "A Renderer SHALL support updating only the array elements identified by `index`". Nothing says what an index beyond the end does.
- Readings: error; append at the index; ignore; pad with null.
- Implemented: error (cannot be resolved, so `{"error": ...}`).
- Cases: `resolve-05` (index 3 of 2 elements), and `resolve-06`, where `marker: null` gives no elements (see 13).

## 13. Element update of a `null` marker

- Identifier: `/req/parameter-values/null` and its table ("Marker or Label: `null`, emptying its graphical elements").
- Open words: a `marker: null` written directly, and a `null` that comes from an expression, are both read as "empty". The text does not say whether an element update to an empty marker creates elements.
- Readings: error (index out of range on an empty list, or no member to update); the marker is created.
- Implemented: error. Both readings in the first bullet give an error, but for different reasons.
- Cases: `resolve-06`.

## 14. Colour encoding in resolved values

- Identifier: task README ("written as CartoSym-JSON"); schema `color` (`webColorName` or RGB array).
- Open words: a named colour can be written as its name or as `[r, g, b]`.
- Implemented: keep the name as written (`"red"`, `"blue"`, `"green"`).
- Cases: `resolve-01` to `resolve-08`.

## 15. Partial element updates and `alter`

- Identifier: `/req/json/partial-update`, `/req/json/array-element-update`; clause 17 examples.
- Open words: clause 17 shows `"marker": {"alter": true, "elements": [...]}` and says an element update "can be combined with the partial update of objects". It does not show an element carrying `alter`.
- Implemented: the element value is `{"alter": true, "size": {"px": 8}}` for a partial element update (`upd-02`, `upd-03`), and `marker` carries `alter: true` whenever a dotted member path creates it.
- Cases: `upd-01` (full element, no `alter`), `upd-02`, `upd-03`, `cscss-image-size-x` (`{"alter": true, "x": {"mm": 6}}`).

## 16. Expressions as style values that are not valid CartoSym-JSON

- Identifier: `/req/cscss/grammar`, `/req/json/schema`.
- Open words: a style can be valid CartoSym-CSS (the grammar accepts it) but give a JSON value that the schema rejects. For example `10-4` as a `position` (the schema's `unitPoint` does not accept the `-` operator) and a tuple as a `size` of a Dot (`css-04`).
- Readings: keep the value and write it as JSON (the task asks for "the CartoSym-JSON value found at at"), or error because the value is not valid for the property.
- Implemented: keep the value and write it as JSON.
- Cases: `css-01`, `css-02`, `css-04`, `css-08` (`(4 + 2) * 2`, kept as an expression object, not evaluated).

## 17. Indexing `[ ]` starts at 0 or 1

- Identifier: clause 16 "Operator priority" (lists "indexing `[ ]`" at priority 1), clause 17 (`index` is "zero-based" for array updates).
- Open words: the expression indexing is not defined with a base.
- Implemented: zero-based, so `(1, 2)[1]` is 2.
- Cases: `group-10`.

## 18. Smaller choices the cases do not test, or test only weakly

- Logical operators and comparisons with a non-boolean or mixed-type operand: NULL. The spec gives NULL only for the NULL operand. Not in the cases (`'a' = 1` style is not tested).
- Conditional with a NULL condition goes to `elseExp`, from "elseExp ... when its condition does not evaluate to true" (`/req/conditional/else-exp`). Not in the cases.
- `casei` uses `casefold()`. "suitable for case-insensitive comparison" does not name a case mapping. The cases use ASCII only.
- `format` uses Python `%` for the printf conversions. Only `%d` is tested.
- `seededRandom` uses SHA-256 of `seed:n`. The spec does not prescribe a generator (`/req/math/seeded-random` NOTE), so only the range and equality tests are meaningful, and they pass.
- `null in (1, 2)` (no NULL element, NULL operand) gives NULL. Not in the cases.
- `/req/core/logical` with a NULL operand follows CQL2 ("`false and null` is false ..."). Tested cases agree with that table.

---

Files read outside this folder: none
