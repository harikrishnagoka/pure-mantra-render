"""1280x720 thumbnail: deity art + big benefit text. python thumbnail.py <video_dir> "LINE1" "LINE2" "HOOK" [image]"""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

VD = Path(sys.argv[1]).resolve()
cfg = json.loads((VD / "config.json").read_text(encoding="utf-8"))
l1, l2, hook = sys.argv[2], sys.argv[3], sys.argv[4]
img = sys.argv[5] if len(sys.argv) > 5 else cfg["images"][1]
FD = (VD / cfg["fonts_dir"]); W, H = 1280, 720
def F(n, s): return ImageFont.truetype(str(FD / n), s, layout_engine=ImageFont.Layout.RAQM)
bg = Image.open((VD / cfg["images_dir"]) / img).convert("RGB")
from PIL import ImageFilter
s = H / bg.height * 1.05; art = bg.resize((int(bg.width * s), int(bg.height * s)), Image.LANCZOS)
cover = art.resize((W, int(art.height * W / art.width))).crop((0, 0, W, H)).filter(ImageFilter.GaussianBlur(30))
bg = ImageEnhance.Brightness(cover).enhance(0.5)
dx = int(cfg.get("thumb_shift", 330))
mask = Image.new("L", art.size, 255); md = ImageDraw.Draw(mask)
for x in range(200): md.line([(x, 0), (x, art.height)], fill=int(255 * x / 200))
bg.paste(art, ((W - art.width) // 2 + dx, (H - art.height) // 2), mask)
bg = ImageEnhance.Color(ImageEnhance.Contrast(bg).enhance(1.12)).enhance(1.2)
grad = Image.new("L", (W, H)); gd = ImageDraw.Draw(grad)
for x in range(W): gd.line([(x, 0), (x, H)], fill=int(max(0, 230 - x * 0.36)))
bg.paste(Image.new("RGB", (W, H), (25, 6, 0)), (0, 0), grad)
d = ImageDraw.Draw(bg)
badge = f"{cfg.get('count', 108)}×"; bf = F("Montserrat-Bold.ttf", 62)
bw = max(260, int(d.textlength(badge, font=bf)) + 44)   # wider red box for "1008×"
d.rounded_rectangle([40, 36, 40 + bw, 112], 16, fill=(220, 40, 30))
d.text((62, 40), badge, font=bf, fill="white")
y = 140
for t, sz, col in ((l1, 92, (255, 214, 90)), (l2, 92, (255, 255, 255))):
    d.text((40, y), t, font=F("Montserrat-Bold.ttf", sz), fill=col, stroke_width=6, stroke_fill=(0, 0, 0)); y += sz + 16
dev = cfg.get("thumb_dev", cfg["mantra_dev"]); dsz = 78
while dsz > 40 and d.textlength(dev, font=F("DevanagariBold.ttf", dsz)) > W - 100: dsz -= 2   # long mantras shrink to fit
d.text((44, y + 10), dev, font=F("DevanagariBold.ttf", dsz), fill=(255, 200, 70), stroke_width=4, stroke_fill=(0, 0, 0))
bx = 40                                   # optional benefit chips above the hook: config "thumb_benefits"
for b in cfg.get("thumb_benefits", []):
    bf2 = F("Montserrat-Bold.ttf", 34); bw2 = d.textlength(b, font=bf2)
    d.rounded_rectangle([bx, H - 196, bx + bw2 + 36, H - 142], 27, fill=(25, 6, 0), outline=(255, 196, 40), width=3)
    d.text((bx + 18, H - 192), b, font=bf2, fill=(255, 230, 160)); bx += bw2 + 52
hw = d.textlength(hook, font=F("Montserrat-Bold.ttf", 42))
d.rounded_rectangle([40, H - 116, 80 + hw, H - 44], 14, fill=(255, 196, 40))
d.text((60, H - 110), hook, font=F("Montserrat-Bold.ttf", 42), fill=(40, 10, 0))
out = VD / "renders" / "thumbnail.jpg"; bg.save(out, quality=92); print(out)
