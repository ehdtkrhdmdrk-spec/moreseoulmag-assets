import sys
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
    text = text.replace(" | ", "\n").replace("|", "\n")  # '|' = forced break, same as reels
    for para in text.split("\n"):
        start = len(out)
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
        # no orphans (운영자 12/11): a last line of 1 short word pulls the previous line's last word down
        if lang not in ("ja", "zh") and len(out) - start >= 2 and len(out[-1]) <= 3 and " " in out[-2]:
            head, tail = out[-2].rsplit(" ", 1)
            if draw.textlength(tail + " " + out[-1], font=fnt) <= width:
                out[-2], out[-1] = head, tail + " " + out[-1]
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
    if lang == "ko":  # brand promise on every cover: follow us = overseas reactions to every topic
        d.text((M, 100), "K이슈의 해외 반응까지, 팔로우하면 매일", font=font("bold", "ko", 24), fill=ACCENT)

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
    if s.get("reaction"):  # teaser pill above the category row
        rf = font("black", "ko", 30)
        rl = s.get("reaction_label", "해외 반응은 마지막 장에 →")
        rw = d.textlength(rl, font=rf)
        d.rounded_rectangle((M, y - 66, M + rw + 40, y - 12), radius=27, fill=(20, 20, 20), outline=ACCENT, width=3)
        d.text((M + 20, y - 59), rl, font=rf, fill=ACCENT)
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

    scale = d_spec.get("_scale", 1.0)
    tf = font("black", lang, int(72 * scale))
    bf = font("reg", lang, int(40 * scale))
    kf = font("bold", lang, int(38 * scale))
    # measure, then centre the block vertically between header and footer
    def layout(draw_it):
        y = 0
        if d_spec.get("no"):
            # number label scales with the slide; Korean labels ("해외 반응") are taller, so give them room
            nf_ = font("black", "en", int((130 if d_spec["no"].isascii() else 96) * scale))
            if draw_it: d.text((M, y0 + y), d_spec["no"], font=nf_, fill=ACCENT)
            y += int(nf_.size * (1.3 if d_spec["no"].isascii() else 1.45))
        else:
            cf = font("black", "en", 28); cw = d.textlength(category, font=cf)
            if draw_it:
                d.rectangle((M, y0 + y, M + cw + 34, y0 + y + 50), fill=ACCENT)
                d.text((M + 17, y0 + y + 8), category, font=cf, fill="black")
            y += int(86 * scale)
        for ln in wrap(d, d_spec["title"], tf, W - 2 * M, lang):
            if draw_it: d.text((M, y0 + y), ln, font=tf, fill="white")
            y += int(tf.size * 1.25)
        y += int(26 * scale)
        if draw_it: d.line((M, y0 + y, M + 100, y0 + y), fill=ACCENT, width=6)
        y += int(54 * scale)
        for item in d_spec["body"]:
            if isinstance(item, dict) and "quote" in item:  # translated overseas comment card
                qf = font("bold", lang, int(36 * scale)); mf = font("reg", lang, int(24 * scale))
                bf_ = font("black", "en", int(24 * scale))
                ql = wrap(d, item["quote"], qf, W - 2 * M - 70, lang)
                bh = int((70 + len(ql) * 52) * scale) + 10
                if draw_it:
                    d.rounded_rectangle((M, y0 + y, W - M, y0 + y + bh), radius=16, fill=(30, 30, 34))
                    d.rectangle((M, y0 + y + 10, M + 6, y0 + y + bh - 10), fill=ACCENT)
                    cc = item.get("cc", "")
                    x = M + 28
                    if cc:
                        cw_ = d.textlength(cc, font=bf_)
                        d.rectangle((x, y0 + y + 16, x + cw_ + 16, y0 + y + 16 + int(34 * scale)), fill=ACCENT)
                        d.text((x + 8, y0 + y + 20), cc, font=bf_, fill="black"); x += cw_ + 30
                    d.text((x, y0 + y + 20), item.get("who", ""), font=mf, fill=(170, 170, 170))
                    for i, ln in enumerate(ql):
                        d.text((M + 28, y0 + y + int((62 + i * 52) * scale)), ln, font=qf, fill="white")
                y += bh + int(18 * scale)
                continue
            label, text = (item[0], item[1]) if isinstance(item, list) else (None, item)
            if label:
                if draw_it: d.text((M, y0 + y), label, font=kf, fill=ACCENT)
                y += int(58 * scale)
            for ln in wrap(d, text, bf, W - 2 * M - 10, lang):
                if draw_it: d.text((M, y0 + y), ln, font=bf, fill=(235, 235, 235))
                y += int(60 * scale)
            y += int(34 * scale)
        if d_spec.get("tip"):  # "why it matters / tip" box adds substance
            tl = font("black", "en", 24); tb = font("bold", lang, int(34 * scale))
            lines = wrap(d, d_spec["tip"], tb, W - 2 * M - 60, lang)
            bh = int((64 + len(lines) * 50) * scale)
            if draw_it:
                d.rounded_rectangle((M, y0 + y, W - M, y0 + y + bh), radius=18, fill=(34, 32, 20), outline=ACCENT, width=2)
                d.text((M + 28, y0 + y + 18), d_spec.get("tip_label", "WHY IT'S HOT"), font=tl, fill=ACCENT)
                for i, ln in enumerate(lines):
                    d.text((M + 28, y0 + y + int((56 + i * 50) * scale)), ln, font=tb, fill="white")
            y += bh + 20
        return y
    y0 = 0
    bottom = 130
    if isinstance(credit, dict):  # last slide carries all sources: keep the text block clear of them
        ff = font("reg", "ko", 17)
        n = sum(len(wrap(d, ln, ff, W - 2 * M - 230, "en")) for ln in credit["lines"])
        bottom = 130 + 26 * n + 16
    h = layout(False)
    if h > H - bottom - 150 and scale > 0.88:  # floor 0.88: body text never below ~35px (운영자 12/11)  # too much text: shrink fonts slightly and re-render
        return detail_slide(bg, dict(d_spec, _scale=round(scale - 0.06, 2)), lang, idx, total, category, credit)
    if h > H - bottom - 150:
        sys.exit(f"카드 글자량 초과({lang} {idx}/{total}): 글자를 줄이거나 장을 나누세요 (PLAYBOOK §30)")
    y0 = max(150, H - bottom - h)  # anchor text block to the bottom, photo shows on top
    if y0 < int(H * 0.30) + 60:  # tall text block: extend the dark panel up so no line sits on a busy photo
        extra = Image.new("L", (W, H), 0); ed = ImageDraw.Draw(extra)
        t0 = max(0, y0 - 140)
        for yy in range(t0, H):
            ed.line((0, yy, W, yy), fill=int(215 * min(1.0, (yy - t0) / 140)))
        img.paste(Image.composite(Image.new("RGB", (W, H), (8, 8, 10)), img, extra))
        d = ImageDraw.Draw(img)
        d.text((M, 54), "MORE SEOUL", font=font("black", "en", 34), fill="white")
        d.text((W - M, 60), f"{lang.upper()}  {idx}/{total}", font=font("bold", "en", 24), fill="white", anchor="ra")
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
        g = spec.get("global", {}).get(lang)
        if g:  # one slide (dict) or several (list) per language
            plan += [("detail", lang, x) for x in (g if isinstance(g, list) else [g])]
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
        if kind == "detail" and s.get("board"):  # 나라별 반응·감도 한눈에 (tools/make_board.py)
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import make_board
            im = make_board.render(dict(s["board"], page=f"{lang.upper()}  {i}/{total}"), "card")
            if cr and not isinstance(cr, dict):
                ImageDraw.Draw(im).text((M, H - 58), cr, font=font("reg", "ko", 17), fill=(125, 125, 125))
        else:
            im = slide(bg, s, lang, i, total) if kind == "cover" else detail_slide(sbg, s, lang, i, total, cat, cr)
        p = os.path.join(out_dir, f"{spec['slug']}-{i:02d}-{lang}.jpg")
        im.save(p, "JPEG", quality=92); paths.append(p)
    return paths


if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    photo = sys.argv[3] if len(sys.argv) > 3 else None
    fn = build_v2 if "cover" in spec else build
    print("\n".join(fn(spec, sys.argv[2], photo)))
