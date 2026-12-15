# Integer overflow in libCartoSym (cartographic-symbology #229)

cs-canif built from ecere/libCartoSym main @ f9b636b and ecere/eC main @ bb2f036, on Ubuntu

Output of `cs-canif eval`, compared as exact values.

## Listed on #229

| Expression | Expected | Type | Output | Same value |
|---|---|---|---|---|
| `9223372036854775806 + 1` | 9223372036854775807 | integer | `9223372036854775807` | yes |
| `9223372036854775807 + 1` | 9223372036854775808 | number | `-9223372036854775808` | NO |
| `4611686018427387904 * 2` | 9223372036854775808 | number | `-9223372036854775808` | NO |
| `-4611686018427387904 * 3` | -13835058055282163712 | number | `4611686018427387904` | NO |
| `round(1e19)` | 10000000000000000000 | number | `-9223372036854775808` | NO |

## The sign alone

| Expression | Expected | Type | Output | Same value |
|---|---|---|---|---|
| `9223372036854775807 + 1 > 0` | true | boolean | `false` | NO |
| `4611686018427387904 * 2 > 0` | true | boolean | `false` | NO |
| `-4611686018427387904 * 3 < 0` | true | boolean | `false` | NO |
| `round(1e19) > 0` | true | boolean | `false` | NO |

## Related

| Expression | Expected | Type | Output | Same value |
|---|---|---|---|---|
| `-9223372036854775807 - 2049` | -9223372036854777856 | number | `9223372036854773760` | NO |
| `-(-9223372036854775807 - 1)` | 9223372036854775808 | number | `-9223372036854775808` | NO |
| `ceil(1e19)` | 10000000000000000000 | number | `-9223372036854775808` | NO |
| `floor(-1e19)` | -10000000000000000000 | number | `-9223372036854775808` | NO |
| `round(9223372036854775807)` | 9223372036854775807 | integer | `-9223372036854775808` | NO |
| `round(9007199254740993)` | 9007199254740993 | integer | `9007199254740992` | NO |

## Controls

| Expression | Expected | Type | Output | Same value |
|---|---|---|---|---|
| `9223372036854775807` | 9223372036854775807 | integer | `9223372036854775807` | yes |
| `9223372036854775808` | 9223372036854775808 | number | `9223372036854775807` | NO |
| `1e19` | 10000000000000000000 | number | `1.000000e+19` | yes |
| `3000000000 * 3` | 9000000000 | integer | `9000000000` | yes |
| `9223372036854775807.0 + 1` | 9223372036854775808 | number | `9223372036854775808.0` | yes |
| `4611686018427387904.0 * 2` | 9223372036854775808 | number | `9223372036854775808.0` | yes |
