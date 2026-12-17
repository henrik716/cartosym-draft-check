# 01-nested-override: Nested rules without a selector override each other

Part of the rendering-pass cases of [opengeospatial/cartographic-symbology#212](https://github.com/opengeospatial/cartographic-symbology/issues/212). From maxcollombin/pycartosym [`examples/passes/01-nested-override`](https://github.com/maxcollombin/pycartosym/tree/main/examples/passes) (MIT License, © Maxime Collombin), with `marker: null;` added to each top-level rule so that no default Dot is drawn.

The same mechanisms on a real map: the Annex C use cases on visualization passes and on casings, `zOrder` and a
feature pass, roads and railways from Oslo S to Kværner, in [#233](https://github.com/opengeospatial/cartographic-symbology/pull/233).

## Style

```css
// Nested rules without a selector are the same as removing their curly
// brackets: the second overrides the first, only the white stroke remains.
[kind = 'road']
{
   marker: null;
   { stroke: { color: black; width: 5 px; }; }
   { stroke: { color: white; width: 3 px; }; }
}
```

## What should be drawn

Each road is drawn once, with the white 3 px stroke. The two nested rules have no selector, so they merge into their parent and the second `stroke` replaces the first ([#197](https://github.com/opengeospatial/cartographic-symbology/issues/197), [#200](https://github.com/opengeospatial/cartographic-symbology/issues/200)). No black shows.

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

- QGIS 4.2.3 (`qgis-render*.png`, set up and rendered by [`qgis/render_kits.py`](../../../qgis/render_kits.py)): QGIS has no cascade: the setup holds the merged result, the white 3 px line, so a converter has to merge the rules.

## SLD/SE and MapLibre

Written by pycartosym (main, after 0.6.6) from the style, as `cartosym <style>.cscss --to-format sld|maplibre`. They show what the two formats do with the case; they are not renders.

- `style.cscss`, SLD/SE: `style.sld`
- `style.cscss`, MapLibre: not written, the writer refuses it: a rule with no name or data layer has no MapLibre layer id
