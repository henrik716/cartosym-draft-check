"""Picture for #357: a Zones rule written after Roads, shared element passes (rule_order="rules"): without a zOrder
the roads are drawn over the zone, with zOrder: 2 the zone covers them.
Usage: uv run python reports/rule-order-357/make_later_fill.py reports/rule-order-357"""
import io, sys
from pathlib import Path
import pycartosym, resvg_py
from PIL import Image, ImageDraw, ImageFont
from cartosym_draft import passes
from cartosym_draft.render import render

OUT = Path(sys.argv[1])
case = {c.name: c for c in passes.CASES}["13-translucent-passes"]
layers = {l.id: l for l in case.layers}
ROADS = "Roads { marker: null; stroke: { color: white; width: 8 px; casing: { color: black; width: 2 px } }; }\n"
PANELS = [("Same zOrder", "Zones { marker: null; fill: { color: #5b8c5a }; }"),
          ("Zones with zOrder: 2", "Zones { marker: null; zOrder: 2; fill: { color: #5b8c5a }; }")]
opts = passes.DRAFT.with_(rule_order="rules", feature_pass_order="per-feature")
font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)
W, H, cap, gap = 600, 400, 44, 16
sheet = Image.new("RGB", (2 * W + 3 * gap, H + cap + 2 * gap), "white")
d = ImageDraw.Draw(sheet)
for i, (title, zones) in enumerate(PANELS):
    style = pycartosym.Converter().cscss_to_csjson(ROADS + zones)
    a, b = (render(style, [layers[x] for x in o], passes.VIEW, opts) for o in (("Roads", "Zones"), ("Zones", "Roads")))
    ims = [Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=s, zoom=2)))).convert("RGB") for s in (a, b)]
    print(title, "same picture in both layer orders:", ims[0].tobytes() == ims[1].tobytes())
    x = gap + i * (W + gap)
    d.text((x, gap), title, fill="black", font=font)
    sheet.paste(ims[0], (x, gap + cap))
sheet.save(OUT / "rule-order-later-fill.png")
