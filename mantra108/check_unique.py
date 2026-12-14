"""Pure Mantra: check that a video is its own video, not the daily template again (YouTube repetitive-content rule).

Run: python check_unique.py <video_dir>      (render_video.py runs it before every full render)
Exit code 1 = problems that must be fixed. Warnings don't stop the render.

Must have (config.json):
  meaning      - what the mantra says, in plain English
  story        - 4 to 6 panels [{"head": ..., "text": ...}]: word-by-word meaning, the deity's story, when/why it is chanted
  short_story  - the Short's opening line, taken from this mantra's story (not "Chant with me")
  images       - at least 5 pictures made for THIS mantra; none may be a copy of another video's picture
Warned (should differ from every other video): badge, outro_title, short_story, story heads, thumb_dev.
"""
import hashlib, json, sys
from pathlib import Path
from PIL import Image

VD = Path(sys.argv[1]).resolve()
ROOT = VD.parent
cfg = json.loads((VD / "config.json").read_text(encoding="utf-8"))
bad, warn = [], []


def ahash(p):            # 16x16 average hash: catches the same picture re-saved, resized or re-cropped slightly
    im = Image.open(p).convert("L").resize((16, 16))
    px = list(im.getdata()); m = sum(px) / len(px)
    return int("".join("1" if v > m else "0" for v in px), 2)


def near(a, b): return bin(a ^ b).count("1") <= 20


story = cfg.get("story") or []
if not cfg.get("meaning"): bad.append("no 'meaning'")
if not 4 <= len(story) <= 6: bad.append(f"'story' needs 4-6 panels (has {len(story)})")
for i, s in enumerate(story):
    if not s.get("head") or len(s.get("text", "")) < 40: bad.append(f"story panel {i + 1} needs a head and 40+ characters of text")
if not cfg.get("short_story"): bad.append("no 'short_story' (the Short's opening line from this mantra's story)")
elif cfg["short_story"].strip().lower() in ("chant with me", "chant with me 🙏"): bad.append("'short_story' is the generic 'Chant with me'")
imgs = cfg.get("images", [])
if len(imgs) < 5: bad.append(f"needs at least 5 pictures made for this mantra (has {len(imgs)})")

mine = {}
for n in imgs:
    p = VD / cfg.get("images_dir", "images") / n
    if p.exists(): mine[n] = (hashlib.md5(p.read_bytes()).hexdigest(), ahash(p))
    else: bad.append(f"missing picture {n}")

for other in sorted(ROOT.iterdir()):
    oc = other / "config.json"
    if other == VD or not oc.exists(): continue
    try: o = json.loads(oc.read_text(encoding="utf-8"))
    except Exception: continue
    # 1008 / remake folders of the SAME mantra (e.g. 02 and 02b) may share pictures and text
    if o.get("mantra_tr", "").strip().lower() == cfg.get("mantra_tr", "").strip().lower(): continue
    for n in o.get("images", []):
        p = other / o.get("images_dir", "images") / n
        if not p.exists(): continue
        h = (hashlib.md5(p.read_bytes()).hexdigest(), ahash(p))
        for m, hm in mine.items():
            if hm[0] == h[0] or near(hm[1], h[1]):
                bad.append(f"picture {m} looks like {other.name}/{n}: make new art for this mantra")
    for key in ("badge", "outro_title", "short_story", "thumb_dev"):
        if cfg.get(key) and cfg.get(key) == o.get(key): warn.append(f"'{key}' is the same as {other.name}: \"{cfg[key]}\"")
    heads = {s.get("head", "").lower() for s in o.get("story", [])}
    for s in story:
        if s.get("head", "").lower() in heads: warn.append(f"story head \"{s['head']}\" is also used in {other.name}")

for w in warn: print("WARN:", w)
for b in bad: print("FIX: ", b)
print("unique check:", "OK" if not bad else f"{len(bad)} problem(s)")
sys.exit(1 if bad else 0)
