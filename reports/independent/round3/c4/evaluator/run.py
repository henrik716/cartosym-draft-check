import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.dirname(HERE)

import cq
import style


def load():
    with open(os.path.join(ROOT, "cases.json"), encoding="utf8") as f:
        return json.load(f)


def make_ctx(c):
    return cq.Ctx(c.get("properties"), c.get("system"), c.get("definitions"), c.get("variables"))


def run_expr(c, use_json):
    try:
        if use_json:
            ast = c["cql2_json"]
        else:
            ast = cq.parse_expression_text(c["cql2_text"])
        return cq.evaluate(ast, make_ctx(c))
    except (cq.ParseError, cq.EvalError) as e:
        return {"error": str(e)}


def run_case(c):
    k = c["kind"]
    if k == "expression":
        return run_expr(c, "cql2_json" in c)
    if k == "style":
        try:
            doc = style.parse_style(c["style"])
        except style.StyleError as e:
            return {"error": str(e)}
        return style.pointer_get(doc, c.get("at", ""))
    if k == "resolved":
        try:
            doc = style.parse_style(c["style"])
            return style.resolve(doc, c["layer"], c.get("properties", {}), c["at"])
        except (style.StyleError, cq.EvalError) as e:
            return {"error": str(e)}
    raise ValueError(k)


def main():
    cases = load()
    results = {}
    diffs = []
    for c in cases:
        r = run_case(c)
        results[c["id"]] = r
        if c["kind"] == "expression" and "cql2_json" in c:
            t = run_expr(c, False)
            if t != r or type(t) != type(r):
                diffs.append((c["id"], c["cql2_text"], r, t))
    with open(os.path.join(ROOT, "results.json"), "w", encoding="utf8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print(len(results), "results")
    for d in diffs:
        print("JSON vs TEXT differ:", d)


if __name__ == "__main__":
    main()
