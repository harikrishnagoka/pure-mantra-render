"""Short-mantra chant takes with Vagdhenu run locally (GPU on Colab/Kaggle, CPU on the PC).
Run: python vagdhenu_takes.py <video_dir> "<mantra in Devanagari>" [n_takes=6] [meter=auto]
Needs the Vagdhenu repo (VAGDHENU_DIR, default C:\\Claude\\vagdhenu or /content/vagdhenu) and its deps.
Writes <video_dir>/audio/vag_take{1..n}.wav, one seed per take (seeds differ -> natural variation)."""
import json, os, sys, time
from pathlib import Path

VD = Path(sys.argv[1]).resolve(); TEXT = sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 6
METER = sys.argv[4] if len(sys.argv) > 4 else "auto"
default_dir = r"C:\Claude\vagdhenu" if os.name == "nt" else "/content/vagdhenu"
VAG = Path(os.environ.get("VAGDHENU_DIR", default_dir))
sys.path.insert(0, str(VAG / "src")); sys.path.insert(0, str(VAG / "BigVGAN"))
OUT = VD / "audio"; OUT.mkdir(parents=True, exist_ok=True)
os.chdir(VAG)

import numpy as np, soundfile as sf, torch
import torchaudio
def _sf_load(path, *a, **k):          # newer torchaudio needs torchcodec for load(); use soundfile instead
    d, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return torch.from_numpy(d.T.copy()), sr
torchaudio.load = _sf_load
from huggingface_hub import hf_hub_download
from render_core import Renderer, detect_meter_key

dev = "cuda" if torch.cuda.is_available() else "cpu"
if dev == "cpu":
    torch.set_num_threads(os.cpu_count() or 4)
BANK = VAG / "src" / "reference_bank" / "bank.json"
bank = json.load(open(BANK, encoding="utf-8"))
ALIAS = {}
for k, v in bank.items():
    if k.startswith("_") or not isinstance(v, dict) or "wav" not in v:
        continue
    ALIAS[k.lower()] = k; ALIAS[v["wav"].replace(".wav", "").lower()] = k
FALLBACK = "vasantatilakā" if "vasantatilakā" in ALIAS.values() else sorted(ALIAS.values())[0]
if METER == "auto":
    used = ALIAS.get((detect_meter_key(TEXT) or "").lower(), FALLBACK)
else:
    used = ALIAS.get(METER.lower(), METER)

voice = hf_hub_download("prathoshap/vagdhenu", "voice_steer_ema_2026-06-17.pt")
voc = hf_hub_download("prathoshap/vagdhenu", "voc_bigvgan_EMA_2026-06-11.pth")
vocab = VAG / "src" / "reference_bank" / "vocab.txt"
NFE = int(os.environ.get("VAG_NFE", "64" if dev == "cuda" else "32"))
r = Renderer(voice, voc, str(BANK), device=dev, vocab_file=str(vocab) if vocab.exists() else None, nfe=NFE)
print(f"device={dev} meter={used} nfe={NFE}", flush=True)

for i in range(1, N + 1):
    dst = OUT / f"vag_take{i}.wav"
    if dst.exists() and dst.stat().st_size > 20000:
        print("skip", dst.name); continue
    t0 = time.time()
    sr, audio = r.render_one(TEXT, used, seed=100 + i * 37)
    sf.write(dst, np.asarray(audio, dtype=np.float32), sr)
    print(f"ok {dst.name} {len(audio)/sr:.1f}s audio in {time.time()-t0:.0f}s", flush=True)
