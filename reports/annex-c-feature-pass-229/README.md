# Annex C feature passes under three options (#229, 2026-12-18)

The Annex C "feature passes" example (`1-core/examples/gallery/feature-passes.cscss` on `main`, N50 Kartdata of Oslo S to Kværner, the gallery's view and land-cover background) rendered with each `feature_pass_order`.

| Panel | Option | `feature_pass_order` |
|---|---|---|
| Left | 1: the text now | `whole-feature-per-zorder` |
| Middle | 2: whole data layer feature by feature | `whole-feature` |
| Right | 3: each feature | `per-feature` |

- `annex-c-feature-passes-<option>.png`: the full figure (900 x 600 px) for each option.
- `annex-c-feature-pass-229-harbour-interchange.png`: crop of the road junctions at the harbour (figure pixels 15,290 to 150,380), 3x, Lanczos.
- `annex-c-feature-pass-229-railway-bridge.png`: crop of a railway bridge with the road beside it (figure pixels 640,380 to 775,470), 3x, Lanczos.
- `diff-1-vs-2.png`: the pixels that differ between options 1 and 2.
- `pixel-diff.txt`: the pixel counts. Options 1 and 3 give the same figure (0 px differ); each differs from option 2 in 5,095 of 540,000 px.

Rebuild: `uv run python reports/annex-c-feature-pass-229/make.py reports/annex-c-feature-pass-229`
