"""가로 사진 → 9:16 세로 캔버스(블러 배경 + 원본 중앙 배치). 릴스에서 얼굴이 잘리는 것을 막는다.
usage: python3 tools/make_portrait.py photos/a.jpg [photos/b.jpg ...]  → photos/a-v.jpg
"""
import sys, os
from PIL import Image, ImageFilter, ImageEnhance
W, H = 1080, 1920
for p in sys.argv[1:]:
    im = Image.open(p).convert("RGB")
    k = max(W / im.width, H / im.height)
    bg = im.resize((int(im.width * k) + 1, int(im.height * k) + 1), Image.LANCZOS)
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(40))).enhance(0.55)
    fw = 1040
    fh = int(im.height * fw / im.width)
    fg = im.resize((fw, fh), Image.LANCZOS)
    bg.paste(fg, ((W - fw) // 2, 520 - fh // 2 + 120))
    out = os.path.splitext(p)[0] + "-v.jpg"
    bg.save(out, quality=95); print(out)
