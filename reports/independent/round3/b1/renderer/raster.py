"""Low-level rasterisation: coverage masks for strokes, fills and dots, and
compositing onto RGBA float layers (premultiplied)."""
import math
import numpy as np
from PIL import Image, ImageDraw


class Layer:
    """A premultiplied RGBA float image."""

    def __init__(self, W, H, rgb=None, opaque=False):
        self.W, self.H = W, H
        self.rgb = np.zeros((H, W, 3), np.float64) if rgb is None else rgb
        self.a = np.ones((H, W), np.float64) if opaque else np.zeros((H, W), np.float64)

    def paint(self, x0, y0, cov, color, alpha=1.0):
        """Composite `color` with coverage `cov` (h, w) at (x0, y0), 'over'."""
        if cov is None:
            return
        h, w = cov.shape
        # clip to the layer
        cx0, cy0 = max(x0, 0), max(y0, 0)
        cx1, cy1 = min(x0 + w, self.W), min(y0 + h, self.H)
        if cx0 >= cx1 or cy0 >= cy1:
            return
        c = cov[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0] * alpha
        if not c.any():
            return
        rgb = self.rgb[cy0:cy1, cx0:cx1]
        a = self.a[cy0:cy1, cx0:cx1]
        col = np.asarray(color, np.float64)
        rgb *= (1.0 - c)[..., None]
        rgb += c[..., None] * col
        a *= (1.0 - c)
        a += c

    def composite(self, other, opacity=1.0):
        """Composite another premultiplied layer onto this one."""
        k = other.a * opacity
        self.rgb *= (1.0 - k)[..., None]
        self.rgb += other.rgb * opacity
        self.a *= (1.0 - k)
        self.a += k


def _dedupe(pts):
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append(p)
    return np.asarray(out, np.float64)


def polyline_coverage(pts, width, cap, W, H, closed=False):
    """Analytic anti-aliased coverage of a stroked polyline (pixel coords,
    pixel centres at +0.5). Round joins; caps butt/round/square at the ends
    of open lines. Returns (x0, y0, cov) or None."""
    if width is None or width <= 0 or len(pts) < 1:
        return None
    pts = _dedupe(np.asarray(pts, np.float64))
    if len(pts) < 2:
        return None
    ww = max(width, 1.0)
    fade = width / ww          # lines thinner than 1 px: 1 px at lower alpha
    r = ww / 2.0
    ext = r + 1.5
    if cap == "square" and not closed:
        pts = pts.copy()
        d0 = pts[0] - pts[1]
        pts[0] = pts[0] + d0 / np.hypot(*d0) * (width / 2.0)
        d1 = pts[-1] - pts[-2]
        pts[-1] = pts[-1] + d1 / np.hypot(*d1) * (width / 2.0)
    butt = (cap in ("butt", "square")) and not closed
    bx0 = max(int(math.floor(pts[:, 0].min() - ext)), 0)
    by0 = max(int(math.floor(pts[:, 1].min() - ext)), 0)
    bx1 = min(int(math.ceil(pts[:, 0].max() + ext)), W)
    by1 = min(int(math.ceil(pts[:, 1].max() + ext)), H)
    if bx0 >= bx1 or by0 >= by1:
        return None
    cov = np.zeros((by1 - by0, bx1 - bx0), np.float64)
    nseg = len(pts) - 1
    for i in range(nseg):
        a = pts[i]
        b = pts[i + 1]
        sx0 = max(bx0, int(math.floor(min(a[0], b[0]) - ext)))
        sy0 = max(by0, int(math.floor(min(a[1], b[1]) - ext)))
        sx1 = min(bx1, int(math.ceil(max(a[0], b[0]) + ext)))
        sy1 = min(by1, int(math.ceil(max(a[1], b[1]) + ext)))
        if sx0 >= sx1 or sy0 >= sy1:
            continue
        xs = np.arange(sx0, sx1) + 0.5
        ys = np.arange(sy0, sy1) + 0.5
        X, Y = np.meshgrid(xs, ys)
        d = b - a
        L2 = d[0] * d[0] + d[1] * d[1]
        L = math.sqrt(L2)
        t = ((X - a[0]) * d[0] + (Y - a[1]) * d[1]) / L2
        tc = np.clip(t, 0.0, 1.0)
        dist = np.hypot(X - (a[0] + tc * d[0]), Y - (a[1] + tc * d[1]))
        c = np.clip(r + 0.5 - dist, 0.0, 1.0)
        if butt:
            if i == 0:
                c *= np.clip(t * L + 0.5, 0.0, 1.0)
            if i == nseg - 1:
                c *= np.clip((1.0 - t) * L + 0.5, 0.0, 1.0)
        sub = cov[sy0 - by0:sy1 - by0, sx0 - bx0:sx1 - bx0]
        np.maximum(sub, c, out=sub)
    return bx0, by0, cov * fade


def union_coverage(parts, W, H):
    """Union (max) of several (x0, y0, cov) coverages."""
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    x0 = min(p[0] for p in parts)
    y0 = min(p[1] for p in parts)
    x1 = max(p[0] + p[2].shape[1] for p in parts)
    y1 = max(p[1] + p[2].shape[0] for p in parts)
    cov = np.zeros((y1 - y0, x1 - x0))
    for px, py, c in parts:
        sub = cov[py - y0:py - y0 + c.shape[0], px - x0:px - x0 + c.shape[1]]
        np.maximum(sub, c, out=sub)
    return x0, y0, cov


def dash_split(pts, pattern, offset):
    """Split a polyline into the sub-polylines of its dashes. The pattern
    starts again at the start of the line (offset into the pattern)."""
    pts = _dedupe(np.asarray(pts, np.float64))
    if len(pts) < 2:
        return []
    pattern = [max(p, 0.0) for p in pattern]
    if len(pattern) % 2 == 1:
        pattern = pattern + pattern   # SVG: odd lists are repeated
    period = sum(pattern)
    if period <= 0:
        return [pts]
    seg = np.hypot(*(pts[1:] - pts[:-1]).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = cum[-1]
    intervals = []
    s = -(offset % period)
    k = 0
    while s < total:
        ln = pattern[k % len(pattern)]
        if k % 2 == 0:
            a, b = max(s, 0.0), min(s + ln, total)
            if b > a:
                intervals.append((a, b))
        s += ln
        k += 1
    out = []
    for a, b in intervals:
        out.append(sub_polyline(pts, cum, a, b))
    return out


def point_at(pts, cum, s):
    i = int(np.searchsorted(cum, s, side="right")) - 1
    i = min(max(i, 0), len(pts) - 2)
    L = cum[i + 1] - cum[i]
    t = 0.0 if L == 0 else (s - cum[i]) / L
    return pts[i] + (pts[i + 1] - pts[i]) * t, i


def sub_polyline(pts, cum, a, b):
    pa, ia = point_at(pts, cum, a)
    pb, ib = point_at(pts, cum, b)
    mid = [pts[j] for j in range(ia + 1, ib + 1)]
    return np.asarray([pa] + mid + [pb], np.float64)


def polygon_coverage(rings, W, H, ss=4):
    """Anti-aliased coverage of a polygon (first ring exterior, others holes),
    by supersampling with Pillow."""
    ext = np.asarray(rings[0], np.float64)
    if len(ext) < 3:
        return None
    bx0 = max(int(math.floor(ext[:, 0].min())), 0)
    by0 = max(int(math.floor(ext[:, 1].min())), 0)
    bx1 = min(int(math.ceil(ext[:, 0].max())), W)
    by1 = min(int(math.ceil(ext[:, 1].max())), H)
    if bx0 >= bx1 or by0 >= by1:
        return None
    w, h = bx1 - bx0, by1 - by0
    img = Image.new("L", (w * ss, h * ss), 0)
    dr = ImageDraw.Draw(img)

    def conv(r):
        r = np.asarray(r, np.float64)
        return [((x - bx0) * ss - 0.5, (y - by0) * ss - 0.5) for x, y in r]

    dr.polygon(conv(ext), fill=255)
    for hole in rings[1:]:
        if len(hole) >= 3:
            dr.polygon(conv(hole), fill=0)
    a = np.asarray(img, np.float64).reshape(h, ss, w, ss).mean(axis=(1, 3)) / 255.0
    return bx0, by0, a


def disc_coverage(cx, cy, diameter, W, H):
    if diameter is None or diameter <= 0:
        return None
    dd = max(diameter, 1.0)
    fade = (diameter / dd) ** 2
    r = dd / 2.0
    x0 = max(int(math.floor(cx - r - 1)), 0)
    y0 = max(int(math.floor(cy - r - 1)), 0)
    x1 = min(int(math.ceil(cx + r + 1)), W)
    y1 = min(int(math.ceil(cy + r + 1)), H)
    if x0 >= x1 or y0 >= y1:
        return None
    X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    d = np.hypot(X - cx, Y - cy)
    return x0, y0, np.clip(r + 0.5 - d, 0.0, 1.0) * fade
