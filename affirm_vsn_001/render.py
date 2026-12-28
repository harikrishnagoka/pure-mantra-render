"""Night affirmation video. python render.py [preview SECONDS]  -> renders/affirmation.mp4"""
import json, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, SR = 1920, 1080, 24, 48000
spec = json.load(open("spec.json", encoding="utf-8"))
ROUNDS = int(spec.get("rounds", 1))
FONT = next(p for p in ["NotoSansTelugu.ttf", "../mantra108/fonts/NotoSansTelugu.ttf", "../../mantra108/fonts/NotoSansTelugu.ttf"] if os.path.exists(p))

def font(size, weight=b"Medium"):
    f = ImageFont.truetype(FONT, size)
    try: f.set_variation_by_name(weight)
    except Exception: pass
    return f

def load(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    a = np.frombuffer(raw, np.float32).copy()
    loud = np.where(np.abs(a) > 0.008)[0]
    a = a[max(loud[0] - SR // 20, 0): loud[-1] + SR // 4]
    return a * (0.11 / (np.sqrt(np.mean(a[np.abs(a) > 0.008] ** 2)) + 1e-9))

voices = {l["id"]: load(f"audio/{l['id']}.wav") for l in spec["lines"]}
text = {l["id"]: l["text"] for l in spec["lines"]}
info = {l["id"]: l for l in spec["lines"]}
ids = [l["id"] for l in spec["lines"] if l["id"].startswith("a")]

# timeline: (kind, id, number, start, speak_end, end)
items, t = [], 2.5
def add(kind, i, n, pause):
    global t
    d = len(voices[i]) / SR
    items.append((kind, i, n, t, t + d, t + d + pause)); t += d + pause
add("intro", "intro", 0, 3.0)
for _ in range(ROUNDS):
    for n, i in enumerate(ids, 1):
        add("aff", i, n, len(voices[i]) / SR * 0.55 + 1.5)
add("outro", "outro", 0, 5.0)
TOTAL = t

def make_audio():
    n = int(TOTAL * SR)
    x = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    # slow pad: C - G - C - E, two slightly detuned copies per ear, each swelling on its own
    for k, (f, amp) in enumerate([(130.81, 1.0), (196.00, .62), (261.63, .45), (329.63, .22)]):
        for ch, det in ((L, -0.22), (R, 0.22)):
            swell = 0.65 + 0.35 * np.sin(2 * np.pi * x / (11 + 3 * k) + k)
            ch += amp * swell * (np.sin(2*np.pi*(f+det)*x) + 0.18*np.sin(2*np.pi*2*(f+det)*x)) * 0.012
    # sparse soft bell notes, pentatonic
    rng = np.random.default_rng(7)
    at = 1.0
    while at < TOTAL - 6:
        f = rng.choice([523.25, 587.33, 659.25, 783.99, 880.0])
        s, m = int(at * SR), int(5 * SR)
        tt = np.arange(m) / SR
        note = np.exp(-tt / 1.4) * (1 - np.exp(-tt / 0.02)) * (np.sin(2*np.pi*f*tt) + .25*np.sin(2*np.pi*f*2.76*tt)*np.exp(-tt/0.4)) * 0.014
        pan = rng.uniform(.3, .7)
        L[s:s+m] += note[:n-s] * (1-pan) * 2; R[s:s+m] += note[:n-s] * pan * 2
        at += rng.uniform(3.5, 6.5)
    v = np.zeros(n)
    for kind, i, _, s, e, _end in items:
        a = voices[i]; s = int(s * SR); v[s:s+len(a)] += a[:n-s]
    # small room echo on the voice
    wet = np.zeros(n)
    for delay, g in ((0.071, .16), (0.113, .12), (0.179, .09), (0.283, .06)):
        d = int(delay * SR); wet[d:] += v[:-d] * g
    fade = np.clip(x / 3, 0, 1) * np.clip((TOTAL - x) / 4, 0, 1)
    out = np.stack([v + wet + L * fade, v + wet + R * fade], 1)
    out *= min(1.0, 0.89 / np.abs(out).max())
    with wave.open("renders/mix.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out * 32767).astype(np.int16).tobytes())

def cover(p, w, h):
    im = Image.open(p).convert("RGB"); s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, tp = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, tp, l + w, tp + h))
ORDER = ["lake", "sky", "lamp"]
BG = [cover(f"images/{k}.png", W, H) for k in ORDER]
SEG = TOTAL / len(BG)

def bg_at(k, tt):
    p = min(max((tt - k * SEG + 2) / (SEG + 4), 0), 1)
    z = 1.0 + 0.09 * p
    cw, ch = W / z, H / z
    l, tp = (W - cw) * p, (H - ch) * 0.5
    return BG[k].resize((W, H), Image.BILINEAR, box=(l, tp, l + cw, tp + ch))

def wrap(d, s, f, width):
    lines = [""]
    for word in s.split():
        cand = (lines[-1] + " " + word).strip()
        if d.textlength(cand, font=f) <= width or not lines[-1]: lines[-1] = cand
        else: lines.append(word)
    return lines

def centred(s, f, width, y, fill, gap):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
    lines = wrap(d, s, f, width); top = y - gap * (len(lines) - 1) / 2
    for i, ln in enumerate(lines):
        ds.text((W/2, top + i*gap), ln, font=f, fill=(0, 0, 0, 255), anchor="mm")
        d.text((W/2, top + i*gap), ln, font=f, fill=fill, anchor="mm")
    halo = sh.filter(ImageFilter.GaussianBlur(14))
    halo.alpha_composite(halo); halo.alpha_composite(layer)
    return halo

CREAM, GOLD = (255, 244, 220, 255), (240, 196, 110, 255)
cards = []
for kind, i, n, *_ in items:
    if kind == "aff":
        c = centred(f"{n} / {len(ids)}", font(38), 600, 150, GOLD, 60)
        c.alpha_composite(centred(info[i]["name"], font(130, b"Bold"), 1600, 300, GOLD, 160))
        c.alpha_composite(centred(info[i]["meaning"], font(48), 1400, 440, CREAM, 70))
        c.alpha_composite(centred(info[i]["aff"], font(74), 1350, 620, CREAM, 115))
    else:
        c = centred(text[i], font(68), 1350, 500, CREAM, 120)
    cards.append(c)
title = centred(spec["title"], font(100, b"Bold"), 1600, 440, GOLD, 150)
title.alpha_composite(centred(spec["subtitle"], font(54), 1500, 590, CREAM, 80))
repeat = centred("ఇప్పుడు మీరు అనండి", font(44), 900, 880, GOLD, 60)

def faded(layer, a):
    if a >= 1: return layer
    out = layer.copy(); out.putalpha(layer.getchannel("A").point(lambda v: int(v * a))); return out
clip = lambda v: min(max(v, 0.0), 1.0)

rng = np.random.default_rng(3)
motes = [(rng.uniform(0, W), rng.uniform(0, H), rng.uniform(5, 16), rng.uniform(2, 5), rng.uniform(0, 6.3)) for _ in range(46)]
dot = Image.new("RGBA", (24, 24), (0, 0, 0, 0)); ImageDraw.Draw(dot).ellipse((8, 8, 16, 16), fill=(255, 214, 140, 255))
dot = dot.filter(ImageFilter.GaussianBlur(2.5))
dots = {s: dot.resize((s*5, s*5)) for s in range(2, 6)}

def frame(tt):
    k = min(int(tt / SEG), len(BG) - 1)
    im = bg_at(k, tt)
    if k + 1 < len(BG) and tt > (k + 1) * SEG - 1.5:
        im = Image.blend(im, bg_at(k + 1, tt), clip((tt - ((k+1)*SEG - 1.5)) / 3))
    elif k > 0 and tt < k * SEG + 1.5:
        im = Image.blend(bg_at(k - 1, tt), im, clip((tt - (k*SEG - 1.5)) / 3))
    im = Image.eval(im, lambda v: int(v * 0.82)).convert("RGBA")
    for x0, y0, speed, size, ph in motes:
        x = (x0 + 26 * np.sin(tt * 0.3 + ph)) % W; y = (y0 - speed * tt) % H
        a = 0.35 + 0.35 * np.sin(tt * 0.9 + ph)
        im.alpha_composite(faded(dots[int(size)], a), (int(x) % (W - 30), int(y) % (H - 30)))
    if tt < items[0][3]:
        im.alpha_composite(faded(title, clip((items[0][3] - tt) / 0.6)))
    for (kind, i, n, s, e, end), card in zip(items, cards):
        if s <= tt < end:
            im.alpha_composite(faded(card, clip((tt - s) / 0.9) * clip((end - tt) / 0.6)))
            if kind == "aff" and tt > e:
                im.alpha_composite(faded(repeat, clip((tt - e) / 0.6) * clip((end - tt) / 0.6)))
                p = (tt - e) / (end - e)
                d = ImageDraw.Draw(im)
                d.arc((W/2 - 42, 750, W/2 + 42, 834), -90, -90 + 360 * p, fill=(240, 196, 110, 220), width=5)
    out = clip((TOTAL - tt) / 2.0)
    rgb = im.convert("RGB")
    return rgb if out >= 1 else Image.eval(rgb, lambda v: int(v * out))

os.makedirs("renders", exist_ok=True)
if len(sys.argv) > 2 and sys.argv[1] == "preview":
    frame(float(sys.argv[2])).save("renders/preview.jpg", quality=90); print("total", round(TOTAL, 1)); sys.exit()
make_audio()
p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
    "-i", "renders/mix.wav", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
    "-af", "loudnorm=I=-18:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "renders/affirmation.mp4"], stdin=subprocess.PIPE)
for i in range(int(TOTAL * FPS)):
    p.stdin.write(frame(i / FPS).tobytes())
    if i % 480 == 0: print(i, "/", int(TOTAL * FPS), flush=True)
p.stdin.close(); assert p.wait() == 0
os.remove("renders/mix.wav")
