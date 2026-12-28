import subprocess
from PIL import Image, ImageDraw, ImageFont
def path(family, style=""):
    out = subprocess.check_output(["fc-match", "-f", "%{file}|%{family}", family + style]).decode().split("|")
    assert family.replace(" ", "").lower() in out[1].replace(" ", "").lower(), (family, out)
    return out[0]
def font(p, size, weight=None):
    f = ImageFont.truetype(p, size)
    if weight:
        try: f.set_variation_by_name(weight)
        except Exception: pass
    return f
OPT = [("A", "Noto Serif Telugu"), ("B", "Noto Sans Telugu"), ("C", "Sree Krushnadevaraya"), ("D", "Suranna")]
W, H = 1920, 2160
im = Image.new("RGB", (W, H), (9, 13, 34)); d = ImageDraw.Draw(im)
for k, (tag, fam) in enumerate(OPT):
    y = k * 540; p = path(fam)
    d.line((60, y + 4, W - 60, y + 4), fill=(245, 200, 98), width=3)
    d.text((60, y + 40), f"{tag}  -  {fam}", font=ImageFont.truetype(path("DejaVu Sans"), 34), fill=(184, 197, 232))
    d.text((960, y + 140), "విశ్వం విష్ణుర్వషట్కారో భూతభవ్యభవత్ప్రభుః |", font=font(p, 62, b"SemiBold"), fill=(255, 246, 226), anchor="mm")
    d.text((960, y + 230), "భూతకృద్భూతభృద్భావో భూతాత్మా భూతభావనః || 1 ||", font=font(p, 62, b"SemiBold"), fill=(255, 246, 226), anchor="mm")
    d.text((100, y + 350), "విష్ణుః", font=font(p, 108, b"Bold"), fill=(245, 200, 98), anchor="ls")
    d.text((520, y + 320), "ఆయన అన్నింటిలోనూ వ్యాపించి ఉన్నాడు, మీలో కూడా ఉన్నాడు.", font=font(p, 48, b"Regular"), fill=(255, 246, 226), anchor="ls")
    d.text((520, y + 400), "ఒంటరిగా అనిపించిన క్షణంలో, మీరు ఒంటరి కాదని గుర్తు చేసుకోండి.", font=font(p, 48, b"Regular"), fill=(255, 246, 226), anchor="ls")
    d.text((520, y + 480), "He pervades everything, and He is within you too.", font=font(path("DejaVu Serif"), 34), fill=(184, 197, 232), anchor="ls")
im.save("fontsheet/sheet.jpg", quality=92)
