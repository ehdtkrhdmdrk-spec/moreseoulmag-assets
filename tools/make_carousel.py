"""MORE SEOUL — Instagram magazine carousel generator.

Style reference: Korean Instagram magazines (eyesmag, dailyfashion_news, fastpaper):
full-bleed photo, dark bottom gradient, bold white headline, small masthead.
One slide per language (ko, en, ja, zh), 1080x1350 (4:5).

Usage: python3 make_carousel.py spec.json out_dir [photo.jpg]
"""
import json, os, random, re, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, M = 1080, 1350, 72
FONT_DIR = "/usr/share/fonts/opentype/noto"
FACE = {"ja": 0, "ko": 1, "zh": 2, "en": 1}  # index inside Noto CJK .ttc
ACCENT = (255, 214, 0)


def font(weight, lang, size):
    name = {"black": "NotoSansCJK-Black.ttc", "bold": "NotoSansCJK-Bold.ttc",
            "reg": "NotoSansCJK-Regular.ttc"}[weight]
    path = os.path.join(FONT_DIR, name)
    if not os.path.exists(path):
        path = os.path.join(FONT_DIR, "NotoSansCJK-Black.ttc" if weight != "reg" else "NotoSansCJK-Regular.ttc")
    return ImageFont.truetype(path, size, index=FACE[lang])


def wrap(draw, text, fnt, width, lang):
    out = []
    for para in text.split("\n"):
        # CJK without spaces (ja/zh) wraps per character; ko/en per word
        units = re.findall(r"[A-Za-z0-9'\".,!?&-]+\s?|\s|.", para) if lang in ("ja", "zh") else para.split(" ")
        sep = "" if lang in ("ja", "zh") else " "
        cur = ""
        for u in units:
            trial = (cur + sep + u) if cur else u.lstrip()
            if cur and draw.textlength(trial, font=fnt) > width:
                out.append(cur); cur = u
            else:
                cur = trial
        out.append(cur)
    return out


def mood_background(seed=7):
    """Fallback art when no photo is supplied: warm winter bokeh."""
    rnd = random.Random(seed)
    base = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(base)
    for y in range(H):
        t = y / H
        d.line((0, y, W, y), fill=(int(40 + 60 * t), int(12 + 8 * t), int(28 + 10 * t)))
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    for _ in range(110):
        r = rnd.randint(10, 55)
        x, y = rnd.randint(-50, W + 50), rnd.randint(-50, int(H * 0.75))
        c = rnd.choice([(255, 190, 90), (255, 120, 80), (255, 235, 180), (220, 40, 60)])
        g.ellipse((x - r, y - r, x + r, y + r), fill=c)
    glow = glow.filter(ImageFilter.GaussianBlur(22))
    return Image.blend(base, glow, 0.55)


def cover_fit(img):
    img = img.convert("RGB")
    s = max(W / img.width, H / img.height)
    img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 3
    return img.crop((l, t, l + W, t + H))


def gradient_overlay(img, start=0.42):
    shade = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(shade)
    for y in range(int(H * start), H):
        a = int(235 * ((y - H * start) / (H * (1 - start))) ** 1.3)
        d.line((0, y, W, y), fill=a)
    top = Image.new("L", (W, H), 0)
    dt = ImageDraw.Draw(top)
    for y in range(220):
        dt.line((0, y, W, y), fill=int(120 * (1 - y / 220)))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    img = Image.composite(black, img, shade)
    return Image.composite(black, img, top)


def slide(bg, s, lang, idx, total):
    img = gradient_overlay(bg.copy())
    d = ImageDraw.Draw(img)

    # masthead + language/page tag
    d.text((M, 54), "MORE SEOUL", font=font("black", "en", 34), fill="white")
    tag = f"{lang.upper()}  {idx}/{total}"
    d.text((W - M, 60), tag, font=font("bold", "en", 24), fill=(255, 255, 255), anchor="ra")

    # headline block anchored to bottom
    hf = font("black", lang, 84 if lang != "en" else 78)
    sf = font("reg", lang, 34)
    head = wrap(d, s["headline"], hf, W - 2 * M, lang)
    sub = wrap(d, s["summary"], sf, W - 2 * M, lang)
    line_h, sub_h = int(hf.size * 1.22), int(sf.size * 1.5)
    y = H - 150 - len(sub) * sub_h - 36 - len(head) * line_h - 70

    # category pill
    cf = font("black", "en", 26)
    cat = s["category"]
    cw = d.textlength(cat, font=cf)
    d.rectangle((M, y, M + cw + 32, y + 46), fill=ACCENT)
    d.text((M + 16, y + 7), cat, font=cf, fill="black")
    y += 70

    for ln in head:
        d.text((M, y), ln, font=hf, fill="white"); y += line_h
    y += 36
    for ln in sub:
        d.text((M, y), ln, font=sf, fill=(225, 225, 225)); y += sub_h

    # footer
    ff = font("reg", "en", 22)
    d.text((M, H - 70), s.get("credit", ""), font=ff, fill=(170, 170, 170))
    d.text((W - M, H - 70), "@moreseoulmag", font=font("bold", "en", 22), fill="white", anchor="ra")
    return img


def build(spec, out_dir, photo=None):
    os.makedirs(out_dir, exist_ok=True)
    bg = cover_fit(Image.open(photo)) if photo else mood_background()
    langs = [l for l in ("ko", "en", "ja", "zh") if l in spec["slides"]]
    paths = []
    for i, lang in enumerate(langs, 1):
        s = dict(spec["slides"][lang], category=spec["category"], credit=spec.get("credit", ""))
        p = os.path.join(out_dir, f"{spec['slug']}-{i}-{lang}.jpg")
        slide(bg, s, lang, i, len(langs)).save(p, "JPEG", quality=92)
        paths.append(p)
    return paths


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    print("\n".join(build(spec, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)))
