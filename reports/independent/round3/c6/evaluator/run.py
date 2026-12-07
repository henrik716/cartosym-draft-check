"""Evaluate cases.json and write results.json (and a cross-check log).

Usage: uv run --no-project python evaluator/run.py   (from the c6 folder)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from cql import EvalError, Env, ev, parse_text  # noqa: E402
import cscss  # noqa: E402


def expression_result(case):
    env = Env(properties=case.get("properties"), system=case.get("system"),
              definitions=case.get("definitions"), variables=case.get("variables"))
    text = case.get("cql2_text")
    node = None
    if "cql2_json" in case:
        node = case["cql2_json"]
    else:
        node = parse_text(text)
    try:
        return ev(node, env)
    except EvalError as e:
        return {"error": str(e)}


def crosscheck(case, log):
    """Compare my text parser with the given cql2_json, for the notes."""
    if "cql2_json" not in case or "cql2_text" not in case:
        return
    try:
        mine = parse_text(case["cql2_text"])
    except EvalError as e:
        log.append(f"{case['id']}: text parse error: {e}; json={json.dumps(case['cql2_json'])}")
        return
    if mine != case["cql2_json"]:
        log.append(f"{case['id']}: text -> {json.dumps(mine)}  |  given json {json.dumps(case['cql2_json'])}")


def style_result(case):
    try:
        rules = cscss.parse_sheet(case["style"])
        doc = cscss.style_json(rules)
    except (cscss.CssError, EvalError) as e:
        return {"error": str(e)}
    if "at" in case:
        return cscss.pointer(doc, case["at"])
    return doc


def resolved_result(case):
    try:
        rules = cscss.parse_sheet(case["style"])
        sym = cscss.resolve_symbolizer(rules, case["layer"], case.get("properties", {}))
    except (cscss.CssError, EvalError) as e:
        return {"error": str(e)}
    return cscss.pointer(sym, case["at"])


def main():
    cases = json.load(open(os.path.join(ROOT, "cases.json"), encoding="utf8"))
    results = {}
    cross = []
    for c in cases:
        kind = c["kind"]
        try:
            if kind == "expression":
                crosscheck(c, cross)
                r = expression_result(c)
            elif kind == "style":
                r = style_result(c)
            elif kind == "resolved":
                r = resolved_result(c)
            else:
                r = {"error": f"unknown kind {kind}"}
        except Exception as e:  # keep going; record as an internal problem
            r = {"error": f"internal: {type(e).__name__}: {e}"}
        results[c["id"]] = r
    with open(os.path.join(ROOT, "results.json"), "w", encoding="utf8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    with open(os.path.join(HERE, "crosscheck.txt"), "w", encoding="utf8") as f:
        f.write("\n".join(cross) + "\n")
    print(len(results), "results;", len(cross), "text/json differences")


if __name__ == "__main__":
    main()
