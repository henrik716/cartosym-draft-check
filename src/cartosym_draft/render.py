"""Render vector features to SVG following the draft requirements.

Supports the Part 1 vector capabilities: fill (color, opacity, hatch, stipple,
dot pattern), stroke (color, width, opacity, dashPattern, casing, center),
markers (Dot, Text with font outline, Image), labels (priority, collision,
repetition along lines), coverages (see :mod:`.coverage`), Part 2 gradient
fills, and Symbolizer visibility, opacity and zOrder.
"""

from __future__ import annotations

import base64
import functools
import html
import io
import itertools
import math
import random
import re
import urllib.parse
from dataclasses import dataclass, field, replace
from typing import Any

from .cascade import _merge, references, resolve
from .coverage import Grid, parse_color, portray
from .evaluate import Context, matches_selector
from .options import Options

MM_PER_PX = 0.28  # standard display pixel (OGC API - Maps, SE)

# /req/stipple-fills/stipple: the named stipples (spec #301, Jérôme Dec 7: his masks, with light and heavy of two
# alternating rows so that they draw no 45° lines). Rows top first, repeated down to the 32nd row.
_STIPPLE_ROWS = {
    "faint": [0x01010101, 0x08080808, 0x40404040, 0x02020202, 0x10101010, 0x80808080, 0x04040404, 0x20202020],
    "light": [0x88888888, 0x22222222],
    "medium": [0x55555555, 0xAAAAAAAA],
    "dense": [0x57575757, 0xBABABABA, 0xD5D5D5D5, 0xAEAEAEAE, 0x75757575, 0xABABABAB, 0x5D5D5D5D, 0xEAEAEAEA],
    "heavy": [0x77777777, 0xDDDDDDDD],
    "veryHeavy": [0x7F7F7F7F, 0xFBFBFBFB, 0xDFDFDFDF, 0xFEFEFEFE, 0xF7F7F7F7, 0xBFBFBFBF, 0xFDFDFDFD, 0xEFEFEFEF],
}
STIPPLES = {name: [rows[r % len(rows)] for r in range(32)] for name, rows in _STIPPLE_ROWS.items()}


@dataclass
class Layer:
    id: str
    features: list[dict] = field(default_factory=list)  # GeoJSON features
    type: str = "vector"
    grid: Grid | None = None  # for type "coverage"


@dataclass
class View:
    bbox: tuple[float, float, float, float]  # minx, miny, maxx, maxy in metres
    width: int = 300
    height: int = 200
    background: str = "#f4f1ea"
    system: dict[str, Any] = field(default_factory=dict)
    # /req/variables/definition: values the application sets at run time, overriding the style's definitions.
    variables: dict[str, Any] = field(default_factory=dict)

    @property
    def px_per_m(self) -> float:
        return self.width / (self.bbox[2] - self.bbox[0])

    @property
    def scale_denominator(self) -> float:
        return 1000 / (MM_PER_PX * self.px_per_m)

    def xy(self, x: float, y: float) -> tuple[float, float]:
        return ((x - self.bbox[0]) * self.px_per_m, (self.bbox[3] - y) * self.px_per_m)


# featureType.type for a Layer.type: a coverage layer is `gridCell` since the featureType rename (#296).
_FEATURE_TYPE_KIND = {"coverage": "gridCell"}

def to_px(value: Any, view: View, default: float = 0) -> float:
    """Resolve a uom-qualified value (/req/vector/units) to pixels."""
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict) and len(value) == 1:
        unit, v = next(iter(value.items()))
        factor = {"px": 1, "m": view.px_per_m, "ft": 0.3048 * view.px_per_m, "mm": 1 / MM_PER_PX,
                  "pt": 25.4 / 72 / MM_PER_PX, "inch": 25.4 / MM_PER_PX, "in": 25.4 / MM_PER_PX,
                  "cm": 10 / MM_PER_PX}.get(unit)
        if factor is not None:
            return float(v) * factor
    return default


def color(c: Any) -> str:
    if isinstance(c, dict) and {"r", "g", "b"} <= set(c):
        return f"rgb({c['r']},{c['g']},{c['b']})"
    if isinstance(c, (list, tuple)) and len(c) == 3:
        return f"rgb({c[0]},{c[1]},{c[2]})"
    return str(c) if c is not None else "none"


class _Svg:
    # Shared across renders: ids must stay unique when several SVGs are
    # inlined in one HTML page, or url(#id) resolves to the first SVG's defs.
    _ids = itertools.count(1)

    def __init__(self, view: View):
        self.view = view
        self.defs: list[str] = []
        self.body: list[str] = []
        # The casings (with casing_pass == "all-first") and center lines of the feature being painted;
        # render() draws them for all features of a zOrder at once.
        self.casings: list[str] = []
        self.centers: list[str] = []

    def new_id(self, prefix: str) -> str:
        return f"{prefix}{next(self._ids)}"

    def text(self) -> str:
        v = self.view
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{v.width}" height="{v.height}" '
            f'viewBox="0 0 {v.width} {v.height}"><defs>{"".join(self.defs)}</defs>'
            f'<rect width="100%" height="100%" fill="{v.background}"/>{"".join(self.body)}</svg>'
        )


def _rings_path(rings: list, view: View) -> str:
    parts = []
    for ring in rings:
        pts = [view.xy(*p[:2]) for p in ring]
        parts.append("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z")
    return " ".join(parts)


def _line_path(coords: list, view: View) -> str:
    pts = [view.xy(*p[:2]) for p in coords]
    return "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts)


def _parts(geom: dict) -> tuple[list, list, list]:
    """Split a geometry into (points, lines, polygons)."""
    t, c = geom["type"], geom.get("coordinates")
    if t == "Point":
        return [c], [], []
    if t == "MultiPoint":
        return list(c), [], []
    if t == "LineString":
        return [], [c], []
    if t == "MultiLineString":
        return [], list(c), []
    if t == "Polygon":
        return [], [], [c]
    if t == "MultiPolygon":
        return [], [], list(c)
    if t == "GeometryCollection":
        pts, lns, pls = [], [], []
        for g in geom["geometries"]:
            a, b, d = _parts(g)
            pts += a
            lns += b
            pls += d
        return pts, lns, pls
    return [], [], []


def _centroid(rings: list) -> tuple[float, float]:
    ring = rings[0]
    a = cx = cy = 0.0
    for (x0, y0, *_), (x1, y1, *_) in zip(ring, ring[1:]):
        f = x0 * y1 - x1 * y0
        a += f
        cx += (x0 + x1) * f
        cy += (y0 + y1) * f
    if a == 0:
        return ring[0][0], ring[0][1]
    return cx / (3 * a), cy / (3 * a)


def _inside(rings: list, x: float, y: float) -> bool:
    """Even-odd test of (x, y) against all the rings of a polygon (the holes are outside)."""
    n = False
    for ring in rings:
        pts = [p[:2] for p in ring]
        if len(pts) > 1 and pts[0] != pts[-1]:
            pts.append(pts[0])
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                n = not n
    return n


def _scan_interval(rings: list, y: float) -> tuple[float, float] | None:
    """The widest interval inside the polygon along the horizontal line at *y*."""
    xs = []
    for ring in rings:
        pts = [p[:2] for p in ring]
        if len(pts) > 1 and pts[0] != pts[-1]:
            pts.append(pts[0])
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if (y0 > y) != (y1 > y):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    xs.sort()
    spans = [(a, b) for a, b in zip(xs[0::2], xs[1::2]) if b > a]
    return max(spans, key=lambda s: s[1] - s[0]) if spans else None


def _inside_point(rings: list) -> tuple[float, float]:
    """A point inside the polygon (/req/vector/marker, centroids): its centroid where that lies inside the polygon
    and outside its holes, otherwise the middle of the widest interval of a horizontal line through the polygon."""
    cx, cy = _centroid(rings)
    if _inside(rings, cx, cy):
        return cx, cy
    ys = [p[1] for ring in rings for p in ring]
    lo, hi = min(ys), max(ys)
    for y in (cy, (lo + hi) / 2, *(lo + (hi - lo) * f for f in (0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.1, 0.9))):
        span = _scan_interval(rings, y)
        if span:
            return (span[0] + span[1]) / 2, y
    return cx, cy


# ----------------------------------------------------------------- fills

def _fill_paint(svg: _Svg, fill: dict, path: str, opacity_mul: float, opts: Options) -> list[str]:
    view = svg.view
    out = []
    fc = color(fill.get("color"))
    fo = float(fill.get("opacity", 1)) * opacity_mul
    hatch, stipple, dots = fill.get("hatch"), fill.get("stipple"), fill.get("dotpattern")
    random_dots = fill.get("randomDots")
    if isinstance(stipple, dict):  # before spec #184: /req/stipples/ratio, now /req/random-dot-fills/density
        random_dots, stipple = {"density": stipple.get("ratio", 0.5)}, None
    gradient = fill.get("gradient")

    if gradient:  # Part 2 /req/gradients/*
        out += _gradient_paint(svg, gradient, path, fo, opts)
        return out

    # An empty object ({}) means "with default values", so test for presence.
    if hatch is None and stipple is None and dots is None and random_dots is None:
        out.append(f'<path d="{path}" fill="{fc}" fill-opacity="{fo:g}" fill-rule="evenodd"/>')
        return out

    clip = svg.new_id("clip")
    svg.defs.append(f'<clipPath id="{clip}"><path d="{path}" fill-rule="evenodd"/></clipPath>')

    if hatch is not None:  # /req/hatches/*: defaults 1 px, 45 degrees, 10 px
        w = to_px(hatch.get("width"), view, 1)
        d = to_px(hatch.get("distance"), view, 10)
        angle = float(hatch.get("angle", 45))
        rot = angle if opts.hatch_angle == "clockwise" else -angle
        pid = svg.new_id("hatch")
        svg.defs.append(
            f'<pattern id="{pid}" width="{d:g}" height="{d:g}" patternUnits="userSpaceOnUse" '
            # One line centred on the tile edge (half at the top, half at the bottom), so a line passes
            # through the map's origin: the pattern's phase is not stated, and this is what the three
            # independent renderers chose.
            f'patternTransform="rotate({rot:g})"><g stroke="{fc}" stroke-width="{w:g}">'
            f'<line x1="0" y1="0" x2="{d:g}" y2="0"/><line x1="0" y1="{d:g}" x2="{d:g}" y2="{d:g}"/></g></pattern>'
        )
        out.append(f'<path d="{path}" fill="url(#{pid})" fill-opacity="{fo:g}" fill-rule="evenodd"/>')

    # How a random dot or dot-pattern dot looks was not defined before spec #184 (#84): either small
    # dots in the fill color, or the Dot class defaults (white, 10 px).
    dot_defaults = opts.dots == "dot-defaults"
    dot_color = "white" if dot_defaults else fc
    dot_size = 10.0 if dot_defaults else 1.0

    if stipple is not None:  # /req/stipple-fills/stipple: a 32 x 32 bitmask, top row first, leftmost bit = MSB
        # Where the mask is anchored is left to the Renderer: here at the top left corner of the map.
        if isinstance(stipple, str):  # a named stipple
            stipple = STIPPLES[stipple]
        pid = svg.new_id("stipple")
        rects = "".join(f'<rect x="{x}" y="{y}" width="1" height="1"/>'
                        for y, row in enumerate(stipple[:32]) for x in range(32) if int(row) >> (31 - x) & 1)
        svg.defs.append(f'<pattern id="{pid}" width="32" height="32" patternUnits="userSpaceOnUse">'
                        f'<g fill="{fc}" shape-rendering="crispEdges">{rects}</g></pattern>')
        out.append(f'<path d="{path}" fill="url(#{pid})" fill-opacity="{fo:g}" fill-rule="evenodd"/>')

    if random_dots is not None:  # /req/random-dot-fills/density: fraction of the area covered by dots
        ratio = float(random_dots.get("density", 0.5))
        rng = random.Random(42)
        n = int(ratio * view.width * view.height / (dot_size * dot_size))
        if dot_defaults:
            r = dot_size / 2
            dots_svg = "".join(
                f'<circle cx="{rng.uniform(0, view.width):.1f}" cy="{rng.uniform(0, view.height):.1f}" r="{r:g}"/>'
                for _ in range(n)
            )
        else:
            # Distinct pixels, so that the dots cover the `ratio` fraction of the area.
            cells = rng.sample(range(view.width * view.height), min(n, view.width * view.height))
            dots_svg = "".join(f'<rect x="{i % view.width}" y="{i // view.width}" width="1" height="1"/>'
                               for i in cells)
        out.append(f'<g clip-path="url(#{clip})" fill="{dot_color}" fill-opacity="{fo:g}">{dots_svg}</g>')

    if dots is not None:  # /req/dot-patterns/distance
        dist = dots.get("distance") or {}
        if isinstance(dist, list):
            dist = {"horizontal": dist[0], "vertical": dist[1]}
        dx = to_px(dist.get("horizontal"), view, 8)
        dy = to_px(dist.get("vertical"), view, 8)
        pid = svg.new_id("dots")
        r = dot_size / 2 if dot_defaults else 1.0  # /req/dot-patterns/dotpattern: 2 pixels across
        svg.defs.append(
            f'<pattern id="{pid}" width="{dx:g}" height="{dy:g}" patternUnits="userSpaceOnUse">'
            f'<circle cx="{dx / 2:g}" cy="{dy / 2:g}" r="{r:g}" fill="{dot_color}"/></pattern>'
        )
        out.append(f'<path d="{path}" fill="url(#{pid})" fill-opacity="{fo:g}" fill-rule="evenodd"/>')
    return out


def _path_bbox(path: str) -> tuple[float, float, float, float]:
    nums = [float(v) for v in path.replace("M", " ").replace("L", " ").replace("Z", " ").replace(",", " ").split()]
    xs, ys = nums[0::2], nums[1::2]
    return min(xs), min(ys), max(xs), max(ys)


def _gradient_paint(svg: _Svg, g: dict, path: str, fo: float, opts: Options) -> list[str]:
    """Part 2 gradient fill. Angle convention and reference frame are options."""
    view = svg.view
    if opts.gradient_frame == "feature":
        x0, y0, x1, y1 = _path_bbox(path)
    else:
        x0, y0, x1, y1 = 0.0, 0.0, float(view.width), float(view.height)
    w, h = x1 - x0, y1 - y0
    keys = g.get("keys") or []
    n = len(keys)
    stops = []
    for i, k in enumerate(keys):
        pct = k.get("percent", i / (n - 1) if n > 1 else 0)
        stops.append((float(pct), color(k.get("color")), float(k.get("opacity", 1))))
    stops_svg = "".join(f'<stop offset="{p:g}" stop-color="{c}" stop-opacity="{o:g}"/>' for p, c, o in stops)
    pos = g.get("position") or [0.5, 0.5]
    cx, cy = x0 + float(pos[0]) * w, y0 + float(pos[1]) * h
    size = float(g.get("size", 1))
    kind = g.get("type", "linear")
    angle = math.radians(float(g.get("angle", 0)))
    if opts.gradient_angle == "css":  # 0 = towards the top, clockwise
        dx, dy = math.sin(angle), -math.cos(angle)
    else:  # 0 = towards the right, counter-clockwise (screen y is down)
        dx, dy = math.cos(angle), -math.sin(angle)
    gid = svg.new_id("grad")

    if kind == "conic":  # no SVG primitive: wedges around the centre
        r = math.hypot(w, h)
        start = math.atan2(dy, dx)
        wedges = []
        for i in range(72):
            t0, t1 = i / 72, (i + 1) / 72
            a0, a1 = start + t0 * 2 * math.pi, start + t1 * 2 * math.pi
            c = _interp_stop(stops, (t0 + t1) / 2)
            wedges.append(f'<path d="M{cx:.1f},{cy:.1f} L{cx + r * math.cos(a0):.1f},{cy + r * math.sin(a0):.1f} '
                          f'L{cx + r * math.cos(a1):.1f},{cy + r * math.sin(a1):.1f} Z" fill="{c}" '
                          f'stroke="{c}" stroke-width="1"/>')  # the stroke hides antialiasing seams
        clip = svg.new_id("clip")
        svg.defs.append(f'<clipPath id="{clip}"><path d="{path}" fill-rule="evenodd"/></clipPath>')
        return [f'<g clip-path="url(#{clip})" opacity="{fo:g}">{"".join(wedges)}</g>']

    if kind == "radial":
        rad = size * max(w, h) / 2
        svg.defs.append(f'<radialGradient id="{gid}" gradientUnits="userSpaceOnUse" cx="{cx:.1f}" cy="{cy:.1f}" '
                        f'r="{rad:.1f}">{stops_svg}</radialGradient>')
    else:  # linear, or repeating (a linear gradient repeated every size)
        half = size * (abs(dx) * w + abs(dy) * h) / 2
        spread = ' spreadMethod="repeat"' if kind == "repeating" else ""
        if kind == "repeating":
            half = size * (abs(dx) * w + abs(dy) * h) / 2 / 4  # four repetitions across the frame
        svg.defs.append(f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse"{spread} '
                        f'x1="{cx - dx * half:.1f}" y1="{cy - dy * half:.1f}" '
                        f'x2="{cx + dx * half:.1f}" y2="{cy + dy * half:.1f}">{stops_svg}</linearGradient>')
    return [f'<path d="{path}" fill="url(#{gid})" fill-opacity="{fo:g}" fill-rule="evenodd"/>']


def _interp_stop(stops: list[tuple[float, str, float]], t: float) -> str:
    """Color at position t between gradient stops."""
    pts = [(p, parse_color(c) or (0.0, 0.0, 0.0)) for p, c, _ in stops]
    if not pts:
        return "none"
    if t <= pts[0][0]:
        rgb = pts[0][1]
    elif t >= pts[-1][0]:
        rgb = pts[-1][1]
    else:
        (p0, c0), (p1, c1) = next((a, b) for a, b in zip(pts, pts[1:]) if a[0] <= t <= b[0])
        f = (t - p0) / (p1 - p0) if p1 > p0 else 0
        rgb = tuple(a + (b - a) * f for a, b in zip(c0, c1))
    return "rgb({},{},{})".format(*(round(v * 255) for v in rgb))


# ---------------------------------------------------------------- strokes

def _stroke_paint(svg: _Svg, stroke: dict, path: str, opacity_mul: float, opts: Options) -> list[str]:
    view = svg.view
    w = to_px(stroke.get("width"), view, 1)
    # /req/vector/stroke: round joins (#192, #193); a width of 0 or less draws nothing.
    # /req/vector/stroke-cap (SWG 2026-12-04, #233): `cap` is butt, round or square, round by default;
    # a casing or center line without its own `cap` takes the main stroke's.
    def cap_of(st: dict, default: str) -> str:
        c = st.get("cap")
        return c if c in ("butt", "round", "square") else default

    main_cap = cap_of(stroke, "round")

    def one(st: dict, width: float, dash: str = "") -> str:
        o = float(st.get("opacity", 1)) * opacity_mul
        return (f'<path d="{path}" fill="none" stroke-linejoin="round" '
                f'stroke-linecap="{cap_of(st, main_cap)}" stroke="{color(st.get("color"))}" '
                f'stroke-width="{width:g}" stroke-opacity="{o:g}"{dash}/>')

    dash = ""
    if stroke.get("dashPattern"):
        # /req/dashes/dash-pattern: lengths are UnitValues, in pixels unless
        # qualified. /per/dashes/dash-pattern-units: `pc` is percent of the
        # stroke width. The "stroke-width" option reads plain numbers as
        # multiples of the width, as MapLibre does.
        k = w if opts.dash_units == "stroke-width" else 1

        def length(v) -> float:
            if isinstance(v, dict) and set(v) == {"pc"}:
                return float(v["pc"]) / 100 * w
            return to_px(v, view, 0) * (k if isinstance(v, (int, float)) else 1)

        offset = length(stroke.get("dashOffset") or 0)
        dash = f' stroke-dasharray="{" ".join(f"{length(v):g}" for v in stroke["dashPattern"])}" stroke-dashoffset="{offset:g}"'

    main = one(stroke, w, dash) if w > 0 else None
    casing = stroke.get("casing")
    out: list[str] = []
    casing_svg = None
    # /req/core/default-values: casing and center lines have a width of 0 (none) unless one is set.
    if casing and to_px(casing.get("width"), view, 0) > 0:
        if opts.casing_width == "extra":
            cw = w + 2 * to_px(casing.get("width"), view, 0)
        else:
            cw = to_px(casing.get("width"), view, 0)
        casing_svg = one(casing, cw)
    if casing_svg and opts.casing == "below":
        if opts.casing_pass == "all-first":
            svg.casings.append(casing_svg)
        else:
            out.append(casing_svg)
    if main:
        out.append(main)
    if casing_svg and opts.casing == "above":
        out.append(casing_svg)
    center = stroke.get("center") or stroke.get("centerLine")
    if center and to_px(center.get("width"), view, 0) > 0:
        # /req/casing/center: the center lines of all features with the same zOrder go on top of
        # the main strokes of all those features.
        svg.centers.append(one(center, to_px(center.get("width"), view, 0)))
    return out


# ---------------------------------------------------------------- markers

def _text_anchor(el: dict) -> str:
    """SVG text-anchor for a Text graphic's horizontal alignment (left by default, /req/vector/text)."""
    align = el.get("alignment") or {}
    if isinstance(align, list):
        h = align[0] if align else "left"
    else:
        h = align.get("horizontal", "left") if align else "left"
    return {"left": "start", "right": "end"}.get(h, "middle")


def _text(el: dict, x: float, y: float, view: View, opacity_mul: float, opts: Options) -> str:
    return f'<text x="{x:.2f}" y="{y:.2f}" {_text_style(el, view, opacity_mul, opts)}>' \
           f'{html.escape(str(el.get("text", "")))}</text>'


def _font_size(font: dict, view: View, opts: Options) -> float:
    """A font `size` in pixels: a number without a unit is in points or pixels (Options.font_size_unit)."""
    size = font.get("size")
    default = to_px(DEFAULT_FONT["size"], view)
    return to_px({opts.font_size_unit: size} if isinstance(size, (int, float)) else size, view, default)


DEFAULT_FONT = {"size": {"pt": 12.0}}  # /req/vector/font-inheritance: the default font (spec PR #261)


def _font_in_effect(own: Any, parent: dict, view: View, opts: Options) -> dict:
    """The font *parent* with the properties *own* sets (/req/vector/font-inheritance), its `size` in pixels:
    a size in `em` is relative to the parent's size."""
    font = dict(parent)
    if isinstance(own, dict):
        for k, v in own.items():
            if k == "size":
                em = parent["size"]["px"]
                if isinstance(v, dict) and set(v) == {"em"} and isinstance(v["em"], (int, float)):
                    font["size"] = {"px": float(v["em"]) * em}
                else:
                    font["size"] = {"px": _font_size({"size": v}, view, opts) if v is not None else em}
            else:
                font[k] = v
    return font


def _em_to_px(value: Any, em: float) -> Any:
    """*value* with each length in `em` turned into pixels."""
    if isinstance(value, dict):
        if set(value) == {"em"} and isinstance(value["em"], (int, float)):
            return {"px": float(value["em"]) * em}
        return {k: _em_to_px(v, em) for k, v in value.items()}
    if isinstance(value, list):
        return [_em_to_px(v, em) for v in value]
    return value


def _with_fonts(graphic: Any, parent: dict, view: View, opts: Options) -> Any:
    """A copy of a Graphic or MultiGraphic where each Text has its whole font and lengths in `em` are in pixels
    (/req/vector/font-inheritance): a Text and a MultiGraphic take their own font, other Graphics the font of the
    MultiGraphic they are in."""
    if not isinstance(graphic, dict):
        return graphic
    has_font = "elements" in graphic or graphic.get("type", "Text" if "text" in graphic else None) == "Text"
    font = _font_in_effect(graphic.get("font"), parent, view, opts) if has_font else parent
    em = font["size"]["px"]
    out = {k: _em_to_px(v, em) for k, v in graphic.items() if k not in ("elements", "font")}
    if "elements" in graphic:
        elements = graphic["elements"]
        out["elements"] = [_with_fonts(el, font, view, opts) for el in elements] \
            if isinstance(elements, list) else elements
        if "font" in graphic:
            out["font"] = font
    elif has_font:
        out["font"] = _em_to_px(font, em)  # a FontOutline `size` in em scales with the text
    return out


def _weight(font: dict) -> str:
    """The Font `weight` (normal, bold or a number 1..1000) as an SVG font-weight; the earlier boolean
    `bold` is read where `weight` is absent."""
    w = font.get("weight")
    if w is None:
        return "bold" if font.get("bold") else "normal"
    if isinstance(w, bool):
        return "normal"
    if isinstance(w, (int, float)):
        return str(int(round(w)))
    return str(w) if w in ("normal", "bold") else "normal"


def _style(font: dict) -> str:
    """The Font `style` (normal, italic or oblique) as an SVG font-style; the earlier boolean `italic`
    is read where `style` is absent."""
    st = font.get("style")
    if st is None:
        return "italic" if font.get("italic") else "normal"
    return str(st) if st in ("normal", "italic", "oblique") else "normal"


def _is_bold(font: dict) -> bool:
    """Whether the bold face draws: weight above 500 (CSS Fonts 4 matching with regular and bold faces)."""
    w = _weight(font)
    return w == "bold" or (w.isdigit() and int(w) > 500)


def _text_style(el: dict, view: View, opacity_mul: float, opts: Options) -> str:
    """The attributes of a Text graphic's <text>, other than its position."""
    font = el.get("font") or {}
    size = _font_size(font, view, opts)
    anchor = _text_anchor(el)
    align = el.get("alignment") or {}
    v = (align[1] if len(align) > 1 else "top") if isinstance(align, list) else align.get("vertical", "top")
    baseline = {"top": "hanging", "baseline": "alphabetic", "bottom": "text-after-edge"}.get(v, "middle")
    style = (f'font-family="{html.escape(str(font.get("face", "sans-serif")))}" font-size="{size:g}" '
             f'font-weight="{_weight(font)}" '
             f'font-style="{_style(font)}" text-anchor="{anchor}" '
             f'dominant-baseline="{baseline}"')
    fo = float(font.get("opacity", 1)) * opacity_mul
    outline = font.get("outline")
    paint = ""
    if outline:
        ow = to_px(outline.get("size", outline.get("width")), view, 2)
        oo = float(outline.get("opacity", 1)) * opacity_mul
        order = "stroke" if opts.font_outline == "below" else "fill"
        paint = (f' stroke="{color(outline.get("color", "white"))}" stroke-width="{2 * ow:g}" '
                 f'stroke-opacity="{oo:g}" stroke-linejoin="round" paint-order="{order}"')
    return f'{style} fill="{color(font.get("color", "black"))}" fill-opacity="{fo:g}"{paint}'


def _offset(el: dict, view: View) -> tuple[float, float]:
    pos = el.get("position")
    # /req/vector/graphics: a positive y is downwards, as screen coordinates (#192).
    if isinstance(pos, list) and len(pos) == 2:
        return to_px(pos[0], view), to_px(pos[1], view)
    if isinstance(pos, dict):
        return to_px(pos.get("x"), view), to_px(pos.get("y"), view)
    return 0.0, 0.0


@functools.lru_cache(maxsize=256)
def _own_size(href: str) -> tuple[float, float] | None:
    """The image's own size in pixels (/req/vector/image): its pixels, or for an SVG image its `width` and
    `height` (else its viewBox); None where the file can't be read."""
    try:
        if href.startswith("data:"):
            head, _, body = href.partition(",")
            data = base64.b64decode(body) if head.endswith(";base64") else urllib.parse.unquote(body).encode()
        else:
            with open(href, "rb") as f:
                data = f.read()
    except (OSError, ValueError):
        return None
    if data.lstrip()[:1] == b"<":
        root = re.search(rb"<svg\b[^>]*>", data)
        if not root:
            return None
        w = re.search(rb'\swidth="\s*([\d.]+)\s*(px)?\s*"', root.group(0))
        h = re.search(rb'\sheight="\s*([\d.]+)\s*(px)?\s*"', root.group(0))
        if w and h:
            return float(w.group(1)), float(h.group(1))
        box = re.search(rb'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', root.group(0))
        return (float(box.group(1)), float(box.group(2))) if box else None
    try:
        from PIL import Image as PILImage
        width, height = PILImage.open(io.BytesIO(data)).size
        return float(width), float(height)
    except Exception:  # noqa: BLE001 - no Pillow, or not an image it reads
        return None


def _image_href(el: dict) -> Any:
    img = el.get("image")
    return img.get("uri") if isinstance(img, dict) else img


def _image_size(el: dict, view: View) -> tuple[float, float, float, float]:
    """(width, height) of an Image as drawn and (width, height) of the image file, in pixels (/req/vector/image):
    a single `size` value sets both, a point sets the width (x) and the height (y), and if only one of them is
    set, the other follows the aspect ratio; without a `size`, the image's own size (24 px where unknown)."""
    href = _image_href(el)
    ow, oh = (_own_size(href) if isinstance(href, str) else None) or (24.0, 24.0)
    if ow <= 0 or oh <= 0:
        ow = oh = 24.0
    size = el.get("size")
    if isinstance(size, list) and len(size) >= 2:
        x, y = size[0], size[1]
    elif isinstance(size, dict) and set(size) & {"x", "y"}:
        x, y = size.get("x"), size.get("y")
    else:
        x = y = size
    w = to_px(x, view) if x is not None else None
    h = to_px(y, view) if y is not None else None
    if w is None and h is None:
        return ow, oh, ow, oh
    if w is None:
        w = h * ow / oh
    if h is None:
        h = w * oh / ow
    return w, h, ow, oh


def _hotspot(value: Any, w: float, h: float, view: View, own: tuple[float, float] | None = None) \
        -> tuple[float, float] | None:
    """An Image hotSpot as fractions of the image size: `pc` is a percentage, other units are lengths
    from the top left corner, and plain numbers are pixels of the image file, *own* (/req/vector/image, #192)."""
    if value is None:
        return None
    if isinstance(value, dict):
        value = [value.get("x", 0), value.get("y", 0)]
    out = []
    for v, size, file_size in zip(value, (w, h), own or (w, h)):
        if isinstance(v, dict) and set(v) == {"pc"}:
            out.append(float(v["pc"]) / 100)
        elif isinstance(v, dict):
            out.append(to_px(v, view) / size if size else 0.0)
        else:
            out.append(float(v) / file_size if file_size else 0.0)
    return out[0], out[1]


def _marker_paint(marker: dict, x: float, y: float, view: View, opacity_mul: float, opts: Options) -> list[str]:
    out = []
    mo = float(marker.get("opacity", 1))
    for el in marker.get("elements") or []:
        if not isinstance(el, dict):
            continue
        ox, oy = _offset(el, view)
        px, py = x + ox, y + oy
        kind = el.get("type", "Dot")
        if kind == "Dot":  # /req/vector/dot
            size = to_px(el.get("size", (el.get("stroke") or {}).get("width")), view, 10)
            c = el.get("color", (el.get("stroke") or {}).get("color", "white"))
            if size <= 0:
                continue  # /req/vector/dot: nothing for a size of 0 or less
            out.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{size / 2:g}" fill="{color(c)}" '
                       f'fill-opacity="{mo * opacity_mul:g}"/>')
        elif kind == "Text":  # /req/vector/text, /req/font-outlines/*
            out.append(_text(el, px, py, view, mo * opacity_mul, opts))
        elif kind == "Image":  # /req/vector/image
            w, h, ow, oh = _image_size(el, view)
            hx, hy = _hotspot(el.get("hotSpot"), w, h, view, (ow, oh)) or opts.image_hotspot
            href = _image_href(el)
            # tint × v + blackTint × (1 − v) per channel; the defaults (white, black) leave the image unchanged.
            tint = parse_color(el.get("tint")) or (1.0, 1.0, 1.0)
            black = parse_color(el.get("blackTint")) or (0.0, 0.0, 0.0)
            filt = ""
            threshold = float(el.get("alphaThreshold") or 0)
            if threshold > 0:  # /per/vector/image-alpha-test: an alpha test, kept pixels become opaque
                steps = 100
                table = " ".join("0" if i / steps < threshold else "1" for i in range(steps + 1))
                aid = f"alpha{round(threshold * 1000)}"
                out.append(f'<filter id="{aid}"><feComponentTransfer><feFuncA type="discrete" '
                           f'tableValues="{table}"/></feComponentTransfer></filter>')
            if (tint, black) != ((1.0, 1.0, 1.0), (0.0, 0.0, 0.0)):
                # Same colors give the same filter, so a repeated id is harmless.
                fid = "tint" + "".join(f"{round(c * 255):02x}" for c in (*tint, *black))
                rows = [" ".join(f"{t - b:g}" if j == i else "0" for j in range(4)) + f" {b:g}"
                        for i, (t, b) in enumerate(zip(tint, black))]
                out.append(f'<filter id="{fid}" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" '
                           f'values="{" ".join(rows)} 0 0 0 1 0"/></filter>')
                filt = f' filter="url(#{fid})"'
            img = (f'<image href="{html.escape(str(href))}" x="{px - hx * w:.2f}" y="{py - hy * h:.2f}" '
                   f'width="{w:g}" height="{h:g}" opacity="{mo * opacity_mul:g}"{filt}/>')
            if threshold > 0:
                img = f'<g filter="url(#{aid})">{img}</g>'
            out.append(img)
    return out


def _rule_key(style: dict, ctx: Context, feature_passes: list[int]) -> int:
    """#357, rule_order "rules": which rules select the feature (or coverage) of *ctx* in its visualization pass,
    as a number with bit i set for rule i, taking the rules in the order written, each nested rule after its
    parent. Sorting by it is the same as letting each rule in turn move the features it selects to the end, keeping
    their order: the last rule counts most. Only rules that set a Symbolizer property other than `label` count,
    whether or not they change its value. A rule that tests `feature.pass` counts if it selects the feature in any
    of its *feature_passes*."""
    key = 0

    def walk(rules, at: Context, idx: int) -> int:
        nonlocal key
        for rule in rules or []:
            if matches_selector(rule.get("selector"), at):
                if any(k != "label" for k in (rule.get("symbolizer") or {})):
                    key |= 1 << idx
                idx = walk(rule.get("nestedRules"), at, idx + 1)
            else:
                idx += count(rule)
        return idx

    def count(rule: dict) -> int:
        return 1 + sum(count(r) for r in rule.get("nestedRules") or [])

    ctx = replace(ctx, null_reports=None, definitions=style.get("$variables") or ctx.definitions)
    for fp in feature_passes:
        walk(style.get("stylingRules", []), replace(ctx, system={**ctx.system, "feature.pass": fp}), 0)
    return key


def _opacity_rules(style: dict) -> tuple[int, int]:
    """#357 (Jérôme, Dec 20): the rules that set the Symbolizer `opacity`, and those of them that set it from a
    feature property, as bit masks numbered as in _rule_key."""
    sets = from_feature = 0

    def uses_property(v: Any) -> bool:
        if isinstance(v, dict):
            return "property" in v or any(uses_property(x) for x in v.values())
        return isinstance(v, list) and any(uses_property(x) for x in v)

    def walk(rules, idx: int) -> int:
        nonlocal sets, from_feature
        for rule in rules or []:
            sym = rule.get("symbolizer") or {}
            if "opacity" in sym:
                sets |= 1 << idx
                if uses_property(sym["opacity"]):
                    from_feature |= 1 << idx
            idx = walk(rule.get("nestedRules"), idx + 1)
        return idx

    walk(style.get("stylingRules", []), 0)
    return sets, from_feature


def _opacity_per_feature(rule: int, opacity_rules: tuple[int, int]) -> bool:
    """Whether the `opacity` of a feature that the rules *rule* select comes from a feature property: the last of
    them that sets `opacity` decides."""
    sets, from_feature = opacity_rules
    setting = rule & sets
    return bool(setting) and bool(from_feature >> (setting.bit_length() - 1) & 1)


def _tests(selector: Any) -> tuple[bool, bool]:
    """Whether a selector tests the data layer (dataLayer.* or featureType.*) and a property of a feature (a
    feature attribute, or a feature.* System Identifier other than feature.pass)."""
    layer = prop = False

    def walk(o):
        nonlocal layer, prop
        if isinstance(o, dict):
            sid = o.get("sysId")
            if isinstance(sid, str):
                if sid.startswith(("dataLayer.", "featureType.")):
                    layer = True
                elif sid.startswith("feature.") and sid != "feature.pass":
                    prop = True
            if "property" in o:
                prop = True
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(selector)
    return layer, prop


def _type_rules(style: dict) -> list[tuple[str, list]]:
    """#357, rule_order "rules-by-type": the rules in the order written (nested after the parent) that set a
    Symbolizer property other than `label`, each as ("layer" | "feature", the selectors of the rule and its
    parents): "layer" if the combined selector tests the data layer and no property of a feature, "feature" if
    it tests a property of a feature; other rules move nothing."""
    found: list[tuple[str, list]] = []

    def walk(rules, chain):
        for rule in rules or []:
            here = chain + ([rule["selector"]] if rule.get("selector") is not None else [])
            if any(k != "label" for k in (rule.get("symbolizer") or {})):
                layer, prop = _tests(here)
                if prop:
                    found.append(("feature", here))
                elif layer:
                    found.append(("layer", here))
            walk(rule.get("nestedRules"), here)

    walk(style.get("stylingRules", []), [])
    return found


def _type_moves(rules: list[tuple[str, list]], kind: str, ctx: Context) -> tuple[int, ...]:
    """The positions in *rules* of the rules of *kind* that select (every selector of the chain is true) the
    feature of *ctx*."""
    if ctx.system.get("feature.pass") != 0:
        ctx = replace(ctx, system={**ctx.system, "feature.pass": 0})
    return tuple(i for i, (k, chain) in enumerate(rules)
                 if k == kind and all(matches_selector(sel, ctx) for sel in chain))


def _moved_to_end(order: list, moves: dict) -> dict:
    """The position of each key of *order* once, for each rule position in turn, the keys with a move by it
    are moved to the end, keeping their order."""
    order = list(order)
    for r in sorted({r for m in moves.values() for r in m}):
        order = [k for k in order if r not in moves.get(k, ())] + [k for k in order if r in moves.get(k, ())]
    return {k: i for i, k in enumerate(order)}


@dataclass
class _Item:
    """What one feature (or coverage) draws, by drawing step; render() composes these per zOrder."""
    z: float  # zOrder key (negated with z_order == "lower-on-top")
    seq: int  # feature order
    layer: str
    opacity: float  # the resolved Symbolizer opacity
    fills: list[str] = field(default_factory=list)
    casings: list[str] = field(default_factory=list)
    strokes: list[str] = field(default_factory=list)  # main strokes
    centers: list[str] = field(default_factory=list)
    markers: list[str] = field(default_factory=list)  # with each graphic's own fill and stroke (a Dot's outline)
    labels: list[str] = field(default_factory=list)  # with label_pass == "with-feature"
    viz_pass: int = 0  # visualization.pass
    feature_pass: int = 0  # feature.pass
    feature: int = 0  # id() of the feature, to find its feature pass 0
    tests_feature_pass: bool = False  # a selected rule that tests feature.pass sets a property
    rule: int = 0  # rule_order == "rules": the rules that select it, see _rule_key
    coverage: bool = False  # a grid (coverage), drawn first with rule_order == "rules"
    layer_moves: tuple = ()  # rule_order == "rules-by-type": the rules that move its data layer to the end
    feature_moves: tuple = ()  # likewise the rules that move the feature to the end of its data layer
    layer_rank: int = 0  # rule_order == "rules-by-type": the position of its data layer in its pass
    feature_rank: int = 0  # likewise the position of its feature among those of its data layer


# Rendering passes (clause 7, Visualization Rendering Passes; clause 8, Feature Rendering Passes). The passes are
# the values a style tests (Jérôme on #198); the draft renderer finds them by trying each value in PASSES and
# each value the style compares the pass with and its neighbours (for < and >, e.g. the bands 100, 200 of an
# XPlanung style), for styles that refer to the pass at all. A rule that does not test the pass is evaluated in every pass, but a
# feature is drawn in a pass other than 0 only if a selected rule testing that pass sets Symbolizer properties
# (Jérôme on #207 and #211: "only a rule that checks viz.pass is automatically rendered").
VIZ_PASS = frozenset({"viz.pass", "visualization.pass"})
FEATURE_PASS = frozenset({"feature.pass"})
PASSES = range(-8, 33)


def _passes(style: dict, ids: frozenset[str]) -> list[int]:
    """The passes to try for the System Identifiers *ids*: PASSES, and each integer the style compares them with,
    with its neighbours; [0] if the style doesn't refer to them."""
    if not references(style, ids):
        return [0]
    found = set(PASSES)

    def numbers(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool) and float(v).is_integer():
            yield int(v)
        elif isinstance(v, list):
            for x in v:
                yield from numbers(x)

    def walk(o):
        if isinstance(o, dict):
            args = o.get("args")
            if isinstance(args, list) and any(isinstance(a, dict) and a.get("sysId") in ids for a in args):
                for a in args:
                    found.update(n + d for n in numbers(a) for d in (-1, 0, 1))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(style)
    return sorted(found)


# ----------------------------------------------------------------- labels

@dataclass
class _Label:
    priority: float
    seq: int  # feature order, to break ties
    item: int  # index of the feature's _Item
    svg: str
    box: tuple[float, float, float, float]
    key: tuple = ()  # (layer, content): labels with the same key are repetitions of one label
    spacing: float = 0.0  # minSpacing in pixels
    viz_pass: int = 0  # the visualization pass the label comes from
    boxes: tuple = ()  # for a label along a curving line: boxes along it, tighter than `box`
    anchor: tuple | None = None  # on a line: (line id, start, end) of the label along it, for minSpacing


_FONT_FILES = {"arial": "arial", "tahoma": "tahoma", "times new roman": "times", "verdana": "verdana"}
_FONT_DIRS = ("C:/Windows/Fonts", "/usr/share/fonts/truetype/msttcorefonts", "/Library/Fonts")


@functools.lru_cache(maxsize=64)
def _font(face: str, size: float, bold: bool, italic: bool):
    """The TrueType font for measuring text, or None where Pillow or the font file is not available."""
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    base = _FONT_FILES.get(face.lower(), "arial")
    suffix = {(False, False): "", (True, False): "bd", (False, True): "i", (True, True): "bi"}[(bold, italic)]
    if base == "times":
        suffix = {"": "", "bd": "bd", "i": "i", "bi": "bi"}[suffix]
    for d in _FONT_DIRS:
        for name in (f"{base}{suffix}.ttf", f"{base}.ttf"):
            try:
                return ImageFont.truetype(f"{d}/{name}", max(1, round(size * 4)))  # 4x for sub-pixel accuracy
            except OSError:
                continue
    return None


def _label_size(el: dict, view: View, opts: Options) -> tuple[float, float]:
    """Text extent: the advance width and the font's ascent plus descent, measured with the font where
    Pillow and the font are available (as a browser would draw it), else 0.6 em per character."""
    font = el.get("font") or {}
    size = _font_size(font, view, opts)
    text = str(el.get("text", ""))
    f = _font(str(font.get("face", "Arial")), size, _is_bold(font), _style(font) != "normal")
    if f is None:
        return 0.6 * size * len(text), size
    ascent, descent = f.getmetrics()
    return f.getlength(text) / 4, (ascent + descent) / 4


_LABEL_PATHS = itertools.count()  # ids of the <path>s that curved labels follow, unique in a document
_LABEL_LINES = itertools.count()  # ids of the lines labels are laid along, to measure minSpacing along them
_MAX_BEND = 30.0  # degrees between steps of half the label height: where the line bends more, no label


def _cut(points: list[tuple[float, float]], start: float, end: float) -> list[tuple[float, float]]:
    """The part of a polyline between two distances along it."""
    out: list[tuple[float, float]] = []
    travelled = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg > 0 and travelled + seg >= start and travelled <= end:
            for d in (max(start, travelled), min(end, travelled + seg)):
                t = (d - travelled) / seg
                p = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
                if not out or math.dist(out[-1], p) > 1e-6:
                    out.append(p)
        travelled += seg
    return out


def _smooth(points: list[tuple[float, float]], window: float, length: float) -> list[tuple[float, float]]:
    """A polyline rounded by a moving average over *window* pixels, its ends kept, and lengthened along its
    last direction where rounding the corners made it shorter than *length*."""
    pts: list[tuple[float, float]] = [points[0]]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):  # every pixel along the line
        n = max(1, int(math.hypot(x1 - x0, y1 - y0)))
        pts += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(1, n + 1)]
    k = max(1, int(window / 2))
    out = []
    for i in range(len(pts)):
        m = min(k, i, len(pts) - 1 - i)  # narrower towards the ends, which stay where they are
        near = pts[i - m:i + m + 1]
        out.append((sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near)))
    short = length - sum(math.dist(p, q) for p, q in zip(out, out[1:]))
    if short > 0 and len(out) >= 2:
        (x0, y0), (x1, y1) = out[-2], out[-1]
        seg = math.hypot(x1 - x0, y1 - y0) or 1.0
        out.append((x1 + (x1 - x0) / seg * short, y1 + (y1 - y0) / seg * short))
    return out


def _point_at(points: list[tuple[float, float]], d: float) -> tuple[float, float, float]:
    """(x, y, direction in degrees) at a distance along a polyline."""
    travelled = 0.0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg > 0 and d <= travelled + seg:
            t = max(0.0, (d - travelled) / seg)
            return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, math.degrees(math.atan2(y1 - y0, x1 - x0))
        travelled += seg
    (x0, y0), (x1, y1) = points[-2], points[-1]
    return x1, y1, math.degrees(math.atan2(y1 - y0, x1 - x0))


def _join_lines(lines: list) -> list:
    """Lines joined end to end where one ends where another starts or ends (turned round as needed)."""
    pending = [[tuple(p[:2]) for p in line] for line in lines if len(line) >= 2]
    out = []
    while pending:
        cur = pending.pop(0)
        grown = True
        while grown:
            grown = False
            for i, other in enumerate(pending):
                if math.dist(cur[-1], other[0]) < 0.01:
                    cur = cur + other[1:]
                elif math.dist(cur[-1], other[-1]) < 0.01:
                    cur = cur + other[-2::-1]
                elif math.dist(cur[0], other[-1]) < 0.01:
                    cur = other[:-1] + cur
                elif math.dist(cur[0], other[0]) < 0.01:
                    cur = other[:0:-1] + cur
                else:
                    continue
                pending.pop(i)
                grown = True
                break
        out.append(cur)
    return out


def _label_parts(elements: list[dict], view: View, opts: Options) -> list[tuple]:
    """(element, x offset, y offset, left edge along x, width, height) for each graphical element of a label."""
    parts = []
    for el in elements:
        ox, oy = _offset(el, view)
        if el.get("type", "Text") == "Text":
            w, h = _label_size(el, view, opts)
            left = {"start": ox, "end": ox - w}.get(_text_anchor(el), ox - w / 2)
        else:
            w = h = to_px(el.get("size", (el.get("stroke") or {}).get("width")), view, 10) \
                if el.get("type", "Dot") == "Dot" else max(_image_size(el, view)[:2])
            left = ox - w / 2
        parts.append((el, ox, oy, left, w, h))
    return parts


def _extent(group: list[tuple]) -> tuple[float, float, float]:
    """(x min, x max, height) of label parts: their extent along the label's x axis."""
    return min(p[3] for p in group), max(p[3] + p[4] for p in group), max(p[5] for p in group)


def _clip(points: list[tuple[float, float]], width: float, height: float) -> list[list[tuple[float, float]]]:
    """The parts of a polyline (in pixels) inside the map, each segment clipped as by Liang–Barsky."""
    pieces: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        dx, dy = x1 - x0, y1 - y0
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x0), (dx, width - x0), (-dy, y0), (dy, height - y0)):
            if p == 0:
                if q < 0:
                    t0, t1 = 1.0, 0.0  # parallel to this edge and outside it
            elif p < 0:
                t0 = max(t0, q / p)
            else:
                t1 = min(t1, q / p)
        if t0 > t1:
            if cur:
                pieces.append(cur)
                cur = []
            continue
        a, b = (x0 + dx * t0, y0 + dy * t0), (x0 + dx * t1, y0 + dy * t1)
        if not cur or math.dist(cur[-1], a) > 1e-9:
            if cur:
                pieces.append(cur)
            cur = [a]
        cur.append(b)
        if t1 < 1.0:  # leaves the map
            pieces.append(cur)
            cur = []
    if cur:
        pieces.append(cur)
    return [p for p in pieces if len(p) >= 2]


def _curved_candidates(elements: list[dict], lines, spacing: float | None, view: View, mul: float,
                       opts: Options, alternate: bool = False, curves: bool = True) -> list[tuple]:
    """(svg, box, boxes, anchor) for each place along the lines where a label is laid along the line: the
    graphics as a whole along their x axis, Text bent glyph by glyph, other graphics turned to the line where
    they are. Kept upright; left out where the line is shorter than the label or bends too sharply.

    With *alternate* (`placement.alternate`, proposed on #142, not in the draft text): each repetition holds
    one element, in the order of the elements (shield, name, shield, name …), each placed by its own
    `position` from its own place on the line; without a spacing there is one repetition, with all of them.

    With *curves* false (`placement.curvesWithLine: false`, Jérôme on #142, not in the draft text): each Text
    is not bent but turned to the direction of the line at its middle, as an Image is."""
    parts = _label_parts(elements, view, opts)
    groups = [[p] for p in parts] if alternate and spacing and len(parts) > 1 else [parts]
    extents = [_extent(g) for g in groups]
    pad = 2.0
    out = []
    # Labels are laid along the part of each line inside the map, so that their repetitions are placed from what
    # is shown (a line crossing the edge would otherwise lose the repetitions that fall across it).
    for screen in (piece for line in lines for piece in _clip([view.xy(*p[:2]) for p in line], view.width,
                                                               view.height)):
        line_id = next(_LABEL_LINES)
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(screen, screen[1:]))
        if not spacing:
            c = _laid_along(screen, length, length / 2, groups[0], extents[0], line_id, pad, view, mul, opts, curves)
            out += [c] if c else []
            continue
        # Repetitions with a gap of at least `spacing` between their bounds along the line (minSpacing between
        # bounds, as proposed on #142): the first at the place nearest the middle of the line where it fits, then
        # outwards both ways, each at the first place where it fits after a gap of `spacing` from the previous.
        # A label's x = 0 is at its start along the line minus its left bound.
        def fit(start: float, gi: int, direction: int, limit: float):
            """The first repetition with group *gi* from *start* (its left bound along the line), stepping in
            *direction* (+1, -1, or 0 for outwards both ways) no further than *limit* px."""
            x_min, x_max = extents[gi][:2]
            w = x_max - x_min
            moves = itertools.chain.from_iterable((k, -k) for k in itertools.count(1)) if direction == 0 \
                else (direction * k for k in itertools.count(1))
            offset = 0
            while abs(offset) * _SLIDE <= limit:
                s = start + offset * _SLIDE
                inside = 0 <= s and s + w <= length
                if direction and not inside:
                    return None  # past the end of the line
                if inside:
                    c = _laid_along(screen, length, s - x_min, groups[gi], extents[gi], line_id, pad, view, mul,
                                    opts, curves)
                    if c:
                        return c, s, s + w
                offset = next(moves)
            return None

        n = len(groups)
        w0 = extents[0][1] - extents[0][0]
        first = fit((length - w0) / 2, 0, 0, length)
        if not first:
            continue
        out.append(first[0])
        gi, end = 0, first[2]
        while True:
            gi = (gi + 1) % n
            f = fit(end + spacing, gi, 1, length)
            if not f:
                break
            out.append(f[0])
            end = f[2]
        gi, start = 0, first[1]
        while True:
            gi = (gi - 1) % n
            w = extents[gi][1] - extents[gi][0]
            f = fit(start - spacing - w, gi, -1, length)
            if not f:
                break
            out.append(f[0])
            start = f[1]
    return out


_SLIDE = 2.0  # px: how far a label along a line is moved to find the next place where it fits


def _laid_along(screen, length: float, d: float, group: list[tuple], extent: tuple, line_id: int, pad: float,
                view: View, mul: float, opts: Options, curves: bool) -> tuple | None:
    """(svg, box, boxes, anchor) of a label laid along the line *screen* with its x = 0 at the distance *d*
    along it; None where the line is shorter than the label there, bends too sharply, or the label would cross
    the edge of the map."""
    x_min, x_max, height = extent
    a, b = d + x_min - pad, d + x_max + pad
    if a < 0 or b > length:
        return None  # the line is shorter than the label there
    path = _cut(screen, a, b)
    if len(path) < 2:
        return None
    if path[-1][0] < path[0][0]:
        path = path[::-1]  # upright: the label reads from left to right
    span = b - a
    step = max(height / 2, 2.0)
    r = height / 2
    if curves:
        # Text follows the line rounded over the height of the label, so that its letters don't swing round
        # at the corners of the polyline; the bends are checked on that rounded line.
        path = _smooth(path, height, span)
        samples = [_point_at(path, i * step) for i in range(int(span // step) + 1)] + [_point_at(path, span)]
        dirs = [math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) for p, q in zip(samples, samples[1:])
                if math.dist(p[:2], q[:2]) > 0.5]
        if any(abs((d2 - d1 + 180) % 360 - 180) > _MAX_BEND for d1, d2 in zip(dirs, dirs[1:])):
            return None  # bends too sharply for the label
        centres = [(x, y) for x, y, _ in samples]
    else:  # each straight Text covers its chord, which may not leave the line by more than half its height
        centres = []
        for el, ox, oy, left, w, h in group:
            lo, hi = left - x_min, left + w - x_min + 2 * pad  # along the path, padded at both ends
            n = int((hi - lo) // step) + 1
            if el.get("type", "Text") == "Text":
                px, py, ang = _point_at(path, (lo + hi) / 2)
                c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
                under = [_point_at(path, lo + i * (hi - lo) / n) for i in range(n + 1)]
                if any(abs((y - py) * c - (x - px) * s) > r for x, y, _ in under):
                    return None  # the line curves away from the straight text
                centres += [(px + c * (lo + i * (hi - lo) / n - (lo + hi) / 2),
                             py + s * (lo + i * (hi - lo) / n - (lo + hi) / 2)) for i in range(n + 1)]
            else:
                centres += [_point_at(path, lo + i * (hi - lo) / n)[:2] for i in range(n + 1)]
    boxes = tuple((x - r, y - r, x + r, y + r) for x, y in centres)
    box = (min(bx[0] for bx in boxes), min(bx[1] for bx in boxes),
           max(bx[2] for bx in boxes), max(bx[3] for bx in boxes))
    if box[0] < 0 or box[1] < 0 or box[2] > view.width or box[3] > view.height:
        return None  # would be cut off at the edge of the map
    pid = f"lp{next(_LABEL_PATHS)}"
    d_attr = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in path)
    frags = [f'<path id="{pid}" d="{d_attr}" fill="none" stroke="none"/>']
    for el, ox, oy, left, w, h in group:
        at = ox - x_min + pad  # the element's anchor, as a distance along the path
        if el.get("type", "Text") == "Text" and not curves:
            mid = left + w / 2  # turned to the line at the middle of the text, drawn straight
            px, py, ang = _point_at(path, mid - x_min + pad)
            frags.append(f'<g transform="rotate({ang:.1f} {px:.1f} {py:.1f})">'
                         + _text(el, px + ox - mid, py + oy, view, mul, opts) + "</g>")
        elif el.get("type", "Text") == "Text":
            frags.append(f'<text dy="{oy:.2f}" {_text_style(el, view, mul, opts)}>'
                         f'<textPath href="#{pid}" startOffset="{at:.2f}">'
                         f'{html.escape(str(el.get("text", "")))}</textPath></text>')
        else:
            px, py, ang = _point_at(path, at)
            flat = {**el, "position": [{"px": 0}, {"px": oy}]}
            frags.append(f'<g transform="rotate({ang:.1f} {px:.1f} {py:.1f})">'
                         + "".join(_marker_paint({"elements": [flat]}, px, py, view, mul, opts)) + "</g>")
    # The label's bounds along the line, so that minSpacing is measured along it (_repetition_gap).
    return "".join(frags), box, boxes, (line_id, d + x_min, d + x_max)


# Options.label_parts "largest": another part is labelled too if it is at least this share of the largest part in view
# ("relatively similar") and at least this many square pixels in view ("significant"), Jérôme on #311.
LABEL_PARTS_SIMILAR = 0.5
LABEL_PARTS_MIN_PX2 = 400


def _clip_ring(ring: list[tuple[float, float]], w: float, h: float) -> list[tuple[float, float]]:
    """The ring (in pixels) clipped to the view, 0..w by 0..h (Sutherland-Hodgman)."""
    edges = [(lambda p: p[0] >= 0, lambda a, b: (0.0, a[1] + (b[1] - a[1]) * (0 - a[0]) / (b[0] - a[0]))),
             (lambda p: p[0] <= w, lambda a, b: (w, a[1] + (b[1] - a[1]) * (w - a[0]) / (b[0] - a[0]))),
             (lambda p: p[1] >= 0, lambda a, b: (a[0] + (b[0] - a[0]) * (0 - a[1]) / (b[1] - a[1]), 0.0)),
             (lambda p: p[1] <= h, lambda a, b: (a[0] + (b[0] - a[0]) * (h - a[1]) / (b[1] - a[1]), h))]
    out = ring
    for inside, cut in edges:
        pts, out = out, []
        for i, cur in enumerate(pts):
            prev = pts[i - 1]
            if inside(cur):
                if not inside(prev):
                    out.append(cut(prev, cur))
                out.append(cur)
            elif inside(prev):
                out.append(cut(prev, cur))
        if not out:
            return []
    return out


def _polygon_label_places(polys: list, view: View, opts: Options) -> list[tuple[float, float]]:
    """Where a polygon feature's label goes, in pixels: one place per part, or per large part in view."""
    if opts.label_parts == "every" or len(polys) < 2:
        return [view.xy(*_inside_point(poly)) for poly in polys]
    parts = []
    for poly in polys:
        ring = _clip_ring([view.xy(*p[:2]) for p in poly[0]], view.width, view.height)
        if len(ring) < 3:
            continue
        ring = ring + ring[:1]
        area = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(ring, ring[1:]))) / 2
        if area > 0:
            holes = [_clip_ring([view.xy(*p[:2]) for p in h], view.width, view.height) for h in poly[1:]]
            rings = [ring] + [h + h[:1] for h in holes if len(h) >= 3]
            parts.append((area, _inside_point(rings)))
    if not parts:
        return []
    i = max(range(len(parts)), key=lambda k: parts[k][0])
    floor = max(LABEL_PARTS_SIMILAR * parts[i][0], LABEL_PARTS_MIN_PX2)
    return [parts[i][1]] + [c for k, (a, c) in enumerate(parts) if k != i and a >= floor]


MARKER_AT_ALL = ("points", "lineVertices", "insidePolygon")  # main: the three places of /req/vector/marker

# The `at` names before the rename agreed on #241 (in #324, Dec 14), still read for spec `main` before it merges.
_OLD_PLACES = {"vertices": ("lineVertices", "polygonVertices"), "interior": ("lineInnerVertices",),
               "first": ("lineStart",), "last": ("lineEnd",), "lines": ("alongLine",), "centroids": ("insidePolygon",)}


def _places(placement: dict, default) -> set[str]:
    """The places a `placement` lists in its `at`, by their new names; *default* where `at` is left out. An empty
    `at`, or `at: null`, places nothing (#324)."""
    if "at" not in placement:
        at = default
    else:
        at = placement["at"] if isinstance(placement["at"], list) else []
    return {n for a in at if isinstance(a, str) for n in _OLD_PLACES.get(a, (a,))}


def _direction(a, b) -> tuple[float, float] | None:
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d) if d > 0 else None


def _turn(into, out) -> float:
    """The angle (degrees, screen coordinates) of the direction halfway between the segments *into* and *out* of a
    vertex (/req/vector/marker, turnsWithLine); either may be None at the end of a line. Where the line turns back
    on itself, the direction of the segment into the vertex."""
    if into and out:
        sx, sy = into[0] + out[0], into[1] + out[1]
        if math.hypot(sx, sy) > 1e-9:
            return math.degrees(math.atan2(sy, sx))
    d = into or out
    return math.degrees(math.atan2(d[1], d[0])) if d else 0.0


def _vertex_places(at, lines, polys, view: View, turns: bool) -> list[tuple[tuple, float, float, float]]:
    """(data position, x, y, angle) at the vertices of lines and polygon rings that *at* names, in pixels; the angle
    is that of the line there (0 where *turns* is false)."""
    out = []

    def collapse(pts):  # vertices that follow each other at the same position count as one
        return [p for i, p in enumerate(pts) if i == 0 or tuple(p[:2]) != tuple(pts[i - 1][:2])]

    def add(key, scr, i, closed):
        n = len(scr)
        if not turns:
            ang = 0.0
        else:
            prev = scr[i - 1] if i > 0 or closed else None
            nxt = scr[(i + 1) % n] if i < n - 1 or closed else None
            ang = _turn(_direction(prev, scr[i]) if prev else None, _direction(scr[i], nxt) if nxt else None)
        out.append((key, scr[i][0], scr[i][1], ang))

    for line in lines:
        line = collapse(line)
        scr = [view.xy(*p[:2]) for p in line]
        n = len(line)
        if "lineVertices" in at:
            idx = range(n)
        else:
            idx = ([0] if "lineStart" in at else []) + (list(range(1, n - 1)) if "lineInnerVertices" in at else []) \
                + ([n - 1] if "lineEnd" in at and n > 1 else [])
        for i in idx:
            add(tuple(line[i][:2]), scr, i, False)
    if "polygonVertices" in at:
        for poly in polys:
            for ring in poly:  # each vertex of each ring once, without the ring's closing repeat
                r = collapse(ring)
                r = r[:-1] if len(r) > 1 and tuple(r[0][:2]) == tuple(r[-1][:2]) else r
                scr = [view.xy(*p[:2]) for p in r]
                for i in range(len(r)):
                    add(tuple(r[i][:2]), scr, i, True)
    return out


def _marker_places(marker: dict, pts, lines, polys, view: View, opts: Options) -> list[tuple[float, float, float]]:
    """Where a marker is drawn, in pixels, and at what angle: the `at` of its `placement` (#241), or its default
    (marker_at_default); a marker at vertices turns with the line unless `turnsWithLine` is false."""
    placement = marker.get("placement")
    placement = placement if isinstance(placement, dict) else {}
    at = _places(placement, MARKER_AT_ALL if opts.marker_at_default == "all" else ("points",))
    turns = placement.get("turnsWithLine") is not False
    out: list[tuple] = []
    if "points" in at:
        out += [(tuple(p[:2]), *view.xy(*p[:2]), 0.0) for p in pts]
    out += _vertex_places(at, lines, polys, view, turns)
    for poly in polys:
        if "insidePolygon" in at:
            c = _inside_point(poly)
            out.append((c, *view.xy(*c), 0.0))
    seen, places = set(), []
    for key, x, y, ang in out:  # a place given by more than one value is drawn once
        if key not in seen:
            seen.add(key)
            places.append((x, y, ang))
    return places


def _label_candidates(label: dict, pts, lines, polys, view: View, mul: float, opts: Options) -> list[tuple]:
    """(svg, box, boxes, anchor) for each place a label would go; repeated along lines."""
    placement = label.get("placement") or {}
    unit = "m" if opts.label_spacing_units == "m" else "px"
    min_sp = placement.get("minSpacing")
    if not isinstance(min_sp, (int, float)):
        min_sp = placement.get("maxSpacing")  # repeat at most every maxSpacing where space allows
    spacing = to_px({unit: min_sp}, view) if isinstance(min_sp, (int, float)) else None
    # (x, y, angle, the label's (line id, start, end) along a line or None)
    # placement.at: the default is every feature, as before it was a member.
    at = _places(placement, ("points", "alongLine", "insidePolygon"))
    turns = placement.get("turnsWithLine") is not False

    def upright(ang: float) -> tuple[float, bool]:
        return (ang + 180, True) if ang > 90 or ang < -90 else (ang, False)

    anchors: list[tuple] = [(*view.xy(*p[:2]), 0.0, None) for p in pts] if "points" in at else []
    if "insidePolygon" in at:
        anchors += [(x, y, 0.0, None) for x, y in _polygon_label_places(polys, view, opts)]
    # At vertices a label is placed as on a point and turned like a marker, but kept upright.
    seen = set()
    for key, x, y, ang in _vertex_places(at, lines, polys, view, turns):
        if key not in seen:
            seen.add(key)
            anchors.append((x, y, upright(ang)[0] if ang else 0.0, None))
    if "alongLine" not in at:
        lines = []
    elements = [el for el in label.get("elements") or [] if isinstance(el, dict)]
    curved: list[tuple] = []
    if opts.label_lines == "curved" and lines:
        alternate = placement.get("alternate") is True
        curves = placement.get("curvesWithLine") is not False
        curved = _curved_candidates(elements, lines, spacing, view, mul, opts, alternate, curves) \
            if elements else []
        lines = []
    x_min, x_max, _ = _extent(_label_parts(elements, view, opts)) if elements and lines else (0.0, 0.0, 0.0)

    for line in lines:
        screen = [view.xy(*p[:2]) for p in line]
        if len(screen) < 2:
            continue
        line_id = next(_LABEL_LINES)
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(screen, screen[1:]))
        if spacing:
            # Repetitions with a gap of `spacing` between their bounds, the label turned to the line where it is
            # placed and kept upright, so that its x axis runs backwards along the line where it is turned round.
            w = x_max - x_min
            n = max(1, int((length + spacing) // max(w + spacing, 1.0)))
            for k in range(n):
                s = (length - n * w - (n - 1) * spacing) / 2 + k * (w + spacing)
                flipped = upright(_point_at(screen, s + w / 2)[2])[1]
                d = s + x_max if flipped else s - x_min
                x, y, raw = _point_at(screen, d)
                anchors.append((x, y, raw + 180 if flipped else raw, (line_id, s, s + w)))
        else:
            x, y, raw = _point_at(screen, length / 2)
            ang, flipped = upright(raw)
            d = length / 2
            span = (d - x_max, d - x_min) if flipped else (d + x_min, d + x_max)
            anchors.append((x, y, ang, (line_id, *span)))
    out = []
    for x, y, ang, along in anchors:
        # All of a label's graphics (Text, Dot, Image) are placed together, as one label.
        frags, boxes = [], []
        for el in elements:
            ox, oy = _offset(el, view)
            lx, ly = x + ox, y + oy
            if el.get("type", "Text") == "Text":
                w, h = _label_size(el, view, opts)
                frags.append(_text(el, lx, ly, view, mul, opts))
                left = {"start": lx, "end": lx - w}.get(_text_anchor(el), lx - w / 2)
                c, s_ = abs(math.cos(math.radians(ang))), abs(math.sin(math.radians(ang)))
                bw, bh = w * c + h * s_, w * s_ + h * c
                boxes.append((left, ly - bh / 2, left + bw, ly + bh / 2))
            else:
                frags += _marker_paint({"elements": [el]}, x, y, view, mul, opts)
                size = to_px(el.get("size", (el.get("stroke") or {}).get("width")), view, 10) \
                    if el.get("type", "Dot") == "Dot" else max(_image_size(el, view)[:2])
                boxes.append((lx - size / 2, ly - size / 2, lx + size / 2, ly + size / 2))
        if not frags:
            continue
        svg = "".join(frags)
        if ang:
            svg = f'<g transform="rotate({ang:.1f} {x:.1f} {y:.1f})">{svg}</g>'
        out.append((svg, (min(b[0] for b in boxes), min(b[1] for b in boxes),
                          max(b[2] for b in boxes), max(b[3] for b in boxes)), (), along))
    return out + curved


def _overlaps(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _box_gap(a, b) -> float:
    """The shortest distance between two boxes; 0 where they touch or overlap."""
    return math.hypot(max(0.0, b[0] - a[2], a[0] - b[2]), max(0.0, b[1] - a[3], a[1] - b[3]))


def _repetition_gap(a: _Label, b: _Label, spacing: float) -> float:
    """The distance between two repetitions of a label, for minSpacing, measured between their bounds (as proposed
    on #142): along the line for two repetitions along the same line, otherwise the shortest distance between them
    on the map (with the boxes along a curving line). Only computed in full where it may be under *spacing*."""
    if a.anchor is not None and b.anchor is not None and a.anchor[0] == b.anchor[0]:
        return max(b.anchor[1] - a.anchor[2], a.anchor[1] - b.anchor[2])
    gap = _box_gap(a.box, b.box)
    if gap >= spacing or not (a.boxes or b.boxes):
        return gap
    return min(_box_gap(x, y) for x in (a.boxes or (a.box,)) for y in (b.boxes or (b.box,)))


def _label_overlap(a: _Label, b: _Label) -> bool:
    """Whether two labels overlap; a label along a curving line is tested with its boxes along the line."""
    if not _overlaps(a.box, b.box):
        return False
    return any(_overlaps(x, y) for x in (a.boxes or (a.box,)) for y in (b.boxes or (b.box,)))


# ------------------------------------------------------------------ main

# /req/core/expressions-system-identifiers: the requirements classes the draft renderer implements.
CAPABILITIES = {f"capabilities.{c}": True for c in (
    "vector", "coverage", "labels", "hillshading", "fontoutlines", "hatches", "stipples", "dashes", "casing",
    "parametervalues", "functions", "math", "arrayrelations", "textmanipulation", "arithmetic", "textrelation",
    "righthand", "conditional", "variables", "dotpatterns", "randomdots")}

# The NULL reports of the last call to render() (/rec/parameter-values/report-null).
LAST_NULL_REPORTS: list = []

_DIMENSIONS = {"Point": 0, "MultiPoint": 0, "LineString": 1, "MultiLineString": 1, "Polygon": 2, "MultiPolygon": 2}


def _geometry_dimensions(layer: Layer) -> int | None:
    """dataLayer.featuresGeometryDimension: the dimension of the layer's geometries, if they all have the same one."""
    if layer.type != "vector" or not layer.features:
        return None
    dims = {_DIMENSIONS.get((f.get("geometry") or {}).get("type")) for f in layer.features}
    return dims.pop() if len(dims) == 1 and None not in dims else None


def render(style: dict, layers: list[Layer], view: View, opts: Options | None = None,
           anchors: bool = False) -> str:
    """Render *layers* with *style* to an SVG string.

    With ``anchors=True``, a small cross is drawn at every point feature so the
    position of marker graphics relative to the point can be seen.
    """
    opts = opts or Options()
    svg = _Svg(view)
    null_reports: list = []
    items: list[_Item] = []
    labels: list[_Label] = []
    seq = 0
    labelled: set[int] = set()  # id() of the features that have their label
    line_labels: dict[tuple, dict] = {}  # with curved labels: the lines of each (layer, content, pass)
    viz_passes = _passes(style, VIZ_PASS)
    feature_passes = _passes(style, FEATURE_PASS)
    by_type = _type_rules(style) if opts.rule_order == "rules-by-type" else []
    # The data layers with a selected rule that tests feature.pass and sets a property (feature_pass_order
    # "whole-feature" draws these feature by feature).
    feature_pass_layers: set[str] = set()
    for layer in layers:
        system = {"viz.sd": view.scale_denominator, "visualization.scaleDenominator": view.scale_denominator,
                  "dataLayer.id": layer.id, "dataLayer.identifier": layer.id, "dataLayer.type": layer.type,
                  # The names since the featureType rename (#296); dataLayer.* kept so older styles still work.
                  "featureType.id": layer.id, "featureType.type": _FEATURE_TYPE_KIND.get(layer.type, layer.type),
                  "viz.pass": 0, "visualization.pass": 0, "feature.pass": 0, **CAPABILITIES, **view.system}
        dims = _geometry_dimensions(layer)
        if dims is not None:
            # Singular since #242; the plural is what main had before, kept so older styles still work.
            system["dataLayer.featuresGeometryDimension"] = system["dataLayer.featuresGeometryDimensions"] = dims
            system["featureType.featuresGeometryDimension"] = dims
        if layer.type == "coverage" and layer.grid is not None:
            result = portray(style, layer.grid, system, opts)
            if result:
                z, uri = result
                gx0, gy1 = view.xy(layer.grid.bbox[0], layer.grid.bbox[1])
                gx1, gy0 = view.xy(layer.grid.bbox[2], layer.grid.bbox[3])
                frag = (f'<image href="{uri}" x="{gx0:.2f}" y="{gy0:.2f}" width="{gx1 - gx0:.2f}" '
                        f'height="{gy1 - gy0:.2f}" preserveAspectRatio="none" style="image-rendering:pixelated"/>')
                # Simplification: the grid is one image, so its cells are not ordered by rules that test their values.
                rule = (_rule_key(style, Context(system=system, options=opts, variables=view.variables), [0])
                        if opts.rule_order == "rules" else 0)
                items.append(_Item(z if opts.z_order == "higher-on-top" else -z, seq, layer.id, 1.0, fills=[frag],
                                   rule=rule, coverage=True))
                seq += 1
            continue
        for feat, vp, fp in ((f, vp, fp) for f in layer.features for vp in viz_passes for fp in feature_passes):
            first = vp == 0 and fp == 0  # labels and NULL reports come from pass 0 only
            passes = {"viz.pass": vp, "visualization.pass": vp, "feature.pass": fp}
            dim = _DIMENSIONS.get((feat.get("geometry") or {}).get("type"))
            if dim is not None:
                passes["feature.geometryDimension"] = passes["feature.geometryDimensions"] = dim
            ctx = Context(properties=feat.get("properties") or {}, system={**system, **passes}, options=opts,
                          variables=view.variables, null_reports=null_reports if first else None)
            tested: set[str] = set()
            sym = resolve(style, ctx, VIZ_PASS | FEATURE_PASS, tested)
            if tested & FEATURE_PASS:
                feature_pass_layers.add(layer.id)
            if (vp != 0 and not tested & VIZ_PASS) or (fp != 0 and not tested & FEATURE_PASS):
                continue
            if sym.get("visibility") is False:
                continue
            # /req/vector/font-inheritance: the Symbolizer `font` under those of the marker's and label's graphics.
            default_font = {**DEFAULT_FONT, "size": {"px": to_px(DEFAULT_FONT["size"], view)}}
            sym_font = _font_in_effect(sym.get("font"), default_font, view, opts)
            sym = {**sym, **{k: _with_fonts(sym[k], sym_font, view, opts) for k in ("marker", "label") if k in sym}}
            op = float(sym.get("opacity", 1))
            mul = op if opts.opacity == "per-element" else 1.0
            z = float(sym.get("zOrder", 1))
            svg.casings, svg.centers = [], []
            fills: list[str] = []
            frags: list[str] = []  # main strokes
            marks: list[str] = []  # markers
            pts, lines, polys = _parts(feat["geometry"])
            for poly in polys:
                path = _rings_path(poly, view)
                fills += _fill_paint(svg, sym.get("fill") or {}, path, mul, opts)
                frags += _stroke_paint(svg, sym.get("stroke") or {}, path, mul, opts)
            for line in lines:
                frags += _stroke_paint(svg, sym.get("stroke") or {}, _line_path(line, view), mul, opts)
            marker = sym.get("marker")
            if marker and marker.get("elements"):
                # A Dot without a position is the same turned or not: it stays unwrapped.
                round_only = all(isinstance(el, dict) and el.get("type", "Dot") == "Dot" and _offset(el, view) == (0, 0)
                                 for el in marker["elements"])
                for x, y, ang in _marker_places(marker, pts, lines, polys, view, opts):
                    ang = 0.0 if round_only else ang
                    paint = "".join(_marker_paint(marker, x, y, view, mul, opts))
                    marks.append(f'<g transform="rotate({ang:.1f} {x:.2f} {y:.2f})">{paint}</g>' if ang else paint)
            if anchors:
                for p in pts:
                    x, y = view.xy(*p[:2])
                    cross = f"M{x - 7:.1f},{y:.1f} H{x + 7:.1f} M{x:.1f},{y - 7:.1f} V{y + 7:.1f}"
                    marks.append(f'<path d="{cross}" stroke="white" stroke-width="4"/>'
                                 f'<path d="{cross}" stroke="black" stroke-width="1.5"/>')
            # A feature's label comes from the first pass that draws the feature with one: in later passes the
            # same label would only be dropped as overlapping itself (/rec/labels/overlap).
            label = sym.get("label") if id(feat) not in labelled else None
            if isinstance(label, dict) and label.get("elements"):
                labelled.add(id(feat))
                placement = label.get("placement") or {}
                prio = float(placement.get("priority", 0) or 0)
                min_sp = placement.get("minSpacing")
                spacing = to_px({"m" if opts.label_spacing_units == "m" else "px": min_sp}, view) \
                    if isinstance(min_sp, (int, float)) else 0.0
                content = tuple(str(el.get("text")) for el in label["elements"] if isinstance(el, dict))
                if opts.label_lines == "curved" and lines:
                    # Along lines, a road split into several features is labelled as one (/req/labels/placement):
                    # the lines with the same label are joined where they meet, and placed after all features.
                    group = line_labels.setdefault((layer.id, content, vp), {
                        "label": label, "priority": prio, "seq": seq, "item": len(items), "spacing": spacing,
                        "lines": []})
                    group["lines"] += lines
                    lines = []
                # The Symbolizer opacity does not apply to labels (NOTE in /req/core/opacity).
                for text, box, boxes, anchor in _label_candidates(label, pts, lines, polys, view, 1.0, opts):
                    labels.append(_Label(prio, seq, len(items), text, box, (layer.id, content), spacing, vp, boxes,
                                         anchor))
            items.append(_Item(z if opts.z_order == "higher-on-top" else -z, seq, layer.id, op,
                               fills, svg.casings, frags, svg.centers, marks, viz_pass=vp, feature_pass=fp,
                               feature=id(feat), tests_feature_pass=bool(tested & FEATURE_PASS),
                               rule=_rule_key(style, ctx, feature_passes) if opts.rule_order == "rules" else 0,
                               layer_moves=_type_moves(by_type, "layer", ctx) if by_type else (),
                               feature_moves=_type_moves(by_type, "feature", ctx) if by_type else ()))
            seq += 1

    whole_feature = opts.feature_pass_order in ("whole-feature", "whole-feature-per-zorder", "per-feature")
    whole_groups: set[tuple] = set()  # (viz pass, zOrder, data layer) drawn feature by feature
    # "per-feature" (proposed on #229, Dec 15): the features that a rule testing feature.pass selects, drawn
    # whole after the other features of their data layer and zOrder, which stay element by element.
    tested_features = {(it.feature, it.viz_pass) for it in items if it.tests_feature_pass}
    if opts.feature_pass_order == "per-feature":
        z_of_pass0 = {(it.feature, it.viz_pass): it.z for it in items if it.feature_pass == 0}
        for it in items:
            if (it.feature, it.viz_pass) in tested_features and it.feature_pass != 0:
                it.z = z_of_pass0.get((it.feature, it.viz_pass), it.z)
    elif whole_feature:
        # A feature is drawn whole at the zOrder of its feature pass 0; the zOrder of its other passes is ignored.
        z_of_pass0 = {(it.feature, it.viz_pass): it.z for it in items if it.feature_pass == 0}
        for it in items:
            if it.layer in feature_pass_layers and it.feature_pass != 0:
                it.z = z_of_pass0.get((it.feature, it.viz_pass), it.z)
        if opts.feature_pass_order == "whole-feature":  # the whole data layer (#198)
            whole_groups = {(it.viz_pass, it.z, it.layer) for it in items if it.layer in feature_pass_layers}
        else:  # only the features of a data layer with the same zOrder as one selected by a rule that tests it
            whole_groups = {(it.viz_pass, it.z, it.layer) for it in items if it.tests_feature_pass}

    if opts.rule_order == "rules-by-type":
        # #357: in each visualization pass the data layers in the order given, those a rule moves to the end
        # moved, then the features of each data layer in the order of the data, likewise.
        position = {lyr.id: i for i, lyr in enumerate(layers)}
        for vp in {it.viz_pass for it in items}:
            in_pass = [it for it in items if it.viz_pass == vp]
            lmoves: dict[str, set] = {}
            for it in in_pass:
                lmoves.setdefault(it.layer, set()).update(it.layer_moves)
            lrank = _moved_to_end(sorted(lmoves, key=lambda k: position.get(k, 0)), lmoves)
            fmoves: dict[tuple, set] = {}
            for it in in_pass:
                fmoves.setdefault((it.layer, it.seq if it.coverage else it.feature), set()).update(it.feature_moves)
            for lyr in lmoves:
                keys = [k for k in dict.fromkeys((it.layer, it.seq if it.coverage else it.feature)
                                                 for it in sorted(in_pass, key=lambda it: it.seq)) if k[0] == lyr]
                frank = _moved_to_end(keys, {k: fmoves[k] for k in keys})
                for it in in_pass:
                    if it.layer == lyr:
                        it.layer_rank = lrank[lyr]
                        it.feature_rank = frank[(lyr, it.seq if it.coverage else it.feature)]

    for (layer_id, content, vp), group in line_labels.items():
        for text, box, boxes, anchor in _label_candidates(group["label"], [], _join_lines(group["lines"]), [], view,
                                                          1.0, opts):
            labels.append(_Label(group["priority"], group["seq"], group["item"], text, box, (layer_id, content),
                                 group["spacing"], vp, boxes, anchor))

    # /req/labels/*: place in priority order, dropping labels that would overlap.
    sign = -1 if opts.label_priority == "higher-wins" else 1
    placed: list[_Label] = []
    for lb in sorted(labels, key=lambda lb: (sign * lb.priority, lb.seq)):
        x0, y0, x1, y1 = lb.box
        if x0 < 0 or y0 < 0 or x1 > view.width or y1 > view.height:
            continue  # would be cut off at the edge of the map
        if any(_label_overlap(lb, p) for p in placed):
            continue
        if lb.spacing and any(p.key == lb.key and _repetition_gap(p, lb, lb.spacing) < lb.spacing - 1e-6
                              for p in placed):
            continue  # /req/labels/placement: a repetition closer than minSpacing
        placed.append(lb)
        if opts.label_pass == "with-feature":
            items[lb.item].labels.append(lb.svg)

    # Within a zOrder: the fills of all features, then their casings, main strokes, center lines and
    # markers (/req/casing/casing, /req/casing/center; the order is Jérôme's on #198, marker last since
    # Nov 20, a Dot's own outline with it). So a bridge's casing covers the roads below it, the casings of
    # joining lines merge, and no line is drawn over a marker of the same zOrder.
    # /rec/core/opacity-together: with "whole", translucent features are made transparent as one
    # group per data layer, zOrder and opacity, drawn in the same order inside the group; labels
    # stay outside it (NOTE in /req/core/opacity).
    # Rendering passes: each visualization pass after the whole map of the earlier ones; within a zOrder, each
    # feature's passes in turn (the painter's algorithm of clause 7: for each viz.pass, each zOrder, each casing
    # pass, each data layer, each feature, each feature.pass).
    # Options: casing_layers == "per-layer" composes each data layer of a zOrder on its own; opacity_passes ==
    # "all-passes" makes a translucent layer's passes one group, drawn where its first pass is;
    # label_viz_pass == "own-pass" draws the labels of each visualization pass at its end.
    def steps(group: list[_Item], with_labels: bool) -> str:
        return ("".join(f for it in group for f in it.fills)
                + "".join(c for it in group for c in it.casings)
                + "".join(s for it in group for s in it.strokes)
                + "".join(c for it in group for c in it.centers)
                + "".join("".join(it.markers) + ("".join(it.labels) if with_labels else "") for it in group))

    def rules_steps(group: list[_Item], with_labels: bool, vp: int, z: float) -> str:
        """#357: the grid cells first; then the features that share the element passes: all their fills, then their
        casings, main strokes, center lines and markers; then the features drawn whole, one after the other. *group*
        is in rule order already."""
        def whole(it: _Item) -> bool:
            if opts.feature_pass_order == "per-feature":
                return (it.feature, it.viz_pass) in tested_features
            return (vp, z, it.layer) in whole_groups

        feats = [it for it in group if not it.coverage]
        if opts.opacity != "whole":
            return ("".join(f for it in group if it.coverage for f in it.fills)
                    + steps([it for it in feats if not whole(it)], with_labels)
                    + "".join(steps([it], with_labels) for it in feats if whole(it)))
        # /rec/core/opacity-together as Jérôme put it on #357 (Dec 20): the translucent features that the same rules
        # select, with an `opacity` that doesn't come from a feature property, are one group, drawn element by
        # element; such a group, and a translucent feature whose `opacity` comes from a feature property, is
        # composited at its place in the rule order, in the step of its first element (its fills if it has any,
        # else its casings and so on). The features drawn whole are composited one feature pass at a time.
        units: dict[tuple, list[_Item]] = {}
        for it in feats:
            if whole(it):
                continue
            if it.opacity >= 1:
                key: tuple = ("opaque", it.seq, it.feature_pass)
            elif _opacity_per_feature(it.rule, opacity_rules):
                key = ("feature", it.seq, it.feature_pass)
            else:
                key = ("rules", it.rule, it.opacity)
            units.setdefault(key, []).append(it)
        kinds = ("fills", "casings", "strokes", "centers", "markers")

        def first_step(unit: list[_Item]) -> str:
            return next((k for k in kinds if any(getattr(it, k) for it in unit)), "markers")

        out = "".join(f for it in group if it.coverage for f in it.fills)
        for kind in kinds:
            for key, unit in units.items():  # in rule order, as *group* is
                if key[0] == "opaque":
                    out += "".join(x for it in unit for x in getattr(it, kind))
                    if kind == "markers" and with_labels:
                        out += "".join(lb for it in unit for lb in it.labels)
                elif first_step(unit) == kind:
                    out += _opacity_group(svg, view, (None, unit[0].opacity), steps(unit, False), unit)
        for it in feats:
            if whole(it):
                out += (_opacity_group(svg, view, (None, it.opacity), steps([it], False), [it]) if it.opacity < 1
                        else steps([it], with_labels))
        return out

    opacity_rules = _opacity_rules(style)
    by_step = lambda it: (it.seq, it.feature_pass)  # noqa: E731
    by_type_step = lambda it: (it.layer_rank, it.feature_rank, it.seq, it.feature_pass)  # noqa: E731
    grouped_across_passes: set[tuple] = set()
    for vp in sorted({it.viz_pass for it in items}):
        for z in sorted({it.z for it in items if it.viz_pass == vp}):
            slot = sorted((it for it in items if it.z == z and it.viz_pass == vp),
                          key=by_type_step if opts.rule_order == "rules-by-type" else by_step)
            if opts.rule_order == "rules":
                # #357: the data layers of a zOrder are drawn together, in the order of the rules; rules_steps
                # makes the groups of translucent features (Jérôme, Dec 20).
                part = sorted(slot, key=lambda it: (not it.coverage, it.rule, it.seq, it.feature_pass))
                svg.body.append(rules_steps(part, True, vp, z))
                continue
            if opts.casing_layers == "per-layer" or whole_feature:
                parts = [[it for it in slot if it.layer == lyr] for lyr in dict.fromkeys(it.layer for it in slot)]
            else:
                parts = [slot]
            for part in parts:
                groups: dict[tuple | None, list[_Item]] = {}
                for it in part:
                    key = (it.layer, it.opacity) if opts.opacity == "whole" and it.opacity < 1 else None
                    groups.setdefault(key, []).append(it)
                for key, group in groups.items():
                    if key and opts.opacity_passes == "all-passes":
                        if (key, z) in grouped_across_passes:
                            continue
                        grouped_across_passes.add((key, z))
                        same = [it for it in items if (it.layer, it.opacity, it.z) == (*key, z)]
                        group = sorted(same, key=lambda it: (it.viz_pass, *by_step(it)))
                        body = "".join(steps([it for it in group if it.viz_pass == v], False)
                                       for v in sorted({it.viz_pass for it in group}))
                    elif opts.rule_order == "rules":
                        body = rules_steps(group, not key, vp, z)
                    elif opts.feature_pass_order == "per-feature":
                        rest = [it for it in group if (it.feature, it.viz_pass) not in tested_features]
                        body = steps(rest, not key) + "".join(steps([it], not key) for it in group
                                                              if (it.feature, it.viz_pass) in tested_features)
                    elif (vp, z, group[0].layer) in whole_groups:
                        body = "".join(steps([it], not key) for it in group)  # each feature pass of each feature
                    else:
                        body = steps(group, not key)
                    svg.body.append(_opacity_group(svg, view, key, body, group) if key else body)
        if opts.label_pass == "on-top" and opts.label_viz_pass == "own-pass":
            svg.body.extend(lb.svg for lb in sorted(placed, key=lambda lb: lb.seq) if lb.viz_pass == vp)
    if opts.label_pass == "on-top" and opts.label_viz_pass == "after-all":
        svg.body.extend(lb.svg for lb in sorted(placed, key=lambda lb: lb.seq))
    LAST_NULL_REPORTS[:] = null_reports
    if null_reports:
        # /rec/parameter-values/report-null: reported in the SVG, one line per property.
        keys = sorted({str(k) for k, _ in null_reports})
        svg.body.append(f"<!-- NULL values: {len(null_reports)} for {', '.join(keys)} -->")
    return svg.text()


def _opacity_group(svg: _Svg, view: View, key: tuple, body: str, group: list[_Item]) -> str:
    """The translucent group of *body* with *key*'s opacity; its labels (with label_pass "with-feature") after it."""
    # The same as opacity="…" on the group, but as a filter whose region is the map: resvg (0.5.0) drops the
    # tinted images of an opacity group reaching far beyond a nested <svg>, as each panel of the document
    # figures is.
    fid = svg.new_id("op")
    svg.defs.append(f'<filter id="{fid}" filterUnits="userSpaceOnUse" x="0" y="0" width="{view.width}" '
                    f'height="{view.height}" color-interpolation-filters="sRGB"><feComponentTransfer>'
                    f'<feFuncA type="linear" slope="{key[1]:g}"/></feComponentTransfer></filter>')
    return f'<g filter="url(#{fid})">{body}</g>' + "".join(lb for it in group for lb in it.labels)


__all__ = ["Grid", "Layer", "View", "render", "to_px"]
