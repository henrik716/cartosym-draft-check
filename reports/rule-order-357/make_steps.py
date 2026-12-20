"""The steps of the Rendering Order (#357, #229), one panel per step, for the spec's core-rule-order example.
Usage: uv run python reports/rule-order-357/make_steps.py <spec checkout> <output image>"""
import io
import re
import sys
from pathlib import Path

import resvg_py
from PIL import Image, ImageDraw, ImageFont

from cartosym_draft import doc_examples as de
from cartosym_draft.options import Options
from cartosym_draft.render import Layer, View, render

SPEC, OUT = Path(sys.argv[1]), Path(sys.argv[2])
Z = 3


def line(*coords, **p):
    return {"type": "Feature", "properties": p, "geometry": {"type": "LineString", "coordinates": list(coords)}}


# y up, 240 x 180 m, 1 m = 1 px. The main road comes first in the data, so only the rules put it on top.
ROADS = [line([0, 125], [240, 125], **{"class": "main"}),
         line([60, 0], [60, 180], **{"class": "minor"}),
         line([60, 45], [240, 45], **{"class": "minor"})]
RAILS = [line([165, 180], [165, 80], bridge=False), line([165, 80], [165, 12], bridge=True),
         line([165, 12], [165, 0], bridge=False)]
VIEW = View(bbox=(0, 0, 240, 180), width=240, height=180, background="#e8e4da")
OPTS = Options().with_(rule_order="rules", feature_pass_order="per-feature")

style, _ = de.to_json((SPEC / "1-core/examples/requirements/core-rule-order.cscss").read_text(encoding="utf-8"))
svgs = [render(style, [Layer("Roads", r), Layer("Railways", t)], VIEW, OPTS)
        for r, t in ((ROADS, RAILS), (ROADS[::-1], RAILS[::-1]))]
layers_swapped = render(style, [Layer("Railways", RAILS), Layer("Roads", ROADS)], VIEW, OPTS)


def png(svg):
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=Z)))).convert("RGB")


full = png(svgs[0])
for name, other in (("features reversed", svgs[1]), ("data layers swapped", layers_swapped)):
    print(name, "gives the same picture:", png(other).tobytes() == full.tobytes())

paths = list(re.finditer(r"<path\b[^>]*/>", svgs[0]))
for i, m in enumerate(paths):
    print(i, m.group(0)[:230])


def upto(n):
    """The picture with only the first n paths."""
    s = svgs[0]
    for m in reversed(paths[n:]):
        s = s[:m.start()] + s[m.end():]
    return png(s)


# 5 features drawn element by element (3 roads, 2 railways): 5 casings, 5 main strokes; then the bridge, 2 + 2
assert len(paths) == 14, len(paths)
PANELS = [("1. The casings", 5), ("2. The main strokes, in rule order", 10),
          ("3. The bridge: feature pass -1", 12), ("4. The bridge: feature pass 0", 14)]
assert upto(14).tobytes() == full.tobytes()
font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 30)
w, h, cap, gap = VIEW.width * Z, VIEW.height * Z, 52, 24
sheet = Image.new("RGB", (2 * w + gap, 2 * (h + cap) + gap), "white")
d = ImageDraw.Draw(sheet)
for i, (title, n) in enumerate(PANELS):
    x, y = (i % 2) * (w + gap), (i // 2) * (h + cap + gap)
    d.text((x, y + 4), title, fill="black", font=font)
    sheet.paste(upto(n), (x, y + cap))
sheet.save(OUT, quality=92)
print(OUT, sheet.size)
