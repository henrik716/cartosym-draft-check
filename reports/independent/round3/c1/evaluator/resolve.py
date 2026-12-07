"""Cascade of the styling rules selecting one feature (clause 7 /req/core/rules, /req/core/nested,
clause 17 /req/json/partial-update and /req/json/array-element-update)."""
import copy
from evaluate import evaluate, Context, EvalError

MISSING = object()


class ResolveError(Exception):
    pass


def is_update_array(v):
    return isinstance(v, list) and len(v) > 0 and all(isinstance(u, dict) and "index" in u and "value" in u
                                                      for u in v)


def merge(old, new):
    """Apply a value written in a later rule over the resolved value `old`."""
    if isinstance(new, dict) and new.get("alter") is True:
        if old is None:
            # partial update of a property set to null by an earlier rule: nothing to update
            return None
        base = copy.deepcopy(old) if isinstance(old, dict) else {}
        for k, v in new.items():
            if k == "alter":
                continue
            base[k] = merge(base.get(k, MISSING), v)
        return base
    if is_update_array(new):
        if old is None:
            return None
        if old is MISSING:
            arr = []
        elif isinstance(old, list):
            arr = copy.deepcopy(old)
        else:
            raise ResolveError("element update of a property that is not an array")
        for u in new:
            i = u["index"]
            if i < len(arr):
                arr[i] = merge(arr[i], u["value"])
            elif i == len(arr):
                arr.append(merge(MISSING, u["value"]))
            else:
                raise ResolveError(f"update of element {i} of an array of {len(arr)} elements")
        return arr
    return copy.deepcopy(new)


def apply_symbolizer(state, sym):
    for k, v in sym.items():
        if k == "$comment":
            continue
        state[k] = merge(state.get(k, MISSING), v)


def selected(rule, ctx):
    sel = rule.get("selector")
    if sel is None:
        return True
    return evaluate(sel, ctx) is True


def cascade(rules, ctx, state):
    for r in rules:
        if not selected(r, ctx):
            continue
        if "symbolizer" in r:
            apply_symbolizer(state, r["symbolizer"])
        cascade(r.get("nestedRules", []), ctx, state)


def resolve(doc, layer, properties):
    ctx = Context(properties=properties, system={"dataLayer.id": layer},
                  definitions=doc.get("$variables", {}))
    state = {}
    cascade(doc["stylingRules"], ctx, state)
    return state
