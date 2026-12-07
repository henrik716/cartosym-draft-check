"""Build the round 3 C cases (expressions) from draft-check's cases/*.yaml, without expected values or notes,
plus probes for text no reader has seen: operator priority (#225), grouping in parentheses (#300),
signs (#259, #300), and updates of array elements (#285) with nested rules (#200).

uv run --no-project --with pyyaml python build_round_c.py <draft-check> <scratchpad>
"""
import glob
import json
import sys
from pathlib import Path

import yaml

dc, S = Path(sys.argv[1]), Path(sys.argv[2])
out = S / "round-c" / "sealed"
out.mkdir(parents=True, exist_ok=True)
cases, private = [], {}
for f in sorted(glob.glob(str(dc / "cases" / "*.yaml"))):
    for c in yaml.safe_load(open(f, encoding="utf-8")):
        case = {"id": c["id"], "requirement": c["requirement"]}
        if c["kind"] == "expression":
            case["kind"] = "expression"
            case["cql2_text"] = c["input"]
            if "json" in c:
                case["cql2_json"] = c["json"]
            for k in ("properties", "system", "definitions", "variables"):
                if k in c:
                    case[k] = c[k]
        else:
            case["kind"] = "style"
            case["style"] = c["input"]
            if "csjson" in c:
                case["at"] = c["csjson"]["at"]
        cases.append(case)
        private[c["id"]] = {"file": Path(f).name, "expect": c["expect"], "draft_only": c.get("draft_only", False)}


def probe(pid, req, text, props=None):
    case = {"id": pid, "requirement": req, "kind": "expression", "cql2_text": text}
    if props:
        case["properties"] = props
    cases.append(case)
    private[pid] = {"file": "probe", "expect": None}


# Unary minus and signs: round 2's probes again (the text changed since: #199, #259, #300), and more.
for pid, req, text, props in [
    ("minus-01", "/req/arithmetic/pow", "-2 ^ 2", None),
    ("minus-02", "/req/arithmetic/pow", "- 2 ^ 2", None),
    ("minus-03", "/req/arithmetic/pow", "-a ^ 2", {"a": 3}),
    ("minus-04", "/req/arithmetic/pow", "2 ^ -1", None),
    ("minus-05", "/req/arithmetic/pow", "-(2 ^ 2)", None),
    ("minus-06", "/req/arithmetic/sub", "3 - -2", None),
    ("minus-07", "/req/arithmetic/mul", "-a * 2", {"a": 3}),
    ("minus-08", "/req/arithmetic/mul", "2 * -a", {"a": 3}),
    ("minus-09", "/req/arithmetic/pow", "-2 ^ 0.5", None),
    ("minus-10", "/req/arithmetic/sub", "10 -4", None),
    ("minus-11", "/req/arithmetic/sub", "- 1", None),
    ("minus-12", "/req/arithmetic/add", "+3", None),
    ("minus-13", "/req/arithmetic/add", "2 + +3", None),
    ("minus-14", "/req/arithmetic/sub", "a -4", {"a": 10}),
    ("minus-15", "/req/arithmetic/pow", "-(1 + 2) ^ 2", None),
]:
    probe(pid, req, text, props)

# Operator priority (#225).
for pid, req, text, props in [
    ("prio-01", "/req/core/logical", "a is not null and b = 1", {"a": 1, "b": 1}),
    ("prio-02", "/req/core/logical", "not a = 1 and b = 2", {"a": 1, "b": 2}),
    ("prio-03", "/req/core/logical", "a = 1 or b = 2 and c = 3", {"a": 1, "b": 0, "c": 0}),
    ("prio-04", "/req/arithmetic/pow", "1 + 2 * 3 ^ 2", None),
    ("prio-05", "/req/arithmetic/pow", "2 ^ 3 ^ 2", None),
    ("prio-06", "/req/arithmetic/div", "8 / 2 / 2", None),
    ("prio-07", "/req/arithmetic/sub", "7 - 3 - 2", None),
    ("prio-08", "/req/arithmetic/mod", "2 * 3 % 4", None),
    ("prio-09", "/req/core/relational", "a between 1 and 1 + 2 and b = 1", {"a": 3, "b": 1}),
    ("prio-10", "/req/conditional/condition", "false ? 1 : false ? 2 : 3", None),
    ("prio-11", "/req/conditional/condition", "true ? 1 : 2 + 10", None),
    ("prio-12", "/req/core/logical", "not a is null", {"a": 1}),
    ("prio-13", "/req/core/relational", "a = 1 = true", {"a": 1}),
    ("prio-14", "/req/core/logical", "a + 1 > 2 * b or c", {"a": 1, "b": 1, "c": False}),
]:
    probe(pid, req, text, props)

# Grouping and arrays in parentheses (#277, #300).
for pid, req, text, props in [
    ("group-01", "/req/cscss/expressions", "(1 + 2) * 3", None),
    ("group-02", "/req/cscss/expressions", "(1 + 2)", None),
    ("group-03", "/req/cscss/expressions", "(1, 2)", None),
    ("group-04", "/req/cscss/expressions", "()", None),
    ("group-05", "/req/cscss/expressions", "[3]", None),
    ("group-06", "/req/cscss/expressions", "((2))", None),
    ("group-07", "/req/core/relational", "a in (1 + 2)", {"a": 3}),
    ("group-08", "/req/core/relational", "a in (1, 2)", {"a": 2}),
    ("group-09", "/req/core/logical", "(a = 1) and (b = 2)", {"a": 1, "b": 2}),
    ("group-10", "/req/cscss/expressions", "(1, 2)[1]", None),
]:
    probe(pid, req, text, props)

pos = "/stylingRules/0/symbolizer/marker/elements/0/position"
size = "/stylingRules/0/symbolizer/marker/elements/0/size"
elements = "/stylingRules/0/symbolizer/marker/elements"


def style_probe(pid, req, style, at):
    cases.append({"id": pid, "requirement": req, "kind": "style", "style": style, "at": at})
    private[pid] = {"file": "probe", "expect": None}


# A minus between numbers in CartoSym-CSS values: round 2's probes again, and more.
for pid, value, at in [("css-01", "position: 10 - 4", pos), ("css-02", "position: 10-4", pos),
                       ("css-03", "position: 10 -4", pos), ("css-04", "size: 10 -4", size),
                       ("css-05", "position: -10 -4", pos), ("css-06", "position: 10 (-4)", pos),
                       ("css-07", "position: - 10 4", pos), ("css-08", "size: (4 + 2) * 2", size)]:
    body = value if value.startswith("size") else value + ", size: 6"
    style_probe(pid, "/req/cscss/expressions", f"Huts {{ marker: {{ elements: [ Dot {{ {body} }} ] }}; }}\n", at)

# Updates of array elements written in CartoSym-CSS (#285).
for pid, body in [
    ("upd-01", "marker.elements[1]: Dot { size: 4 px, color: blue };"),
    ("upd-02", "marker.elements[0].size: 8 px; marker.elements[2]: Dot { size: 3 px, color: white };"),
    ("upd-03", "marker.elements[1].size: 4 px; marker.elements[1].size: 6 px;"),
]:
    style_probe(pid, "/req/json/array-element-update", f"Huts {{ {body} }}\n", elements)

# Resolved symbolizers: which marker elements a feature gets after all its rules apply (#285, #200).
BASE = "Huts { marker: { elements: [ Dot { size: 6 px, color: red }, Dot { size: 3 px, color: white } ] }; }\n"
for pid, req, style, props in [
    ("resolve-01", "/req/json/array-element-update",
     BASE + "Huts[kind = 'cabin'] { marker.elements[1]: Dot { size: 3 px, color: blue }; }\n", {"kind": "cabin"}),
    ("resolve-02", "/req/json/array-element-update",
     BASE + "Huts[kind = 'cabin'] { marker.elements[1]: Dot { size: 3 px, color: blue }; }\n"
            "Huts[staffed] { marker.elements[1].color: green; }\n", {"kind": "cabin", "staffed": True}),
    ("resolve-03", "/req/json/array-element-update",
     BASE + "Huts { marker.elements[1].color: green; marker.elements[1].color: blue; }\n", {"kind": "cabin"}),
    ("resolve-04", "/req/core/nested",
     "Huts\n{\n   marker: { elements: [ Dot { size: 6 px, color: red } ] };\n"
     "   { marker.elements[0].color: blue; }\n   { marker.elements[0].color: green; }\n}\n", {"kind": "cabin"}),
    ("resolve-05", "/req/json/array-element-update",
     BASE + "Huts { marker.elements[3]: Dot { size: 3 px, color: blue }; }\n", {"kind": "cabin"}),
    ("resolve-06", "/req/json/array-element-update",
     "Huts { marker: null; }\nHuts[kind = 'cabin'] { marker.elements[0].size: 4 px; }\n", {"kind": "cabin"}),
    ("resolve-07", "/req/core/nested",
     "Huts\n{\n   marker: { elements: [ Dot { size: 6 px, color: red } ] };\n"
     "   [kind = 'cabin'] { marker.elements[0].color: blue; }\n}\nHuts { marker.elements[0].size: 9 px; }\n",
     {"kind": "cabin"}),
    ("resolve-08", "/req/core/nested",
     "Huts\n{\n   marker: { elements: [ Dot { size: 6 px, color: red } ] };\n"
     "   [kind = 'cabin'] { marker.elements[0].color: blue; }\n}\nHuts { marker.elements[0].size: 9 px; }\n",
     {"kind": "hut"}),
]:
    cases.append({"id": pid, "requirement": req, "kind": "resolved", "style": style, "layer": "Huts",
                  "properties": props, "at": "/marker/elements"})
    private[pid] = {"file": "probe", "expect": None}

(out / "cases.json").write_text(json.dumps(cases, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
(S / "private").mkdir(exist_ok=True)
(S / "private" / "round-c-expected.json").write_text(json.dumps(private, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(cases), "cases")
