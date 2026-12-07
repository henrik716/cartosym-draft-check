"""Build the round 3 check: a few cases on the text changed after round 3 (the #300 follow-up on `a -4`,
`index` = length in /req/json/array-element-update, `viz.*` in Annex B). The intended results are written
to <scratchpad>/private/check-intended.json, outside the run folders, before any run starts.

python build_check.py <scratchpad>
"""
import json
import sys
from pathlib import Path

S = Path(sys.argv[1])
out = S / "check" / "sealed"
out.mkdir(parents=True, exist_ok=True)
cases, intended = [], {}
POS = "/stylingRules/0/symbolizer/marker/elements/0/position"
SIZE = "/stylingRules/0/symbolizer/marker/elements/0/size"


def add(case, want, why):
    cases.append(case)
    intended[case["id"]] = {"intended": want, "why": why}


def expr(cid, req, text, want, why, props=None, system=None):
    c = {"id": cid, "requirement": req, "kind": "expression", "cql2_text": text}
    if props:
        c["properties"] = props
    if system:
        c["system"] = system
    add(c, want, why)


def style(cid, req, text, at, want, why):
    add({"id": cid, "requirement": req, "kind": "style", "style": text, "at": at}, want, why)


def resolved(cid, req, text, props, want, why, system=None):
    c = {"id": cid, "requirement": req, "kind": "resolved", "style": text, "layer": "Huts",
         "properties": props, "at": "/marker/elements"}
    if system:
        c["system"] = system
    add(c, want, why)


# `-` after whitespace before a number: a tuple element only where a tuple is expected (#300 follow-up).
expr("check-01", "/req/cscss/expressions", "10 -4", 6, "no tuple expected: subtraction")
expr("check-02", "/req/cscss/expressions", "a -4", 6, "no tuple expected: subtraction", {"a": 10})
expr("check-03", "/req/cscss/expressions", "a -4 > 0", True, "comparison operand: subtraction", {"a": 10})
expr("check-04", "/req/cscss/expressions", "max(a -4, 0)", 6, "function argument: subtraction", {"a": 10})
style("check-05", "/req/cscss/expressions", "Huts[a -4 > 0] { opacity: 0.5; }\n",
      "/stylingRules/0/selector", "and(dataLayer.id = Huts, (a - 4) > 0)", "selector: subtraction")
style("check-06", "/req/cscss/expressions", "Huts { marker: { elements: [ Dot { position: 10 -4, size: 6 } ] }; }\n",
      POS, "point (10, -4)", "position takes a UnitPoint: tuple")
style("check-07", "/req/cscss/expressions", "Huts { marker: { elements: [ Dot { position: x -4, size: 6 } ] }; }\n",
      POS, "point (x, -4), x a property", "position takes a UnitPoint: tuple")
style("check-08", "/req/cscss/expressions", "Huts { marker: { elements: [ Dot { size: 10 -4 } ] }; }\n",
      SIZE, "10 - 4 (6)", "size is a number: subtraction")
style("check-09", "/req/cscss/expressions", "Elevation { singleChannel: elevation; colorMap: [ -10 #000000, 0 #ffffff ]; }\n",
      "/stylingRules/0/symbolizer/colorMap", "two ValueColors: (-10, black), (0, white)", "ValueColor: tuple")
style("check-10", "/req/cscss/expressions", "Elevation { singleChannel: elevation; colorMap: [ 0 #000000, 100 -4 ]; }\n",
      "/stylingRules/0/symbolizer/colorMap", "open: (100, -4) is not a ValueColor", "not settled by the text; probe")

# Array updates that add an element (index = length).
BASE = "Huts { marker: { elements: [ Dot { size: 6 px, color: red }, Dot { size: 3 px, color: white } ] }; }\n"
resolved("check-11", "/req/json/array-element-update",
         BASE + "Huts { marker.elements[2]: Dot { size: 3 px, color: blue }; }\n", {"kind": "cabin"},
         "red 6, white 3, blue 3", "index 2 = length: appends")
resolved("check-12", "/req/json/array-element-update",
         BASE + "Huts { marker.elements[2]: Dot { size: 3 px, color: blue }; marker.elements[3]: Dot { size: 2 px, color: green }; }\n",
         {"kind": "cabin"}, "red 6, white 3, blue 3, green 2", "length when each update applies: two appends")
resolved("check-13", "/req/json/array-element-update",
         BASE + "Huts { marker.elements[2]: Dot { size: 3 px, color: blue }; marker.elements[2].color: green; }\n",
         {"kind": "cabin"}, "red 6, white 3, green 3", "append, then update of the new element")
resolved("check-14", "/req/json/array-element-update",
         BASE + "Huts[kind = 'cabin'] { marker.elements[2]: Dot { size: 3 px, color: blue }; }\n"
                "Huts[staffed] { marker.elements[2].color: green; }\n",
         {"kind": "cabin", "staffed": True}, "red 6, white 3, green 3", "append in one rule, update in a later rule")
resolved("check-15", "/req/json/array-element-update",
         "Huts\n{\n   marker: { elements: [ Dot { size: 14 px, color: white }, Dot { size: 10 px, color: #b8322a } ] };\n"
         "   [viz.sd < 5000] { marker.elements[2]: Text { text: name, position: 12 0 }; }\n}\n",
         {"name": "Hut"}, "white 14, red 10, Text 'Hut' at 12 0", "example 4 at 1:4000: appends",
         system={"viz.sd": 4000})
resolved("check-16", "/req/json/array-element-update",
         "Huts\n{\n   marker: { elements: [ Dot { size: 14 px, color: white }, Dot { size: 10 px, color: #b8322a } ] };\n"
         "   [viz.sd < 5000] { marker.elements[2]: Text { text: name, position: 12 0 }; }\n}\n",
         {"name": "Hut"}, "white 14, red 10", "example 4 at 1:20000: the nested rule is not selected",
         system={"viz.sd": 20000})
resolved("check-17", "/req/json/array-element-update",
         BASE + "Huts { marker.elements[3]: Dot { size: 3 px, color: blue }; }\n", {"kind": "cabin"},
         "open: index past the length", "not settled by the text; probe")
resolved("check-18", "/req/json/array-element-update",
         "Huts { marker: null; }\nHuts { marker.elements[0].size: 4 px; }\n", {"kind": "cabin"},
         "open: update on marker null", "not settled by the text; probe")

# System identifiers (Annex B now writes viz.*).
expr("check-19", "/req/core/scale", "viz.sd", 25000, "viz.sd is the scale denominator", system={"viz.sd": 25000})
expr("check-20", "/req/core/scale", "visualization.scaleDenominator", "error or NULL: not defined",
     "no longer named anywhere in the text", system={"viz.sd": 25000})

(out / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
(S / "private").mkdir(exist_ok=True)
(S / "private" / "check-intended.json").write_text(json.dumps(intended, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(cases), "cases")
