"""python render.py [preview T1 T2 ...]"""
import json, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, SR, TOP = 1920, 1080, 24, 48000, 232
spec = json.load(open("spec.json", encoding="utf-8"))
info = {l["id"]: l for l in spec["lines"]}

def find(*names):
    for root in ["fonts", "/usr/share/fonts", "C:/Windows/Fonts"]:
        for d, _, files in os.walk(root):
            for n in names:
                for f in files:
                    if f.lower().startswith(n.lower()) and f.lower().endswith((".ttf", ".ttc", ".otf")): return os.path.join(d, f)
    raise SystemExit("font missing: " + str(names))
FB = lambda s: ImageFont.truetype(find("Ramabhadra", "Nirmala"), s)   # names, headings
FS = lambda s: ImageFont.truetype(find("Timmana", "Nirmala"), s)      # shloka
FT = lambda s: ImageFont.truetype(find("Mandali", "Nirmala"), s)      # Telugu body
FE = lambda s: ImageFont.truetype(find("Montserrat-SemiBold"), s)     # English
FC = lambda s: ImageFont.truetype(find("Cinzel"), s)                  # roman name

def load(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    a = np.frombuffer(raw, np.float32).copy()
    loud = np.where(np.abs(a) > 0.008)[0]
    a = a[max(loud[0] - SR // 20, 0): loud[-1] + SR // 4]
    return a * (0.12 / (np.sqrt(np.mean(a[np.abs(a) > 0.008] ** 2)) + 1e-9))
voices = {i: load(f"audio/{i}.wav") for i in info}

items, t = [], 0.6
for i in info:
    d = len(voices[i]) / SR
    s = t - 0.35 if items else 0.0
    items.append((i, s, t, t + d + (2.5 if i == "outro" else 0.7)))
    t += d + 0.7
TOTAL = items[-1][3]

def make_audio():
    n = int(TOTAL * SR); x = np.arange(n) / SR
    L, R = np.zeros(n), np.zeros(n)
    for k, (f, amp) in enumerate([(130.81, 1.0), (196.00, .6), (261.63, .4), (329.63, .2)]):
        for ch, det in ((L, -0.2), (R, 0.2)):
            ch += amp * (0.7 + 0.3*np.sin(2*np.pi*x/(12+3*k)+k)) * (np.sin(2*np.pi*(f+det)*x) + .18*np.sin(4*np.pi*(f+det)*x)) * 0.008
    rng = np.random.default_rng(11); at = 1.0
    while at < TOTAL - 6:
        f = rng.choice([523.25, 587.33, 659.25, 783.99, 880.0]); s = int(at*SR); tt = np.arange(5*SR)/SR
        note = np.exp(-tt/1.3)*(1-np.exp(-tt/0.02))*np.sin(2*np.pi*f*tt)*0.009; m = min(len(note), n-s)
        L[s:s+m] += note[:m]; R[s:s+m] += note[:m]; at += rng.uniform(4, 7)
    v = np.zeros(n)
    for i, _, speak, _e in items:
        a = voices[i]; s = int(speak*SR); m = min(len(a), n-s); v[s:s+m] += a[:m]
    fade = np.clip(x/2, 0, 1) * np.clip((TOTAL-x)/3, 0, 1)
    out = np.stack([v + L*fade, v + R*fade], 1); out *= min(1.0, 0.89/np.abs(out).max())
    with wave.open("renders/mix.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out*32767).astype(np.int16).tobytes())

NAVY, CREAM, GOLD, SOFT = (9, 13, 34), (255, 246, 226, 255), (245, 200, 98, 255), (184, 197, 232, 255)
AH = H - TOP + 12
def art(name):
    im = Image.open(f"images/{name}.png").convert("RGB")
    mx, my = int(im.width*0.018), int(im.height*0.018)
    im = im.crop((mx, my, im.width-mx, im.height-my))
    return im.resize((round(im.width*AH/im.height), AH), Image.LANCZOS)
ARTS = {i: art(i if i != "outro" else "a2") for i in info}

# left edge fade of the painting into the navy page
def edge(w):
    ramp = np.clip((np.arange(w) - 40) / 620, 0, 1); ramp = ramp*ramp*(3-2*ramp)
    row = np.tile((ramp*255).astype(np.uint8), (AH, 1))
    top = np.clip(np.arange(AH)/70, 0, 1)[:, None]
    return Image.fromarray((row*top).astype(np.uint8), "L")
MASK = {}

def scene(i, p):
    a = ARTS[i]; w = a.width
    z = 1.0 + 0.045*p
    cw, ch = w/z, AH/z
    a = a.resize((w, AH), Image.BILINEAR, box=((w-cw)*0.8, (AH-ch)*0.25, (w-cw)*0.8+cw, (AH-ch)*0.25+ch))
    if w not in MASK: MASK[w] = edge(w)
    page = Image.new("RGB", (W, H), NAVY)
    page.paste(a, (W - w, H - AH), MASK[w])
    return page

def wrap(d, s, f, width):
    lines = [""]
    for word in s.split():
        c = (lines[-1] + " " + word).strip()
        if d.textlength(c, font=f) <= width or not lines[-1]: lines[-1] = c
        else: lines.append(word)
    return lines

def layer():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); return im, ImageDraw.Draw(im)

def shadowed(im):
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(8))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sh.putalpha(a.point(lambda v: int(v*0.85)))
    sh.alpha_composite(im); return sh

def block(d, s, f, x, y, width, fill, gap):
    for ln in wrap(d, s, f, width):
        d.text((x, y), ln, font=f, fill=fill, anchor="ls"); y += gap
    return y

def ornament(d, x0, x1, y, mid=True):
    d.line((x0, y, x1, y), fill=(245, 200, 98, 150), width=2)
    cx = (x0+x1)//2 if mid else x0
    d.polygon([(cx-10, y), (cx, y-7), (cx+10, y), (cx, y+7)], fill=GOLD)

# top band: full shloka with its number
banner, d = layer()
d.rectangle((0, 0, W, TOP), fill=(7, 10, 27, 255))
tag = f"శ్లోకం {spec['shloka_no']}"; f = FB(34)
tw = d.textlength(tag, font=f)
d.rounded_rectangle((W/2-tw/2-30, 18, W/2+tw/2+30, 70), 26, outline=GOLD, width=2)
d.text((W/2, 45), tag, font=f, fill=GOLD, anchor="mm")
size = 54
while max(d.textlength(s, font=FS(size)) for s in spec["shloka"]) > W - 200: size -= 2
sh = [s.replace("॥", "||").replace("।", "|").replace("౧", "1") for s in spec["shloka"]]
for k, s in enumerate(sh): d.text((W/2, 115 + k*72), s, font=FS(size), fill=CREAM, anchor="mm")
ornament(d, 120, W-120, TOP-6)

cards = {}
names = [i for i in info if i.startswith("a")]
X, WIDTH = 100, 930
for i, l in info.items():
    im, d = layer()
    if i.startswith("a"):
        n = names.index(i) + 1
        d.text((X, 312), f"నామం {n}", font=FB(36), fill=GOLD, anchor="ls")
        size = 112
        while d.textlength(l["name"], font=FB(size)) > WIDTH: size -= 4
        d.text((X, 440), l["name"], font=FB(size), fill=GOLD, anchor="ls")
        d.text((X, 502), l["roman"].upper(), font=FC(34), fill=SOFT, anchor="ls")
        ornament(d, X, X+520, 535, False)
        y = block(d, l["te"], FT(50), X, 615, WIDTH, CREAM, 74)
        ornament(d, X, X+220, y - 30, False)
        y = block(d, l["en"], FE(31), X, y + 28, WIDTH, SOFT, 46)
        assert y < H + 10, f"{i} text runs off the screen: {y}"
    else:
        big = "విష్ణు సహస్రనామం" if i == "intro" else "ఓం నమో భగవతే\u200c వాసుదేవాయ"
        sub = "మొదటి శ్లోకం  •  నామాలు 1 – 9" if i == "intro" else "తరువాతి శ్లోకంలో కలుద్దాం"
        y = block(d, big, FB(96), X, 500, WIDTH, GOLD, 140)
        ornament(d, X, X+520, y - 60, False)
        y = block(d, sub, FT(52), X, y + 30, WIDTH, CREAM, 74)
        block(d, "Vishnu Sahasranama, shloka 1: names 1 to 9" if i == "intro" else "Hari Om. See you in the next shloka.", FE(31), X, y + 20, WIDTH, SOFT, 46)
    cards[i] = shadowed(im)

clip = lambda v: min(max(v, 0.0), 1.0)
def faded(l, a):
    if a >= 1: return l
    o = l.copy(); o.putalpha(l.getchannel("A").point(lambda v: int(v*a))); return o

rng = np.random.default_rng(3)
motes = [(rng.uniform(0, W), rng.uniform(TOP, H), rng.uniform(6, 16), int(rng.integers(2, 5)), rng.uniform(0, 6.3)) for _ in range(34)]
dot = Image.new("RGBA", (24, 24), (0, 0, 0, 0)); ImageDraw.Draw(dot).ellipse((8, 8, 16, 16), fill=(255, 214, 130, 255))
dot = dot.filter(ImageFilter.GaussianBlur(2.5)); DOTS = {s: dot.resize((s*5, s*5)) for s in range(2, 5)}

def frame(tt):
    k = max(j for j, it in enumerate(items) if it[1] <= tt)
    i, s, _, e = items[k]
    im = scene(i, (tt - s)/(e - s))
    mix = clip((tt - s)/0.7)
    if k and mix < 1:
        pi, ps, _, pe = items[k-1]
        im = Image.blend(scene(pi, (tt - ps)/(pe - ps)), im, mix)
    im = im.convert("RGBA")
    for x0, y0, sp, size, ph in motes:
        x = (x0 + 22*np.sin(tt*.3+ph)) % (W-30); y = TOP + ((y0 - TOP - sp*tt) % (H-TOP-30))
        im.alpha_composite(faded(DOTS[size], .3+.3*np.sin(tt*.9+ph)), (int(x), int(y)))
    end = items[k+1][1] if k+1 < len(items) else TOTAL
    im.alpha_composite(faded(cards[i], clip((tt - s - 0.2)/0.6) * (clip((end - tt)/0.35) if k+1 < len(items) else 1)))
    im.alpha_composite(banner)
    rgb = im.convert("RGB"); out = clip((TOTAL-tt)/1.5)
    return rgb if out >= 1 else Image.eval(rgb, lambda v: int(v*out))

os.makedirs("renders", exist_ok=True)
if len(sys.argv) > 1 and sys.argv[1] == "preview":
    for k, t in enumerate(sys.argv[2:]): frame(float(t)).save(f"renders/preview_{k}.jpg", quality=90)
    print("total", round(TOTAL, 1), [round(it[2], 1) for it in items]); sys.exit()
make_audio()
p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", "renders/mix.wav",
    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000",
    "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "renders/affirmation.mp4"], stdin=subprocess.PIPE)
for n in range(int(TOTAL*FPS)): p.stdin.write(frame(n/FPS).tobytes())
p.stdin.close(); assert p.wait() == 0
os.remove("renders/mix.wav")
