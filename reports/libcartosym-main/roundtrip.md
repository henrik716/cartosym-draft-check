# Round trips through CQL2-JSON and CartoSym-JSON

Generated 2026-12-10 by [`harness/roundtrip.py`](../harness/roundtrip.py) with libCartoSym (cs-canif built from ecere/libCartoSym main @ 5b7a5f8 and ecere/eC main @ bb2f036, on Ubuntu) and pycartosym 0.9.0; the style examples are those of opengeospatial/cartographic-symbology at `52992cd` (branch `main`).

This checks conversion only: whether each implementation writes the same JSON as the case or the example, and whether converting back and forth gives the same JSON again. It does not evaluate anything; [`report.md`](report.md) has the evaluation results. A difference from a case or an example may be in the case, the example or the implementation.

## Summary

| | libCartoSym | pycartosym |
|---|---|---|
| Expressions converted to CQL2-JSON (of 154) | 144 | 154 |
| Same CQL2-JSON as the case (of the 108 cases that give one) | 90 | 107 |
| Text → JSON → text → JSON gives the same JSON (of 154) | 141 | 151 |
| CQL2-JSON with `\u` escapes gives the same CQL2-Text (of the 4 cases with non-ASCII text) | 4 | 4 |
| Examples converted from CartoSym-CSS to CartoSym-JSON (of 15) | 15 | 15 |
| Same CartoSym-JSON as the example (of 15) | 8 | 11 |
| CSS → JSON → CSS → JSON gives the same JSON (of 15) | 13 | 10 |
| The example's JSON → CSS → JSON gives it back (of 15) | 9 | 9 |

## How they are run

- **libCartoSym:** `cs-canif convert in.<ext> out.<ext>`, with `.cql2` (CQL2-Text), `.cql2json`, `.cscss` and `.csjson` (`.cs.json` is read by cs-canif as a Mapbox GL style).
- **pycartosym:** expressions with `cql2.to_cql2_json(cql2.parse_text(text))` and `cql2.to_cql2_text(json)`; styles with `cartosym in.cscss -o out.cs.json` and back.
- JSON is compared as data: member order and the spelling of numbers (`2` and `2.0`) do not matter, but `true` is not `1`. `$comment` members, which keep CSS comments in the JSON, are left out. CQL2-JSON is converted back to CQL2-Text with non-ASCII characters as they are, and, for the cases that have any, also with them as `\u` escapes (both are JSON, RFC 8259), which should give the same CQL2-Text. [`roundtrip.json`](roundtrip.json) has each conversion's output. A difference is shown as the path of the first one, with the expected value (the case's or the example's, or the first conversion's for the round trip) first.

## Expressions

### libCartoSym

| Case | Input | To CQL2-JSON | Same as the case | Back to CQL2-Text | From `\u` escapes | Stable |
|---|---|---|---|---|---|---|
| math-acos | `acos(1)` | ok | same | `ACOS(1)` | - | yes |
| math-asin | `asin(1)` | ok | same | `ASIN(1)` | - | yes |
| math-atan | `atan(1)` | ok | same | `ATAN(1)` | - | yes |
| math-atan2 | `atan2(1, -1)` | ok | same | `ATAN2(1, -1)` | - | yes |
| math-ceil | `ceil(-2.5)` | ok | same | `CEIL(-2.5)` | - | yes |
| math-ceil-integer | `ceil(2.5)` | ok | same | `CEIL(2.5)` | - | yes |
| math-floor-integer | `floor(2.5)` | ok | same | `FLOOR(2.5)` | - | yes |
| math-round-integer | `round(2.5)` | ok | same | `ROUND(2.5)` | - | yes |
| math-cos | `cos(0)` | ok | same | `COS(0)` | - | yes |
| math-cosh | `cosh(0)` | ok | same | `COSH(0)` | - | yes |
| math-exp | `exp(1)` | ok | same | `EXP(1)` | - | yes |
| math-log10 | `log10(1000)` | ok | same | `LOG10(1000)` | - | yes |
| math-sin | `sin(0)` | ok | same | `SIN(0)` | - | yes |
| math-sinh | `sinh(0)` | ok | same | `SINH(0)` | - | yes |
| math-tan | `tan(0)` | ok | same | `TAN(0)` | - | yes |
| math-tanh | `tanh(0)` | ok | same | `TANH(0)` | - | yes |
| math-random | `random() >= 0 AND random() < 1` | ok | same | `RANDOM() >= 0 AND RANDOM() < 1` | - | yes |
| math-seeded-random-range | `seededRandom(7, 3) >= 0 AND seededRandom(7, 3) < 1` | ok | /args/0/args/0/op: `"seededRandom"` vs `"SEEDEDRANDOM"` | `SEEDEDRANDOM(7, 3) >= 0 AND SEEDEDRANDOM(7, 3) < 1` | - | yes |
| math-seeded-random-same | `seededRandom(7, 3) = seededRandom(7, 3)` | ok | /args/0/op: `"seededRandom"` vs `"SEEDEDRANDOM"` | `SEEDEDRANDOM(7, 3) = SEEDEDRANDOM(7, 3)` | - | yes |
| text-contains | `contains('Oslo', 'sl')` | ok | same | `CONTAINS('Oslo', 'sl')` | - | yes |
| text-starts-with | `startsWith('Oslo', 'Os')` | ok | same | `STARTSWITH('Oslo', 'Os')` | - | yes |
| text-ends-with | `endsWith('Oslo', 'lo')` | ok | same | `ENDSWITH('Oslo', 'lo')` | - | yes |
| text-not-contains | `not contains('Oslo', 'sl')` | ok | same | `NOT CONTAINS('Oslo', 'sl')` | - | yes |
| text-not-starts-with | `not startsWith('Oslo', 'sl')` | ok | same | `NOT STARTSWITH('Oslo', 'sl')` | - | yes |
| text-not-ends-with | `not endsWith('Oslo', 'lo')` | ok | same | `NOT ENDSWITH('Oslo', 'lo')` | - | yes |
| cond-string-then | `2 > 1 ? 'yes' : 'no'` | ok | same | `"?:"(2 > 1, 'yes', 'no')` | - | yes |
| cond-string-else | `2 < 1 ? 'yes' : 'no'` | ok | same | `"?:"(2 < 1, 'yes', 'no')` | - | yes |
| rhs-function | `3 < abs(-5)` | ok | same | `3 < ABS(-5)` | - | yes |
| fn-call | `abs(-2)` | ok | same | `ABS(-2)` | - | yes |
| fn-wrong-arity | `pow(2)` | ok | same | `POW(2)` | - | yes |
| fn-wrong-type | `pow('a', 2)` | ok | /op: `"pow"` vs `"^"` | `'a' ^ 2` | - | yes |
| fn-int-to-real | `atan2(1, 1)` | ok | same | `ATAN2(1, 1)` | - | yes |
| fn-standard | `max(1, 5)` | ok | same | `MAX(1, 5)` | - | yes |
| fn-standard-wrong-arity | `atan2(1, 1, 1)` | ok | same | `ATAN2(1, 1, 1)` | - | yes |
| core-literal-string | `'abc'` | ok | same | `'abc'` | - | yes |
| core-literal-real | `3.25` | ok | same | `3.25` | - | yes |
| core-literal-boolean | `true` | ok | same | `true` | - | yes |
| core-array | `a_equals((1, 2, 3), (1, 2, 3))` | ok | same | `A_EQUALS((1, 2, 3), (1, 2, 3))` | - | yes |
| arith-add | `1 + 2` | ok | - | `1 + 2` | - | yes |
| arith-sub | `5 - 7` | ok | - | `5 - 7` | - | yes |
| arith-mul | `3 * 4` | ok | - | `3 * 4` | - | yes |
| arith-div-reals | `7.0 / 2` | ok | - | `7.0 / 2` | - | yes |
| arith-div-integers | `7 / 2` | ok | - | `7 / 2` | - | yes |
| arith-int-div | `7 div 2` | ok | - | `7 DIV 2` | - | yes |
| arith-int-div-negative | `-7 div 2` | ok | - | `-7 DIV 2` | - | yes |
| arith-mod | `7 % 3` | ok | - | `7 % 3` | - | yes |
| arith-mod-negative | `-7 % 3` | ok | - | `-7 % 3` | - | yes |
| arith-pow | `2 ^ 10` | ok | same | `2 ^ 10` | - | yes |
| arith-neg | `-(2 - 5)` | ok | same | `-2 - 5` | - | /args: 1 items vs 2 |
| arith-neg-before-pow | `-(2) ^ 2` | ok | same | `-2 ^ 2` | - | yes |
| arith-neg-before-pow-call | `-abs(2) ^ 2` | ok | same | `-ABS(2) ^ 2` | - | yes |
| core-and | `1 < 2 and 3 < 4` | ok | - | `1 < 2 AND 3 < 4` | - | yes |
| core-or | `1 > 2 or 3 < 4` | ok | - | `1 > 2 OR 3 < 4` | - | yes |
| core-not | `not (1 = 2)` | ok | - | `NOT(1 = 2)` | - | yes |
| core-not-in-and | `(1 < 2) and not (3 = 4)` | ok | - | `1 < 2 AND (NOT(3 = 4))` | - | yes |
| core-equal | `2 = 2` | ok | - | `2 = 2` | - | yes |
| core-not-equal | `2 <> 3` | ok | - | `2 <> 3` | - | yes |
| core-lesser-equal | `2 <= 2` | ok | - | `2 <= 2` | - | yes |
| core-between | `5 between 1 and 10` | ok | - | error: Failed to parse in.cql2json as a CQL2-JSON expression | - | - |
| core-not-between | `5 not between 6 and 10` | ok | - | error: Failed to parse in.cql2json as a CQL2-JSON expression | - | - |
| core-in | `2 in (1, 2, 3)` | ok | - | `2 IN (1, 2, 3)` | - | yes |
| core-not-in | `4 not in (1, 2, 3)` | ok | - | `4 NOT IN (1, 2, 3)` | - | yes |
| core-is-null | `null is null` | ok | - | `null IS null` | - | yes |
| core-priority | `(1 + 2) * 3` | ok | - | `(1 + 2) * 3` | - | yes |
| text-like-percent | `'Oslo' like 'O%'` | ok | same | `'Oslo' LIKE 'O%'` | - | yes |
| text-like-underscore | `'Oslo' like 'O_lo'` | ok | same | `'Oslo' LIKE 'O_lo'` | - | yes |
| text-like-no-match | `'Oslo' like 'B%'` | ok | same | `'Oslo' LIKE 'B%'` | - | yes |
| text-not-like | `'Oslo' not like 'B%'` | ok | - | `'Oslo' NOT LIKE 'B%'` | - | yes |
| text-like-escape | `'50%' like '50\%'` | ok | same | `'50%' LIKE '50\%'` | - | yes |
| cond-true | `1 < 2 ? 10 : 20` | ok | same | `"?:"(1 < 2, 10, 20)` | - | yes |
| cond-false | `1 > 2 ? 10 : 20` | ok | same | `"?:"(1 > 2, 10, 20)` | - | yes |
| array-contains | `a_contains((1, 2, 3), (1, 2))` | ok | - | `A_CONTAINS((1, 2, 3), (1, 2))` | - | yes |
| array-contained-by | `a_containedBy((1, 2), (1, 2, 3))` | ok | - | `A_CONTAINEDBY((1, 2), (1, 2, 3))` | - | yes |
| array-equals | `a_equals((1, 2), (1, 2))` | ok | - | `A_EQUALS((1, 2), (1, 2))` | - | yes |
| array-equals-order | `a_equals((1, 2), (2, 1))` | ok | - | `A_EQUALS((1, 2), (2, 1))` | - | yes |
| array-overlaps | `a_overlaps((1, 2), (2, 3))` | ok | - | `A_OVERLAPS((1, 2), (2, 3))` | - | yes |
| array-overlaps-none | `a_overlaps((1, 2), (3, 4))` | ok | same | `A_OVERLAPS((1, 2), (3, 4))` | - | yes |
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
| math-abs | `abs(-2)` | ok | - | `ABS(-2)` | - | yes |
| math-pow | `pow(2, 3)` | ok | - | `2 ^ 3` | - | yes |
| math-min | `min(2, 3)` | ok | - | `MIN(2, 3)` | - | yes |
| math-max | `max(2, 3)` | ok | - | `MAX(2, 3)` | - | yes |
| math-max-several | `max(1, 5, 3)` | ok | - | `MAX(1, 5, 3)` | - | yes |
| math-min-one | `min(7)` | ok | - | `MIN(7)` | - | yes |
| math-log | `log(1)` | ok | - | `LOG(1)` | - | yes |
| math-round-half | `round(2.5)` | ok | - | `ROUND(2.5)` | - | yes |
| math-round-negative-half | `round(-2.5)` | ok | - | `ROUND(-2.5)` | - | yes |
| math-sqrt | `sqrt(16)` | ok | - | `SQRT(16)` | - | yes |
| math-floor | `floor(-1.5)` | ok | - | `FLOOR(-1.5)` | - | yes |
| neq-equal-operands | `2 <> 2` | ok | same | `2 <> 2` | - | yes |
| neq-reversed | `3 <> 2` | ok | same | `3 <> 2` | - | yes |
| neq-larger-first | `10 <> 2` | ok | same | `10 <> 2` | - | yes |
| neq-text | `'a' <> 'b'` | ok | same | `'a' <> 'b'` | - | yes |
| neq-text-equal | `'a' <> 'a'` | ok | same | `'a' <> 'a'` | - | yes |
| neq-no-spaces | `2<>3` | ok | same | `2 <> 3` | - | yes |
| neq-arithmetic | `1 + 1 <> 3` | ok | same | `(1 + 1) <> 3` | - | yes |
| neq-and | `1 <> 2 and 3 <> 4` | ok | same | `1 <> 2 AND 3 <> 4` | - | yes |
| neq-compared-to-true | `(2 <> 3) = true` | ok | same | `2 <> 3 = true` | - | yes |
| neq-not | `not (2 <> 2)` | ok | same | `NOT(2 <> 2)` | - | yes |
| null-arithmetic | `null + 1` | ok | same | `null + 1` | - | yes |
| null-equal | `null = 1` | ok | same | `null = 1` | - | yes |
| null-not-equal | `null <> 1` | ok | same | `null <> 1` | - | yes |
| null-compare | `null > 1` | ok | same | `null > 1` | - | yes |
| null-like | `null like 'a%'` | ok | same | `null LIKE 'a%'` | - | yes |
| null-not | `not (null > 1)` | ok | same | `NOT(null > 1)` | - | yes |
| null-and-true | `(null > 1) and true` | ok | same | `null > 1 AND true` | - | yes |
| null-and-false | `(null > 1) and false` | ok | same | `null > 1 AND false` | - | yes |
| null-or-true | `(null > 1) or true` | ok | same | `null > 1 OR true` | - | yes |
| null-or-false | `(null > 1) or false` | ok | same | `null > 1 OR false` | - | yes |
| null-is-null | `(null + 1) is null` | ok | same | `null + 1 IS null` | - | yes |
| null-literal | `null` | ok | same | `null` | - | yes |
| null-literal-is-null | `null is null` | ok | same | `null IS null` | - | yes |
| null-in-null-element | `5 in (1, null)` | ok | same | `5 IN (1, null)` | - | yes |
| null-in-found-with-null-element | `1 in (1, null)` | ok | same | `1 IN (1, null)` | - | yes |
| null-in-empty-list | `5 in ()` | ok | same | `5 IN ()` | - | yes |
| null-null-in-empty-list | `null in ()` | ok | same | `null IN ()` | - | yes |
| null-null-not-in-empty-list | `null not in ()` | ok | same | `null NOT IN ()` | - | yes |
| null-div-by-zero | `1 / 0` | ok | - | `1 / 0` | - | yes |
| null-int-div-by-zero | `7 div 0` | ok | - | `7 DIV 0` | - | yes |
| null-mod-by-zero | `7 % 0` | ok | - | `7 % 0` | - | yes |
| null-pow-zero-negative | `0 ^ (0 - 1)` | ok | - | `0 ^ (0 - 1)` | - | yes |
| null-pow-negative-fraction | `(0 - 8) ^ 0.5` | ok | - | `(0 - 8) ^ 0.5` | - | yes |
| null-pow-negative-integer | `(0 - 2) ^ 3` | ok | - | `(0 - 2) ^ 3` | - | yes |
| null-sqrt-negative | `sqrt(-1)` | ok | same | `SQRT(-1)` | - | yes |
| null-log-zero | `log(0)` | ok | same | `LOG(0)` | - | yes |
| null-log10-negative | `log10(-1)` | ok | same | `LOG10(-1)` | - | yes |
| null-acos-out-of-domain | `acos(2)` | ok | same | `ACOS(2)` | - | yes |
| null-asin-out-of-domain | `asin(-1.5)` | ok | same | `ASIN(-1.5)` | - | yes |
| null-pow-function | `pow(-8, 0.5)` | ok | /op: `"pow"` vs `"^"` | `(-8) ^ 0.5` | - | yes |
| text255-lower | `lower('ABC')` | ok | /op: `"lower"` vs `"LOWER"` | `LOWER('ABC')` | - | yes |
| text255-upper | `upper('abc')` | ok | /op: `"upper"` vs `"UPPER"` | `UPPER('abc')` | - | yes |
| text255-replace | `replace('a-b-c', '-', '+')` | ok | /op: `"replace"` vs `"REPLACE"` | `REPLACE('a-b-c', '-', '+')` | - | yes |
| text255-concat-three | `concat('a', 'b', 'c')` | error: output is not UTF-8 (invalid continuation byte at byte 22): b'{\n   "op" : "concaten`\xe3\xb4,\xde_",\n   "args" : [ "a", "b", "c" ]\n}\n' | - | - | - | - |
| text267-concat-null | `concat('Road ', null)` | error: output is not UTF-8 (invalid start byte at byte 23): b'{\n   "op" : "concaten\x10S\x86\x94\xc5Y",\n   "args" : [ "Road ", null ]\n}\n' | - | - | - | - |
| text267-whole-real | `concat('', 3.0)` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc02/\x85}b",\n   "args" : [ "", 3.0 ]\n}\n' | - | - | - | - |
| text267-negative-whole-real | `concat('', -3.0)` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc0\x028\x8f\xceb",\n   "args" : [ "", -3.0 ]\n}\n' | - | - | - | - |
| text267-real | `concat('', 2.25)` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc0r\x90\\n\xc4Z",\n   "args" : [ "", 2.25 ]\n}\n' | - | - | - | - |
| text267-real-shortest | `concat('', 0.1)` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc0\x02\xe50AX",\n   "args" : [ "", 0.1 ]\n}\n' | - | - | - | - |
| text267-large-real | `concat('', 1e22)` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc0b\xb6\xb4`\\\\",\n   "args" : [ "", 1.000000e+22 ]\n}\n' | - | - | - | - |
| text267-boolean | `concat('x', true)` | error: output is not UTF-8 (invalid start byte at byte 23): b'{\n   "op" : "concaten\x10#\x91\xac\xdaW",\n   "args" : [ "x", true ]\n}\n' | - | - | - | - |
| text267-array | `concat('', (1, (2, 3)))` | error: output is not UTF-8 (invalid start byte at byte 21): b'{\n   "op" : "concaten\xc0\x92\xe4L\xec\\\\",\n   "args" : [ "", [ 1, [ 2, 3 ] ] ]\n}\n' | - | - | - | - |
| text267-array-null | `concat('', (1, null, 3))` | error: output is not UTF-8 (invalid continuation byte at byte 25): b'{\n   "op" : "concaten\x10s\x0e0\xcbZ",\n   "args" : [ "", [ 1, null, 3 ] ]\n}\n' | - | - | - | - |
| text267-upper-number | `upper(2.5)` | ok | /op: `"upper"` vs `"UPPER"` | `UPPER(2.5)` | - | yes |
| text267-format-s-number | `format('%s m', 3.0)` | ok | same | `FORMAT('%s m', 3.0)` | - | yes |
| text267-format-s-array | `format('%d: %s', 2614, (1, 2))` | ok | same | `FORMAT('%d: %s', 2614, (1, 2))` | - | yes |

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
| math-seeded-random-range | `seededRandom(7, 3) >= 0 AND seededRandom(7, 3) < 1` | ok | same | `seededRandom(7, 3) >= 0 and seededRandom(7, 3) < 1` | - | yes |
| math-seeded-random-same | `seededRandom(7, 3) = seededRandom(7, 3)` | ok | same | `seededRandom(7, 3) = seededRandom(7, 3)` | - | yes |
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
| arith-neg | `-(2 - 5)` | ok | same | `{'op': '-', 'args': [{'op': '-', 'args': [2, 5]}]}` | - | /args: missing |
| arith-neg-before-pow | `-(2) ^ 2` | ok | same | `{'op': '-', 'args': [{'op': '^', 'args': [2, 2]}]}` | - | /args: missing |
| arith-neg-before-pow-call | `-abs(2) ^ 2` | ok | /args: 1 items vs 2 | `({'op': '-', 'args': [{'op': 'abs', 'args': [2]}]}) ^ 2` | - | /args: 2 items vs 3 |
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
| text255-lower | `lower('ABC')` | ok | same | `lower('ABC')` | - | yes |
| text255-upper | `upper('abc')` | ok | same | `upper('abc')` | - | yes |
| text255-replace | `replace('a-b-c', '-', '+')` | ok | same | `replace('a-b-c', '-', '+')` | - | yes |
| text255-concat-three | `concat('a', 'b', 'c')` | ok | same | `concat('a', 'b', 'c')` | - | yes |
| text267-concat-null | `concat('Road ', null)` | ok | same | `concat('Road ', null)` | - | yes |
| text267-whole-real | `concat('', 3.0)` | ok | same | `concat('', 3.0)` | - | yes |
| text267-negative-whole-real | `concat('', -3.0)` | ok | same | `concat('', -3.0)` | - | yes |
| text267-real | `concat('', 2.25)` | ok | same | `concat('', 2.25)` | - | yes |
| text267-real-shortest | `concat('', 0.1)` | ok | same | `concat('', 0.1)` | - | yes |
| text267-large-real | `concat('', 1e22)` | ok | same | `concat('', 1e+22)` | - | yes |
| text267-boolean | `concat('x', true)` | ok | same | `concat('x', true)` | - | yes |
| text267-array | `concat('', (1, (2, 3)))` | ok | same | `concat('', [1, [2, 3]])` | - | yes |
| text267-array-null | `concat('', (1, null, 3))` | ok | same | `concat('', [1, null, 3])` | - | yes |
| text267-upper-number | `upper(2.5)` | ok | same | `upper(2.5)` | - | yes |
| text267-format-s-number | `format('%s m', 3.0)` | ok | same | `FORMAT('%s m', 3.0)` | - | yes |
| text267-format-s-array | `format('%d: %s', 2614, (1, 2))` | ok | same | `FORMAT('%d: %s', 2614, [1, 2])` | - | yes |

## Styles

### libCartoSym

| Example | CSS to JSON | Same as the example's JSON | CSS → JSON → CSS → JSON stable | Example's JSON → CSS → JSON |
|---|---|---|---|---|
| 1-core | ok | same | yes | yes |
| 2-vector-polygon | ok | /stylingRules/0/nestedRules/0/nestedRules/3/symbolizer/marker/elements/0/position: `{"x": 20.0, "y": 0.0}` vs `[20, 0]` | /stylingRules/0/nestedRules/0/nestedRules/3/symbolizer/marker/placement: missing | /stylingRules/0/nestedRules/0/nestedRules/3/symbolizer/marker/elements/0/position: `{"x": 20.0, "y": 0.0}` vs `[20.0, 0.0]` |
| 3-vector-line | ok | /stylingRules/0/nestedRules/0/nestedRules/4/symbolizer/marker/placement/at/0: `"vertices"` vs `{"property": "vertices"}` | /stylingRules/0/nestedRules/0/nestedRules/4/symbolizer/marker/placement: missing | /stylingRules/0/nestedRules/0/nestedRules/4/symbolizer/marker/placement: missing |
| 4-vector-point | ok | /stylingRules/0/nestedRules/0/nestedRules/0/nestedRules/0/symbolizer/marker/elements/0/value/position: `{"x": 12.0, "y": 0.0}` vs `[12, 0]` | yes | /stylingRules/0/nestedRules/0/nestedRules/0/nestedRules/0/symbolizer/marker/elements/0/value/position: `{"x": 12.0, "y": 0.0}` vs `[12.0, 0.0]` |
| 5-coverage-dem | ok | same | yes | yes |
| 6-coverage-sentinel2 | ok | same | yes | yes |
| 7-coverage-ndvi | ok | same | yes | yes |
| 8-coverage-hillshading | ok | same | yes | yes |
| 9-coverage-hillshading-opacity | ok | same | yes | yes |
| 14-coverage-rem | ok | /stylingRules/0/symbolizer/colorMap/0/1: `"#32127a"` vs `[50, 18, 122]` | yes | yes |
| gallery/feature-passes | ok | /stylingRules/0/nestedRules/0/symbolizer/stroke/casing/cap: `"butt"` vs `{"property": "butt"}` | yes | /stylingRules/0/nestedRules/5/selector/args/0/args/0/args/0/property: added (`"feature.pass"`) |
| gallery/natural-earth | ok | /stylingRules/6/nestedRules/0/symbolizer/label/elements/2/position: missing | yes | /stylingRules/6/nestedRules/0/symbolizer/label/elements/2/position: `{"x": 10.0, "y": -4.0}` vs `[10.0, -4.0]` |
| gallery/protected-areas | ok | same | yes | yes |
| gallery/rondane-overview | ok | /stylingRules/2/symbolizer/colorMap/0/1: `"#e4f4f7"` vs `[228, 244, 247]` | yes | /stylingRules/7/nestedRules/0/symbolizer/label/elements/2/position: `{"x": 10.0, "y": 4.0}` vs `[10.0, 4.0]` |
| gallery/visualization-passes | ok | same | yes | yes |

### pycartosym

| Example | CSS to JSON | Same as the example's JSON | CSS → JSON → CSS → JSON stable | Example's JSON → CSS → JSON |
|---|---|---|---|---|
| 1-core | ok | same | yes | yes |
| 2-vector-polygon | ok | /stylingRules/0/nestedRules/0/nestedRules/3/symbolizer/marker/placement: missing | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas |
| 3-vector-line | ok | /stylingRules/0/nestedRules/0/nestedRules/4/symbolizer/marker/placement: missing | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas |
| 4-vector-point | ok | same | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'sysId': 'dataLayer.featuresGeometryDimension'} is not valid under any of the given schemas |
| 5-coverage-dem | ok | same | yes | yes |
| 6-coverage-sentinel2 | ok | same | yes | yes |
| 7-coverage-ndvi | ok | same | yes | yes |
| 8-coverage-hillshading | ok | same | yes | yes |
| 9-coverage-hillshading-opacity | ok | same | yes | yes |
| 14-coverage-rem | ok | same | yes | yes |
| gallery/feature-passes | ok | /stylingRules/0/nestedRules/0/symbolizer/stroke/casing/cap: missing | yes | to CartoSym-CSS: error: error: in.cs.json: conversion failed: 20 validation errors for Style |
| gallery/natural-earth | ok | same | yes | yes |
| gallery/protected-areas | ok | /metadata/description: `"This style is used to draw the protected areas...` vs `"This style is used to draw the protected areas...` | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'pt': 8.5} is not valid under any of the given schemas | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'pt': 8.5} is not valid under any of the given schemas |
| gallery/rondane-overview | ok | same | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'pt': 14} is not valid under any of the given schemas | to CartoSym-CSS: error: error: in.cs.json: does not match the CartoSym-JSON schema: {'pt': 14} is not valid under any of the given schemas |
| gallery/visualization-passes | ok | same | yes | yes |
