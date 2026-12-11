"""Resolve the Symbolizer that applies to one feature, following the draft.

- /req/core/rules: rules are considered in order; later selected rules override.
- /req/core/selector, /req/core/nested: nested rules apply only if the parent is selected.
- /req/core/instances, /req/json/partial-update, /req/json/array-element-update:
  objects with ``alter: true`` and ``{index, value}`` updates modify only part of a property.
- /req/core/default-values: unset properties take the defaults from clause 7.
- /req/parameter-values/expressions: expressions in property values are evaluated per feature.
- /req/parameter-values/null: an expression evaluating to NULL gives a value by the property's data type.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import warnings
from pathlib import Path
from typing import Any

from .evaluate import Context, EvaluationError, evaluate, matches_selector, to_text

DEFAULTS: dict[str, Any] = {
    "visibility": True,
    "opacity": 1,
    "zOrder": 1,
    "fill": {"color": "white", "opacity": 1},
    "stroke": {"color": "black", "opacity": 1, "width": {"px": 1}},
}


def _is_expression(v: Any) -> bool:
    return isinstance(v, dict) and ("op" in v or "property" in v or "sysId" in v or "variable" in v or "$ref" in v)


def _is_element_update(v: Any) -> bool:
    return isinstance(v, dict) and "index" in v and "value" in v and set(v) <= {"index", "value"}


def _merge(base: Any, update: Any) -> Any:
    """Apply *update* on top of *base*."""
    # An array of {index, value} updates, applied in order: for the same index the later one wins
    # (/req/json/array-element-update, the array form only since spec #285).
    if isinstance(update, list) and update and all(map(_is_element_update, update)):
        indexes = [u["index"] for u in update]
        repeated = sorted({i for i in indexes if indexes.count(i) > 1})
        if repeated:  # /rec/json/array-element-update-same-index
            warnings.warn(f"two updates in the same array have the same index: {repeated}", stacklevel=2)
        result = list(base) if isinstance(base, list) else []
        for u in update:
            while len(result) <= u["index"]:
                result.append(None)
            result[u["index"]] = _merge(result[u["index"]], u["value"])
        return result
    if isinstance(update, dict) and update.get("alter") and isinstance(base, dict):
        result = dict(base)
        for k, v in update.items():
            if k != "alter":
                result[k] = _merge(result.get(k), v)
        return result
    if isinstance(update, dict):
        return {k: v for k, v in update.items() if k != "alter"}
    # Not copied: nothing here changes *base* in place, and resolve() copies the result (_evaluate_values).
    return update


def references(obj: Any, ids: set[str] | frozenset[str]) -> set[str]:
    """The System Identifiers of *ids* that *obj* (an expression, a rule or a whole style) refers to."""
    found: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            if o.get("sysId") in ids:
                found.add(o["sysId"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return found


def _apply_rules(rules: list[dict], ctx: Context, sym: dict, watch: frozenset[str] = frozenset(),
                 tested: set[str] | None = None, inherited: frozenset[str] = frozenset()) -> None:
    for rule in rules or []:
        if not matches_selector(rule.get("selector"), ctx):
            continue
        # The System Identifiers of *watch* (the rendering passes) that this rule or a parent rule tests.
        here = inherited | frozenset(references(rule.get("selector"), watch)) if watch else inherited
        if tested is not None and here and rule.get("symbolizer"):
            tested.update(here)
        for key, value in (rule.get("symbolizer") or {}).items():
            sym[key] = _merge(sym.get(key), value)
        _apply_rules(rule.get("nestedRules"), ctx, sym, watch, tested, here)


# /req/parameter-values/null: the value of a property whose expression evaluates
# to NULL, by the data type of the property (table-parameter-values-null).
_COLOR_KEYS = {"color", "tint", "blackTint"}
_TEXT_KEYS = {"text", "face", "image", "uri"}
_ENUM_KEYS = {"hAlignment", "vAlignment", "type"}
_GRAPHIC_KEYS = {"marker", "label"}
# Spec NULL cells PR (#311, #219): `null`, drawing nothing for that coverage cell; not reported.
_CELL_KEYS = {"singleChannel", "colorChannels"}
_DROP = object()  # an enumeration: leave it unset, so its default applies


def _null_value(key: str | None) -> Any:
    if key in _GRAPHIC_KEYS or key in _CELL_KEYS:
        return None  # `null`, emptying its graphical elements, or drawing nothing for the cell
    if key == "visibility":
        return False
    if key in _COLOR_KEYS:
        return "black"
    if key in _TEXT_KEYS:
        return ""
    if key in _ENUM_KEYS:
        return _DROP
    return 0  # integer or real, such as stroke.width, opacity or zOrder


def _evaluate_values(v: Any, ctx: Context, key: str | None = None) -> Any:
    if _is_expression(v):
        try:
            result = evaluate(v, ctx)
        except EvaluationError:
            result = None
        # A property set to `null` directly is not an expression, so it stays null.
        if result is None and ctx.null_reports is not None and key not in _CELL_KEYS:
            ctx.null_reports.append((key, ctx.properties))  # /rec/parameter-values/report-null
        if result is None:
            if key == "text" and ctx.options.text_values == "as-text":
                return "<null>"  # #267: the `text` row of table-parameter-values-null
            return _null_value(key)
        # An object or array literal from the style: a copy, so the Symbolizer shares nothing with the style.
        return copy.deepcopy(result) if isinstance(result, (dict, list)) else result
    if key == "colorChannels" and isinstance(v, (dict, list)):
        return _color_channels(v, ctx)
    if isinstance(v, dict):
        items = {k: _evaluate_values(x, ctx, k) for k, x in v.items()}
        if ctx.options.text_values == "as-text" and items.get("text") is not None:
            items["text"] = to_text(items["text"])  # #267: /req/core/text-conversion
        return {k: x for k, x in items.items() if x is not _DROP}
    if isinstance(v, list):
        return [_evaluate_values(x, ctx, key) for x in v]
    return v


def _color_channels(v: dict | list, ctx: Context) -> Any:
    """`colorChannels` as {r, g, b} or [r, g, b]: `null` when all three evaluate to NULL (NULL cells PR), else
    a NULL component is 0, as any other number (table-parameter-values-null), and is not reported."""
    parts = list(v.values()) if isinstance(v, dict) else list(v)
    values = []
    for x in parts:
        if _is_expression(x):
            try:
                x = evaluate(x, ctx)
            except EvaluationError:
                x = None
        values.append(x)
    if len(values) == 3 and all(x is None for x in values):
        return None
    values = [0 if x is None else x for x in values]
    return dict(zip(v, values)) if isinstance(v, dict) else values



def load(path: str | Path) -> dict:
    """Read a CartoSym-JSON style, resolving `$include` (/req/json/include).

    Rules of included style sheets come before the including file's rules;
    `$variables` of the including file override those of included ones, and so
    do its `$variableControls` (spec #273, #276).
    """
    path = Path(path)
    style = json.loads(path.read_text(encoding="utf-8"))
    includes = style.pop("$include", None) or []
    if isinstance(includes, str):
        includes = [includes]
    rules: list = []
    variables: dict = {}
    controls: dict = {}
    for inc in includes:
        base = load(path.parent / inc)
        rules += base.get("stylingRules", [])
        variables.update(base.get("$variables", {}))
        controls.update(base.get("$variableControls", {}))
    variables.update(style.get("$variables", {}))
    controls.update(style.get("$variableControls", {}))
    style["stylingRules"] = rules + style.get("stylingRules", [])
    if variables:
        style["$variables"] = variables
    if controls:
        style["$variableControls"] = controls
    return style


def resolve(style: dict, ctx: Context, watch: frozenset[str] = frozenset(), tested: set[str] | None = None) -> dict:
    """Return the resolved symbolizer for the feature described by *ctx*.

    With *watch* and *tested*, adds to *tested* the identifiers of *watch* tested by a selected rule (or one of
    its parents) that sets Symbolizer properties: render() draws a feature in a pass other than 0 only then.
    """
    if style.get("$variables"):
        ctx = dataclasses.replace(ctx, definitions=style["$variables"])
    sym: dict[str, Any] = {}
    _apply_rules(style.get("stylingRules", []), ctx, sym, watch, tested)
    resolved = dict(DEFAULTS)  # _evaluate_values copies the values below
    if ctx.options.default_marker == "dot":
        resolved["marker"] = {"elements": [{"type": "Dot", "stroke": {"width": {"px": 10}, "color": "white"}}]}
    for key, value in sym.items():
        if isinstance(value, dict) and isinstance(resolved.get(key), dict):
            resolved[key] = {**resolved[key], **value}
        else:
            resolved[key] = value
    return _evaluate_values(resolved, ctx)
