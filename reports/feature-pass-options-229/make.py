import sys, io
from pathlib import Path
import pycartosym, resvg_py
from PIL import Image, ImageDraw, ImageFont
from cartosym_draft.render import Layer, View, render
from cartosym_draft.options import Options

OUT = Path(sys.argv[1])
CSS = """Transport
{
   marker: null;
   zOrder: z_order;
   [class = 'road'] { stroke: { color: #fde7a0; width: 10 px; casing: { color: #a8452a; width: 2 px } }; }
   [class = 'railway'] { stroke: { color: #ffffff; width: 2 px; dashPattern: [ 6 px, 6 px ]; casing: { color: #3d4450; width: 1.5 px } }; }
   [feature.pass = -1][class = 'railway'][bridge = true] { stroke: { color: #ffffff; width: 10 px; casing: { color: #3d4450; width: 1.5 px } }; }
}
"""
(OUT / "style.cscss").write_text(CSS, encoding="utf-8")
style = pycartosym.Converter().cscss_to_csjson(CSS)

def line(coords, **p):
    return {"type": "Feature", "properties": p, "geometry": {"type": "LineString", "coordinates": coords}}

# y up in data; 300 x 200 m, 1 m = 1 px
roads = [
    line([[20, 140], [280, 140]], **{"class": "road", "name": "Flyover", "z_order": 2}),
    line([[160, 140], [250, 195]], **{"class": "road", "name": "Ramp, joins the flyover", "z_order": 2}),
    line([[90, 0], [90, 200]], **{"class": "road", "name": "Street", "z_order": 1}),
    line([[90, 70], [280, 50]], **{"class": "road", "name": "Side street, joins the street", "z_order": 1}),
]
rail_bridge = [
    line([[230, 0], [230, 30]], **{"class": "railway", "bridge": False, "z_order": 1}),
    line([[230, 30], [230, 85]], **{"class": "railway", "bridge": True, "z_order": 2}),
    line([[230, 85], [230, 110]], **{"class": "railway", "bridge": False, "z_order": 1}),
]
rail_ground = [line([[230, 0], [230, 110]], **{"class": "railway", "bridge": False, "z_order": 1})]

view = View(bbox=(0, 0, 300, 200), width=300, height=200, background="#e8e4da")
panels = [
    ("1. Group, by the data", "whole-feature-per-zorder", rail_bridge),
    ("1. The same without the railway bridge", "whole-feature-per-zorder", rail_ground),
    ("2. Group, by the style (every zOrder)", "whole-feature", rail_bridge),
    ("3. Each feature", "per-feature", rail_bridge),
]
Z = 2
imgs = []
for title, order, rails in panels:
    svg = render(style, [Layer("Transport", roads + rails)], view, Options().with_(feature_pass_order=order))
    png = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=Z)))).convert("RGB")
    slug = title.split(" ")[0].rstrip(".") + "-" + order + ("-nobridge" if rails is rail_ground else "")
    png.save(OUT / f"{slug}.png")
    imgs.append((title, png))

try:
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)
except OSError:
    font = ImageFont.load_default()
W, H, cap, gap = 300 * Z, 200 * Z, 44, 16
sheet = Image.new("RGB", (2 * W + 3 * gap, 2 * (H + cap) + 3 * gap), "white")
d = ImageDraw.Draw(sheet)
for i, (title, png) in enumerate(imgs):
    x = gap + (i % 2) * (W + gap); y = gap + (i // 2) * (H + cap + gap)
    d.text((x, y + 4), title, fill="black", font=font)
    sheet.paste(png, (x, y + cap))
sheet.save(OUT / "feature-pass-options-229.png")
print("ok")
