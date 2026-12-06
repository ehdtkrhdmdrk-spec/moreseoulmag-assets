"""MORE SEOUL reel generator (1080x1920, 9:16, ~15s).

Turns the Korean cards of a carousel into a vertical reel:
blurred card background, card in the middle, hook on top, follow CTA at the bottom,
slow zoom on each scene and crossfades between scenes.

usage: python3 tools/make_reel.py <spec.json> <cards_dir> <out.mp4>
"""
import glob, json, os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FONT_DIR = "/usr/share/fonts/opentype/noto"
SCENE, FADE = 2.6, 0.4


def font(weight, size):
    name = {"black": "NotoSansCJK-Black.ttc", "bold": "NotoSansCJK-Bold.ttc"}.get(weight, "NotoSansCJK-Regular.ttc")
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size, index=1)  # index 1 = KR


def frame(card_path, hook, cta, category):
    card = Image.open(card_path).convert("RGB")
    bg = card.resize((W * 2, int(card.height * W * 2 / card.width)))
    bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
    bg = bg.filter(ImageFilter.GaussianBlur(40))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (0, 0, 0)), 0.45)
    cw = 1000
    c = card.resize((cw, int(card.height * cw / card.width)))
    top = (H - c.height) // 2 + 40
    bg.paste(c, ((W - cw) // 2, top))
    d = ImageDraw.Draw(bg)
    tag_f = font("bold", 34)
    tw = d.textlength(category, font=tag_f)
    d.rectangle((60, 120, 60 + tw + 36, 120 + 56), fill=(255, 214, 0))
    d.text((78, 124), category, font=tag_f, fill=(0, 0, 0))
    d.multiline_text((60, 196), hook, font=font("black", 58), fill="white", spacing=10)
    d.text((W // 2, H - 215), cta, font=font("bold", 40), fill="white", anchor="mm")
    return bg


def build(spec_path, cards_dir, out):
    spec = json.load(open(spec_path, encoding="utf-8"))
    cards = sorted(glob.glob(os.path.join(cards_dir, "*-ko.jpg")))
    hook = spec.get("reel", {}).get("hook") or spec["cover"]["ko"]["headline"].split("\n")[0]
    cta = spec.get("reel", {}).get("cta", "더 보려면 @moreseoulmag 팔로우")
    tmp = tempfile.mkdtemp()
    frames = []
    for i, cp in enumerate(cards):
        p = os.path.join(tmp, f"f{i:02d}.png")
        frame(cp, hook, cta, spec["category"]).save(p)
        frames.append(p)
    n = len(frames)
    args = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in frames:
        args += ["-loop", "1", "-t", str(SCENE), "-i", p]
    args += ["-f", "lavfi", "-t", str(n * SCENE - (n - 1) * FADE), "-i", "anullsrc=r=44100:cl=stereo"]
    fl = []
    for i in range(n):
        fl.append(f"[{i}:v]scale=1188:2112,zoompan=z='min(zoom+0.0009,1.06)':d={int(SCENE*30)}:"
                  f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30,setsar=1,format=yuv420p[v{i}]")
    prev, off = "v0", SCENE - FADE
    for i in range(1, n):
        fl.append(f"[{prev}][v{i}]xfade=transition=fade:duration={FADE}:offset={off:.2f}[x{i}]")
        prev, off = f"x{i}", off + SCENE - FADE
    args += ["-filter_complex", ";".join(fl), "-map", f"[{prev}]", "-map", f"{n}:a",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-shortest", "-movflags", "+faststart", out]
    subprocess.run(args, check=True)
    return out


if __name__ == "__main__":
    print(build(*sys.argv[1:4]))
