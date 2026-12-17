# 05-casing: Built-in casing

Part of the rendering-pass cases of [opengeospatial/cartographic-symbology#212](https://github.com/opengeospatial/cartographic-symbology/issues/212). From maxcollombin/pycartosym [`examples/passes/05-casing`](https://github.com/maxcollombin/pycartosym/tree/main/examples/passes) (MIT License, © Maxime Collombin), with `marker: null;` added to each top-level rule so that no default Dot is drawn.

The same mechanisms on a real map: the Annex C use cases on visualization passes and on casings, `zOrder` and a
feature pass, roads and railways from Oslo S to Kværner, in [#233](https://github.com/opengeospatial/cartographic-symbology/pull/233).

## Style

```css
// Built-in casing, no passes needed.
[kind = 'road'] { marker: null; stroke: { color: white; width: 3 px; casing: { color: black; width: 1 px; }; }; }
```

## What should be drawn

Each road has a white 3 px stroke with a black casing 1 px beyond each side (5 px in all, [#147](https://github.com/opengeospatial/cartographic-symbology/issues/147)). The roads have the same `zOrder`, so the casings of all roads are drawn before their main strokes: the crossing and the T-junction merge, and the map looks the same as 04.

## Files

- `style.cscss`: the style in CartoSym-CSS
- `style.cs.json`: the same in CartoSym-JSON, converted from `style.cscss` with pycartosym 0.9.0
- `Roads.geojson`: the data layer `Roads` (3 features, EPSG:25833)
- `view.json`: extent (EPSG:25833), size in pixels, scale denominator and map background
- `draft-render.png`: the draft renderer, at 2 × the size of `view.json`
- `draft-render-detail.png`: the same, the crossing and the T-junction enlarged 4 ×

Render each data layer with the style at the extent and size of `view.json`, on its background color.

## Other renderers

Pull requests to [henrik716/cartosym-draft-check](https://github.com/henrik716/cartosym-draft-check) are welcome:
`style.sld` (SLD/SE), `style.maplibre.json` or a note on why MapLibre can't express the case, and renders from
other software (e.g. `qgis-render.png`), with a line here on what it can't express.

- QGIS 4.2.3 (`qgis-render*.png`, set up and rendered by [`qgis/render_kits.py`](../../../qgis/render_kits.py)): QGIS has no casing: a black 5 px line at rendering pass 0 beneath the white 3 px line at pass 1, the same setup as 04.

## SLD/SE and MapLibre

Written by pycartosym (main, after 0.6.6) from the style, as `cartosym <style>.cscss --to-format sld|maplibre`. They show what the two formats do with the case; they are not renders.

- `style.cscss`, SLD/SE: not written, the writer refuses it: `Stroke.casing` has no SLD/SE mapping
- `style.cscss`, MapLibre: not written, the writer refuses it: a rule with no name or data layer has no MapLibre layer id, and `stroke.casing` has no MapLibre mapping
