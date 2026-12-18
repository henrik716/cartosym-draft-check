# Feature-pass options on #229 (2026-12-18)

The picture posted on [cartographic-symbology#229](https://github.com/opengeospatial/cartographic-symbology/issues/229) (Dec 18, 16:47 UTC): one data layer with `zOrder: z_order`, a flyover and a ramp on level 2, a street and a side street on level 1, and a railway bridge on level 2 with a white band in feature pass -1 (`style.cscss`).

| Panel | Option | `feature_pass_order` |
|---|---|---|
| Top left | 1, the group, decided by the data (the text on `main`) | `whole-feature-per-zorder` |
| Top right | 1, without the railway bridge | `whole-feature-per-zorder` |
| Bottom left | 2, the group, decided by the style (every level) | `whole-feature` |
| Bottom right | 3, each feature | `per-feature` |

Rebuild: `uv run python reports/feature-pass-options-229/make.py reports/feature-pass-options-229`
