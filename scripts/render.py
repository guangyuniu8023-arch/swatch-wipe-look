#!/usr/bin/env python3
"""
Morph Trigger Studio — 4-Engine 1080x1920 60fps Viral AI Transformation Compositor
==================================================================================
Shares one proven viral kernel (identity-locked subject + intuitive visual trigger
+ high-contrast controlled transformation), delivered via 4 visually & interactively
DISTINCT 60fps engines:

  1. item-card-tryon        : Real visual product/wig/outfit cards fly onto the subject & fuse
  2. swatch-wipe-look       : Pantone color-swatch ribbon sweeps across frame (live split-screen wipe)
  3. slot-gacha-morph       : Arcade neon slot-machine reel spins, decelerates, locks + SSR gold burst
  4. casting-grid-spotlight : 2x3 cinema casting monitor wall — develops B&W -> full-screen hero zoom -> all-6 finale

Supports seamless mixing of AI-edited images and AI-generated video clips (I2V / FLF)
with automatic bounded alignment, procedural per-engine audio/SFX synthesis, and QA export.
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

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

W, H = 1080, 1920


# =============================================================================
# Shared Utilities: FFmpeg, Fonts, Alignment, Video Clips, Math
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
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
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


def resolve_path(manifest_dir: Path, raw_path: str) -> str:
    p = Path(raw_path)
    if p.is_absolute():
        return str(p)
    cand = (manifest_dir / p).resolve()
    return str(cand) if cand.exists() else str(p.resolve())


def load_rgb(path: str) -> np.ndarray:
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    return np.asarray(im, dtype=np.uint8)


def fit_cover(img: np.ndarray, tw: int, th: int) -> np.ndarray:
    h, w = img.shape[:2]
    if w == tw and h == th:
        return img.copy()
    scale = max(tw / w, th / h)
    nw = max(tw, int(round(w * scale)))
    nh = max(th, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LANCZOS4
    resized = cv2.resize(img, (nw, nh), interpolation=interp)
    x0 = (nw - tw) // 2
    y0 = (nh - th) // 2
    return resized[y0 : y0 + th, x0 : x0 + tw].copy()


def safe_align(base_rgb: np.ndarray, var_rgb: np.ndarray) -> Tuple[np.ndarray, Tuple[float, float]]:
    h, w = base_rgb.shape[:2]
    y1, y2 = int(h * 0.12), int(h * 0.88)
    x1, x2 = int(w * 0.12), int(w * 0.88)
    gb = cv2.cvtColor(base_rgb[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY).astype(np.float32)
    gv = cv2.cvtColor(var_rgb[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY).astype(np.float32)
    eb = cv2.magnitude(cv2.Sobel(gb, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gb, cv2.CV_32F, 0, 1, ksize=3))
    ev = cv2.magnitude(cv2.Sobel(gv, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gv, cv2.CV_32F, 0, 1, ksize=3))
    win = cv2.createHanningWindow((eb.shape[1], eb.shape[0]), cv2.CV_32F)
    (dx, dy), resp = cv2.phaseCorrelate(ev * win, eb * win)
    if abs(dx) > w * 0.045 or abs(dy) > h * 0.045 or math.hypot(dx, dy) < 1.2 or resp < 0.08:
        return var_rgb, (0.0, 0.0)

    def ncc(a: np.ndarray, b: np.ndarray) -> float:
        am, bm = a - a.mean(), b - b.mean()
        return float(np.sum(am * bm) / (np.linalg.norm(am) * np.linalg.norm(bm) + 1e-6))

    s0 = ncc(eb, ev)
    M = np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype=np.float32)
    shifted = cv2.warpAffine(var_rgb, M, (w, h), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    gs = cv2.cvtColor(shifted[y1:y2, x1:x2], cv2.COLOR_RGB2GRAY).astype(np.float32)
    es = cv2.magnitude(cv2.Sobel(gs, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gs, cv2.CV_32F, 0, 1, ksize=3))
    s1 = ncc(eb, es)
    if s1 > s0 + 0.015 and s1 > 0.25:
        return shifted, (float(dx), float(dy))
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


def zoom_crop(rgb: np.ndarray, zoom: float) -> np.ndarray:
    if zoom <= 1.0008:
        return rgb
    h, w = rgb.shape[:2]
    zw = max(w, int(round(w * zoom)))
    zh = max(h, int(round(h * zoom)))
    z = cv2.resize(rgb, (zw, zh), interpolation=cv2.INTER_LINEAR)
    ox = (zw - w) // 2
    oy = (zh - h) // 2
    return z[oy : oy + h, ox : ox + w]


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
    def __init__(self, path: str, tw: int, th: int):
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open video clip: {path}")
        self.fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        if self.fps < 1.0 or self.fps > 240.0:
            self.fps = 30.0
        self.frames: List[np.ndarray] = []
        while True:
            ok, bgr = cap.read()
            if not ok:
                break
            self.frames.append(fit_cover(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), tw, th))
        cap.release()
        if not self.frames:
            raise RuntimeError(f"Empty video clip: {path}")
        self.duration = len(self.frames) / self.fps

    def at(self, local_t: float, loop: bool = False) -> np.ndarray:
        if local_t <= 0.0:
            return self.frames[0]
        idx = int(round(local_t * self.fps))
        if loop:
            return self.frames[idx % len(self.frames)]
        return self.frames[min(idx, len(self.frames) - 1)]


# =============================================================================
# Procedural Per-Engine Audio & Tactile SFX Synthesizer (Pure NumPy)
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


def _sfx_snap(sr: int, idx: int, is_finale: bool = False, amp: float = 0.48) -> np.ndarray:
    dur = 0.62 if is_finale else 0.32
    t = np.arange(int(sr * dur)) / sr
    pop = np.sin(2.0 * np.pi * np.cumsum(105.0 + 280.0 * np.exp(-t * 50.0)) / sr) * np.exp(-t * 32.0) * 0.75
    notes = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
    fc = notes[idx % len(notes)]
    chime = (np.sin(2.0 * np.pi * fc * t) * 0.42 + np.sin(3.0 * np.pi * fc * t) * 0.16) * np.exp(-t * (5.5 if is_finale else 11.0))
    m = (pop + chime) * amp
    return np.column_stack([m, m])


def _sfx_tick(sr: int, pitch: float = 1150.0, amp: float = 0.30) -> np.ndarray:
    """Crisp mechanical slot-machine ratchet click."""
    n = int(sr * 0.026)
    t = np.arange(n) / sr
    sig = (np.sin(2.0 * np.pi * pitch * t) + 0.5 * np.sin(2.0 * np.pi * pitch * 2.3 * t)) * np.exp(-t * 165.0) * amp
    return np.column_stack([sig, sig])


def _sfx_ding_ssr(sr: int, is_ssr: bool = False, amp: float = 0.54) -> np.ndarray:
    dur = 1.25 if is_ssr else 0.48
    t = np.arange(int(sr * dur)) / sr
    if not is_ssr:
        m = (np.sin(2.0 * np.pi * 1046.5 * t) * 0.55 + np.sin(2.0 * np.pi * 1568.0 * t) * 0.32) * np.exp(-t * 8.5) * amp
        return np.column_stack([m, m])
    # Blazing SSR golden bell arpeggio + deep sub drop
    sub = np.sin(2.0 * np.pi * np.cumsum(44.0 + 95.0 * np.exp(-t * 9.0)) / sr) * np.exp(-t * 3.0) * 0.62
    ch = (
        np.sin(2.0 * np.pi * 523.25 * t)
        + np.sin(2.0 * np.pi * 659.25 * t)
        + np.sin(2.0 * np.pi * 783.99 * t)
        + np.sin(2.0 * np.pi * 1046.50 * t)
        + np.sin(2.0 * np.pi * 1318.51 * t) * 0.7
    ) * 0.15 * np.exp(-t * 2.4) * np.minimum(1.0, t / 0.015)
    L = (sub + ch * 1.06) * amp
    R = (sub + ch * 0.94) * amp
    return np.column_stack([L, R])


def _sfx_shutter(sr: int, rng: np.random.Generator, amp: float = 0.44) -> np.ndarray:
    """Realistic dual-blade DSLR mechanical camera shutter click."""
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
    """Synthesize pure tactile motion SFX (no background music by default).
    If `audio_mode` points to an existing local audio file (.mp3/.wav/.m4a/.mp4),
    mixes it cleanly underneath the motion SFX.
    """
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

    # Layer crisp, studio-punchy motion SFX (boosted cleanly when standalone without BGM)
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
# ENGINE 2: swatch-wipe-look (Pantone Color-Swatch Curtain Split-Screen Wipe)
# =============================================================================

def make_swatch_ribbon_rgba(
    color_rgb: Tuple[int, int, int],
    label: str,
    code: str,
    font_big: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    font_sm: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> np.ndarray:
    """Build a crisp full-width Pantone color-swatch sweeping bar (1080 x 140 RGBA)."""
    rh = 140
    bar_h = 84
    y_top = (rh - bar_h) // 2
    cv = Image.new("RGBA", (W, rh), (0, 0, 0, 0))

    # Soft directional drop shadow beneath the ribbon
    sh = Image.new("RGBA", (W, rh), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([0, y_top + 6, W, y_top + bar_h + 10], fill=(0, 0, 0, 145))
    cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(9)))

    dr = ImageDraw.Draw(cv)
    # Main vibrant Pantone color bar
    dr.rectangle([0, y_top, W, y_top + bar_h], fill=(color_rgb[0], color_rgb[1], color_rgb[2], 248))
    # Razor-bright scan seam at bottom edge
    dr.rectangle([0, y_top + bar_h - 5, W, y_top + bar_h], fill=(255, 255, 255, 255))
    dr.rectangle([0, y_top, W, y_top + 3], fill=(255, 255, 255, 195))

    # Crisp white Pantone label card inset on the right half
    card_w = 532
    card_x = W - card_w - 36
    dr.rounded_rectangle([card_x, y_top + 10, card_x + card_w, y_top + bar_h - 10], radius=12, fill=(255, 255, 255, 252))
    # Mini swatch chip inside card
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
    """Classic iconic Pantone physical color chip stamp pinned cleanly at top-left."""
    cw, ch = 266, 276
    m = 20
    cv = Image.new("RGBA", (cw + m * 2, ch + m * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", cv.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([m, m + 7, m + cw, m + ch + 7], radius=18, fill=(0, 0, 0, 125))
    cv = Image.alpha_composite(cv, sh.filter(ImageFilter.GaussianBlur(9)))

    dr = ImageDraw.Draw(cv)
    dr.rounded_rectangle([m, m, m + cw, m + ch], radius=18, fill=(252, 252, 250, 244))
    # Upper color block
    dr.rounded_rectangle([m + 14, m + 14, m + cw - 14, m + 166], radius=12, fill=(color_rgb[0], color_rgb[1], color_rgb[2], 255))
    # Top index micro badge
    dr.rounded_rectangle([m + 24, m + 24, m + 98, m + 54], radius=8, fill=(0, 0, 0, 115))
    dr.text((m + 34, m + 28), idx_str, font=font_sm, fill=(255, 255, 255, 250))
    # Bottom Pantone typography
    dr.text((m + 18, m + 178), label, font=font_big, fill=(18, 18, 22, 255))
    if code:
        dr.text((m + 18, m + 232), code, font=font_sm, fill=(102, 106, 114, 255))
    return np.asarray(cv, dtype=np.uint8)


def build_engine_swatch_wipe(cfg: Dict[str, Any], manifest_dir: Path, font_path: Optional[str], fps: int):
    steps_cfg = cfg["steps"]
    N = len(steps_cfg)
    beat_sec = float(cfg.get("beat_sec", 2.05))
    hold_outro = float(cfg.get("hold_outro_sec", 2.8))
    align_mode = str(cfg.get("align", "auto")).lower()

    base_fit = fit_cover(load_rgb(resolve_path(manifest_dir, cfg["base"])), W, H)
    font_big = load_font(font_path, 38)
    font_sm = load_font(font_path, 20)

    steps: List[Dict[str, Any]] = []
    for i, sc in enumerate(steps_cfg):
        v_img = fit_cover(load_rgb(resolve_path(manifest_dir, sc["image"])), W, H)
        if align_mode == "auto":
            v_img, shift = safe_align(base_fit, v_img)
            print(f"  [align] swatch {i + 1}: dx={shift[0]:+.1f} dy={shift[1]:+.1f}")
        col = hex_to_rgb(str(sc.get("color", "#D9A86C")))
        lbl = str(sc.get("label", f"COLOR {i + 1}"))
        code = str(sc.get("code", f"SWATCH 0{i + 1}"))
        vid = VideoClip(resolve_path(manifest_dir, sc["video"]), W, H) if sc.get("video") and os.path.isfile(resolve_path(manifest_dir, sc["video"])) else None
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

    # Timeline: initial 0.7s base hold, then N wipe cycles of beat_sec, then hold_outro
    lead_in = 0.70
    cycle_starts = [lead_in + i * beat_sec for i in range(N)]
    wipe_dur = beat_sec * 0.56
    total_sec = cycle_starts[-1] + beat_sec + (hold_outro - (beat_sec - wipe_dur))
    total_sec = max(total_sec, cycle_starts[-1] + wipe_dur + hold_outro)

    sfx_events: List[Tuple[str, float, Dict[str, Any]]] = []
    for i, cs in enumerate(cycle_starts):
        sfx_events.append(("whoosh", cs + 0.04, {"dur": wipe_dur * 0.92, "amp": 0.22}))
        sfx_events.append(("snap", cs + wipe_dur, {"idx": i, "finale": i == N - 1}))

    def render_frame(f_idx: int) -> np.ndarray:
        t = f_idx / float(fps)

        # Find current cycle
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

            # Active destination image (or video once wipe finishes)
            if st["video"] is not None and local_t >= wipe_dur:
                vt = local_t - wipe_dur
                vf = st["video"].at(vt)
                cur_img = cv2.addWeighted(vf, vt / 0.08, st["image"], 1.0 - vt / 0.08, 0) if vt < 0.08 else vf
            else:
                cur_img = st["image"]

            if local_t < wipe_dur:
                # LIVE TOP-TO-BOTTOM CURTAIN SPLIT-SCREEN WIPE!
                u = ease_in_out_cubic(local_t / wipe_dur)
                y_scan = int(round(u * H))
                frame = prev_img.copy()
                if y_scan > 0:
                    frame[:y_scan, :, :] = cur_img[:y_scan, :, :]
                # Overlay physical Pantone swatch ribbon right on the moving scanline!
                alpha_blit(frame, st["ribbon"], W / 2.0, float(y_scan), scale=1.0, opacity=1.0)
                completed_count = cur_cycle
                stamp_idx = cur_cycle - 1
                stamp_alpha = max(0.0, 1.0 - u * 3.0) if cur_cycle > 0 else 0.0
            else:
                # Wipe complete — admire full-bleed newly painted color look!
                dt_done = local_t - wipe_dur
                z = 1.0
                if cur_cycle == N - 1 and st["video"] is None:
                    z += 0.025 * min(1.0, dt_done / max(0.5, hold_outro))
                frame = zoom_crop(cur_img, z).copy()
                completed_count = cur_cycle + 1
                stamp_idx = cur_cycle
                stamp_alpha = min(1.0, dt_done / 0.22)

        # Draw subtle top-left physical Pantone chip stamp
        if stamp_idx >= 0 and stamp_alpha > 0.02:
            s_pop = 0.88 + 0.12 * ease_out_back(stamp_alpha)
            alpha_blit(frame, steps[stamp_idx]["stamp"], 172.0, 218.0, scale=s_pop, opacity=stamp_alpha)

        # Draw sleek bottom Color Palette Dock (interactive color chips)
        dock_w = N * 102 + 44
        dock_h = 92
        dx0 = (W - dock_w) // 2
        dy0 = 1768
        overlay = frame.copy()
        cv2.rectangle(overlay, (dx0, dy0), (dx0 + dock_w, dy0 + dock_h), (14, 15, 18), -1)
        frame = cv2.addWeighted(overlay, 0.58, frame, 0.42, 0)
        # Draw circular color chips
        for ci in range(N):
            cx = dx0 + 22 + ci * 102 + 51
            cy = dy0 + dock_h // 2
            col = steps[ci]["color"]
            is_active = ci == completed_count - 1
            is_done = ci < completed_count
            r = 30 if is_active else (24 if is_done else 19)
            draw_col = col if is_done else tuple(int(c * 0.45 + 60) for c in col)
            cv2.circle(frame, (cx, cy), r, draw_col, -1, cv2.LINE_AA)
            if is_active:
                cv2.circle(frame, (cx, cy), r + 6, (255, 255, 255), 3, cv2.LINE_AA)
            elif is_done:
                cv2.circle(frame, (cx, cy), r + 2, (255, 255, 255), 2, cv2.LINE_AA)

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
# Standalone Skill Entrypoint
# =============================================================================

def render_video(manifest_path: str, out_dir: str, override_fps: Optional[int] = None) -> Dict[str, Any]:
    mf = Path(manifest_path).resolve()
    cfg = json.loads(mf.read_text(encoding="utf-8"))
    out_path = Path(out_dir).resolve()
    out_path.mkdir(parents=True, exist_ok=True)

    fps = int(override_fps or cfg.get("fps", 60))
    font_path = find_cjk_font(cfg.get("font"))
    ffmpeg_exe = find_ffmpeg()

    plan = build_engine_swatch_wipe(cfg, mf.parent, font_path, fps)
    total_sec = float(plan["total_sec"])
    total_frames = int(round(total_sec * fps))
    audio_mode = str(cfg.get("audio", plan["default_audio"]))

    wav_tmp = str(out_path / "_audio_tmp.wav")
    mp4_out = str(out_path / "output.mp4")
    build_audio_wav(wav_tmp, total_sec, float(plan["beat_sec"]), audio_mode, plan["sfx_events"], ffmpeg_exe)

    qa_targets: List[Tuple[str, int]] = [(lbl, max(0, min(total_frames - 1, fn))) for lbl, fn in plan["qa_targets"]]
    qa_needed = {fn for _, fn in qa_targets}
    qa_captured: Dict[int, np.ndarray] = {}
    cover_idx = max(0, min(total_frames - 1, int(plan["cover_frame"])))
    cover_rgb: Optional[np.ndarray] = None

    ff_proc: Optional[subprocess.Popen] = None
    cv_writer: Optional[cv2.VideoWriter] = None
    if ffmpeg_exe:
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
                mp4_out,
            ],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
    else:
        cv_writer = cv2.VideoWriter(mp4_out, cv2.VideoWriter_fourcc(*"mp4v"), float(fps), (W, H))

    print(f"[swatch-wipe-look] Rendering {total_frames} frames ({total_sec:.2f}s @ {fps}fps) | audio={audio_mode}")
    render_fn = plan["render_frame"]

    try:
        for f_idx in range(total_frames):
            frame = render_fn(f_idx)
            if f_idx in qa_needed:
                qa_captured[f_idx] = frame.copy()
            if f_idx == cover_idx:
                cover_rgb = frame.copy()

            if ff_proc is not None and ff_proc.stdin is not None:
                ff_proc.stdin.write(frame.tobytes())
            elif cv_writer is not None:
                cv_writer.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))

            if (f_idx + 1) % max(1, fps * 3) == 0 or f_idx == total_frames - 1:
                print(f"  [progress] {f_idx + 1}/{total_frames} ({(f_idx + 1) * 100.0 / total_frames:.0f}%)")
    finally:
        if ff_proc is not None:
            if ff_proc.stdin is not None:
                ff_proc.stdin.close()
            err = ff_proc.stderr.read() if ff_proc.stderr else b""
            rc = ff_proc.wait()
            if rc != 0:
                raise RuntimeError(f"ffmpeg failed (rc={rc}): {err.decode('utf-8', errors='ignore')[-800:]}")
        if cv_writer is not None:
            cv_writer.release()
        if os.path.exists(wav_tmp):
            try:
                os.remove(wav_tmp)
            except OSError:
                pass

    cover_path = str(out_path / "cover.jpg")
    if cover_rgb is not None:
        Image.fromarray(cover_rgb).save(cover_path, quality=94)

    qa_path = str(out_path / "qa_contact_sheet.jpg")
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
    sheet.save(qa_path, quality=90)

    summary = {
        "skill": "swatch-wipe-look",
        "output_mp4": mp4_out,
        "qa_contact_sheet": qa_path,
        "cover": cover_path,
        "duration_sec": round(total_sec, 3),
        "fps": fps,
        "resolution": f"{W}x{H}",
        "encoder": "ffmpeg-libx264-aac" if ffmpeg_exe else "opencv-mp4v",
        "font_used": font_path or "PIL-default",
    }
    print("[swatch-wipe-look] DONE:", json.dumps(summary, ensure_ascii=False))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="swatch-wipe-look 1080x1920 60fps Renderer")
    ap.add_argument("--manifest", required=True, help="Path to manifest.json")
    ap.add_argument("--out", required=True, help="Output directory")
    ap.add_argument("--fps", type=int, default=None, help="Optional FPS override")
    args = ap.parse_args()
    render_video(args.manifest, args.out, override_fps=args.fps)


if __name__ == "__main__":
    main()
