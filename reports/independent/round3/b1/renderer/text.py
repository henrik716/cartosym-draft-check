"""Text shaping and glyph masks with Pillow (system fonts of the machine)."""
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = "C:/Windows/Fonts"
SS = 4  # supersampling factor for glyph masks

_FONT_FILES = {
    "arial": {(False, False): "arial.ttf", (True, False): "arialbd.ttf",
              (False, True): "ariali.ttf", (True, True): "arialbi.ttf"},
}
_cache = {}


def font_file(face, bold, italic):
    f = (face or "arial").strip().lower()
    table = _FONT_FILES.get(f)
    if table:
        return os.path.join(FONT_DIR, table[(bool(bold), bool(italic))])
    cand = os.path.join(FONT_DIR, f.replace(" ", "") + ".ttf")
    if os.path.exists(cand):
        return cand
    return os.path.join(FONT_DIR, _FONT_FILES["arial"][(bool(bold), bool(italic))])


class Shaper:
    def __init__(self, face, bold, italic, size_px):
        key = (face, bool(bold), bool(italic), round(size_px * SS, 3))
        if key not in _cache:
            _cache[key] = ImageFont.truetype(font_file(face, bold, italic), size_px * SS)
        self.font = _cache[key]
        self.size = size_px
        asc, desc = self.font.getmetrics()
        self.asc_hi, self.desc_hi = asc, desc
        self.ascent = asc / SS
        self.descent = desc / SS

    def length(self, s):
        return self.font.getlength(s) / SS

    def glyph_positions(self, text):
        """(centre x of advance, advance) of each character, in px, with the
        pen starting at 0 (kerning of Pillow's basic layout included)."""
        out = []
        for i, ch in enumerate(text):
            x0 = self.length(text[:i])
            x1 = self.length(text[:i + 1])
            out.append((ch, (x0 + x1) / 2.0, x1 - x0))
        return out

    def piece_masks(self, piece, outline_px):
        """Hi-res masks (fill, outline) of a piece of text drawn from the
        baseline; anchor = (centre of its advance, baseline) in hi-res px."""
        O = max(outline_px, 0.0) * SS
        pad = int(math.ceil(O)) + 4
        adv = self.font.getlength(piece)
        w = int(math.ceil(adv)) + 2 * pad
        h = self.asc_hi + self.desc_hi + 2 * pad
        origin = (pad, pad + self.asc_hi)
        fill = Image.new("L", (w, h), 0)
        ImageDraw.Draw(fill).text(origin, piece, font=self.font, fill=255, anchor="ls")
        outline = None
        if O > 0:
            outline = Image.new("L", (w, h), 0)
            ImageDraw.Draw(outline).text(origin, piece, font=self.font, fill=255, anchor="ls",
                                          stroke_width=O, stroke_fill=255)
        anchor = (pad + adv / 2.0, pad + self.asc_hi)
        return fill, outline, anchor, adv / SS


def place_mask(mask, anchor, P, theta, W, H):
    """Map a hi-res mask so that its anchor lands on map point P (px), with
    its x axis turned by theta (radians, screen coordinates, y down)."""
    if mask is None:
        return None
    gw, gh = mask.size
    ax, ay = anchor
    R = math.hypot(gw, gh) / SS + 2
    ox0 = int(math.floor(P[0] - R))
    oy0 = int(math.floor(P[1] - R))
    n = int(math.ceil(2 * R)) + 1
    if ox0 >= W or oy0 >= H or ox0 + n <= 0 or oy0 + n <= 0:
        return None
    c, s = math.cos(theta), math.sin(theta)
    c0 = ax + SS * ((ox0 - P[0]) * c + (oy0 - P[1]) * s)
    f0 = ay + SS * (-(ox0 - P[0]) * s + (oy0 - P[1]) * c)
    img = mask.transform((n * SS, n * SS), Image.AFFINE, (c, s, c0, -s, c, f0),
                         resample=Image.BILINEAR)
    a = np.asarray(img, np.float64).reshape(n, SS, n, SS).mean(axis=(1, 3)) / 255.0
    return ox0, oy0, a
