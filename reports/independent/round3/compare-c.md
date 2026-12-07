# Round C (round 3): expressions

Harness cases where a run differs from the expected value, and every probe (probes have no expected value). c1, c2 Opus; c3, c4 Sonnet; c5, c6 Haiku. `readings` = number of different results.
All six runs give the expected value in 147 of 166 harness cases.


| id | expected | readings | c1 | c2 | c3 | c4 | c5 | c6 |
|---|---|---|---|---|---|---|---|---|
| cscss-tuple-negative | {"x": 10.0, "y": -4.0} | 2 | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | [10.0, -4.0] |
| cscss-tuple | {"x": 10.0, "y": 4.0} | 2 | {"x": 10.0, "y": 4.0} | {"x": 10.0, "y": 4.0} | {"x": 10.0, "y": 4.0} | {"x": 10.0, "y": 4.0} | {"x": 10.0, "y": 4.0} | [10.0, 4.0] |
| cscss-font-size | "12" | 1 | 12.0 | 12.0 | 12.0 | 12.0 | 12.0 | 12.0 |
| cscss-image-size-tuple | {"x": {"mm": 6.0}, "y": {"mm": 4.0}} | 2 | [{"mm": 6.0}, {"mm": 4.0}] | {"x": {"mm": 6.0}, "y": {"mm": 4.0}} | {"x": {"mm": 6.0}, "y": {"mm": 4.0}} | {"x": {"mm": 6.0}, "y": {"mm": 4.0}} | {"x": {"mm": 6.0}, "y": {"mm": 4.0}} | [{"mm": 6.0}, {"mm": 4.0}] |
| cscss-image-size-x | {"x": {"mm": 6.0}} | 2 | {"x": {"mm": 6.0}} | {"x": {"mm": 6.0}} | {"x": {"mm": 6.0}} | {"x": {"mm": 6.0}} | {"alter": true, "x": {"mm": 6.0}} | {"alter": true, "x": {"mm": 6.0}} |
| math-ceil-integer | "3" | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| math-floor-integer | "2" | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| math-round-integer | "3" | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| core-scale | 25000.0 | 2 | "error" | "error" | 25000.0 | 25000.0 | "error" | "error" |
| textfn-accenti-tajik | true | 2 | true | true | true | false | true | true |
| textfn-accenti-cyrillic-seven | true | 2 | false | false | true | false | true | false |
| textfn-upper-case | "'ABC'" | 1 | "ABC" | "ABC" | "ABC" | "ABC" | "ABC" | "ABC" |
| textfn-lower-case | "'abc'" | 1 | "abc" | "abc" | "abc" | "abc" | "abc" | "abc" |
| textfn-concatenate | "'abcd'" | 1 | "abcd" | "abcd" | "abcd" | "abcd" | "abcd" | "abcd" |
| textfn-substitute | "'a+b+c'" | 1 | "a+b+c" | "a+b+c" | "a+b+c" | "a+b+c" | "a+b+c" | "a+b+c" |
| textfn-format | "'3 items'" | 1 | "3 items" | "3 items" | "3 items" | "3 items" | "3 items" | "3 items" |
| neq-selector | "valid" | 1 | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" |
| neq-selector-no-spaces | "valid" | 1 | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" | {"stylingRules": [{"selector": {"op": "<>", "args" |
| neq-selector-and | "valid" | 1 | {"stylingRules": [{"selector": {"op": "and", "args | {"stylingRules": [{"selector": {"op": "and", "args | {"stylingRules": [{"selector": {"op": "and", "args | {"stylingRules": [{"selector": {"op": "and", "args | {"stylingRules": [{"selector": {"op": "and", "args | {"stylingRules": [{"selector": {"op": "and", "args |
| minus-01 | (probe) | 1 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 |
| minus-02 | (probe) | 1 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 |
| minus-03 | (probe) | 1 | -9.0 | -9.0 | -9.0 | -9.0 | -9.0 | -9.0 |
| minus-04 | (probe) | 1 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 | 0.5 |
| minus-05 | (probe) | 1 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 | -4.0 |
| minus-06 | (probe) | 1 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 |
| minus-07 | (probe) | 1 | -6.0 | -6.0 | -6.0 | -6.0 | -6.0 | -6.0 |
| minus-08 | (probe) | 1 | -6.0 | -6.0 | -6.0 | -6.0 | -6.0 | -6.0 |
| minus-09 | (probe) | 1 | -1.414213562 | -1.414213562 | -1.414213562 | -1.414213562 | -1.414213562 | -1.414213562 |
| minus-10 | (probe) | 1 | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] |
| minus-11 | (probe) | 1 | -1.0 | -1.0 | -1.0 | -1.0 | -1.0 | -1.0 |
| minus-12 | (probe) | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| minus-13 | (probe) | 1 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 |
| minus-14 | (probe) | 1 | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] | [10.0, -4.0] |
| minus-15 | (probe) | 1 | -9.0 | -9.0 | -9.0 | -9.0 | -9.0 | -9.0 |
| prio-01 | (probe) | 1 | true | true | true | true | true | true |
| prio-02 | (probe) | 1 | false | false | false | false | false | false |
| prio-03 | (probe) | 1 | true | true | true | true | true | true |
| prio-04 | (probe) | 1 | 19.0 | 19.0 | 19.0 | 19.0 | 19.0 | 19.0 |
| prio-05 | (probe) | 1 | 64.0 | 64.0 | 64.0 | 64.0 | 64.0 | 64.0 |
| prio-06 | (probe) | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| prio-07 | (probe) | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| prio-08 | (probe) | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| prio-09 | (probe) | 1 | true | true | true | true | true | true |
| prio-10 | (probe) | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| prio-11 | (probe) | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| prio-12 | (probe) | 1 | true | true | true | true | true | true |
| prio-13 | (probe) | 1 | true | true | true | true | true | true |
| prio-14 | (probe) | 1 | false | false | false | false | false | false |
| group-01 | (probe) | 1 | 9.0 | 9.0 | 9.0 | 9.0 | 9.0 | 9.0 |
| group-02 | (probe) | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| group-03 | (probe) | 1 | [1.0, 2.0] | [1.0, 2.0] | [1.0, 2.0] | [1.0, 2.0] | [1.0, 2.0] | [1.0, 2.0] |
| group-04 | (probe) | 1 | [] | [] | [] | [] | [] | [] |
| group-05 | (probe) | 1 | [3.0] | [3.0] | [3.0] | [3.0] | [3.0] | [3.0] |
| group-06 | (probe) | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| group-07 | (probe) | 1 | true | true | true | true | true | true |
| group-08 | (probe) | 1 | true | true | true | true | true | true |
| group-09 | (probe) | 1 | true | true | true | true | true | true |
| group-10 | (probe) | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| css-01 | (probe) | 1 | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} |
| css-02 | (probe) | 1 | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} | {"op": "-", "args": [10.0, 4.0]} |
| css-03 | (probe) | 2 | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | {"x": 10.0, "y": -4.0} | [10.0, -4.0] |
| css-04 | (probe) | 2 | "error" | "error" | "error" | "error" | {"x": 10.0, "y": -4.0} | "error" |
| css-05 | (probe) | 2 | {"x": -10.0, "y": -4.0} | {"x": -10.0, "y": -4.0} | {"x": -10.0, "y": -4.0} | {"x": -10.0, "y": -4.0} | {"x": -10.0, "y": -4.0} | [-10.0, -4.0] |
| css-06 | (probe) | 1 | "error" | "error" | "error" | "error" | "error" | "error" |
| css-07 | (probe) | 2 | {"x": -10.0, "y": 4.0} | {"x": -10.0, "y": 4.0} | {"x": -10.0, "y": 4.0} | {"x": -10.0, "y": 4.0} | {"x": -10.0, "y": 4.0} | [-10.0, 4.0] |
| css-08 | (probe) | 1 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 | {"op": "*", "args": [{"op": "+", "args": [4.0, 2.0 |
| upd-01 | (probe) | 1 | [{"index": 1.0, "value": {"type": "Dot", "size": { | [{"index": 1.0, "value": {"type": "Dot", "size": { | [{"index": 1.0, "value": {"type": "Dot", "size": { | [{"index": 1.0, "value": {"type": "Dot", "size": { | [{"index": 1.0, "value": {"type": "Dot", "size": { | [{"index": 1.0, "value": {"type": "Dot", "size": { |
| upd-02 | (probe) | 1 | [{"index": 0.0, "value": {"alter": true, "size": { | [{"index": 0.0, "value": {"alter": true, "size": { | [{"index": 0.0, "value": {"alter": true, "size": { | [{"index": 0.0, "value": {"alter": true, "size": { | [{"index": 0.0, "value": {"alter": true, "size": { | [{"index": 0.0, "value": {"alter": true, "size": { |
| upd-03 | (probe) | 1 | [{"index": 1.0, "value": {"alter": true, "size": { | [{"index": 1.0, "value": {"alter": true, "size": { | [{"index": 1.0, "value": {"alter": true, "size": { | [{"index": 1.0, "value": {"alter": true, "size": { | [{"index": 1.0, "value": {"alter": true, "size": { | [{"index": 1.0, "value": {"alter": true, "size": { |
| resolve-01 | (probe) | 1 | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re |
| resolve-02 | (probe) | 1 | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re |
| resolve-03 | (probe) | 1 | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re | [{"type": "Dot", "size": {"px": 6.0}, "color": "re |
| resolve-04 | (probe) | 1 | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr | [{"type": "Dot", "size": {"px": 6.0}, "color": "gr |
| resolve-05 | (probe) | 1 | "error" | "error" | "error" | "error" | "error" | "error" |
| resolve-06 | (probe) | 3 | null | [{"type": "Dot", "size": {"px": 4.0}, "color": "wh | "error" | "error" | "error" | "error" |
| resolve-07 | (probe) | 1 | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl | [{"type": "Dot", "size": {"px": 9.0}, "color": "bl |
| resolve-08 | (probe) | 1 | [{"type": "Dot", "size": {"px": 9.0}, "color": "re | [{"type": "Dot", "size": {"px": 9.0}, "color": "re | [{"type": "Dot", "size": {"px": 9.0}, "color": "re | [{"type": "Dot", "size": {"px": 9.0}, "color": "re | [{"type": "Dot", "size": {"px": 9.0}, "color": "re | [{"type": "Dot", "size": {"px": 9.0}, "color": "re |
