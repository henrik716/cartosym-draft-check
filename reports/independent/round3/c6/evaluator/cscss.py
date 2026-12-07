"""CartoSym-CSS style sheets: parse, encode as CartoSym-JSON, and resolve.

Encoding follows clause 17 and /req/json/partial-update and
/req/json/array-element-update: an assignment to a member or array element
becomes a partial update with "alter": true, and array element updates
become {"index", "value"} entries of one array.
"""
from cql import (EvalError, Env, Lit, Parser, ev, finalize, tokenize)


class CssError(Exception):
    pass


MISSING = object()

# Properties whose value may be a tuple (clause 16, "Tuples"): UnitPoint,
# TextAlignment, Point, Color, dashPattern and, for an Image, size (unitValue
# or unitPoint, see the schema). Dot size is a unitValue, so it may not.
TUPLE_KEYS = {"position", "hotSpot", "coordinates", "alignment", "dashPattern",
              "offset", "tint", "blackTint", "color", "center"}


# ------------------------------------------------------------------ parsing

def parse_sheet(text):
    p = Parser(tokenize(text), css=True)
    items = []
    while p.peek().kind != "EOF":
        t = p.peek()
        if t.kind == "AT":
            p.next()
            name = p.next()
            p.expect_op("=")
            p.parse_expr(0)
            p.expect_op(";")
            raise CssError("variables are not used by these cases")
        if t.kind == "OP" and t.val == ".":
            raise CssError("metadata lines are not used by these cases")
        items.append(parse_rule(p))
    return items


def parse_selector(p):
    t = p.peek()
    if t.kind == "IDENT":
        p.next()
        return ("layer", t.val)
    if t.kind == "OP" and t.val == "[":
        p.next()
        e = p.parse_expr(0)
        p.expect_op("]")
        return ("expr", finalize(e))
    raise CssError(f"selector expected, found {t.val!r}")


def parse_rule(p):
    sels = []
    while not (p.peek().kind == "OP" and p.peek().val == "{"):
        if p.peek().kind == "EOF":
            raise CssError("'{' expected")
        sels.append(parse_selector(p))
    p.next()
    return {"selectors": sels, "items": parse_body(p)}


def _is_assignment_ahead(p):
    j = p.i
    t = p.t
    j += 1
    while True:
        if t[j].kind == "OP" and t[j].val == "." and t[j + 1].kind == "IDENT":
            j += 2
        elif (t[j].kind == "OP" and t[j].val == "[" and t[j + 1].kind == "NUM"
              and t[j + 2].kind == "OP" and t[j + 2].val == "]"):
            j += 3
        else:
            break
    return t[j].kind == "OP" and t[j].val == ":"


def parse_body(p):
    items = []
    while True:
        t = p.peek()
        if t.kind == "EOF":
            raise CssError("'}' expected")
        if t.kind == "OP" and t.val == "}":
            p.next()
            return items
        if t.kind == "OP" and t.val == ";":
            p.next()
            continue
        if t.kind == "OP" and t.val == "{":
            p.next()
            items.append(("rule", {"selectors": [], "items": parse_body(p)}))
            continue
        if t.kind == "OP" and t.val == "[":
            items.append(("rule", parse_rule(p)))
            continue
        if t.kind == "IDENT" and _is_assignment_ahead(p):
            p.next()
            path = [("key", t.val)]
            while True:
                if p.peek().kind == "OP" and p.peek().val == ".":
                    p.next()
                    path.append(("key", p.next().val))
                elif p.peek().kind == "OP" and p.peek().val == "[":
                    p.next()
                    idx = p.next()
                    p.expect_op("]")
                    path.append(("idx", idx.val))
                else:
                    break
            p.expect_op(":")
            value = p.parse_expr(0)
            items.append(("assign", path, value))
            if p.peek().kind == "OP" and p.peek().val == ";":
                p.next()
            continue
        if t.kind == "IDENT":
            items.append(("rule", parse_rule(p)))
            continue
        raise CssError(f"unexpected {t.val!r} in a rule")


# ------------------------------------------------------- value conversion

def cv(n, mode, top=False, tuple_ok=False, owner=None):
    """Convert a parsed value to CartoSym-JSON.

    mode 'style': partial updates are kept ("alter", index updates).
    mode 'resolve': updates are applied to the value being built.
    """
    if isinstance(n, Lit):
        return n.v if n.unit is None else {n.unit: n.v}
    if n is None or isinstance(n, (bool, str, int, float)):
        return n
    if isinstance(n, list):
        return [cv(x, mode) for x in n]
    if isinstance(n, dict):
        if "_group" in n:
            return cv(n["_group"], mode, top, tuple_ok, owner)
        if "_tuple" in n:
            if not tuple_ok:
                raise CssError("a tuple is not allowed for this property")
            return [cv(x, mode) for x in n["_tuple"]]
        if "_inst" in n:
            d = {"type": n["_inst"]}
            for path, val in n["members"]:
                member(d, path, val, mode, n["_inst"])
            return d
        if "_obj" in n:
            d = {}
            for path, val in n["_obj"]:
                member(d, path, val, mode, owner)
            return d
        if "property" in n:
            return n["property"] if top else {"property": n["property"]}
        if "sysId" in n or "$ref" in n:
            return dict(n)
        if "op" in n:
            return {"op": n["op"], "args": [cv(a, mode) for a in n["args"]]}
    raise CssError(f"cannot convert {n!r}")


def member(d, path, valnode, mode, owner):
    if path is None:
        raise CssError("positional members are not used by these cases")
    key = path[0][1]
    ok = key in TUPLE_KEYS or (owner == "Image" and key == "size")
    vj = cv(valnode, mode, top=True, tuple_ok=ok, owner=key)
    apply_path(d, path, vj, mode)


def apply_path(d, path, vj, mode):
    k0 = path[0][1]
    if len(path) == 1:
        d[k0] = vj
        return
    if mode == "style":
        d[k0] = deep_merge(d.get(k0), partial_of(path[1:], vj))
    else:
        d[k0] = resolve_update(d[k0] if k0 in d else MISSING, partial_of(path[1:], vj))


def partial_of(rest, v):
    """The partial-update JSON for a path below the object being changed."""
    if not rest:
        return v
    seg = rest[0]
    inner = partial_of(rest[1:], v)
    if seg[0] == "key":
        return {"alter": True, seg[1]: inner}
    return [{"index": seg[1], "value": inner}]


def _is_update_list(x):
    return isinstance(x, list) and len(x) > 0 and all(isinstance(i, dict) and "index" in i for i in x)


def deep_merge(a, b):
    if a is None:
        return b
    if isinstance(a, dict) and isinstance(b, dict):
        r = dict(a)
        for k, v in b.items():
            r[k] = deep_merge(a[k], v) if k in a else v
        return r
    if _is_update_list(a) and _is_update_list(b):
        return a + b
    return b


def resolve_update(target, upd):
    """Apply a JSON update to the current value (clause 17 semantics)."""
    if isinstance(upd, dict) and upd.get("alter") is True:
        if target is MISSING:
            target = {}
        if not isinstance(target, dict):
            raise CssError("a member is set on a value that is not an object (null or other)")
        for k, v in upd.items():
            if k == "alter":
                continue
            target[k] = resolve_update(target[k] if k in target else MISSING, v)
        return target
    if _is_update_list(upd):
        if not isinstance(target, list):
            raise CssError("an array element is set on a value that is not an array")
        target = list(target)
        for item in upd:
            i = item["index"]
            if i < 0 or i >= len(target):
                raise CssError(f"array index {i} is beyond the {len(target)} elements")
            target[i] = resolve_update(target[i], item["value"])
        return target
    return upd


# --------------------------------------------------------------- selection

def _selector_json(sels):
    parts = []
    layers = [s[1] for s in sels if s[0] == "layer"]
    if layers:
        ors = [{"op": "=", "args": [{"sysId": "dataLayer.id"}, name]} for name in layers]
        parts.append(ors[0] if len(ors) == 1 else {"op": "or", "args": ors})
    for s in sels:
        if s[0] == "expr":
            parts.append(s[1])
    if not parts:
        return None
    return parts[0] if len(parts) == 1 else {"op": "and", "args": parts}


def selected(sels, layer, props):
    layers = [s[1] for s in sels if s[0] == "layer"]
    if layers and layer not in layers:
        return False
    env = Env(properties=props)
    for s in sels:
        if s[0] == "expr":
            if ev(s[1], env) is not True:
                return False
    return True


# ------------------------------------------------------------------ outputs

def _rule_json(rule):
    out = {}
    sel = _selector_json(rule["selectors"])
    if sel is not None:
        out["selector"] = sel
    sym = {}
    nested = []
    for item in rule["items"]:
        if item[0] == "assign":
            _, path, valnode = item
            key = path[0][1]
            tuple_ok = key in TUPLE_KEYS
            vj = cv(valnode, "style", top=True, tuple_ok=tuple_ok)
            apply_path(sym, path, vj, "style")
        else:
            nested.append(_rule_json(item[1]))
    if sym:
        out["symbolizer"] = sym
    if nested:
        out["nestedRules"] = nested
    return out


def style_json(rules):
    return {"stylingRules": [_rule_json(r) for r in rules]}


def resolve_symbolizer(rules, layer, props):
    sym = {}

    def apply_rule(rule):
        if not selected(rule["selectors"], layer, props):
            return
        for item in rule["items"]:
            if item[0] == "assign":
                _, path, valnode = item
                tuple_ok = path[0][1] in TUPLE_KEYS
                vj = cv(valnode, "resolve", top=True, tuple_ok=tuple_ok)
                if len(path) == 1:
                    sym[path[0][1]] = vj
                else:
                    k0 = path[0][1]
                    sym[k0] = resolve_update(sym[k0] if k0 in sym else MISSING,
                                             partial_of(path[1:], vj))
        # nested rules override the parent's own properties
        for item in rule["items"]:
            if item[0] == "rule":
                apply_rule(item[1])

    for r in rules:
        apply_rule(r)
    return sym


def pointer(doc, at):
    if at is None or at == "":
        return doc
    cur = doc
    for part in at.lstrip("/").split("/"):
        if isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
    return cur
