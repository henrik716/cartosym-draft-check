# Notes: places where the text leaves the result open

Evaluator: `evaluator/` (`csparse.py` lexer and parser written from clause 16 and the ANTLR grammar, `cqleval.py` conversion to JSON and evaluation, `styles.py` style sheet to CartoSym-JSON and resolution, `run.py` runs `cases.json` and writes `results.json`). Run with `uv run --no-project python evaluator/run.py -v`.

Method: where a case has `cql2_json`, that is evaluated. I also parsed `cql2_text` for those cases and compared: text and JSON gave the same value in every case. The notes below say "implemented" for what is in `results.json`.

The first five entries are the ones that most change results.

## 1. Tuple or subtraction in `10 -4`, and what a tuple is as an expression result

- Requirement: `/req/cscss/expressions`, `/req/arithmetic/sub` (cases minus-10, minus-14, css-03, css-04).
- Words: "A `-` that follows whitespace and comes directly before a number is also the sign of that number, which then starts a new element of the tuple, as in CSS: `position: 10 -4` is the point (10, -4). With whitespace after the `-`, as in `10 - 4`, or none before it, as in `10-4`, the `-` is a subtraction."
- Readings: (a) `10 -4` is always a tuple, also as a bare expression outside any tuple-valued property, so its value is the array `[10, -4]`; (b) outside a tuple context the lexer rule is ignored and `10 -4` is `6`, as the requirement id `/req/arithmetic/sub` of minus-10 suggests; (c) invalid.
- Implemented: (a). `10 -4` gives `[10, -4]`, `a -4` with a=10 gives `[10, -4]` (the identifier element is resolved as a property). The text never says what a tuple evaluates to when it is not an instance of a class (an expression result is "number, string, boolean or array" in the README), nor whether identifier elements of a tuple are resolved as properties, variables or enumeration values.
- Related (css-04): `Dot { size: 10 -4 }`. The tuple is two values where `size` takes one value. Words: "Dot ... with a uom-qualified `size` property". Readings: error (tuple does not fit a scalar), or the first value, or `10 - 4` = 6. Implemented: `{"error": ...}`. Nothing says which type mismatches make a style invalid.

## 2. Associativity of `^`

- Requirement: `/req/arithmetic/pow` and the operator priority table in clause 16 (case prio-05 `2 ^ 3 ^ 2`).
- Words: "Operators of the same priority are applied from left to right, except `? :`, which groups to the right." Elsewhere: "`-a ^ 2` is `-(a ^ 2)`, as in mathematics".
- Readings: left to right gives (2^3)^2 = 64; the mathematical convention (right-associative power) gives 2^(3^2) = 512.
- Implemented: 64, from the words "from left to right, except `? :`" (the exception lists only `? :`; the ANTLR rule also has no `<assoc=right>` on `^`).

## 3. A function called with the wrong number or type of arguments

- Requirement: `/req/functions/call-expressions`, `/per/functions/type-casts` (cases fn-wrong-arity, fn-wrong-type, fn-standard-wrong-arity).
- Words: "A Renderer SHALL evaluate a FunctionCallExpression whose arguments do not match the parameters of the Function, in number or type, after these conversions, to NULL." versus the README, which says the result is an error "where the text says the expression is invalid". The permission "A Renderer MAY convert arguments of other types to the type of the parameter ... How such arguments are converted is not specified."
- Readings: NULL (normative sentence); `{"error"}` (invalid expression); with the permission, `pow('a', 2)` may be converted ('a' to a number) and give something else.
- Implemented: NULL for all three, using the SHALL sentence. I applied no conversions (the permission is optional and unspecified), so a numeric function given a string is always NULL, and a text function given a number is NULL.
- Also unclear: whether a NULL argument to a function (`abs(null)`) is a type mismatch (NULL) or propagates NULL; same result here (NULL). An unknown function name has no stated result; I return `{"error"}`.

## 4. `accenti` has no folding table in the text

- Requirement: `/req/text-manipulation/accent-insensitize` (cases textfn-accenti, textfn-accenti-o-stroke, textfn-accenti-tajik, textfn-accenti-cyrillic-seven).
- Words: "implementing accent stripping and diacritic folding." and the NOTE: "CQL2 does not name a folding table, so implementations can differ on individual letters. Diacritic folding also folds letters that Unicode does not decompose, such as `Ø` to `O` and `Ł` to `L` ... letters that would need a one-to-many folding, such as `ß` and `Æ`, stay as they are ... the Japanese dakuten and handakuten are not removed. The closest published table is `DiacriticFolding.txt`" (not in the folder, and I did not look for it).
- Readings: strip only Unicode combining marks (NFD), which fails for `Ø`, and for Cyrillic letters like `ҷ`; or fold with a full table.
- Implemented: NFD with combining marks removed (not for Hangul), then for letters whose Unicode name has "... WITH <something>" the base letter of the same name (`Ø` to `O`, `ҷ` to `ч`, `ҳ` to `х`, `ҿ` to `ҽ`), kana left alone, and `KHAKASSIAN CHE` folded to `CHE` by hand (needed for the 6th and 7th letters in textfn-accenti-cyrillic-seven; I took this from my own idea that Khakassian Che is a Che variant, not from the text). The text does not say which Cyrillic letters fold, so the Tajik and "cyrillic-seven" results are my reading of "diacritic folding", all four cases give true. Whether `Ӌ` folds to `Ч` is not determined by the words.
- `casei`: "as the CQL2 `casei` function ... two strings differing only in letter case compare as equal". Readings: lower-case, upper-case, Unicode case folding (`ß` to `ss`). Implemented: `str.casefold()`. The CQL2 text is not in the folder.

## 5. Updates of array elements: out-of-range index, update of a `null` marker, repeated updates, shape of the JSON

- Requirement: `/req/json/array-element-update`, `/req/cscss/rules`, `/req/core/nested` (cases upd-01..03, resolve-01..08).
- Words: "updates ... objects each with an `index` property set to the zero-based index of an element of the array property"; "A Renderer SHALL support updating only the array elements identified by `index`, preserving the other elements of the array, and applying the updates in the order of the array, so that when two updates have the same `index`, the later one applies."; the clause 17 text "All the updates of one array within a styling rule are written in the same array of updates, in the order in which they apply. This mechanism can be combined with the partial update of objects".
- Open points and implementation:
  - Index not an element (resolve-05, `marker.elements[3]` on two elements): readings: error, append, pad with nulls, ignore. Implemented: `{"error"}` ("an element of the array property").
  - Update on `marker: null` (resolve-06): readings: error (no element 0), result `null` (there is no `/marker/elements`), or create the element. Implemented: `{"error"}`, because the update cannot be carried out. A member update into a `null` object (not tested) I treat as creating the object.
  - Same index twice (upd-03): readings: keep both updates in order; merge into one update with the last value. Implemented: both kept in order (the text says the later one applies when "two updates have the same index", so two can exist). Likewise `elements[1].size` followed by `elements[1].color` give two updates, not a merged one.
  - Value of a partial element update (upd-02, `elements[0].size: 8 px`): `{"index": 0, "value": {"alter": true, "size": {"px": 8}}}`. The text shows `alter` for objects and an update with a whole value, and says the two "can be combined", but no example has both. Without `alter`, the update would replace the Dot.
  - An update sets the marker to `{"alter": true, "elements": [...]}` in the JSON of the rule; the cases only look inside `.../marker/elements`, so only the array is returned.
  - A full `Dot { ... }` assigned to an element replaces the element (resolve-01, -02); a member update changes only that member.
  - The resolved value contains only what the rules set (no defaults such as the default Dot `size`/`color`, no `alter`/`index`). `/req/core/default-values` could be read as requiring the defaults in a "resolved symbolizer", but every Dot in the cases sets both members.

## 6. Indexing `(1, 2)[1]`

- Requirement: `/req/cscss/expressions` (case group-10). Words: the priority table lists "member access `.`, indexing `[ ]`" and nothing else defines it.
- Readings: zero-based (2), one-based (1), or invalid. There is no CQL2-JSON operator for it.
- Implemented: zero-based (2), because the only index convention in the text is "zero-based index" in `/req/json/array-element-update`. Out of range returns NULL (unspecified).

## 7. How a tuple is written as CartoSym-JSON

- Requirement: `/req/cscss/expressions`, `/req/vector/graphics`, `/req/vector/image` (cscss-tuple, cscss-image-size-tuple, css-03, css-05, css-07).
- Words: the schema allows `unitPoint` as an array of 2 or 3 items or an object with `x`, `y`, `z`; the examples write `"position": {"x": 10.0, "y": -4.0}`; `alignment` is written as an array in the examples.
- Readings: `{"x":10,"y":-4}` or `[10,-4]`.
- Implemented: object `{"x","y"}` for `position`, `hotSpot` and `size` (as in the examples), numbers kept as written (10 not 10.0), units as `{"mm": 6}`. Clause 16 says a tuple "replaces" the point; it does not say which JSON form a converter writes.
- Operand order of units in a tuple of `UnitPoint` ("50 pc 50 pc") is not tested.

## 8. A number without a unit in JSON

- Requirement: `/req/vector/fonts` ("in pixels when no unit is given, as for any uom-qualified property"), cscss-font-size, `/req/vector/dot` (case css-*).
- Readings: `12` or `{"px": 12}`.
- Implemented: `12` (the examples have `"size": 6`). The text does not say whether a converter adds `px`.

## 9. `size.x: 6 mm` in an Image instance

- Requirement: `/req/vector/image`, `/req/cscss/rules` (case cscss-image-size-x).
- Words: "if only one of them is set, the other follows the aspect ratio of the image"; the schema comment: "a point sets the width (x) and the height (y), either of which can be left out."
- Readings: `{"x": {"mm": 6}}`; `{"alter": true, "x": {"mm": 6}}`; a scalar `{"mm": 6}` (the NOTE says "`size.x` or `size.y` alone sets its size without changing its aspect ratio").
- Implemented: `{"x": {"mm": 6}}`. The member assignment is inside an instance literal (a new object), so there is nothing to alter.

## 10. `10 (-4)` (css-06)

- Requirement: `/req/cscss/expressions`. Words: "Each element of a tuple is an identifier, a variable ..., a hexadecimal color ..., or a number". A parenthesized `(-4)` is not on the list, and grammar rule `tupleElement` has no parenthesized expression.
- Readings: invalid; or tuple (10, -4) with the group as an element; or `10` followed by something that is not an operator.
- Implemented: `{"error"}` (syntax error), following the grammar.

## 11. Priority details

- `/req/cscss/expressions` table: "All the comparisons have the same priority" so `a = 1 = true` is `(a = 1) = true` (prio-13, implemented, gives true).
- `not` is below the comparisons and `between`: `not a = 1 and b = 2` is `(not (a = 1)) and (b = 2)` (prio-02). The table gives this directly; implemented.
- `-2 ^ 2` with the sign inside the constant: "-4" is stated; `- 2 ^ 2`, `-2 ^ 0.5` and `-(1 + 2) ^ 2` follow the same rule (implemented: -4, -1.414..., -9). For a chain such as `-2 ^ 2 ^ 2` the text doesn't say whether the minus applies to the whole chain; I negate the whole chain (not tested).
- `true ? 1 : 2 + 10`: the else branch is the whole `2 + 10` (the table puts `? :` lowest); the then branch is a full expression. Implemented as 1.
- `a between 1 and 1 + 2 and b = 1`: bounds are arithmetic only (table note), so the second `and` is the logical one (prio-09, true).
- A `+` sign: `+3` is 3, `2 + +3` is 5, `+x` and `+(1)` are invalid (stated); I raise an error for `+x`, not tested.

## 12. The `in` operator

- Requirement: `/req/core/relational`. Words: "evaluating an `in` operation expression whose array has no elements to false, including when the first operand is NULL", "whose array has an element that is NULL to NULL, unless the first operand is equal to another element".
- Open: `null in (1, 2)` (first operand NULL, non-empty list): NULL by SQL analogy, not stated; implemented NULL. `in` with a right operand that is not an array: not stated; implemented NULL. Equality of `1` and `1.0` inside the list: numeric equality.
- `null not in ()` is `not (null in ())` = `not false` = true (from "`notIn` ... as the negation of the corresponding `in`").

## 13. Logical operators with non-boolean operands, and comparisons across types

- Requirement: `/req/core/logical`, `/req/core/relational`. The text only gives rules for boolean and NULL operands. `1 and true`, `'a' < 1`, `'a' = 1`, `true < false` are not defined.
- Implemented: ordering comparisons of different types give NULL; `=` gives false and `<>` gives true for different types; booleans can be ordered false < true; `and`/`or`/`not` of non-booleans use Python truthiness for `not` only (`not` of a non-boolean gives its negation). None of this is tested.

## 14. Arithmetic types and results

- Requirement: `/req/arithmetic/div`, `int-div`, `mod`, `pow`.
- `7 / 2` is "real-valued quotient ... including when both operands are integers": 3.5 (stated). `8 / 2 / 2` gives `2.0`, a real; the JSON value is 2.0, not 2. A comparison that treats 2 and 2.0 as different would disagree; I keep the real type. The same for `sqrt(16)` (4.0) and `math-log10`.
- `intDiv` with real operands (`7.5 div 2`): "integer quotient ... truncated toward zero" gives 3 (implemented); `mod` with reals: "remainder ... has the sign of the first operand" implemented as C `fmod`. Not tested.
- `2 ^ 10` is the integer 1024 (integer base and non-negative integer exponent give an integer); `2 ^ -1` is 0.5. The text only says "the first operand raised to the power of the second". Integer overflow past 64 bits ("integer ... signed 64-bit") is not handled for `^`, `+`, `*` (Python integers do not overflow).
- `pow` NULL rule: "when its first operand is 0 and its second operand is negative, or when its first operand is negative and its second operand is not an integer". `(0 - 2) ^ 3` is -8 and `0 ^ 0` is 1 (not stated). Implemented as stated.
- `ceil`, `floor`, `round` return `integer` ("`ceil(x)` as the smallest integer ..."); `round(2.5)` is 3 and `round(-2.5)` is -3 ("rounding halfway cases away from zero").
- Domain rules stated for acos, asin, log, log10, sqrt, `div`, `mod`; none stated for `exp` overflow, `tan(pi/2)`, `cosh` overflow, `atan2(0, 0)` (I return NULL for overflow and Python's value for `atan2(0,0)`, which is 0).

## 15. NULL in operations other than the listed ones

- Requirement: `/req/core/operations` ("with a null operand as specified by CQL2").
- The CQL2 text is not in the folder. I used: arithmetic, comparisons, `like`, `between` with a NULL operand are NULL; `is null` is never NULL. `5 between null and 10` is NULL (implemented). `null = null` is NULL (as SQL; not stated). A missing property is NULL (`/req/core/expressions-field-identifiers` does not say what a property absent from the feature gives).
- `null-property-named-null` etc.: the identifier `"null"` in double quotes is a property named null; unquoted `null`, `true`, `false` are literals. The text (clause 16, enumeration values) says double quotes make an identifier explicit; case of `NULL` / `True` is not said (the lexer makes keywords like `and` case-insensitive but `true`, `false` and `null` are not lexer tokens). Implemented: case-insensitive.

## 16. Text relation and pattern details

- Requirement: `/req/text-relation/like`. Words: "A Renderer SHALL support a backslash (`\`) in the pattern making the character that follows it match only itself, so that the pattern `'50\%'` matches the text `50%` and the pattern `'\\'` matches a single backslash."
- Open: whether the CartoSym-CSS text literal `'50\%'` already processes the backslash when the literal is read (so the pattern would be `50%`, which matches `50%` too and also `50abc`), or leaves it for `like`. Clause 16 lexer treats `\'` as an escaped quote. Implemented: the literal keeps every backslash except in `\'` (and `''`), and `like` interprets it. For the JSON case, the JSON string value is `50\%` and gives true; an unescaped `%` in the text `50%` also matches either way, so the case cannot tell the readings apart. A trailing single backslash in a pattern is not defined (implemented: a literal backslash).
- `like` is case-sensitive (not stated). `_` matches one character (a Unicode code point, not a UTF-16 unit; not stated).
- `contains('abc', '')`: an empty string "occurs as a substring": true; not stated.
- `substitute(s, a, b)` with `a` empty: not stated; implemented as returning `s`. "occurrences of a replaced by b" reads as all occurrences, non-overlapping from the left (Python `replace`).
- `lowerCase` / `upperCase`: no locale rule or special cases (`ß`). Implemented as Python `lower()` / `upper()`.

## 17. `format`

- Requirement: `/req/text-manipulation/format`, `/req/functions/call-expressions` NOTE ("The arguments of `format` match when they match the conversion specifiers of its format string").
- Open: which conversion specifiers; whether `%d` accepts the real 3.0; whether fewer or more arguments than specifiers give NULL; `%s` with a number; `%c`; `%p`, `%n`. Implemented: `d i o u x X` need an integer, `e E f F g G` need any number, `s` a string, `c` a one-character string or integer, `%%` is a percent sign; anything else, or a count mismatch, gives NULL. Only `%d items` with 3 is tested.

## 18. Array relation functions

- Requirement: `/req/array-relations/*`. Open: duplicates (are `(1,1)` and `(1)` mutually contained? yes by "every element ... is also an element"), empty arrays (`a_contains(a, ())` true, `a_overlaps((), ())` false), NULL elements, nested arrays, and what an element is "equal" to (1 and 1.0: equal in my implementation). Implemented as the definitions read.

## 19. Variables

- Requirement: `/req/variables/definition`, `/req/variables/expression`, `/req/json/variables` (cases var-*).
- Open: the type of a variable override (a value or an expression? implemented: any JSON expression, evaluated), variables that refer to other variables (var-defined-by-expression: `double` refers to `base`, evaluated recursively, result 8), cycles (not handled), and an undefined variable (not stated; implemented as `{"error"}`).
- In CartoSym-CSS, `@x -4`, and `@x - 4` is a subtraction ("Above tuple, so that `@x - 4` is a subtraction" in the grammar comment) while `@x -4` is a tuple, consistent with item 1.

## 20. System identifiers and properties with dots

- Requirement: `/req/core/expressions-system-identifiers`, `/req/core/scale`. In text, `viz.sd` is an identifier followed by `.sd` ("member access"), so whether it is a System Identifier or the member `sd` of a property named `viz` cannot be told from the syntax. I decide by the first name (`viz`, `dataLayer`, `capabilities`, `feature`, `visualization`) or by the name being given in the case's `system`. In JSON `{"sysId": "viz.sd"}` is explicit. `visualization.scaleDenominator` in core-scale is not a name defined in clause 7 (`viz.sd` is); I treated the `system` values as given.

## 21. Randomness

- Requirement: `/req/math/random`, `/req/math/seeded-random`. `random() >= 0 AND random() < 1` and `seededRandom(7, 3) = seededRandom(7, 3)` are the only checks possible; the text says "The generator is not prescribed". I used a splitmix64 counter-based hash of (seed, n). `seededRandom` with real arguments (`seededRandom(1.5, 2)` or `7.0`): argument must be an `integer` so the call gives NULL; the text says an `integer` can replace a `number` but not the reverse (implemented NULL, not tested).

## 22. Style sheet grammar strictness

- Requirement: `/req/cscss/grammar`, `/req/cscss/rules`. Grammar: `(propertyAssignmentList SEMI)?` needs a `;` after the last assignment; assignments come before nested rules. Implemented as strict (a missing last `;` or an assignment after a nested rule is an error). Prose in clause 16 shows `[ <symbolizer property assignment> ]*` then nested rules, the same order. Not tested.
- Unit names after numbers (`6 mm`) are units; elsewhere identifiers (`m` as a property name): implemented. A unit directly attached to a number (`6mm`) lexes as number + unit.
- A `'text'` literal followed by another one separated by whitespace is joined ("`'a' 'b'` is the text `ab`") also inside an array `['a' 'b']`; elements in an array separated by only a space therefore cannot be told apart. Implemented as joined.
- Shorthand layer selectors in CartoSym-JSON: written `{"op": "=", "args": [{"sysId": "dataLayer.id"}, "Roads"]}` joined with `or`; not stated how a shorthand name is encoded. Used only for the full-document results of neq-selector* (which have no layer name), so unaffected.
- Cases without `at` (neq-selector, neq-selector-no-spaces, neq-selector-and): the whole document `{"stylingRules": [...]}` is returned; `a <> 1` is `{"op": "<>", "args": [{"property": "a"}, 1]}` and `and` of two such has two args (`/req/json/expressions` lists `<>` is not among the negated operators, so no `not` wrapper). Whether a document includes empty `metadata` is not stated; I omit it.

## 23. Colors and enumeration names in values

- Requirement: clause 16 "Enumeration values", "Colors". `color: blue` is written `"blue"` (as the examples show), not `{"r":0,"g":0,"b":255}`. A bare name that is not a web color or a known enumeration (left, right, center, top, middle, bottom) is an identifier expression `{"property": name}`; the text says an enumeration value "takes precedence" only "in a context where an enumeration is expected", which this parser cannot know for every property. Only colors appear in the cases.

## 24. Things the cases rely on but the text leaves unclear

- `Image { image: { uri: 'hut.png' } ... }` (cscss-image-size*): the Resource class has `url` and `path`, not `uri`. Nothing says an unknown member is an error; I did not treat it as one (the JSON schema `resource` has no `additionalProperties: false`). The requirement is silent on unknown members.
- Dot with `size` and `color` is given as members of the Dot (`{"type":"Dot","size":..,"color":..}`), not as `stroke.width`/`stroke.color` ("`size` and `color` ... are the same values as the `width` and `color` of its stroke"). In a resolved symbolizer, the two forms are equivalent by the text, but the result form is unspecified; I keep what the style set.
- `type` is added to instances with a class name (`Dot` gives `"type": "Dot"`); an instance without a class name, as in `marker: { elements: [...] }`, has no `type`.

## Files read outside this folder

none
