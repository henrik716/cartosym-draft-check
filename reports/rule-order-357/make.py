"""Renders for #357: default order (by data layer) against rule_order="rules", kits 12 and 13, with the data layers
in both orders. Usage: uv run python reports/rule-order-357/make.py reports/rule-order-357"""
import sys, io
from pathlib import Path
import pycartosym, resvg_py
from PIL import Image, ImageDraw, ImageFont
from cartosym_draft import passes
from cartosym_draft.render import render

OUT = Path(sys.argv[1])
Z = 2
CASES = {c.name: c for c in passes.CASES}
font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 26)


def png(svg):
    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=Z)))).convert("RGB")


for name, first, second in (("12-shared-zorder", "Zones", "Roads"), ("13-translucent-passes", "Zones", "Roads")):
    case = CASES[name]
    style = pycartosym.Converter().cscss_to_csjson(case.css)
    layers = {l.id: l for l in case.layers}
    # kit 12's layers are Roads and Rails
    ids = [l.id for l in case.layers]
    a, b = (ids[0], ids[1]) if name.startswith("12") else ("Zones", "Roads")
    panels = []
    for mode, label, opts in (("data-layer", "Text now", passes.DRAFT),
                              ("rules", "Rule order", passes.DRAFT.with_(rule_order="rules"))):
        for order in ((a, b), (b, a)):
            svg = render(style, [layers[i] for i in order], passes.VIEW, opts)
            img = png(svg)
            img.save(OUT / f"{name}-{mode}-{order[0].lower()}-first.png")
            panels.append((f"{label}, {order[0]} first", img))
    W, H, cap, gap = 300 * Z, 200 * Z, 44, 16
    sheet = Image.new("RGB", (2 * W + 3 * gap, 2 * (H + cap) + 3 * gap), "white")
    d = ImageDraw.Draw(sheet)
    for i, (title, img) in enumerate(panels):
        x = gap + (i % 2) * (W + gap); y = gap + (i // 2) * (H + cap + gap)
        d.text((x, y + 4), title, fill="black", font=font)
        sheet.paste(img, (x, y + cap))
    sheet.save(OUT / f"rule-order-{name}.png")
print("ok")

# Annex C "feature passes" example (needs the N50 data of Oslo, as the gallery does): whole-feature-per-zorder
# against per-feature.
try:
    import re
    from cartosym_draft import doc_examples as de
    ex = next(e for e in de.EXAMPLES if e.name == "feature-passes")
    css = (Path(__file__).resolve().parents[3] / "cartographic-symbology" / "1-core/examples/gallery/feature-passes.cscss")
    style, _ = de.to_json(css.read_text(encoding="utf-8"))
    base = de.DRAFT
    svgs = {}
    for order in ("whole-feature-per-zorder", "per-feature"):
        de.DRAFT = base.with_(feature_pass_order=order)
        svgs[order] = de.render_example(ex, [style])
        Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svgs[order], zoom=1)))).save(
            OUT / f"annex-c-feature-passes-{order}.png")
    de.DRAFT = base
    norm = lambda s: re.sub(r'id="([a-z]+)\d+"|url\(#([a-z]+)\d+\)|href="#[a-z]+\d+"', "ID", s)
    print("annex C identical (ignoring ids):", norm(svgs["whole-feature-per-zorder"]) == norm(svgs["per-feature"]))
except Exception as e:  # the data may be missing
    print("annex C skipped:", type(e).__name__, e)
