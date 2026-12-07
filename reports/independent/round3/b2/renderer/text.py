"""Font lookup, metrics and rotated glyph drawing."""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = 'C:/Windows/Fonts'
FACES = {
    'arial': ('arial.ttf', 'arialbd.ttf', 'ariali.ttf', 'arialbi.ttf'),
    'times new roman': ('times.ttf', 'timesbd.ttf', 'timesi.ttf', 'timesbi.ttf'),
    'verdana': ('verdana.ttf', 'verdanab.ttf', 'verdanai.ttf', 'verdanaz.ttf'),
    'tahoma': ('tahoma.ttf', 'tahomabd.ttf', 'tahoma.ttf', 'tahomabd.ttf'),
    'calibri': ('calibri.ttf', 'calibrib.ttf', 'calibrii.ttf', 'calibriz.ttf'),
}
DEFAULT_FACE = 'arial'
TSS = 4  # supersampling for text

_cache = {}


def font_file(face, bold, italic):
    files = FACES.get((face or DEFAULT_FACE).lower(), FACES[DEFAULT_FACE])
    return os.path.join(FONT_DIR, files[(1 if bold else 0) + (2 if italic else 0)])


class Font:
    def __init__(self, face, size_px, bold, italic):
        self.path = font_file(face, bold, italic)
        self.size = size_px
        key = (self.path, round(size_px * TSS, 3))
        if key not in _cache:
            _cache[key] = ImageFont.truetype(self.path, size_px * TSS)
        self.pil = _cache[key]
        # ascent / descent from the hhea table, in pixels at this size
        from fontTools.ttLib import TTFont
        mkey = ('metrics', self.path)
        if mkey not in _cache:
            tt = TTFont(self.path, lazy=True)
            _cache[mkey] = (tt['head'].unitsPerEm, tt['hhea'].ascent, -tt['hhea'].descent)
        upm, asc, desc = _cache[mkey]
        self.ascent = asc / upm * size_px
        self.descent = desc / upm * size_px

    def advance(self, s):
        return self.pil.getlength(s) / TSS


def glyph_masks(font, ch, outline_px):
    """Return supersampled (fill, outline) masks and the origin (baseline-left) in mask pixels."""
    key = ('g', font.path, font.size, ch, outline_px)
    if key in _cache:
        return _cache[key]
    sw = int(round(outline_px * TSS))
    pad = sw + 4 * TSS
    l, t, r, b = font.pil.getbbox(ch, anchor='ls', stroke_width=sw)
    w = int(r - l + 2 * pad)
    h = int(b - t + 2 * pad)
    ox, oy = -l + pad, -t + pad
    fill = Image.new('L', (max(w, 1), max(h, 1)), 0)
    ImageDraw.Draw(fill).text((ox, oy), ch, font=font.pil, fill=255, anchor='ls')
    outl = None
    if sw > 0:
        outl = Image.new('L', (max(w, 1), max(h, 1)), 0)
        ImageDraw.Draw(outl).text((ox, oy), ch, font=font.pil, fill=255, anchor='ls',
                                  stroke_width=sw, stroke_fill=255)
    res = (fill, outl, (ox, oy))
    _cache[key] = res
    return res


def draw_glyph_mask(surface, mask, origin, pos, angle, rgb, alpha):
    """Draw a supersampled glyph mask so that its origin lands at map position pos (pixels),
    rotated by angle (radians, screen coordinates: positive = clockwise visually)."""
    if mask is None:
        return
    ox, oy = origin
    deg = -math.degrees(angle)  # PIL rotates counter-clockwise for positive angles
    # translate subpixel position into the supersampled grid
    px, py = pos[0] * TSS, pos[1] * TSS
    fx, fy = px - math.floor(px), py - math.floor(py)
    big_w, big_h = mask.size
    # paste into a larger square canvas centred on the origin, then rotate about it
    side = int(math.ceil(math.hypot(big_w, big_h))) * 2 + 8
    canvas = Image.new('L', (side, side), 0)
    cx, cy = side // 2, side // 2
    canvas.paste(mask, (int(cx - ox), int(cy - oy)))
    rot = canvas.rotate(deg, resample=Image.BICUBIC, center=(cx, cy),
                        translate=(fx, fy))
    # rot has origin at (cx + fx, cy + fy) in supersampled pixels; map it to floor(px), floor(py)
    gx0 = math.floor(px) - cx  # supersampled map coordinate of rot's (0, 0)
    gy0 = math.floor(py) - cy
    # align to multiples of TSS
    sx = gx0 % TSS
    sy = gy0 % TSS
    arr = np.asarray(rot, dtype=np.float32) / 255.0
    arr = np.pad(arr, ((sy, (-(arr.shape[0] + sy)) % TSS), (sx, (-(arr.shape[1] + sx)) % TSS)))
    H2, W2 = arr.shape[0] // TSS, arr.shape[1] // TSS
    cov = arr.reshape(H2, TSS, W2, TSS).mean(axis=(1, 3))
    mx0 = (gx0 - sx) // TSS
    my0 = (gy0 - sy) // TSS
    # clip to surface
    x0c, y0c = max(0, mx0), max(0, my0)
    x1c, y1c = min(surface.W, mx0 + W2), min(surface.H, my0 + H2)
    if x1c <= x0c or y1c <= y0c:
        return
    sub = cov[y0c - my0:y1c - my0, x0c - mx0:x1c - mx0]
    surface.paint(np.ascontiguousarray(sub), x0c, y0c, rgb, alpha)
