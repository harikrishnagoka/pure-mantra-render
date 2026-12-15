"""Mantra 108 Factory - audio stage.
Input : <video_dir>/config.json  (vocal stem + bed stems from Flow Music "Split stems")
Output: <video_dir>/work/{lines/*.wav, voice.wav, bed.wav, mix.wav, timeline.json}

1. Finds every sung line in the vocal stem (energy gaps + estimated line period).
2. Scores lines by similarity to each other -> keeps the most typical takes of the mantra
   (drops variant lines such as 'Gangadhara Shiva Shankara' or chorus echoes).
3. Lays out N repetitions (default 108) = line + breathing gap, rotating takes,
   temple bell after every 27th count, over the song's own instrumental stems looped.
Run with: C:\\Claude\\vagdhenu\\.venv\\Scripts\\python.exe make_audio.py <video_dir>
"""
import json, subprocess, sys
from pathlib import Path
import numpy as np, soundfile as sf

VD = Path(sys.argv[1]).resolve()
cfg = json.loads((VD / "config.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(Path(__file__).resolve().parent)); from platform_utils import work_dir
WORK = work_dir(VD, cfg)   # long (1008) videos: work_dir on a local disk, not Drive (MANTRA_WORK_ROOT on Colab)
(WORK / "lines").mkdir(parents=True, exist_ok=True)
SR = 44100

def load(p):
    tmp = WORK / (Path(p).stem + "_44k.wav")
    if not tmp.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(VD / p), "-ac", "2", "-ar", str(SR), str(tmp)], check=True)
    x, _ = sf.read(tmp, dtype="float32", always_2d=True)
    return x

def trim_take(x, thr_db=-40):
    """cut leading/trailing silence of a single-take file, add short fades"""
    m = x.mean(1); hop = int(SR * 0.01)
    e = 20 * np.log10(np.sqrt(np.convolve(m ** 2, np.ones(hop) / hop, "same")[::hop] + 1e-12))
    v = np.where(e > e.max() + thr_db + 20)[0]
    s0 = max(0, (v[0] - 3) * hop); s1 = min(len(x), (v[-1] + 8) * hop)
    seg = x[s0:s1].copy(); f = int(0.02 * SR)
    seg[:f] *= np.linspace(0, 1, f)[:, None]; seg[-f * 3:] *= np.linspace(1, 0, f * 3)[:, None]
    return seg

if cfg.get("take_files"):   # ready-made single takes (e.g. Vagdhenu vag_take*.wav), no Flow stems
    takes = []
    for n_, p_ in enumerate(cfg["take_files"]):
        seg = trim_take(load(p_)); peak = np.abs(seg).max() + 1e-9
        seg *= 0.5 / peak                      # equal loudness across takes
        sf.write(WORK / "lines" / f"take{n_}.wav", seg, SR); takes.append(seg)
    lines = [(0.0, round(len(t) / SR, 3)) for t in takes]; pick = list(range(len(takes)))
    P = round(float(np.mean([len(t) for t in takes])) / SR, 3)
    print("take files", len(takes), "mean", P, "s")
else:
    voc = load(cfg["vocal_stem"])
    mono = voc.mean(1)
    HOP = int(SR * 0.01)
    env = np.sqrt(np.convolve(mono ** 2, np.ones(HOP) / HOP, "same")[::HOP] + 1e-12)
    db = 20 * np.log10(env)

    # ---- voiced regions ----
    thr = cfg.get("silence_db", -32)
    on = db > thr
    regions, i = [], 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and (on[j] or (j + 15 < len(on) and on[j:j + 15].any())):
                j += 1
            if j - i > 80:
                regions.append((i, j))
            i = j
        else:
            i += 1

    P = cfg.get("line_sec")  # optional manual period
    if not P:  # autocorrelation of envelope in voiced span
        a = db[regions[0][0]:regions[-1][1]].copy(); a = np.clip(a - thr, 0, None); a -= a.mean()
        ac = np.correlate(a, a, "full")[len(a) - 1:]
        lo, hi = 200, 900  # 2..9 s
        P = (lo + int(np.argmax(ac[lo:hi]))) / 100
        # prefer the shorter sub-period if it is also strong (2 lines per phrase)
        half = int(P * 50)
        if 200 <= half and ac[half - 20:half + 20].max() > 0.6 * ac[int(P * 100)]:
            P = (half - 20 + int(np.argmax(ac[half - 20:half + 20]))) / 100
    print("line period", P, "s; regions", len(regions))

    # ---- split regions into lines at local energy minima ----
    lines = []
    for a, b in regions:
        L = (b - a) / 100
        n = max(1, round(L / P))
        cuts = [a]
        for k in range(1, n):
            c = a + int(k * (b - a) / n)
            w = db[c - 40:c + 40]
            cuts.append(c - 40 + int(np.argmin(w)))
        cuts.append(b)
        for s, e in zip(cuts[:-1], cuts[1:]):
            d = (e - s) / 100
            if 0.75 * P <= d <= 1.3 * P:
                lines.append((s / 100, e / 100))
    print("candidate lines", len(lines))

    # ---- similarity features (log band energies, time-normalised) ----
    def feat(s, e):
        x = mono[int(s * SR):int(e * SR)]
        n = 2048; hop = 512
        fr = [np.abs(np.fft.rfft(x[k:k + n] * np.hanning(n))) for k in range(0, len(x) - n, hop)]
        S = np.array(fr)[:, :400]  # up to ~8.6 kHz
        bands = np.log(S.reshape(len(S), 40, 10).mean(2) + 1e-6)
        idx = np.linspace(0, len(bands) - 1, 48).astype(int)
        f = bands[idx].ravel(); f -= f.mean(); f /= (f.std() + 1e-9)
        return f
    if cfg.get("manual_takes") and len(lines) < 2:   # auto-scoring needs 2+ candidates; manual takes win anyway
        lines = [tuple(x) for x in cfg["manual_takes"]]
    F = np.array([feat(s, e) for s, e in lines])
    C = F @ F.T / F.shape[1]
    cent = (C.sum(1) - 1) / (len(lines) - 1)
    order = np.argsort(-cent)
    for r in order:
        print(f"  line {lines[r][0]:7.2f}-{lines[r][1]:7.2f}  centrality {cent[r]:.3f}")
    K = cfg.get("takes", 4)
    med = np.median(cent)
    pick = [int(r) for r in order[:K] if cent[r] >= med]
    if cfg.get("manual_takes"):  # [[start,end],...] verified by ear / ASR
        lines = [tuple(x) for x in cfg["manual_takes"]]; pick = list(range(len(lines)))
    print("picked", [lines[r] for r in pick])

    takes = []
    for n_, r in enumerate(pick):
        s, e = lines[r]
        seg = voc[int((s - 0.03) * SR):int((e + 0.05) * SR)].copy()
        f = int(0.025 * SR)
        seg[:f] *= np.linspace(0, 1, f)[:, None]; seg[-f * 3:] *= np.linspace(1, 0, f * 3)[:, None]
        sf.write(WORK / "lines" / f"take{n_}.wav", seg, SR)
        takes.append(seg)

# ---- layout ----
N = cfg.get("count", 108)
GAP = cfg.get("gap_sec", 1.6)
INTRO = cfg.get("intro_sec", 8.0)
OUTRO = cfg.get("outro_sec", 10.0)
starts, t = [], INTRO
for k in range(N):
    starts.append(round(t, 3))
    t += len(takes[k % len(takes)]) / SR + GAP
total = t - GAP + OUTRO
TL = [len(takes[k % len(takes)]) for k in range(N)]
NS = int(total * SR) + SR

# temple bell (synthetic, inharmonic partials) at start + after every `bell_every` counts (27 for 108, 108 for 1008)
def bell(dur=4.0, f0=523.0):
    tt = np.arange(int(dur * SR)) / SR
    parts = [(1.0, 1, 1.6), (0.6, 2.76, 1.2), (0.4, 5.4, 0.8), (0.25, 8.93, 0.5), (0.5, 0.5, 2.2)]
    y = sum(a * np.sin(2 * np.pi * f0 * m * tt) * np.exp(-tt / d) for a, m, d in parts)
    y *= np.minimum(1, tt / 0.004)
    return (0.18 * y / np.abs(y).max()).astype(np.float32)
B = bell()
BE = cfg.get("bell_every", 27 if N <= 216 else 108)
bells = [INTRO - 3.5] + [starts[k] + TL[k] / SR + 0.15 for k in range(BE - 1, N, BE)]

# ---- bed: instrumental stems looped with 3 s crossfades ----
def tanpura(sa_hz, secs=16.0):
    """simple synthetic tanpura: Pa-Sa-Sa-Sa(low) plucks, rich slowly-decaying harmonics"""
    n = int(secs * SR); out = np.zeros(n, np.float32); tt = np.arange(int(4.5 * SR)) / SR
    strings = [sa_hz * 0.75, sa_hz, sa_hz, sa_hz * 0.5]
    for k in range(int(secs / 1.0)):
        f0 = strings[k % 4]; t0 = int((k * 1.0 + 0.02 * np.sin(k)) * SR)
        y = sum((0.9 ** h) * np.sin(2 * np.pi * f0 * h * tt * (1 + 0.0007 * h)) * np.exp(-tt / (3.2 / (1 + 0.15 * h)))
                for h in range(1, 18))
        y *= np.minimum(1, tt / 0.01); seg = y[:max(0, n - t0)]; out[t0:t0 + len(seg)] += seg.astype(np.float32)
    out /= np.abs(out).max() + 1e-9
    return np.stack([out, out], 1) * 0.35

def voice_f0(x):
    """median pitch of the takes (autocorrelation, 70-350 Hz) -> tanpura Sa"""
    m = x.mean(1); fr = int(0.04 * SR); f0s = []
    for i in range(0, len(m) - fr, fr):
        w = m[i:i + fr]
        if np.sqrt((w ** 2).mean()) < 0.02: continue
        ac = np.correlate(w, w, "full")[fr - 1:]; lo, hi = int(SR / 350), int(SR / 70)
        f0s.append(SR / (lo + int(np.argmax(ac[lo:hi]))))
    return float(np.median(f0s)) if f0s else 130.8

if cfg.get("bed_stems"):
    bed_src = sum(load(p) for p in cfg["bed_stems"])
else:
    sa = cfg.get("tanpura_hz") or voice_f0(np.concatenate(takes))
    while sa > 180: sa /= 2
    while sa < 90: sa *= 2
    print("tanpura Sa", round(sa, 1), "Hz")
    bed_src = tanpura(sa)
XF = int(3.0 * SR); L = len(bed_src); STEP = L - XF
bed_loop = bed_src.copy()
bed_loop[:XF] *= np.linspace(0, 1, XF)[:, None]; bed_loop[-XF:] *= np.linspace(1, 0, XF)[:, None]
BG = 10 ** (cfg.get("bed_db", -9) / 20)
FO, FI = int(6 * SR), int(2 * SR)

# ---- render in 60 s chunks straight to one mix file (a 1008-count mix is ~2.5 h; no 4 GB voice/bed temp files) ----
# echo = ffmpeg aecho=0.8:0.55:70|130:0.22|0.12 done in numpy; loudness = one fixed gain measured on the first
# 15 min (same level for every mala, and ~10x faster than dynamic loudnorm over 2 h), then a -1.5 dBTP limiter.
CH = 60 * SR; PRE = int(0.2 * SR)
D1, D2 = int(0.070 * SR), int(0.130 * SR)
st_i = [int(x * SR) for x in starts]; bl_i = [int(x * SR) for x in bells]
def voice_seg(a, b):
    v = np.zeros((b - a, 2), np.float32)
    for k, i0 in enumerate(st_i):                          # chants overlapping [a, b)
        if i0 >= b: break
        if i0 + TL[k] <= a: continue
        tk = takes[k % len(takes)]; s0 = max(a, i0); s1 = min(b, i0 + TL[k])
        v[s0 - a:s1 - a] += tk[s0 - i0:s1 - i0]
    return v
RAW = WORK / "mix_raw.wav"
with sf.SoundFile(RAW, "w", SR, 2, "FLOAT") as fm:
    for a in range(0, NS, CH):
        b = min(NS, a + CH); n = b - a; a0 = max(0, a - PRE)
        vx = voice_seg(a0, b); o = a - a0
        v = 0.55 * (0.8 * vx[o:] + 0.22 * vx[o - D1:len(vx) - D1] + 0.12 * vx[o - D2:len(vx) - D2]) if o >= D2 else None
        if v is None:                                      # first chunk: no history before t=0
            pad = np.zeros((D2, 2), np.float32); vp = np.concatenate([pad, vx]); o2 = D2 + o
            v = 0.55 * (0.8 * vp[o2:] + 0.22 * vp[o2 - D1:len(vp) - D1] + 0.12 * vp[o2 - D2:len(vp) - D2])
        bd = np.zeros((n, 2), np.float32)
        for i0 in bl_i:                                    # bells
            if i0 >= b or i0 + len(B) <= a: continue
            s0 = max(a, i0); s1 = min(b, i0 + len(B)); bd[s0 - a:s1 - a] += B[s0 - i0:s1 - i0, None]
        for jj in range(max(0, (a - L) // STEP), b // STEP + 1):   # looped bed copies
            p0 = jj * STEP
            if p0 >= b or p0 + L <= a: continue
            s0 = max(a, p0); s1 = min(b, p0 + L); bd[s0 - a:s1 - a] += BG * bed_loop[s0 - p0:s1 - p0]
        idx = np.arange(a, b)                              # bed fade in / out
        g = np.minimum(1, idx / FI) * np.minimum(1, np.maximum(0, (NS - SR - idx)) / FO)
        fm.write(v + bd * g[:, None].astype(np.float32))
meas = subprocess.run(["ffmpeg", "-hide_banner", "-t", f"{min(total, 900):.1f}", "-i", str(RAW), "-af",
                       "loudnorm=I=-15:TP=-1.5:LRA=9:print_format=json", "-f", "null", "-"], capture_output=True, text=True).stderr
gain = -15.0 - float(json.loads(meas[meas.rindex("{"):meas.rindex("}") + 1])["input_i"])
print("loudness gain", round(gain, 2), "dB")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(RAW), "-af",
                f"volume={gain:.2f}dB,alimiter=limit=0.84:level=0:latency=1:attack=3:release=60,aresample=48000",
                "-t", f"{total:.3f}", "-c:a", "pcm_s16le", str(WORK / "mix.wav")], check=True)
RAW.unlink()
json.dump({"total": round(total, 3), "line_sec": P, "starts": starts, "bells": [round(b, 2) for b in bells],
           "takes": [lines[r] for r in pick]}, open(WORK / "timeline.json", "w"), indent=1)
print("total", round(total / 60, 2), "min")
