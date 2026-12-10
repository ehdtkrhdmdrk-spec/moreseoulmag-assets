"""Make a 1080x1920 'contain' version of a non-vertical photo (e.g., operator screenshots):
blurred, darkened copy as background + the whole photo on top, so faces aren't cropped off.
usage: python3 tools/fit_vertical.py photos/a.png [photos/b.png ...]  -> photos/a-v.jpg"""
import sys, os
from PIL import Image, ImageFilter, ImageEnhance
W, H, TOP = 1080, 1920, 230
for p in sys.argv[1:]:
    im = Image.open(p).convert("RGB")
    s = max(W / im.width, H / im.height)
    bg = im.resize((int(im.width * s), int(im.height * s))).crop((0, 0, W, H))
    bg = ImageEnhance.Brightness(bg.resize((W // 8, H // 8)).filter(ImageFilter.GaussianBlur(6)).resize((W, H))).enhance(0.45)
    f = min(W / im.width, 1100 / im.height)
    fg = im.resize((int(im.width * f), int(im.height * f)), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, TOP))
    out = os.path.splitext(p)[0] + "-v.jpg"
    bg.save(out, quality=92)
    print(out)
