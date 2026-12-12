"""The Natural Earth entry of the Annex C gallery (spec 1-core/examples/gallery/natural-earth.*, #311).

Usage (from this repository, with its venv):

    uv run --with pyshp --with shapely --with pyproj --with numpy python tools/natural_earth.py fetch prep
    GNOSIS_AUTH=user:password uv run --with pyproj --with numpy --with tifffile --with imagecodecs \
        python tools/natural_earth.py relief
    uv run python tools/natural_earth.py render <spec repo>

Steps, each cached in work/natural-earth/ (git-ignored):

- fetch: the 20 Natural Earth 1:10m zips the style reads (LAYERS), from naciscdn.org, into dl/.
- prep: each shapefile clipped to the view, densified (0.5 degrees), projected, simplified (0.4 px) and written
  as geo/<view>/<layer>.geojson. Field names are copied in lower case (the style reads `name` and `scalerank`;
  Natural Earth 5.1.1 has NAME and SCALERANK in some layers). Only the fields in KEEP are kept; the names in RENAME
  are changed (Kjølen to Scandinavian Mountains).
- relief: <view>-dem.json, the elevation on the view's grid (None at sea and outside the projection). It is read
  from Jérôme St-Louis's SRTM_ViewFinderPanorama collection on maps.gnosis.earth (OGC API - Coverages, field
  `Elevation`), which needs a login (HTTP Basic, from GNOSIS_AUTH, never written anywhere) and isn't open to the
  public. The source data is the Viewfinder Panoramas digital elevation model (SRTM/USGS, Jonathan de Ferranti),
  https://viewfinderpanoramas.org/: to start from there instead, put a lon/lat GeoTIFF over RELIEF_REQUEST's box,
  at its size, in vfp/vfp-<view>-<cols>x<rows>.tif (no data at or below -32767), and this step reads it from there.
- render: the style 1-core/examples/gallery/natural-earth.cscss of <spec repo> converted to CartoSym-JSON
  (pycartosym, as doc_examples does, and checked against the spec's schema), written next to it as .cs.json, and
  rendered in both views to 1-core/figures/examples/gallery/natural-earth{,-europe}.jpg. Polygons are labelled at
  their largest part in view and at parts of a similar area (Options.label_parts "largest", as Jérôme asked on
  #311). The relief becomes the coverage layer SRTM_ViewFinderPanorama, named after Jérôme's collection.

The style is libCartoSym's tests/cscss/NaturalEarth.cscss with the changes listed on #311.
"""

from __future__ import annotations

import base64
import io
import json
import math
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work" / "natural-earth"
NE_URL = "https://naciscdn.org/naturalearth/10m/{}.zip"
LAYERS = [f"cultural/ne_10m_{n}" for n in ("admin_0_countries", "admin_1_states_provinces", "populated_places",
                                            "urban_areas")] + \
         [f"physical/ne_10m_{n}" for n in ("bathymetry_all", "geographic_lines", "geography_regions_polys",
                                            "glaciated_areas", "graticules_10", "graticules_30", "lakes",
                                            "lakes_europe", "lakes_north_america", "lakes_pluvial", "ocean", "playas",
                                            "reefs", "rivers_europe", "rivers_lake_centerlines", "wgs84_bounding_box")]
KEEP = {"name", "scalerank"}
# Names changed, by layer. Natural Earth's NAME for the Scandinavian range is KJØLEN MOUNTAINS, a name Norwegians
# use only for its northern part; its own NAME_EN, Scandinavian Mountains, is used instead (Henrik, 2026-12-12).
RENAME = {"ne_10m_geography_regions_polys": {"KJØLEN MOUNTAINS": "SCANDINAVIAN MOUNTAINS"}}
# view: (crs, lon/lat box to keep, projected view box (x0, y0, x1, y1), width px, figure width px, figure name)
VIEWS = {
    "world": ("+proj=wag6 +datum=WGS84", (-180, -90, 180, 90), (-20037508, -10018754, 20037508, 10018754), 2000,
              1800, "natural-earth"),
    "europe": ("EPSG:3035", (-30, 25, 60, 75), (2550000, 1450000, 6350000, 4500000), 1400,
               1800, "natural-earth-europe"),
}
RELIEF_URL = "https://maps.gnosis.earth/ogcapi/collections/SRTM_ViewFinderPanorama"
# view: lon/lat box to request, request size in cells (lon, lat); about as fine as the view's cells, or finer
RELIEF_REQUEST = {"world": ((-180, -90, 180, 84), (4000, 1934)), "europe": ((-30, 25, 60, 75), (3600, 2000))}
NODATA = -32767
UA = {"User-Agent": "map-render-script"}


def _size(view: str) -> tuple[int, int]:
    _, _, (x0, y0, x1, y1), w, _, _ = VIEWS[view]
    return w, round(w * (y1 - y0) / (x1 - x0))


def fetch() -> None:
    dl = WORK / "dl"
    dl.mkdir(parents=True, exist_ok=True)
    for layer in LAYERS:
        f = dl / (layer.split("/")[1] + ".zip")
        if not f.exists():
            req = urllib.request.Request(NE_URL.format(layer), headers=UA)
            f.write_bytes(urllib.request.urlopen(req, timeout=300).read())
        print("fetch", f.name)


def prep() -> None:
    import numpy as np
    import shapefile
    from pyproj import Transformer
    from shapely import make_valid, segmentize, transform as stransform
    from shapely.geometry import box, mapping, shape

    dl, shp_dir = WORK / "dl", WORK / "dl" / "x"
    for z in sorted(dl.glob("*.zip")):
        d = shp_dir / z.stem
        if not d.exists():
            zipfile.ZipFile(z).extractall(d)
    shps = sorted(shp_dir.rglob("*.shp"))
    for view, (crs, ll, vb, w, _, _) in VIEWS.items():
        tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)

        def proj(coords):
            x, y = tr.transform(coords[:, 0], coords[:, 1])
            return np.column_stack([x, y])

        llbox, vbox = box(*ll), box(*vb)
        tol = 0.4 * (vb[2] - vb[0]) / w
        vdir = WORK / "geo" / view
        vdir.mkdir(parents=True, exist_ok=True)
        for shp in shps:
            r = shapefile.Reader(str(shp), encoding="utf-8")
            fields = [f[0] for f in r.fields[1:]]
            feats = []
            for sr in r.iterShapeRecords():
                if sr.shape.shapeType == 0 or not sr.shape.points:
                    continue
                g = shape(sr.shape.__geo_interface__)
                if not g.is_valid:
                    g = make_valid(g)
                if not g.intersects(llbox):
                    continue
                if g.geom_type != "Point":
                    g = segmentize(g.intersection(llbox), 0.5)
                g = stransform(g, proj)
                if g.geom_type != "Point":
                    if not g.is_valid:
                        g = make_valid(g)
                    g = g.intersection(vbox).simplify(tol, preserve_topology=True)
                elif not g.intersects(vbox):
                    continue
                if g.is_empty:
                    continue
                props = {k.lower(): v for k, v in zip(fields, sr.record) if k.lower() in KEEP}
                if props.get("name") in RENAME.get(shp.stem, {}):
                    props["name"] = RENAME[shp.stem][props["name"]]
                feats.append({"type": "Feature", "properties": props, "geometry": json.loads(json.dumps(mapping(g)))})
            (vdir / f"{shp.stem}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}),
                                                      encoding="utf-8")
        print("prep", view, len(shps), "layers")


def _relief_grid(view: str):
    """The elevation over RELIEF_REQUEST[view], row 0 north; NaN where there is no data."""
    import numpy as np
    import tifffile

    (lon0, lat0, lon1, lat1), size = RELIEF_REQUEST[view]
    f = WORK / "vfp" / f"vfp-{view}-{size[0]}x{size[1]}.tif"
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        url = (f"{RELIEF_URL}/coverage?subset=Lat({lat0}:{lat1}),Lon({lon0}:{lon1})"
               f"&scale-size=Lon({size[0]}),Lat({size[1]})&f=tif")
        auth = base64.b64encode(os.environ["GNOSIS_AUTH"].encode()).decode()
        req = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}", **UA})
        f.write_bytes(urllib.request.urlopen(req, timeout=600).read())
    a = tifffile.imread(f).astype(np.float64)
    if a.shape != (size[1], size[0]):
        raise ValueError(f"{f.name}: {a.shape}, expected {(size[1], size[0])}")
    a[a <= NODATA] = np.nan
    return a


def relief() -> None:
    import numpy as np
    from pyproj import Transformer

    for view, (crs, _, (x0, y0, x1, y1), _, _, _) in VIEWS.items():
        cols, rows = _size(view)
        cx = x0 + (np.arange(cols) + 0.5) * (x1 - x0) / cols
        cy = y1 - (np.arange(rows) + 0.5) * (y1 - y0) / rows
        X, Y = np.meshgrid(cx, cy)
        lon, lat = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform(X, Y)
        (lon0, lat0, lon1, lat1), size = RELIEF_REQUEST[view]
        ok = np.isfinite(lon) & np.isfinite(lat) & (lon >= lon0) & (lon <= lon1) & (lat >= lat0) & (lat <= lat1)
        # Outside the projection's domain (the corners beyond Wagner VI's oval) the inverse still returns numbers:
        # keep only the cells that project back onto themselves.
        fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        bx, by = fwd.transform(lon, lat)
        ok &= np.isfinite(bx) & (np.hypot(bx - X, by - Y) < 1000)
        if view == "world":  # parallels are straight in Wagner VI: inside iff |x| <= x of the 180° meridian
            edge, _ = fwd.transform(np.full(lat.shape, 180.0), lat)
            ok &= np.abs(X) <= np.abs(edge)
        grid = _relief_grid(view)
        c = np.clip(((lon - lon0) / (lon1 - lon0) * size[0]).astype(int), 0, size[0] - 1)
        r = np.clip(((lat1 - lat) / (lat1 - lat0) * size[1]).astype(int), 0, size[1] - 1)
        elev = np.full(X.shape, np.nan)
        elev[ok] = grid[r[ok], c[ok]]
        print("relief", view, f"{cols}x{rows}", f"land cells {int(np.isfinite(elev).sum())}",
              f"max {np.nanmax(elev):.0f} m")
        data = [[None if not math.isfinite(v) else round(float(v)) for v in row] for row in elev]
        (WORK / f"{view}-dem.json").write_text(json.dumps({"bbox": [x0, y0, x1, y1], "cols": cols, "rows": rows,
                                                           "Elevation": data}), encoding="utf-8")


def render(spec: Path) -> None:
    import resvg_py
    from PIL import Image

    sys.path.insert(0, str(ROOT / "src"))
    from cartosym_draft import doc_examples, render as R
    from cartosym_draft.coverage import Grid
    from cartosym_draft.options import Options

    core = spec / "1-core"
    css_path = core / "examples" / "gallery" / "natural-earth.cscss"
    schema = json.loads((core / "schemas" / "CartoSym-JSON.schema.json").read_text(encoding="utf-8"))
    doc_examples.uses_feature_type(schema)  # the featureType rename (#296), if the spec has it
    style, fixups = doc_examples.to_json(css_path.read_text(encoding="utf-8"))
    errors = doc_examples._schema_errors(style, schema)
    print("render: fix-ups", fixups or "none", "| schema errors", errors or "none")
    if errors:
        raise SystemExit(1)
    css_path.with_suffix("").with_suffix(".cs.json").write_text(
        json.dumps(style, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    figures = core / "figures" / "examples" / "gallery"
    for view, (_, _, bb, _, fig_w, name) in VIEWS.items():
        w, h = _size(view)
        layers = [R.Layer(f.stem, json.loads(f.read_text(encoding="utf-8"))["features"])
                  for f in sorted((WORK / "geo" / view).glob("*.geojson"))]
        dem = WORK / f"{view}-dem.json"
        if dem.exists():
            g = json.loads(dem.read_text(encoding="utf-8"))
            layers.insert(0, R.Layer("SRTM_ViewFinderPanorama", type="coverage",
                                     grid=Grid(tuple(g["bbox"]), g["cols"], g["rows"], {"Elevation": g["Elevation"]})))
        v = R.View(bb, w, h, background="#ffffff")
        svg = R.render(style, layers, v, Options(label_parts="largest"))
        png = bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=2))
        im = Image.open(io.BytesIO(png)).convert("RGB")
        im = im.resize((fig_w, round(fig_w * im.height / im.width)), Image.LANCZOS)
        im.save(figures / f"{name}.jpg", "JPEG", quality=85, optimize=True)
        print("render", view, f"{w}x{h}", f"1:{v.scale_denominator:,.0f}", "->", f"{name}.jpg", im.size)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    for step in args:
        if step == "fetch":
            fetch()
        elif step == "prep":
            prep()
        elif step == "relief":
            relief()
        elif step == "render":
            render(Path(args[args.index("render") + 1]))
            break
        else:
            raise SystemExit(f"unknown step {step!r}")
