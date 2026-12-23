"""Mantra 108 Factory - vertical Short (1080x1920) from the first K counts of the full mix.
Run: python make_short.py <video_dir> [K=6]  -> renders/<out_name>_short.mp4
The Short opens on this video's own story line ("short_story" in config.json, e.g. "The Devi who rides into battle
on a horse"), not a generic "Chant with me", so each Short reads as its own video even with the sound off."""
import json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

VD = Path(sys.argv[1]).resolve(); K = int(sys.argv[2]) if len(sys.argv) > 2 else 6
cfg = json.loads((VD / "config.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(Path(__file__).resolve().parent)); from platform_utils import work_dir, telugu_font, venc
NC = cfg.get("count", 108)   # 1008 videos: the Short points to the full 1008
WORK, OUT = work_dir(VD, cfg), VD / "renders"; OV = WORK / "short_ov"; OV.mkdir(exist_ok=True)
tl = json.loads((WORK / "timeline.json").read_text()); st = tl["starts"]
line = st[1] - st[0]
T0 = max(0.0, st[0] - 0.12)             # start right on the first chant (no music intro) so the Short loops
END = st[K] - 0.12 if K < len(st) else st[K - 1] + line   # cut just before chant K+1 -> seamless loop
TOTAL = END - T0
W, H = 1080, 1920
FD = (VD / cfg["fonts_dir"]); TE = telugu_font()
def F(n, s, p=None): return ImageFont.truetype(str(p or FD / n), s, layout_engine=ImageFont.Layout.RAQM)
GOLD, CREAM, SAFF = (255, 210, 110), (248, 238, 218), (255, 150, 40)
def ct(d, y, t, f, fill, sw=4):
    w = d.textlength(t, font=f)
    if w > W - 70:                      # shrink long lines (e.g. long mantras) to fit the 1080 px width
        f = ImageFont.truetype(f.path, int(f.size * (W - 70) / w), layout_engine=ImageFont.Layout.RAQM)
    d.text(((W - d.textlength(t, font=f)) / 2, y), t, font=f, fill=fill, stroke_width=sw, stroke_fill=(20, 8, 0))

SAFE_L, SAFE_R, SAFE_B = 60, 880, 1420   # YouTube Shorts: buttons cover x > 880 from y 1020 down, title/channel cover y > 1420
def fit(d, lines, f, width):             # one size for all lines so a verse reads as one block
    w = max(d.textlength(t, font=f) for t in lines)
    return f if w <= width else ImageFont.truetype(f.path, int(f.size * width / w), layout_engine=ImageFont.Layout.RAQM)
def halves(d, txt, f):                   # split a verse line at the word break nearest its middle
    ws = txt.split()
    if len(ws) < 2: return [txt]
    i = min(range(1, len(ws)), key=lambda n: abs(d.textlength(" ".join(ws[:n]), font=f) - d.textlength(" ".join(ws[n:]), font=f)))
    return [" ".join(ws[:i]), " ".join(ws[i:])]
def block(d, y, lines, f, fill, lh, sw=4):
    f = fit(d, lines, f, SAFE_R - SAFE_L)
    for t in lines: d.text((SAFE_L, y), t, font=f, fill=fill, stroke_width=sw, stroke_fill=(20, 8, 0)); y += int(f.size * lh)
    return y

def frame(k, card=False):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))
    for y in range(H):
        g.putpixel((0, y), int(max(min(1, max(0, (y - 700) / 330)), max(0, (440 - y) / 440)) * 215))
    im.paste((10, 4, 0, 255), (0, 0), g.resize((W, H)))
    d = ImageDraw.Draw(im)
    hook = cfg.get("short_story") or cfg.get("short_hook", "Chant with me")
    hl = [l.strip() for l in hook.replace("🙏", "").strip().split("|")][:2]     # "|" splits a long story line in two
    fh = fit(d, hl, F("Montserrat-Bold.ttf", 66), W - 160)
    for j, t in enumerate(hl): ct(d, 112 + 84 * j, t, fh, CREAM, 5)
    ct(d, 112 + 84 * len(hl) + 12, cfg.get("title_tr", cfg["mantra_tr"]).upper(), fit(d, [cfg.get("title_tr", cfg["mantra_tr"]).upper()], F("Montserrat-Bold.ttf", 48), W - 160), GOLD, 5)
    # counter row, then the mantra, all inside the safe area
    r = 66; cx, cy = SAFE_L + r + 8, 900
    d.ellipse([cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8], fill=(15, 6, 0, 190))
    d.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, fill=(255, 255, 255, 70), width=9)
    if k: d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + max(4, 360 * k / NC), fill=SAFF + (255,), width=9)
    fn = F("Montserrat-Bold.ttf", 72); d.text((cx - d.textlength(str(k), font=fn) / 2, cy - 46), str(k), font=fn, fill=CREAM)
    d.text((cx + r + 32, cy - 48), f"of {NC} chants", font=F("Montserrat-Bold.ttf", 44), fill=GOLD, stroke_width=3, stroke_fill=(20, 8, 0))
    d.text((cx + r + 32, cy + 8), "Full video on Pure Mantra", font=F("Montserrat-SemiBold.ttf", 34), fill=CREAM, stroke_width=3, stroke_fill=(20, 8, 0))
    fd, ft = F("DevanagariBold.ttf", 104), F("", 60, TE); y = 990
    two = cfg["mantra_dev"].split("\n")[:2]; tel = cfg["mantra_te"].split("\n")[:2]
    if len(two) == 2 and max(d.textlength(t, font=F("DevanagariBold.ttf", 64)) for t in two) > SAFE_R - SAFE_L:   # long verse: four short lines each
        y = block(d, y, sum((halves(d, t, fd) for t in two), []), F("DevanagariBold.ttf", 45), GOLD, 1.24)
        y = block(d, y + 4, sum((halves(d, t, ft) for t in tel), []), F("", 35, TE), (255, 228, 170), 1.32, 3)
    else:
        n2 = len(two) == 2
        y = block(d, y, two, F("DevanagariBold.ttf", 78) if n2 else fd, GOLD, 1.24 if n2 else 1.34, 5)
        y = block(d, y, tel, F("", 48, TE) if n2 else ft, (255, 228, 170), 1.4)
        ws, cur, rows, fm = cfg["meaning"].split(), "", [], F("Montserrat-SemiBold.ttf", 34)
        for w_ in ws:
            t = (cur + " " + w_).strip()
            if d.textlength(t, font=fm) <= SAFE_R - SAFE_L: cur = t
            else: rows.append(cur); cur = w_
        y = block(d, y + 10, (rows + [cur])[:3], fm, (235, 218, 188), 1.25, 3)
    if y > SAFE_B: sys.exit(f"Short text runs to y {y}, below the safe line {SAFE_B}")
    return im

ents = []
for k in range(1, K + 1):                # count k shows from the start of chant k
    p = OV / f"s{k}.png"; frame(k).save(p); ents.append((p, 0.0 if k == 1 else st[k - 1] - T0 - 0.1))
with open(WORK / "short.ffconcat", "w", encoding="utf-8") as f:
    f.write("ffconcat version 1.0\n")
    for i, (p, s) in enumerate(ents):
        e = ents[i + 1][1] if i + 1 < len(ents) else TOTAL
        f.write(f"file '{p.as_posix()}'\nduration {e - s:.3f}\n")
    f.write(f"file '{ents[-1][0].as_posix()}'\n")
img = (VD / cfg["images_dir"]) / cfg.get("short_image", cfg["images"][0])
FX = float(cfg.get("short_focus", 0.5))      # where the main figure stands in the picture (0 left ... 1 right)
vf = (f"[0:v]scale=-2:{int(H * 1.08)},crop={W}:{H}:x='min(iw-{W},max(0,iw*{FX}-{W}/2+40*sin(t/6)))':y='(ih-{H})/2',fps=30,format=yuv420p[bg];"
      f"[1:v]format=rgba[ov];[bg][ov]overlay=0:0:format=auto,format=yuv420p[v];"
      f"[2:a]atrim={T0:.3f}:{END:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04,afade=t=out:st={TOTAL - 0.08:.3f}:d=0.08[a]")
out = OUT / f"{cfg['out_name']}_short.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(img), "-f", "concat", "-safe", "0", "-i", str(WORK / "short.ffconcat"),
                "-i", str(WORK / "mix.wav"), "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.3f}",
                *venc(21, 3), "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", str(out)], check=True)
print("done", out, round(TOTAL, 1), "s")
