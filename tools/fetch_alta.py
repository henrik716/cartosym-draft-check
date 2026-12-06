"""Compute the height above the river of Altaelva south of Alta and store it in the package, for example 14.

Usage: uv run --no-project --with tifffile --with numpy --with scipy --with pyogrio --with geopandas --with shapely \
    python tools/fetch_alta.py

A relative elevation model (REM): each cell is the height of the ground above the water surface of the river
nearby. Fetches Kartverket's national terrain model (NHM DTM, from airborne laser scanning, EPSG:25833) from the
Geonorge WCS at 2 m cells over an 8 x 8 km box of Altaelva's valley and averages it to 4 m. The water surface is
sampled where N50 Kartdata has the river: on a 20 m grid inside its river polygons (Elv) and every 10 m along
its river centre lines (ElvelinjeFiktiv, ElvMidtlinje), each sample the 20th percentile of the terrain within
8 m. A sample more than 2 m above the median of the samples within 300 m (a bank, a bridge) is dropped. The
samples are spread over the grid by inverse distance weighting (24 nearest, power 2), the result smoothed with a
Gaussian of 120 m (so the surface has no seams where the nearest samples change), and subtracted from the
terrain. The streams of N50 (ElvBekk) are left out: their water lies above the river's, and a field next to one
would come out below the water.

Writes src/cartosym_draft/data/alta/height-above-river-4m.i16.zz: the heights in decimetres over BOX (the
figure's view plus a margin), as little-endian int16, row 0 at the north edge, each row stored as its difference
from the row above, zlib-compressed.

The downloads are cached in work/alta/ and work/n50/ (git-ignored).

Elevation and map data © Kartverket, CC BY 4.0.
"""

from __future__ import annotations

import io
import sys
import urllib.request
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pyogrio
import shapely
import tifffile
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "work" / "alta"
N50_CACHE = ROOT / "work" / "n50"
OUT = ROOT / "src" / "cartosym_draft" / "data" / "alta" / "height-above-river-4m.i16.zz"

WCS = "https://wcs.geonorge.no/skwms1/wcs.hoyde-dtm-nhm-25833"
COVERAGE = "nhm_dtm_topo_25833"
N50 = "5601_Alta"
N50_URL = f"https://nedlasting.geonorge.no/geonorge/Basisdata/N50Kartdata/FGDB/Basisdata_{N50}_25833_N50Kartdata_FGDB.zip"
FETCH_BOX = (810000, 7769500, 818000, 7777500)  # where the water surface is computed, EPSG:25833
BOX = (812000, 7770200, 816400, 7776800)  # what is stored: 4.4 x 6.6 km; its south-west corner is the local origin
FETCH, CELL = 2, 4  # metres
TILE = 2000  # metres per WCS request edge
SMOOTH = 120  # metres, the standard deviation of the Gaussian over the water surface


def _fetch(x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
    w, h = (x1 - x0) // FETCH, (y1 - y0) // FETCH
    url = (f"{WCS}?service=WCS&version=1.0.0&request=GetCoverage&coverage={COVERAGE}&crs=EPSG:25833"
           f"&bbox={x0},{y0},{x1},{y1}&width={w}&height={h}&format=GeoTIFF")
    with urllib.request.urlopen(url, timeout=300) as r:
        if r.headers.get_content_type() != "image/tiff":
            raise RuntimeError(r.read(500).decode("utf-8", "replace"))
        a = tifffile.imread(io.BytesIO(r.read())).astype(np.float64)
    if a.shape != (h, w):
        raise RuntimeError(f"unexpected shape {a.shape}")
    return a


def terrain() -> np.ndarray:
    """The terrain of FETCH_BOX at 4 m cells (2 m averaged), row 0 at the north edge."""
    cache = CACHE / "dtm-4m.npy"
    if cache.exists():
        return np.load(cache)
    x0, y0, x1, y1 = FETCH_BOX
    rows = [np.hstack([_fetch(tx, ty - TILE, tx + TILE, ty) for tx in range(x0, x1, TILE)])
            for ty in range(y1, y0, -TILE)]
    fine = np.vstack(rows)
    if (fine < -1000).any():
        raise RuntimeError("the terrain has no-data cells")
    f = CELL // FETCH
    dtm = fine.reshape(fine.shape[0] // f, f, fine.shape[1] // f, f).mean(axis=(1, 3))
    CACHE.mkdir(parents=True, exist_ok=True)
    np.save(cache, dtm)
    return dtm


def _gdb() -> Path:
    folder = N50_CACHE / N50
    if not folder.exists():
        z = N50_CACHE / f"{N50}.zip"
        if not z.exists():
            N50_CACHE.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(N50_URL, z)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(folder)
    return next(folder.rglob("*.gdb"))


def water_samples(dtm: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Points on the river and the water surface there."""
    gdb = _gdb()
    polygons = pyogrio.read_dataframe(gdb, layer="N50_Arealdekke_omrade", bbox=FETCH_BOX)
    lines = pyogrio.read_dataframe(gdb, layer="N50_Arealdekke_senterlinje", bbox=FETCH_BOX)
    geoms = (list(polygons[polygons.objtype == "Elv"].geometry.values)
             + list(lines[lines.objtype.isin(["ElvelinjeFiktiv", "ElvMidtlinje"])].geometry.values))
    x0, y0, x1, y1 = FETCH_BOX
    pts: list[tuple[float, float]] = []
    for g in shapely.intersection(geoms, shapely.box(*FETCH_BOX)):
        if g.is_empty:
            continue
        if g.geom_type.endswith("Polygon"):
            gx0, gy0, gx1, gy1 = g.bounds
            xs, ys = np.meshgrid(np.arange(gx0, gx1, 20.0), np.arange(gy0, gy1, 20.0))
            inside = shapely.contains_xy(g, xs.ravel(), ys.ravel())
            pts += list(zip(xs.ravel()[inside], ys.ravel()[inside]))
        else:
            for part in getattr(g, "geoms", [g]):
                pts += [(p.x, p.y) for p in (part.interpolate(d) for d in np.arange(0, part.length, 10.0))]
    r = 8 // CELL
    keep, zs = [], []
    for px, py in pts:
        c, rr = int((px - x0) / CELL), int((y1 - py) / CELL)
        win = dtm[max(rr - r, 0):rr + r + 1, max(c - r, 0):c + r + 1]
        if win.size:
            keep.append((px, py))
            zs.append(float(np.percentile(win, 20)))
    p, z = np.array(keep), np.array(zs)
    near = cKDTree(p).query_ball_point(p, 300)
    ok = np.array([z[i] <= np.median(z[n]) + 2 for i, n in enumerate(near)])
    return p[ok], z[ok]


def main() -> int:
    dtm = terrain()
    pts, zs = water_samples(dtm)
    print(f"{len(zs)} water samples, {zs.min():.1f} to {zs.max():.1f} m")
    x0, y0, x1, y1 = FETCH_BOX
    rows, cols = dtm.shape
    gx, gy = np.meshgrid(x0 + (np.arange(cols) + 0.5) * CELL, y1 - (np.arange(rows) + 0.5) * CELL)
    d, idx = cKDTree(pts).query(np.column_stack([gx.ravel(), gy.ravel()]), k=24)
    w = 1 / np.maximum(d, 1.0) ** 2
    surface = ndimage.gaussian_filter(((w * zs[idx]).sum(1) / w.sum(1)).reshape(rows, cols), SMOOTH / CELL)
    height = dtm - surface
    bx0, by0, bx1, by1 = BOX
    c0, r0 = (bx0 - x0) // CELL, (y1 - by1) // CELL
    sub = height[r0:r0 + (by1 - by0) // CELL, c0:c0 + (bx1 - bx0) // CELL]
    dm = np.clip(np.round(sub * 10), -32768, 32767).astype("<i2")
    delta = np.diff(dm, axis=0, prepend=np.zeros((1, dm.shape[1]), dtype="<i2")).astype("<i2")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(zlib.compress(delta.tobytes(), 9))
    print(f"{OUT}: {dm.shape[1]} x {dm.shape[0]} cells, {dm.min() / 10:.1f} to {dm.max() / 10:.1f} m, "
          f"{OUT.stat().st_size // 1024} KiB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
