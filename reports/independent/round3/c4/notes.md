# Notes: places where the text does not give the result, or can be read in more than one way

Evaluator: `evaluator/cq.py` (lexer, parser, evaluator), `evaluator/style.py` (CartoSym-CSS to CartoSym-JSON, cascade), `evaluator/run.py` (writes `results.json`, 224 results). Where a case has `cql2_json` I evaluated it, and I also evaluated its `cql2_text` with my own parser as a cross-check: the two agree for every case except `core-scale` (item 12).

Items 1 to 5 are the ones I consider most important. Each item gives: requirement, the words that leave it open, the readings, what I implemented, and the words relied on.

## 1. `10 -4`, `a -4` as stand-alone expressions: tuple or subtraction
- Requirement: `/req/arithmetic/sub`, `/req/cscss/expressions`; clause 16 "Tuples and related implications" (paragraph at `cscss-tuples-sign`), grammar token `NEGATIVE_NUMERIC_LITERAL`. Cases `minus-10`, `minus-14`.
- Words: "A `-` that follows whitespace and comes directly before a number is also the sign of that number, which then starts a new element of the tuple, as in CSS: `position: 10 -4` is the point (10, -4). With whitespace after the `-`, as in `10 - 4`, or none before it, as in `10-4`, the `-` is a subtraction." The same clause says "Each element of a tuple is an identifier, a variable, ... or a number". The text speaks of `position:`; it does not say whether the rule is limited to a property value.
- Readings: (a) subtraction, as in CQL2-Text (`10 -4` = 6, `a -4` = 6); (b) a two-element tuple everywhere (`10 -4` = (10, -4)); (c) syntax error outside a tuple context.
- Implemented: (b), following the grammar (`tuple` is an alternative of `expression`, and the lexer makes ` -4` one token). The value of a tuple outside a property context is not defined; I return the array `[10, -4]` (`a -4` with a=10 gives `[10, -4]`).
- Relied on: the quoted sentences, "In the grammar, the token `NEGATIVE_NUMERIC_LITERAL` makes this distinction", and the rule `tuple: tupleElement tupleElement | tuple tupleElement`.
- Consequence I also implemented: `(1 + 2) -4` is a syntax error (a parenthesised expression is not a tuple element).

## 2. `accenti` has no folding table
- Requirement: `/req/text-manipulation/accent-insensitize`. Cases `textfn-accenti-tajik`, `textfn-accenti-cyrillic-seven` (and `textfn-accenti-o-stroke`).
- Words: "CQL2 does not name a folding table, so implementations can differ on individual letters. Diacritic folding also folds letters that Unicode does not decompose, such as `Ø` to `O` and `Ł` to `L` ... letters that would need a one-to-many folding, such as `ß` and `Æ`, stay as they are." The closest table is only linked.
- Readings: (a) Unicode decomposition (NFD) and removal of combining marks only; (b) (a) plus a short list of non-decomposable Latin letters; (c) a full external table, which would also fold Cyrillic letters such as `ҷ` (U+04B7) to `ч` (U+0447).
- Implemented: (b): NFD, drop Mn marks (keeping U+3099 and U+309A, "the Japanese dakuten and handakuten are not removed"), then Ø ø Ł ł Đ đ Ħ ħ Ŧ ŧ ı folded to a plain letter (only Ø and Ł are named in the text; the others are my guess). Result: `Øre`/`Ore` and `café`/`cafe` compare equal; the two Cyrillic cases give `false`, because from the text alone I cannot know that `ҷ` folds to `ч`. These two results are therefore a guess about a table I was not given.
- Also open: whether `accenti` result is lower-cased (no; I do not change case).

## 3. `a_equals` and the other array functions: ordered or set semantics
- Requirement: `/req/array-relations/a-equals` (and the other three).
- Words: "each element of `a` is equal to the element of `b` at the same position" in the requirement; but the source has a visible review comment: "this compares in order ... while CQL2 Requirement 16 B evaluates arrays as sets ... which one CartoSym follows is not settled".
- Readings: ordered (`a_equals((1,2),(2,1))` false) or set (true).
- Implemented: ordered, from the requirement's wording. `a_contains`, `a_containedBy`, `a_overlaps` are element-wise membership, so an empty `b` makes `a_contains` true and duplicates do not matter (the text does not mention either).
- Relied on: "have the same number of elements and each element of `a` is equal to the element of `b` at the same position".

## 4. How a style sheet is written to CartoSym-JSON
Several independent gaps, all affecting the `style` cases:
- (a) Tuple as a point: `position: 10 4` could be `[10,4]`, `{"x":10,"y":4}` or `{"x":10.0,"y":4.0}`. The schema allows array and object for `unitPoint`; the text of clause 16 does not say which. Implemented the object with floats for `position` (the shape and the floats the examples `4-vector-point` and `11-rondane-overview` show), and an object `{"x":..,"y":..}` (values as written) for the tuple of an Image `size`. The examples write `hotSpot` as an array, but I used the object for consistency.
- (b) Unit values: `12 pt` is `{"pt":12}` and `12` is `12`, from the schema `unitValue` and the examples. Units are only valid after a number ("An abbreviation is a unit only when it follows a number").
- (c) `alter`: a dotted assignment in a rule body (`stroke.width: 2 px`) becomes an object with `"alter": true`, as in the examples. For `size.x: 6 mm` written inside an `Image { ... }` instance (case `cscss-image-size-x`) the text does not say whether the new object also gets `alter`: there is nothing earlier to alter inside a fresh instance. Implemented without `alter`: `{"x":{"mm":6}}`. The note of `/req/vector/font-inheritance` ("`font.size: 8 pt` changes only its `size`") would suggest `alter` in a cascade, but it speaks of a Text that is already there.
- (d) Cases with no `at` (`neq-selector`, `neq-selector-no-spaces`, `neq-selector-and`): README says the result is "the value found at `at`". I took a missing `at` as the whole document (JSON pointer `""`): `{"stylingRules":[{"selector":..., "symbolizer":{"opacity":0.5}}]}`.
- (e) Selector JSON: a rule `Huts[a]{}` gives `and(dataLayer.id = 'Huts', a)` (shape taken from example `4-vector-point.cs.json`); several layer names give `or`; several `[..]` give `and` folded to the left; the text gives only the logic ("combined with a logical AND/OR"), not the nesting.
- (f) `Dot { color: red }`: an enumeration/colour name stays a string (`"red"`); `#rrggbb` would be `[r,g,b]` (as in the examples) although the schema also allows the hex string.
- (g) Unknown member `uri` in `image: { uri: 'hut.png' }` (cases `cscss-image-*`): the Resource class has `url`, `path`, `id`, ... but no `uri`. The text does not say if an unknown member makes the sheet invalid. Implemented: accepted (the grammar allows any identifier); the cases ask only for `size`.
- (h) `Dot` `size` and `color` are "the same values as the `width` and `color` of its stroke". In JSON I keep the member name the author wrote (`size`), I do not add `stroke: {width}`.
- Words relied on: schema `$defs/unitPoint`, `$defs/unitValue`, `$defs/graphicArray`; clause 16 "Selectors"; example JSON files.

## 5. Updates of array elements (`marker.elements[1]: ...`)
- Requirement: `/req/json/array-element-update`, `/req/cscss/rules`; cases `upd-01..03`, `resolve-01..08`.
- Words: updates are "objects each with an `index` property set to the zero-based index of an element of the array property"; "applying the updates in the order of the array, so that when two updates have the same `index`, the later one applies"; all updates of one array within a styling rule are "written in the same array of updates".
- Open points and my choices:
  - (a) Two assignments to the same index in one rule (`upd-03`, `resolve-03`): keep two entries in order (do not merge into one), because the requirement talks about "two updates" with the same index. Merging would give one entry with the last value.
  - (b) An `index` equal to the current length (example `4-vector-point`: `marker.elements[2]: Text {...}` on a two-element array) is accepted as "append", although "an element of the array property" would exclude it. An index beyond that is an error (`resolve-05`: `{"error": ...}`).
  - (c) `resolve-06`: `marker: null` and then `marker.elements[0].size: 4 px`. Readings: error (partial update of an element that does not exist); `null` ("`null` if there is none"); a default Dot with size 4 px (default Marker has "Single default Dot"). Implemented: error, because `marker: null` means "null, emptying its graphical elements" and a member update needs an element to alter.
  - (d) `alter: true` on an element update value (`marker.elements[0].size: 8 px` becomes `{"index":0,"value":{"alter":true,"size":{"px":8}}}`): the text does not show this form for elements; I used `alter` as for other objects, as the schema `$defs/graphic` allows.
  - (e) The resolved element contains only what rules set (no defaults added, e.g. no default `position`). "once every rule ... has been applied" does not say if defaults are written out. The nested rules without a selector (`resolve-04`) override one another, as the NOTE of `/req/core/nested` says.

## 6. Associativity of `^`
- Requirement: `/req/arithmetic/pow`; case `prio-05` `2 ^ 3 ^ 2`.
- Words: "Operators of the same priority are applied from left to right, except `? :`, which groups to the right." In mathematics and most languages `^` is right-associative.
- Implemented: left to right, (2^3)^2 = 64 (the exception names only `? :`).

## 7. `-2 ^ 2` rule and its reach
- Requirement: `/req/arithmetic/neg`, clause 16 "When the base of `^` is a number with a `-` sign, the sign applies to the result".
- `-2 ^ 2`, `- 2 ^ 2`, `-a ^ 2`, `-(2) ^ 2`: all -4/-9 as written. Open: `-2 ^ 2 ^ 2` (sign applies to which `^`?), and `-2 ^ 0.5`. Implemented: the sign applies to the result of the first `^` only, then the chain continues left to right; `-2 ^ 0.5` is -(2^0.5) = -1.414..., not NULL ("sign applies to the result, as a negation would"). `(-2) ^ 2` is 4 (stated).

## 8. Wrong number or type of function arguments: NULL or error
- Requirement: `/req/functions/call-expressions`; cases `fn-wrong-arity`, `fn-wrong-type`, `fn-standard-wrong-arity`.
- Words: "A Renderer SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters of the Function, in number or type, after these conversions, to NULL." But `/per/functions/type-casts` lets a Renderer "convert arguments of other types ... How such arguments are converted is not specified". README also has `{"error"}` for "the text says the expression is invalid".
- Implemented: NULL for these (the SHALL), no conversions (so `pow('a', 2)` is NULL). An unknown function name has no stated result; I raise an error. A NULL argument: not stated; I give NULL (an argument that is NULL does not match a `number`).

## 9. Operators with operands of other types
- Requirement: `/req/core/relational`, `/req/arithmetic/*`, `/req/core/operations`.
- `'a' = 1`, `'a' < 1`, `'a' + 1`, `true < 1`: the text defines only NULL operands (CQL2 behaviour) and no type errors. Implemented: result NULL for any mix of types (comparison and arithmetic); booleans are compared only with booleans (false < true); strings by code point; arrays by `=` element-wise. Another reading: error, or false for `=`.

## 10. Indexing `(1, 2)[1]`
- Requirement: `/req/cscss/expressions`; priority table "indexing `[ ]`". Case `group-10`.
- No clause says whether indexing starts at 0 or 1, or what happens out of range. Implemented zero-based (the only index base stated anywhere: "zero-based index of an element"), NULL when out of range. Result 2.

## 11. Names, keywords and quoting
- `/req/core/expressions-field-identifiers`; cases `null-property-*`.
- Unquoted `null`, `true`, `false` are literals (any letter case, like the keywords `AND`, `And`); `"null"`, `"true"` are property names. The text says only that CQL2 keywords are reserved and "a property with such a name is written between double quotes". I assumed `null`/`true`/`false` are in that group. A missing property is NULL (so `"null" is null` is true); not stated.
- A bare identifier on the right of `=` (`[dataLayer.type = vector]`) is an enumeration value "In a context where an enumeration is expected"; with no context (my expression cases) it is a property reference.

## 12. `visualization.scaleDenominator`
- `/req/core/scale` defines `sd` of `viz`. The case `core-scale` uses `sysId: visualization.scaleDenominator`, which clause 7 does not define (and the schema `knownSysId` would reject). I evaluate the JSON as given and look it up in the supplied `system` values. The CQL2-Text form `visualization.scaleDenominator` has no rule that makes it a System Identifier (my parser reads the root names `viz`, `dataLayer`, `feature`, `capabilities`, `vendor` only), so the text-only evaluation gives NULL. Only this case differs between my JSON and text results.

## 13. `in` with NULL and the empty list
- `/req/core/relational`. Stated: empty list is false even for NULL; a NULL element gives NULL unless another element equals. Not stated: a NULL first operand with a non-empty list, which I make NULL (as `null = x`); and `not in` as `not` of that (so `null not in ()` is true, as `not false`). Case `null-null-not-in-empty-list`: true.
- `is` with anything other than `null` on the right: the table says "Only used with `null`"; I give a syntax error.

## 14. Number types in results
- `/req/arithmetic/div`: "real-valued quotient ... including when both operands are integers": `8 / 2 / 2` is 2.0 (JSON `2.0`, equal to 2 as a number). `2 ^ 10` returns the integer 1024 when both operands are integers and the exponent is not negative (the text gives no result type for `pow`). `round`/`floor`/`ceil` return integers ("return an `integer`"). `7 div 2` is an integer; `div` and `%` with a real operand: not stated; I truncate the real quotient (`intDiv`) and use `fmod` (`mod`: "the result has the sign of the first operand").
- Overflow, NaN, infinity (e.g. `exp(1000)`): not covered except for `round`/`floor`/`ceil`; I return NULL for any non-finite result.

## 15. Text literals and `like`
- `/req/text-relation/like`, clause 16 "Text literals".
- Case `text-like-escape`: the CQL2-Text is `'50%' like '50\%'`. In a text literal the lexer rule `CHARACTER` accepts a backslash as an ordinary character, so the literal is the four characters `50\%` and the `like` rule makes `\%` a literal `%`: true. The lexer also has `\'` as an escaped quote (`ESCAPED_QUOTE: '\'\'' | '\\\''`), so a pattern ending in `\'` (a literal backslash before the closing quote) cannot be written; not tested.
- Adjacent literals `'a' 'b'` are joined with nothing added (stated). Matching is case-sensitive, over the whole text (not stated).
- `substitute` with an empty search string, and a non-matching `a`: not defined; I leave the text unchanged for non-matches and give NULL for an empty search string.

## 16. `format`
- `/req/text-manipulation/format`: "conversion specifiers of the C `printf` function (ANSI C)". Not stated: what a mismatch is. Implemented: `%d i u o x X` need an integer, `%e f g` a number (integers accepted), `%s` a string only, `%c` a character; a wrong number of arguments or unknown specifier gives NULL (the NOTE says arguments of `format` "match when they match the conversion specifiers"). `%*d` not supported.

## 17. Variables
- `/req/variables/definition`, `/req/json/variables`; cases `var-*`.
- Override from `variables` replaces the definition; a definition that refers to another variable sees the override too (not stated). An undefined variable gives NULL, a variable defined in terms of itself gives an error: neither is stated. Override values were taken as plain values.

## 18. `between` and NULL; `not` priority
- `between`: result when a bound is NULL is not stated; I use the CQL2-style conjunction (`x >= lo and x <= hi`, with the three-valued `and`).
- Priority table: `between` (7) is below the comparisons (6) and `not` (8) is below `between`: `not a = 1 and b = 2` is `(not (a = 1)) and (b = 2)`; `not a is null` is `not (a is null)`. The grammar and the table agree; CQL2 itself has `NOT` bind a predicate, the same result for these cases. `a = 1 = true` chains from the left.

## 19. Metadata and strictness of the sheet grammar
- Grammar: `(propertyAssignmentList SEMI)? stylingRuleList?` needs a `;` after the last assignment; many examples in clause 7 (`{ stroke: { color: black; width: 5 px; } }`) omit it. I accept a missing `;` before `}`. Assignments after nested rules are also accepted (the grammar puts assignments first). Neither is exercised by a case; a strict reading would make such a sheet invalid.
- `position: 10 (-4)` (case `css-06`) is a syntax error: a parenthesised value is not a tuple element ("Each element of a tuple is an identifier, a variable, a hexadecimal color ... or a number").
- `Dot { size: 10 -4 }` (case `css-04`): the tuple (10, -4) for a property that takes one number. Readings: error; or a point. Implemented: error `{"error": ...}`, because `size` of a Dot is "number (uom-qualified)" and a Dot's `size` has "the same values as the `width` of its stroke". An Image `size` accepts a pair ("a UnitPoint sets the width (`x`) and the height (`y`)").
- `position: 10 - 4` / `10-4` (cases `css-01`, `css-02`): subtraction expression, written to JSON as the operation `{"op":"-","args":[10,4]}` (not evaluated, since a `position` is a UnitPoint and the text does not say that an expression yielding a number is valid there).
- `position: - 10 4` (`css-07`): the point (-10, 4) ("`-1` and `- 1` are one constant").

## 20. Randomness
- `/req/math/seeded-random`: "The generator is not prescribed", so any value in [0,1) that depends only on the arguments is valid; I hash `seed:n` with SHA-256. `random()` uses the platform generator. The cases only test range and repeatability.

## 21. Other small points
- `a_overlaps`, `contains` and the others with NULL arguments: NULL (item 8).
- A `?:` condition that is NULL or not a boolean: the else branch ("when its `condition` does not evaluate to true").
- Units outside a property (`5 m` in an expression): value 5, the unit is dropped.
- Keyword case: `AND`, `OR`, `NOT`, `IN`, `IS`, `LIKE`, `BETWEEN`, `DIV` are case-insensitive (lexer option). Function names and unit abbreviations are case-sensitive (not stated).
- The numeric literal `7.` and `.5` are accepted (lexer rule `NUMERIC_LITERAL`); `1e3` is a real.

## Files read outside this folder
- `C:\Users\schhen\.claude\projects\c--Users-schhen-Documents-GitHub-cartographic-symbology\3bbc7a4f-7a45-42c0-8b15-a60618778cd0\tool-results\bx5mffoyp.txt`: not a source about the standard; it is the harness's saved copy of the output of one of my own `cat` commands, which printed only files from inside this folder (`rc-cscss.adoc`, `rc-json.adoc`, `clause_16_cscss.adoc`). Apart from that: none.
