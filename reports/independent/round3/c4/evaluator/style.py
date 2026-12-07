"""CartoSym-CSS style sheet -> CartoSym-JSON, and cascade resolution."""
import copy
import json
import re

from cq import (Parser, lex, ParseError, EvalError, Ctx, evaluate, _is_const)


class StyleError(Exception):
    pass


UNIT_KEYS = {"px", "mm", "cm", "inch", "pt", "em", "pc", "m", "ft"}
ENUM_KEYS = {"color", "tint", "blackTint", "alignment", "horizontal", "vertical", "cap",
             "face_enum"}
POINT_KEYS = {"position", "hotSpot", "size", "point", "x_y"}
SCALAR_KEYS = {"width", "opacity", "zOrder", "alphaThreshold", "dashOffset"}
GRAPHIC_CLASSES = {"Dot", "Text", "Image"}

WEB_COLORS = None


def hex_to_rgb(h):
    h = h[1:]
    if len(h) != 6:
        raise StyleError("only #rrggbb colours are supported: #" + h)
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def conv_num(v):
    return v


def to_json(node, key=None, cls=None):
    if node is None or isinstance(node, (bool, int, float)):
        return node
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return [to_json(e, key, cls) for e in node]
    if "$num" in node:
        if node["unit"] not in UNIT_KEYS:
            raise StyleError("unknown unit " + node["unit"])
        return {node["unit"]: node["$num"]}
    if "$hex" in node:
        return hex_to_rgb(node["$hex"])
    if "$tuple" in node:
        els = node["$tuple"]
        scalar = key in SCALAR_KEYS or (key == "size" and cls != "Image") or key in ("text", "face")
        if scalar:
            raise StyleError("`%s` takes a single value, not a tuple of %d" % (key, len(els)))
        if key in POINT_KEYS:
            if len(els) not in (2, 3):
                raise StyleError("a point has 2 or 3 coordinates")
            conv = [to_json(e, None) for e in els]
            if key == "position":
                conv = [float(c) if isinstance(c, int) and not isinstance(c, bool) else c for c in conv]
            return dict(zip(("x", "y", "z"), conv))
        return [to_json(e, key, cls) if not (isinstance(e, dict) and "property" in e)
                else e["property"] for e in els]
    if "property" in node and len(node) == 1:
        if key in ENUM_KEYS:
            return node["property"]
        return node
    if "$inst" in node:
        return inst_to_json(node)
    if "$index" in node or "$member" in node:
        raise StyleError("indexing / member access of a value is not supported in a value here")
    if "op" in node:
        return {"op": node["op"], "args": [to_json(a, None) for a in node["args"]]}
    return node  # sysId, $ref


def inst_to_json(node):
    cls = node["$inst"]
    obj = {}
    if cls:
        if cls in GRAPHIC_CLASSES:
            obj["type"] = cls
        else:
            raise StyleError("instance of class %s is not supported" % cls)
    for path, val in node["members"]:
        if path is None:
            raise StyleError("positional member initialisers need the member order of the class")
        last = [p[1] for p in path if p[0] == "k"][-1]
        v = to_json(val, last, cls)
        assign(obj, [("k", path[0][1])] + list(path[1:]), v, alter=False)
    return obj


def assign(obj, path, value, alter=True, key_for_convert=None):
    name = path[0][1]
    rest = path[1:]
    if not rest:
        obj[name] = value
        return
    child = obj.get(name)
    if rest[0][0] == "k":
        if not isinstance(child, dict):
            child = {"alter": True} if alter else {}
            obj[name] = child
        assign(child, rest, value, alter)
        return
    idx = rest[0][1]
    rest2 = rest[1:]
    if rest2 and rest2[0][0] != "k":
        raise StyleError("nested indexes are not supported")
    if not isinstance(child, list):
        child = []
        obj[name] = child
    updates = all(isinstance(e, dict) and "index" in e and "value" in e for e in child)
    if updates and (alter or child):
        if rest2:
            v = {"alter": True}
            assign(v, rest2, value, True)
        else:
            v = value
        child.append({"index": idx, "value": v})
    else:
        # a complete array written in the same rule: update in place
        if idx > len(child):
            raise StyleError("index %d out of range" % idx)
        if rest2:
            if idx == len(child):
                raise StyleError("no element %d to alter" % idx)
            assign(child[idx], rest2, value, False)
        elif idx == len(child):
            child.append(value)
        else:
            child[idx] = value


class RuleAst:
    def __init__(self):
        self.layers = []
        self.exprs = []
        self.name = None
        self.assigns = []
        self.nested = []


class SheetParser(Parser):
    def parse_sheet(self):
        metadata = {}
        variables = {}
        MULTI = {"author": "authors", "keyword": "keywords", "geoDataClass": "geoDataClasses"}
        SINGLE = {"id", "title", "description"}
        while self.cur.kind == "." and self.peek().kind == "ID":
            self.next()
            nm = self.next().val
            if self.cur.kind != "STR":
                raise ParseError("text literal expected after .%s" % nm)
            val = self.next().val
            if nm in SINGLE:
                if nm in metadata:
                    raise ParseError(".%s may appear once" % nm)
                metadata[nm] = val
            elif nm in MULTI:
                metadata.setdefault(MULTI[nm], []).append(val)
            else:
                raise ParseError("unknown metadata line .%s" % nm)
        while self.cur.kind == "@":
            self.next()
            name = self.next().val
            self.expect("=")
            e = self.parse_expression()
            self.expect(";")
            variables[name] = to_json(e)
        rules = []
        while self.cur.kind != "EOF":
            rules.append(self.parse_rule())
        return metadata, variables, rules

    def is_assignment(self):
        save = self.i
        try:
            if not self.is_ident():
                return False
            self.parse_lhvalue()
            return self.cur.kind == ":"
        except ParseError:
            return False
        finally:
            self.i = save

    def parse_rule(self):
        r = RuleAst()
        while self.cur.kind != "{":
            if self.cur.kind == "[":
                self.next()
                r.exprs.append(self.parse_expression())
                self.expect("]")
            elif self.is_ident():
                r.layers.append(self.next().val)
            else:
                raise ParseError("unexpected %r at %d (selector or `{` expected)" % (self.cur.val, self.cur.pos))
        self.expect("{")
        if self.cur.kind == "." and self.peek().kind == "ID" and self.peek().val == "name":
            self.next()
            self.next()
            if self.cur.kind != "STR":
                raise ParseError("text literal expected after .name")
            r.name = self.next().val
        while self.cur.kind != "}":
            if self.cur.kind == "EOF":
                raise ParseError("unterminated rule")
            if self.is_assignment():
                path = self.parse_lhvalue()
                self.expect(":")
                val = self.parse_expression()
                r.assigns.append((path, val))
                if self.cur.kind == ";":
                    self.next()
                elif self.cur.kind != "}":
                    raise ParseError("`;` expected after property value, found %r at %d" % (self.cur.val, self.cur.pos))
            elif self.cur.kind == ";":
                self.next()
            else:
                r.nested.append(self.parse_rule())
        self.expect("}")
        return r


def layer_cond(name):
    return {"op": "=", "args": [{"sysId": "dataLayer.id"}, name]}


def rule_to_json(r):
    out = {}
    if r.name is not None:
        out["name"] = r.name
    sel = None
    layers = None
    for n in r.layers:
        c = layer_cond(n)
        layers = c if layers is None else {"op": "or", "args": [layers, c]}
    exprs = None
    for e in r.exprs:
        j = to_json(e)
        exprs = j if exprs is None else {"op": "and", "args": [exprs, j]}
    if layers is not None and exprs is not None:
        sel = {"op": "and", "args": [layers, exprs]}
    else:
        sel = layers if layers is not None else exprs
    if sel is not None:
        out["selector"] = sel
    sym = {}
    for path, val in r.assigns:
        key = [p[1] for p in path if p[0] == "k"][-1]
        v = to_json(val, key)
        if len(path) == 1 and key in ("marker", "label", "stroke", "fill", "font") and False:
            pass
        assign(sym, path, v, alter=True)
    if sym or r.assigns:
        out["symbolizer"] = sym
    if r.nested:
        out["nestedRules"] = [rule_to_json(n) for n in r.nested]
    return out


def parse_style(text):
    try:
        p = SheetParser(lex(text))
        metadata, variables, rules = p.parse_sheet()
        doc = {}
        if metadata:
            doc["metadata"] = metadata
        if variables:
            doc["$variables"] = variables
        doc["stylingRules"] = [rule_to_json(r) for r in rules]
        return doc
    except (ParseError, StyleError) as e:
        raise StyleError(str(e))


def pointer_get(doc, ptr):
    if ptr in ("", None):
        return doc
    cur = doc
    for part in ptr.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(cur, dict):
            if part not in cur:
                return None
            cur = cur[part]
        else:
            return None
    return cur


# ---------------------------------------------------------------- cascade

def is_update_list(v):
    if not isinstance(v, list) or not v:
        return False
    flags = [isinstance(e, dict) and "index" in e and "value" in e for e in v]
    if any(flags) and not all(flags):
        raise StyleError("an array mixes updates and new elements")
    return all(flags)


def merge(base, new):
    if isinstance(new, dict) and new.get("alter") is True:
        res = copy.deepcopy(base) if isinstance(base, dict) else {}
        for k, v in new.items():
            if k == "alter":
                continue
            if is_update_list(v):
                res[k] = apply_updates(res.get(k), v)
            else:
                res[k] = merge(res.get(k), v)
        return res
    return copy.deepcopy(new)


def apply_updates(base, updates):
    arr = copy.deepcopy(base) if isinstance(base, list) else []
    for u in updates:
        i, val = u["index"], u["value"]
        if isinstance(val, dict) and val.get("alter") is True:
            if i >= len(arr):
                raise StyleError("update of element %d, but the array has %d elements" % (i, len(arr)))
            arr[i] = merge(arr[i], val)
        else:
            if i < len(arr):
                arr[i] = copy.deepcopy(val)
            elif i == len(arr):
                arr.append(copy.deepcopy(val))
            else:
                raise StyleError("index %d beyond the end of an array of %d elements" % (i, len(arr)))
    return arr


def selected(rule, ctx):
    sel = rule.get("selector")
    if sel is None:
        return True
    return evaluate(sel, ctx) is True


def apply_rule(rule, sym, ctx):
    if not selected(rule, ctx):
        return
    for k, v in rule.get("symbolizer", {}).items():
        sym[k] = merge(sym.get(k), v)
    for n in rule.get("nestedRules", []):
        apply_rule(n, sym, ctx)


def strip_alter(v):
    if isinstance(v, dict):
        return {k: strip_alter(x) for k, x in v.items() if k != "alter"}
    if isinstance(v, list):
        return [strip_alter(x) for x in v]
    return v


def resolve(doc, layer, properties, at):
    ctx = Ctx(properties=properties, system={"dataLayer.id": layer})
    sym = {}
    for r in doc["stylingRules"]:
        apply_rule(r, sym, ctx)
    return pointer_get(strip_alter(sym), at)
