"""Build the walkthrough of the third round of independent readings (7 December 2026).

Usage: python tools/build_round3_walkthrough.py [--artifact PATH]

Writes gallery/round3-readings.html (for GitHub Pages, with the site's bar and the images as files) and, with
--artifact, the same page as one document with the images inside, for publishing as an Artifact.
The record behind it is reports/independent/round3/ (README.md, compare-b/, compare-c.md, check/).
Styles and helpers come from build_renders_walkthrough.py, so the two records look alike.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_renders_walkthrough import CSS, chips, esc, jpeg, link_issues  # noqa: E402

PAGES = "https://henrik716.github.io/cartosym-draft-check/gallery"

ROOT = Path(__file__).resolve().parent.parent
R3 = ROOT / "reports" / "independent" / "round3"
STRIPS = R3 / "compare-b" / "strips"
REPO = "https://github.com/henrik716/cartosym-draft-check/blob/main"
TREE = "https://github.com/henrik716/cartosym-draft-check/tree/main"
SPEC = "https://github.com/opengeospatial/cartographic-symbology"
FORK = "https://github.com/henrik716/cartographic-symbology"

B = ["b1 Opus", "b2 Opus", "b3 Sonnet", "b4 Sonnet", "b5 Haiku", "b6 Haiku"]
C = ["c1 Opus", "c2 Opus", "c3 Sonnet", "c4 Sonnet", "c5 Haiku", "c6 Haiku"]
K = ["k1 Opus", "k2 Sonnet", "k3 Haiku"]

STATUS = {"fix": "Fixed, in review", "proposal": "Open", "ours": "Holds"}

# Each finding: status fix / proposal (open) / ours (holds). rows: (label, reader labels, values, the reading wanted).
FINDINGS = [
    dict(id="F1", group="Rendering", status="proposal",
         title="Example 13: feature passes and the opacity of the tunnels", req="#233 example 13, #207, /rec/core/opacity-together",
         text="Three runs draw the tunnels darker than the draft renderer. Two causes. Opacity: b4, b5 and b6 apply "
              "the tunnels' opacity: 0.4 to the casing and then to the stroke, so the casing shows through; the "
              "recommendation to fade them together has a NOTE saying the choice is still under consideration. Passes: "
              "nothing in the text says that a rule without a feature.pass condition draws in pass 0 only, so b6 draws "
              "the roads in feature pass -1 as well; b1 and b3 avoid it with a rule of their own.",
         rows=[("Tunnels", B, ["pale", "pale", "pale", "dark", "dark", "dark"], "pale"),
               ("Pass −1", B, ["own rule", "pass 0 only", "own rule", "pass 0 only", "pass 0 only", "every pass"],
                "pass 0 only")],
         next="A reply on #207 answers Jérôme's question of 5 December and gives this evidence; the clause 7 PR "
              "writes the sentence. Whether the clause 7 PR also settles the opacity is asked there.",
         imgs=[("case-02", "Example 13, the draft renderer and the six runs", 1824),
               ("case-02-tunnels", "Example 13, tunnels: the draft renderer, b1, b2, b3 (top), b4, b5, b6 (bottom)", 1216)]),
    dict(id="F2", group="Rendering", status="proposal",
         title="Drawing order: phases across features against the painter's algorithm",
         req="/req/vector/stroke, /req/vector/marker, clause 7 and Annex C (commented out)",
         text="Five of the six runs note that the phases (fills, then casings, strokes, centre lines and markers of all "
              "features with the same zOrder) do not say whether they span data layers, and that they conflict with "
              "the painter's algorithms in the commented-out text of clause 7 and Annex C, which also differ from each "
              "other. No picture in this round depends on it.",
         rows=[], next="For the clause 7 / rc-casing PR.", imgs=[]),
    dict(id="F3", group="Expressions", status="fix", title="`a -4` read as a tuple everywhere",
         req="clause 16, /req/cscss/expressions (#300)",
         text="Clause 16 said that a - after whitespace and before a number starts a new element of a tuple, as in "
              "position: 10 -4. All six runs applied it everywhere, so [a -4 > 0] compared the tuple (a, -4) with 0, "
              "where CQL2-Text reads a - 4 > 0. Now the rule applies only where a tuple can be given (position, the "
              "size of an Image, a color, a colorMap entry); elsewhere the - is a subtraction with the usual priorities. "
              "A check run (k1) found that a first wording could make a -4 * 2 mean (a - 4) * 2; the wording now says "
              "a - (4 * 2).",
         rows=[("Round 3", C, ["tuple"] * 6, "subtraction"), ("Check", K, ["subtraction"] * 3, "subtraction")],
         next=f'Commit 1bfd009 on #300. Harness cases cscss-selector-minus and cscss-selector-minus-priority (pycartosym 0.9.0 passes both).',
         imgs=[]),
    dict(id="F4", group="Expressions", status="fix", title="An array update that adds an element",
         req="/req/json/array-element-update, example 4",
         text="The requirement said index is the index of an element of the array. Example 4 writes "
              "marker.elements[2] on a marker of two Dots, to add a Text at 1:5000 (found by c1). Now index may also "
              "be the number of elements the array has when the update applies, which adds the value at its end.",
         rows=[("Check", K, ["appends"] * 3, "appends")],
         next=f'Commit 40ec10f on the branch round3-fixes, for a new PR.', imgs=[]),
    dict(id="F5", group="Expressions", status="fix", title="visualization.* in Annex B",
         req="Annex B, clause 7 NOTE",
         text="Clause 7 defines only viz (viz.sd for the scale denominator), but Annex B's table of System "
              "Identifiers still wrote visualization.scaleDenominator, visualization.pass and so on, and so did the "
              "harness case core-scale. The runs split on the old name.",
         rows=[("Round 3", C, ["error", "error", "25000", "25000", "error", "error"], None)],
         next="Annex B and the NOTE in round3-fixes (40ec10f); the harness case now uses viz.sd (05a6438).", imgs=[]),
    dict(id="F6", group="Expressions", status="proposal", title="Updates the text does not cover",
         req="/req/json/array-element-update",
         text="An update with an index past the end of the array was an error for every run. An update of a marker "
              "that an earlier rule set to null gave three readings in round 3; the check runs all gave an error.",
         rows=[("Round 3", C, ["null", "default Dot", "error", "error", "error", "error"], None)],
         next="Asked in the round3-fixes PR whether they go there or into the clause 7 PR.", imgs=[]),
    dict(id="F7", group="Expressions", status="proposal", title="How a tuple is written in CartoSym-JSON",
         req="clause 17, the schema",
         text="The schema allows a point as {x, y} or [x, y], and the examples use the object for position and the "
              "array for hotSpot. One Haiku run wrote arrays throughout; c1 wrote arrays when the values have units.",
         rows=[("Round 3", C, ["mixed", "object", "object", "object", "object", "array"], None)],
         next="Not raised yet.", imgs=[]),
    dict(id="F8", group="Expressions", status="ours", title="Operator priority, grouping and signs",
         req="clause 16 (#225), #300, #199",
         text="All six runs gave the same result for all 39 probes: -2 ^ 2 is -4, -2 ^ 0.5 is -1.414, not a = 1 and "
              "b = 2 is (not a = 1) and b = 2, (1 + 2) * 3 is 9, (1, 2) and () are arrays, a in (1 + 2) tests for 3. "
              "Round 2 had found splits in exactly these places. 2 ^ 3 ^ 2 is 64 for all six, by the table's "
              "left-to-right rule, where mathematics and most languages give 512: a question for Maxime, not a "
              "fix.", rows=[], next="", imgs=[]),
    dict(id="F9", group="Rendering", status="ours", title="Example 12, example 14, nested rules, colorMap breaks, stipples",
         req="#233, #295, #200, #286, #288, #301",
         text="All six pictures match the draft renderer's to 0.2 % of pixels or better. Random dot fills fall in "
              "different places in every run, as the text allows, but cover the same share of the fill: 3.9 to 4.0 % "
              "at density 0.1, 11.4 to 11.8 % at 0.3, 23.0 to 23.6 % at 0.6. Labels along lines differ by 2 to 3 %, "
              "from fonts and positions the text leaves open on purpose.",
         rows=[], next="",
         imgs=[("case-01", "Example 12, visualization passes", 1824), ("case-03", "Example 14, height above the river", 1824),
               ("case-17", "Random dot fill, density 0.3", 1824), ("case-20", "Stipple fill, checkerboard", 1824),
               ("case-12", "Labels along lines, curvesWithLine: true", 1824)]),
]


def card(f: dict) -> str:
    rows = "".join(f'<div class="readers"><span class="rl">{esc(lab)}</span>'
                   + (chips(labels, vals, want) if want is not None else "".join(
                       f'<span class="chip neutral"><b>{esc(l)}</b> {esc(v)}</span>' for l, v in zip(labels, vals)))
                   + '</div>' for lab, labels, vals, want in f["rows"])
    figs = "".join(f'<figure><figcaption>{esc(cap)}</figcaption><div class="strip"><img loading="lazy" '
                   f'alt="{esc(cap)}" src="{jpeg(next(d / (name + ".png") for d in (STRIPS, STRIPS.parent) if (d / (name + ".png")).exists()), w)}"></div></figure>'
                   for name, cap, w in f["imgs"])
    nxt = f'<p class="ask"><b>Next:</b> {esc(f["next"])}</p>' if f["next"] else ""
    return f"""<article class="card {f['status']}" id="{f['id']}">
<header><span class="cid">{f['id']}</span><h3>{esc(f['title'])}</h3><span class="status">{STATUS[f['status']]}</span></header>
<p class="req">{esc(f['req'])}</p>
<p class="ev">{esc(f['text'])}</p>{rows}{nxt}
{figs}
</article>"""


def short(r) -> str:
    """A reader's result in a few words: points as (x, y), marker elements by type, colour and size."""
    if isinstance(r, dict) and "error" in r:
        return "error"
    if r is None:
        return "NULL"
    if isinstance(r, bool):
        return "true" if r else "false"
    if isinstance(r, dict) and set(r) == {"x", "y"}:
        r = [r["x"], r["y"]]
    if isinstance(r, list) and len(r) == 2 and not any(isinstance(v, (list, dict)) and "type" in v for v in r):
        return "(" + ", ".join(short(v) if isinstance(v, (dict, list)) else str(v) for v in r) + ")"             if not all(isinstance(v, list) for v in r) else "; ".join(short(v) for v in r)
    if isinstance(r, list) and r and all(isinstance(e, dict) and "type" in e for e in r):
        def el(e):
            col = e.get("color", "")
            col = "#%02x%02x%02x" % tuple(col) if isinstance(col, list) else col
            size = e.get("size", {})
            size = size.get("px", size) if isinstance(size, dict) else size
            txt = e.get("text")
            txt = ("'" + txt + "'") if isinstance(txt, str) else ("name" if txt else "")
            return " ".join(str(x) for x in (e["type"], col, size, txt) if x not in ("", None, {}))
        return ", ".join(el(e) for e in r)
    if isinstance(r, dict) and "op" in r:
        def cq(x):
            if isinstance(x, dict) and "op" in x:
                a = [cq(y) for y in x["args"]]
                return f"({a[0]} {x['op']} {a[1]})" if len(a) == 2 else f"{x['op']}({', '.join(a)})"
            if isinstance(x, dict):
                return next(iter(x.values()))
            return repr(x) if isinstance(x, str) else str(x)
        return cq(r)
    return str(r)


def check_table() -> str:
    intended = json.loads((R3 / "check" / "check-intended.json").read_text(encoding="utf-8"))
    cases = {c["id"]: c for c in json.loads((R3 / "check" / "cases.json").read_text(encoding="utf-8"))}
    res = {k: json.loads((R3 / "check" / k / "results.json").read_text(encoding="utf-8")) for k in ("k1", "k2", "k3")}
    rows = []
    for cid, v in intended.items():
        c = cases[cid]
        src = c.get("cql2_text") or c["style"].strip().splitlines()[-1]
        want = v["intended"]
        want = "true" if want is True else want
        cells = "".join(f"<td>{esc(short(res[k].get(cid)))}</td>" for k in ("k1", "k2", "k3"))
        rows.append(f'<tr><td class="nw"><code>{esc(cid.replace("check-", ""))}</code></td><td><code>{esc(src[:80])}</code></td>'
                    f'<td>{esc(want)}</td>{cells}</tr>')
    return "".join(rows)


def page() -> tuple[str, str]:
    groups: dict[str, list[dict]] = {}
    for f in FINDINGS:
        groups.setdefault(f["group"], []).append(f)
    cards = "".join(f"<h3>{esc(g)}</h3>" + "".join(card(f) for f in fs) for g, fs in groups.items())
    body = f"""<div class="wrap">
<h1>Round 3 of independent readings: Part 1 with our open PRs</h1>
<p class="lede">Fresh Claude sessions wrote renderers and expression evaluators from the text of Part 1 alone, on <code>main</code> (4adfc94) with #233, #295, #300 and #301 merged locally, to find where the text can be read in more than one way before the PRs are reviewed. Three changes came out of it; three more runs then read the changed text. All readers were Claude models: a split shows that the text is open, agreement proves less. Nothing here is an SWG decision.</p>
<nav class="toc"><a href="#method">1. How</a><a href="#findings">2. Findings</a><a href="#check">3. Check of the fixes</a><a href="#links">4. Records</a></nav>
<div class="facts">
<div class="fact"><b>15</b><span>sealed runs: 6 renderers, 6 evaluators, 3 checks</span></div>
<div class="fact"><b>39 / 39</b><span>priority, grouping and sign probes read the same by all six</span></div>
<div class="fact"><b>3</b><span>fixes: <code>a -4</code> (#300), array appends, <code>viz.*</code> in Annex B</span></div>
<div class="fact"><b>16 / 16</b><span>check cases the new text settles, read as intended by all three</span></div>
</div>

<h2 id="method">1. How</h2>
<p>Only text no independent reader had seen since round 2 (26 November) was read. Round B: 21 rendering cases, one per panel, from Annex C examples 12 and 13 (#233) and 14 (#295) and the requirement examples for nested rules (#200), <code>[marked]</code> (#286), colorMap breaks (#288), labels along lines, random dot fills and stipple fills (#301). Round C: the 166 cases of the test harness without their expected values, and 58 probes for signs, operator priority (#225), grouping (#300), minus signs in CartoSym-CSS values, and array updates with nested rules (#285, #200). Each round had six runs, two each of Opus, Sonnet and Haiku, so a split between two runs of the same model points at the text rather than at a model. Each run got a sealed folder with the text (no figures) and the cases, under neutral names and without comments, and listed the files it read outside the folder: none. Pixel differences count a pixel when a channel differs by more than 48.</p>

<h2 id="findings">2. Findings</h2>
<p>Each card says what the runs did, with the reading the text now asks for in green (grey where the text does not settle it), and what happens next. Scroll the strips sideways: the draft renderer first, then b1 to b6.</p>
{cards}

<h2 id="check">3. Check of the fixes</h2>
<p>Three more sealed runs (k1 Opus, k2 Sonnet, k3 Haiku) read the round's text with the #300 follow-up and the round3-fixes branch applied, and evaluated 20 cases whose intended results were written down before the runs. Where the new text settles a case, all three gave the intended result. The cases it still leaves open (an index past the end, an update of a <code>null</code> marker, the old <code>visualization</code> name) came out the same in all three. The wording of #300 was changed once more after the check, for <code>a -4 * 2</code> and the list of properties that take a tuple; no run has read that last version, but the harness case for it passes with pycartosym.</p>
<div class="tablewrap"><table><thead><tr><th>Case</th><th>Input</th><th>Intended</th><th>k1 Opus</th><th>k2 Sonnet</th><th>k3 Haiku</th></tr></thead><tbody>{check_table()}</tbody></table></div>

<h2 id="links">4. Records</h2>
<ul class="plain">
<li><a href="{REPO}/reports/independent/round3/README.md">reports/independent/round3/</a>: the summary, the notes, code, images and results of all fifteen runs, the comparisons (<a href="{REPO}/reports/independent/round3/compare-b/report.md">pixels</a>, <a href="{REPO}/reports/independent/round3/compare-c.md">expressions</a>) and the scripts that built the sealed folders.</li>
<li><a href="{SPEC}/pull/300">#300</a> with the follow-up commit; the branch <a href="{FORK}/tree/round3-fixes">round3-fixes</a> for the new PR.</li>
<li><a href="{REPO}/reports/independent/round2/README.md">Round 2</a> (26 November) and <a href="{PAGES}/pr192-renders-walkthrough.html">round 1, in the #192 walkthrough</a>.</li>
</ul>
</div>"""
    head = ('<title>Round 3 of independent readings</title>\n'
            '<meta name="claude:search" content="A record of the third round of independent readings of OGC Cartographic '
            'Symbology Part 1: where fresh renderers and evaluators written from the text agree and split, the fixes '
            'made, and a check of them. Cards with chips per reader, strips of rendered maps, a results table.">\n'
            '<meta name="claude:viewport-fit-sides" content="cover">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans+'
            'Condensed:wght@600&family=IBM+Plex+Sans:wght@400;600&display=swap" rel="stylesheet">\n'
            f"<style>{CSS}\ntd.nw {{ white-space:nowrap; }}\n.chip.neutral {{ background:var(--paper); color:var(--ink); border:1px solid var(--rule); }}</style>\n")
    return head, link_issues(body)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--artifact", type=Path, help="also write the page as one document, images inside, here")
    args = ap.parse_args(argv)
    head, body = page()
    full = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f"{head}</head>\n<body>\n{body}\n</body>\n</html>\n")
    if args.artifact:
        args.artifact.write_text(full, encoding="utf-8")
        print(args.artifact, len(full) // 1024, "KiB")
    from cartosym_draft.assets import externalize_data_images
    from cartosym_draft.gallery import RECORD_IMAGES, RECORD_PAGES
    from cartosym_draft.nav import insert_topbar

    out = ROOT / "gallery" / "round3-readings.html"
    site = insert_topbar(full, out.name, **RECORD_PAGES[out.name])
    site = externalize_data_images(site, out.parent / RECORD_IMAGES[out.name], RECORD_IMAGES[out.name])
    out.write_text(site, encoding="utf-8")
    print(out, len(site) // 1024, "KiB")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
