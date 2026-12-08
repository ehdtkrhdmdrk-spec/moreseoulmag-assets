"""'나라별 반응·감도 한눈에' 보드 (카드 1080x1350 / 릴스 1080x1920).

board spec:
  {"title": "나라별 반응 한눈에", "topic": "뉴진스 2인 컴백",
   "rows": [{"cc": "JP", "name": "일본", "heat": 4, "pos": 9, "neu": 6, "neg": 5,
             "line": "한 줄 요약", "basis": "유튜브 댓글 20"}],
   "verdict": "한 줄 결론", "note": "집계 방법"}
heat: 1~5 (관심도, note에 기준을 적는다). pos/neu/neg: 직접 읽고 분류한 댓글 수(비율로 표시).
usage: python3 tools/make_board.py board.json out.png [card|reel]
"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

FONT_DIR = "/usr/share/fonts/opentype/noto/"
Y, WHITE, GRAY = (255, 214, 0), (255, 255, 255), (150, 150, 150)
POS, NEU, NEG = (64, 196, 120), (120, 120, 128), (236, 76, 76)


def F(w, s):
    n = {"black": "NotoSansCJK-Black.ttc", "bold": "NotoSansCJK-Bold.ttc"}.get(w, "NotoSansCJK-Regular.ttc")
    return ImageFont.truetype(FONT_DIR + n, s, index=1)


def wrap(d, text, f, width):
    out, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w) if cur else w
        if cur and d.textlength(t, font=f) > width:
            out.append(cur); cur = w
        else:
            cur = t
    return out + [cur]


def render(b, mode="card"):
    W = 1080
    H = 1350 if mode == "card" else 1920
    M = 72
    R = W - M if mode == "card" else 930          # reel: keep clear of right-side buttons
    top = 150 if mode == "card" else 250
    bottom = H - 110 if mode == "card" else 1580  # reel: keep clear of caption area
    img = Image.new("RGB", (W, H), (10, 10, 12))
    d = ImageDraw.Draw(img)
    if mode == "card":
        d.text((M, 54), "MORE SEOUL", font=F("black", 34), fill=WHITE)
        d.text((W - M, 60), b.get("page", ""), font=F("bold", 24), fill=WHITE, anchor="ra")
    y = top
    tf = F("black", 30)
    tw = d.textlength(b.get("topic", ""), font=tf)
    d.rectangle((M, y, M + tw + 36, y + 52), fill=Y)
    d.text((M + 18, y + 6), b.get("topic", ""), font=tf, fill=(0, 0, 0))
    y += 72
    d.text((M, y), b["title"], font=F("black", 56 if mode == "card" else 72), fill=WHITE)
    y += 84 if mode == "card" else 108
    # legend
    lf = F("bold", 24)
    x = M
    for col, lab in zip((POS, NEU, NEG), b.get("labels", ["긍정", "중립", "부정"])):
        d.rectangle((x, y + 6, x + 22, y + 28), fill=col); d.text((x + 30, y), lab, font=lf, fill=(210, 210, 210)); x += 30 + int(d.textlength(lab, font=lf)) + 34
    d.text((R, y), "관심도 ●=높음", font=lf, fill=(210, 210, 210), anchor="ra")
    y += 50
    card = mode == "card"
    vf, nf = F("bold", 28 if card else 30), F("reg", 21 if card else 22)
    v_lines = wrap(d, b.get("verdict", ""), vf, R - M - 56) if b.get("verdict") else []
    v_h = (60 + int(vf.size * 1.45) * len(v_lines)) if v_lines else 0
    note_lines = wrap(d, b["note"], nf, R - M)[:2] if b.get("note") else []
    rows = b["rows"]
    avail = bottom - y - v_h - 28 * len(note_lines) - 30
    # pick the largest type size whose rows fit (flow layout: separators never cross text)
    for k in (1.0, 0.92, 0.85, 0.78, 0.72):
        nm, bar, ls = int((36 if not card else 32) * k), int(30 * k), int((28 if not card else 25) * k)
        sf = F("bold", ls)
        heights = []
        for r in rows:
            nl = min(2, len(wrap(d, r.get("line", ""), sf, R - M)))
            heights.append(12 + int(nm * 1.45) + 8 + bar + 10 + nl * int(ls * 1.4) + 12)
        if sum(heights) <= avail:
            break
    cf, nmf = F("black", int(nm * 0.72)), F("black", nm)
    for r, rh in zip(rows, heights):
        d.line((M, y, R, y), fill=(50, 50, 56), width=2)
        yy = y + 12
        cw = d.textlength(r["cc"], font=cf)
        bh_ = int(nm * 1.1)
        d.rectangle((M, yy + 2, M + cw + 20, yy + 2 + bh_), fill=Y)
        d.text((M + 10, yy + 2 + (bh_ - cf.size) // 2 - 3), r["cc"], font=cf, fill=(0, 0, 0))
        d.text((M + cw + 34, yy - 4), r["name"], font=nmf, fill=WHITE)
        heat = max(0, min(5, int(r.get("heat", 0))))
        d.text((R, yy + 2), "●" * heat + "○" * (5 - heat), font=F("black", int(nm * 0.85)), fill=Y, anchor="ra")
        yy += int(nm * 1.45) + 8
        tot = max(1, r.get("pos", 0) + r.get("neu", 0) + r.get("neg", 0))
        bw = R - M - 150
        x = M
        pf = F("bold", int(bar * 0.75))
        if not any(r.get(k) for k in ("pos", "neu", "neg")):  # no comments to classify: say so instead of a fake bar
            d.rectangle((M, yy, M + bw, yy + bar), outline=(70, 70, 76), width=2)
            d.text((M + 12, yy + bar // 2), r.get("nobar", "댓글 데이터 부족 · 보도로만 확인"), font=F("bold", int(bar * 0.62)), fill=GRAY, anchor="lm")
        for k, col in (("pos", POS), ("neu", NEU), ("neg", NEG)):
            w = int(bw * r.get(k, 0) / tot)
            if w > 0:
                d.rectangle((x, yy, x + w, yy + bar), fill=col)
                if w > 64:
                    d.text((x + 8, yy + (bar - pf.size) // 2 - 3), f"{round(100 * r.get(k, 0) / tot)}%", font=pf, fill=WHITE)
            x += w
        d.text((R, yy + (bar - nf.size) // 2 - 2), r.get("basis", f"댓글 {tot}"), font=nf, fill=GRAY, anchor="ra")
        yy += bar + 10
        for ln in wrap(d, r.get("line", ""), sf, R - M)[:2]:
            d.text((M, yy), ln, font=sf, fill=(230, 230, 230)); yy += int(ls * 1.4)
        y += rh
    y += 14
    if v_lines:
        d.rounded_rectangle((M, y, R, y + v_h), radius=18, fill=(34, 32, 20), outline=Y, width=2)
        d.text((M + 28, y + 14), "한 줄 정리", font=F("black", 22), fill=Y)
        for i, ln in enumerate(v_lines):
            d.text((M + 28, y + 46 + i * int(vf.size * 1.45)), ln, font=vf, fill=WHITE)
        y += v_h + 12
    for ln in note_lines:
        d.text((M, y), ln, font=nf, fill=GRAY); y += 28
    if mode == "card":
        d.text((W - M, H - 62), "@moreseoulmag", font=F("bold", 22), fill=WHITE, anchor="ra")
    return img


if __name__ == "__main__":
    b = json.load(open(sys.argv[1], encoding="utf-8"))
    render(b, sys.argv[3] if len(sys.argv) > 3 else "card").save(sys.argv[2])
    print(sys.argv[2])
