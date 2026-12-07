"""Convert parsed CartoSym-CSS to CartoSym-JSON (clause 17 and the JSON Schema)."""
import copy

from parser import TUPLE_TYPES, POSITIONAL, CLASSES, GRAPHIC_CLASSES, member_type, class_of

WEB_COLORS = None  # filled lazily from the schema enum list below
_WEB = """black dimGray dimGrey gray grey darkGray darkGrey silver lightGray lightGrey gainsboro whiteSmoke white
rosyBrown indianRed brown fireBrick lightCoral maroon darkRed red snow mistyRose salmon tomato darkSalmon coral
orangeRed lightSalmon sienna seaShell chocolate saddleBrown sandyBrown peachPuff peru linen bisque darkOrange
burlyWood tan antiqueWhite navajoWhite blanchedAlmond papayaWhip moccasin orange wheat oldLace floralWhite
darkGoldenrod goldenrod cornsilk gold khaki lemonChiffon paleGoldenrod darkKhaki beige lightGoldenRodYellow olive
yellow lightYellow ivory oliveDrab yellowGreen darkOliveGreen greenYellow chartreuse lawnGreen darkSeaGreen
forestGreen limeGreen lightGreen paleGreen darkGreen green lime honeyDew seaGreen mediumSeaGreen springGreen
mintCream mediumSpringGreen mediumAquaMarine aquamarine turquoise lightSeaGreen mediumTurquoise darkSlateGray
darkSlateGrey paleTurquoise teal darkCyan aqua cyan lightCyan azure darkTurquoise cadetBlue powderBlue lightBlue
deepSkyBlue skyBlue lightSkyBlue steelBlue aliceBlue dodgerBlue slateGray slateGrey lightSlateGray lightSlateGrey
lightSteelBlue cornflowerBlue royalBlue midnightBlue lavender navy darkBlue mediumBlue blue ghostWhite slateBlue
darkSlateBlue mediumSlateBlue mediumPurple blueViolet indigo darkOrchid darkViolet mediumOrchid thistle plum violet
purple darkMagenta magenta fuchsia orchid mediumVioletRed deepPink hotPink lavenderBlush paleVioletRed crimson pink
lightPink"""
WEB_COLORS = set(_WEB.split())
SYS_ROOTS = {"viz", "dataLayer", "feature", "capabilities", "vendor"}


class ConvError(Exception):
    pass


def dotted(node):
    if node[0] == "id":
        return node[1]
    if node[0] == "member":
        b = dotted(node[1])
        return None if b is None else b + "." + node[2]
    return None


def ident_ref(name):
    if name.split(".")[0] in SYS_ROOTS:
        return {"sysId": name}
    return {"property": name}


OPMAP = {"=": "=", "<>": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">=", "and": "and", "or": "or",
         "+": "+", "-": "-", "*": "*", "/": "/", "%": "%", "^": "^", "div": "div", "like": "like"}


def expr_json(node):
    """Generic conversion of an expression node (no expected class)."""
    k = node[0]
    if k == "num":
        if node[2]:
            return {node[2]: node[1]}
        return node[1]
    if k == "str":
        return node[1]
    if k == "hex":
        return node[1]
    if k == "id":
        low = node[1].lower()
        if low == "true":
            return True
        if low == "false":
            return False
        if low == "null":
            return None
        return ident_ref(node[1])
    if k == "member":
        name = dotted(node)
        if name is None:
            raise ConvError("member access on a non-identifier is not representable in CartoSym-JSON")
        return ident_ref(name)
    if k == "var":
        return {"$ref": "#/$variables/" + node[1]}
    if k == "group":
        return expr_json(node[1])
    if k == "array":
        return [expr_json(e) for e in node[1]]
    if k == "tuple":
        return [expr_json(e) for e in node[1]]
    if k == "bin":
        return {"op": OPMAP[node[1]], "args": [expr_json(node[2]), expr_json(node[3])]}
    if k == "un":
        if node[1] == "not":
            return {"op": "not", "args": [expr_json(node[2])]}
        return {"op": "-", "args": [expr_json(node[2])]}
    if k == "between":
        return {"op": "between", "args": [expr_json(node[1]), expr_json(node[2]), expr_json(node[3])]}
    if k == "in":
        return {"op": "in", "args": [expr_json(node[1]), expr_json(node[2])]}
    if k == "isnull":
        return {"op": "isNull", "args": [expr_json(node[1])]}
    if k == "cond":
        return {"op": "?:", "args": [expr_json(node[1]), expr_json(node[2]), expr_json(node[3])]}
    if k == "call":
        return {"op": node[1], "args": [expr_json(a) for a in node[2]]}
    if k == "inst":
        return inst_json(node, None)
    if k == "index":
        raise ConvError("indexing is not representable here")
    raise ConvError(f"cannot convert {k}")


def inst_json(node, ty):
    _, cls, members = node
    icls = cls if cls is not None else class_of(ty)
    out = {}
    if cls is not None and (cls in GRAPHIC_CLASSES):
        out["type"] = cls
    positional = POSITIONAL.get(icls or "", [])
    pos = 0
    for name, val in members:
        if name is None:
            if icls == "Color" and positional:
                pass
            if pos >= len(positional):
                raise ConvError(f"too many positional members for {icls}")
            name = positional[pos]
            pos += 1
        out[name] = to_json(val, member_type(icls or "", name))
    if icls == "Color" and set(out) <= {"r", "g", "b"} and len(out) == 3 and all(m[0] is None for m in members):
        return [out["r"], out["g"], out["b"]]
    return out


def unit_value(node):
    if node[0] == "num":
        return {node[2]: node[1]} if node[2] else node[1]
    if node[0] == "tuple":
        raise ConvError("a tuple is not a single value")
    return expr_json(node)


def color_json(node):
    k = node[0]
    if k == "hex":
        h = node[1]
        if len(h) != 7:
            raise ConvError(f"hexadecimal color {h} does not have 6 digits")
        return h
    if k in ("id", "str"):
        name = node[1]
        if name in WEB_COLORS:
            return name
        if k == "str":
            raise ConvError(f"'{name}' is not a named web color")
        return expr_json(node)
    if k == "tuple":
        if len(node[1]) == 3 and all(e[0] == "num" and e[2] is None for e in node[1]):
            return [e[1] for e in node[1]]
        raise ConvError("a color tuple has three numeric components")
    if k == "inst":
        return inst_json(node, "color")
    if k == "num":
        raise ConvError(f"the number {node[1]} is not a color")
    return expr_json(node)


def value_color_json(node, second="color"):
    if node[0] == "tuple":
        elems = node[1]
        value = elems[0]
        if value[0] != "num" and value[0] not in ("id", "member", "var"):
            raise ConvError("the value of a ValueColor must be a number")
        rest = elems[1:]
        label = None
        if rest and rest[-1][0] == "str":
            label = rest[-1][1]
            rest = rest[:-1]
        if second == "color":
            if len(rest) == 1:
                c = color_json(rest[0])
            elif len(rest) == 3:
                c = color_json(("tuple", rest))
            else:
                raise ConvError("a ValueColor is a value followed by a color")
        else:
            if len(rest) != 1:
                raise ConvError("a ValueOpacity is a value followed by an opacity")
            c = unit_value(rest[0])
        out = [unit_value(value), c]
        if label is not None:
            out.append(label)
        return out
    if node[0] == "array":
        return [expr_json(e) for e in node[1]]
    if node[0] == "num":
        raise ConvError(f"{node[1]} alone is not a value with a {second}")
    return expr_json(node)


def unit_point_json(node):
    k = node[0]
    if k == "tuple":
        elems = node[1]
        if len(elems) not in (2, 3):
            raise ConvError("a UnitPoint has 2 or 3 coordinates")
        out = {"x": unit_value(elems[0]), "y": unit_value(elems[1])}
        if len(elems) == 3:
            out["z"] = unit_value(elems[2])
        return out
    if k == "inst":
        return inst_json(node, "unitPoint")
    if k == "array":
        return [unit_value(e) for e in node[1]]
    if k == "num":
        raise ConvError(f"a single number ({node[1]}) is not a point")
    return expr_json(node)


def to_json(node, ty):
    if node[0] == "id" and node[1].lower() == "null":
        return None
    if ty == "unitValue" or ty == "number":
        return unit_value(node)
    if ty == "unitPoint":
        return unit_point_json(node)
    if ty == "color":
        return color_json(node)
    if ty == "valueColor":
        return value_color_json(node, "color")
    if ty == "valueOpacity":
        return value_color_json(node, "opacity")
    if ty == "textAlignment":
        if node[0] == "tuple":
            return [e[1] for e in node[1]]
        return expr_json(node)
    if ty == "enum":
        if node[0] in ("id", "str"):
            return node[1]
        return expr_json(node)
    if ty == "dashPattern":
        if node[0] in ("tuple", "array"):
            return [unit_value(e) for e in node[1]]
        return expr_json(node)
    if isinstance(ty, tuple) and ty[0] == "array":
        if node[0] == "array":
            return [to_json(e, ty[1]) for e in node[1]]
        return expr_json(node)
    if (isinstance(ty, tuple) and ty[0] == "class") or ty == "graphic":
        if node[0] == "inst":
            return inst_json(node, ty)
        return expr_json(node)
    return expr_json(node)


def layer_eq(name):
    return {"op": "=", "args": [{"sysId": "dataLayer.id"}, name]}


def selector_json(rule):
    parts = []
    if rule["layers"]:
        ls = [layer_eq(n) for n in rule["layers"]]
        parts.append(ls[0] if len(ls) == 1 else {"op": "or", "args": ls})
    parts.extend(expr_json(e) for e in rule["selectors"])
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0]
    return {"op": "and", "args": parts}


def set_path_json(sym, path, value):
    """Write an assignment into a CartoSym-JSON symbolizer, with alter / index updates."""
    if len(path) == 1:
        sym[path[0]] = value
        return
    key = path[0]
    cur = sym.get(key)
    if not isinstance(cur, dict) or not cur.get("alter"):
        if key in sym and not (isinstance(cur, dict) and cur.get("alter")):
            # earlier full assignment in the same rule: update it in place
            target = sym[key]
            _apply_in_place(target, path[1:], value)
            return
        cur = {"alter": True}
        sym[key] = cur
    _set_alter(cur, path[1:], value)


def _apply_in_place(target, steps, value):
    kind, v = steps[0]
    if kind == "m":
        if len(steps) == 1:
            target[v] = value
        else:
            _apply_in_place(target.setdefault(v, {}), steps[1:], value)
    else:
        if len(steps) == 1:
            if v < len(target):
                target[v] = value
            elif v == len(target):
                target.append(value)
            else:
                raise ConvError("index beyond the end of the array")
        else:
            _apply_in_place(target[v], steps[1:], value)


def _set_alter(obj, steps, value):
    kind, v = steps[0]
    if kind == "m":
        if len(steps) == 1:
            obj[v] = value
            return
        nxt = steps[1]
        if nxt[0] == "i":
            arr = obj.get(v)
            if not isinstance(arr, list):
                arr = []
                obj[v] = arr
            if len(steps) == 2:
                arr.append({"index": nxt[1], "value": value})
            else:
                sub = {"alter": True}
                _set_alter_on(sub, steps[2:], value)
                arr.append({"index": nxt[1], "value": sub})
        else:
            child = obj.get(v)
            if not isinstance(child, dict):
                child = {"alter": True}
                obj[v] = child
            _set_alter(child, steps[1:], value)
    else:
        raise ConvError("unexpected index")


def _set_alter_on(obj, steps, value):
    _set_alter(obj, steps, value)


def rule_json(rule):
    out = {}
    if rule["name"] is not None:
        out["name"] = rule["name"]
    sel = selector_json(rule)
    if sel is not None:
        out["selector"] = sel
    if rule["assignments"]:
        sym = {}
        for path, node, ty in rule["assignments"]:
            set_path_json(sym, path, to_json(node, ty))
        out["symbolizer"] = sym
    if rule["nested"]:
        out["nestedRules"] = [rule_json(r) for r in rule["nested"]]
    return out


META = {"id": "id", "title": "title", "description": "description", "author": "authors", "keyword": "keywords",
        "geoDataClass": "geoDataClasses"}


def style_json(sheet):
    doc = {}
    if sheet["metadata"]:
        md = {}
        for k, v in sheet["metadata"]:
            key = META.get(k, k)
            if key in ("authors", "keywords", "geoDataClasses"):
                md.setdefault(key, []).append(v)
            else:
                md[key] = v
        doc["metadata"] = md
    if sheet["variables"]:
        doc["$variables"] = {n: expr_json(e) for n, e in sheet["variables"]}
    doc["stylingRules"] = [rule_json(r) for r in sheet["rules"]]
    return doc


def json_pointer(doc, ptr):
    cur = doc
    if ptr == "":
        return cur
    for part in ptr.lstrip("/").split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            i = int(part)
            if i >= len(cur):
                raise KeyError(ptr)
            cur = cur[i]
        elif isinstance(cur, dict):
            if part not in cur:
                raise KeyError(ptr)
            cur = cur[part]
        else:
            raise KeyError(ptr)
    return cur
