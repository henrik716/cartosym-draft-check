# Round trips through CQL2-JSON and CartoSym-JSON

Generated 2026-11-29 by [`harness/roundtrip.py`](../harness/roundtrip.py) with libCartoSym (cs-canif from `cartosym` 0.0.1, `ecrt` 0.0.6) and pycartosym 0.8.1; the style examples are those of opengeospatial/cartographic-symbology at `fefe225`.

This checks conversion only: whether each implementation writes the same JSON as the case or the example, and whether converting back and forth gives the same JSON again. It does not evaluate anything; [`report.md`](report.md) has the evaluation results. A difference from a case or an example may be in the case, the example or the implementation.

## Summary

| | libCartoSym | pycartosym |
|---|---|---|
| Expressions converted to CQL2-JSON (of 133) | 128 | 133 |
| Same CQL2-JSON as the case (of the 87 cases that give one) | 62 | 87 |
| Text → JSON → text → JSON gives the same JSON (of 133) | 70 | 133 |
| CQL2-JSON with `\u` escapes gives the same CQL2-Text (of the 4 cases with non-ASCII text) | 0 | 4 |
| Examples converted from CartoSym-CSS to CartoSym-JSON (of 13) | 0 | 13 |
| Same CartoSym-JSON as the example (of 13) | 0 | 13 |
| CSS → JSON → CSS → JSON gives the same JSON (of 13) | 0 | 13 |
| The example's JSON → CSS → JSON gives it back (of 13) | 0 | 13 |

## How they are run

- **libCartoSym:** `cs-canif convert in.<ext> out.<ext>`, with `.cql2` (CQL2-Text), `.cql2json`, `.cscss` and `.csjson` (`.cs.json` is read by cs-canif as a Mapbox GL style).
- **pycartosym:** expressions with `cql2.to_cql2_json(cql2.parse_text(text))` and `cql2.to_cql2_text(json)`; styles with `cartosym in.cscss -o out.cs.json` and back.
- JSON is compared as data: member order and the spelling of numbers (`2` and `2.0`) do not matter, but `true` is not `1`. `$comment` members, which keep CSS comments in the JSON, are left out. CQL2-JSON is converted back to CQL2-Text with non-ASCII characters as they are, and, for the cases that have any, also with them as `\u` escapes (both are JSON, RFC 8259), which should give the same CQL2-Text. [`roundtrip.json`](roundtrip.json) has each conversion's output. A difference is shown as the path of the first one, with the expected value (the case's or the example's, or the first conversion's for the round trip) first.

## Expressions

### libCartoSym

| Case | Input | To CQL2-JSON | Same as the case | Back to CQL2-Text | From `\u` escapes | Stable |
|---|---|---|---|---|---|---|
| math-acos | `acos(1)` | ok | same | `ACOS(1)` | - | /op: `"acos"` vs `"ACOS"` |
| math-asin | `asin(1)` | ok | same | `ASIN(1)` | - | /op: `"asin"` vs `"ASIN"` |
| math-atan | `atan(1)` | ok | same | `ATAN(1)` | - | /op: `"atan"` vs `"ATAN"` |
| math-atan2 | `atan2(1, -1)` | ok | same | `ATAN2(1, -1)` | - | /op: `"atan2"` vs `"ATAN2"` |
| math-ceil | `ceil(-2.5)` | ok | same | `CEIL(-2.5)` | - | /op: `"ceil"` vs `"CEIL"` |
| math-ceil-integer | `ceil(2.5)` | ok | same | `CEIL(2.5)` | - | /op: `"ceil"` vs `"CEIL"` |
| math-floor-integer | `floor(2.5)` | ok | same | `FLOOR(2.5)` | - | /op: `"floor"` vs `"FLOOR"` |
| math-round-integer | `round(2.5)` | ok | same | `ROUND(2.5)` | - | /op: `"round"` vs `"ROUND"` |
| math-cos | `cos(0)` | ok | same | `COS(0)` | - | /op: `"cos"` vs `"COS"` |
| math-cosh | `cosh(0)` | ok | same | `COSH(0)` | - | /op: `"cosh"` vs `"COSH"` |
| math-exp | `exp(1)` | ok | same | `EXP(1)` | - | /op: `"exp"` vs `"EXP"` |
| math-log10 | `log10(1000)` | ok | same | `LOG10(1000)` | - | /op: `"log10"` vs `"LOG10"` |
| math-sin | `sin(0)` | ok | same | `SIN(0)` | - | /op: `"sin"` vs `"SIN"` |
| math-sinh | `sinh(0)` | ok | same | `SINH(0)` | - | /op: `"sinh"` vs `"SINH"` |
| math-tan | `tan(0)` | ok | same | `TAN(0)` | - | /op: `"tan"` vs `"TAN"` |
| math-tanh | `tanh(0)` | ok | same | `TANH(0)` | - | /op: `"tanh"` vs `"TANH"` |
| math-random | `random() >= 0 AND random() < 1` | ok | same | `>=0 AND <1` | - | text does not parse: error: Failed to parse in.cql2 as a CQL2-Text expression |
| text-contains | `contains('Oslo', 'sl')` | ok | same | `CONTAINS('Oslo', 'sl')` | - | /op: `"contains"` vs `"CONTAINS"` |
| text-starts-with | `startsWith('Oslo', 'Os')` | ok | same | `STARTSWITH('Oslo', 'Os')` | - | /op: `"startsWith"` vs `"STARTSWITH"` |
| text-ends-with | `endsWith('Oslo', 'lo')` | ok | same | `ENDSWITH('Oslo', 'lo')` | - | /op: `"endsWith"` vs `"ENDSWITH"` |
| text-not-contains | `not contains('Oslo', 'sl')` | ok | same | `NOT CONTAINS('Oslo', 'sl')` | - | /args/0/op: `"contains"` vs `"CONTAINS"` |
| text-not-starts-with | `not startsWith('Oslo', 'sl')` | ok | same | `NOT STARTSWITH('Oslo', 'sl')` | - | /args/0/op: `"startsWith"` vs `"STARTSWITH"` |
| text-not-ends-with | `not endsWith('Oslo', 'lo')` | ok | same | `NOT ENDSWITH('Oslo', 'lo')` | - | /args/0/op: `"endsWith"` vs `"ENDSWITH"` |
| cond-string-then | `2 > 1 ? 'yes' : 'no'` | error: Failed to parse in.cql2 as a CQL2-Text expression | - | - | - | - |
| cond-string-else | `2 < 1 ? 'yes' : 'no'` | error: Failed to parse in.cql2 as a CQL2-Text expression | - | - | - | - |
| rhs-function | `3 < abs(-5)` | ok | same | `3 < ABS(-5)` | - | /args/1/op: `"abs"` vs `"ABS"` |
| fn-call | `abs(-2)` | ok | same | `ABS(-2)` | - | /op: `"abs"` vs `"ABS"` |
| fn-wrong-arity | `pow(2)` | ok | same | `POW(2)` | - | /op: `"pow"` vs `"POW"` |
| fn-wrong-type | `pow('a', 2)` | ok | same | `'a' ^ 2` | - | /op: `"pow"` vs `"^"` |
| fn-int-to-real | `atan2(1, 1)` | ok | same | `ATAN2(1, 1)` | - | /op: `"atan2"` vs `"ATAN2"` |
| fn-standard | `max(1, 5)` | ok | same | `MAX(1, 5)` | - | /op: `"max"` vs `"MAX"` |
| fn-standard-wrong-arity | `atan2(1, 1, 1)` | ok | same | `ATAN2(1, 1, 1)` | - | /op: `"atan2"` vs `"ATAN2"` |
| core-literal-string | `'abc'` | error: timeout | - | - | - | - |
| core-literal-real | `3.25` | ok | same | `3.25` | - | yes |
| core-literal-boolean | `true` | ok | /: `true` vs `{"property": "true"}` | `true` | - | yes |
| core-array | `a_equals((1, 2, 3), (1, 2, 3))` | ok | same | `A_EQUALS((1, 2, 3), (1, 2, 3))` | - | yes |
| arith-add | `1 + 2` | ok | - | `1 + 2` | - | yes |
| arith-sub | `5 - 7` | ok | - | `5 - 7` | - | yes |
| arith-mul | `3 * 4` | ok | - | `3 * 4` | - | yes |
| arith-div-reals | `7.0 / 2` | ok | - | `7.0 / 2` | - | yes |
| arith-div-integers | `7 / 2` | ok | - | `7 / 2` | - | yes |
| arith-int-div | `7 div 2` | ok | - | `7 DIV 2` | - | yes |
| arith-int-div-negative | `-7 div 2` | ok | - | `-7 DIV 2` | - | yes |
| arith-mod | `7 % 3` | ok | - | `7  3` | - | yes |
| arith-mod-negative | `-7 % 3` | ok | - | `-7  3` | - | yes |
| arith-pow | `2 ^ 10` | ok | same | `2 ^ 10` | - | yes |
| core-and | `1 < 2 and 3 < 4` | ok | - | `1 < 2 AND 3 < 4` | - | yes |
| core-or | `1 > 2 or 3 < 4` | ok | - | `1 > 2 OR 3 < 4` | - | yes |
| core-not | `not (1 = 2)` | ok | - | `NOT(1 = 2)` | - | yes |
| core-not-in-and | `(1 < 2) and not (3 = 4)` | ok | - | `1 < 2 AND NOT(3 = 4)` | - | yes |
| core-equal | `2 = 2` | ok | - | `2 = 2` | - | yes |
| core-not-equal | `2 <> 3` | ok | - | `2 <> 3` | - | yes |
| core-lesser-equal | `2 <= 2` | ok | - | `2 <= 2` | - | yes |
| core-between | `5 between 1 and 10` | ok | - | `5 BETWEEN 1 AND 10` | - | yes |
| core-not-between | `5 not between 6 and 10` | ok | - | `5 NOT BETWEEN 6 AND 10` | - | yes |
| core-in | `2 in (1, 2, 3)` | ok | - | `2 IN (1, 2, 3)` | - | yes |
| core-not-in | `4 not in (1, 2, 3)` | ok | - | `4  (1, 2, 3)` | - | /args: 2 items vs 3 |
| core-is-null | `null is null` | ok | - | `null IS null` | - | yes |
| core-priority | `(1 + 2) * 3` | ok | - | `1 + 2 * 3` | - | /args/0: `{"args": [1, 2], "op": "+"}` vs `1` |
| text-like-percent | `'Oslo' like 'O%'` | ok | same | `'Oslo' LIKE 'O%'` | - | yes |
| text-like-underscore | `'Oslo' like 'O_lo'` | ok | same | `'Oslo' LIKE 'O_lo'` | - | yes |
| text-like-no-match | `'Oslo' like 'B%'` | ok | same | `'Oslo' LIKE 'B%'` | - | yes |
| text-not-like | `'Oslo' not like 'B%'` | ok | - | `'Oslo' NOT LIKE 'B%'` | - | yes |
| text-like-escape | `'50%' like '50\%'` | ok | /args/1: `"50\\%"` vs `"50%"` | `'50%' LIKE '50%'` | - | yes |
| cond-true | `1 < 2 ? 10 : 20` | error: Failed to parse in.cql2 as a CQL2-Text expression | - | - | - | - |
| cond-false | `1 > 2 ? 10 : 20` | error: Failed to parse in.cql2 as a CQL2-Text expression | - | - | - | - |
| array-contains | `a_contains((1, 2, 3), (1, 2))` | ok | - | `A_CONTAINS((1, 2, 3), (1, 2))` | - | yes |
| array-contained-by | `a_containedBy((1, 2), (1, 2, 3))` | ok | - | `A_CONTAINEDBY((1, 2), (1, 2, 3))` | - | yes |
| array-equals | `a_equals((1, 2), (1, 2))` | ok | - | `A_EQUALS((1, 2), (1, 2))` | - | yes |
| array-equals-order | `a_equals((1, 2), (2, 1))` | ok | - | `A_EQUALS((1, 2), (2, 1))` | - | yes |
| array-overlaps | `a_overlaps((1, 2), (2, 3))` | ok | - | `A_OVERLAPS((1, 2), (2, 3))` | - | yes |
| array-overlaps-none | `a_overlaps((1, 2), (3, 4))` | ok | same | `A_OVERLAPS((1, 2), (3, 4))` | - | yes |
| textfn-casei | `casei('ABC') = casei('abc')` | ok | same | `CASEI('ABC') = CASEI('abc')` | - | yes |
| textfn-accenti-o-stroke | `accenti('Øre') = accenti('Ore')` | ok | same | `ACCENTI('Øre') = ACCENTI('Ore')` | `ACCENTI('u00d8re') = ACCENTI('Ore')` | yes |
| textfn-accenti | `accenti('café') = accenti('cafe')` | ok | same | `ACCENTI('café') = ACCENTI('cafe')` | `ACCENTI('cafu00e9') = ACCENTI('cafe')` | yes |
| textfn-accenti-tajik | `accenti('Тоҷикистон') = accenti('Точикистон')` | ok | same | `ACCENTI('Тоҷикистон') = ACCENTI('Точикистон')` | `ACCENTI('u0422u043eu04b7u0438u043au0438u0441u0442u043eu043d') = ACCENTI('u0422u043eu0447u0438u043au0438u0441u0442u043eu043d')` | yes |
| textfn-accenti-cyrillic-seven | `accenti('ҳҶҷҸҿӋӌ') = accenti('хЧчЧҽЧч')` | ok | same | `ACCENTI('ҳҶҷҸҿӋӌ') = ACCENTI('хЧчЧҽЧч')` | `ACCENTI('u04b3u04b6u04b7u04b8u04bfu04cbu04cc') = ACCENTI('u0445u0427u0447u0427u04bdu0427u0447')` | yes |
| textfn-upper-case | `upperCase('abc')` | ok | same | `UPPERCASE('abc')` | - | /op: `"upperCase"` vs `"UPPERCASE"` |
| textfn-lower-case | `lowerCase('ABC')` | ok | same | `LOWERCASE('ABC')` | - | /op: `"lowerCase"` vs `"LOWERCASE"` |
| textfn-concatenate | `concatenate('ab', 'cd')` | ok | same | `CONCATENATE('ab', 'cd')` | - | /op: `"concatenate"` vs `"CONCATENATE"` |
| textfn-substitute | `substitute('a-b-c', '-', '+')` | ok | same | `SUBSTITUTE('a-b-c', '-', '+')` | - | /op: `"substitute"` vs `"SUBSTITUTE"` |
| textfn-format | `format('%d items', 3)` | ok | - | `FORMAT('%d items', 3)` | - | /op: `"format"` vs `"FORMAT"` |
| math-abs | `abs(-2)` | ok | - | `ABS(-2)` | - | /op: `"abs"` vs `"ABS"` |
| math-pow | `pow(2, 3)` | ok | - | `2 ^ 3` | - | /op: `"pow"` vs `"^"` |
| math-min | `min(2, 3)` | ok | - | `MIN(2, 3)` | - | /op: `"min"` vs `"MIN"` |
| math-max | `max(2, 3)` | ok | - | `MAX(2, 3)` | - | /op: `"max"` vs `"MAX"` |
| math-max-several | `max(1, 5, 3)` | ok | - | `MAX(1, 5, 3)` | - | /op: `"max"` vs `"MAX"` |
| math-min-one | `min(7)` | ok | - | `MIN(7)` | - | /op: `"min"` vs `"MIN"` |
| math-log | `log(1)` | ok | - | `LOG(1)` | - | /op: `"log"` vs `"LOG"` |
| math-round-half | `round(2.5)` | ok | - | `ROUND(2.5)` | - | /op: `"round"` vs `"ROUND"` |
| math-round-negative-half | `round(-2.5)` | ok | - | `ROUND(-2.5)` | - | /op: `"round"` vs `"ROUND"` |
| math-sqrt | `sqrt(16)` | ok | - | `SQRT(16)` | - | /op: `"sqrt"` vs `"SQRT"` |
| math-floor | `floor(-1.5)` | ok | - | `FLOOR(-1.5)` | - | /op: `"floor"` vs `"FLOOR"` |
| neq-equal-operands | `2 <> 2` | ok | same | `2 <> 2` | - | yes |
| neq-reversed | `3 <> 2` | ok | same | `3 <> 2` | - | yes |
| neq-larger-first | `10 <> 2` | ok | same | `10 <> 2` | - | yes |
| neq-text | `'a' <> 'b'` | ok | same | `'a' <> 'b'` | - | yes |
| neq-text-equal | `'a' <> 'a'` | ok | same | `'a' <> 'a'` | - | yes |
| neq-no-spaces | `2<>3` | ok | same | `2 <> 3` | - | yes |
| neq-arithmetic | `1 + 1 <> 3` | ok | same | `1 + 1 <> 3` | - | yes |
| neq-and | `1 <> 2 and 3 <> 4` | ok | same | `1 <> 2 AND 3 <> 4` | - | yes |
| neq-compared-to-true | `(2 <> 3) = true` | ok | /args/1: `true` vs `{"property": "true"}` | `2 <> 3 = true` | - | yes |
| neq-not | `not (2 <> 2)` | ok | same | `NOT(2 <> 2)` | - | yes |
| null-arithmetic | `null + 1` | ok | /args/0: `null` vs `{"property": "null"}` | `null + 1` | - | yes |
| null-equal | `null = 1` | ok | /args/0: `null` vs `{"property": "null"}` | `null = 1` | - | yes |
| null-not-equal | `null <> 1` | ok | /args/0: `null` vs `{"property": "null"}` | `null <> 1` | - | yes |
| null-compare | `null > 1` | ok | /args/0: `null` vs `{"property": "null"}` | `null > 1` | - | yes |
| null-like | `null like 'a%'` | ok | /args/0: `null` vs `{"property": "null"}` | `null LIKE 'a%'` | - | yes |
| null-not | `not (null > 1)` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `NOT(null > 1)` | - | yes |
| null-and-true | `(null > 1) and true` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `null > 1 AND true` | - | yes |
| null-and-false | `(null > 1) and false` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `null > 1 AND false` | - | yes |
| null-or-true | `(null > 1) or true` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `null > 1 OR true` | - | yes |
| null-or-false | `(null > 1) or false` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `null > 1 OR false` | - | yes |
| null-is-null | `(null + 1) is null` | ok | /args/0/args/0: `null` vs `{"property": "null"}` | `null + 1 IS null` | - | yes |
| null-literal | `null` | ok | /: `null` vs `{"property": "null"}` | `null` | - | yes |
| null-literal-is-null | `null is null` | ok | /args/0: `null` vs `{"property": "null"}` | `null IS null` | - | yes |
| null-in-null-element | `5 in (1, null)` | ok | /args/1/1: `null` vs `{"property": "null"}` | `5 IN (1, null)` | - | yes |
| null-in-found-with-null-element | `1 in (1, null)` | ok | /args/1/1: `null` vs `{"property": "null"}` | `1 IN (1, null)` | - | yes |
| null-in-empty-list | `5 in ()` | ok | same | `5 IN ()` | - | yes |
| null-null-in-empty-list | `null in ()` | ok | /args/0: `null` vs `{"property": "null"}` | `null IN ()` | - | yes |
| null-null-not-in-empty-list | `null not in ()` | ok | /args: 1 items vs 2 | `null  ()` | - | /args: 2 items vs 0 |
| null-div-by-zero | `1 / 0` | ok | - | `1 / 0` | - | yes |
| null-int-div-by-zero | `7 div 0` | ok | - | `7 DIV 0` | - | yes |
| null-mod-by-zero | `7 % 0` | ok | - | `7  0` | - | yes |
| null-pow-zero-negative | `0 ^ (0 - 1)` | ok | - | `0 ^ 0 - 1` | - | /args/0: `0` vs `{"args": [0, 0], "op": "^"}` |
| null-pow-negative-fraction | `(0 - 8) ^ 0.5` | ok | - | `0 - 8 ^ 0.5` | - | /args/0: `{"args": [0, 8], "op": "-"}` vs `0` |
| null-pow-negative-integer | `(0 - 2) ^ 3` | ok | - | `0 - 2 ^ 3` | - | /args/0: `{"args": [0, 2], "op": "-"}` vs `0` |
| null-sqrt-negative | `sqrt(-1)` | ok | same | `SQRT(-1)` | - | /op: `"sqrt"` vs `"SQRT"` |
| null-log-zero | `log(0)` | ok | same | `LOG(0)` | - | /op: `"log"` vs `"LOG"` |
| null-log10-negative | `log10(-1)` | ok | same | `LOG10(-1)` | - | /op: `"log10"` vs `"LOG10"` |
| null-acos-out-of-domain | `acos(2)` | ok | same | `ACOS(2)` | - | /op: `"acos"` vs `"ACOS"` |
| null-asin-out-of-domain | `asin(-1.5)` | ok | same | `ASIN(-1.5)` | - | /op: `"asin"` vs `"ASIN"` |
| null-pow-function | `pow(-8, 0.5)` | ok | same | `-8 ^ 0.5` | - | /op: `"pow"` vs `"^"` |

### pycartosym

| Case | Input | To CQL2-JSON | Same as the case | Back to CQL2-Text | From `\u` escapes | Stable |
|---|---|---|---|---|---|---|
| math-acos | `acos(1)` | ok | same | `acos(1)` | - | yes |
| math-asin | `asin(1)` | ok | same | `asin(1)` | - | yes |
| math-atan | `atan(1)` | ok | same | `atan(1)` | - | yes |
| math-atan2 | `atan2(1, -1)` | ok | same | `atan2(1, -1)` | - | yes |
| math-ceil | `ceil(-2.5)` | ok | same | `ceil(-2.5)` | - | yes |
| math-ceil-integer | `ceil(2.5)` | ok | same | `ceil(2.5)` | - | yes |
| math-floor-integer | `floor(2.5)` | ok | same | `floor(2.5)` | - | yes |
| math-round-integer | `round(2.5)` | ok | same | `round(2.5)` | - | yes |
| math-cos | `cos(0)` | ok | same | `cos(0)` | - | yes |
| math-cosh | `cosh(0)` | ok | same | `cosh(0)` | - | yes |
| math-exp | `exp(1)` | ok | same | `exp(1)` | - | yes |
| math-log10 | `log10(1000)` | ok | same | `log10(1000)` | - | yes |
| math-sin | `sin(0)` | ok | same | `sin(0)` | - | yes |
| math-sinh | `sinh(0)` | ok | same | `sinh(0)` | - | yes |
| math-tan | `tan(0)` | ok | same | `tan(0)` | - | yes |
| math-tanh | `tanh(0)` | ok | same | `tanh(0)` | - | yes |
| math-random | `random() >= 0 AND random() < 1` | ok | same | `random() >= 0 and random() < 1` | - | yes |
| text-contains | `contains('Oslo', 'sl')` | ok | same | `contains('Oslo', 'sl')` | - | yes |
| text-starts-with | `startsWith('Oslo', 'Os')` | ok | same | `startsWith('Oslo', 'Os')` | - | yes |
| text-ends-with | `endsWith('Oslo', 'lo')` | ok | same | `endsWith('Oslo', 'lo')` | - | yes |
| text-not-contains | `not contains('Oslo', 'sl')` | ok | same | `not contains('Oslo', 'sl')` | - | yes |
| text-not-starts-with | `not startsWith('Oslo', 'sl')` | ok | same | `not startsWith('Oslo', 'sl')` | - | yes |
| text-not-ends-with | `not endsWith('Oslo', 'lo')` | ok | same | `not endsWith('Oslo', 'lo')` | - | yes |
| cond-string-then | `2 > 1 ? 'yes' : 'no'` | ok | same | `2 > 1 ? 'yes' : 'no'` | - | yes |
| cond-string-else | `2 < 1 ? 'yes' : 'no'` | ok | same | `2 < 1 ? 'yes' : 'no'` | - | yes |
| rhs-function | `3 < abs(-5)` | ok | same | `3 < abs(-5)` | - | yes |
| fn-call | `abs(-2)` | ok | same | `abs(-2)` | - | yes |
| fn-wrong-arity | `pow(2)` | ok | same | `pow(2)` | - | yes |
| fn-wrong-type | `pow('a', 2)` | ok | same | `pow('a', 2)` | - | yes |
| fn-int-to-real | `atan2(1, 1)` | ok | same | `atan2(1, 1)` | - | yes |
| fn-standard | `max(1, 5)` | ok | same | `max(1, 5)` | - | yes |
| fn-standard-wrong-arity | `atan2(1, 1, 1)` | ok | same | `atan2(1, 1, 1)` | - | yes |
| core-literal-string | `'abc'` | ok | same | `'abc'` | - | yes |
| core-literal-real | `3.25` | ok | same | `3.25` | - | yes |
| core-literal-boolean | `true` | ok | same | `true` | - | yes |
| core-array | `a_equals((1, 2, 3), (1, 2, 3))` | ok | same | `A_EQUALS([1, 2, 3], [1, 2, 3])` | - | yes |
| arith-add | `1 + 2` | ok | - | `1 + 2` | - | yes |
| arith-sub | `5 - 7` | ok | - | `5 - 7` | - | yes |
| arith-mul | `3 * 4` | ok | - | `3 * 4` | - | yes |
| arith-div-reals | `7.0 / 2` | ok | - | `7.0 / 2` | - | yes |
| arith-div-integers | `7 / 2` | ok | - | `7 / 2` | - | yes |
| arith-int-div | `7 div 2` | ok | - | `//(7, 2)` | - | yes |
| arith-int-div-negative | `-7 div 2` | ok | - | `//(-7, 2)` | - | yes |
| arith-mod | `7 % 3` | ok | - | `7 % 3` | - | yes |
| arith-mod-negative | `-7 % 3` | ok | - | `-7 % 3` | - | yes |
| arith-pow | `2 ^ 10` | ok | same | `2 ^ 10` | - | yes |
| core-and | `1 < 2 and 3 < 4` | ok | - | `1 < 2 and 3 < 4` | - | yes |
| core-or | `1 > 2 or 3 < 4` | ok | - | `1 > 2 or 3 < 4` | - | yes |
| core-not | `not (1 = 2)` | ok | - | `not 1 = 2` | - | yes |
| core-not-in-and | `(1 < 2) and not (3 = 4)` | ok | - | `1 < 2 and not 3 = 4` | - | yes |
| core-equal | `2 = 2` | ok | - | `2 = 2` | - | yes |
| core-not-equal | `2 <> 3` | ok | - | `2 <> 3` | - | yes |
| core-lesser-equal | `2 <= 2` | ok | - | `2 <= 2` | - | yes |
| core-between | `5 between 1 and 10` | ok | - | `5 between 1 and 10` | - | yes |
| core-not-between | `5 not between 6 and 10` | ok | - | `5 not between 6 and 10` | - | yes |
| core-in | `2 in (1, 2, 3)` | ok | - | `2 in (1, 2, 3)` | - | yes |
| core-not-in | `4 not in (1, 2, 3)` | ok | - | `4 not in (1, 2, 3)` | - | yes |
| core-is-null | `null is null` | ok | - | `null is null` | - | yes |
| core-priority | `(1 + 2) * 3` | ok | - | `(1 + 2) * 3` | - | yes |
| text-like-percent | `'Oslo' like 'O%'` | ok | same | `'Oslo' like 'O%'` | - | yes |
| text-like-underscore | `'Oslo' like 'O_lo'` | ok | same | `'Oslo' like 'O_lo'` | - | yes |
| text-like-no-match | `'Oslo' like 'B%'` | ok | same | `'Oslo' like 'B%'` | - | yes |
| text-not-like | `'Oslo' not like 'B%'` | ok | - | `'Oslo' not like 'B%'` | - | yes |
| text-like-escape | `'50%' like '50\%'` | ok | same | `'50%' like '50\%'` | - | yes |
| cond-true | `1 < 2 ? 10 : 20` | ok | same | `1 < 2 ? 10 : 20` | - | yes |
| cond-false | `1 > 2 ? 10 : 20` | ok | same | `1 > 2 ? 10 : 20` | - | yes |
| array-contains | `a_contains((1, 2, 3), (1, 2))` | ok | - | `A_CONTAINS([1, 2, 3], [1, 2])` | - | yes |
| array-contained-by | `a_containedBy((1, 2), (1, 2, 3))` | ok | - | `A_CONTAINEDBY([1, 2], [1, 2, 3])` | - | yes |
| array-equals | `a_equals((1, 2), (1, 2))` | ok | - | `A_EQUALS([1, 2], [1, 2])` | - | yes |
| array-equals-order | `a_equals((1, 2), (2, 1))` | ok | - | `A_EQUALS([1, 2], [2, 1])` | - | yes |
| array-overlaps | `a_overlaps((1, 2), (2, 3))` | ok | - | `A_OVERLAPS([1, 2], [2, 3])` | - | yes |
| array-overlaps-none | `a_overlaps((1, 2), (3, 4))` | ok | same | `A_OVERLAPS([1, 2], [3, 4])` | - | yes |
| textfn-casei | `casei('ABC') = casei('abc')` | ok | same | `CASEI('ABC') = CASEI('abc')` | - | yes |
| textfn-accenti-o-stroke | `accenti('Øre') = accenti('Ore')` | ok | same | `ACCENTI('Øre') = ACCENTI('Ore')` | same | yes |
| textfn-accenti | `accenti('café') = accenti('cafe')` | ok | same | `ACCENTI('café') = ACCENTI('cafe')` | same | yes |
| textfn-accenti-tajik | `accenti('Тоҷикистон') = accenti('Точикистон')` | ok | same | `ACCENTI('Тоҷикистон') = ACCENTI('Точикистон')` | same | yes |
| textfn-accenti-cyrillic-seven | `accenti('ҳҶҷҸҿӋӌ') = accenti('хЧчЧҽЧч')` | ok | same | `ACCENTI('ҳҶҷҸҿӋӌ') = ACCENTI('хЧчЧҽЧч')` | same | yes |
| textfn-upper-case | `upperCase('abc')` | ok | same | `UPPERCASE('abc')` | - | yes |
| textfn-lower-case | `lowerCase('ABC')` | ok | same | `LOWERCASE('ABC')` | - | yes |
| textfn-concatenate | `concatenate('ab', 'cd')` | ok | same | `CONCATENATE('ab', 'cd')` | - | yes |
| textfn-substitute | `substitute('a-b-c', '-', '+')` | ok | same | `SUBSTITUTE('a-b-c', '-', '+')` | - | yes |
| textfn-format | `format('%d items', 3)` | ok | - | `FORMAT('%d items', 3)` | - | yes |
| math-abs | `abs(-2)` | ok | - | `abs(-2)` | - | yes |
| math-pow | `pow(2, 3)` | ok | - | `pow(2, 3)` | - | yes |
| math-min | `min(2, 3)` | ok | - | `min(2, 3)` | - | yes |
| math-max | `max(2, 3)` | ok | - | `max(2, 3)` | - | yes |
| math-max-several | `max(1, 5, 3)` | ok | - | `max(1, 5, 3)` | - | yes |
| math-min-one | `min(7)` | ok | - | `min(7)` | - | yes |
| math-log | `log(1)` | ok | - | `log(1)` | - | yes |
| math-round-half | `round(2.5)` | ok | - | `round(2.5)` | - | yes |
| math-round-negative-half | `round(-2.5)` | ok | - | `round(-2.5)` | - | yes |
| math-sqrt | `sqrt(16)` | ok | - | `sqrt(16)` | - | yes |
| math-floor | `floor(-1.5)` | ok | - | `floor(-1.5)` | - | yes |
| neq-equal-operands | `2 <> 2` | ok | same | `2 <> 2` | - | yes |
| neq-reversed | `3 <> 2` | ok | same | `3 <> 2` | - | yes |
| neq-larger-first | `10 <> 2` | ok | same | `10 <> 2` | - | yes |
| neq-text | `'a' <> 'b'` | ok | same | `'a' <> 'b'` | - | yes |
| neq-text-equal | `'a' <> 'a'` | ok | same | `'a' <> 'a'` | - | yes |
| neq-no-spaces | `2<>3` | ok | same | `2 <> 3` | - | yes |
| neq-arithmetic | `1 + 1 <> 3` | ok | same | `1 + 1 <> 3` | - | yes |
| neq-and | `1 <> 2 and 3 <> 4` | ok | same | `1 <> 2 and 3 <> 4` | - | yes |
| neq-compared-to-true | `(2 <> 3) = true` | ok | same | `2 <> 3 = true` | - | yes |
| neq-not | `not (2 <> 2)` | ok | same | `not 2 <> 2` | - | yes |
| null-arithmetic | `null + 1` | ok | same | `null + 1` | - | yes |
| null-equal | `null = 1` | ok | same | `null = 1` | - | yes |
| null-not-equal | `null <> 1` | ok | same | `null <> 1` | - | yes |
| null-compare | `null > 1` | ok | same | `null > 1` | - | yes |
| null-like | `null like 'a%'` | ok | same | `null like 'a%'` | - | yes |
| null-not | `not (null > 1)` | ok | same | `not null > 1` | - | yes |
| null-and-true | `(null > 1) and true` | ok | same | `null > 1 and true` | - | yes |
| null-and-false | `(null > 1) and false` | ok | same | `null > 1 and false` | - | yes |
| null-or-true | `(null > 1) or true` | ok | same | `null > 1 or true` | - | yes |
| null-or-false | `(null > 1) or false` | ok | same | `null > 1 or false` | - | yes |
| null-is-null | `(null + 1) is null` | ok | same | `null + 1 is null` | - | yes |
| null-literal | `null` | ok | same | `null` | - | yes |
| null-literal-is-null | `null is null` | ok | same | `null is null` | - | yes |
| null-in-null-element | `5 in (1, null)` | ok | same | `5 in (1, null)` | - | yes |
| null-in-found-with-null-element | `1 in (1, null)` | ok | same | `1 in (1, null)` | - | yes |
| null-in-empty-list | `5 in ()` | ok | same | `5 in ()` | - | yes |
| null-null-in-empty-list | `null in ()` | ok | same | `null in ()` | - | yes |
| null-null-not-in-empty-list | `null not in ()` | ok | same | `null not in ()` | - | yes |
| null-div-by-zero | `1 / 0` | ok | - | `1 / 0` | - | yes |
| null-int-div-by-zero | `7 div 0` | ok | - | `//(7, 0)` | - | yes |
| null-mod-by-zero | `7 % 0` | ok | - | `7 % 0` | - | yes |
| null-pow-zero-negative | `0 ^ (0 - 1)` | ok | - | `0 ^ (0 - 1)` | - | yes |
| null-pow-negative-fraction | `(0 - 8) ^ 0.5` | ok | - | `(0 - 8) ^ 0.5` | - | yes |
| null-pow-negative-integer | `(0 - 2) ^ 3` | ok | - | `(0 - 2) ^ 3` | - | yes |
| null-sqrt-negative | `sqrt(-1)` | ok | same | `sqrt(-1)` | - | yes |
| null-log-zero | `log(0)` | ok | same | `log(0)` | - | yes |
| null-log10-negative | `log10(-1)` | ok | same | `log10(-1)` | - | yes |
| null-acos-out-of-domain | `acos(2)` | ok | same | `acos(2)` | - | yes |
| null-asin-out-of-domain | `asin(-1.5)` | ok | same | `asin(-1.5)` | - | yes |
| null-pow-function | `pow(-8, 0.5)` | ok | same | `pow(-8, 0.5)` | - | yes |

## Styles

### libCartoSym

| Example | CSS to JSON | Same as the example's JSON | CSS → JSON → CSS → JSON stable | Example's JSON → CSS → JSON |
|---|---|---|---|---|
| 1-core | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 2-vector-polygon | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 3-vector-line | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 4-vector-point | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 5-coverage-dem | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 6-coverage-sentinel2 | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 7-coverage-ndvi | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 8-coverage-hillshading | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 9-coverage-hillshading-opacity | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 10-natural_earth_economies | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 10-protected-areas | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 11-natural_earth_continents | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |
| 11-rondane-overview | error: CartoSym-JSON output not yet implemented | - | - | to CartoSym-CSS: error: CartoSym-JSON parsing not yet implemented |

### pycartosym

| Example | CSS to JSON | Same as the example's JSON | CSS → JSON → CSS → JSON stable | Example's JSON → CSS → JSON |
|---|---|---|---|---|
| 1-core | ok | same | yes | yes |
| 2-vector-polygon | ok | same | yes | yes |
| 3-vector-line | ok | same | yes | yes |
| 4-vector-point | ok | same | yes | yes |
| 5-coverage-dem | ok | same | yes | yes |
| 6-coverage-sentinel2 | ok | same | yes | yes |
| 7-coverage-ndvi | ok | same | yes | yes |
| 8-coverage-hillshading | ok | same | yes | yes |
| 9-coverage-hillshading-opacity | ok | same | yes | yes |
| 10-natural_earth_economies | ok | same | yes | yes |
| 10-protected-areas | ok | same | yes | yes |
| 11-natural_earth_continents | ok | same | yes | yes |
| 11-rondane-overview | ok | same | yes | yes |
