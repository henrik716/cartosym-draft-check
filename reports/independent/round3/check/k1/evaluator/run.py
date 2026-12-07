"""Run all cases of cases.json and write results.json.

Usage: uv run --no-project python evaluator/run.py <folder>
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from parser import parse_expression, parse_stylesheet, ParseError  # noqa: E402
from lexer import LexError  # noqa: E402
from convert import expr_json, style_json, json_pointer, ConvError  # noqa: E402
from evaluate import ev, Ctx, resolve, EvalError, ResolveError  # noqa: E402


def run_case(c):
    kind = c["kind"]
    try:
        if kind == "expression":
            if "cql2_json" in c:
                e = c["cql2_json"]
            else:
                e = expr_json(parse_expression(c["cql2_text"], "any"))
            defs = {k: (expr_json(parse_expression(v)) if isinstance(v, str) else v)
                    for k, v in (c.get("definitions") or {}).items()}
            return ev(e, Ctx(c.get("properties"), c.get("system"), defs, c.get("variables")))
        if kind == "style":
            doc = style_json(parse_stylesheet(c["style"]))
            try:
                return json_pointer(doc, c["at"])
            except KeyError:
                return None
        if kind == "resolved":
            sym = resolve(parse_stylesheet(c["style"]), c["layer"], c.get("properties"), c.get("system"))
            try:
                return json_pointer(sym, c["at"])
            except KeyError:
                return None
    except (ParseError, LexError) as ex:
        return {"error": f"not valid CartoSym-CSS: {ex}"}
    except ConvError as ex:
        return {"error": f"not valid: {ex}"}
    except ResolveError as ex:
        return {"error": f"cannot be resolved: {ex}"}
    except EvalError as ex:
        return {"error": f"cannot be evaluated: {ex}"}
    raise ValueError(kind)


def main(folder):
    with open(os.path.join(folder, "cases.json"), encoding="utf-8") as f:
        cases = json.load(f)
    results = {c["id"]: run_case(c) for c in cases}
    with open(os.path.join(folder, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)
        f.write("\n")
    for k, v in results.items():
        print(k, json.dumps(v))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
