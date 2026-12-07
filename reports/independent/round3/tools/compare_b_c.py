"""Compare rounds B and C of round 3 (six runs each, in <scratchpad>/runs/b1..b6 and c1..c6).

uv run --no-project --with numpy --with pillow python compare_b_c.py <scratchpad>
"""
import itertools
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

S = Path(sys.argv[1])
THRESH = 48
N = 6
MODELS = {1: "Opus", 2: "Opus", 3: "Sonnet", 4: "Sonnet", 5: "Haiku", 6: "Haiku"}


def diff(a, b):
    if a is None or b is None:
        return None
    if a.size != b.size:
        b = b.resize(a.size)
    d = np.abs(np.asarray(a, dtype=int) - np.asarray(b, dtype=int)).max(axis=2)
    return 100.0 * (d > THRESH).mean()


fmt = lambda v: "—" if v is None else f"{v:.1f}"

# Round B
runs = [S / "runs" / f"b{i}" for i in range(1, N + 1)]
mapping = json.loads((S / "private" / "round-b-mapping.json").read_text(encoding="utf-8"))
out = S / "round-b" / "compare"
(out / "strips").mkdir(parents=True, exist_ok=True)
head = " | ".join(f"ours–b{i}" for i in range(1, N + 1))
lines = ["# Round B (round 3): requirement and Annex C examples on the test merge", "",
         f"Share of pixels (%) that differ clearly (a channel by more than {THRESH}). ours = the draft renderer "
         "on white, without the context layers. b1, b2 Opus; b3, b4 Sonnet; b5, b6 Haiku. "
         "Same model = the difference between the two runs of one model.", "",
         f"| case | example | panel | {head} | Opus | Sonnet | Haiku | max run–run |",
         "|---|---|---|" + "---|" * (N + 4)]
for case, m in mapping.items():
    ours = Image.open(S / "round-b" / "ours" / f"{case}.png").convert("RGB")
    ims = []
    for r in runs:
        p = r / "out" / f"{case}-1.png"
        ims.append(Image.open(p).convert("RGB") if p.exists() else None)
    pairs = [diff(a, b) for a, b in itertools.combinations(ims, 2)]
    pairs = [p for p in pairs if p is not None]
    same = [diff(ims[0], ims[1]), diff(ims[2], ims[3]), diff(ims[4], ims[5])]
    lines.append(f"| {case} | {m['example']} | {m['label']} | "
                 + " | ".join(fmt(diff(ours, im)) for im in ims) + " | "
                 + " | ".join(fmt(s) for s in same) + f" | {fmt(max(pairs) if pairs else None)} |")
    tiles = [("ours", ours)] + [(f"{r.name} {MODELS[i + 1]}", im) for i, (r, im) in enumerate(zip(runs, ims)) if im is not None]
    w, h = ours.size
    strip = Image.new("RGB", (len(tiles) * (w + 8), h + 20), "white")
    dr = ImageDraw.Draw(strip)
    for i, (lab, im) in enumerate(tiles):
        strip.paste(im.resize((w, h)), (i * (w + 8), 20))
        dr.text((i * (w + 8) + 4, 4), lab, fill="black")
    strip.save(out / "strips" / f"{case}.png")
(out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

# Round C
exp = json.loads((S / "private" / "round-c-expected.json").read_text(encoding="utf-8"))
res = {}
for i in range(1, N + 1):
    p = S / "runs" / f"c{i}" / "results.json"
    res[f"c{i}"] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def norm(v):
    """Comparable form: numbers rounded, errors as 'error', points as {x, y}."""
    if isinstance(v, dict) and "error" in v:
        return "error"
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float)):
        return round(float(v), 9)
    if isinstance(v, list):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        if set(v) == {"x", "y"}:
            return {"x": norm(v["x"]), "y": norm(v["y"])}
        return {k: norm(x) for k, x in v.items()}
    return v


def expected(e):
    """The harness writes most expectations as text: 'null', 'true', '{x: 10, y: -4}', ..."""
    v = e["expect"]
    if isinstance(v, str):
        t = v.strip()
        if t in ("null", "true", "false"):
            return {"null": None, "true": True, "false": False}[t]
        if t.startswith("{") and ":" in t:
            try:
                return json.loads(re.sub(r"([A-Za-z_]\w*)\s*:", r'"\1":', t))
            except ValueError:
                return v
        if t.startswith("error"):
            return "error"
    return v


keys = [f"c{i}" for i in range(1, N + 1)]
lines = ["# Round C (round 3): expressions", "",
         "Harness cases where a run differs from the expected value, and every probe (probes have no expected "
         "value). c1, c2 Opus; c3, c4 Sonnet; c5, c6 Haiku. `readings` = number of different results.", "",
         "| id | expected | readings | " + " | ".join(keys) + " |", "|---|---|---|" + "---|" * N]
agree = n_exp = 0
cell = lambda g: json.dumps(g, ensure_ascii=False)[:50].replace("|", "\\|")
for cid, e in exp.items():
    got = [norm(res[k].get(cid, "MISSING")) for k in keys]
    distinct = len({json.dumps(g, sort_keys=True) for g in got})
    if e["expect"] is not None:
        n_exp += 1
        want = norm(expected(e))
        if all(g == want for g in got):
            agree += 1
            continue
        lines.append(f"| {cid} | {cell(want)} | {distinct} | " + " | ".join(cell(g) for g in got) + " |")
    else:
        lines.append(f"| {cid} | (probe) | {distinct} | " + " | ".join(cell(g) for g in got) + " |")
lines.insert(3, f"All six runs give the expected value in {agree} of {n_exp} harness cases.\n")
(S / "round-c" / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("ok")
