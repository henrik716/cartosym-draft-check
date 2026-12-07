import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cs

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run_case(c):
    kind = c["kind"]
    if kind == "expression":
        ctx = cs.Ctx(c.get("properties"), c.get("system"), c.get("variables"), c.get("definitions"))
        node = c["cql2_json"] if "cql2_json" in c else cs.parse_expr_text(c["cql2_text"])
        return cs.ev(node, ctx)
    if kind == "style":
        doc = cs.parse_style(c["style"])
        return cs.pointer(doc, c["at"])
    if kind == "resolved":
        doc = cs.parse_style(c["style"])
        sym = cs.resolve(doc, c["layer"], c.get("properties", {}), c.get("system"), c.get("variables"))
        return cs.pointer(sym, c["at"])
    raise cs.CsError("unknown kind")


def main():
    cases = json.load(open(os.path.join(ROOT, "cases.json"), encoding="utf-8"))
    out = {}
    for c in cases:
        try:
            out[c["id"]] = run_case(c)
        except cs.CsError as e:
            out[c["id"]] = {"error": str(e)}
        except Exception as e:  # noqa
            out[c["id"]] = {"error": f"internal: {type(e).__name__}: {e}"}
        print(c["id"], json.dumps(out[c["id"]]))
    with open(os.path.join(ROOT, "results.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)


main()
