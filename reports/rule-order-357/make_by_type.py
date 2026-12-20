"""Renders for #357, the requirement as posted there: rule_order="rules-by-type" against the default "data-layer".
Kits 12 and 13 with the data layers in both orders (composites), all 13 passes kits (pixel differences), and the
Annex C examples of doc_examples.py (pixel differences; the figures that differ are saved, with a side-by-side).
Usage: uv run python reports/rule-order-357/make_by_type.py reports/rule-order-357"""
import sys, io
from pathlib import Path
import pycartosym, resvg_py
from PIL import Image, ImageChops, ImageDraw, ImageFont
from cartosym_draft import passes
from cartosym_draft import doc_examples as de
from cartosym_draft.render import render

OUT = Path(sys.argv[1])
SPEC = (Path(__file__).resolve().parents[3] / "cartographic-symbology" / "1-core/examples")
Z = 2
CASES = {c.name: c for c in passes.CASES}
font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)
BY_TYPE = passes.DRAFT.with_(rule_order="rules-by-type")


def png(svg, zoom=Z):
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom)))).convert("RGB")


def ndiff(a, b):
    if a.size != b.size:
        return -1
    return sum(1 for p in ImageChops.difference(a, b).convert("L").getdata() if p)


# 1. Kits 12 and 13, both layer orders
for name, a, b in (("12-shared-zorder", "Roads", "Rails"), ("13-translucent-passes", "Zones", "Roads")):
    case = CASES[name]
    style = pycartosym.Converter().cscss_to_csjson(case.css)
    layers = {l.id: l for l in case.layers}
    panels, singles = [], {}
    for mode, label, opts in (("data-layer", "Text now", passes.DRAFT),
                              ("rules-by-type", "Rule order by feature type", BY_TYPE)):
        for order in ((a, b), (b, a)):
            img = png(render(style, [layers[i] for i in order], passes.VIEW, opts))
            img.save(OUT / f"{name}-{mode}-{order[0].lower()}-first.png")
            singles[(mode, order[0])] = img
            panels.append((f"{label}, {order[0]} first", img))
    W, H, cap, gap = 300 * Z, 200 * Z, 44, 16
    sheet = Image.new("RGB", (2 * W + 3 * gap, 2 * (H + cap) + 3 * gap), "white")
    d = ImageDraw.Draw(sheet)
    for i, (title, img) in enumerate(panels):
        x = gap + (i % 2) * (W + gap); y = gap + (i // 2) * (H + cap + gap)
        d.text((x, y + 4), title, fill="black", font=font)
        sheet.paste(img, (x, y + cap))
    sheet.save(OUT / f"rule-order-by-type-{name}.png")
    first = a if name.startswith("12") else a  # the layer expected first under data-layer: Roads (12), Zones (13)
    for g in (a, b):
        print(f"kit {name}: by-type, {g} first == data-layer, {first} first: "
              f"{ndiff(singles[('rules-by-type', g)], singles[('data-layer', first)])} px differ")
        print(f"kit {name}: by-type, {g} first == data-layer, {b} first: "
              f"{ndiff(singles[('rules-by-type', g)], singles[('data-layer', b)])} px differ")

# 2. All 13 passes kits, default layer order
print("all kits (default layer order), pixels differing, data-layer vs rules-by-type:")
for case in passes.CASES:
    style = pycartosym.Converter().cscss_to_csjson(case.css)
    a = png(render(style, case.layers, passes.VIEW, passes.DRAFT))
    b = png(render(style, case.layers, passes.VIEW, BY_TYPE))
    print(f"  {case.name}: {ndiff(a, b)}")

# 3. The Annex C examples
print("Annex C examples, pixels differing (zoom 1):")
font_s = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 22)
base = de.DRAFT
for ex in de.EXAMPLES:
    css_path = SPEC / (f"{ex.subdir}/" if ex.subdir else "") / f"{ex.name}.cscss"
    if not css_path.exists():
        print(f"  {ex.name}: skipped, no {css_path}")
        continue
    try:
        style, _ = de.to_json(css_path.read_text(encoding="utf-8"))
        imgs = {}
        for mode, opts in (("data-layer", base), ("rules-by-type", base.with_(rule_order="rules-by-type"))):
            de.DRAFT = opts
            imgs[mode] = png(de.render_example(ex, [style] * len(ex.views())), 1)
        n = ndiff(imgs["data-layer"], imgs["rules-by-type"])
        print(f"  {ex.name}: {n}")
        if n:
            for mode, img in imgs.items():
                img.save(OUT / f"annex-c-{ex.name}-{mode}.png")
            w, h = imgs["data-layer"].size
            sheet = Image.new("RGB", (2 * w + 48, h + 60), "white")
            d = ImageDraw.Draw(sheet)
            for i, (mode, label) in enumerate((("data-layer", "Text now"), ("rules-by-type", "Rule order by feature type"))):
                d.text((16 + i * (w + 16), 14), label, fill="black", font=font_s)
                sheet.paste(imgs[mode], (16 + i * (w + 16), 50))
            sheet.save(OUT / f"annex-c-{ex.name}-side-by-side.png")
    except Exception as e:  # the data may be missing
        print(f"  {ex.name}: skipped, {type(e).__name__}: {e}")
    finally:
        de.DRAFT = base
