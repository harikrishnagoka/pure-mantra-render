"""Mantra 108 Factory - video stage. Needs work/mix.wav + work/timeline.json from make_audio.py.
Output: <video_dir>/renders/<out_name>.mp4
Run: python render_video.py <video_dir> [preview]

Each video must have its own meaning, story and pictures (YouTube's repetitive-content rule): config.json needs
"story" (4-6 panels: what the words mean, the deity's story, why people chant it) and its own images. The story
panels take turns on the left side through the 108, one per section. check_unique.py runs first and stops the
render if the story is missing or a picture/text is copied from another video (override: --allow-repeat)."""
import json, math, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

VD = Path(sys.argv[1]).resolve()
cfg = json.loads((VD / "config.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(Path(__file__).resolve().parent)); from platform_utils import work_dir, telugu_font, venc, has_nvenc
WORK, OUT = work_dir(VD, cfg), VD / "renders"
OV = WORK / "overlays"; OV.mkdir(parents=True, exist_ok=True); OUT.mkdir(exist_ok=True)
tl = json.loads((WORK / "timeline.json").read_text())
TOTAL, starts = tl["total"], tl["starts"]
if not (len(sys.argv) > 2 and sys.argv[2] == "preview") and "--allow-repeat" not in sys.argv:
    if subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "check_unique.py"), str(VD)]).returncode:
        sys.exit("stopped: fix the uniqueness problems above (or pass --allow-repeat)")
N = len(starts)
W, H, FPS = 1920, 1080, 30
FD = (VD / cfg["fonts_dir"])
TE_FONT = telugu_font()
GOLD, CREAM, SAFF = (255, 210, 110), (248, 238, 218), (255, 150, 40)

def F(name, size, path=None):
    return ImageFont.truetype(str(path or FD / name), size, layout_engine=ImageFont.Layout.RAQM)
f_dev = F("DevanagariBold.ttf", 92)
f_te = F("", 52, TE_FONT)
f_tr = F("Montserrat-Bold.ttf", 40)
f_mean = F("Montserrat-SemiBold.ttf", 28)
f_badge = F("Cinzel.ttf", 32)
f_num = F("Montserrat-Bold.ttf", 120)
f_num4 = F("Montserrat-Bold.ttf", 88)
f_of = F("Montserrat-SemiBold.ttf", 30)
f_title = F("Cinzel.ttf", 84)
f_sub = F("Montserrat-SemiBold.ttf", 38)

def ctext(d, y, txt, f, fill, stroke=3):
    w = d.textlength(txt, font=f)
    d.text(((W - w) / 2, y), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=(20, 8, 0))

def base():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # soft dark vignette at bottom for text legibility
    g = Image.new("L", (1, H))
    for y in range(H):
        g.putpixel((0, y), int(max(0, (y - 560) / 520) * 200))
    im.paste((10, 4, 0, 255), (0, 0), g.resize((W, H)))
    d = ImageDraw.Draw(im)
    bw = d.textlength(cfg["badge"], font=f_badge) + 64
    d.rounded_rectangle([40, 36, 40 + bw, 98], 31, fill=(120, 30, 10, 220), outline=GOLD, width=2)
    d.text((72, 48), cfg["badge"], font=f_badge, fill=CREAM)
    benefits_box(d)
    return im, d

BENEFITS = cfg.get("benefits", [])      # optional: short benefit lines shown in a box under the counter all video long
def benefits_box(d):
    if not BENEFITS: return
    fh, fb = F("Montserrat-Bold.ttf", 26), F("Montserrat-SemiBold.ttf", 28)
    w = max([d.textlength("CHANTED FOR", font=fh)] + [d.textlength("• " + b, font=fb) for b in BENEFITS]) + 56
    x1 = W - 60; x0 = x1 - w; y0 = 392; y1 = y0 + 62 + 42 * len(BENEFITS)
    d.rounded_rectangle([x0, y0, x1, y1], 20, fill=(15, 6, 0, 175), outline=GOLD + (200,), width=2)
    d.text((x0 + 28, y0 + 18), "CHANTED FOR", font=fh, fill=GOLD)
    for i, b in enumerate(BENEFITS):
        d.text((x0 + 28, y0 + 56 + 42 * i), "• " + b, font=fb, fill=CREAM)

def lyrics(d):
    dev, te, tr = (cfg[k].split("\n") for k in ("mantra_dev", "mantra_te", "mantra_tr"))
    if len(dev) > 1:                      # two-line verses: smaller type, stacked
        for i, t in enumerate(dev[:2]): ctext(d, 650 + 76 * i, t, F("DevanagariBold.ttf", 60), GOLD, 4)
        for i, t in enumerate(te[:2]): ctext(d, 812 + 52 * i, t, F("", 38, TE_FONT), (255, 228, 170))
        for i, t in enumerate(tr[:2]): ctext(d, 926 + 38 * i, t.upper(), F("Montserrat-Bold.ttf", 28), CREAM)
        ctext(d, 1012, cfg["meaning"], f_mean, (230, 210, 175), 2)
        return
    ctext(d, 700, cfg["mantra_dev"], f_dev, GOLD, 4)
    ctext(d, 822, cfg["mantra_te"], f_te, (255, 228, 170))
    ctext(d, 900, cfg["mantra_tr"].upper(), f_tr, CREAM)
    ctext(d, 966, cfg["meaning"], f_mean, (230, 210, 175), 2)

STORY = cfg.get("story", [])            # [{"head": "...", "text": "..."}], one panel per section of the 108
f_shead = F("Montserrat-Bold.ttf", 34); f_stext = F("Montserrat-SemiBold.ttf", 30)

def wrap(d, txt, f, width):
    lines, cur = [], ""
    for w in txt.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width or not cur: cur = t
        else: lines.append(cur); cur = w
    return lines + ([cur] if cur else [])

def story_panel(im, k):
    """Story panel for count k: panels take turns, each covering an equal share of the chants."""
    if not STORY or not k: return
    s = STORY[min(len(STORY) - 1, (k - 1) * len(STORY) // N)]
    d = ImageDraw.Draw(im); x, y, w = 56, 140, 700
    head = wrap(d, s["head"].upper(), f_shead, w - 56); body = wrap(d, s["text"], f_stext, w - 56)[:7]
    h = 40 + 46 * len(head) + 42 * len(body) + 24
    box = Image.new("RGBA", im.size, (0, 0, 0, 0)); bd = ImageDraw.Draw(box)
    bd.rounded_rectangle([x, y, x + w, y + h], 22, fill=(15, 6, 0, 175), outline=GOLD + (200,), width=2)
    im.alpha_composite(box); d = ImageDraw.Draw(im); yy = y + 24
    for t in head: d.text((x + 28, yy), t, font=f_shead, fill=GOLD); yy += 46
    yy += 6
    for t in body: d.text((x + 28, yy), t, font=f_stext, fill=CREAM); yy += 42

def counter(d, k):
    cx, cy, r = W - 200, 210, 130
    d.ellipse([cx - r - 14, cy - r - 14, cx + r + 14, cy + r + 14], fill=(15, 6, 0, 170))
    d.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, fill=(255, 255, 255, 60), width=14)
    if k:
        d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * k / N, fill=SAFF + (255,), width=14)
    s = str(k)
    fn, dy = (f_num, 92) if len(s) < 4 else (f_num4, 70)   # 4-digit counts (1008 videos) need a smaller font
    w = d.textlength(s, font=fn)
    d.text((cx - w / 2, cy - dy), s, font=fn, fill=CREAM)
    t = f"of {N}"
    d.text((cx - d.textlength(t, font=f_of) / 2, cy + 40), t, font=f_of, fill=GOLD)

def fit_title(d, s, size=84):   # long mantras shrink so the intro/outro title stays inside the frame
    while size > 44 and d.textlength(s, font=F("Cinzel.ttf", size)) > W - 120: size -= 4
    return F("Cinzel.ttf", size)

entries = []
# intro
im, d = base()
ctext(d, 300, cfg.get("title_tr", cfg["mantra_tr"]), fit_title(d, cfg.get("title_tr", cfg["mantra_tr"])), GOLD, 5)
ctext(d, 410, f"{N} TIMES  •  CHANT ALONG", f_sub, CREAM)
lyrics(d); counter(d, 0)
p = OV / "intro.png"; im.save(p); entries.append((p, 0.0))
for k in range(1, N + 1):
    im, d = base(); lyrics(d); counter(d, k); story_panel(im, k)
    p = OV / f"c{k:03d}.png"; im.save(p); entries.append((p, max(0.0, starts[k - 1] - 0.25)))
im, d = base()
ot = cfg.get("outro_title", "Har Har Mahadev")
ctext(d, 300, ot, fit_title(d, ot), GOLD, 5)
ctext(d, 410, f"{N} chants complete  •  Subscribe to Pure Mantra", f_sub, CREAM)
lyrics(d); counter(d, N)
p = OV / "outro.png"; im.save(p)
last_end = starts[-1] + 4.0
entries.append((p, last_end))
with open(WORK / "overlays.ffconcat", "w", encoding="utf-8") as f:
    f.write("ffconcat version 1.0\n")
    for i, (p, s) in enumerate(entries):
        e = entries[i + 1][1] if i + 1 < len(entries) else TOTAL
        f.write(f"file '{p.as_posix()}'\nduration {e - s:.3f}\n")
    f.write(f"file '{entries[-1][0].as_posix()}'\n")

if len(sys.argv) > 2 and sys.argv[2] == "preview":
    bg = Image.open((VD / cfg["images_dir"]) / cfg["images"][0]).convert("RGBA").resize((W, H))
    bg.alpha_composite(Image.open(OV / "c027.png")); bg.convert("RGB").save(OUT / "preview_frame.jpg", quality=85)
    print("preview", OUT / "preview_frame.jpg"); sys.exit()

# background: images with slow pan, crossfaded
imgs = cfg["images"]; XF = 2.0
seg = (TOTAL + XF * (len(imgs) - 1)) / len(imgs)
clips = []
for k, name in enumerate(imgs):
    c = WORK / f"bg_{k}.mp4"
    if not c.exists():
        frac = f"(t/{seg:.2f})" if k % 2 == 0 else f"(1-t/{seg:.2f})"
        px = (cfg.get("pan") or [])[k:k + 1]     # optional [start, end] crop offset (0-240) per picture, to keep faces clear of the boxes
        if px and px[0]: frac = f"(({px[0][0]}+({px[0][1] - px[0][0]})*t/{seg:.2f})/240)"
        vf = f"scale=2160:-2,crop={W}:{H}:x='(iw-{W})*{frac}':y='(ih-{H})/2',fps={FPS},format=yuv420p"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str((VD / cfg["images_dir"]) / name), "-t", f"{seg:.3f}",
                        "-vf", vf, *venc(20, 2), str(c)], check=True)
    clips.append(c)
inputs, fc, last, off = [], [], "0:v", 0.0
for c in clips:
    inputs += ["-i", str(c)]
for i in range(1, len(clips)):
    off += seg - XF
    fc.append(f"[{last}][{i}:v]xfade=transition=fade:duration={XF}:offset={off:.3f}[x{i}]"); last = f"x{i}"
n = len(clips)
fc.append(f"[{n}:v]format=rgba[ov];[{last}][ov]overlay=0:0:format=auto,format=yuv420p[v]")
out = OUT / f"{cfg['out_name']}.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-stats", "-y", *inputs, "-f", "concat", "-safe", "0", "-i", str(WORK / "overlays.ffconcat"),
                "-i", str(WORK / "mix.wav"), "-filter_complex", ";".join(fc), "-map", "[v]", "-map", f"{n + 1}:a",
                *venc(21, 3), "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-t", f"{TOTAL:.3f}", "-movflags", "+faststart", str(out)], check=True)
print("done", out, "(GPU nvenc)" if has_nvenc() else "(CPU x264)")
