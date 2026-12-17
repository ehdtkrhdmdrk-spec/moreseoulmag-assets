"""MORE SEOUL reel generator v2 (1080x1920, 9:16, 30fps, ~16s).

Magazine-style reel: full-bleed photos, punch-in zoom on every cut, big subtitles that
pop in, numbers highlighted in yellow, top progress bar, beat-synced cuts, outro CTA.

Spec needs a "reel" block:
  "reel": {
    "kicker": "이번 주 품절템 TOP 5",
    "hook": ["950만 뷰 카리나 산타복", "가격 보면 놀람"],
    "hook_photo": "file.jpg", "hook_credit": "...", "hook_focus_y": 0.2,
    "hook_en": "optional English line", "outro_en": "...",
    "items": [{"title": "...", "sub": "...", "en": "optional English line", "photo": "...", "credit": "...", "focus_y": 0.3}],
    "outro": ["놓치기 전에 저장", "@moreseoulmag 팔로우"]
  }

usage: python3 tools/make_reel.py <spec.json> <out.mp4>
"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
BPM = 120
BEAT = 60 / BPM
YELLOW, WHITE = (255, 214, 0), (255, 255, 255)
FONT_DIR = "/usr/share/fonts/opentype/noto"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAFE_L, SAFE_R = 72, W - 150  # keep text clear of the right-side reel buttons
_fonts = {}


def font(weight, size):
    key = (weight, size)
    if key not in _fonts:
        name = {"black": "NotoSansCJK-Black.ttc", "bold": "NotoSansCJK-Bold.ttc"}.get(weight, "NotoSansCJK-Regular.ttc")
        _fonts[key] = ImageFont.truetype(os.path.join(FONT_DIR, name), size, index=1)
    return _fonts[key]


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def load_photo(name):
    return Image.open(name if os.path.isabs(name) else os.path.join(ROOT, "photos", name)).convert("RGB")


def bg_frame(img, fy, t, dur):
    z = 1.0 + 0.14 * (1 - ease_out(t / 0.45)) + 0.04 * (t / dur)  # punch-out on cut, then slow push
    k = min(img.width / W, img.height / H)
    bw, bh = W * k / z, H * k / z
    cx = img.width / 2
    cy = min(max((0.5 if fy is None else fy) * img.height, bh / 2), img.height - bh / 2)
    return img.resize((W, H), Image.BILINEAR, box=(cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))


_shade = {}


def shade(frame, strength=1.0):
    if strength not in _shade:
        y = np.arange(H)
        a = np.clip(np.maximum(0, 1 - y / 480) * 0.6 + np.minimum(1, np.maximum(0, (y - 560) / 420)) * 0.92, 0, 1) * strength
        _shade[strength] = Image.fromarray(np.repeat((np.clip(a, 0, 1) * 255).astype(np.uint8)[:, None], W, 1), "L")
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), frame, _shade[strength])


def rich_line(d, xy, text, f, alpha=255):
    """Draw one line; words containing digits are yellow."""
    x, y = xy
    words = text.split(" ")
    for i, word in enumerate(words):
        col = YELLOW if any(c.isdigit() for c in word) else WHITE
        token = word + (" " if i < len(words) - 1 else "")
        d.text((x, y), token, font=f, fill=col + (alpha,), stroke_width=3, stroke_fill=(0, 0, 0, int(alpha * 0.6)))
        x += d.textlength(token, font=f)


def fit(d, text, weight, size, max_w):
    while size > 40 and d.textlength(text, font=font(weight, size)) > max_w:
        size -= 4
    return size


def video_reader(v):
    """Stream 1080x1920 frames of a clip: crop the useful area, blurred cover background, whole clip near the top."""
    x, y, w, h = v.get("crop") or (0, 0, -1, -1)
    crop = f"crop={w}:{h}:{x}:{y}," if w > 0 else ""
    fg_w = W
    vf = (f"[0:v]{crop}split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"boxblur=24:2,eq=brightness=-0.22[bg];[b]scale={fg_w}:-2[fg];[bg][fg]overlay=0:{v.get('top', 300)},fps={FPS}")
    return subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", str(v.get("start", 0)), "-t", str(v["dur"] + 0.5),
                             "-i", v["src"], "-filter_complex", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE)


# Readability (운영자 12/9·12/11): text never gets small, and lines never break mid-phrase.
# role -> (size, floor, max lines). A line that can't fit its role stops the render (fix the copy).
ROLES = {"hook": (116, 100, 1), "title": (100, 88, 1), "sub": (66, 60, 1), "en": (50, 46, 1),
         "outro": (112, 96, 1), "outro_sub": (66, 58, 2)}
# §32 (운영자 12/17: 경쟁사 대비 글이 많고 읽기 불편) - 화면 1장 = 사실 1개, 글자 수 상한 (공백 제외)
MAX_CHARS = {"hook": 12, "title": 12, "sub": 20, "en": 34, "outro": 12, "outro_sub": 18}
WEIGHT = {"hook": "black", "title": "black", "outro": "black", "sub": "bold", "outro_sub": "bold", "en": "reg"}
LAYOUT_PROBLEMS = []


def _candidates(words, k):
    import itertools
    n = len(words)
    for cuts in itertools.combinations(range(1, n), k - 1):
        segs, prev, cost = [], 0, 0
        for c in list(cuts) + [n]:
            seg = words[prev:c]
            if prev and seg and seg[0] == "·": seg = seg[1:]
            if seg and seg[-1] == "·": seg = seg[:-1]; cost -= 1  # breaking at "·" is the preferred spot
            elif c < n and words[c] != "·": cost += 1
            if not seg: break
            segs.append(" ".join(seg)); prev = c
        else:
            yield segs, cost


def fit_role(txt, role):
    """'|' in copy = forced line break (each part must fit one line)."""
    if "|" in txt:
        out = []
        for part in txt.split("|"):
            out += fit_role(part.strip(), role)
        if len(out) > ROLES[role][2]:
            LAYOUT_PROBLEMS.append(f"'{txt}' 줄 수 초과({ROLES[role][2]}줄)")
        return out
    return _fit_role(txt, role)


def _fit_role(txt, role):
    """Return [(line, size, weight)] for one text block, balanced and broken at natural points."""
    if len(txt.replace(" ", "")) > MAX_CHARS[role]:
        LAYOUT_PROBLEMS.append(f"'{txt}' {role} 글자 수 초과(최대 {MAX_CHARS[role]}자, PLAYBOOK §32) → 자세한 건 캡션으로")
    d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    sz, floor, maxl = ROLES[role]; wt = WEIGHT[role]; max_w = SAFE_R - SAFE_L
    words = txt.replace("\n", " ").split()
    for k in range(1, maxl + 1):
        for size in range(sz, floor - 1, -2):
            best = None
            for segs, cost in _candidates(words, k):
                ws = [d.textlength(x, font=font(wt, size)) for x in segs]
                if max(ws) > max_w: continue
                orphan = sum(1 for x in segs if len(x) <= 3) if k > 1 else 0
                score = cost * 700 + orphan * 400 + (max(ws) - min(ws))
                if best is None or score < best[0]: best = (score, segs)
            if best:
                return [(x, size, wt) for x in best[1]]
    LAYOUT_PROBLEMS.append(f"'{txt}' 이(가) {role} 기준({maxl}줄, {floor}px 이상)에 안 들어감 → 문구 줄이기")
    return [(txt, floor, wt)]


def scene_lines(s):
    if s["kind"] == "hook":
        lines = [l for x in s["lines"] for l in fit_role(x, "hook")]
    elif s["kind"] == "item":
        lines = fit_role(s["title"], "title") + (fit_role(s["sub"], "sub") if s.get("sub") else [])
    else:
        lines = fit_role(s["lines"][0], "outro") + [l for x in s["lines"][1:] for l in fit_role(x, "outro_sub")]
    if s.get("en"):
        lines += fit_role(s["en"], "en")
    return lines


def text_layer(lines, t, y0, kicker=None, number=None):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y = y0
    if number:
        a = ease_out(t / 0.2)
        d.text((SAFE_L, y + int(40 * (1 - a))), number, font=font("black", 150), fill=YELLOW + (int(255 * a),))
        y += 190
    if kicker:
        a = ease_out(t / 0.2)
        f = font("bold", 42)
        tw = d.textlength(kicker, font=f)
        d.rectangle((SAFE_L, y, SAFE_L + tw + 40, y + 68), fill=YELLOW + (int(255 * a),))
        d.text((SAFE_L + 20, y + 6), kicker, font=f, fill=(0, 0, 0, int(255 * a)))
        y += 104
    for i, (txt, sz, wt) in enumerate(lines):
        sz = fit(d, txt, wt, sz, SAFE_R - SAFE_L)
        a = ease_out((t - 0.12 - i * 0.12) / 0.22)
        if a > 0:
            rich_line(d, (SAFE_L, y + int(56 * (1 - a))), txt, font(wt, sz), alpha=int(255 * a))
        y += int(sz * 1.25)
    return layer


def chrome(frame, progress, credit, t):
    d = ImageDraw.Draw(frame)
    d.rectangle((SAFE_L, 84, W - SAFE_L, 90), fill=(110, 110, 110))
    d.rectangle((SAFE_L, 84, SAFE_L + int((W - 2 * SAFE_L) * progress), 90), fill=YELLOW)
    d.text((SAFE_L, 118), "MORE SEOUL", font=font("black", 36), fill=WHITE)
    d.text((SAFE_L, 166), "K이슈의 해외 반응까지, 팔로우하면 매일", font=font("bold", 26), fill=YELLOW)
    if credit:
        d.text((SAFE_L, 1560), f"Photo: {credit}", font=font("reg", 24), fill=(190, 190, 190))
    if t < 2 / FPS:  # short flash on every cut
        frame = Image.blend(frame, Image.new("RGB", (W, H), WHITE), 0.3)
    return frame


def beat_track(seconds, path, sr=44100):
    n = int(seconds * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)
    beat_n = int(BEAT * sr)
    k = np.arange(int(0.3 * sr)) / sr
    kick = np.sin(2 * np.pi * np.cumsum(45 + 110 * np.exp(-k * 35)) / sr) * np.exp(-k * 8)
    hl = int(0.06 * sr)
    hat = np.diff(np.random.default_rng(3).standard_normal(hl), prepend=0) * np.exp(-np.arange(hl) / sr * 70) * 0.12
    cl = int(0.18 * sr)
    clap = np.random.default_rng(5).standard_normal(cl) * np.exp(-np.arange(cl) / sr * 25) * 0.25
    for b in range(int(seconds / BEAT) + 1):
        s = b * beat_n
        for snd, off, g in ((kick, 0, 0.9), (hat, beat_n // 2, 1), (clap, 0, 1 if b % 2 else 0)):
            p = s + off
            if g and p < n:
                e = min(n, p + len(snd)); out[p:e] += snd[:e - p] * g
    bar = BEAT * 4
    chords = [(220.0, 261.6, 329.6), (174.6, 220.0, 261.6), (261.6, 329.6, 392.0), (196.0, 246.9, 293.7)]
    for i in range(int(seconds / bar) + 1):
        s, e = int(i * bar * sr), min(n, int((i + 1) * bar * sr))
        if s >= n: break
        tt = t[s:e] - t[s]
        env = np.minimum(1, tt * 6) * np.exp(-tt * 0.5)
        for f0 in chords[i % 4]:
            out[s:e] += 0.045 * (np.sin(2 * np.pi * f0 * tt) + 0.3 * np.sin(4 * np.pi * f0 * tt)) * env
        bass = chords[i % 4][0] / 2
        out[s:e] += 0.12 * np.sin(2 * np.pi * bass * tt) * np.exp(-(tt % BEAT) * 6)
    fade = np.minimum(1, np.minimum(t / 0.2, (seconds - t) / 0.8))
    out = np.clip(out * fade / max(1e-9, np.abs(out).max()) * 0.8, -1, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


def build(spec_path, out, music=True):
    spec = json.load(open(spec_path, encoding="utf-8"))
    r = spec["reel"]
    hv = r.get("hook_video")  # {"src","start","dur","crop":[x,y,w,h]} — official clip saved by the operator
    scenes = [dict(kind="hook", dur=(hv["dur"] if hv else BEAT * 6), video=hv, photo=r["hook_photo"], fy=r.get("hook_focus_y"),
                   credit=r.get("hook_credit"), lines=r["hook"], kicker=r.get("kicker"), en=r.get("hook_en"))]
    i = 0
    for it in r["items"]:
        if it.get("board") and not r.get("allow_board"):  # 보드는 릴스에서 안 읽힘(운영자 12/9) → 카드 전용
            print("skip board scene: boards are for cards only (PLAYBOOK §20)", file=sys.stderr)
            continue
        if it.get("board"):
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import make_board
            bp = os.path.join(tempfile.mkdtemp(), "board.png")
            make_board.render(it["board"], "reel").save(bp)
            scenes.append(dict(kind="board", dur=BEAT * it.get("beats", 8), photo=bp, fy=0.5, credit=None))
            continue
        if "no" not in it:  # items with their own label (e.g. "해외 반응") don't take a number
            i += 1
        scenes.append(dict(kind="item", dur=(it["video"]["dur"] if it.get("video") else BEAT * (7 if it.get("no") == "해외 반응" else 6)), video=it.get("video"), photo=it["photo"], fy=it.get("focus_y"),
                           credit=it.get("credit"), title=it["title"], sub=it.get("sub", ""), no=it.get("no", f"{i:02d}"), en=it.get("en")))
    scenes.append(dict(kind="outro", dur=BEAT * 5, photo=r.get("outro_photo", r["hook_photo"]),
                       fy=r.get("outro_focus_y", r.get("hook_focus_y")),
                       credit=r.get("outro_credit", r.get("hook_credit")), lines=r["outro"], en=r.get("outro_en")))
    # quality gate (PLAYBOOK §18·§20)
    n_react = sum(1 for it in r["items"] if it.get("no") == "해외 반응")
    photos = [r["hook_photo"]] + [it.get("photo") or "" for it in r["items"] if not it.get("board")]
    problems = []
    if n_react < 3:
        problems.append(f"해외 반응 장면 {n_react}개 (최소 3개)")
    n_info = sum(1 for it in r["items"] if it.get("no") != "해외 반응" and not it.get("board"))
    if n_info < 6:
        problems.append(f"정보 장면 {n_info}개 (최소 6개, PLAYBOOK §29)")
    if any(("plate" in p or not p) for p in photos):
        problems.append("실제 사진이 아닌 장면이 있음(plate/빈 사진)")
    for sc in scenes:
        if sc["kind"] in ("hook", "item", "outro"):
            scene_lines(sc)
    problems += LAYOUT_PROBLEMS
    if problems and not r.get("force"):
        sys.exit("릴스 품질 기준 미달: " + "; ".join(problems))
    total = sum(s["dur"] for s in scenes)
    audio = os.path.join(tempfile.mkdtemp(), "beat.wav")
    if music:
        beat_track(total, audio)
    else:  # silent track: operator adds a trending Instagram sound in-app
        with wave.open(audio, 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(b'\x00\x00' * int(total * 44100))
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", audio,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    elapsed = 0.0
    for s in scenes:
        img = load_photo(s["photo"])
        vp = video_reader(s["video"]) if s.get("video") else None
        for f in range(int(round(s["dur"] * FPS))):
            t = f / FPS
            if vp:  # real clip: blurred fill + full clip on top, light shade for text
                raw = vp.stdout.read(W * H * 3)
                if len(raw) == W * H * 3:
                    vimg = Image.frombytes("RGB", (W, H), raw)
                fr = shade(vimg, 0.9)
            else:
                fr = None
            if s["kind"] == "board":  # static, no zoom/shade/text overlay so the table stays readable
                fr = chrome(img.copy(), (elapsed + t) / total, None, t)
                ff.stdin.write(fr.tobytes()); continue
            if fr is None:
                fr = shade(bg_frame(img, s.get("fy"), t, s["dur"]), 1.2 if s["kind"] == "outro" else 1.0)
            lines = scene_lines(s)
            n_before = 1 + (len(s.get("lines", [])) - 1 if s["kind"] != "item" else (1 if s.get("sub") else 0)) + (1 if s.get("en") else 0)
            y0 = {"hook": 1060, "item": 1000}.get(s["kind"], 1120) - (40 if s.get("en") else 0) - 90 * (len(lines) - n_before)
            # hook text is fully on screen from frame 0: frame 0 is the grid cover (운영자 12/11 빈 커버)
            layer = text_layer(lines, t + 2.0 if s["kind"] == "hook" else t, y0, kicker=s.get("kicker") if s["kind"] == "hook" else None,
                               number=s.get("no") if s["kind"] == "item" else None)
            fr = fr.convert("RGBA"); fr.alpha_composite(layer)
            fr = chrome(fr.convert("RGB"), (elapsed + t) / total, s.get("credit"), t)
            ff.stdin.write(fr.tobytes())
        if vp:
            vp.stdout.close(); vp.wait()
        elapsed += s["dur"]
    ff.stdin.close(); ff.wait()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "0.5", "-i", out, "-frames:v", "1", "-q:v", "2",
                    out.rsplit(".", 1)[0] + "-cover.jpg"])
    return out


if __name__ == "__main__":
    print(build(sys.argv[1], sys.argv[2], music='--no-music' not in sys.argv))
