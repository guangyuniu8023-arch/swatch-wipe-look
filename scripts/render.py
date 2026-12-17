#!/usr/bin/env python3
"""
Standalone 1080x1920 60fps Renderer (Pure Pillow + NumPy + FFmpeg · Zero OpenCV)
- Supports single-command `--out <dir> --config-json '<JSON>'` and `--manifest <path>`
- Pure tactile motion SFX by default (`audio: "sfx-only"`, no background music)
- Optional AI video clip (I2V) seamless stitching via ffmpeg pipe
- Optional 2x2 `grid_sheet` auto-slicing when image tool produces a 4-panel sheet
- Progress logs go to stderr; stdout emits one structured JSON status object
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
if hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

W, H = 1080, 1920


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# =============================================================================
# FFmpeg & Offline Font Discovery
# =============================================================================

def find_ffmpeg() -> Optional[str]:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        pass

    here = Path(__file__).resolve()
    roots = [here.parent, Path.cwd()] + list(here.parents)[:5]
    seen = set()
    for root in roots:
        if root in seen or not root.exists():
            continue
        seen.add(root)
        for pat in (
            str(root / ".venv*" / "Lib" / "site-packages" / "imageio_ffmpeg" / "binaries" / "ffmpeg*"),
            str(root / ".venv*" / "lib" / "python*" / "site-packages" / "imageio_ffmpeg" / "binaries" / "ffmpeg*"),
        ):
            for m in sorted(glob.glob(pat)):
                if os.path.isfile(m):
                    return m
    return None


def find_cjk_font(custom_font: Optional[str] = None) -> Optional[str]:
    candidates: List[str] = []
    if custom_font:
        candidates.append(custom_font)

    skill_root = Path(__file__).resolve().parent.parent
    for ext in ("*.ttf", "*.otf", "*.ttc"):
        for p in sorted((skill_root / "assets").glob(f"**/{ext}")):
            candidates.append(str(p))

    win_fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    candidates.extend([
        str(win_fonts / "msyhbd.ttc"),
        str(win_fonts / "NotoSansSC-VF.ttf"),
        str(win_fonts / "Dengb.ttf"),
        str(win_fonts / "simhei.ttf"),
        str(win_fonts / "msyh.ttc"),
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    ])
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None


def load_font(font_path: Optional[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if font_path:
        try:
            f = ImageFont.truetype(font_path, size=size)
            if hasattr(f, "set_variation_by_name"):
                for name in ("Bold", "SemiBold", "Heavy"):
                    try:
                        f.set_variation_by_name(name)
                        break
                    except Exception:
                        pass
            return f
        except Exception:
            pass
    return ImageFont.load_default()


def resolve_path(base_dir: Path, raw_path: str) -> str:
    p = Path(raw_path)
    if p.is_absolute():
        return str(p)
    cand = (base_dir / p).resolve()
    if cand.exists():
        return str(cand)
    cwd_cand = (Path.cwd() / p).resolve()
    return str(cwd_cand) if cwd_cand.exists() else str(cand)


# =============================================================================
# Pure Pillow + NumPy Image Utilities & FFT Phase-Correlation Alignment
# =============================================================================

def load_rgb(path: str) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return np.asarray(im, dtype=np.uint8)


def slice_2x2_grid(sheet_rgb: np.ndarray, trim_frac: float = 0.015) -> List[np.ndarray]:
    """Slice a 2x2 four-panel contact sheet cleanly into 4 separate RGB images."""
    sh, sw = sheet_rgb.shape[:2]
    mh, mw = sh // 2, sw // 2
    tx = int(round(mw * trim_frac))
    ty = int(round(mh * trim_frac))
    quads = [
        (0, 0, mw, mh),
        (mw, 0, sw, mh),
        (0, mh, mw, sh),
        (mw, mh, sw, sh),
    ]
    out: List[np.ndarray] = []
    for x0, y0, x1, y1 in quads:
        out.append(sheet_rgb[y0 + ty : y1 - ty, x0 + tx : x1 - tx].copy())
    return out


def fit_cover(img: np.ndarray, tw: int, th: int) -> np.ndarray:
    h, w = img.shape[:2]
    if w == tw and h == th:
        return img.copy()
    scale = max(tw / max(1, w), th / max(1, h))
    nw = max(tw, int(round(w * scale)))
    nh = max(th, int(round(h * scale)))
    pil_im = Image.fromarray(img, mode="RGB").resize((nw, nh), Image.LANCZOS)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return np.asarray(pil_im.crop((x0, y0, x0 + tw, y0 + th)), dtype=np.uint8)


def resize_rgb(img: np.ndarray, tw: int, th: int, fast: bool = True) -> np.ndarray:
    if img.shape[1] == tw and img.shape[0] == th:
        return img
    resample = Image.BILINEAR if fast else Image.LANCZOS
    return np.asarray(Image.fromarray(img, mode="RGB").resize((tw, th), resample), dtype=np.uint8)


def zoom_crop(rgb: np.ndarray, zoom: float) -> np.ndarray:
    if zoom <= 1.0008:
        return rgb
    h, w = rgb.shape[:2]
    zw = max(w, int(round(w * zoom)))
    zh = max(h, int(round(h * zoom)))
    z = resize_rgb(rgb, zw, zh, fast=True)
    ox = (zw - w) // 2
    oy = (zh - h) // 2
    return z[oy : oy + h, ox : ox + w]


def blend_rgb(a: np.ndarray, alpha: float, b: np.ndarray) -> np.ndarray:
    alpha = max(0.0, min(1.0, float(alpha)))
    if alpha >= 0.999:
        return a
    if alpha <= 0.001:
        return b
    out = a.astype(np.float32) * alpha + b.astype(np.float32) * (1.0 - alpha)
    return np.clip(out, 0, 255).astype(np.uint8)


def _edge_mag(rgb: np.ndarray) -> np.ndarray:
    g = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]).astype(np.float32)
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = g[:, 2:] - g[:, :-2]
    gy[1:-1, :] = g[2:, :] - g[:-2, :]
    return np.hypot(gx, gy)


def _shift_replicate(rgb: np.ndarray, dx: int, dy: int) -> np.ndarray:
    h, w = rgb.shape[:2]
    ys = np.clip(np.arange(h) - dy, 0, h - 1)
    xs = np.clip(np.arange(w) - dx, 0, w - 1)
    return rgb[np.ix_(ys, xs)].copy()


def safe_align(base_rgb: np.ndarray, var_rgb: np.ndarray) -> Tuple[np.ndarray, Tuple[float, float]]:
    """Bounded pure-NumPy 2D FFT phase-correlation alignment (zero OpenCV)."""
    h, w = base_rgb.shape[:2]
    # Downscale for ultra-fast FFT correlation
    sw, sh = 256, max(128, int(round(256 * h / max(1, w))))
    b_sm = resize_rgb(base_rgb, sw, sh, fast=True)
    v_sm = resize_rgb(var_rgb, sw, sh, fast=True)

    y1, y2 = int(sh * 0.12), int(sh * 0.88)
    x1, x2 = int(sw * 0.12), int(sw * 0.88)
    eb = _edge_mag(b_sm[y1:y2, x1:x2])
    ev = _edge_mag(v_sm[y1:y2, x1:x2])

    win = np.outer(np.hanning(eb.shape[0]), np.hanning(eb.shape[1])).astype(np.float32)
    fb = np.fft.rfft2(eb * win)
    fv = np.fft.rfft2(ev * win)
    cross = fb * np.conj(fv)
    cross /= np.abs(cross) + 1e-8
    corr = np.fft.irfft2(cross, s=eb.shape)
    peak_idx = np.unravel_index(int(np.argmax(corr)), corr.shape)
    resp = float(corr[peak_idx])

    dy_s = peak_idx[0] if peak_idx[0] <= eb.shape[0] // 2 else peak_idx[0] - eb.shape[0]
    dx_s = peak_idx[1] if peak_idx[1] <= eb.shape[1] // 2 else peak_idx[1] - eb.shape[1]

    dx = float(dx_s) * (w / float(sw))
    dy = float(dy_s) * (h / float(sh))

    if abs(dx) > w * 0.045 or abs(dy) > h * 0.045 or math.hypot(dx, dy) < 2.0 or resp < 0.07:
        return var_rgb, (0.0, 0.0)

    def ncc(a: np.ndarray, b: np.ndarray) -> float:
        am, bm = a - a.mean(), b - b.mean()
        return float(np.sum(am * bm) / (np.linalg.norm(am) * np.linalg.norm(bm) + 1e-6))

    s0 = ncc(eb, ev)
    shifted_sm = _shift_replicate(v_sm, int(round(dx_s)), int(round(dy_s)))
    es = _edge_mag(shifted_sm[y1:y2, x1:x2])
    s1 = ncc(eb, es)
    if s1 > s0 + 0.015 and s1 > 0.24:
        return _shift_replicate(var_rgb, int(round(dx)), int(round(dy))), (dx, dy)
    return var_rgb, (0.0, 0.0)


def hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    s = hex_str.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return (220, 220, 220)
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def ease_in_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 4 * x * x * x if x < 0.5 else 1 - ((-2 * x + 2) ** 3) / 2.0


def ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def ease_out_quart(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 4


def ease_out_back(x: float) -> float:
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def make_rounded_mask(w: int, h: int, radius: int) -> np.ndarray:
    if radius <= 0:
        return np.ones((h, w), dtype=np.float32)
    sc = 2
    im = Image.new("L", (w * sc, h * sc), 0)
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w * sc - 1, h * sc - 1], radius=radius * sc, fill=255)
    return np.asarray(im.resize((w, h), Image.LANCZOS), dtype=np.float32) / 255.0


def alpha_blit(
    dst: np.ndarray,
    sprite_rgba: np.ndarray,
    cx: float,
    cy: float,
    scale: float = 1.0,
    angle_deg: float = 0.0,
    opacity: float = 1.0,
) -> None:
    if opacity <= 0.005 or scale <= 0.02:
        return
    sp = sprite_rgba
    sh, sw = sp.shape[:2]
    if abs(scale - 1.0) > 0.004 or abs(angle_deg) > 0.15:
        pil_sp = Image.fromarray(sp, mode="RGBA")
        if abs(scale - 1.0) > 0.004:
            pil_sp = pil_sp.resize((max(2, int(round(sw * scale))), max(2, int(round(sh * scale)))), Image.BILINEAR)
        if abs(angle_deg) > 0.15:
            pil_sp = pil_sp.rotate(-angle_deg, resample=Image.BICUBIC, expand=True)
        sp = np.asarray(pil_sp, dtype=np.uint8)
        sh, sw = sp.shape[:2]
    dh, dw = dst.shape[:2]
    x0 = int(round(cx - sw / 2.0))
    y0 = int(round(cy - sh / 2.0))
    sx0, sy0 = max(0, -x0), max(0, -y0)
    dx0, dy0 = max(0, x0), max(0, y0)
    dx1, dy1 = min(dw, x0 + sw), min(dh, y0 + sh)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    patch = sp[sy0 : sy0 + (dy1 - dy0), sx0 : sx0 + (dx1 - dx0)]
    a = (patch[:, :, 3:4].astype(np.float32) / 255.0) * float(opacity)
    fg = patch[:, :, :3].astype(np.float32)
    bg = dst[dy0:dy1, dx0:dx1].astype(np.float32)
    dst[dy0:dy1, dx0:dx1] = np.clip(fg * a + bg * (1.0 - a), 0, 255).astype(np.uint8)


def paste_rounded_rgb(dst: np.ndarray, img_rgb: np.ndarray, x: int, y: int, mask_f32: np.ndarray) -> None:
    ih, iw = img_rgb.shape[:2]
    dh, dw = dst.shape[:2]
    dx0, dy0 = max(0, x), max(0, y)
    dx1, dy1 = min(dw, x + iw), min(dh, y + ih)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    sx0, sy0 = dx0 - x, dy0 - y
    sx1, sy1 = sx0 + (dx1 - dx0), sy0 + (dy1 - dy0)
    m = mask_f32[sy0:sy1, sx0:sx1, None]
    fg = img_rgb[sy0:sy1, sx0:sx1].astype(np.float32)
    bg = dst[dy0:dy1, dx0:dx1].astype(np.float32)
    dst[dy0:dy1, dx0:dx1] = np.clip(fg * m + bg * (1.0 - m), 0, 255).astype(np.uint8)


def render_badge_rgba(
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    bg_rgba: Tuple[int, int, int, int],
    text_rgba: Tuple[int, int, int, int],
    border_rgba: Optional[Tuple[int, int, int, int]] = None,
    pad_x: int = 24,
    pad_y: int = 12,
    radius: int = 16,
    border_w: int = 2,
) -> np.ndarray:
    d0 = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    bb = d0.textbbox((0, 0), text, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    pw, ph = int(tw + pad_x * 2), int(th + pad_y * 2)
    m = 16
    cv = Image.new("RGBA", (pw + m * 2, ph + m * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([m, m + 4, m + pw, m + ph + 4], radius=radius, fill=(0, 0, 0, 115))
    cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(6)))
    dr = ImageDraw.Draw(cv)
    dr.rounded_rectangle([m, m, m + pw, m + ph], radius=radius, fill=bg_rgba, outline=border_rgba, width=border_w if border_rgba else 0)
    dr.text((m + (pw - tw) / 2.0 - bb[0], m + (ph - th) / 2.0 - bb[1] - 1), text, font=font, fill=text_rgba)
    return np.asarray(cv, dtype=np.uint8)


class VideoClip:
    """Decode optional AI-generated I2V clips cleanly via ffmpeg pipe (zero OpenCV)."""

    def __init__(self, path: str, tw: int, th: int, ffmpeg_exe: Optional[str], target_fps: int = 30):
        if not ffmpeg_exe:
            raise RuntimeError(f"ffmpeg is required to read AI video clip: {path}")
        self.fps = float(target_fps)
        vf = f"fps={target_fps},scale={tw}:{th}:force_original_aspect_ratio=increase,crop={tw}:{th}"
        cmd = [ffmpeg_exe, "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if res.returncode != 0 or not res.stdout:
            raise RuntimeError(f"Failed to decode video clip {path}: {res.stderr.decode('utf-8', errors='ignore')[:300]}")
        frame_bytes = tw * th * 3
        n_frames = len(res.stdout) // frame_bytes
        if n_frames <= 0:
            raise RuntimeError(f"Video clip has 0 frames: {path}")
        arr = np.frombuffer(res.stdout[: n_frames * frame_bytes], dtype=np.uint8).reshape((n_frames, th, tw, 3))
        self.frames = [arr[i].copy() for i in range(n_frames)]
        self.duration = n_frames / self.fps

    def at(self, local_t: float, loop: bool = False) -> np.ndarray:
        if local_t <= 0.0:
            return self.frames[0]
        idx = int(round(local_t * self.fps))
        if loop:
            return self.frames[idx % len(self.frames)]
        return self.frames[min(idx, len(self.frames) - 1)]


def load_step_images(cfg: Dict[str, Any], base_dir: Path) -> List[np.ndarray]:
    """Load per-step variant RGB images; supports explicit `steps[i].image` OR 2x2 `grid_sheet` auto-slice."""
    steps_cfg = cfg["steps"]
    grid_images: Optional[List[np.ndarray]] = None
    if cfg.get("grid_sheet"):
        gp = resolve_path(base_dir, str(cfg["grid_sheet"]))
        if os.path.isfile(gp):
            grid_images = slice_2x2_grid(load_rgb(gp))
    imgs: List[np.ndarray] = []
    for i, sc in enumerate(steps_cfg):
        if sc.get("image"):
            imgs.append(load_rgb(resolve_path(base_dir, str(sc["image"]))))
        elif grid_images is not None and i < len(grid_images):
            imgs.append(grid_images[i])
        else:
            raise ValueError(f"Step {i + 1} is missing 'image' (and no valid 'grid_sheet' fallback provided).")
    return imgs


# =============================================================================
# Pure-NumPy Tactile Motion SFX Engine (No Background Music by Default)
# =============================================================================

def _mix(buf: np.ndarray, start: int, sig: np.ndarray) -> None:
    if start >= buf.shape[0] or sig.shape[0] == 0:
        return
    if start < 0:
        sig = sig[-start:]
        start = 0
    end = min(buf.shape[0], start + sig.shape[0])
    n = end - start
    if n > 0:
        buf[start:end] += sig[:n]


def _sfx_whoosh(sr: int, rng: np.random.Generator, dur: float = 0.42, amp: float = 0.20, pitch_lo: float = 340.0, pitch_hi: float = 1350.0) -> np.ndarray:
    n = int(sr * dur)
    t = np.arange(n) / sr
    u = t / max(dur, 1e-6)
    sm = np.convolve(rng.standard_normal(n), np.ones(9) / 9.0, mode="same")
    car = np.sin(2.0 * np.pi * np.cumsum(pitch_lo + (pitch_hi - pitch_lo) * (u ** 1.7)) / sr)
    env = np.sin(u * math.pi) ** 1.4
    m = (sm * 0.45 + sm * car * 0.75) * env * amp
    return np.column_stack([m * 0.94, m * 1.06])


def _sfx_snap(sr: int, idx: int, is_finale: bool = False, amp: float = 0.50) -> np.ndarray:
    dur = 0.62 if is_finale else 0.32
    t = np.arange(int(sr * dur)) / sr
    pop = np.sin(2.0 * np.pi * np.cumsum(105.0 + 280.0 * np.exp(-t * 50.0)) / sr) * np.exp(-t * 32.0) * 0.75
    notes = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
    fc = notes[idx % len(notes)]
    chime = (np.sin(2.0 * np.pi * fc * t) * 0.42 + np.sin(3.0 * np.pi * fc * t) * 0.16) * np.exp(-t * (5.5 if is_finale else 11.0))
    m = (pop + chime) * amp
    return np.column_stack([m, m])


def _sfx_tick(sr: int, pitch: float = 1150.0, amp: float = 0.30) -> np.ndarray:
    n = int(sr * 0.026)
    t = np.arange(n) / sr
    sig = (np.sin(2.0 * np.pi * pitch * t) + 0.5 * np.sin(2.0 * np.pi * pitch * 2.3 * t)) * np.exp(-t * 165.0) * amp
    return np.column_stack([sig, sig])


def _sfx_ding_ssr(sr: int, is_ssr: bool = False, amp: float = 0.56) -> np.ndarray:
    dur = 1.25 if is_ssr else 0.48
    t = np.arange(int(sr * dur)) / sr
    if not is_ssr:
        m = (np.sin(2.0 * np.pi * 1046.5 * t) * 0.55 + np.sin(2.0 * np.pi * 1568.0 * t) * 0.32) * np.exp(-t * 8.5) * amp
        return np.column_stack([m, m])
    sub = np.sin(2.0 * np.pi * np.cumsum(44.0 + 95.0 * np.exp(-t * 9.0)) / sr) * np.exp(-t * 3.0) * 0.62
    ch = (
        np.sin(2.0 * np.pi * 523.25 * t)
        + np.sin(2.0 * np.pi * 659.25 * t)
        + np.sin(2.0 * np.pi * 783.99 * t)
        + np.sin(2.0 * np.pi * 1046.50 * t)
        + np.sin(2.0 * np.pi * 1318.51 * t) * 0.7
    ) * 0.15 * np.exp(-t * 2.4) * np.minimum(1.0, t / 0.015)
    return np.column_stack([(sub + ch * 1.06) * amp, (sub + ch * 0.94) * amp])


def _sfx_shutter(sr: int, rng: np.random.Generator, amp: float = 0.48) -> np.ndarray:
    n = int(sr * 0.095)
    t = np.arange(n) / sr
    noise = np.diff(rng.standard_normal(n), prepend=0.0)
    blade1 = noise * np.exp(-t * 140.0) * 0.75 + np.sin(2.0 * np.pi * 920.0 * t) * np.exp(-t * 120.0) * 0.35
    d2 = np.maximum(0.0, t - 0.032)
    mask2 = (t >= 0.032).astype(np.float64)
    blade2 = mask2 * (noise * np.exp(-d2 * 130.0) * 0.55 + np.sin(2.0 * np.pi * 680.0 * d2) * np.exp(-d2 * 110.0) * 0.30)
    m = (blade1 + blade2) * amp
    return np.column_stack([m, m])


def build_audio_wav(
    wav_path: str,
    total_sec: float,
    beat_sec: float,
    audio_mode: str,
    sfx_events: List[Tuple[str, float, Dict[str, Any]]],
    ffmpeg_exe: Optional[str] = None,
) -> None:
    """Synthesize pure tactile motion SFX (no background music by default)."""
    sr = 44100
    n_samples = int(math.ceil(total_sec * sr))
    buf = np.zeros((n_samples, 2), dtype=np.float64)
    rng = np.random.default_rng(202614)

    has_custom_bgm = False
    if audio_mode and audio_mode not in ("sfx-only", "none", "mute") and os.path.isfile(audio_mode):
        if ffmpeg_exe:
            raw_wav = wav_path + ".bgm.wav"
            subprocess.run(
                [ffmpeg_exe, "-y", "-stream_loop", "-1", "-i", audio_mode, "-t", f"{total_sec:.3f}", "-ar", str(sr), "-ac", "2", "-f", "wav", raw_wav],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True,
            )
            with wave.open(raw_wav, "rb") as wf:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
            try:
                os.remove(raw_wav)
            except OSError:
                pass
            if raw.size >= 2:
                st = raw.reshape(-1, 2)
                m = min(n_samples, st.shape[0])
                buf[:m] += st[:m] * 0.78
                has_custom_bgm = True

    sfx_gain = 1.0 if has_custom_bgm else 1.32
    if audio_mode not in ("none", "mute"):
        for kind, t_ev, meta in sfx_events:
            idx_s = int(round(t_ev * sr))
            if kind == "whoosh":
                _mix(buf, idx_s, _sfx_whoosh(sr, rng, dur=float(meta.get("dur", 0.42)), amp=float(meta.get("amp", 0.20)) * sfx_gain))
            elif kind == "snap":
                _mix(buf, idx_s, _sfx_snap(sr, int(meta.get("idx", 0)), is_finale=bool(meta.get("finale", False)), amp=0.50 * sfx_gain))
            elif kind == "tick":
                _mix(buf, idx_s, _sfx_tick(sr, pitch=float(meta.get("pitch", 1150.0)), amp=float(meta.get("amp", 0.28)) * sfx_gain))
            elif kind == "ding":
                _mix(buf, idx_s, _sfx_ding_ssr(sr, is_ssr=bool(meta.get("ssr", False)), amp=0.56 * sfx_gain))
            elif kind == "shutter":
                _mix(buf, idx_s, _sfx_shutter(sr, rng, amp=0.48 * sfx_gain))

    fade_n = min(n_samples, int(0.45 * sr))
    if fade_n > 0:
        buf[-fade_n:] *= np.linspace(1.0, 0.0, fade_n)[:, None]

    peak = float(np.max(np.abs(buf)))
    if peak > 0.88:
        buf = np.tanh(buf / peak * 1.15) * 0.88

    pcm = np.clip(buf * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

# =============================================================================
# ENGINE: swatch-wipe-look (Pantone Color-Swatch Curtain Split-Screen Wipe)
# =============================================================================

def make_swatch_ribbon_rgba(
    color_rgb: Tuple[int, int, int],
    label: str,
    code: str,
    font_big: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    font_sm: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> np.ndarray:
    rh = 140
    bar_h = 84
    y_top = (rh - bar_h) // 2
    cv = Image.new("RGBA", (W, rh), (0, 0, 0, 0))

    sh = Image.new("RGBA", (W, rh), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([0, y_top + 6, W, y_top + bar_h + 10], fill=(0, 0, 0, 145))
    cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(9)))

    dr = ImageDraw.Draw(cv)
    dr.rectangle([0, y_top, W, y_top + bar_h], fill=(color_rgb[0], color_rgb[1], color_rgb[2], 248))
    dr.rectangle([0, y_top + bar_h - 5, W, y_top + bar_h], fill=(255, 255, 255, 255))
    dr.rectangle([0, y_top, W, y_top + 3], fill=(255, 255, 255, 195))

    card_w = 532
    card_x = W - card_w - 36
    dr.rounded_rectangle([card_x, y_top + 10, card_x + card_w, y_top + bar_h - 10], radius=12, fill=(255, 255, 255, 252))
    dr.rounded_rectangle([card_x + 14, y_top + 19, card_x + 60, y_top + bar_h - 19], radius=8, fill=(color_rgb[0], color_rgb[1], color_rgb[2], 255))
    dr.text((card_x + 76, y_top + 15), label, font=font_big, fill=(18, 18, 22, 255))
    if code:
        dr.text((card_x + 236, y_top + 28), code, font=font_sm, fill=(95, 98, 108, 255))
    return np.asarray(cv, dtype=np.uint8)


def make_pantone_stamp_rgba(
    color_rgb: Tuple[int, int, int],
    label: str,
    code: str,
    idx_str: str,
    font_big: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    font_sm: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> np.ndarray:
    cw, ch = 266, 276
    m = 20
    cv = Image.new("RGBA", (cw + m * 2, ch + m * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([m, m + 7, m + cw, m + ch + 7], radius=18, fill=(0, 0, 0, 125))
    cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(9)))

    dr = ImageDraw.Draw(cv)
    dr.rounded_rectangle([m, m, m + cw, m + ch], radius=18, fill=(252, 252, 250, 244))
    dr.rounded_rectangle([m + 14, m + 14, m + cw - 14, m + 166], radius=12, fill=(color_rgb[0], color_rgb[1], color_rgb[2], 255))
    dr.rounded_rectangle([m + 24, m + 24, m + 98, m + 54], radius=8, fill=(0, 0, 0, 115))
    dr.text((m + 34, m + 28), idx_str, font=font_sm, fill=(255, 255, 255, 250))
    dr.text((m + 18, m + 178), label, font=font_big, fill=(18, 18, 22, 255))
    if code:
        dr.text((m + 18, m + 232), code, font=font_sm, fill=(102, 106, 114, 255))
    return np.asarray(cv, dtype=np.uint8)


def make_palette_dock_rgba(colors: List[Tuple[int, int, int]], completed_count: int) -> np.ndarray:
    N = len(colors)
    dock_w = N * 102 + 44
    dock_h = 92
    cv = Image.new("RGBA", (dock_w, dock_h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(cv)
    dr.rounded_rectangle([0, 0, dock_w - 1, dock_h - 1], radius=24, fill=(14, 15, 18, 155), outline=(255, 255, 255, 45), width=2)
    for ci, col in enumerate(colors):
        cx = 22 + ci * 102 + 51
        cy = dock_h // 2
        is_active = ci == completed_count - 1
        is_done = ci < completed_count
        r = 30 if is_active else (24 if is_done else 19)
        draw_col = col if is_done else tuple(int(c * 0.45 + 60) for c in col)
        dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(draw_col[0], draw_col[1], draw_col[2], 255))
        if is_active:
            dr.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], outline=(255, 255, 255, 255), width=3)
        elif is_done:
            dr.ellipse([cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2], outline=(255, 255, 255, 210), width=2)
    return np.asarray(cv, dtype=np.uint8)


def build_plan(cfg: Dict[str, Any], base_dir: Path, font_path: Optional[str], fps: int, ffmpeg_exe: Optional[str]):
    steps_cfg = cfg["steps"]
    N = len(steps_cfg)
    beat_sec = float(cfg.get("beat_sec", 2.05))
    hold_outro = float(cfg.get("hold_outro_sec", 2.8))
    align_mode = str(cfg.get("align", "auto")).lower()

    base_fit = fit_cover(load_rgb(resolve_path(base_dir, cfg["base"])), W, H)
    raw_imgs = load_step_images(cfg, base_dir)
    font_big = load_font(font_path, 38)
    font_sm = load_font(font_path, 20)

    steps: List[Dict[str, Any]] = []
    for i, sc in enumerate(steps_cfg):
        v_img = fit_cover(raw_imgs[i], W, H)
        if align_mode == "auto":
            v_img, shift = safe_align(base_fit, v_img)
            log(f"  [align] swatch {i + 1}: dx={shift[0]:+.1f} dy={shift[1]:+.1f}")
        col = hex_to_rgb(str(sc.get("color", "#D9A86C")))
        lbl = str(sc.get("label", f"COLOR {i + 1}"))
        code = str(sc.get("code", f"SWATCH 0{i + 1}"))
        vid = VideoClip(resolve_path(base_dir, sc["video"]), W, H, ffmpeg_exe) if sc.get("video") and os.path.isfile(resolve_path(base_dir, sc["video"])) else None
        steps.append({
            "label": lbl,
            "code": code,
            "color": col,
            "image": v_img,
            "video": vid,
            "ribbon": make_swatch_ribbon_rgba(col, lbl, code, font_big, font_sm),
            "stamp": make_pantone_stamp_rgba(col, lbl, code, f"{i + 1:02d}/{N:02d}", font_big, font_sm),
        })

    if steps[-1]["video"] is not None:
        hold_outro = min(6.0, max(hold_outro, steps[-1]["video"].duration))

    colors = [s["color"] for s in steps]
    dock_sprites = [make_palette_dock_rgba(colors, k) for k in range(N + 1)]

    lead_in = 0.70
    cycle_starts = [lead_in + i * beat_sec for i in range(N)]
    wipe_dur = beat_sec * 0.56
    total_sec = max(cycle_starts[-1] + beat_sec + (hold_outro - (beat_sec - wipe_dur)), cycle_starts[-1] + wipe_dur + hold_outro)

    sfx_events: List[Tuple[str, float, Dict[str, Any]]] = []
    for i, cs in enumerate(cycle_starts):
        sfx_events.append(("whoosh", cs + 0.04, {"dur": wipe_dur * 0.92, "amp": 0.22}))
        sfx_events.append(("snap", cs + wipe_dur, {"idx": i, "finale": i == N - 1}))

    def render_frame(f_idx: int) -> np.ndarray:
        t = f_idx / float(fps)
        cur_cycle = -1
        for i, cs in enumerate(cycle_starts):
            if t >= cs:
                cur_cycle = i

        if cur_cycle < 0:
            frame = base_fit.copy()
            completed_count = 0
            stamp_idx = -1
            stamp_alpha = 0.0
        else:
            local_t = t - cycle_starts[cur_cycle]
            prev_img = base_fit if cur_cycle == 0 else steps[cur_cycle - 1]["image"]
            st = steps[cur_cycle]

            if st["video"] is not None and local_t >= wipe_dur:
                vt = local_t - wipe_dur
                vf = st["video"].at(vt)
                cur_img = blend_rgb(vf, vt / 0.08, st["image"]) if vt < 0.08 else vf
            else:
                cur_img = st["image"]

            if local_t < wipe_dur:
                u = ease_in_out_cubic(local_t / wipe_dur)
                y_scan = int(round(u * H))
                frame = prev_img.copy()
                if y_scan > 0:
                    frame[:y_scan, :, :] = cur_img[:y_scan, :, :]
                alpha_blit(frame, st["ribbon"], W / 2.0, float(y_scan), scale=1.0, opacity=1.0)
                completed_count = cur_cycle
                stamp_idx = cur_cycle - 1
                stamp_alpha = max(0.0, 1.0 - u * 3.0) if cur_cycle > 0 else 0.0
            else:
                dt_done = local_t - wipe_dur
                z = 1.0
                if cur_cycle == N - 1 and st["video"] is None:
                    z += 0.025 * min(1.0, dt_done / max(0.5, hold_outro))
                frame = zoom_crop(cur_img, z).copy()
                completed_count = cur_cycle + 1
                stamp_idx = cur_cycle
                stamp_alpha = min(1.0, dt_done / 0.22)

        if stamp_idx >= 0 and stamp_alpha > 0.02:
            s_pop = 0.88 + 0.12 * ease_out_back(stamp_alpha)
            alpha_blit(frame, steps[stamp_idx]["stamp"], 172.0, 218.0, scale=s_pop, opacity=stamp_alpha)

        alpha_blit(frame, dock_sprites[min(N, completed_count)], W / 2.0, 1814.0)
        return frame

    qa_targets = [("BASE PHOTO", int(0.10 * fps))]
    for i, cs in enumerate(cycle_starts):
        if i in (0, 2):
            qa_targets.append((f"WIPE #{i + 1} SPLIT", int((cs + wipe_dur * 0.52) * fps)))
        qa_targets.append((f"#{i + 1} {steps[i]['label']}", int((cs + wipe_dur + 0.35) * fps)))
    qa_targets.append(("FINALE", int((total_sec - 0.30) * fps)))

    return {
        "total_sec": total_sec,
        "beat_sec": beat_sec,
        "default_audio": "sfx-only",
        "sfx_events": sfx_events,
        "render_frame": render_frame,
        "qa_targets": qa_targets,
        "cover_frame": int((cycle_starts[0] + wipe_dur * 0.50) * fps),
    }

# =============================================================================
# Standalone CLI Entrypoint (--config-json primary + --manifest compatible)
# =============================================================================

def _rel_str(target: Path) -> str:
    try:
        return target.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except Exception:
        return target.as_posix()


def render_video(cfg: Dict[str, Any], base_dir: Path, out_dir: str, override_fps: Optional[int] = None) -> Dict[str, Any]:
    out_root = Path(out_dir).resolve()
    outputs_dir = out_root / "outputs"
    work_dir = out_root / "work"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    fps = int(override_fps or cfg.get("fps", 60))
    font_path = find_cjk_font(cfg.get("font"))
    ffmpeg_exe = find_ffmpeg()
    if not ffmpeg_exe:
        raise RuntimeError("ffmpeg binary not found in PATH or imageio_ffmpeg.")

    plan = build_plan(cfg, base_dir, font_path, fps, ffmpeg_exe)
    total_sec = float(plan["total_sec"])
    total_frames = int(round(total_sec * fps))
    audio_mode = str(cfg.get("audio", plan["default_audio"]))

    wav_tmp = str(work_dir / "_audio_tmp.wav")
    mp4_out = outputs_dir / "final.mp4"
    build_audio_wav(wav_tmp, total_sec, float(plan["beat_sec"]), audio_mode, plan["sfx_events"], ffmpeg_exe)

    qa_targets: List[Tuple[str, int]] = [(lbl, max(0, min(total_frames - 1, fn))) for lbl, fn in plan["qa_targets"]]
    qa_needed = {fn for _, fn in qa_targets}
    qa_captured: Dict[int, np.ndarray] = {}
    cover_idx = max(0, min(total_frames - 1, int(plan["cover_frame"])))
    cover_rgb: Optional[np.ndarray] = None

    ff_proc = subprocess.Popen(
        [
            ffmpeg_exe, "-y",
            "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
            "-i", wav_tmp,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-shortest",
            str(mp4_out),
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    log(f"[swatch-wipe-look] Rendering {total_frames} frames ({total_sec:.2f}s @ {fps}fps) | audio={audio_mode}")
    render_fn = plan["render_frame"]

    try:
        for f_idx in range(total_frames):
            frame = render_fn(f_idx)
            if f_idx in qa_needed:
                qa_captured[f_idx] = frame.copy()
            if f_idx == cover_idx:
                cover_rgb = frame.copy()

            if ff_proc.stdin is not None:
                ff_proc.stdin.write(frame.tobytes())

            if (f_idx + 1) % max(1, fps * 3) == 0 or f_idx == total_frames - 1:
                log(f"  [progress] {f_idx + 1}/{total_frames} ({(f_idx + 1) * 100.0 / total_frames:.0f}%)")
    finally:
        if ff_proc.stdin is not None:
            ff_proc.stdin.close()
        err = ff_proc.stderr.read() if ff_proc.stderr else b""
        rc = ff_proc.wait()
        if os.path.exists(wav_tmp):
            try:
                os.remove(wav_tmp)
            except OSError:
                pass
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed (rc={rc}): {err.decode('utf-8', errors='ignore')[-800:]}")

    cover_path = work_dir / "cover.jpg"
    if cover_rgb is not None:
        Image.fromarray(cover_rgb).save(str(cover_path), quality=94)

    qa_path = work_dir / "qa_contact_sheet.jpg"
    n_t = len(qa_targets)
    cols = min(5, max(3, int(math.ceil(math.sqrt(n_t * 1.4)))))
    rows = int(math.ceil(n_t / cols))
    tw, th, hdr_h = 270, 480, 34
    sheet = Image.new("RGB", (cols * tw, rows * (th + hdr_h)), (18, 18, 22))
    dr = ImageDraw.Draw(sheet)
    qa_font = load_font(font_path, 18)
    for idx, (lbl, fn) in enumerate(qa_targets):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * (th + hdr_h)
        dr.rectangle([x0, y0, x0 + tw, y0 + hdr_h], fill=(12, 12, 16))
        dr.text((x0 + 8, y0 + 6), f"{lbl} ({fn / fps:.2f}s)", font=qa_font, fill=(255, 224, 96))
        if fn in qa_captured:
            sheet.paste(Image.fromarray(qa_captured[fn]).resize((tw, th), Image.LANCZOS), (x0, y0 + hdr_h))
    sheet.save(str(qa_path), quality=90)

    result = {
        "status": "success",
        "skill": "swatch-wipe-look",
        "artifact": {
            "relative_path": _rel_str(mp4_out),
            "path": str(mp4_out),
            "duration_sec": round(total_sec, 3),
            "fps": fps,
            "resolution": f"{W}x{H}",
        },
        "qa": {
            "keyframes_relative_path": _rel_str(qa_path),
            "keyframes_path": str(qa_path),
            "cover_relative_path": _rel_str(cover_path),
        },
        "checks": {
            "glyph_coverage": "ok" if font_path else "fallback",
            "external_network_urls": 0,
            "audio_mode": audio_mode,
        },
        "visual_review": "not_performed",
    }
    print(json.dumps(result, ensure_ascii=False))
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="swatch-wipe-look 1080x1920 60fps Renderer")
    ap.add_argument("--out", required=True, help="Output directory (writes outputs/final.mp4 and work/qa_contact_sheet.jpg)")
    ap.add_argument("--config-json", default=None, help="Inline JSON config string (recommended single-command mode)")
    ap.add_argument("--manifest", "--config", dest="manifest", default=None, help="Path to JSON config file (or '-' for stdin)")
    ap.add_argument("--fps", type=int, default=None, help="Optional FPS override")
    args = ap.parse_args()

    try:
        if args.config_json:
            cfg = json.loads(args.config_json)
            base_dir = Path.cwd()
        elif args.manifest:
            if args.manifest == "-":
                cfg = json.loads(sys.stdin.read())
                base_dir = Path.cwd()
            else:
                mf = Path(args.manifest).resolve()
                cfg = json.loads(mf.read_text(encoding="utf-8"))
                base_dir = mf.parent
        else:
            raise ValueError("Provide either --config-json '<JSON>' or --manifest <path>.")
        render_video(cfg, base_dir, args.out, override_fps=args.fps)
    except Exception as exc:
        err_obj = {
            "status": "failed",
            "skill": "swatch-wipe-look",
            "error": {"code": type(exc).__name__, "message": str(exc)},
        }
        print(json.dumps(err_obj, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
