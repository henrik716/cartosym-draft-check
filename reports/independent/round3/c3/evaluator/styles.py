"""Style sheet -> CartoSym-JSON, and resolution of one feature."""
import copy
from csparse import parse_stylesheet, CssError
from cqleval import conv, Ctx, ev, EvalError, set_literal


def layer_selector_json(layers):
    items = [{"op": "=", "args": [{"sysId": "dataLayer.id"}, l]} for l in layers]
    if len(items) == 1:
        return items[0]
    return {"op": "or", "args": items}


def selector_json(rule):
    parts = []
    if rule["layers"]:
        parts.append(layer_selector_json(rule["layers"]))
    for e in rule["exprs"]:
        parts.append(conv(e, style=True))
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return {"op": "and", "args": parts}


def path_key(path):
    return path[-1][1] if path[-1][0] == "m" else None


def apply_update(sym, path, val):
    """Record an assignment in a rule's symbolizer, as CartoSym-JSON (partial updates use alter / index)."""
    container = sym
    for i, (kind, name) in enumerate(path):
        last = i == len(path) - 1
        if kind == "i":
            raise EvalError("index without array property")
        nxt = None if last else path[i + 1]
        if last:
            container[name] = val
            return
        if nxt[0] == "m":
            child = container.get(name)
            if name not in container:
                child = {"alter": True} if container is not sym or False else {"alter": True}
                container[name] = child
            if not isinstance(child, dict):
                raise EvalError("cannot set a member of a non-object value")
            container = child
        else:
            arr = container.get(name)
            if arr is None:
                arr = []
                container[name] = arr
            if not isinstance(arr, list):
                raise EvalError("not an array")
            is_updates = container.get("alter") is True
            k = nxt[1]
            rest = path[i + 2:]
            if is_updates:
                if not rest:
                    arr.append({"index": k, "value": val})
                    return
                entry = {"index": k, "value": {"alter": True}}
                arr.append(entry)
                sub = entry["value"]
                apply_update_inner(sub, rest, val)
                return
            else:
                if not (0 <= k < len(arr)):
                    raise EvalError("index out of range")
                if not rest:
                    arr[k] = val
                    return
                sub = arr[k]
                apply_update_inner(sub, rest, val)
                return


def apply_update_inner(container, path, val):
    # path continues inside a dict `container`; path starts with a member
    apply_update(container, path, val)


def rule_json(rule, defs_names=()):
    out = {}
    if rule["name"] is not None:
        out["name"] = rule["name"]
    sel = selector_json(rule)
    if sel is not None:
        out["selector"] = sel
    sym = {}
    for path, expr in rule["assign"]:
        val = conv(expr, style=True, key=path_key(path))
        apply_update(sym, path, val)
    if sym:
        out["symbolizer"] = sym
    if rule["nested"]:
        out["nestedRules"] = [rule_json(r) for r in rule["nested"]]
    return out


def style_json(src):
    sheet = parse_stylesheet(src)
    doc = {}
    if sheet["meta"]:
        md = {}
        plural = {"author": "authors", "keyword": "keywords", "geoDataClass": "geoDataClasses"}
        for k, v in sheet["meta"].items():
            if k in plural:
                md[plural[k]] = v
            else:
                md[k] = v[0]
        doc["metadata"] = md
    if sheet["defs"]:
        doc["$variables"] = {n: conv(e, style=True) for n, e in sheet["defs"]}
    doc["stylingRules"] = [rule_json(r) for r in sheet["rules"]]
    return doc


def pointer(doc, at):
    cur = doc
    if at == "":
        return cur
    for part in at.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(part)]
        elif isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        else:
            return None
    return cur


# ---------------------------------------------------------------- resolution
def apply_state(state, path, val):
    container = state
    for i, (kind, name) in enumerate(path):
        last = i == len(path) - 1
        if kind != "m":
            raise EvalError("bad path")
        nxt = None if last else path[i + 1]
        if last:
            container[name] = copy.deepcopy(val)
            return
        if nxt[0] == "m":
            child = container.get(name)
            if child is None:
                child = {}
                container[name] = child
            if not isinstance(child, dict):
                raise EvalError("cannot set a member of a non-object value")
            container = child
        else:
            arr = container.get(name)
            if not isinstance(arr, list):
                raise EvalError("cannot update element %d of `%s`: it is not an array" % (nxt[1], name))
            k = nxt[1]
            if not (0 <= k < len(arr)):
                raise EvalError("cannot update element %d of `%s`: index out of range (%d elements)" % (k, name, len(arr)))
            rest = path[i + 2:]
            if not rest:
                arr[k] = copy.deepcopy(val)
                return
            sub = arr[k]
            if not isinstance(sub, dict):
                raise EvalError("element is not an object")
            apply_state(sub, rest, val)
            return


def resolve(src, layer, properties, at):
    sheet = parse_stylesheet(src)
    defs = {n: conv(e, style=False) for n, e in sheet["defs"]}
    ctx = Ctx(properties=properties, system={"dataLayer.id": layer}, definitions=defs)
    state = {}

    def selected(rule):
        if rule["layers"] and layer not in rule["layers"]:
            return False
        for e in rule["exprs"]:
            if ev(conv(e, style=False), ctx) is not True:
                return False
        return True

    def run(rule):
        if not selected(rule):
            return
        for path, expr in rule["assign"]:
            val = conv(expr, style=True, key=path_key(path))
            apply_state(state, path, val)
        for r in rule["nested"]:
            run(r)

    for r in sheet["rules"]:
        run(r)
    return pointer(state, at)
