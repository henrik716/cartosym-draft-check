"""Debug helper: crop and enlarge a region of rendered images side by side."""
import sys
from PIL import Image

out = sys.argv[1]
x0, y0, x1, y1, k = (int(v) for v in sys.argv[2:7])
ims = [Image.open(p).crop((x0, y0, x1, y1)) for p in sys.argv[7:]]
w, h = (x1 - x0) * k, (y1 - y0) * k
canvas = Image.new("RGB", (w * len(ims) + 10 * (len(ims) - 1), h), "black")
for i, im in enumerate(ims):
    canvas.paste(im.resize((w, h), Image.NEAREST), (i * (w + 10), 0))
canvas.save(out)
