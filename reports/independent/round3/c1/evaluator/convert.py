"""Conversion of the parsed CartoSym-CSS AST to CartoSym-JSON (clause 17, JSON Schema, examples)."""
import copy
from lexer import SyntaxErr

SYS_ROOTS = {"viz", "dataLayer", "capabilities", "feature", "vendor"}

WEB_COLORS = {
    "black", "dimGray", "dimGrey", "gray", "grey", "darkGray", "darkGrey", "silver", "lightGray", "lightGrey",
    "gainsboro", "whiteSmoke", "white", "rosyBrown", "indianRed", "brown", "fireBrick", "lightCoral", "maroon",
    "darkRed", "red", "snow", "mistyRose", "salmon", "tomato", "darkSalmon", "coral", "orangeRed", "lightSalmon",
    "sienna", "seaShell", "chocolate", "saddleBrown", "sandyBrown", "peachPuff", "peru", "linen", "bisque",
    "darkOrange", "burlyWood", "tan", "antiqueWhite", "navajoWhite", "blanchedAlmond", "papayaWhip", "moccasin",
    "orange", "wheat", "oldLace", "floralWhite", "darkGoldenrod", "goldenrod", "cornsilk", "gold", "khaki",
    "lemonChiffon", "paleGoldenrod", "darkKhaki", "beige", "lightGoldenRodYellow", "olive", "yellow",
    "lightYellow", "ivory", "oliveDrab", "yellowGreen", "darkOliveGreen", "greenYellow", "chartreuse",
    "lawnGreen", "darkSeaGreen", "forestGreen", "limeGreen", "lightGreen", "paleGreen", "darkGreen", "green",
    "lime", "honeyDew", "seaGreen", "mediumSeaGreen", "springGreen", "mintCream", "mediumSpringGreen",
    "mediumAquaMarine", "aquamarine", "turquoise", "lightSeaGreen", "mediumTurquoise", "darkSlateGray",
    "darkSlateGrey", "paleTurquoise", "teal", "darkCyan", "aqua", "cyan", "lightCyan", "azure", "darkTurquoise",
    "cadetBlue", "powderBlue", "lightBlue", "deepSkyBlue", "skyBlue", "lightSkyBlue", "steelBlue", "aliceBlue",
    "dodgerBlue", "slateGray", "slateGrey", "lightSlateGray", "lightSlateGrey", "lightSteelBlue",
    "cornflowerBlue", "royalBlue", "midnightBlue", "lavender", "navy", "darkBlue", "mediumBlue", "blue",
    "ghostWhite", "slateBlue", "darkSlateBlue", "mediumSlateBlue", "mediumPurple", "blueViolet", "indigo",
    "darkOrchid", "darkViolet", "mediumOrchid", "thistle", "plum", "violet", "purple", "darkMagenta", "magenta",
    "fuchsia", "orchid", "mediumVioletRed", "deepPink", "hotPink", "lavenderBlush", "paleVioletRed", "crimson",
    "pink", "lightPink",
}

ENUM_VALUES = {"left", "center", "right", "top", "middle", "bottom", "butt", "round", "square",
               "vector", "coverage", "map"}


class ConvertErr(Exception):
    pass


def member_kind(name, parent_kind):
    """Expected type of a member, from the JSON Schema definitions."""
    if name in ("color", "tint", "blackTint"):
        return "color"
    if name in ("position", "hotSpot"):
        return "unitPoint"
    if name == "size":
        if parent_kind == "Image":
            return "unitValueOrPoint"
        if parent_kind == "fontOutline":
            return "number"
        return "unitValue"
    if name in ("width", "dashOffset", "distance", "radius"):
        return "unitValue"
    if name == "alignment":
        return "alignment"
    if name == "elements":
        return "graphicArray"
    if name == "font":
        return "font"
    if name == "outline":
        return "fontOutline"
    if name in ("marker", "label"):
        return "marker"
    if name in ("fill", "stroke", "casing", "center", "image", "placement", "hillShading", "sun", "hatch"):
        return "object"
    if name == "cap":
        return "enum"
    return "expr"


def path_to_sysid(node):
    names = []
    while node[0] == "member":
        names.append(node[2])
        node = node[1]
    if node[0] == "id" and not node[2] and node[1] in SYS_ROOTS:
        names.append(node[1])
        return ".".join(reversed(names))
    return None


def number_json(node):
    _, v, isint, unit, _signed = node
    return {unit: v} if unit else v


def hex_color(h):
    if len(h) != 6:
        raise ConvertErr(f"hexadecimal color #{h} does not have 6 digits")
    return [int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)]


def conv(node, kind="expr"):
    t = node[0]
    if t == "num":
        if kind in ("unitPoint", "unitValueOrPoint") or kind == "unitValue" or node[3] is None:
            return number_json(node)
        return number_json(node)
    if t == "str":
        return node[1]
    if t == "null":
        return None
    if t == "bool":
        return node[1]
    if t == "hex":
        return hex_color(node[1])
    if t == "var":
        return {"$ref": f"#/$variables/{node[1]}"}
    if t == "id":
        name, quoted = node[1], node[2]
        if not quoted:
            if kind == "color" and name in WEB_COLORS:
                return name
            if kind in ("alignment", "enum") and name in ENUM_VALUES:
                return name
            if name in SYS_ROOTS:
                return {"sysId": name}
        return {"property": name}
    if t == "member":
        s = path_to_sysid(node)
        if s is not None:
            return {"sysId": s}
        return {"op": ".", "args": [conv(node[1]), node[2]]}
    if t == "index":
        return {"op": "[]", "args": [conv(node[1]), conv(node[2])]}
    if t == "group":
        return conv(node[1], kind)
    if t == "array":
        if kind == "graphicArray":
            return [conv(e, "graphic") for e in node[1]]
        return [conv(e) for e in node[1]]
    if t == "tuple":
        elems = node[1]
        if kind in ("unitPoint", "unitValueOrPoint"):
            if len(elems) not in (2, 3):
                raise ConvertErr("a point needs 2 or 3 values")
            if all(e[0] == "num" and e[3] is None for e in elems):
                # examples: `position: 10 0` -> {"x": 10.0, "y": 0.0}
                return dict(zip("xyz", [e[1] for e in elems]))
            # examples: `hotSpot: 50 pc 100 pc` -> [ {"pc": 50}, {"pc": 100} ]
            return [conv(e, "unitValue") for e in elems]
        if kind == "color":
            if len(elems) != 3:
                raise ConvertErr("a color tuple needs 3 values")
            return [conv(e) for e in elems]
        if kind == "alignment":
            return [conv(e, "alignment") for e in elems]
        if kind in ("unitValue", "number", "font", "object", "marker", "graphic", "graphicArray", "fontOutline",
                    "enum"):
            raise ConvertErr(f"a tuple ({len(elems)} values) where a single {kind} value is expected")
        return [conv(e) for e in elems]
    if t == "instance":
        cls, members = node[1], node[2]
        obj = {}
        if cls is not None and kind in ("graphic", "graphicArray", "expr", "marker"):
            obj["type"] = cls
        parent = cls if cls else kind
        unnamed = []
        for path, val in members:
            if path is None:
                unnamed.append(val)
                continue
            set_member(obj, path, val, parent, True)
        if unnamed:
            if kind == "color" and len(unnamed) == 3:
                return [conv(v) for v in unnamed]
            raise ConvertErr("members without names are only supported for colors here")
        return obj
    if t == "call":
        return {"op": node[1], "args": [conv(a) for a in node[2]]}
    if t == "neg":
        return {"op": "-", "args": [conv(node[1])]}
    if t == "not":
        return {"op": "not", "args": [conv(node[1])]}
    if t == "bin":
        return {"op": node[1], "args": [conv(node[2]), conv(node[3])]}
    if t == "in":
        right = node[2]
        js = {"op": "in", "args": [conv(node[1]), conv(right)]}
        return {"op": "not", "args": [js]} if node[3] else js
    if t == "isnull":
        js = {"op": "isNull", "args": [conv(node[1])]}
        return {"op": "not", "args": [js]} if node[2] else js
    if t == "between":
        return {"op": "between", "args": [conv(node[1]), conv(node[2]), conv(node[3])]}
    if t == "cond":
        return {"op": "?:", "args": [conv(node[1]), conv(node[2], kind), conv(node[3], kind)]}
    raise ConvertErr(f"cannot convert {t}")


def set_member(obj, path, val, parent_kind, in_instance=False):
    """Assignment of `val` to `path` inside an object being written (instance body or symbolizer)."""
    name = path[0]
    if isinstance(name, tuple):
        raise ConvertErr("a path cannot start with an index")
    kind = member_kind(name, parent_kind)
    if len(path) == 1:
        obj[name] = conv(val, kind)
        return
    rest = path[1:]
    cur = obj.get(name)
    if isinstance(rest[0], tuple):
        # element of an array property: an array of updates (/req/json/array-element-update)
        idx = rest[0][1]
        sub = rest[1:]
        elem_kind = "graphic" if kind == "graphicArray" else "expr"
        if sub:
            value = {"alter": True}
            set_member(value, sub, val, elem_kind, in_instance)
        else:
            value = conv(val, elem_kind)
        if isinstance(cur, list) and cur and all(isinstance(u, dict) and "index" in u for u in cur):
            cur.append({"index": idx, "value": value})
        elif isinstance(cur, list) and not cur:
            obj[name] = [{"index": idx, "value": value}]
        elif cur is None:
            obj[name] = [{"index": idx, "value": value}]
        else:
            raise ConvertErr("element update of an array set in full in the same rule")
        return
    if not isinstance(cur, dict):
        # In a symbolizer, `a.b: v` changes only member b of the value set by earlier rules (partial update,
        # "alter": true). Inside an instance being written there is no earlier value: a plain object.
        cur = {} if in_instance else {"alter": True}
        obj[name] = cur
    set_member(cur, rest, val, kind, in_instance)


def symbolizer_json(assignments):
    sym = {}
    for path, val in assignments:
        set_member(sym, path, val, "symbolizer")
    return sym


def selector_json(layers, exprs):
    parts = []
    if layers:
        ls = [{"op": "=", "args": [{"sysId": "dataLayer.id"}, l]} for l in layers]
        sel = ls[0]
        for l in ls[1:]:
            sel = {"op": "or", "args": [sel, l]}
        parts.append(sel)
    for e in exprs:
        parts.append(conv(e))
    if not parts:
        return None
    sel = parts[0]
    for p in parts[1:]:
        sel = {"op": "and", "args": [sel, p]}
    return sel


def rule_json(rule):
    out = {}
    if rule["name"] is not None:
        out["name"] = rule["name"]
    sel = selector_json(rule["layers"], rule["exprs"])
    if sel is not None:
        out["selector"] = sel
    if rule["assignments"]:
        out["symbolizer"] = symbolizer_json(rule["assignments"])
    if rule["nested"]:
        out["nestedRules"] = [rule_json(r) for r in rule["nested"]]
    return out


def stylesheet_json(sheet):
    doc = {}
    md = {}
    for name, val in sheet["metadata"]:
        key = {"author": "authors", "keyword": "keywords", "geoDataClass": "geoDataClasses"}.get(name)
        if key:
            md.setdefault(key, []).append(val)
        else:
            md[name] = val
    if md:
        doc["metadata"] = md
    doc["stylingRules"] = [rule_json(r) for r in sheet["rules"]]
    if sheet["variables"]:
        doc["$variables"] = {n: conv(v) for n, v in sheet["variables"]}
    return doc
