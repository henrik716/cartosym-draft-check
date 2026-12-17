# 12-shared-zorder: Two data layers sharing a zOrder

Part of the rendering-pass cases of [opengeospatial/cartographic-symbology#212](https://github.com/opengeospatial/cartographic-symbology/issues/212). Added for #212 from the list on [#197](https://github.com/opengeospatial/cartographic-symbology/issues/197) (cartosym-draft-check).

The same mechanisms on a real map: the Annex C use cases on visualization passes and on casings, `zOrder` and a
feature pass, roads and railways from Oslo S to Kværner, in [#233](https://github.com/opengeospatial/cartographic-symbology/pull/233).

## Style

```css
// Roads and a railway in two data layers with the same zOrder, both with
// casings. /req/casing/casing draws the casings of all features "of a data
// layer" with the same zOrder beneath the main strokes of those features, so
// each data layer is drawn complete before the next (clause 7, Rendering Order).
Roads { marker: null; stroke: { color: #f5d76e; width: 8 px; casing: { color: #6b4f1d; width: 1.5 px } }; }
Rails { marker: null; stroke: { color: white; width: 3 px; dashPattern: [ 6 px, 6 px ]; casing: { color: #333333; width: 1.5 px } }; }
```

## What should be drawn

Roads and the railway have the same `zOrder` (the default). `/req/casing/casing` draws the casings of the features "of a data layer", so each data layer is drawn complete before the next, roads then railway (the Rendering Order in clause 7): the roads' casings, then their yellow main strokes, which join at the crossing and the T-junction; then the railway: a dark 6 px band (its casing, 1.5 px beyond each side of the stroke) with the white dashes on it. Where the railway crosses a road, the dark band runs unbroken across the road's yellow stroke and casing, and nothing of the road lies over it.

## Settled in the text

Each data layer is drawn complete before the next. `/req/casing/casing` draws the casings of all features "of a data layer" with the same `zOrder` beneath the main strokes of those features, and the Rendering Order in clause 7 loops over the data layers within each `zOrder`.

The draft renderer draws each reading:

- Each data layer complete before the next (draft renderer)
- Casings of all data layers first. The earlier reading, which the text no longer allows: the casings of the roads and the railway are drawn first, then the main strokes, so the railway's dark casing doesn't cut across the roads.

## Files

- `style.cscss`: the style in CartoSym-CSS
- `style.cs.json`: the same in CartoSym-JSON, converted from `style.cscss` with pycartosym 0.9.0
- `Roads.geojson`: the data layer `Roads` (3 features, EPSG:25833)
- `Rails.geojson`: the data layer `Rails` (1 feature, EPSG:25833)
- `view.json`: extent (EPSG:25833), size in pixels, scale denominator and map background
- `draft-render.png`: the draft renderer, at 2 × the size of `view.json`
- `draft-render-detail.png`: the same, the crossing and the T-junction enlarged 4 ×
- `draft-render-casings-of-all-data-layers-first.png`: the draft renderer, reading: Casings of all data layers first, at 2 × the size of `view.json`
- `draft-render-casings-of-all-data-layers-first-detail.png`: the same, the crossing and the T-junction enlarged 4 ×

Render each data layer with the style at the extent and size of `view.json`, on its background color.

## Other renderers

Pull requests to [henrik716/cartosym-draft-check](https://github.com/henrik716/cartosym-draft-check) are welcome:
`style.sld` (SLD/SE), `style.maplibre.json` or a note on why MapLibre can't express the case, and renders from
other software (e.g. `qgis-render.png`), with a line here on what it can't express.

- QGIS 4.2.3 (`qgis-render*.png`, set up and rendered by [`qgis/render_kits.py`](../../../qgis/render_kits.py)): `qgis-render.png` has a map layer per data layer, which is what QGIS draws without a merge, and is the reading the text now gives. `qgis-render-casings-of-all-data-layers-first.png` is the earlier reading: it puts both data layers in one map layer (a memory layer with a rule per data layer), so the casings at rendering pass 0 go beneath all main strokes.

## SLD/SE and MapLibre

Written by pycartosym (main, after 0.6.6) from the style, as `cartosym <style>.cscss --to-format sld|maplibre`. They show what the two formats do with the case; they are not renders.

- `style.cscss`, SLD/SE: not written, the writer refuses it: `Stroke.casing` has no SLD/SE mapping
- `style.cscss`, MapLibre: not written, the writer refuses it: `stroke.casing` has no MapLibre mapping
