import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.stdout.reconfigure(encoding="utf-8")

from csparse import parse_expression, CssError
from cqleval import conv, ev, Ctx, EvalError
from styles import style_json, pointer, resolve

ROOT = os.path.join(HERE, "..")
cases = json.load(open(os.path.join(ROOT, "cases.json"), encoding="utf-8"))


def run_expression(c, diag):
    ctx = Ctx(c.get("properties"), c.get("system"), c.get("definitions"), c.get("variables"))
    names = set((c.get("system") or {}).keys())
    text_json = None
    text_err = None
    try:
        text_json = conv(parse_expression(c["cql2_text"]), style=False, system_names=names)
    except (CssError, EvalError) as ex:
        text_err = str(ex)
    if "cql2_json" in c:
        try:
            result = ev(c["cql2_json"], ctx)
        except EvalError as ex:
            result = {"error": str(ex)}
        # diagnostic: the text form should give the same value
        if text_json is not None:
            try:
                tv = ev(text_json, ctx)
            except EvalError as ex:
                tv = {"error": str(ex)}
            if tv != result and not (isinstance(tv, float) and isinstance(result, (int, float)) and abs(tv - result) < 1e-12):
                diag.append((c["id"], "text form gives %r, json form gives %r" % (tv, result), c["cql2_text"], text_json))
        else:
            diag.append((c["id"], "text did not parse: " + str(text_err), c["cql2_text"], None))
        return result
    if text_json is None:
        return {"error": text_err}
    try:
        return ev(text_json, ctx)
    except EvalError as ex:
        return {"error": str(ex)}


def run_style(c):
    try:
        doc = style_json(c["style"])
    except (CssError, EvalError) as ex:
        return {"error": str(ex)}
    if "at" not in c:
        return doc
    return pointer(doc, c["at"])


def run_resolved(c):
    try:
        return resolve(c["style"], c["layer"], c.get("properties") or {}, c["at"])
    except (CssError, EvalError) as ex:
        return {"error": str(ex)}


def main():
    results = {}
    diag = []
    for c in cases:
        try:
            if c["kind"] == "expression":
                r = run_expression(c, diag)
            elif c["kind"] == "style":
                r = run_style(c)
            else:
                r = run_resolved(c)
        except Exception as ex:  # keep going, report
            r = {"error": "internal: %s: %s" % (type(ex).__name__, ex)}
        results[c["id"]] = r
    with open(os.path.join(ROOT, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("cases:", len(cases), "results:", len(results))
    for d in diag:
        print("DIAG", d)
    if "-v" in sys.argv:
        for c in cases:
            print(c["id"], "=>", json.dumps(results[c["id"]], ensure_ascii=False))


main()
