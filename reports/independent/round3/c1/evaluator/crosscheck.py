"""Compares the CartoSym-JSON written by our CSS parser with the cql2_json given in the cases."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parser import parse_expression  # noqa: E402
from convert import conv  # noqa: E402
from evaluate import evaluate, Context  # noqa: E402

folder = sys.argv[1]
cases = json.load(open(os.path.join(folder, "cases.json"), encoding="utf-8"))
for c in cases:
    if c["kind"] != "expression" or "cql2_json" not in c:
        continue
    try:
        mine = conv(parse_expression(c["cql2_text"]))
    except Exception as e:  # noqa: BLE001
        print(c["id"], "PARSE FAIL", e)
        continue
    if json.dumps(mine, sort_keys=True) != json.dumps(c["cql2_json"], sort_keys=True):
        ctx = Context(c.get("properties"), c.get("system"), c.get("definitions"), c.get("variables"))
        try:
            v1 = evaluate(mine, ctx)
        except Exception as e:  # noqa: BLE001
            v1 = f"ERR {e}"
        print(c["id"], "DIFF", json.dumps(mine, ensure_ascii=False), "vs", json.dumps(c["cql2_json"], ensure_ascii=False), "value from text:", v1)
