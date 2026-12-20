"""Renders, CartoSym-JSON and AsciiDoc blocks for the examples in the Part 1 document.

Usage: python -m cartosym_draft.doc_examples [--spec ../cartographic-symbology] [name ...]

For each example below, reads ``1-core/examples/<name>.cscss`` from the spec
repository, converts it to CartoSym-JSON with pycartosym 0.9.0 (one fix-up: `cap` in
`casing` and `center`, which pycartosym drops; PYCARTOSYM_GAPS is empty), validates the JSON against the spec's schema, renders
it with the draft renderer on the Rondane data (Kartverket N50, the elevation
model and a Sentinel-2 scene) and writes:

- ``1-core/examples/<name>.cs.json``: the CartoSym-JSON;
- ``1-core/figures/examples/<name>.jpg``: the render, one panel per scale or per variant (JPEG at quality 88
  without chroma subsampling: a third of the size of a PNG, with no visible difference on these maps);
- ``1-core/examples/<name>.adoc``: the render above the CartoSym-CSS, for the document to include; the
  examples of the CartoSym-CSS clause add a link to their CartoSym-JSON (JSON_BASE_URL, #230).

The use cases of Annex C (subdir "gallery") are in ``1-core/examples/gallery/<topic>.*`` and
``1-core/figures/examples/gallery/``, named by topic, not numbered (#311).

The gallery maps (GALLERY_EXAMPLES, subdir "maps") are not in the document: their style, JSON and render are in this
repository's ``gallery/maps``, with an ``index.html`` that shows them on GitHub Pages.

The requirement figures (REQUIREMENT_EXAMPLES) are vignettes: small panels of one place, each changing one
value of the style (or the view), with pale lakes as the only context. The numbered examples and the gallery
maps are drawn over a context of land cover, relief and rivers
that is not part of the style; the figure caption says so.
"""

from __future__ import annotations

import argparse
import base64
import copy
import datetime
import html
import io
import json
import logging
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema
import pycartosym

from . import n50, sample_data
from .options import Options
from .coverage import Grid
from .render import MM_PER_PX, Layer, View, render

ROOT = Path(__file__).resolve().parent.parent.parent
DRAFT = Options()  # the draft as written, including the default Dot marker

# The view's time, for viz.date and viz.timeInterval (validDate in the N50 layers runs from 1988 to 2026).
VIEW_DATE = datetime.date(2026, 11, 14)
TIME_INTERVAL = (datetime.date(1980, 1, 1), VIEW_DATE)

MYSUSAETER = (15239, 3983)  # local metres from the south-west corner of the Rondane box
MYRTJORNA = (38200, 11700)
RONDVASSBU = (21624, 11147)
WHOLE = (22500, 15000)  # centre of the 45 x 30 km box
WHOLE_SD = 45000 / (900 * MM_PER_PX / 1000)  # 900 px across the whole box: 1:178 571
WHOLE_SD_600 = 45000 / (600 * MM_PER_PX / 1000)  # 600 px across: 1:267 857


@dataclass
class Panel:
    scale: float  # scale denominator
    center: tuple[float, float]
    width: int = 440
    height: int = 300

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        m = self.scale * MM_PER_PX / 1000  # metres per pixel
        cx, cy = self.center
        return (cx - self.width * m / 2, cy - self.height * m / 2, cx + self.width * m / 2, cy + self.height * m / 2)

    @property
    def label(self) -> str:
        return f"1:{round(self.scale):,}".replace(",", " ")


@dataclass
class Variant:
    """One panel of a vignette: the example's style with one snippet replaced, or the same style in another view."""
    label: str  # shown under the panel
    # (snippet of the CSS file, what replaces it in this panel), or a list of such pairs
    replace: tuple[str, str] | list[tuple[str, str]] | None = None
    panel: Panel | None = None  # another view than the example's first panel
    time_interval: tuple[datetime.date, datetime.date] | None = None
    system: dict = field(default_factory=dict)  # System Identifiers set differently for this panel
    variables: dict = field(default_factory=dict)  # variables the application sets at run time for this panel

    @property
    def replacements(self) -> list[tuple[str, str]]:
        return [] if self.replace is None else [self.replace] if isinstance(self.replace, tuple) else self.replace

    @property
    def shows_file(self) -> bool:
        """Whether this panel's style is the one in the .cscss file (printed under the figure)."""
        return all(old == new for old, new in self.replacements)


@dataclass
class DocExample:
    name: str  # file stem in 1-core/examples (or in its subdir)
    title: str  # figure caption
    layers: list[str]
    panels: list[Panel]
    # True: land cover, relief and rivers; "relief": the relief shadows only; "water": pale lakes only; False: none
    context: bool | str = True
    background: str = "#ffffff"  # under the style, where there is no context
    area: str = "rondane"  # the N50 data of n50.AREAS
    notes: list[str] = field(default_factory=list)
    # "requirements": the figures under the requirements; "gallery": the use cases of Annex C (#311);
    # "maps": the maps kept aside in this repository's gallery/maps
    subdir: str = ""
    requirements: list[str] = field(default_factory=list)
    time_interval: tuple[datetime.date, datetime.date] = TIME_INTERVAL
    # A vignette: small panels of the same place, each with one value changed (option D on #192).
    variants: list[Variant] = field(default_factory=list)
    varies: str = ""  # what the panels differ in, for the caption
    legend: list[str] = field(default_factory=list)  # what the symbols in the map show, a list under the text

    def views(self) -> list[tuple[Panel, tuple[datetime.date, datetime.date]]]:
        """The panel and time interval of each rendered panel."""
        if not self.variants:
            return [(p, self.time_interval) for p in self.panels]
        return [(v.panel or self.panels[0], v.time_interval or self.time_interval) for v in self.variants]

    def styles_css(self, css: str) -> list[str]:
        """The CSS of each rendered panel."""
        out = []
        for v in self.variants or [Variant("")]:
            panel_css = css
            for old, new in v.replacements:
                if panel_css.count(old) != 1:
                    raise ValueError(f"{self.name}: snippet {old!r} is {panel_css.count(old)} times in the CSS, not once")
                panel_css = panel_css.replace(old, new)
            out.append(panel_css)
        return out


# Further anchors, in local metres
OTTA_ROADS = (5000, 6500)  # E6, Rv 15 and county roads near Otta
WINDING_2618 = (3500, 13650)  # county road 2618 winding up the hillside
RONDSLOTTET = (24760, 14925)
RONDVASSBU_WIDE = (22000, 12500)
MYSUSAETER_WIDE = (16000, 6000)
SEL = (7000, 5800)  # the E6, Rv 15 and county roads in the Sel valley
SELSVERKET = (8250, 3600)  # the E6 and the municipal roads of Selsverket
SEL_600 = (8600, 5800)  # SEL for a 600 px panel, inside the data's box
PARK_WEST_EDGE = (12000, 9000)  # the west edge of Rondane national park, above Mysusæter
SELSVERKET_UNITS = (8000, 3800)
SELSVERKET_CASING = (7300, 3300)
DORAALSETER_WIDE = (23900, 24800)  # Dørålseter, Nedre Dørålseter and Ellandkollbua
DORAALSETER = (23130, 24400)
DORAALSETER_4000 = (23200, 24400)
# Annex C's rendering-pass examples are in Oslo (local metres from the south-west corner of n50.AREAS["oslo"]):
# Rondane's single railway crosses a road on a bridge only a few times, too few for GeoServer's use case.
OSLO = (1950, 1250)  # Oslo S to Kværner: Rv 162 over the station's tracks, railway bridges at Kværner, E18 tunnels
# The height above the river (#295) is south of Alta (local metres from the south-west corner of n50.AREAS["alta"]): Rondane's 50 m grid
# is far too coarse for the height above a river.
ALTA = (2200, 3300)  # Altaelva's braided reach at Borkhus, south of Alta
ALTA_NOTES = ["The coverage is the height of the ground above the water surface of Altaelva, computed beforehand "
              "from Kartverket's terrain model (NHM DTM, from airborne laser scanning) and the river polygons and "
              "centre lines of N50 Kartdata, at 4 m cells: a relative elevation model. The style only maps it to "
              "colors.",
              "Most entries of the `colorMap` lie in the first metres above the river, where the channels and "
              "bars of the valley floor are; values below the first entry (0) and above the last (18) take the color "
              "of that entry."]
PASSES_BACKGROUND = "#f1eee8"  # warm paper: the land where N50 has no land cover
PASSES_NOTES = ["`z_order` is 0 in a tunnel, 1 on the ground and 2 on a bridge, from N50's `medium`.",
                "The pale land cover and sea, the scale bar and the credit are context, not part of the style."]
# The same symbols in both examples; no county road lies in this view, so its rule draws nothing here
PASSES_LEGEND = ["Coral with a dark red edge: European roads.",
                 "Amber with a brown edge: national roads.",
                 "White with a grey-brown edge: municipal and private roads.",
                 "Thin slate line with white dashes: railways, the metro included.",
                 "Wide white band with dark edges beneath a railway: a railway bridge.",
                 "Faded: roads and railways in a tunnel.",
                 "Roads and railways on a bridge are drawn over what they cross, and roads over railways at the "
                 "same level."]
PASSES_12 = ("Each `z_order` level takes four visualization passes, from `4 * z_order` to `4 * z_order + 3`: the "
             "outer lines of the roads (and of the railway bridges), the white of the railway bridges, the railways, "
             "then the inner lines of the roads. Within a pass, `zOrder` draws larger roads over smaller ones.")
PASSES_13 = ("Each `z_order` level takes two `zOrder` values: the railways, then the roads. The railways on bridges "
             "are drawn feature by feature, each with its white band in feature pass -1 and then the railway on it, "
             "while the casings of all the roads at one level are drawn beneath all their main strokes.")


EXAMPLES = [
    DocExample("1-core", "Land cover with the default symbolizer (Rondane, N50 Kartdata)", ["Landcover"],
               [Panel(50000, MYSUSAETER_WIDE, 900, 600)],
               notes=["No fill, stroke or marker is set, so the default values apply: each polygon is drawn with "
                      "the default fill and stroke and the default Dot at its centroid, all at 50 % opacity."]),
    DocExample("2-vector-polygon", "Land cover in Rondane (N50 Kartdata) around Myrtjørna", ["Landcover"],
               [Panel(50000, MYRTJORNA), Panel(8000, MYRTJORNA)]),
    DocExample("3-vector-line", "Roads in Sel by road class, with the E6 through Selsverket (N50 Kartdata)", ["Roads"],
               [Panel(100000, SEL), Panel(5000, SELSVERKET)]),
    DocExample("4-vector-point", "Tourist cabins in Dørålen, Rondane (N50 Kartdata)", ["Huts"],
               [Panel(50000, DORAALSETER_WIDE, 280), Panel(8000, DORAALSETER, 280),
                Panel(4000, DORAALSETER_4000, 340)]),
    DocExample("5-coverage-dem", "Elevation of Rondane with a color map", ["Elevation"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context="relief"),
    DocExample("6-coverage-sentinel2", "Sentinel-2 L2A over Rondane (1 September 2024) in natural color", ["sentinel2-l2a"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context=False),
    DocExample("7-coverage-ndvi", "NDVI of the same Sentinel-2 scene with a color map", ["sentinel2-l2a"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context="relief"),
    DocExample("8-coverage-hillshading", "Elevation of Rondane with hill shading and a color map", ["Elevation"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context=False),
    DocExample("9-coverage-hillshading-opacity", "Hill shading of Rondane with an opacity map", ["Elevation"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context=False),
    DocExample("protected-areas", "Protected areas around Rondane by kind of protection (N50 Kartdata)",
               ["ProtectedAreas"], [Panel(WHOLE_SD, WHOLE, 900, 600)], subdir="gallery"),
    DocExample("rondane-overview", "Overview map of Rondane from several N50 layers and the elevation model",
               ["Elevation", "Landcover", "Rivers", "Roads", "ProtectedAreas", "Municipalities", "Places"],
               [Panel(WHOLE_SD, WHOLE, 900, 600)], context=False, subdir="gallery"),
    DocExample("visualization-passes", "Roads and railways from Oslo S to Kværner, Oslo, in visualization passes (N50 Kartdata)",
               ["Transport"], [Panel(12500, OSLO, 900, 600)], context="city",
               background=PASSES_BACKGROUND, area="oslo", notes=[*PASSES_NOTES, PASSES_12],
               legend=PASSES_LEGEND, subdir="gallery"),
    DocExample("feature-passes", "Roads and railways from Oslo S to Kværner, Oslo, with casings and a feature pass (N50 Kartdata)",
               ["Transport"], [Panel(12500, OSLO, 900, 600)], context="city",
               background=PASSES_BACKGROUND, area="oslo", notes=[*PASSES_NOTES, PASSES_13],
               legend=PASSES_LEGEND, subdir="gallery"),
    DocExample("height-above-river", "Height above the river of Altaelva south of Alta with a color map",
               ["HeightAboveRiver"], [Panel(25000, ALTA, 600, 900)], context=False, area="alta",
               notes=ALTA_NOTES, subdir="gallery"),  # #295
]


def _gallery(name, title, requirements, layers, panels, **kw) -> DocExample:
    return DocExample(name, title, layers, panels, subdir="maps", requirements=requirements, **kw)


# Maps with context that combine a requirement with the land cover, relief and rivers around it. They were the
# requirement figures until the vignettes below replaced them (Jérôme on #185 and #192: vignettes with a range of
# values and no distractions in the requirement classes; a gallery of fuller maps kept aside). Not included in
# the document; their files are in gallery/maps of this repository (removed from #192 on Nov 20, as Maxime asked).
GALLERY_EXAMPLES = [
    _gallery("core-rules", "Rules, nested rules and visibility on the land cover around Myrtjørna",
         ["/req/core/rules", "/req/core/selector", "/req/core/nested", "/req/core/symbolizer", "/req/core/visibility",
          "/req/core/layers", "/req/core/expressions-field-identifiers"],
         ["Landcover"], [Panel(25000, MYRTJORNA, 600, 400)],
         notes=["Open land is not drawn (visibility false); the light grey shapes under it are the context."]),
    _gallery("core-opacity", "Symbolizer opacity on Rondane national park, fill and wide stroke together",
         ["/req/core/opacity", "/rec/core/opacity-together"], ["ProtectedAreas"],
         [Panel(100000, PARK_WEST_EDGE, 600, 400)]),
    _gallery("core-z-order", "zOrder: rivers above roads at Mysusæter", ["/req/core/z-order"], ["Roads", "Rivers"],
         [Panel(20000, MYSUSAETER, 600, 400)]),
    _gallery("core-instances", "Changing one member of the stroke in a nested rule", ["/req/core/instances"], ["Roads"],
         [Panel(100000, SEL_600, 600, 400)]),
    _gallery("core-parameters", "Dot size computed from the elevation of each spot height", ["/req/core/parameters"],
         ["SpotHeights"], [Panel(100000, RONDSLOTTET, 600, 400)],
         notes=["The size is an arithmetic expression, so this style also needs the \"Parameter Values\" and "
                "\"Arithmetic\" requirements classes."]),
    _gallery("core-time", "Roads updated in the visualization's time interval (1 January 2020 to 14 November 2026)",
         ["/req/core/time"], ["Roads"], [Panel(50000, OTTA_ROADS, 600, 400)],
         time_interval=(datetime.date(2020, 1, 1), VIEW_DATE)),
    _gallery("vector-fill-stroke", "Fill and stroke of forest, bogs and lakes at Mysusæter",
         ["/req/vector/fill", "/req/vector/stroke"], ["Landcover"], [Panel(25000, MYSUSAETER, 600, 400)]),
    _gallery("vector-units", "Stroke widths in metres, pixels and millimetres at two scales", ["/req/vector/units"],
         ["Roads"], [Panel(8000, SELSVERKET_UNITS), Panel(20000, SELSVERKET_UNITS)]),
    _gallery("vector-marker-dot", "Dot markers on cabins (points), marked paths (line vertices) and lakes (centroids)",
         ["/req/vector/marker", "/req/vector/dot", "/req/vector/graphics"], ["Landcover", "Roads", "Huts"],
         [Panel(30000, RONDVASSBU, 600, 400)]),
    _gallery("vector-image", "An Image marker on the tourist cabins, colored by service", ["/req/vector/image"], ["Huts"],
         [Panel(WHOLE_SD_600, WHOLE, 600, 400)]),
    _gallery("vector-text", "Text markers on the peaks above 1900 m", ["/req/vector/text", "/req/vector/fonts"], ["Places"],
         [Panel(100000, RONDSLOTTET, 600, 400)]),
    _gallery("casing", "Casing and center line of the roads at Selsverket, Sel", ["/req/casing/casing", "/req/casing/center"],
         ["Roads"], [Panel(25000, SELSVERKET_CASING, 600, 400)]),
    _gallery("dashes", "Dashed paths around Rondvassbu", ["/req/dashes/dash-pattern", "/req/dashes/dash-offset"],
         ["Roads"], [Panel(30000, RONDVASSBU, 600, 400)]),
    _gallery("hatches", "Hatch fills on the land cover around Myrtjørna", ["/req/hatches/hatch", "/req/hatches/width",
         "/req/hatches/angle", "/req/hatches/distance"], ["Landcover"], [Panel(20000, MYRTJORNA, 600, 400)]),
    _gallery("stipples-dot-patterns", "Stipple and dot pattern fills on the land cover around Myrtjørna",
         ["/req/stipples/ratio", "/req/dot-patterns/dotpattern", "/req/dot-patterns/distance"], ["Landcover"],
         [Panel(20000, MYRTJORNA, 600, 400)]),
    _gallery("font-outlines", "Font outlines on peak names over the relief", ["/req/font-outlines/outline",
         "/req/font-outlines/size", "/req/font-outlines/opacity", "/req/font-outlines/color"], ["Elevation", "Places"],
         [Panel(100000, RONDSLOTTET, 600, 400)], context=False),
    _gallery("labels-priority", "Peak labels placed by priority (elevation), overlapping labels left out",
         ["/req/labels/label", "/req/labels/placement", "/rec/labels/overlap"], ["Places"],
         [Panel(150000, RONDSLOTTET, 600, 400)]),
    _gallery("labels-spacing", "Road numbers repeated along the roads near Otta", ["/req/labels/placement"], ["Roads"],
         [Panel(50000, OTTA_ROADS, 600, 400)]),
    _gallery("coverage-opacity-map", "An opacity map on the elevation of Rondane", ["/req/coverage/opacity-map",
         "/rec/coverage/map-interpolation"], ["Elevation"], [Panel(WHOLE_SD_600, WHOLE, 600, 400)], context=False),
    _gallery("hill-shading-sun", "Hill shading with the sun in the south-east, without a hill-shading color map",
         ["/req/hill-shading/hill-shading", "/req/hill-shading/factor", "/req/hill-shading/sun"], ["Elevation"],
         [Panel(WHOLE_SD_600, WHOLE, 600, 400)], context=False),
]


VW, VH = 300, 200  # the size of a vignette panel
LJOSABELGEN = (16150, 12650)  # five named peaks within 2 x 1.4 km
SMUKSJOSETER = (10079, 12795)  # a cabin clear of the path, a lake centroid and a dozen path vertices
ARROW_PATH = (701, 9377)  # a winding path of 1.4 km, alone in view, no other path within 40 m of its ends
ATNSJOEN = (40950, 8950)  # a curved lake whose centroid lies on land
GRONBAKKTJONNE = (4235, 25985)  # a lake with two islands whose centroid is not in the water


def _vig(name, title, requirements, layers, at: Panel, varies: str, variants: list[Variant], **kw) -> DocExample:
    kw.setdefault("context", "water")
    return DocExample(name, title, layers, [at], subdir="requirements", requirements=requirements,
                      variants=variants, varies=varies, **kw)


def _single(name, title, requirements, layers, at: Panel, **kw) -> DocExample:
    kw.setdefault("context", "water")
    return DocExample(name, title, layers, [at], subdir="requirements", requirements=requirements, **kw)


def _values(snippet: str, values: list[tuple[str, str]]) -> list[Variant]:
    """Variants replacing *snippet* by each (label, replacement); the one equal to *snippet* is the file's style."""
    return [Variant(label, (snippet, new)) for label, new in values]


# The requirement figures: one vignette under each requirement whose effect a map can show (Jérôme, Nov 20: a
# vignette under each requirement), each of small panels changing one value (agreed with the Part 1 editor,
# following Jérôme on #185 and #192). The first requirement of each is the one it is placed under
# (tools/place_vignettes.py). The pale lakes under vector vignettes are the only context.
POND_NAMES = (36750, 13380)  # a dozen named ponds within 2 x 1.4 km
MOUNTAIN_DOT_SNIPPET = "Dot { size: 6 px, color: #b8322a }"
_LAKES = "Landcover[class = 'forest'] { fill.color: #93bf85; }\nLandcover[area < 50000] { fill.color: #e8c86a; }"
_NESTED = ("   [class = 'forest']\n   {\n      fill.color: #5e8f52;\n      [area < 50000] { fill.color: #e8c86a; }\n   }")
_LAKE_RULE = "Landcover[class = 'lake']\n{\n"
_LAKE_STROKE = "   stroke: { color: #3f7fb3; width: 1 px };\n"
_MARKER2 = "marker: { elements: [ Dot { size: 7 px, color: white }, Dot { size: 4.5 px, color: #b8322a } ] }"
_HATCH = "hatch: { width: 1 px; angle: 45; distance: 6 px }"
_DOTS = "dotpattern: { distance: { horizontal: 6 px; vertical: 6 px } }"
# /req/stipple-fills/stipple (spec #184): 32 rows of 32 bits, written as in 1-core/examples/requirements/*.cscss.
_STIPPLE_GRID4 = [0x88888888 if r % 4 == 0 else 0 for r in range(32)]


def _stipple_css(rows: list[int]) -> str:
    """The rows as `#` hexadecimal numbers (clause 16, spec #301), four to a line."""
    lines = [", ".join(f"#{v:08X}" for v in rows[i:i + 4]) for i in range(0, 32, 4)]
    return "stipple: [\n" + ",\n".join(" " * 9 + line for line in lines) + " ]"

_RGB = ("colorChannels.r: B04 / 2500;", "colorChannels.g: B03 / 2500;", "colorChannels.b: B02 / 2500;")
_COND = "size: elevation >= 1900 ? 8 : 4, color"
_LINE_DOT = "Dot { size: 7 px, color: #b8322a },\n                           "


def _rgb(r: str, g: str, b: str) -> list[tuple[str, str]]:
    return list(zip(_RGB, (f"colorChannels.r: {r};", f"colorChannels.g: {g};", f"colorChannels.b: {b};")))


def _scales(at: tuple[float, float], scales) -> list[Variant]:
    return [Variant(p.label, panel=p) for p in (Panel(s, at, VW, VH) for s in scales)]


REQUIREMENT_EXAMPLES = [
    # --- Core (clause 7)
    _vig("core-rules", "Three rules for the land cover around Myrtjørna, the later ones overriding the earlier ones",
         ["/req/core/rules"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the rules in the style",
         _values(_LAKES, [("the first rule", ""),
                          ("the first two rules", "Landcover[class = 'forest'] { fill.color: #93bf85; }"),
                          ("all three rules", _LAKES),
                          ("the last two swapped", "\n".join(reversed(_LAKES.split("\n"))))]), context=False),
    _vig("core-selector", "A rule applied only to the land cover its selector selects, around Myrtjørna",
         ["/req/core/selector"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the `selector` of the second rule",
         _values("[class = 'forest']", [("[class = 'forest']", "[class = 'forest']"), ("[class = 'bog']", "[class = 'bog']"),
                                        ("[class = 'lake']", "[class = 'lake']")]), context=False),
    _vig("core-nested", "A nested rule for the small forest patches around Myrtjørna", ["/req/core/nested"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "whether and where the rule for `area < 50000` is nested",
         _values(_NESTED, [("without the nested rule", "   [class = 'forest'] { fill.color: #5e8f52; }"),
                           ("nested in the forest rule", _NESTED),
                           ("not nested", "   [class = 'forest'] { fill.color: #5e8f52; }\n"
                                          "   [area < 50000] { fill.color: #e8c86a; }")]), context=False),
    _vig("core-symbolizer", "The default values for what no rule sets and for the land cover no rule selects, "
         "around Myrtjørna", ["/req/core/symbolizer"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH),
         "the rules around the one for the lakes",
         [Variant("a rule for the lakes only"),
          Variant("plus marker: null", (_LAKE_STROKE, _LAKE_STROKE + "   marker: null;\n")),
          Variant("and visibility: false first", [(_LAKE_STROKE, _LAKE_STROKE + "   marker: null;\n"),
                                                   (_LAKE_RULE, "Landcover { visibility: false; }\n" + _LAKE_RULE
                                                    + "   visibility: true;\n")])], context=False),
    _vig("core-visibility", "Land cover around Myrtjørna, some of it not portrayed", ["/req/core/visibility"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the land cover whose `visibility` is false",
         _values("   [class = 'bog'] { visibility: false; }",
                 [("visibility not set", ""), ("bogs: visibility false", "   [class = 'bog'] { visibility: false; }"),
                  ("all but lakes: false", "   [class <> 'lake'] { visibility: false; }")]), context=False),
    _vig("core-opacity", "Symbolizer opacity on Rondane national park, fill and wide stroke together",
         ["/req/core/opacity", "/rec/core/opacity-together"], ["ProtectedAreas"], Panel(200000, PARK_WEST_EDGE, VW, VH),
         "the Symbolizer `opacity`",
         _values("opacity: 0.45;", [("opacity: 1", "opacity: 1;"), ("opacity: 0.75", "opacity: 0.75;"),
                                    ("opacity: 0.45", "opacity: 0.45;"), ("opacity: 0.2", "opacity: 0.2;")])),
    _vig("core-z-order", "zOrder: rivers and roads at Mysusæter", ["/req/core/z-order"], ["Roads", "Rivers"],
         Panel(20000, MYSUSAETER, VW, VH), "the `zOrder` of the rivers (the roads have 1)",
         _values("   zOrder: 2;", [("Rivers zOrder: 0", "   zOrder: 0;"), ("Rivers zOrder: 2", "   zOrder: 2;")])),
    _vig("core-parameters", "Literal values for the Dot on the peaks around Rondslottet", ["/req/core/parameters"],
         ["Places"], Panel(150000, RONDSLOTTET, VW, VH), "the literal `size` and `color` of the Dot",
         _values(MOUNTAIN_DOT_SNIPPET, [("size: 3 px", "Dot { size: 3 px, color: #b8322a }"),
                                        ("size: 6 px", MOUNTAIN_DOT_SNIPPET),
                                        ("color: #1f4e79", "Dot { size: 6 px, color: #1f4e79 }"),
                                        ("color: gray", "Dot { size: 6 px, color: gray }")])),
    _vig("core-expressions-field-identifiers", "A selector on a property of the land cover around Myrtjørna",
         ["/req/core/expressions-field-identifiers"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH),
         "the property the selector of the nested rule names",
         _values("[class = 'forest']", [("[class = 'forest']", "[class = 'forest']"),
                                        ("[area > 100000]", "[area > 100000]")]), context=False),
    _vig("core-expressions-system-identifiers", "A hatch fill on the forest where the renderer supports hatches",
         ["/req/core/expressions-system-identifiers"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH),
         "whether the renderer supports the Hatch fills requirements class; the style is the same in all panels",
         [Variant("capabilities.hatches: true"),
          Variant("capabilities.hatches: false", system={"capabilities.hatches": False})]),
    _vig("core-scale", "Paths and tractor roads at Mysusæter, hidden at scales smaller than 1:40 000",
         ["/req/core/scale"], ["Roads"], Panel(20000, MYSUSAETER, VW, VH),
         "the scale; the style is the same in all panels", _scales(MYSUSAETER, (20000, 35000, 60000))),
    _vig("core-time", "Roads updated in the visualization's time interval near Otta", ["/req/core/time"], ["Roads"],
         Panel(50000, OTTA_ROADS, VW, VH), "the start of the visualization's time interval (it ends on 14 November "
         "2026); the style is the same in all panels",
         [Variant(f"from {y}-01-01", time_interval=(datetime.date(y, 1, 1), VIEW_DATE)) for y in (2022, 2018, 2010)]),
    _vig("core-layers", "A rule selecting by data layer, on the roads and rivers at Mysusæter", ["/req/core/layers"],
         ["Roads", "Rivers"], Panel(20000, MYSUSAETER, VW, VH), "the selector of the last rule",
         _values("[dataLayer.id = 'Rivers']",
                 [("[dataLayer.id = 'Rivers']", "[dataLayer.id = 'Rivers']"),
                  ("[dataLayer.id = 'Roads']", "[dataLayer.id = 'Roads']"),
                  ("[dataLayer.type = vector]", "[dataLayer.type = vector]")])),
    _vig("core-operations", "The priority of operators in a selector on the bogs and lakes near Grønbakktjønne",
         ["/req/core/operations"], ["Landcover"], Panel(20000, (5000, 26000), VW, VH), "the parentheses in the selector",
         _values("[class = 'bog' or class = 'lake' and area > 50000]",
                 [("bog or (lake and large)", "[class = 'bog' or class = 'lake' and area > 50000]"),
                  ("(bog or lake) and large", "[(class = 'bog' or class = 'lake') and area > 50000]")]),
         context=False),
    _vig("core-logical", "Logical operators in a selector on the land cover around Myrtjørna", ["/req/core/logical"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the logical operator in the selector",
         _values("[class = 'forest' or class = 'bog']",
                 [("forest or bog", "[class = 'forest' or class = 'bog']"),
                  ("forest and area > 100000", "[class = 'forest' and area > 100000]"),
                  ("not forest", "[not (class = 'forest')]")]), context=False),
    _vig("core-relational", "Relational operators selecting the peaks around Rondslottet", ["/req/core/relational"],
         ["Places"], Panel(150000, RONDSLOTTET, VW, VH), "the selector of the larger red Dots",
         _values("[elevation >= 1900]",
                 [("elevation >= 1900", "[elevation >= 1900]"), ("elevation < 1850", "[elevation < 1850]"),
                  ("between 1850 and 2000", "[elevation between 1850 and 2000]"),
                  ("name in (...)", "[name in ('Rondslottet', 'Storronden', 'Vinjeronden')]")])),
    _vig("core-instances", "Changing one member of the stroke in a nested rule", ["/req/core/instances"], ["Roads"],
         Panel(80000, SEL_600, VW, VH), "whether the nested rule that sets `stroke.color` is there",
         _values("   [class = 'county' or class = 'european'] { stroke.color: #d0483a; }\n",
                 [("without the nested rule", ""),
                  ("with it", "   [class = 'county' or class = 'european'] { stroke.color: #d0483a; }\n")])),
    _vig("core-default-values", "Default values for the stroke of the roads at Selsverket",
         ["/req/core/default-values"], ["Roads"], Panel(25000, SELSVERKET_UNITS, VW, VH),
         "the members of the stroke that are set",
         [Variant("color and width"),
          Variant("color only", ("stroke: { color: #d0483a; width: 3 px };", "stroke: { color: #d0483a };")),
          Variant("width only", ("stroke: { color: #d0483a; width: 3 px };", "stroke: { width: 3 px };"))]),
    # --- Basic Vector Features Styling (clause 8)
    _vig("vector-fill", "The fill of the lakes around Myrtjørna", ["/req/vector/fill"], ["Landcover"],
         Panel(20000, MYRTJORNA, VW, VH), "the `color` and `opacity` of the `fill`",
         _values("fill: { color: #3f7fb3 }", [("color: #3f7fb3", "fill: { color: #3f7fb3 }"),
                                              ("color: #b7d3e6", "fill: { color: #b7d3e6 }"),
                                              ("opacity: 0.4", "fill: { color: #3f7fb3; opacity: 0.4 }")]),
         context=False),
    _vig("vector-stroke", "The stroke of the lakes around Myrtjørna", ["/req/vector/stroke"], ["Landcover"],
         Panel(20000, MYRTJORNA, VW, VH), "the `color` and `width` of the `stroke`",
         _values("stroke: { color: #3f7fb3; width: 1 px }",
                 [("width: 1 px", "stroke: { color: #3f7fb3; width: 1 px }"),
                  ("width: 3 px", "stroke: { color: #3f7fb3; width: 3 px }"),
                  ("color: #b8322a", "stroke: { color: #b8322a; width: 1 px }"),
                  ("width: 0", "stroke: { color: #3f7fb3; width: 0 }")]), context=False),
    _vig("vector-units", "Stroke widths in metres, pixels and millimetres at three scales", ["/req/vector/units"],
         ["Roads"], Panel(10000, SELSVERKET_UNITS, VW, VH), "the scale; the style is the same in all panels",
         _scales(SELSVERKET_UNITS, (10000, 25000, 50000))),
    _vig("vector-marker", "A marker on a cabin (point), a marked path (line vertices) and a lake (centroid) at "
         "Smuksjøseter", ["/req/vector/marker"], ["Landcover", "Roads", "Huts"], Panel(15000, SMUKSJOSETER, VW, VH),
         "the `marker` of the first rule", _values(_MARKER2, [("marker: null", "marker: null"),
                                                              ("a marker of two Dots", _MARKER2)]), context=False),
    _vig("vector-marker-turns", "An arrow at the first and last vertex of a path, kept pointing "
         "right or turned to the path", ["/req/vector/marker"], ["Roads"],
         Panel(12000, ARROW_PATH, VW, VH), "the `at` and `turnsWithLine` of the marker placement",
         _values("placement: { at: [ lineStart, lineEnd ], turnsWithLine: true }",
                 [("turnsWithLine: false", "placement: { at: [ lineStart, lineEnd ], turnsWithLine: false }"),
                  ("turnsWithLine: true", "placement: { at: [ lineStart, lineEnd ], turnsWithLine: true }"),
                  ("at: [ lineEnd ]", "placement: { at: [ lineEnd ], turnsWithLine: true }")]), context=False),
    _vig("vector-marker-inside", "A marker inside a curved lake and a lake with islands, where the centroid may fall outside the water", ["/req/vector/marker"],
         ["Landcover"], Panel(100000, ATNSJOEN, VW, VH), "the lake",
         [Variant("Atnsjøen, a curved lake"),
          Variant("Grønbakktjønne, with islands", panel=Panel(10000, GRONBAKKTJONNE, VW, VH))], context=False),
    _vig("vector-graphics", "The position of a Dot relative to the tourist cabins in Dørålen (the blue Dot marks the "
         "cabin)", ["/req/vector/graphics"], ["Huts"], Panel(10000, DORAALSETER, VW, VH),
         "the `position` of the red Dot",
         _values("position: 10 0", [("position: 0 0", "position: 0 0"), ("position: 10 0", "position: 10 0"),
                                    ("position: 0 10", "position: 0 10"), ("position: -10 -10", "position: -10 -10")])),
    _vig("vector-dot", "Dots on the spot heights around Rondslottet", ["/req/vector/dot"], ["SpotHeights"],
         Panel(100000, RONDSLOTTET, VW, VH), "the `size` and `color` of the Dot",
         _values("Dot { size: 6 px, color: #8a5a3a }",
                 [("size: 3 px", "Dot { size: 3 px, color: #8a5a3a }"), ("size: 6 px", "Dot { size: 6 px, color: #8a5a3a }"),
                  ("size: 10 px", "Dot { size: 10 px, color: #8a5a3a }"),
                  ("color: #1f4e79", "Dot { size: 6 px, color: #1f4e79 }")])),
    _vig("vector-image", "An Image marker on the tourist cabins in Dørålen (the blue Dot marks the cabin)",
         ["/req/vector/image"], ["Huts"], Panel(10000, DORAALSETER, VW, VH),
         "the `size`, `hotSpot` and `blackTint`",
         _values("hotSpot: 50 pc 100 pc; size: 10 mm; blackTint: #b8322a;",
                 [("no size (own size, 24 px)", "hotSpot: 50 pc 100 pc; blackTint: #b8322a;"),
                  ("size: 10 mm", "hotSpot: 50 pc 100 pc; size: 10 mm; blackTint: #b8322a;"),
                  ("hotSpot: 0 0", "hotSpot: 0 0; size: 10 mm; blackTint: #b8322a;"),
                  ("blackTint: #3a7d44", "hotSpot: 50 pc 100 pc; size: 10 mm; blackTint: #3a7d44;")])),
    _vig("vector-text", "The alignment of Text graphics on the peaks around Ljosåbelgen (the Dot marks the position)",
         ["/req/vector/text"], ["Places"], Panel(52000, LJOSABELGEN, VW, VH), "the `alignment`",
         _values(", alignment: center middle",
                 [("left top (default)", ""), ("center middle", ", alignment: center middle"),
                  ("right bottom", ", alignment: right bottom"), ("center bottom", ", alignment: center bottom")])),
    _vig("vector-fonts", "The font of the peak names around Ljosåbelgen", ["/req/vector/fonts"], ["Places"],
         Panel(38000, (16265, 12780), VW, VH), "the `font`",  # room for the names at size 12 pt
         _values("font: { face: 'Arial', size: 9 pt, color: #2b2b2b }",
                 [("size: 9 pt", "font: { face: 'Arial', size: 9 pt, color: #2b2b2b }"),
                  ("size: 12 pt", "font: { face: 'Arial', size: 12 pt, color: #2b2b2b }"),
                  ("weight: bold", "font: { face: 'Arial', size: 9 pt, weight: bold, color: #2b2b2b }"),
                  ("style: italic", "font: { face: 'Arial', size: 9 pt, style: italic, color: #2b2b2b }")])),
    _vig("vector-fonts-weight", "The weight of the font of the peak names around Ljosåbelgen (Segoe UI, which has a face for each weight)",
         ["/req/vector/fonts"], ["Places"], Panel(38000, (16265, 12780), VW, VH), "the `weight`",
         _values("font: { face: 'Segoe UI', size: 9 pt, weight: bold, color: #2b2b2b }",
                 [(f"weight: {w}", f"font: {{ face: 'Segoe UI', size: 9 pt, weight: {w}, color: #2b2b2b }}")
                  for w in ("300", "normal", "600", "bold", "900")]),
         notes=["The figure draws the face of the family that is nearest to each weight (CSS Fonts 4), here the Light, "
                "Regular, Semibold, Bold and Black faces of Segoe UI; with only a regular and a bold face, 300 and "
                "normal draw regular, and 600, bold and 900 draw bold (a Renderer may use the closest available face)."]),
    # --- Basic Coverage Styling and Hill Shading (clause 9)
    _vig("coverage-color-channels", "Color channels from the bands of a Sentinel-2 scene (1 September 2024) around "
         "Myrtjørna", ["/req/coverage/color-channels"], ["sentinel2-l2a"], Panel(150000, MYRTJORNA, VW, VH),
         "the `colorChannels`",
         [Variant("B04, B03, B02 (natural)"),
          Variant("B08, B04, B03 (false color)", _rgb("B08 / 4000", "B04 / 2500", "B03 / 2500")),
          Variant("B04, B03, B02 / 1500", _rgb("B04 / 1500", "B03 / 1500", "B02 / 1500"))], context=False),
    _vig("coverage-alpha-channel", "The alpha channel of a Sentinel-2 scene over the relief around Myrtjørna",
         ["/req/coverage/alpha-channel"], ["sentinel2-l2a"], Panel(150000, MYRTJORNA, VW, VH), "the `alphaChannel`",
         _values("alphaChannel: 0.5;", [("alphaChannel: 1", "alphaChannel: 1;"), ("alphaChannel: 0.5", "alphaChannel: 0.5;"),
                                        ("alphaChannel: 0.2", "alphaChannel: 0.2;")]), context="relief"),
    _vig("coverage-single-channel", "One band of a Sentinel-2 scene around Myrtjørna through a grey color map",
         ["/req/coverage/single-channel"], ["sentinel2-l2a"], Panel(150000, MYRTJORNA, VW, VH), "the `singleChannel`",
         _values("singleChannel: B08;", [("singleChannel: B02", "singleChannel: B02;"),
                                         ("singleChannel: B04", "singleChannel: B04;"),
                                         ("singleChannel: B08", "singleChannel: B08;")]), context=False),
    _vig("coverage-color-map", "A color map on the elevation of Rondane", ["/req/coverage/color-map"], ["Elevation"],
         Panel(WHOLE_SD_600 * 2, WHOLE, VW, VH), "the `colorMap`",
         _values("colorMap: [ 500 #7d9a6a, 1300 #d6c79e, 2100 #9c8f84 ];",
                 [("two entries", "colorMap: [ 500 #4f7a4a, 2100 #f4f1ee ];"),
                  ("three entries", "colorMap: [ 500 #7d9a6a, 1300 #d6c79e, 2100 #9c8f84 ];"),
                  ("five entries", "colorMap: [ 500 #4f7a4a, 900 #8fae74, 1300 #d6c79e, 1700 #b39a7c, 2100 #f4f1ee ];")]),
         context=False),
    _vig("coverage-opacity-map", "An opacity map on the elevation of Rondane", ["/req/coverage/opacity-map",
         "/rec/coverage/map-interpolation"], ["Elevation"], Panel(WHOLE_SD_600 * 2, WHOLE, VW, VH), "the `opacityMap`",
         _values("\n   opacityMap: [ 700 0.0, 900 1.0 ];",
                 [("no opacityMap", ""), ("fades out below 900 m", "\n   opacityMap: [ 700 0.0, 900 1.0 ];"),
                  ("fades out below 1500 m", "\n   opacityMap: [ 1300 0.0, 1500 1.0 ];")]),
         context=False),
    _vig("hill-shading-hill-shading", "Hill shading of Rondane at three scales", ["/req/hill-shading/hill-shading"],
         ["Elevation"], Panel(150000, WHOLE, VW, VH), "the scale; the style is the same in all panels",
         _scales(WHOLE, (150000, 250000, 400000)), context=False),
    _vig("hill-shading-factor", "Hill shading with different factors (sun at the default azimuth 315, elevation 45)",
         ["/req/hill-shading/factor"], ["Elevation"], Panel(150000, RONDSLOTTET, VW, VH), "the `factor`",
         _values("factor: 3", [("factor: 0 (off)", "factor: 0"), ("factor: 0.5", "factor: 0.5"),
                               ("factor: 1", "factor: 1"), ("factor: 3", "factor: 3")]),
         context=False),
    _vig("hill-shading-sun", "Hill shading with the sun from different directions", ["/req/hill-shading/sun"],
         ["Elevation"], Panel(150000, RONDSLOTTET, VW, VH), "the `azimuth` of the `sun`",
         _values("azimuth: 315", [("azimuth: 315, the default", "azimuth: 315"), ("azimuth: 45", "azimuth: 45"),
                                  ("azimuth: 135", "azimuth: 135"), ("azimuth: 225", "azimuth: 225")]),
         context=False),
    _vig("hill-shading-color-map", "A color map on the computed shade of Rondane", ["/req/hill-shading/color-map"],
         ["Elevation"], Panel(150000, RONDSLOTTET, VW, VH), "the `colorMap` of the `hillShading`",
         _values("colorMap: [ 0 #2f3a42, 1 #ffffff ]",
                 [("[ 0 #2f3a42, 1 #ffffff ]", "colorMap: [ 0 #2f3a42, 1 #ffffff ]"),
                  ("[ 0 #3a2c1e, 1 #f6edd4 ]", "colorMap: [ 0 #3a2c1e, 1 #f6edd4 ]"),
                  ("[ 0 #1f4e79, 0.5 #9fb7c9, 1 #ffffff ]", "colorMap: [ 0 #1f4e79, 0.5 #9fb7c9, 1 #ffffff ]")]),
         context=False),
    _vig("hill-shading-opacity-map", "An opacity map on the computed shade, over the land cover around Myrtjørna",
         ["/req/hill-shading/opacity-map"], ["Landcover", "Elevation"], Panel(150000, MYRTJORNA, VW, VH),
         "the `opacityMap` of the `hillShading`",
         _values("opacityMap: [ 0 0.8, 0.7 0.0 ]", [(f"[ {m} ]", f"opacityMap: [ {m} ]") for m in
                                                    ("0 0.8, 1 0.0", "0 0.8, 0.7 0.0", "0 0.4, 0.7 0.0")]),
         context=False),
    # --- Labeling and Font Outlines (clause 10)
    _vig("labels-label", "Pond names drawn as a marker or as a label, with the lakes drawn above them",
         ["/req/labels/label"], ["Landcover", "Places"], Panel(25000, POND_NAMES, VW, VH),
         "whether the Text is in the `marker` or the `label`",
         _values("label: { elements: [ Text", [("in the marker", "marker: { elements: [ Text"),
                                              ("in the label", "label: { elements: [ Text")]), context=False),
    _vig("labels-placement-priority", "Peak labels placed by priority, overlapping labels left out",
         ["/req/labels/placement", "/rec/labels/overlap"], ["Places"],
         Panel(250000, RONDSLOTTET, VW, VH), "the `priority` of the label placement",
         _values(",\n               placement: { priority: elevation }",
                 [("no priority", ""), ("priority: elevation", ",\n               placement: { priority: elevation }"),
                  # Part 1 has no unary minus (only `not` is unary), so -elevation would not validate.
                  ("priority: 0 - elevation", ",\n               placement: { priority: 0 - elevation }")])),
    _vig("labels-placement-spacing", "Road numbers repeated along the roads near Otta", ["/req/labels/placement"],
         ["Roads"], Panel(50000, OTTA_ROADS, VW, VH), "the `minSpacing` of the label placement",
         _values("minSpacing: 80", [("minSpacing: 40", "minSpacing: 40"), ("minSpacing: 80", "minSpacing: 80"),
                                    ("minSpacing: 200", "minSpacing: 200")])),
    # /req/labels/line (#142): build with --label-lines curved until it is on the spec's main.
    _vig("labels-line", "Road numbers laid along the roads near Otta, with a Dot in front of each number",
         ["/req/labels/line"], ["Roads"], Panel(50000, OTTA_ROADS, VW, VH), "the graphical elements of the label",
         _values(_LINE_DOT, [("a Text", ""), ("a Dot and a Text", _LINE_DOT)])),
    _vig("labels-line-curves", "Road numbers laid along the winding county road 2618, bent with the road or kept straight",
         ["/req/labels/line"], ["Roads"], Panel(50000, WINDING_2618, VW, VH), "the `curvesWithLine` of the placement",
         _values("curvesWithLine: false", [("curvesWithLine: true", "curvesWithLine: true"),
                                           ("curvesWithLine: false", "curvesWithLine: false")])),
    _vig("labels-line-alternate", "A Dot and a road number along the roads near Otta, together or in turn",
         ["/req/labels/line"], ["Roads"], Panel(50000, OTTA_ROADS, VW, VH), "the `alternate` of the placement",
         _values("alternate: true", [("alternate: false", "alternate: false"), ("alternate: true", "alternate: true")])),
    _vig("font-outlines-outline", "An outline around the peak names over the relief", ["/req/font-outlines/outline"],
         ["Elevation", "Places"], Panel(100000, RONDSLOTTET, VW, VH), "the `outline` of the font",
         _values(", outline: { size: 2, color: white }", [("no outline", ""),
                                                         ("outline", ", outline: { size: 2, color: white }")]),
         context=False),
    _vig("font-outlines-size", "The size of the outline around the peak names", ["/req/font-outlines/size"],
         ["Elevation", "Places"], Panel(100000, RONDSLOTTET, VW, VH), "the `size` of the outline",
         _values("outline: { size: 2,", [("size: 1", "outline: { size: 1,"), ("size: 2", "outline: { size: 2,"),
                                         ("size: 3.5", "outline: { size: 3.5,")]), context=False),
    _vig("font-outlines-opacity", "The opacity of the outline around the peak names", ["/req/font-outlines/opacity"],
         ["Elevation", "Places"], Panel(100000, RONDSLOTTET, VW, VH), "the `opacity` of the outline",
         _values("opacity: 0.6", [("opacity: 0.3", "opacity: 0.3"), ("opacity: 0.6", "opacity: 0.6"),
                                  ("opacity: 1", "opacity: 1")]), context=False),
    _vig("font-outlines-color", "The color of the outline around the peak names", ["/req/font-outlines/color"],
         ["Elevation", "Places"], Panel(100000, RONDSLOTTET, VW, VH), "the `color` of the outline",
         _values("color: white }", [("color: white", "color: white }"), ("color: #f3e7b8", "color: #f3e7b8 }"),
                                    ("color: #e8a090", "color: #e8a090 }")]), context=False),
    # --- Dashes, Casing and Centerline (clause 11)
    _vig("dashes-dash-pattern", "Dash patterns on the paths at Rondvassbu", ["/req/dashes/dash-pattern"], ["Roads"],
         Panel(12000, RONDVASSBU, VW, VH), "the `dashPattern`",
         _values("; dashPattern: [ 10 px, 10 px ]",
                 [("no dashPattern", ""), ("[ 10 px, 10 px ]", "; dashPattern: [ 10 px, 10 px ]"),
                  ("[ 8 px, 3 px, 2 px, 3 px ]", "; dashPattern: [ 8 px, 3 px, 2 px, 3 px ]"),
                  ("[ 2 mm, 1 mm ]", "; dashPattern: [ 2 mm, 1 mm ]")])),
    _vig("dashes-dash-offset", "A dash offset on the paths at Rondvassbu", ["/req/dashes/dash-offset"], ["Roads"],
         Panel(12000, RONDVASSBU, VW, VH), "the `dashOffset`",
         _values("; dashOffset: 5 px", [("no dashOffset", ""), ("dashOffset: 5 px", "; dashOffset: 5 px"),
                                        ("dashOffset: 10 px", "; dashOffset: 10 px")])),
    _vig("casing-casing", "Casing of the roads at Selsverket, Sel", ["/req/casing/casing"],
         ["Roads"], Panel(25000, (7900, 3300), VW, VH), "the `casing` of the stroke",
         _values("; casing: { color: #8c8172; width: 1 px }",
                 [("no casing", ""), ("casing 1 px", "; casing: { color: #8c8172; width: 1 px }"),
                  ("casing 2.5 px", "; casing: { color: #8c8172; width: 2.5 px }")])),
    _vig("casing-center", "Center line of the roads at Selsverket, Sel", ["/req/casing/center"],
         ["Roads"], Panel(25000, (7900, 3300), VW, VH), "the `center` of the stroke",
         _values("; center: { color: #d0483a; width: 1 px }",
                 [("no center", ""), ("center 1 px", "; center: { color: #d0483a; width: 1 px }"),
                  ("center 2 px", "; center: { color: #d0483a; width: 2 px }")])),
    # --- Hatch, dot pattern and stipple fills (clause 12)
    _vig("hatches-hatch", "A hatch fill on the forest around Myrtjørna", ["/req/hatches/hatch"], ["Landcover"],
         Panel(20000, MYRTJORNA, VW, VH), "whether the fill has a `hatch`",
         _values("; " + _HATCH, [("no hatch", ""), ("hatch", "; " + _HATCH)])),
    _vig("hatches-width", "The width of the hatch lines on the forest around Myrtjørna", ["/req/hatches/width"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the `width` of the hatch",
         _values(_HATCH, [("width: 0.5 px", "hatch: { width: 0.5 px; angle: 45; distance: 6 px }"),
                          ("width: 1 px", _HATCH), ("width: 2.5 px", "hatch: { width: 2.5 px; angle: 45; distance: 6 px }")])),
    _vig("hatches-angle", "The angle of the hatch lines on the forest around Myrtjørna", ["/req/hatches/angle"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the `angle` of the hatch",
         _values(_HATCH, [(f"angle: {a}", f"hatch: {{ width: 1 px; angle: {a}; distance: 6 px }}")
                          for a in (0, 45, 90, 135)])),
    _vig("hatches-distance", "The distance between the hatch lines on the forest around Myrtjørna",
         ["/req/hatches/distance"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the `distance` of the hatch",
         _values(_HATCH, [(f"distance: {d} px", f"hatch: {{ width: 1 px; angle: 45; distance: {d} px }}")
                          for d in (4, 6, 12)])),
    _vig("dot-patterns-dotpattern", "A dot pattern fill on the forest around Myrtjørna", ["/req/dot-patterns/dotpattern"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "whether the fill has a `dotpattern`",
         _values("; " + _DOTS, [("no dotpattern", ""), ("dotpattern", "; " + _DOTS)])),
    _vig("dot-patterns-distance", "The distance between the dots on the forest around Myrtjørna",
         ["/req/dot-patterns/distance"], ["Landcover"], Panel(20000, MYRTJORNA, VW, VH),
         "the `distance` of the dot pattern",
         _values(_DOTS, [(f"{h} × {v} px", f"dotpattern: {{ distance: {{ horizontal: {h} px; vertical: {v} px }} }}")
                         for h, v in ((6, 6), (10, 5), (4, 10))])),
    _vig("stipples-ratio", "Stipple fills on the forest around Myrtjørna", ["/req/stipples/ratio"], ["Landcover"],
         Panel(20000, MYRTJORNA, VW, VH), "the `ratio` of the stipple",
         _values("ratio: 0.3", [("ratio: 0.1", "ratio: 0.1"), ("ratio: 0.3", "ratio: 0.3"), ("ratio: 0.6", "ratio: 0.6")])),
    # Spec #184: the stipple of ratio becomes the random dot fill; the stipple is now a 32 x 32 bitmask, and the dot
    # pattern goes. On a spec checkout before #184 these two are skipped (no .cscss), and the three above render.
    _vig("random-dot-fills-density", "Random dot fills on the forest around Myrtjørna", ["/req/random-dot-fills/density"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the `density` of the random dots",
         _values("density: 0.3", [(f"density: {d}", f"density: {d}") for d in (0.1, 0.3, 0.6)])),
    _vig("stipple-fills-stipple", "Stipple fills on the forest around Myrtjørna", ["/req/stipple-fills/stipple"],
         ["Landcover"], Panel(20000, MYRTJORNA, VW, VH), "the bitmask of the `stipple`",
         _values(_stipple_css(_STIPPLE_GRID4), [("one pixel every 4 × 4", _stipple_css(_STIPPLE_GRID4))]
                 + [(f"stipple: {n}", f"stipple: {n}") for n in ("faint", "medium", "veryHeavy")])),
    # --- Additional expressions (clause 13) and functions (clause 15)
    _vig("parameter-values-expressions", "Dot size computed from the elevation of each spot height",
         ["/req/parameter-values/expressions"], ["SpotHeights"], Panel(100000, RONDSLOTTET, VW, VH),
         "the expression for the `size` of the Dot",
         _values("size: (elevation - 1000) / 80", [("size: 6", "size: 6"),
                                                   ("(elevation - 1000) / 80", "size: (elevation - 1000) / 80"),
                                                   ("(elevation - 1000) / 160", "size: (elevation - 1000) / 160")]),
         notes=["The size is an arithmetic expression, so this style also needs the \"Arithmetic\" requirements "
                "class."]),
    _vig("parameter-values-null", "A Dot size computed from an elevation that only the mountains and peaks have",
         ["/req/parameter-values/null"], ["Places"], Panel(100000, RONDSLOTTET, VW, VH),
         "the `size` of the Dot",
         _values("size: elevation / 250", [("size: 6", "size: 6"), ("size: elevation / 250", "size: elevation / 250")]),
         notes=["The valleys, lakes and other places have no elevation: their size is NULL, so 0, and no Dot is "
                "drawn."]),
    _vig("right-hand-operands", "Peaks higher than an expression on the right-hand side, around Rondslottet",
         ["/req/right-hand/operands"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH),
         "the right-hand operand of the selector of the larger red Dots",
         _values("[elevation > 1500 + 300]",
                 [("elevation > 1800", "[elevation > 1800]"), ("elevation > 1500 + 300", "[elevation > 1500 + 300]"),
                  ("> viz.sd / 75", "[elevation > viz.sd / 75]")])),
    _vig("conditional-condition", "A conditional Dot size on the peaks around Rondslottet",
         ["/req/conditional/condition"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH), "the `condition`",
         _values(_COND, [("elevation >= 1900", _COND), ("elevation >= 1700", _COND.replace("1900", "1700")),
                         ("elevation < 2000", _COND.replace(">= 1900", "< 2000"))])),
    _vig("conditional-then-exp", "A conditional Dot size on the peaks around Rondslottet",
         ["/req/conditional/then-exp"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH), "the `thenExp`",
         _values("? 8 :", [("? 8 :", "? 8 :"), ("? 12 :", "? 12 :"), ("? (elevation - 1700) / 40 :", "? (elevation - 1700) / 40 :")])),
    _vig("conditional-else-exp", "A conditional Dot size on the peaks around Rondslottet",
         ["/req/conditional/else-exp"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH), "the `elseExp`",
         _values(": 4, color", [(": 4", ": 4, color"), (": 2", ": 2, color"), (": 0", ": 0, color")])),
    _vig("variables-definition", "A variable for the minimum elevation of the highlighted peaks around Rondslottet",
         ["/req/variables/definition"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH),
         "the value of `@minElevation`, which the application sets at run time; the style is the same in all panels",
         [Variant("as defined: 1900"), Variant("set to 1700", variables={"minElevation": 1700}),
          Variant("set to 2050", variables={"minElevation": 2050})]),
    _vig("variables-expression", "A variable for the size of the Dot on the peaks above 1900 m around Rondslottet",
         ["/req/variables/expression"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH),
         "the `size` of the larger red Dots",
         _values("size: @dotSize,", [("size: 5", "size: 5,"), ("size: @dotSize", "size: @dotSize,"),
                                     ("size: @dotSize / 2 + 3", "size: @dotSize / 2 + 3,")])),
    _vig("functions-call-expressions", "Dot sizes returned by functions on the peaks around Rondslottet",
         ["/req/functions/call-expressions"], ["Places"], Panel(150000, RONDSLOTTET, VW, VH),
         "the expression for the `size` of the Dot",
         _values("size: sqrt(elevation - 1000) / 3", [("size: 6", "size: 6"),
                                                      ("sqrt(elevation - 1000) / 3", "size: sqrt(elevation - 1000) / 3"),
                                                      ("max(3, (elevation - 1700) / 30)", "size: max(3, (elevation - 1700) / 30)")]),
         notes=["`sqrt` and `max` are functions of the \"Math Functions\" requirements class."]),
]

# What pycartosym writes differently in CSS → JSON, if anything; to_json would fix it and report the fix-up.
# None since 0.7.0, which writes `center` (pycartosym#227). (0.6.7 fixed `capabilities.*`/`feature.*` as `sysId`
# and `zOrder`/`opacity` expressions: pycartosym #224, #228; 0.6.5 fixed #174, #182 to #185.)
PYCARTOSYM_GAPS: list[str] = []

# pycartosym 0.8.1 and 0.9.0 know `cap` only on Stroke (Part 2), and drop it inside `casing` and `center` (Part 1
# since the SWG of 4 December 2026: StrokeStyling). to_json takes it out of those blocks and puts it back in the JSON.
_STYLING_BLOCK = re.compile(r"\b(casing|center):\s*\{([^{}]*)\}")
_CAP = re.compile(r";?\s*\bcap\s*:\s*(butt|round|square)\b\s*;?")


def _take_styling_caps(css: str) -> tuple[str, dict[str, list[str | None]]]:
    """The CSS without `cap` in `casing: { }` and `center: { }`, and per block kind the caps taken out, in order."""
    taken: dict[str, list[str | None]] = {"casing": [], "center": []}

    def block(m: re.Match) -> str:
        kind, body = m.group(1), m.group(2)
        hit = _CAP.search(body)
        taken[kind].append(hit.group(1) if hit else None)
        if hit:
            sep = "; " if body[:hit.start()].strip() and body[hit.end():].strip() else " "
            body = body[:hit.start()] + sep + body[hit.end():]
        return f"{kind}: {{{body}}}"

    return _STYLING_BLOCK.sub(block, css), taken


def _styling_blocks(obj, kind: str) -> list[dict]:
    """The `casing` (or `center`) objects of the strokes in a CartoSym-JSON style, in document order."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == kind and isinstance(v, dict):
                out.append(v)
            else:
                out += _styling_blocks(v, kind)
    elif isinstance(obj, list):
        for v in obj:
            out += _styling_blocks(v, kind)
    return out


# pycartosym 0.9.0 knows neither `randomDots` (it warns and drops it) nor the array form of `stipple` (dropped
# without a warning): the Fill members of spec #184. to_json takes them out of each `fill: { }` and puts them back
# in the JSON. Only numbers are read: `randomDots: { density: 0.3 }` and `stipple: [ 2290649224, #00000000, ... ]`
# (decimal or `#` hexadecimal rows); also a named stipple (`stipple: medium`, spec #301), which pycartosym drops too.
_FILL_OPEN = re.compile(r"\bfill\s*:\s*\{")
_RANDOM_DOTS = re.compile(r"\brandomDots\s*:\s*\{([^{}]*)\}")
_STIPPLE_ARRAY = re.compile(r"\bstipple\s*:\s*\[([^\[\]]*)\]")
_STIPPLE_NAME = re.compile(r"\bstipple\s*:\s*(faint|light|medium|dense|heavy|veryHeavy)\b")


def _take_fill_members(css: str) -> tuple[str, list[dict]]:
    """The CSS without `randomDots` and `stipple` (array or name) in `fill: { }`, and per fill block the members taken out."""
    out, taken, pos = [], [], 0
    for m in _FILL_OPEN.finditer(css):
        if m.start() < pos:
            continue
        depth, end = 1, m.end()
        while depth and end < len(css):
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        body, found = css[m.end():end - 1], {}

        def random_dots(h: re.Match) -> str:
            found["randomDots"] = {k.strip(): float(v) for k, v in
                                   (p.split(":", 1) for p in re.split(r"[;,]", h.group(1)) if p.strip())}
            return ""

        def stipple(h: re.Match) -> str:
            found["stipple"] = [int(v[1:], 16) if v.startswith("#") else int(v)
                                for v in h.group(1).replace(",", " ").split()]
            return ""

        def stipple_name(h: re.Match) -> str:
            found["stipple"] = h.group(1)
            return ""

        body = _STIPPLE_NAME.sub(stipple_name, _STIPPLE_ARRAY.sub(stipple, _RANDOM_DOTS.sub(random_dots, body)))
        if found:
            body = re.sub(r"^\s*;", " ", re.sub(r";\s*(?=;)", "", body))
        taken.append(found)
        out.append(css[pos:m.end()] + body + "}")
        pos = end
    out.append(css[pos:])
    return "".join(out), taken


# pycartosym 0.9.0 drops the Marker `placement` proposed for #241 (`placement: { at: [ points, vertices ] }`)
# without a warning. to_json takes it out of each `marker: { }` and puts it back in the JSON.
_MARKER_OPEN = re.compile(r"\bmarker\s*(:\s*\{|\.)")
_MARKER_AT = re.compile(r"[,;]?\s*\bplacement\s*:\s*\{([^{}]*)\}")  # `at` and `turnsWithLine`
_PLACEMENT_AT = re.compile(r"\bat\s*:\s*\[([^\[\]]*)\]")
_PLACEMENT_TURNS = re.compile(r"\bturnsWithLine\s*:\s*(true|false)")


def _take_marker_placement(css: str) -> tuple[str, list[dict | None]]:
    """The CSS without `placement: { at: [...]; turnsWithLine: ... }` in `marker: { }`, and per marker block the
    placement taken out."""
    out, taken, pos = [], [], 0
    for m in _MARKER_OPEN.finditer(css):
        if m.start() < pos:
            continue
        if m.group(1) == ".":  # an update such as `marker.elements[1]: ...` is a marker object in the JSON too
            taken.append(None)
            continue
        depth, end = 1, m.end()
        while depth and end < len(css):
            depth += {"{": 1, "}": -1}.get(css[end], 0)
            end += 1
        body = css[m.end():end - 1]
        hit = _MARKER_AT.search(body)
        placement = None
        if hit:
            at, turns = _PLACEMENT_AT.search(hit.group(1)), _PLACEMENT_TURNS.search(hit.group(1))
            placement = ({"at": at.group(1).replace(",", " ").split()} if at else {}) \
                | ({"turnsWithLine": turns.group(1) == "true"} if turns else {})
        taken.append(placement)
        if hit:
            body = body[:hit.start()] + body[hit.end():]
        out.append(css[pos:m.end()] + body + "}")
        pos = end
    out.append(css[pos:])
    return "".join(out), taken


# Keys whose string values are names or keywords, not text literals.
_NAME_KEYS = {"op", "type", "property", "sysId", "color", "tint", "blackTint", "uri", "path", "id", "ext", "$comment",
              "title", "abstract", "description", "keywords", "face", "$ref", "variable", "colorMap", "cap",
              "weight", "style"}
_KEYWORDS = {"left", "right", "center", "middle", "top", "bottom", "vector", "coverage", "gridCell", "map",
             "points", "vertices", "interior", "first", "last", "centroids",  # placement.at before #324
             "alongLine", "lineVertices", "polygonVertices", "lineInnerVertices", "lineStart", "lineEnd",
             "insidePolygon"}  # placement.at after #324


def unquoted_strings(css: str, style: dict) -> list[str]:
    """Text literals in the JSON that the CSS does not quote: a sign that an identifier became a string."""
    found = []
    layer_names = set(re.findall(r'^\s*"?([\w-]+)"?\s*[\[{]', css, re.M))  # `Roads { ... }` selects featureType.id

    def walk(obj, key=None):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, k)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, key)
        elif (isinstance(obj, str) and key not in _NAME_KEYS and obj not in _KEYWORDS and obj not in layer_names
              and not obj.startswith("#")):
            if f"'{obj}'" not in css and f'"{obj}"' not in css:
                found.append(f"{key}: {obj!r}")

    walk(style)
    return found

# A light grey context under the vector examples: hill shading where the grid is fine enough, and lakes.
CONTEXT_STYLE = {"stylingRules": [
    {"selector": {"op": "=", "args": [{"sysId": "dataLayer.id"}, "Elevation"]},
     # Shadows only: the hill-shading color map is one slate grey, and its opacity map makes slopes facing the
     # sun and flat ground (shade sin 45 degrees = 0.71 and above) transparent.
     "symbolizer": {"singleChannel": {"property": "elevation"},
                    "hillShading": {"factor": 2, "sun": {"azimuth": 315, "elevation": 45},
                                    "colorMap": [[0, [47, 58, 66]], [1, [47, 58, 66]]],
                                    "opacityMap": [[0, 0.4], [0.7, 0.0], [1, 0.0]]}}},
    {"selector": {"op": "=", "args": [{"sysId": "dataLayer.id"}, "Landcover"]},
     "symbolizer": {"marker": None, "stroke": {"width": 0}, "fill": {"color": [214, 228, 238]}},
     "nestedRules": [{"selector": {"op": "<>", "args": [{"property": "class"}, "lake"]},
                      "symbolizer": {"visibility": False}}]},
]}

_WATER = [214, 228, 238]
_CONTEXT_TINTS = {"forest": [233, 240, 225], "farmland": [246, 243, 228], "urban": [236, 234, 232],
                  "industrial": [236, 234, 232]}


def _context_styles(own: list[str]) -> tuple[dict, dict, dict | None]:
    """The context drawn under an example: pale land cover, relief shadows, then thin rivers.

    Layers the example styles itself are left out (only the lakes stay under its own Landcover), so the
    context never stands in for what the example shows.
    """
    sel = lambda layer: {"op": "=", "args": [{"sysId": "dataLayer.id"}, layer]}  # noqa: E731
    cls = lambda c: {"op": "=", "args": [{"property": "class"}, c]}  # noqa: E731
    water = {"op": "or", "args": [cls("lake"), cls("river")]}
    nested = [{"selector": water, "symbolizer": {"visibility": True, "fill": {"color": _WATER}}}]
    if "Landcover" not in own:
        nested += [{"selector": cls(c), "symbolizer": {"visibility": True, "fill": {"color": rgb}}}
                   for c, rgb in _CONTEXT_TINTS.items()]
    land = {"stylingRules": [{"selector": sel("Landcover"),
                              "symbolizer": {"visibility": False, "marker": None, "stroke": {"width": 0}},
                              "nestedRules": nested}]}
    relief = {"stylingRules": [CONTEXT_STYLE["stylingRules"][0]]}
    rivers = None if "Rivers" in own else {"stylingRules": [{
        "selector": sel("Rivers"),
        "symbolizer": {"marker": None, "stroke": {"color": [160, 192, 216], "width": {"px": 0.6}}},
        "nestedRules": [{"selector": cls("river"),
                         "symbolizer": {"stroke": {"color": [160, 192, 216], "width": {"px": 1.2}}}}]}]}
    return land, relief, rivers

# Set by build() when the spec's schema references a variable by name, `{ "variable": … }` (spec #273, option 2),
# rather than by `{ "$ref": "#/$variables/…" }`, which pycartosym 0.9.0 still writes.
VARIABLE_BY_NAME = False
# True for a spec with the featureType rename (#296): to_json renames what pycartosym 0.9.0 writes as dataLayer.*
FEATURE_TYPE = False


def _variables_by_name(v: object) -> int:
    """Rewrite each `{ "$ref": "#/$variables/<name>" }` in *v* as `{ "variable": "<name>" }`; return how many."""
    count = 0
    if isinstance(v, list):
        return sum(_variables_by_name(x) for x in v)
    if isinstance(v, dict):
        ref = v.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/$variables/"):
            del v["$ref"]
            v["variable"] = ref[len("#/$variables/"):]
            count += 1
        count += sum(_variables_by_name(x) for x in v.values())
    return count


def _numeric_weights(obj) -> int:
    """Turn a Font `weight` that pycartosym 0.9.0 writes as a string ("300") into the number 300 (spec #341);
    returns how many it changed. Words (normal, bold) and expressions are left alone."""
    count = 0
    if isinstance(obj, dict):
        w = obj.get("weight")
        if isinstance(w, str) and re.fullmatch(r"\d+(\.\d+)?", w):
            obj["weight"] = int(float(w)) if float(w) == int(float(w)) else float(w)
            count += 1
        for v in obj.values():
            count += _numeric_weights(v)
    elif isinstance(obj, list):
        for v in obj:
            count += _numeric_weights(v)
    return count


def to_json(css: str) -> tuple[dict, list[str]]:
    """Convert CartoSym-CSS to CartoSym-JSON with pycartosym; the second value lists warnings and fix-ups.

    pycartosym 0.6.4 needed more fix-ups here (`marker: null` and hex colors of Dots), 0.6.5 two more, 0.6.7
    the `center` name; 0.7.0 and later need none (PYCARTOSYM_GAPS). 0.8.1 rejected the label placement members
    `curvesWithLine` and `alternate` (spec PR #265); 0.9.0 reads them (pycartosym#325).
    """
    fixups = []
    warnings: list[str] = []

    class _Collect(logging.Handler):
        def emit(self, record):
            if record.levelno >= logging.WARNING:
                warnings.append(record.getMessage())

    css, caps = _take_styling_caps(css)
    css, fill_members = _take_fill_members(css)
    css, marker_at = _take_marker_placement(css)
    handler = _Collect()
    logging.getLogger().addHandler(handler)
    try:
        style = pycartosym.Converter().cscss_to_csjson(css)
    finally:
        logging.getLogger().removeHandler(handler)
    fixups += [f"pycartosym warning: {w}" for w in warnings]
    for kind, found in caps.items():
        if not any(found):
            continue
        blocks = _styling_blocks(style, kind)
        if len(blocks) != len(found):
            fixups.append(f"pycartosym warning: {len(found)} {kind} blocks in the CSS but {len(blocks)} in the JSON, "
                          f"so their cap could not be put back")
            continue
        for block, cap in zip(blocks, found):
            if cap:
                block["cap"] = cap
        fixups.append(f"{kind}.cap (dropped by pycartosym 0.9.0)")
    if any(fill_members):
        fills = _styling_blocks(style, "fill")
        if len(fills) != len(fill_members):
            fixups.append(f"pycartosym warning: {len(fill_members)} fill blocks in the CSS but {len(fills)} in the "
                          f"JSON, so their randomDots and stipple could not be put back")
        else:
            for fill, found in zip(fills, fill_members):
                fill.update(found)
            names = sorted({k for found in fill_members for k in found})
            fixups.append(f"fill.{' and fill.'.join(names)} (dropped by pycartosym 0.9.0, spec #184)")
    if any(marker_at):
        markers = _styling_blocks(style, "marker")
        if len(markers) != len(marker_at):
            fixups.append(f"pycartosym warning: {len(marker_at)} marker blocks in the CSS but {len(markers)} in the "
                          f"JSON, so their placement could not be put back")
        else:
            for marker, placement in zip(markers, marker_at):
                if placement:
                    marker["placement"] = placement
            fixups.append("marker.placement (dropped by pycartosym 0.9.0, spec #241)")
    if _numeric_weights(style):
        fixups.append("font.weight as a number (pycartosym 0.9.0 writes the string, spec #341)")
    if VARIABLE_BY_NAME and _variables_by_name(style):
        fixups.append("variables by name (pycartosym 0.9.0 writes $ref, spec #273)")
    if FEATURE_TYPE and _feature_type_names(style):
        fixups.append("featureType.* (pycartosym 0.9.0 writes dataLayer.*, spec #296)")
    return style, fixups


def _feature_type_names(obj) -> bool:
    """The featureType rename (#296), in place: `dataLayer.*` System Identifiers become `featureType.*`, a
    `featureType.*` that pycartosym read as a data property becomes the System Identifier, and an enumeration
    value compared with `featureType.type` that it read as a property becomes the value. True if anything changed."""
    changed = False
    if isinstance(obj, list):
        for x in obj:
            changed |= _feature_type_names(x)
    elif isinstance(obj, dict):
        sid, prop = obj.get("sysId"), obj.get("property")
        if isinstance(sid, str) and sid.startswith("dataLayer"):
            obj["sysId"] = "featureType" + sid[len("dataLayer"):]
            changed = True
        elif isinstance(prop, str) and (prop == "featureType" or prop.startswith("featureType.")):
            del obj["property"]
            obj["sysId"] = prop
            changed = True
        for v in obj.values():
            changed |= _feature_type_names(v)
        args = obj.get("args")
        if isinstance(args, list) and len(args) == 2:
            for i, a in enumerate(args):
                other = args[1 - i]
                if (isinstance(a, dict) and set(a) == {"property"} and a["property"] in ("vector", "gridCell", "map")
                        and isinstance(other, dict) and other.get("sysId") == "featureType.type"):
                    args[i] = a["property"]
                    changed = True
    return changed


def detail_box(p: Panel) -> tuple[tuple[float, float, float, float], float | None]:
    """The box and cell size of the finer elevation fetched for panel *p* (tools/fetch_hires.py detail).

    About one cell per screen pixel, at least 2 m; None for panels where the 50 m grid is already that fine.
    The box is the panel's plus two cells (hill-shading neighbours), snapped to the cell size.
    """
    m = p.scale * MM_PER_PX / 1000
    cell = max(2, round(m))
    if cell >= 40:
        return p.bbox, None
    x0, y0, x1, y1 = p.bbox
    snap = lambda v, up: (-(-v // cell) if up else v // cell) * cell  # noqa: E731
    return (snap(x0, False) - 2 * cell, snap(y0, False) - 2 * cell, snap(x1, True) + 2 * cell,
            snap(y1, True) + 2 * cell), cell


def _elevation(p: Panel) -> Grid:
    box, cell = detail_box(p)
    grid = sample_data.detail_elevation(box, cell) if cell is not None else None
    if grid is None:
        if cell is not None:
            print(f"  no detail elevation for 1:{p.scale:.0f} at {p.center} (tools/fetch_hires.py detail): 50 m cells")
        grid = sample_data.crop(sample_data.rondane_50m(), p.bbox)
    return grid


def _layers(names: list[str], where: Panel | tuple[float, float, float, float], area: str = "rondane") -> list[Layer]:
    """The data of *names* for a panel (finer elevation where fetched) or for a box (the 50 m grids)."""
    bbox = where.bbox if isinstance(where, Panel) else where
    out = []
    for name in names:
        if name == "Elevation":
            grid = _elevation(where) if isinstance(where, Panel) else sample_data.crop(sample_data.rondane_50m(), bbox)
            out.append(Layer("Elevation", type="coverage", grid=grid))
        elif name == "HeightAboveRiver":
            out.append(Layer(name, type="coverage", grid=sample_data.crop(sample_data.alta_4m(), bbox)))
        elif name == "sentinel2-l2a":
            out.append(Layer("sentinel2-l2a", type="coverage", grid=sample_data.crop(sample_data.sentinel2_50m(), bbox)))
        else:
            out.append(n50.layer(name, bbox, area=area))
    return out


def _local_images(style: dict, base: Path) -> dict:
    """A copy of the style whose Image elements point at the local files named by their `path`."""
    style = copy.deepcopy(style)

    def walk(obj):
        if isinstance(obj, dict):
            img = obj.get("image")
            if obj.get("type") == "Image" and isinstance(img, dict) and img.get("path"):
                data = (base / img["path"]).read_bytes()
                mime = img.get("type") or ("image/svg+xml" if img["path"].endswith(".svg") else "image/png")
                img["uri"] = f"data:{mime};base64," + base64.b64encode(data).decode()
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for v in obj:
                walk(v)

    walk(style)
    return style


def _strip(svg: str) -> str:
    return re.sub(r"^<\?xml[^>]*>", "", svg).strip()


def _furniture(p: Panel, x: float, layers: list[str]) -> str:
    """Map furniture drawn over each panel, not part of the style: a neat line, a scale bar and a credit."""
    px_per_m = 1000 / (p.scale * MM_PER_PX)
    length = max((m for m in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000) if m * px_per_m <= 0.22 * p.width),
                 default=50)
    bar = length * px_per_m
    label = f"{length // 1000} km" if length >= 1000 else f"{length} m"
    bx, by = x + 12, p.height - 14
    halo = 'stroke="#ffffff" stroke-width="3" stroke-linejoin="round" paint-order="stroke"'
    credit = "© Kartverket" + (" · Copernicus Sentinel 2024" if "sentinel2-l2a" in layers else "")
    return (f'<g font-family="Arial, Helvetica, sans-serif" font-size="10" fill="#2f3a42">'
            f'<rect x="{bx - 4}" y="{by - 18}" width="{bar + 8 + 6 * len(label)}" height="24" fill="#ffffff" '
            f'fill-opacity="0.72" rx="2"/>'
            f'<rect x="{bx}" y="{by - 4}" width="{bar / 2:.1f}" height="4" fill="#2f3a42"/>'
            f'<rect x="{bx + bar / 2:.1f}" y="{by - 4}" width="{bar / 2:.1f}" height="4" fill="#ffffff" '
            f'stroke="#2f3a42" stroke-width="0.8"/>'
            f'<rect x="{bx}" y="{by - 4}" width="{bar:.1f}" height="4" fill="none" stroke="#2f3a42" stroke-width="0.8"/>'
            f'<text x="{bx}" y="{by - 8}">0</text><text x="{bx + bar:.1f}" y="{by - 8}" text-anchor="middle">{label}</text>'
            f'<text x="{x + p.width - 8}" y="{p.height - 8}" text-anchor="end" font-size="9" fill="#55636d" {halo}>'
            f'{credit}</text></g>'
            f'<rect x="{x + 0.5}" y="0.5" width="{p.width - 1}" height="{p.height - 1}" fill="none" '
            f'stroke="#3b4650" stroke-width="1"/>')


# The only context under vector vignettes: lakes in a very pale blue, without an outline.
# The context of Annex C's pass examples (Oslo): low-contrast tints, so the roads stay in front.
CITY_TINTS = {"sea": "#c4dae8", "lake": "#c4dae8", "river": "#c4dae8",
              "forest": "#d5e3c8", "park": "#dbe7cf", "sports": "#dfe8d4", "cemetery": "#d9e3cf", "open": "#e9ebe1",
              "urban": "#ebe7e1", "cityCentre": "#e5e0d9", "industrial": "#e6e3df"}
CITY_STYLE = {"stylingRules": [{
    "selector": {"op": "=", "args": [{"sysId": "dataLayer.id"}, "Landcover"]},
    "symbolizer": {"visibility": False, "marker": None, "stroke": {"width": 0}},
    "nestedRules": [{"selector": {"op": "=", "args": [{"property": "class"}, c]},
                     "symbolizer": {"visibility": True, "fill": {"color": [int(h[i:i + 2], 16) for i in (1, 3, 5)]}}}
                    for c, h in CITY_TINTS.items()]}]}
WATER_STYLE = {"stylingRules": [{
    "selector": {"op": "=", "args": [{"sysId": "dataLayer.id"}, "Landcover"]},
    "symbolizer": {"visibility": False, "marker": None, "stroke": {"width": 0}},
    "nestedRules": [{"selector": {"op": "=", "args": [{"property": "class"}, "lake"]},
                     "symbolizer": {"visibility": True, "fill": {"color": [226, 237, 244]}}}]}]}


def render_example(ex: DocExample, styles: list[dict]) -> str:
    """The figure: one panel per view, each with its own style (the same style unless the example is a vignette)."""
    views = ex.views()
    if len(styles) == 1:
        styles = styles * len(views)  # one style for all panels (the examples at several scales)
    if len(styles) != len(views):
        raise ValueError(f"{ex.name}: {len(styles)} styles for {len(views)} panels")
    vignette = bool(ex.variants)
    gap = 12 if vignette else 16
    label_h = 22 if vignette else (20 if len(views) > 1 else 0)
    width = sum(p.width for p, _ in views) + gap * (len(views) - 1)
    height = max(p.height for p, _ in views) + label_h
    marks_file = vignette and any(not v.shows_file for v in ex.variants)
    parts, x = [], 0
    for i, ((p, interval), style) in enumerate(zip(views, styles)):
        variant = ex.variants[i] if vignette else Variant("")
        system = {"viz.date": VIEW_DATE, "visualization.date": VIEW_DATE,
                  "viz.timeInterval.start.date": interval[0], "viz.timeInterval.end.date": interval[1],
                  **variant.system}
        bbox = p.bbox
        bg = ex.background
        if ex.context == "city":
            # Pale land cover and sea under the roads of Annex C's pass examples: not part of the style.
            city = render(CITY_STYLE, [n50.layer("Landcover", bbox, area=ex.area)],
                          View(bbox, p.width, p.height, background=bg), DRAFT)
            parts.append(f'<g transform="translate({x},0)">' + _strip(city) + "</g>")
            bg = "none"
        elif ex.context == "water":
            water = render(WATER_STYLE, [n50.layer("Landcover", bbox)],
                           View(bbox, p.width, p.height, background="#ffffff"), DRAFT)
            parts.append(f'<g transform="translate({x},0)">' + _strip(water) + "</g>")
            bg = "none"
        elif ex.context:
            # Pale land cover, relief shadows (smoothed) and thin rivers: not part of the style.
            land, relief, rivers = _context_styles(ex.layers)
            ctx = [] if ex.context == "relief" else [(land, [n50.layer("Landcover", bbox)])]
            ctx.append((relief, [Layer("Elevation", type="coverage", grid=_elevation(p))]))
            if rivers and ex.context != "relief":
                ctx.append((rivers, [n50.layer("Rivers", bbox)]))
            for ctx_style, ctx_layers in ctx:
                opacity = 1.0
                ctx_svg = render(ctx_style, ctx_layers, View(bbox, p.width, p.height, background="none"), DRAFT)
                ctx_svg = ctx_svg.replace("image-rendering:pixelated", "image-rendering:optimizeQuality")
                parts.append(f'<g transform="translate({x},0)" opacity="{opacity}">' + _strip(ctx_svg) + "</g>")
            bg = "none"
        view = View(bbox, p.width, p.height, background=bg, system=system, variables=variant.variables)
        parts.append(f'<g transform="translate({x},0)">' + _strip(render(style, _layers(ex.layers, p, ex.area), view, DRAFT))
                     + "</g>")
        if vignette:
            # A neat line only; the value below. The credit is in the caption.
            v = ex.variants[i]
            bold = marks_file and v.shows_file
            parts.append(f'<rect x="{x + 0.5}" y="0.5" width="{p.width - 1}" height="{p.height - 1}" fill="none" '
                         f'stroke="#3b4650" stroke-width="1"/>')
            parts.append(f'<text x="{x + p.width / 2}" y="{p.height + 16}" text-anchor="middle" '
                         f'font-family="Consolas, monospace" font-size="12" fill="#2f3a42"'
                         f'{" font-weight=" + chr(34) + "bold" + chr(34) if bold else ""}>'
                         f'{html.escape(v.label)}{" (style below)" if bold else ""}</text>')
        else:
            parts.append(_furniture(p, x, ex.layers))
            if label_h:
                parts.append(f'<text x="{x + p.width / 2}" y="{p.height + 15}" text-anchor="middle" '
                             f'font-family="Arial" font-size="12" fill="#444444">{p.label}</text>')
        x += p.width + gap
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="#ffffff"/>{"".join(parts)}</svg>')


# Where the examples of the CartoSym-CSS clause link their CartoSym-JSON (#230): the GitHub repository for now,
# schemas.opengis.net on publication.
JSON_BASE_URL = "https://github.com/opengeospatial/cartographic-symbology/blob/main/1-core/examples/"


def adoc_block(ex: DocExample) -> str:
    # Every example shows its CartoSym-CSS only, without a table (Jérôme, Nov 20: #228 for Annex C and the
    # requirement figures, #230 for the CartoSym-CSS clause). The examples of that clause link their CartoSym-JSON;
    # Annex C shows its styles in CartoSym-CSS only.
    links_json = not ex.subdir
    scales = list(dict.fromkeys(p.label for p, _ in ex.views()))
    where = (f", at {scales[0]}" if len(scales) == 1 else
             "" if ex.variants else  # the panels are labelled with their scale
             ", at " + ", ".join(scales[:-1]) + f" and {scales[-1]}, from left to right")
    context = ("" if ex.context == "city" else  # said in the notes
               " The pale blue lakes are context, not part of the style." if ex.context == "water" else
               " The grey shadows of the relief under the coverage are context, not part of the style."
               if ex.context == "relief" and ex.variants else
               " The grey shadows of the relief, seen through the 80 % opaque coverage, the scale bar and the credit "
               "are context, not part of the style." if ex.context == "relief" else
               " The pale land cover, water and rivers, the grey shadows of the relief, the scale bar and the credit "
               "are context, not part of the style." if ex.context else "")
    vignette = ""
    if ex.variants:
        vignette = f" The panels differ only in {ex.varies}"
        vignette += ("; the CartoSym-CSS below is that of the panel marked in bold."
                     if any(not v.shows_file for v in ex.variants) else ".")
    notes = "".join(" " + n for n in ex.notes)
    figure = f"figures/examples/{ex.subdir + '/' if ex.subdir else ''}{ex.name}.jpg"
    reqs = ("Illustrates " + ", ".join(f"`{r}`" for r in ex.requirements) + ".\n\n") if ex.requirements else ""
    anchor = f"fig-example-{ex.name}"
    head = f"""// Generated by cartosym-draft-check (python -m cartosym_draft.doc_examples); edit the .cscss instead.
[[{anchor}]]
.{ex.title}{where}
image::{figure}[]

{reqs}Rendered by the draft renderer of cartosym-draft-check.{vignette}{context}{notes} Map data © Kartverket, CC BY 4.0{"; contains modified Copernicus Sentinel data 2024" if "sentinel2-l2a" in ex.layers else ""}.
"""
    if ex.legend:
        head += "\nIn the map:\n\n" + "".join(f"* {item}\n" for item in ex.legend)
    link = (f"\nThe same style in CartoSym-JSON: {JSON_BASE_URL}{ex.name}.cs.json[{ex.name}.cs.json].\n"
            if links_json else "")
    return head + f"""
[source,cscss]
----
include::{ex.name}.cscss[]
----
{link}"""


GALLERY_DIR = ROOT / "gallery" / "maps"


def gallery_page() -> str:
    """gallery/maps/index.html: each gallery map with its CartoSym-CSS and a link to its CartoSym-JSON."""
    items = []
    for ex in GALLERY_EXAMPLES:
        css = (GALLERY_DIR / f"{ex.name}.cscss").read_text(encoding="utf-8")
        scales = list(dict.fromkeys(p.label for p, _ in ex.views()))
        reqs = ", ".join(f"<code>{html.escape(r)}</code>" for r in ex.requirements)
        items.append(f'''<section id="{ex.name}">
<h2>{html.escape(ex.title)}</h2>
<p class="meta">{reqs} · {html.escape(", ".join(scales))} ·
<a href="{ex.name}.cscss">{ex.name}.cscss</a> · <a href="{ex.name}.cs.json">{ex.name}.cs.json</a></p>
<img loading="lazy" src="{ex.name}.jpg" alt="{html.escape(ex.title)}">
<pre>{html.escape(css)}</pre>
</section>''')
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>CartoSym gallery maps</title>
<style>
:root {{ --paper:#f5f8fa; --ink:#15232e; --muted:#536473; --rule:#d3dde4; --code:#ffffff; }}
@media (prefers-color-scheme: dark) {{ :root {{ --paper:#121a20; --ink:#e3eaef; --muted:#9aabb8; --rule:#2c3a44;
  --code:#1a252d; }} }}
body {{ margin:0 auto; max-width:1100px; padding:24px 16px; background:var(--paper); color:var(--ink);
  font:15px/1.5 "Segoe UI",Arial,sans-serif; }}
a {{ color:inherit; }} .meta {{ color:var(--muted); font-size:13px; }}
section {{ border-top:1px solid var(--rule); padding-top:12px; margin-top:28px; }}
h2 {{ font-size:18px; margin:0 0 4px; }} img {{ max-width:100%; height:auto; display:block; }}
pre {{ background:var(--code); border:1px solid var(--rule); padding:10px; overflow-x:auto; font-size:12.5px; }}
</style></head><body>
<h1>Gallery maps</h1>
<p>Maps on the Rondane data (Kartverket N50, CC BY 4.0) that combine a requirement of OGC CartoSym Part 1 with
land cover, relief and rivers as context; the context is not part of the style. They were the requirement figures of
#192 until the vignettes replaced them, and are not in the document. Rendered by the draft renderer of
cartosym-draft-check (<code>python -m cartosym_draft.doc_examples</code>).</p>
{"".join(items)}
</body></html>
'''


def _schema_errors(style: dict, schema: dict) -> list[str]:
    v = jsonschema.validators.validator_for(schema)(schema)
    return [f"{'/'.join(map(str, e.absolute_path))}: {e.message[:160]}" for e in v.iter_errors(style)]


def kit(ex: DocExample, style_css: str, style: dict, css_dir: Path, out: Path) -> None:
    """Write a render kit for the example: the style in both encodings, the data and one view-N.json per panel."""
    d = out / ex.name
    d.mkdir(parents=True, exist_ok=True)
    (d / "style.cscss").write_text(style_css, encoding="utf-8")
    (d / "style.cs.json").write_text(json.dumps(style, indent=2, ensure_ascii=False), encoding="utf-8")
    for icons in (css_dir / "icons", css_dir.parent / "icons"):
        if icons.exists():
            shutil.copytree(icons, d / "icons", dirs_exist_ok=True)
            shutil.copytree(icons, out / "icons", dirs_exist_ok=True)  # for paths like ../icons/x.png
            break
    from .kit import CRS, PRJ, _ascii_grid, _geojson
    union = (min(p.bbox[0] for p in ex.panels), min(p.bbox[1] for p in ex.panels),
             max(p.bbox[2] for p in ex.panels), max(p.bbox[3] for p in ex.panels))
    origin = n50.AREAS[ex.area][1]
    for layer in _layers(ex.layers, union, ex.area):
        if layer.grid is not None:
            for band in layer.grid.bands:
                (d / f"{layer.id}.{band}.asc").write_text(_ascii_grid(layer, band, origin), encoding="utf-8")
                (d / f"{layer.id}.{band}.prj").write_text(PRJ, encoding="utf-8")
        else:
            fc = _geojson(layer, origin)
            for f in fc["features"]:
                if isinstance(f["properties"].get("validDate"), datetime.date):
                    f["properties"] = {**f["properties"], "validDate": f["properties"]["validDate"].isoformat()}
            (d / f"{layer.id}.geojson").write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    ox, oy = origin
    for i, p in enumerate(ex.panels, start=1):
        b = p.bbox
        view = {"crs": CRS, "bbox": [b[0] + ox, b[1] + oy, b[2] + ox, b[3] + oy], "width": p.width,
                "height": p.height, "scaleDenominator": round(p.scale, 1), "pixelSize_mm": MM_PER_PX,
                "layers": ex.layers, "background": "white" if ex.background == "#ffffff" else ex.background,
                "visualization": {"date": VIEW_DATE.isoformat(),
                                  "timeInterval": {"start": ex.time_interval[0].isoformat(),
                                                   "end": ex.time_interval[1].isoformat()}}}
        (d / f"view-{i}.json").write_text(json.dumps(view, indent=2), encoding="utf-8")


def build(spec: Path, names: list[str] | None = None, extra_schema: Path | None = None,
          kits: Path | None = None) -> int:
    core = spec / "1-core"
    schemas = {"main": json.loads((core / "schemas" / "CartoSym-JSON.schema.json").read_text(encoding="utf-8"))}
    if extra_schema:
        schemas[extra_schema.stem] = json.loads(extra_schema.read_text(encoding="utf-8"))
    global VARIABLE_BY_NAME
    VARIABLE_BY_NAME = schemas["main"]["$defs"].get("variableRef", {}).get("required") == ["variable"]
    if uses_feature_type(schemas["main"]):
        _feature_type_examples()
    import resvg_py
    from PIL import Image

    failures = 0
    gallery_built = False
    for ex in EXAMPLES + REQUIREMENT_EXAMPLES + GALLERY_EXAMPLES:
        if names and ex.name not in names and f"{ex.subdir}/{ex.name}" not in names:
            continue
        if ex.subdir == "maps":
            ex_dir = figures = GALLERY_DIR
            gallery_built = True
        else:
            ex_dir = core / "examples" / ex.subdir if ex.subdir else core / "examples"
            figures = core / "figures" / "examples" / ex.subdir if ex.subdir else core / "figures" / "examples"
        figures.mkdir(parents=True, exist_ok=True)
        css_path = ex_dir / f"{ex.name}.cscss"
        if not css_path.exists():  # e.g. the Annex C use cases on a branch made before #233 is merged
            print(f"{ex.subdir + '/' if ex.subdir else ''}{ex.name}: skipped, no {css_path.name} in this checkout")
            continue
        css = css_path.read_text(encoding="utf-8")
        style, fixups = to_json(css)
        json_path = ex_dir / f"{ex.name}.cs.json"
        json_path.write_text(json.dumps(style, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        problems = [f for f in fixups if f.startswith("pycartosym warning")]
        problems += [f"text literal not quoted in the CSS: {u}" for u in unquoted_strings(css, style)]
        results = {k: _schema_errors(style, sch) for k, sch in schemas.items()}
        if all(results.values()):
            problems += [f"schema {k}: {e}" for k, errs in results.items() for e in errs[:3]]
        # Every panel of a vignette has its own style: converted, checked and validated like the file's.
        styles = []
        for i, panel_css in enumerate(ex.styles_css(css), start=1):
            panel_style, panel_fixups = (style, fixups) if panel_css == css else to_json(panel_css)
            if panel_css != css:
                problems += [f"panel {i}: {f}" for f in panel_fixups if f.startswith("pycartosym warning")]
                problems += [f"panel {i}: schema {k}: {e}" for k, sch in schemas.items()
                             for e in _schema_errors(panel_style, sch)[:3]]
            styles.append(_local_images(panel_style, css_path.parent))
        svg = render_example(ex, styles)
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=2))
        Image.open(io.BytesIO(png)).convert("RGB").save(figures / f"{ex.name}.jpg", "JPEG", quality=88,
                                                         subsampling=0, optimize=True)
        if ex.subdir != "maps":
            (ex_dir / f"{ex.name}.adoc").write_text(adoc_block(ex), encoding="utf-8")
        if kits:
            kit(ex, css, style, css_path.parent, kits)
        status = ", ".join(f"{k} {'OK' if not errs else str(len(errs)) + ' errors'}" for k, errs in results.items())
        fixed = sorted({f for f in fixups if not f.startswith("pycartosym warning")})
        where = f"{ex.subdir}/" if ex.subdir else ""
        print(f"{where}{ex.name}: schema {status}" + (f"; fix-ups: {', '.join(fixed)}" if fixed else "")
              + (f"; {len(styles)} panels" if ex.variants else ""))
        for pr in problems:
            print("   PROBLEM:", pr)
        failures += bool(problems)
    if gallery_built:
        (GALLERY_DIR / "index.html").write_text(gallery_page(), encoding="utf-8")
    return 1 if failures else 0


def uses_feature_type(schema: dict) -> bool:
    """Whether *schema* has the featureType rename (#296); sets FEATURE_TYPE for to_json."""
    global FEATURE_TYPE
    FEATURE_TYPE = "featureType.id" in json.dumps(schema)
    return FEATURE_TYPE


def _feature_type_examples() -> None:
    """The panels' snippets with the System Identifier names of the featureType rename (#296)."""
    def rename(t: str) -> str:
        return t.replace("dataLayer.", "featureType.").replace("featureType.type = coverage", "featureType.type = gridCell")
    for ex in EXAMPLES + REQUIREMENT_EXAMPLES:
        ex.title = ex.title.replace("data layer", "feature type")
        for v in ex.variants or []:
            if v.replace is not None:
                v.replace = ([(rename(a), rename(b)) for a, b in v.replace] if isinstance(v.replace, list)
                             else (rename(v.replace[0]), rename(v.replace[1])))


def _marker_at_points(spec: Path | None = None) -> None:
    """The examples as they read with the Marker `placement` of #241, whose default `at` is `[ points ]`; with the
    `at` names of *spec*'s vector-marker style (renamed in #324)."""
    by_name = {ex.name: ex for ex in EXAMPLES + REQUIREMENT_EXAMPLES}
    by_name["1-core"].notes = [
        "No fill, stroke or marker is set, so the default values apply: each polygon is drawn with the default fill "
        "and stroke, at 50 % opacity. The default Marker is drawn at points only, so these polygons have none."]
    # The marker at the default places (points: the cabin only) and at the three places the file lists.
    marker_css = spec / "1-core/examples/requirements/vector-marker.cscss" if spec else None
    places = "points, lineVertices, polygonVertices, insidePolygon" \
        if marker_css and marker_css.exists() and "lineVertices" in marker_css.read_text(encoding="utf-8") \
        else "points, vertices, centroids"
    at_all = _MARKER2[:-2] + f", placement: {{ at: [ {places} ] }} }}"
    by_name["vector-marker"].title = ("A marker on a cabin (point), a marked path (line vertices) and a lake (ring "
                                      "vertices and "
                                      + ("a point inside it" if "lineVertices" in places else "centroid")
                                      + ") at Smuksjøseter")
    by_name["vector-marker"].variants = _values(at_all, [("marker: null", "marker: null"),
                                                         ("two Dots, at [ points ]", _MARKER2),
                                                         ("at all four places" if "lineVertices" in places
                                                          else f"at {places}", at_all)])
    # Without the default Dot on polygons, `marker: null` no longer changes the panel, so it is left out.
    by_name["core-symbolizer"].variants = [
        Variant("a rule for the lakes only"),
        Variant("and visibility: false first", (_LAKE_RULE, "Landcover { visibility: false; }\n" + _LAKE_RULE
                                                + "   visibility: true;\n"))]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", type=Path, default=ROOT.parent / "cartographic-symbology")
    ap.add_argument("--extra-schema", type=Path, help="also validate against this schema (e.g. a schema PR's)")
    ap.add_argument("--kits", type=Path, help="write a render kit per example into this directory")
    ap.add_argument("--label-lines", choices=["straight", "curved"],
                    help="how labels on lines are placed (Options.label_lines); curved for a spec with /req/labels/line")
    ap.add_argument("--marker-at", choices=["all", "points"],
                    help="where a Marker without placement.at is drawn (Options.marker_at_default); points for a spec "
                         "with the Marker placement of #241")
    ap.add_argument("--feature-pass-order", choices=["per-element", "whole-feature", "whole-feature-per-zorder", "per-feature"],
                    help="how feature passes are ordered (Options.feature_pass_order); whole-feature-per-zorder for "
                         "a spec with the drawing order of #304 (agreed on #233, Dec 9)")
    ap.add_argument("--rule-order", choices=["data-layer", "rules", "rules-by-type"],
                    help="the order of drawing within a pass and zOrder (Options.rule_order); rules, with "
                         "--feature-pass-order per-feature, for a spec with the text agreed on #357")
    ap.add_argument("--text-values", choices=["main", "as-text"],
                    help="values where a string is expected (Options.text_values); as-text for a spec with #267")
    ap.add_argument("--selector-values", choices=["true-only", "falsy"],
                    help="which selector values select (Options.selector_values); falsy for a spec with #267")
    ap.add_argument("names", nargs="*")
    args = ap.parse_args(argv)
    global DRAFT
    if args.label_lines:
        DRAFT = DRAFT.with_(label_lines=args.label_lines)
    if args.marker_at:
        DRAFT = DRAFT.with_(marker_at_default=args.marker_at)
        if args.marker_at == "points":
            _marker_at_points(args.spec)
    if args.feature_pass_order:
        DRAFT = DRAFT.with_(feature_pass_order=args.feature_pass_order)
    if args.rule_order:
        DRAFT = DRAFT.with_(rule_order=args.rule_order)
    if args.text_values:
        DRAFT = DRAFT.with_(text_values=args.text_values)
    if args.selector_values:
        DRAFT = DRAFT.with_(selector_values=args.selector_values)
    return build(args.spec, args.names, args.extra_schema, args.kits)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
