"""Shared helpers so the same scripts run on the Windows PC and on Colab/Kaggle (Linux, NVIDIA GPU)."""
import os, subprocess
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


def work_dir(vd: Path, cfg: dict) -> Path:
    """MANTRA_WORK_ROOT (e.g. /content/work on Colab) wins, then config work_dir, then <video>/work."""
    root = os.environ.get("MANTRA_WORK_ROOT")
    if root:
        return Path(root) / vd.name
    return Path(cfg["work_dir"]) if cfg.get("work_dir") else vd / "work"


def telugu_font() -> Path:
    """Windows Nirmala UI if present (original look), else the bundled Noto Sans Telugu (OFL)."""
    win = Path(r"C:\Windows\Fonts\Nirmala.ttf")
    return win if win.exists() else HERE / "fonts" / "NotoSansTelugu.ttf"


@lru_cache(None)
def has_nvenc() -> bool:
    """True if ffmpeg can actually encode with the NVIDIA GPU (h264_nvenc). MANTRA_ENCODER=cpu forces CPU."""
    if os.environ.get("MANTRA_ENCODER", "").lower() == "cpu":
        return False
    try:
        r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=256x144:d=0.2",
                            "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:
        return False


def venc(crf: int = 21, threads: int = 3) -> list:
    """ffmpeg video-encoder args: NVENC on a GPU machine, libx264 otherwise."""
    if has_nvenc():
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", str(crf + 2), "-b:v", "0", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-threads", str(threads)]
