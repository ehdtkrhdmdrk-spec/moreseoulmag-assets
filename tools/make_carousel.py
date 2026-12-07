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
FACE = {"ja": 0, "ko": 1, "zh": 3, "en": 1}  # zh = Traditional (TC) for Taiwan/HK readers  # index inside Noto CJK .ttc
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
        units = re.findall(r"[A-Za-z0-9'\".,!?&%+-]+\s?|\s|.", para) if lang in ("ja", "zh") else para.split(" ")
        if lang in ("ja", "zh"):  # kinsoku: never start a line with closing punctuation
            merged = []
            for u in units:
                if merged and u[:1] in "，。、；：！？）」』%・ー…":
                    merged[-1] += u
                else:
                    merged.append(u)
            units = merged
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


def cover_fit(img, focus_y=None, zoom=1.0):
    img = img.convert("RGB")
    s = max(W / img.width, H / img.height) * zoom
    img = img.resize((int(img.width * s) + 1, int(img.height * s) + 1), Image.LANCZOS)
    l, t = (img.width - W) // 2, (img.height - H) // 3
    if focus_y is not None:  # put the point of interest ~22% from the top
        t = max(0, min(img.height - H, int(focus_y * img.height - 0.12 * H)))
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
    if s.get("translations"):  # tell readers EN/JP/CN summaries are at the end
        tf_ = font("bold", "ko", 24)
        label = "Translations at the end · 翻訳は最後に · 翻译在最后 →"
        x0 = M + cw + 32 + 14
        tw = d.textlength(label, font=tf_)
        d.rounded_rectangle((x0, y, x0 + tw + 32, y + 46), radius=23, fill=(20, 20, 20), outline="white", width=2)
        d.text((x0 + 16, y + 9), label, font=tf_, fill="white")
    y += 70

    for ln in head:
        d.text((M, y), ln, font=hf, fill="white"); y += line_h
    y += 36
    for ln in sub:
        d.text((M, y), ln, font=sf, fill=(225, 225, 225)); y += sub_h

    footer(d, s.get("credit", ""))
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




# ---------- v2: cover + detail slides (richer carousel) ----------

def detail_slide(bg, d_spec, lang, idx, total, category, credit):
    img = Image.blend(bg.copy(), Image.new("RGB", (W, H), (0, 0, 0)), 0.30)
    # solid-ish dark panel behind the text block for readability
    shade = Image.new("L", (W, H), 0); sd = ImageDraw.Draw(shade)
    top = int(H * 0.30)
    for y in range(top, H):
        t = min(1.0, (y - top) / (H * 0.22))
        sd.line((0, y, W, y), fill=int(238 * t))
    img = Image.composite(Image.new("RGB", (W, H), (8, 8, 10)), img, shade)
    d = ImageDraw.Draw(img)
    d.text((M, 54), "MORE SEOUL", font=font("black", "en", 34), fill="white")
    d.text((W - M, 60), f"{lang.upper()}  {idx}/{total}", font=font("bold", "en", 24), fill="white", anchor="ra")

    tf = font("black", lang, 72)
    bf = font("reg", lang, 40)
    kf = font("bold", lang, 38)
    # measure, then centre the block vertically between header and footer
    def layout(draw_it):
        y = 0
        if d_spec.get("stat"):  # one clear focal point: the key number
            sf_ = font("black", "en" if d_spec["stat"].isascii() else lang, 150)
            if draw_it:
                d.text((M, y0 + y), d_spec["stat"], font=sf_, fill=ACCENT)
                sw = d.textlength(d_spec["stat"], font=sf_)
                if d_spec.get("stat_label"):
                    d.text((M + sw + 24, y0 + y + 95), d_spec["stat_label"], font=font("bold", lang, 34), fill="white")
            y += 185
        elif d_spec.get("no"):
            if draw_it: d.text((M, y0 + y), d_spec["no"], font=font("black", "en", 130), fill=ACCENT)
            y += 170
        else:
            cf = font("black", "en", 28); cw = d.textlength(category, font=cf)
            if draw_it:
                d.rectangle((M, y0 + y, M + cw + 34, y0 + y + 50), fill=ACCENT)
                d.text((M + 17, y0 + y + 8), category, font=cf, fill="black")
            y += 86
        for ln in wrap(d, d_spec["title"], tf, W - 2 * M, lang):
            if draw_it: d.text((M, y0 + y), ln, font=tf, fill="white")
            y += int(tf.size * 1.25)
        y += 26
        if draw_it: d.line((M, y0 + y, M + 100, y0 + y), fill=ACCENT, width=6)
        y += 54
        for item in d_spec["body"]:
            label, text = (item[0], item[1]) if isinstance(item, list) else (None, item)
            if label:
                if draw_it: d.text((M, y0 + y), label, font=kf, fill=ACCENT)
                y += 58
            for ln in wrap(d, text, bf, W - 2 * M - 10, lang):
                if draw_it: d.text((M, y0 + y), ln, font=bf, fill=(235, 235, 235))
                y += 60
            y += 34
        if d_spec.get("tip"):  # "why it matters / tip" box adds substance
            tl = font("black", "en", 24); tb = font("bold", lang, 34)
            lines = wrap(d, d_spec["tip"], tb, W - 2 * M - 60, lang)
            bh = 64 + len(lines) * 50
            if draw_it:
                d.rounded_rectangle((M, y0 + y, W - M, y0 + y + bh), radius=18, fill=(34, 32, 20), outline=ACCENT, width=2)
                d.text((M + 28, y0 + y + 18), d_spec.get("tip_label", "WHY IT'S HOT"), font=tl, fill=ACCENT)
                for i, ln in enumerate(lines):
                    d.text((M + 28, y0 + y + 56 + i * 50), ln, font=tb, fill="white")
            y += bh + 20
        return y
    y0 = 0
    h = layout(False)
    y0 = max(150, H - 130 - h)  # anchor text block to the bottom, photo shows on top
    layout(True)

    footer(d, credit)
    return img


def footer(d, credit):
    """Quiet footer: tiny photo credit only. Full sources are collected on the last slide."""
    ff = font("reg", "ko", 17)
    if isinstance(credit, dict):  # last slide: all sources together
        lines = [w for ln in credit["lines"] for w in wrap(d, ln, ff, W - 2 * M - 230, "en")]
        y = H - 58 - 26 * (len(lines) - 1)
        for ln in lines:
            d.text((M, y), ln, font=ff, fill=(140, 140, 140)); y += 26
    elif credit:
        d.text((M, H - 58), credit, font=ff, fill=(125, 125, 125))
    d.text((W - M, H - 62), "@moreseoulmag", font=font("bold", "en", 22), fill="white", anchor="ra")


def build_v2(spec, out_dir, photo=None):
    os.makedirs(out_dir, exist_ok=True)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    def load(name, fallback, fy=None, zoom=1.0):
        if name:
            fp = name if os.path.isabs(name) else os.path.join(root, "photos", name)
            if os.path.exists(fp):
                return cover_fit(Image.open(fp), fy, zoom)
        return fallback
    bg = cover_fit(Image.open(photo)) if photo else load(spec["cover"]["ko"].get("photo"), mood_background(spec.get("seed", 7)), spec["cover"]["ko"].get("focus_y"), spec["cover"]["ko"].get("zoom", 1.0))
    cat, credit = spec["category"], spec.get("credit", "")
    plan = [("cover", "ko", dict(spec["cover"]["ko"], category=cat, credit=credit,
                                 translations=bool(spec.get("global"))))]
    plan += [("detail", "ko", x) for x in spec.get("details", [])]
    for lang in ("en", "ja", "zh"):
        if lang in spec.get("global", {}):
            plan.append(("detail", lang, spec["global"][lang]))
    total, paths = len(plan), []
    photo_credits = []
    for kind, lang, s in plan:
        pc = s.get("photo_credit") or (spec["cover"]["ko"].get("photo_credit") if kind == "cover" else None)
        if pc and pc not in photo_credits: photo_credits.append(pc)
    all_sources = {"lines": ([f"Source: {credit.replace('Source: ', '')}"] if credit else []) + ([f"Photo: {', '.join(photo_credits)}"] if photo_credits else [])}
    for i, (kind, lang, s) in enumerate(plan, 1):
        sbg = load(s.get("photo"), bg, s.get("focus_y"), s.get("zoom", 1.0)) if kind == "detail" else bg
        pc = s.get("photo_credit") or (spec["cover"]["ko"].get("photo_credit") if kind == "cover" or not s.get("photo") else None)
        cr = all_sources if i == total else (f"Photo: {pc}" if pc else "")
        if kind == "cover":
            s = dict(s, credit=cr)
        im = slide(bg, s, lang, i, total) if kind == "cover" else detail_slide(sbg, s, lang, i, total, cat, cr)
        p = os.path.join(out_dir, f"{spec['slug']}-{i:02d}-{lang}.jpg")
        im.save(p, "JPEG", quality=92); paths.append(p)
    return paths


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    photo = sys.argv[3] if len(sys.argv) > 3 else None
    fn = build_v2 if "cover" in spec else build
    print("\n".join(fn(spec, sys.argv[2], photo)))
