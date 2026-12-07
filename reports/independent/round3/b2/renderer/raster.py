"""Anti-aliased polygon coverage rasterizer and compositing surfaces (numpy only).

Coverage is exact horizontally and sampled with SS sub-rows vertically, even-odd rule.
"""
import math
import numpy as np

SS = 16  # vertical sub-rows per pixel


def _rings(geom):
    """Yield coordinate arrays of all rings of a (Multi)Polygon / GeometryCollection."""
    gt = geom.geom_type
    if gt == 'Polygon':
        if geom.is_empty:
            return
        yield np.asarray(geom.exterior.coords, dtype=np.float64)
        for r in geom.interiors:
            yield np.asarray(r.coords, dtype=np.float64)
    elif gt in ('MultiPolygon', 'GeometryCollection'):
        for g in geom.geoms:
            yield from _rings(g)


def rasterize(geom, W, H):
    """Return (cov, x0, y0) with cov an (h, w) float32 array of coverage 0..1, or None."""
    if geom is None or geom.is_empty:
        return None
    minx, miny, maxx, maxy = geom.bounds
    x0 = max(0, int(math.floor(minx)))
    y0 = max(0, int(math.floor(miny)))
    x1 = min(W, int(math.ceil(maxx)))
    y1 = min(H, int(math.ceil(maxy)))
    if x1 <= x0 or y1 <= y0:
        return None
    w, h = x1 - x0, y1 - y0
    segs = []
    for ring in _rings(geom):
        if len(ring) < 3:
            continue
        a = ring[:-1]
        b = ring[1:]
        segs.append(np.hstack([a, b]))
    if not segs:
        return None
    s = np.vstack(segs)
    xa, ya, xb, yb = s[:, 0], s[:, 1], s[:, 2], s[:, 3]
    keep = ya != yb
    xa, ya, xb, yb = xa[keep], ya[keep], xb[keep], yb[keep]
    # local sub-row coordinates
    ylo = np.minimum(ya, yb) - y0
    yhi = np.maximum(ya, yb) - y0
    kmin = np.ceil(ylo * SS - 0.5).astype(np.int64)
    kmax = np.ceil(yhi * SS - 0.5).astype(np.int64) - 1
    kmin = np.maximum(kmin, 0)
    kmax = np.minimum(kmax, h * SS - 1)
    cnt = kmax - kmin + 1
    ok = cnt > 0
    if not ok.any():
        return None
    xa, ya, xb, yb, kmin, cnt = xa[ok], ya[ok], xb[ok], yb[ok], kmin[ok], cnt[ok]
    idx = np.repeat(np.arange(len(cnt)), cnt)
    offs = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
    k = kmin[idx] + offs
    yc = (k + 0.5) / SS + y0
    t = (yc - ya[idx]) / (yb[idx] - ya[idx])
    x = xa[idx] + t * (xb[idx] - xa[idx]) - x0
    order = np.lexsort((x, k))
    k = k[order]
    x = x[order]
    if len(k) % 2:
        # should not happen for closed rings; drop the last crossing defensively
        k = k[:-1]
        x = x[:-1]
    rows = k[0::2]
    u = np.clip(x[0::2], 0, w)
    v = np.clip(x[1::2], 0, w)
    good = v > u
    rows, u, v = rows[good], u[good], v[good]
    r = rows // SS
    W2 = w + 2
    ia = np.floor(u).astype(np.int64)
    ib = np.floor(v).astype(np.int64)
    fa = u - ia
    fb = v - ib
    same = ia == ib
    n = h * W2
    acc = np.bincount(r[same] * W2 + ia[same], weights=(v - u)[same], minlength=n).astype(np.float64)
    d = ~same
    acc += np.bincount(r[d] * W2 + ia[d], weights=(1 - fa)[d], minlength=n)
    acc += np.bincount(r[d] * W2 + ib[d], weights=fb[d], minlength=n)
    dif = np.bincount(r[d] * W2 + ia[d] + 1, weights=np.ones(d.sum()), minlength=n).astype(np.float64)
    dif -= np.bincount(r[d] * W2 + ib[d], weights=np.ones(d.sum()), minlength=n)
    acc = acc.reshape(h, W2)
    dif = dif.reshape(h, W2)
    cov = (acc + np.cumsum(dif, axis=1))[:, :w] / SS
    return np.clip(cov, 0, 1).astype(np.float32), x0, y0


class Surface:
    """Premultiplied RGBA float surface."""

    def __init__(self, W, H, background=None):
        self.W, self.H = W, H
        self.a = np.zeros((H, W, 4), dtype=np.float32)
        if background is not None:
            self.a[..., :3] = background
            self.a[..., 3] = 1.0

    def paint(self, cov, x0, y0, rgb, alpha=1.0):
        """Paint colour rgb (0..1) with coverage cov (h, w) at (x0, y0) and opacity alpha."""
        if cov is None:
            return
        h, w = cov.shape
        a = (cov * alpha)[..., None]
        src = np.empty((h, w, 4), dtype=np.float32)
        src[..., 0] = rgb[0]
        src[..., 1] = rgb[1]
        src[..., 2] = rgb[2]
        src[..., 3] = 1.0
        win = self.a[y0:y0 + h, x0:x0 + w]
        win[...] = src * a + win * (1 - a)

    def paint_rgba(self, rgba, x0, y0, opacity=1.0):
        """Composite a premultiplied RGBA patch."""
        h, w = rgba.shape[:2]
        # clip to surface
        sx0, sy0 = max(0, -x0), max(0, -y0)
        ex, ey = min(w, self.W - x0), min(h, self.H - y0)
        if ex <= sx0 or ey <= sy0:
            return
        patch = rgba[sy0:ey, sx0:ex] * opacity
        win = self.a[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex]
        win[...] = patch + win * (1 - patch[..., 3:4])

    def composite_onto(self, other, opacity=1.0):
        p = self.a * opacity
        other.a[...] = p + other.a * (1 - p[..., 3:4])

    def to_image(self):
        from PIL import Image
        rgb = np.clip(self.a[..., :3], 0, 1)
        return Image.fromarray((rgb * 255 + 0.5).astype(np.uint8), 'RGB')
