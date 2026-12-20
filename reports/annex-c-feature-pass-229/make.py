"""Annex C "feature passes" example (Oslo S to Kvaerner, N50 Kartdata) under the three feature_pass_order options of #229.
Usage: uv run python reports/annex-c-feature-pass-229/make.py reports/annex-c-feature-pass-229"""
import sys, io
from pathlib import Path
import resvg_py
from PIL import Image, ImageChops, ImageDraw, ImageFont
from cartosym_draft import doc_examples as de

OUT = Path(sys.argv[1])
# Crops in figure pixels (900 x 600): the harbour interchange, and the railway bridge with the E18 bridge beside it
CROPS = {"harbour-interchange": (15, 290, 150, 380), "railway-bridge": (640, 380, 775, 470)}
ZOOM = 3
CSS = (Path(__file__).resolve().parents[3] / "cartographic-symbology" / "1-core/examples/gallery/feature-passes.cscss")

OPTIONS = [
    ("whole-feature-per-zorder", "1: the text now"),
    ("whole-feature", "2: whole data layer feature by feature"),
    ("per-feature", "3: each feature"),
]

ex = next(e for e in de.EXAMPLES if e.name == "feature-passes")
style, _ = de.to_json(CSS.read_text(encoding="utf-8"))
base = de.DRAFT
imgs = {}
for order, _label in OPTIONS:
    de.DRAFT = base.with_(feature_pass_order=order)
    svg = de.render_example(ex, [style])
    png = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=1)))).convert("RGB")
    png.save(OUT / f"annex-c-feature-passes-{order}.png")
    imgs[order] = png
de.DRAFT = base

lines = [f"figure {imgs[OPTIONS[0][0]].size[0]} x {imgs[OPTIONS[0][0]].size[1]} px"]
for i in range(3):
    for j in range(i + 1, 3):
        a, b = OPTIONS[i][0], OPTIONS[j][0]
        diff = ImageChops.difference(imgs[a], imgs[b]).convert('L').point(lambda v: 255 if v else 0)
        lines.append(f"{a} vs {b}: {diff.histogram()[255]} px differ")
        if (i, j) == (0, 1):
            diff.save(OUT / "diff-1-vs-2.png")
(OUT / "pixel-diff.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))

try:
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 20)
except OSError:
    font = ImageFont.load_default()
for name, CROP in CROPS.items():
    x0, y0, x1, y1 = CROP
    cw, ch = (x1 - x0) * ZOOM, (y1 - y0) * ZOOM
    gap, cap = 12, 36
    sheet = Image.new("RGB", (3 * cw + 4 * gap, ch + cap + 2 * gap), "white")
    d = ImageDraw.Draw(sheet)
    for k, (order, label) in enumerate(OPTIONS):
        x = gap + k * (cw + gap)
        d.text((x, gap), label, fill="black", font=font)
        sheet.paste(imgs[order].crop(CROP).resize((cw, ch), Image.LANCZOS), (x, gap + cap))
    sheet.save(OUT / f"annex-c-feature-pass-229-{name}.png")
    print(name, CROP, "sheet", sheet.size)
