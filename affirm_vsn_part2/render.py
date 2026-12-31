"""python render.py [preview T1 T2 ...]"""
import json, os, subprocess, sys, wave, functools, multiprocessing
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, SR, TOP = 1920, 1080, 24, 48000, 232
spec = json.load(open("spec.json", encoding="utf-8"))
info = {l["id"]: l for l in spec["lines"]}
shl = spec["shlokas"]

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

FPS = 20
def timeline():
    items, t = [], 0.6
    for i, l in info.items():
        d = len(load(f"audio/{i}.wav")) / SR
        gap = 1.0 if l["kind"] == "shloka" else 0.6
        items.append((i, t - 0.3 if items else 0.0, t, t + d + (3.0 if i == "outro" else gap)))
        t += d + gap
    return items

def make_audio(items, total):
    n = int(total * SR); rng = np.random.default_rng(11); bells = []; at = 1.0
    while at < total - 6:
        bells.append((int(at*SR), float(rng.choice([523.25, 587.33, 659.25, 783.99, 880.0])))); at += rng.uniform(4, 7)
    out = np.zeros((n, 2), np.float32)
    for i, _, speak, _e in items:
        a = load(f"audio/{i}.wav"); s = int(speak*SR); m = min(len(a), n-s); out[s:s+m] += a[:m, None]
    for c0 in range(0, n, 60*SR):
        c1 = min(n, c0 + 60*SR); x = np.arange(c0, c1) / SR
        fade = np.clip(x/2, 0, 1) * np.clip((total-x)/3, 0, 1)
        for ch, det in ((0, -0.2), (1, 0.2)):
            pad = 0
            for k, (f, amp) in enumerate([(130.81, 1.0), (196.00, .6), (261.63, .4), (329.63, .2)]):
                pad = pad + amp*(0.7+0.3*np.sin(2*np.pi*x/(12+3*k)+k))*(np.sin(2*np.pi*(f+det)*x)+.18*np.sin(4*np.pi*(f+det)*x))*0.008
            out[c0:c1, ch] += (pad*fade).astype(np.float32)
    for s, f in bells:
        tt = np.arange(5*SR)/SR; note = (np.exp(-tt/1.3)*(1-np.exp(-tt/0.02))*np.sin(2*np.pi*f*tt)*0.009).astype(np.float32)
        m = min(len(note), n-s); out[s:s+m] += note[:m, None]
    out *= min(1.0, 0.89/float(np.abs(out).max()))
    with wave.open("renders/mix.wav", "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        for c0 in range(0, n, 60*SR): w.writeframes((out[c0:c0+60*SR]*32767).astype(np.int16).tobytes())

NAVY, CREAM, GOLD, SOFT = (9, 13, 34), (255, 246, 226, 255), (245, 200, 98, 255), (184, 197, 232, 255)
AH = H - TOP + 12
def art(name):
    im = Image.open(f"images/{name}.png").convert("RGB")
    mx, my = int(im.width*0.018), int(im.height*0.018)
    im = im.crop((mx, my, im.width-mx, im.height-my))
    return im.resize((round(im.width*AH/im.height), AH), Image.LANCZOS)
art = functools.lru_cache(None)(art)

# left edge fade of the painting into the navy page
def edge(w):
    ramp = np.clip((np.arange(w) - 40) / 620, 0, 1); ramp = ramp*ramp*(3-2*ramp)
    row = np.tile((ramp*255).astype(np.uint8), (AH, 1))
    top = np.clip(np.arange(AH)/70, 0, 1)[:, None]
    return Image.fromarray((row*top).astype(np.uint8), "L")
MASK = {}

def scene(i, p):
    a = art(picture(i)); w = a.width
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

IMGS = [f"a{k}" for k in range(1, 10)] + [f"p{k:02d}" for k in range(1, 13)]
FIXED = {77: "p06", 79: "a7", 102: "p03", 124: "a3", 126: "p07", 127: "p08", 142: "a1", 149: "p06", 152: "p09"}
def picture(i):
    l = info[i]
    if l["kind"] == "name": return FIXED.get(l["no"], IMGS[(l["no"] - 1) % len(IMGS)])
    if l["kind"] == "shloka": return ["intro", "p08", "p09", "a2", "p10", "a1", "p11", "a4", "p12", "a6", "a3", "a8", "p01", "p07", "a9", "p05"][l["sh"]]
    return {"w1": "intro", "w2": "p04", "w3": "p06", "w4": "p05", "w5": "p09"}.get(i, "a2")

@functools.lru_cache(None)
def banner(sh):
    im, d = layer(); d.rectangle((0, 0, W, TOP), fill=(7, 10, 27, 255))
    tag = "Vishnu Sahasranama Affirmations" if sh < 0 else f"శ్లోకం {sh+1}"
    f = FB(34); tw = d.textlength(tag, font=f)
    d.rounded_rectangle((W/2-tw/2-30, 18, W/2+tw/2+30, 70), 26, outline=GOLD, width=2)
    d.text((W/2, 45), tag, font=f, fill=GOLD, anchor="mm")
    k = sh if sh >= 0 else min(v["sh"] for v in info.values() if "sh" in v)
    s = [shl[k][0] + " |", shl[k][1] + f" || {k+1} ||"]
    size = 54
    while max(d.textlength(x, font=FS(size)) for x in s) > W - 200: size -= 2
    for j, x in enumerate(s): d.text((W/2, 115 + j*72), x, font=FS(size), fill=CREAM, anchor="mm")
    ornament(d, 120, W-120, TOP-6)
    return im

X, WIDTH = 100, 930
WHY_EN = {"w1": "w1"}
@functools.lru_cache(maxsize=4)
def card(i):
    l = info[i]; im, d = layer()
    if l["kind"] == "name":
        d.text((X, 312), f"నామం {l['no']}", font=FB(36), fill=GOLD, anchor="ls")
        size = 112
        while d.textlength(l["name"], font=FB(size)) > WIDTH: size -= 4
        d.text((X, 440), l["name"], font=FB(size), fill=GOLD, anchor="ls")
        d.text((X, 502), l["roman"].upper(), font=FC(34), fill=SOFT, anchor="ls")
        ornament(d, X, X+520, 535, False)
        y = block(d, l["te"], FT(50), X, 615, WIDTH, CREAM, 74)
        ornament(d, X, X+220, y - 30, False)
        y = block(d, l["en"], FE(31), X, y + 28, WIDTH, SOFT, 46)
        assert y < H + 10, f"{i} text runs off the screen: {y}"
    elif l["kind"] == "shloka":
        d.text((X, 340), f"శ్లోకం {l['sh']+1}", font=FB(96), fill=GOLD, anchor="ls")
        d.text((X, 415), f"నామాలు {l['from']} – {l['to']}", font=FB(44), fill=CREAM, anchor="ls")
        ornament(d, X, X+520, 455, False)
        ns = [v for v in info.values() if v["kind"] == "name" and v["sh"] == l["sh"]]
        rows = (len(ns)+1)//2
        for j, v in enumerate(ns):
            x = X + (j//rows)*480; y = 530 + (j % rows)*80; s = f"{v['no']}. {v['name']}"; size = 44
            while d.textlength(s, font=FT(size)) > 460: size -= 2
            d.text((x, y), s, font=FT(size), fill=CREAM, anchor="ls")
    elif l["kind"] == "why":
        y = block(d, "విష్ణు సహస్రనామ Affirmations", FB(58), X, 340, WIDTH, GOLD, 82)
        ornament(d, X, X+520, y - 30, False)
        y = block(d, l["te"], FB(72), X, y + 90, WIDTH, CREAM, 108)
        block(d, l["en"], FE(38), X, y + 20, WIDTH, SOFT, 56)
    else:
        y = block(d, "ఓం నమో భగవతే వాసుదేవాయ", FB(90), X, 480, WIDTH, GOLD, 134)
        ornament(d, X, X+520, y - 60, False)
        y = block(d, "తరువాతి భాగంలో కలుద్దాం", FT(52), X, y + 30, WIDTH, CREAM, 74)
        block(d, "Hari Om. See you in Part 3.", FE(31), X, y + 20, WIDTH, SOFT, 46)
    return shadowed(im)

clip = lambda v: min(max(v, 0.0), 1.0)
def faded(l, a):
    if a >= 1: return l
    o = l.copy(); o.putalpha(l.getchannel("A").point(lambda v: int(v*a))); return o
rng = np.random.default_rng(3)
motes = [(rng.uniform(0, W), rng.uniform(TOP, H), rng.uniform(6, 16), int(rng.integers(2, 5)), rng.uniform(0, 6.3)) for _ in range(34)]
dot = Image.new("RGBA", (24, 24), (0, 0, 0, 0)); ImageDraw.Draw(dot).ellipse((8, 8, 16, 16), fill=(255, 214, 130, 255))
dot = dot.filter(ImageFilter.GaussianBlur(2.5)); DOTS = {s: dot.resize((s*5, s*5)) for s in range(2, 5)}

def frame(tt, items, total):
    k = max(j for j, it in enumerate(items) if it[1] <= tt)
    i, s, _, e = items[k]
    im = scene(i, (tt - s)/(e - s)); mix = clip((tt - s)/0.6)
    if k and mix < 1:
        pi, ps, _, pe = items[k-1]
        im = Image.blend(scene(pi, (tt - ps)/(pe - ps)), im, mix)
    im = im.convert("RGBA")
    for x0, y0, sp, size, ph in motes:
        x = (x0 + 22*np.sin(tt*.3+ph)) % (W-30); y = TOP + ((y0 - TOP - sp*tt) % (H-TOP-30))
        im.alpha_composite(faded(DOTS[size], .3+.3*np.sin(tt*.9+ph)), (int(x), int(y)))
    end = items[k+1][1] if k+1 < len(items) else total
    im.alpha_composite(faded(card(i), clip((tt - s - 0.15)/0.5) * (clip((end - tt)/0.3) if k+1 < len(items) else 1)))
    im.alpha_composite(banner(info[i].get("sh", -1)))
    rgb = im.convert("RGB"); out = clip((total-tt)/1.5)
    return rgb if out >= 1 else Image.eval(rgb, lambda v: int(v*out))

def chunk(job):
    n, first, last, items, total = job
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-pix_fmt", "yuv420p", "-threads", "1", f"renders/part{n:03d}.mp4"], stdin=subprocess.PIPE)
    for f in range(first, last): p.stdin.write(frame(f/FPS, items, total).tobytes())
    p.stdin.close(); assert p.wait() == 0
    print("chunk", n, flush=True)

def thumbnail():
    im = scene("n149", 0).convert("RGBA"); layer_, d = layer()
    d.text((70, 250), "VISHNU SAHASRANAMA", font=FC(78), fill=CREAM, anchor="ls")
    d.text((64, 440), "AFFIRMATIONS", font=FE(124), fill=GOLD, anchor="ls")
    d.text((70, 610), "విష్ణు సహస్రనామం", font=FB(104), fill=CREAM, anchor="ls")
    d.rounded_rectangle((64, 720, 960, 850), 30, fill=(245, 200, 98, 255))
    d.text((512, 785), "PART 2 • NAMES 75-152", font=FE(52), fill=NAVY + (255,), anchor="mm")
    im.alpha_composite(shadowed(layer_)); im.convert("RGB").resize((1280, 720), Image.LANCZOS).save("renders/thumbnail.jpg", quality=92)

if __name__ == "__main__":
    os.makedirs("renders", exist_ok=True)
    if sys.argv[1:] == ["thumb"]: thumbnail(); sys.exit()
    items = timeline(); total = items[-1][3]
    print("minutes", round(total/60, 2), flush=True)
    assert total < 30*60, "longer than 30 minutes"
    if sys.argv[1:2] == ["preview"]:
        ids = [it[0] for it in items]
        for k, i in enumerate(sys.argv[2:]):
            it = items[ids.index(i)]; frame((it[1]+it[3])/2, items, total).save(f"renders/preview_{k}.jpg", quality=90)
        sys.exit()
    for i in info: assert card(i)   # every card must fit before the long render starts
    json.dump([{"id": it[0], "start": round(it[1], 2)} for it in items], open("renders/timeline.json", "w"))
    make_audio(items, total)
    frames = int(total*FPS); step = 40*FPS
    jobs = [(n, f, min(f+step, frames), items, total) for n, f in enumerate(range(0, frames, step))]
    with multiprocessing.Pool(os.cpu_count()) as pool: pool.map(chunk, jobs, 1)
    open("renders/parts.txt", "w").write("".join(f"file 'part{j[0]:03d}.mp4'\n" for j in jobs))
    subprocess.check_call(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "renders/parts.txt", "-i", "renders/mix.wav", "-c:v", "copy",
        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", "renders/affirmation.mp4"])
    for j in jobs: os.remove(f"renders/part{j[0]:03d}.mp4")
    os.remove("renders/mix.wav")
