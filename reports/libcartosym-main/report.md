# CartoSym draft requirements vs implementations

Generated 2026-12-10 with libCartoSym (cs-canif built from ecere/libCartoSym main @ 5b7a5f8 and ecere/eC main @ bb2f036, on Ubuntu) and pycartosym 0.9.0.

Expected values are what the **draft requirement** says. `FAIL` means the implementation disagrees with the draft, which may mean the draft or the implementation is wrong. pycartosym does not evaluate expressions, so for expression cases it is checked on converting them to CQL2-JSON (see below). The draft renderer is `cartosym_draft` in this repository, which implements the draft requirements; a FAIL there means it does not do what the draft says.

## Summary

| Implementation | pass | FAIL | unsupported | CRASH | error |
|---|---|---|---|---|---|
| draft renderer | 185 | 0 | 0 | 0 | 0 |
| libCartoSym | 151 | 15 | 6 | 0 | 0 |
| pycartosym | 166 | 5 | 0 | 0 | 1 |

## How the cases are run

- **libCartoSym:** the Input text is written to `expr.cql2` and evaluated with `cs-canif eval expr.cql2` (cs-canif built from ecere/libCartoSym main @ 5b7a5f8 and ecere/eC main @ bb2f036, on Ubuntu). Where the spec gives no CartoSym-CSS syntax for an operation, a case can give libCartoSym's own (_as …_ in its column).
- **pycartosym:** pycartosym does not evaluate expressions. Where a case gives its own CQL2-JSON (128 cases), the Input text is converted with `pycartosym.cql2.to_cql2_json(cql2.parse_text(input))` and passes if the result is that CQL2-JSON; otherwise it passes if `pycartosym.cql2.parse_text(input)` parses it.
- **draft renderer:** `cartosym_draft.evaluate.evaluate(expression, Context(...))`. Where a case gives its own CQL2-JSON, that is what it evaluates, and the result is marked _(CQL2-JSON)_, so it does not depend on pycartosym's parser; otherwise the Input text is converted with pycartosym as above.
- **Comparing results:** quotes around text are ignored and numbers are compared as numbers, so `3.0` passes for `3`, except in cases marked `exact`, where the printed result must be the expected text (used to check that a result is an integer).
- **Values:** feature properties, system identifiers, style variables (`@name`) and variables set by the application that a case is evaluated with are listed under its input (_with …_).
- **Draft renderer only** (20 cases): cases that need such values. The harness does not pass them to `cs-canif` or pycartosym, so those columns show `-`.
- **Proposed behavior** (27 cases): cases for an open spec PR give the draft renderer's `Options` that switch it on (e.g. `text_values: as-text` for #267); the other columns run as usual.
- **Selectors** (11 cases, draft renderer only): whether the expression, as a StylingRule `selector`, selects the feature (`cartosym_draft.evaluate.matches_selector`).
- **Styles** (18 cases): libCartoSym converts them with `cs-canif convert style.cscss style-out.cscss` (valid if it converts); pycartosym checks them with `cartosym validate`. Style cases that name a value in the CartoSym-JSON (a point, for example) are converted to CartoSym-JSON instead, with `cs-canif convert style.cscss style-out.csjson` and pycartosym's `Converter().cscss_to_csjson`, and pass if that value is what the draft expects.

The cases are in [`cases/`](../cases/), the calls in [`harness/adapters.py`](../harness/adapters.py), and every result with the implementation's full output in [`results.json`](results.json).

## Results by requirement

### `/req/arithmetic/add`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-add | `1 + 2` | `3` | pass: 3 | pass: parses | pass: 3 |

### `/req/arithmetic/div`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-div-reals | `7.0 / 2` | `3.5` | pass: 3.5 | pass: parses | pass: 3.5 |
| arith-div-integers | `7 / 2` | `3.5` | pass: 3.5 | pass: parses | pass: 3.5 |
| | _Draft says `/` is always real-valued, even for two integers (`div` is integer division)._ | | | | |
| null-div-by-zero | `1 / 0` | `null` | pass: null | pass: parses | pass: null |

### `/req/arithmetic/int-div`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-int-div | `7 div 2` | `3` | pass: 3 | pass: parses | pass: 3 |
| arith-int-div-negative | `-7 div 2` | `-3` | pass: -3 | pass: parses | pass: -3 |
| | _Draft says truncation toward zero (floor division would give -4)._ | | | | |
| null-int-div-by-zero | `7 div 0` | `null` | pass: null | pass: parses | pass: null |

### `/req/arithmetic/mod`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-mod | `7 % 3` | `1` | pass: 1 | pass: parses | pass: 1 |
| arith-mod-negative | `-7 % 3` | `-1` | pass: -1 | pass: parses | pass: -1 |
| | _Draft says the result has the sign of the first operand._ | | | | |
| null-mod-by-zero | `7 % 0` | `null` | pass: null | pass: parses | pass: null |

### `/req/arithmetic/mul`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-mul | `3 * 4` | `12` | pass: 12 | pass: parses | pass: 12 |

### `/req/arithmetic/neg`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-neg | `-(2 - 5)` | `3` | pass: 3 | pass: converts to the case's CQL2-JSON | pass: 3 _(CQL2-JSON)_ |
| | _`neg` is `-` with one argument in CartoSym-JSON (clause 14)._ | | | | |
| arith-neg-before-pow | `-(2) ^ 2` | `-4` | pass: -4.0 | pass: converts to the case's CQL2-JSON | pass: -4 _(CQL2-JSON)_ |
| | _Clause 14: `neg` applies after `pow`, so `-a ^ 2` is `-(a ^ 2)`. The parentheses keep `-2` from being read as a signed number literal._ | | | | |
| arith-neg-before-pow-call | `-abs(2) ^ 2` | `-4` | pass: -4.0 | FAIL: converts to `{"op": "^", "args": [{"op": "-", "args": [{"op": "abs", "args": [2]}]}, 2]}`, case has `{"op": "-", "args": [{"op": "^", "args": [{"op": "abs", "args": [2]}, 2]}]}` | pass: -4 _(CQL2-JSON)_ |
| | _As arith-neg-before-pow, with a function call as the operand of `-`._ | | | | |

### `/req/arithmetic/pow`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-pow | `2 ^ 10` | `1024` | pass: 1024.0 | pass: converts to the case's CQL2-JSON | pass: 1024 _(CQL2-JSON)_ |
| null-pow-zero-negative | `0 ^ (0 - 1)` | `null` | pass: null | pass: parses | pass: null |
| | _Written 0 - 1, not -1, while unary minus is open (#199)._ | | | | |
| null-pow-negative-fraction | `(0 - 8) ^ 0.5` | `null` | pass: null | pass: parses | pass: null |
| null-pow-negative-integer | `(0 - 2) ^ 3` | `-8` | pass: -8.0 | pass: parses | pass: -8 |
| | _A negative base with an integer exponent is defined._ | | | | |

### `/req/arithmetic/sub`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| arith-sub | `5 - 7` | `-2` | pass: -2 | pass: parses | pass: -2 |

### `/req/array-relations/a-contained-by`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| array-contained-by | `a_containedBy((1, 2), (1, 2, 3))` | `true` | pass: true | pass: parses | pass: true |

### `/req/array-relations/a-contains`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| array-contains | `a_contains((1, 2, 3), (1, 2))` | `true` | pass: true | pass: parses | pass: true |

### `/req/array-relations/a-equals`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| array-equals | `a_equals((1, 2), (1, 2))` | `true` | pass: true | pass: parses | pass: true |
| array-equals-order | `a_equals((1, 2), (2, 1))` | `false` | pass: false | pass: parses | pass: false |
| | _Draft says order matters, as libCartoSym does. CQL2 Requirement 16 evaluates arrays as sets, so the SWG may change this._ | | | | |

### `/req/array-relations/a-overlaps`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| array-overlaps | `a_overlaps((1, 2), (2, 3))` | `true` | pass: true | pass: parses | pass: true |
| array-overlaps-none | `a_overlaps((1, 2), (3, 4))` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |

### `/req/conditional/condition`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cond-string-then | `2 > 1 ? 'yes' : 'no'` | `yes` | pass: 'yes' | pass: converts to the case's CQL2-JSON | pass: yes _(CQL2-JSON)_ |
| cond-string-else | `2 < 1 ? 'yes' : 'no'` | `no` | pass: 'no' | pass: converts to the case's CQL2-JSON | pass: no _(CQL2-JSON)_ |

### `/req/conditional/else-exp`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cond-false | `1 > 2 ? 10 : 20` | `20` | pass: 20 | pass: converts to the case's CQL2-JSON | pass: 20 _(CQL2-JSON)_ |

### `/req/conditional/then-exp`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cond-true | `1 < 2 ? 10 : 20` | `10` | pass: 10 | pass: converts to the case's CQL2-JSON | pass: 10 _(CQL2-JSON)_ |

### `/req/core/arrays`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-array | `a_equals((1, 2, 3), (1, 2, 3))` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |

### `/req/core/expressions-field-identifiers`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-field-identifier | `population * 2`<br>with `population = 1500` | `3000` | - | - | pass: 3000 _(CQL2-JSON)_ |
| null-property-named-null | `"null"`<br>with `null = 5` | `5` | - | - | pass: 5 _(CQL2-JSON)_ |
| null-property-named-null-is-null | `"null" is null`<br>with `null = 5` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| null-property-named-null-compare | `"null" > 1`<br>with `null = 5` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| null-property-named-true | `"true"`<br>with `true = false` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| null-property-named-false | `"false"`<br>with `false = true` | `true` | - | - | pass: true _(CQL2-JSON)_ |

### `/req/core/expressions-system-identifiers`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-system-identifier | `viz.sd < 50000`<br>with `viz.sd = 25000` | `true` | - | - | pass: true _(CQL2-JSON)_ |

### `/req/core/literals`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-literal-string | `'abc'` | `abc` | pass: 'abc' | pass: converts to the case's CQL2-JSON | pass: abc _(CQL2-JSON)_ |
| core-literal-real | `3.25` | `3.25` | pass: 3.25 | pass: converts to the case's CQL2-JSON | pass: 3.25 _(CQL2-JSON)_ |
| core-literal-boolean | `true` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| null-literal | `null` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-literal-is-null | `null is null` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |

### `/req/core/logical`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-and | `1 < 2 and 3 < 4` | `true` | pass: true | pass: parses | pass: true |
| core-or | `1 > 2 or 3 < 4` | `true` | pass: true | pass: parses | pass: true |
| core-not | `not (1 = 2)` | `true` | pass: true | pass: parses | pass: true |
| core-not-in-and | `(1 < 2) and not (3 = 4)` | `true` | pass: true | pass: parses | pass: true |

### `/req/core/operations`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-priority | `(1 + 2) * 3` | `9` | pass: 9 | pass: parses | pass: 9 |
| null-arithmetic | `null + 1` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-equal | `null = 1` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-not-equal | `null <> 1` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-compare | `null > 1` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-like | `null like 'a%'` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-not | `not (null > 1)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| | _This is why `not (x > 1)` does not select a feature with no `x`._ | | | | |
| null-and-true | `(null > 1) and true` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-and-false | `(null > 1) and false` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| null-or-true | `(null > 1) or true` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| null-or-false | `(null > 1) or false` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-is-null | `(null + 1) is null` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| null-property-missing-is-null | `"null" is null` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| | _The data layer has a property named null; this feature has no value for it._ | | | | |
| null-property-missing-compare | `"null" > 1` | `null` | - | - | pass: null _(CQL2-JSON)_ |
| | _The data layer has a property named null; this feature has no value for it._ | | | | |

### `/req/core/relational`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-equal | `2 = 2` | `true` | pass: true | pass: parses | pass: true |
| core-not-equal | `2 <> 3` | `true` | pass: true | pass: parses | pass: true |
| core-lesser-equal | `2 <= 2` | `true` | pass: true | pass: parses | pass: true |
| core-between | `5 between 1 and 10` | `true` | pass: true | pass: parses | pass: true |
| core-not-between | `5 not between 6 and 10` | `true` | pass: true | pass: parses | pass: true |
| core-in | `2 in (1, 2, 3)` | `true` | pass: true | pass: parses | pass: true |
| core-not-in | `4 not in (1, 2, 3)` | `true` | pass: true | pass: parses | pass: true |
| core-is-null | `null is null` | `true` | pass: true | pass: parses | pass: true |
| neq-equal-operands | `2 <> 2` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| neq-reversed | `3 <> 2` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-larger-first | `10 <> 2` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-text | `'a' <> 'b'` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-text-equal | `'a' <> 'a'` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| neq-no-spaces | `2<>3` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-arithmetic | `1 + 1 <> 3` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-and | `1 <> 2 and 3 <> 4` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-compared-to-true | `(2 <> 3) = true` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The result of `<>` is a boolean, so it equals `true` (libCartoSym#7)._ | | | | |
| neq-not | `not (2 <> 2)` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| neq-property | `a <> 1`<br>with `a = 2` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| neq-selector | `[a <> 1] { opacity: 0.5; }` | `valid` | pass: valid | pass: valid | - |
| neq-selector-no-spaces | `[a<>1] { opacity: 0.5; }` | `valid` | pass: valid | pass: valid | - |
| neq-selector-and | `[a <> 1 and b <> 2] { opacity: 0.5; }` | `valid` | pass: valid | pass: valid | - |
| null-in-null-element | `5 in (1, null)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| null-in-found-with-null-element | `1 in (1, null)` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| null-in-empty-list | `5 in ()` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| null-null-in-empty-list | `null in ()` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| null-null-not-in-empty-list | `null not in ()` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |

### `/req/core/scale`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| core-scale | `viz.sd`<br>with `viz.sd = 25000` | `25000` | - | - | pass: 25000 _(CQL2-JSON)_ |
| | _Was `visualization.scaleDenominator`, a name clause 7 no longer defines (only Annex B still wrote it); found by the third reading round._ | | | | |

### `/req/core/selector`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| sel267-text | `name`<br>with `name = "Rondane"` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| sel267-empty-text | `name`<br>with `name = ""` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| sel267-null | `name` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| sel267-number | `ele`<br>with `ele = 2178` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| sel267-zero | `ele`<br>with `ele = 0` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| | _Why the NOTE recommends `[ele is not null]` for numbers._ | | | | |
| sel267-zero-real | `ele`<br>with `ele = 0.0` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| sel267-is-not-null-zero | `ele is not null`<br>with `ele = 0` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| sel267-false | `flag`<br>with `flag = false` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| sel267-true | `flag`<br>with `flag = true` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| sel267-empty-array | `a`<br>with `a = []` | `false` | - | - | pass: false _(CQL2-JSON)_ |
| sel267-array | `a`<br>with `a = [0]` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| | _An array that is not empty selects, even if its only element is 0._ | | | | |

### `/req/core/text-conversion`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text267-concat-integer | `concat('Road ', number)`<br>with `number = 2614` | `Road 2614` | - | - | pass: Road 2614 _(CQL2-JSON)_ |
| | _#265's labels: `concat('Road ', number)`._ | | | | |
| text267-whole-real | `concat('', 3.0)` | `3` | FAIL: got `'3.000000'`, draft expects exactly `3` | pass: converts to the case's CQL2-JSON | pass: 3 _(CQL2-JSON)_ |
| text267-negative-whole-real | `concat('', -3.0)` | `-3` | FAIL: got `'-3.000000'`, draft expects exactly `-3` | pass: converts to the case's CQL2-JSON | pass: -3 _(CQL2-JSON)_ |
| text267-real | `concat('', 2.25)` | `2.25` | FAIL: got `'2.250000'`, draft expects exactly `2.25` | pass: converts to the case's CQL2-JSON | pass: 2.25 _(CQL2-JSON)_ |
| text267-real-shortest | `concat('', 0.1)` | `0.1` | FAIL: got `'0.100000'`, draft expects exactly `0.1` | pass: converts to the case's CQL2-JSON | pass: 0.1 _(CQL2-JSON)_ |
| | _The shortest form that reads back as the same number, not 0.1000000000000000055511151231257827._ | | | | |
| text267-large-real | `concat('', 1e22)` | `1e+22` | FAIL: got `'10000000000000000000000.000000'`, draft expects exactly `1e+22` | pass: converts to the case's CQL2-JSON | pass: 1e+22 _(CQL2-JSON)_ |
| | _Outside the range of an integer, so not written out in digits. The exponent form is Python's; the draft table doesn't fix it._ | | | | |
| text267-boolean | `concat('x', true)` | `xtrue` | FAIL: got `'x1'`, draft expects exactly `xtrue` | pass: converts to the case's CQL2-JSON | pass: xtrue _(CQL2-JSON)_ |
| text267-array | `concat('', (1, (2, 3)))` | `1, [ 2, 3 ]` | FAIL: got `ERROR: null destination type! ERROR: null destination type! ERROR: null destination type! ERROR: null destination type! ''`, draft expects exactly `1, [ 2, 3 ]` | pass: converts to the case's CQL2-JSON | pass: 1, [ 2, 3 ] _(CQL2-JSON)_ |
| | _Brackets only around the nested array._ | | | | |
| text267-array-null | `concat('', (1, null, 3))` | `1, <null>, 3` | FAIL: got `''`, draft expects exactly `1, <null>, 3` | pass: converts to the case's CQL2-JSON | pass: 1, <null>, 3 _(CQL2-JSON)_ |
| text267-instance | `concat('', inst)`<br>with `inst = {"b": "x", "a": 1}` | `a: 1, b: x` | - | - | pass: a: 1, b: x _(CQL2-JSON)_ |
| | _Members sorted by name, text not quoted._ | | | | |
| text267-instance-nested | `concat('', inst)`<br>with `inst = {"p": [1, 2], "c": {"r": 0}}` | `c: { r: 0 }, p: [ 1, 2 ]` | - | - | pass: c: { r: 0 }, p: [ 1, 2 ] _(CQL2-JSON)_ |
| text267-geometry | `concat('', geom)`<br>with `geom = {"type": "Point", "coordinates": [10, 60]}` | `<geometry>` | - | - | pass: <geometry> _(CQL2-JSON)_ |

### `/req/cscss/expressions`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cscss-tuple-negative | `Huts { marker: { elements: [ Dot { position: 10 -4; size:...` | `{x: 10, y: -4}` | pass: [10, -4] | pass: {"x": 10.0, "y": -4.0} | - |
| | _A `-` directly before a number starts a new value (#173)._ | | | | |
| cscss-tuple | `Huts { marker: { elements: [ Dot { position: 10 4; size: ...` | `{x: 10, y: 4}` | pass: [10, 4] | pass: {"x": 10.0, "y": 4.0} | - |
| cscss-selector-minus | `Huts[a -4 > 0] { opacity: 0.5; }` | `{op: '-', args: [{property: a}, 4]}` | pass: {"op": "-", "args": [{"property": "a"}, 4]} | pass: {"op": "-", "args": [{"property": "a"}, 4]} | - |
| | _Where no tuple is expected, a `-` after whitespace and before a number is a subtraction (#300)._ | | | | |
| cscss-selector-minus-priority | `Huts[a -4 * 2 > 0] { opacity: 0.5; }` | `{op: '-', args: [{property: a}, {op: '*', args: [4, 2]}]}` | pass: {"op": "-", "args": [{"property": "a"}, {"op": "*", "args": [4, 2]}]} | pass: {"op": "-", "args": [{"property": "a"}, {"op": "*", "args": [4, 2]}]} | - |
| | _Read as `a - 4 * 2`, with the usual priorities, not `(a - 4) * 2` (check round after round 3)._ | | | | |
| cscss-argument-minus | `Huts { opacity: max(a -2, 4); }` | `{op: '-', args: [{property: a}, 2]}` | pass: {"op": "-", "args": [{"property": "a"}, 2]} | pass: {"op": "-", "args": [{"property": "a"}, 2]} | - |
| | _A function argument takes no tuple, also in a value (#300)._ | | | | |
| cscss-condition-minus | `Huts { opacity: x -4 > 0 ? 1 : 0; }` | `{op: '-', args: [{property: x}, 4]}` | FAIL: got `{}`, draft expects `{"op": "-", "args": [{"property": "x"}, 4]}` | pass: {"op": "-", "args": [{"property": "x"}, 4]} | - |
| | _The condition of `?:` is a boolean and takes no tuple (Jérôme, #300, Dec 10)._ | | | | |
| cscss-conditional-result-tuple | `Huts { marker: { elements: [ Dot { position: a > 0 ? 10 -...` | `{x: 10, y: -4}` | FAIL: got `{}`, draft expects `{"x": 10, "y": -4}` | FAIL: got (nothing at /stylingRules/0/symbolizer/marker/elements/0/position/args/1), draft expects `{"x": 10, "y": -4}` | - |
| | _The results of `?:` are values, so they take tuples (#300)._ | | | | |
| cscss-wkt-selector | `Huts[s_intersects(geom, POINT(10 -4))] { opacity: 0.5; }` | `{type: Point, coordinates: [10, -4]}` | pass: {"type": "Point", "coordinates": [10, -4]} | pass: {"type": "Point", "coordinates": [10.0, -4.0]} | - |
| | _The coordinates of a WKT geometry are a tuple, also in a selector (#300)._ | | | | |

### `/req/functions/call-expressions`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| fn-call | `abs(-2)` | `2` | pass: 2.0 | pass: converts to the case's CQL2-JSON | pass: 2 _(CQL2-JSON)_ |
| fn-wrong-arity | `pow(2)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| | _A call whose arguments do not match the function's parameters evaluates to NULL (#162). Uses `pow`, which libCartoSym evaluates, so its null is not just an unsupported function._ | | | | |
| fn-wrong-type | `pow('a', 2)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| | _A call whose arguments do not match the function's parameters in type evaluates to NULL (#162). `/per/functions/type-casts` lets a Renderer convert other types (#163), but `'a'` names no number._ | | | | |
| fn-int-to-real | `atan2(1, 1)` | `0.7853981633974483` | pass: 0.785398163397448 | pass: converts to the case's CQL2-JSON | pass: 0.7853981633974483 _(CQL2-JSON)_ |
| | _An integer argument is accepted where the parameter is a number (#163, #164)._ | | | | |
| fn-standard-wrong-arity | `atan2(1, 1, 1)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| | _/req/math/atan2 takes two arguments, so three do not match the parameters and the call is NULL. Until 2026-11-17 this case was max(1, 5, 3); max and min now take one or more arguments (see math-max-several)._ | | | | |
| text267-upper-number | `upper(2.5)` | `2.5` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: 2.5 _(CQL2-JSON)_ |
| | _Any value for a string parameter, converted to text. On main a number here is a type mismatch, so NULL._ | | | | |

### `/req/functions/standard-functions`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| fn-standard | `max(1, 5)` | `5` | pass: 5 | pass: converts to the case's CQL2-JSON | pass: 5 _(CQL2-JSON)_ |

### `/req/math/abs`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-abs | `abs(-2)` | `2` | pass: 2.0 | pass: parses | pass: 2 |

### `/req/math/acos`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-acos | `acos(1)` | `0` | pass: 0.0 | pass: converts to the case's CQL2-JSON | pass: 0.0 _(CQL2-JSON)_ |
| null-acos-out-of-domain | `acos(2)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/asin`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-asin | `asin(1)` | `1.5707963267948966` | pass: 1.5707963267949 | pass: converts to the case's CQL2-JSON | pass: 1.5707963267948966 _(CQL2-JSON)_ |
| null-asin-out-of-domain | `asin(-1.5)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/atan`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-atan | `atan(1)` | `0.7853981633974483` | pass: 0.785398163397448 | pass: converts to the case's CQL2-JSON | pass: 0.7853981633974483 _(CQL2-JSON)_ |

### `/req/math/atan2`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-atan2 | `atan2(1, -1)` | `2.356194490192345` | pass: 2.35619449019234 | pass: converts to the case's CQL2-JSON | pass: 2.356194490192345 _(CQL2-JSON)_ |
| | _atan2(y, x): the angle of (-1, 1) is 3/4 pi. Swapped arguments would give -pi/4._ | | | | |

### `/req/math/ceil`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-ceil | `ceil(-2.5)` | `-2` | pass: -2 | pass: converts to the case's CQL2-JSON | pass: -2 _(CQL2-JSON)_ |
| math-ceil-integer | `ceil(2.5)` | `3` | pass: 3 | pass: converts to the case's CQL2-JSON | pass: 3 _(CQL2-JSON)_ |
| | _ceil returns an integer (#164): 3, not 3.0._ | | | | |

### `/req/math/cos`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-cos | `cos(0)` | `1` | pass: 1.0 | pass: converts to the case's CQL2-JSON | pass: 1.0 _(CQL2-JSON)_ |

### `/req/math/cosh`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-cosh | `cosh(0)` | `1` | pass: 1.0 | pass: converts to the case's CQL2-JSON | pass: 1.0 _(CQL2-JSON)_ |

### `/req/math/exp`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-exp | `exp(1)` | `2.718281828459045` | pass: 2.71828182845905 | pass: converts to the case's CQL2-JSON | pass: 2.718281828459045 _(CQL2-JSON)_ |

### `/req/math/floor`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-floor-integer | `floor(2.5)` | `2` | pass: 2 | pass: converts to the case's CQL2-JSON | pass: 2 _(CQL2-JSON)_ |
| | _floor returns an integer (#164): 2, not 2.0._ | | | | |
| math-floor | `floor(-1.5)` | `-2` | pass: -2 | pass: parses | pass: -2 |

### `/req/math/log`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-log | `log(1)` | `0` | pass: 0.0 | pass: parses | pass: 0.0 |
| null-log-zero | `log(0)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/log10`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-log10 | `log10(1000)` | `3` | pass: 3.0 | pass: converts to the case's CQL2-JSON | pass: 3.0 _(CQL2-JSON)_ |
| null-log10-negative | `log10(-1)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/max`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-max | `max(2, 3)` | `3` | pass: 3 | pass: parses | pass: 3 |
| math-max-several | `max(1, 5, 3)` | `5` | pass: 5 | pass: parses | pass: 5 |
| | _min and max take one or more arguments (Jérôme on_ | | | | |

### `/req/math/min`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-min | `min(2, 3)` | `2` | pass: 2 | pass: parses | pass: 2 |
| math-min-one | `min(7)` | `7` | pass: 7 | pass: parses | pass: 7 |
| | _With a single argument, min and max return it (Jérôme on_ | | | | |

### `/req/math/pow`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-pow | `pow(2, 3)` | `8` | pass: 8.0 | pass: parses | pass: 8 |
| null-pow-function | `pow(-8, 0.5)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/random`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-random | `random() >= 0 AND random() < 1` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |

### `/req/math/round`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-round-integer | `round(2.5)` | `3` | pass: 3 | pass: converts to the case's CQL2-JSON | pass: 3 _(CQL2-JSON)_ |
| | _round returns an integer: 3, not 3.0._ | | | | |
| math-round-half | `round(2.5)` | `3` | pass: 3 | pass: parses | pass: 3 |
| | _Draft says halfway cases round away from zero, as C (#162)._ | | | | |
| math-round-negative-half | `round(-2.5)` | `-3` | pass: -3 | pass: parses | pass: -3 |
| | _Away from zero gives -3; the earlier draft (toward positive infinity) gave -2._ | | | | |

### `/req/math/seeded-random`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-seeded-random-range | `seededRandom(7, 3) >= 0 AND seededRandom(7, 3) < 1` | `true` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| math-seeded-random-same | `seededRandom(7, 3) = seededRandom(7, 3)` | `true` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The same arguments give the same value in every evaluation. The generator is not prescribed, so the value itself is not checked._ | | | | |

### `/req/math/sin`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-sin | `sin(0)` | `0` | pass: 0.0 | pass: converts to the case's CQL2-JSON | pass: 0.0 _(CQL2-JSON)_ |

### `/req/math/sinh`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-sinh | `sinh(0)` | `0` | pass: 0.0 | pass: converts to the case's CQL2-JSON | pass: 0.0 _(CQL2-JSON)_ |

### `/req/math/sqrt`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-sqrt | `sqrt(16)` | `4` | pass: 4.0 | pass: parses | pass: 4.0 |
| null-sqrt-negative | `sqrt(-1)` | `null` | pass: null | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |

### `/req/math/tan`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-tan | `tan(0)` | `0` | pass: 0.0 | pass: converts to the case's CQL2-JSON | pass: 0.0 _(CQL2-JSON)_ |

### `/req/math/tanh`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| math-tanh | `tanh(0)` | `0` | pass: 0.0 | pass: converts to the case's CQL2-JSON | pass: 0.0 _(CQL2-JSON)_ |

### `/req/parameter-values/expressions`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| param-expression | `lanes * 2 + 1`<br>with `lanes = 3` | `7` | - | - | pass: 7 _(CQL2-JSON)_ |
| | _Used as a stroke width._ | | | | |

### `/req/right-hand/operands`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| rhs-function | `3 < abs(-5)` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| rhs-identifier | `width < height`<br>with `width = 2`, `height = 5` | `true` | - | - | pass: true _(CQL2-JSON)_ |
| | _Needs feature properties, so only the draft renderer is run._ | | | | |

### `/req/text-manipulation/accent-insensitize`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-accenti-o-stroke | `accenti('Øre') = accenti('Ore')` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _Diacritic folding also folds Ø, which does not decompose in Unicode, as libCartoSym does (#152)._ | | | | |
| textfn-accenti | `accenti('café') = accenti('cafe')` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The CQL2 name, used by the draft since spec PR_ | | | | |
| textfn-accenti-tajik | `accenti('Тоҷикистон') = accenti('Точикистон')` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _Tajikistan in Tajik: `ҷ` is `ч` with a descender, folded as `Ø` is to `O`. One of the seven Cyrillic letters that UTR #30's table, and so eC's, folded to the wrong letter (#152), fixed in ecere/eC@2280ffb._ | | | | |
| textfn-accenti-cyrillic-seven | `accenti('ҳҶҷҸҿӋӌ') = accenti('хЧчЧҽЧч')` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The seven letters of #152 (U+04B3, U+04B6, U+04B7, U+04B8, U+04BF, U+04CB, U+04CC), each folded to the letter without its descender, stroke or hook, in the same case; fixed in ecere/eC@2280ffb._ | | | | |

### `/req/text-manipulation/case-insensitize`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-casei | `casei('ABC') = casei('abc')` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The CQL2 name, used by the draft since spec PR_ | | | | |

### `/req/text-manipulation/concatenate`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-concatenate | `concatenate('ab', 'cd')` | `'abcd'` | pass: 'abcd' | pass: converts to the case's CQL2-JSON | pass: abcd _(CQL2-JSON)_ |
| text255-concat-three | `concat('a', 'b', 'c')` | `abc` | pass: 'abc' | pass: converts to the case's CQL2-JSON | pass: abc _(CQL2-JSON)_ |
| | _Two or more arguments, as the schema already allowed (minItems 2)._ | | | | |
| text267-concat-null | `concat('Road ', null)` | `null` | FAIL: got `'Road '`, draft expects `null` | pass: converts to the case's CQL2-JSON | pass: null _(CQL2-JSON)_ |
| | _As standard SQL's ||, not as PostgreSQL's CONCAT, which skips NULL._ | | | | |

### `/req/text-manipulation/format`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-format | `format('%d items', 3)` | `'3 items'` | pass: '3 items' | pass: parses | pass: 3 items |
| text267-format-s-number | `format('%s m', 3.0)` | `3 m` | pass: '3 m' | pass: converts to the case's CQL2-JSON | pass: 3 m _(CQL2-JSON)_ |
| text267-format-s-array | `format('%d: %s', 2614, (1, 2))` | `2614: 1, 2` | FAIL: got `'2614: 138475840159896'`, draft expects exactly `2614: 1, 2` | pass: converts to the case's CQL2-JSON | pass: 2614: 1, 2 _(CQL2-JSON)_ |
| | _Only the %s argument is converted; %d formats the number as printf does._ | | | | |

### `/req/text-manipulation/lower-case`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-lower-case | `lowerCase('ABC')` | `'abc'` | pass: 'abc' | pass: converts to the case's CQL2-JSON | pass: abc _(CQL2-JSON)_ |
| text255-lower | `lower('ABC')` | `abc` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: abc _(CQL2-JSON)_ |

### `/req/text-manipulation/substitute`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-substitute | `substitute('a-b-c', '-', '+')` | `'a+b+c'` | pass: 'a+b+c' | pass: converts to the case's CQL2-JSON | pass: a+b+c _(CQL2-JSON)_ |
| text255-replace | `replace('a-b-c', '-', '+')` | `a+b+c` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: a+b+c _(CQL2-JSON)_ |

### `/req/text-manipulation/upper-case`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| textfn-upper-case | `upperCase('abc')` | `'ABC'` | pass: 'ABC' | pass: converts to the case's CQL2-JSON | pass: ABC _(CQL2-JSON)_ |
| text255-upper | `upper('abc')` | `ABC` | unsupported: returned `null` (function or operator not recognised) | pass: converts to the case's CQL2-JSON | pass: ABC _(CQL2-JSON)_ |

### `/req/text-relation/contains`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text-contains | `contains('Oslo', 'sl')` | `true` | pass: true _(as `'Oslo' ~ 'sl'`)_ | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| text-not-contains | `not contains('Oslo', 'sl')` | `false` | pass: false _(as `not ('Oslo' ~ 'sl')`)_ | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |

### `/req/text-relation/ends-with`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text-ends-with | `endsWith('Oslo', 'lo')` | `true` | pass: true _(as `'Oslo' $ 'lo'`)_ | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| text-not-ends-with | `not endsWith('Oslo', 'lo')` | `false` | pass: false _(as `not ('Oslo' $ 'lo')`)_ | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |

### `/req/text-relation/like`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text-like-percent | `'Oslo' like 'O%'` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| text-like-underscore | `'Oslo' like 'O_lo'` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| text-like-no-match | `'Oslo' like 'B%'` | `false` | pass: false | pass: converts to the case's CQL2-JSON | pass: false _(CQL2-JSON)_ |
| text-like-escape | `'50%' like '50\%'` | `true` | pass: true | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| | _The draft does not mention an escape character; libCartoSym's code supports backslash._ | | | | |

### `/req/text-relation/not-like`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text-not-like | `'Oslo' not like 'B%'` | `true` | pass: true | pass: parses | pass: true |

### `/req/text-relation/starts-with`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| text-starts-with | `startsWith('Oslo', 'Os')` | `true` | pass: true _(as `'Oslo' ^^ 'Os'`)_ | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |
| text-not-starts-with | `not startsWith('Oslo', 'sl')` | `true` | pass: true _(as `not ('Oslo' ^^ 'sl')`)_ | pass: converts to the case's CQL2-JSON | pass: true _(CQL2-JSON)_ |

### `/req/variables/definition`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| var-override | `@roadWidth * 2`<br>with `@roadWidth = 3`, `@roadWidth = 5 (set by the application)` | `10` | - | - | pass: 10 _(CQL2-JSON)_ |
| var-defined-by-expression | `@double`<br>with `@base = 4`, `@double = @base * 2` | `8` | - | - | pass: 8 _(CQL2-JSON)_ |

### `/req/variables/expression`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| var-reference | `@roadWidth * 2`<br>with `@roadWidth = 3` | `6` | - | - | pass: 6 _(CQL2-JSON)_ |

### `/req/vector/font-inheritance`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cscss-font-symbolizer | `Huts { font: { face: 'Arial', size: 10 pt }; marker: { el...` | `{pt: 10}` | FAIL: got (nothing at /stylingRules/0/symbolizer/font/size), draft expects `{"pt": 10}` | error: ValidationError: 1 validation error for Symbolizer | - |
| | _A `font` on the Symbolizer (#100)._ | | | | |
| cscss-font-multigraphic | `Huts { marker: { font: { size: 14 pt }, elements: [ Text ...` | `{pt: 14}` | pass: {"pt": 14} | FAIL: got (nothing at /stylingRules/0/symbolizer/marker/font/size), draft expects `{"pt": 14}` | - |
| | _A `font` on a MultiGraphic (#100)._ | | | | |

### `/req/vector/fonts`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cscss-font-size-pt | `Huts { marker: { elements: [ Text { text: 'a', font: { si...` | `{pt: 12}` | pass: {"pt": 12} | pass: {"pt": 12} | - |
| | _A font size with a unit keeps it (#100)._ | | | | |
| cscss-font-size | `Huts { marker: { elements: [ Text { text: 'a', font: { si...` | `12` | pass: 12 | pass: 12 | - |

### `/req/vector/image`

| Case | Input | Expected | libCartoSym | pycartosym | draft renderer |
|---|---|---|---|---|---|
| cscss-image-size | `Huts { marker: { elements: [ Image { image: { uri: 'hut.p...` | `{mm: 6}` | pass: {"mm": 6} | pass: {"mm": 6} | - |
| | _One value sets the width and the height (#100)._ | | | | |
| cscss-image-size-tuple | `Huts { marker: { elements: [ Image { image: { uri: 'hut.p...` | `{x: {mm: 6}, y: {mm: 4}}` | FAIL: got `{}`, draft expects `{"x": {"mm": 6}, "y": {"mm": 4}}` | FAIL: got `"6 mm 4 mm"`, draft expects `{"x": {"mm": 6}, "y": {"mm": 4}}` | - |
| | _Width and height (#100)._ | | | | |
| cscss-image-size-x | `Huts { marker: { elements: [ Image { image: { uri: 'hut.p...` | `{x: {mm: 6}}` | FAIL: got (nothing at /stylingRules/0/symbolizer/marker/elements/0/size), draft expects `{"x": {"mm": 6}}` | FAIL: got (nothing at /stylingRules/0/symbolizer/marker/elements/0/size), draft expects `{"x": {"mm": 6}}` | - |
| | _The width alone; the height follows the aspect ratio (#100)._ | | | | |
