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

def frame(k, card=False):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = Image.new("L", (1, H))
    for y in range(H):
        g.putpixel((0, y), int(max(max(0, (y - 1150) / 770), max(0, (420 - y) / 420)) * 210))
    im.paste((10, 4, 0, 255), (0, 0), g.resize((W, H)))
    d = ImageDraw.Draw(im)
    hook = cfg.get("short_story") or cfg.get("short_hook", "Chant with me")
    hl = [l for l in hook.replace("🙏", "").strip().split("|")]          # "|" splits a long story line in two
    for j, t in enumerate(hl[:2]): ct(d, 110 + 82 * j, t.strip(), F("Montserrat-Bold.ttf", 62), CREAM, 5)
    ct(d, 110 + 82 * min(2, len(hl)) + 12, cfg.get("title_tr", cfg["mantra_tr"]).upper(), F("Cinzel.ttf", 56), GOLD, 4)
    if card:
        ct(d, 1250, f"Full {NC} chants", F("Montserrat-Bold.ttf", 84), GOLD, 5)
        ct(d, 1360, "with counter on the channel", F("Montserrat-SemiBold.ttf", 52), CREAM, 4)
        ct(d, 1460, "▶  Watch on Pure Mantra", F("Montserrat-Bold.ttf", 56), SAFF, 4)
    else:
        cx, cy, r = W // 2, 1290, 120
        d.ellipse([cx - r - 14, cy - r - 14, cx + r + 14, cy + r + 14], fill=(15, 6, 0, 170))
        d.arc([cx - r, cy - r, cx + r, cy + r], 0, 360, fill=(255, 255, 255, 60), width=13)
        if k: d.arc([cx - r, cy - r, cx + r, cy + r], -90, -90 + 360 * k / NC, fill=SAFF + (255,), width=13)
        fn = F("Montserrat-Bold.ttf", 110); s = str(k)
        d.text((cx - d.textlength(s, font=fn) / 2, cy - 84), s, font=fn, fill=CREAM)
        fo = F("Montserrat-SemiBold.ttf", 28); d.text((cx - d.textlength(f"of {NC}", font=fo) / 2, cy + 36), f"of {NC}", font=fo, fill=GOLD)
        if "\n" in cfg["mantra_dev"]:  # two-line verse
            for i, t in enumerate(cfg["mantra_dev"].split("\n")[:2]): ct(d, 1446 + 78 * i, t, F("DevanagariBold.ttf", 62), GOLD, 5)
            for i, t in enumerate(cfg["mantra_te"].split("\n")[:2]): ct(d, 1612 + 62 * i, t, F("", 42, TE), (255, 228, 170))
        else:
            ct(d, 1460, cfg["mantra_dev"], F("DevanagariBold.ttf", 104), GOLD, 5)
            ct(d, 1610, cfg["mantra_te"], F("", 60, TE), (255, 228, 170))
        ct(d, 1740, cfg["meaning"], F("Montserrat-SemiBold.ttf", 30), (230, 210, 175), 2)
        ct(d, 1800, f"Full {NC} with counter  ▶  Pure Mantra", F("Montserrat-Bold.ttf", 38), SAFF, 3)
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
vf = (f"[0:v]scale=-2:{int(H * 1.08)},crop={W}:{H}:x='(iw-{W})/2+40*sin(t/6)':y='(ih-{H})/2',fps=30,format=yuv420p[bg];"
      f"[1:v]format=rgba[ov];[bg][ov]overlay=0:0:format=auto,format=yuv420p[v];"
      f"[2:a]atrim={T0:.3f}:{END:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04,afade=t=out:st={TOTAL - 0.08:.3f}:d=0.08[a]")
out = OUT / f"{cfg['out_name']}_short.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(img), "-f", "concat", "-safe", "0", "-i", str(WORK / "short.ffconcat"),
                "-i", str(WORK / "mix.wav"), "-filter_complex", vf, "-map", "[v]", "-map", "[a]", "-t", f"{TOTAL:.3f}",
                *venc(21, 3), "-c:a", "aac", "-b:a", "160k",
                "-movflags", "+faststart", str(out)], check=True)
print("done", out, round(TOTAL, 1), "s")
