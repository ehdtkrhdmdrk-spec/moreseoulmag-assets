"""MORE SEOUL card news generator (1080x1350, Instagram 4:5)."""
import json, sys
from PIL import Image, ImageDraw, ImageFont

SERIF_B = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
SANS_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
SANS_K = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"
KR = 1  # Korean face index inside the .ttc files

BG, INK, ACCENT, MUTED = "#F4F0E8", "#141414", "#C8102E", "#6B6660"
W, H, M = 1080, 1350, 84


def f(path, size):
    return ImageFont.truetype(path, size, index=KR)


def wrap(draw, text, font, width):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = f"{cur} {word}".strip()
            if cur and draw.textlength(trial, font=font) > width:
                lines.append(cur); cur = word
            else:
                cur = trial
        lines.append(cur)
    return lines


def make(spec, out):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    # masthead
    d.text((M, 70), "MORE SEOUL", font=f(SERIF_B, 54), fill=INK)
    d.text((W - M, 92), spec["category"], font=f(SANS_K, 26), fill=ACCENT, anchor="ra")
    d.line((M, 150, W - M, 150), fill=INK, width=3)
    d.text((M, 168), spec["date"], font=f(SANS_R, 24), fill=MUTED)

    # kicker + headline
    y = 300
    d.rectangle((M, y, M + 14, y + 14), fill=ACCENT)
    d.text((M + 30, y - 10), spec["kicker"], font=f(SANS_K, 30), fill=ACCENT)
    y += 60
    hf = f(SERIF_B, 92)
    for line in wrap(d, spec["headline"], hf, W - 2 * M):
        d.text((M, y), line, font=hf, fill=INK)
        y += 118

    # points
    y += 40
    d.line((M, y, M + 120, y), fill=ACCENT, width=4)
    y += 40
    pf = f(SANS_R, 36)
    for p in spec["points"]:
        lines = wrap(d, p, pf, W - 2 * M - 40)
        d.text((M, y), "—", font=pf, fill=ACCENT)
        for line in lines:
            d.text((M + 48, y), line, font=pf, fill=INK)
            y += 54
        y += 18

    # footer
    d.line((M, H - 120, W - M, H - 120), fill=INK, width=1)
    d.text((M, H - 95), f"Source: {spec['source']}", font=f(SANS_R, 22), fill=MUTED)
    d.text((W - M, H - 95), "@moreseoulmag", font=f(SANS_K, 24), fill=INK, anchor="ra")
    img.save(out, "JPEG", quality=92)


if __name__ == "__main__":
    make(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
