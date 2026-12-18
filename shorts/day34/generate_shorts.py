#!/usr/bin/env python3
"""
Day 34 YouTube Shorts (1080x1920, 60fps, 14.6s) — STRIKE BREAK 3D
High-retention 4-shot vertical production:
  - Shot 1 (0.00s - 2.50s, 150 frames): Blender 4.5 (EEVEE Next + RTX) 3D cinematic banana-curve flaming
                                        ball smashing a 100-PIN MEGA PYRAMID! (Clean Chrome fallback if --no-blender)
  - Shot 2 (2.50s - 6.20s, 222 frames): 60fps gameplay — LV.2 Hazard Bumper banana curve
                                        -> 0.00mm GOD POCKET hitstop strike!
  - Shot 3 (6.20s - 10.50s, 258 frames): 60fps gameplay — FEVER Flaming Meteor vs 100-PIN MEGA ALLEY!
  - Shot 4 (10.50s - 14.60s, 246 frames): 60fps gameplay — Foul-line slip -> Overhead 4K TV Smash (¥580,000!)
                                          -> Rebound straight into camera lens spiderweb crack!

Cross-platform: Windows (Blender 4.5 + RTX + Chrome GPU + Windows JP fonts) & Linux CI (SwiftShader + Noto CJK).
"""

import argparse
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import glob
import http.server
import io
import json
import math
import os
import platform
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY34_SHORTS_DIR = ROOT / "shorts" / "day34"
OUT_DIR = DAY34_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY34_SHORTS_DIR / "render_cache"
ASSETS_DIR = ROOT / "games" / "day34-strike-break-3d" / "assets"
MASCOT_PATH = ROOT / "shorts" / "assets" / "genkaikun.png"
OUT_DIR.mkdir(parents=True, exist_ok=True)
_MASCOT_CACHE = None


def load_mascot_120():
    global _MASCOT_CACHE
    if _MASCOT_CACHE is None and MASCOT_PATH.exists():
        _MASCOT_CACHE = Image.open(MASCOT_PATH).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
    return _MASCOT_CACHE

FPS = 60
T_SHOT1_END = 2.50
T_SHOT2_END = 6.20
T_SHOT3_END = 10.50
TOTAL_DUR = 14.60
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 876

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
IMPACT_PEAKS = [0.72, 4.18, 7.65, 11.35, 12.48]
BLAST_PEAKS = [0.72, 7.65, 11.35, 12.48]


# =============================================================================
# Cross-Platform Tool & Font Discovery
# =============================================================================

def find_ffmpeg() -> str:
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    p = shutil.which("ffmpeg")
    if p:
        return p
    if platform.system() == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        for pat in (
            os.path.join(local_app, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe"),
            os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
            r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
        ):
            matches = sorted(glob.glob(pat), reverse=True)
            if matches and os.path.exists(matches[0]):
                return matches[0]
    raise RuntimeError("FFmpeg binary not found.")


def find_blender() -> str | None:
    if os.environ.get("NO_BLENDER") == "1":
        return None
    env_bin = os.environ.get("BLENDER_BIN", "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    if platform.system() == "Windows":
        for cand in (
            r"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.4\blender.exe",
        ):
            if os.path.exists(cand):
                return cand
    return shutil.which("blender")


def find_browser() -> str:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin and (os.path.exists(env_bin) or shutil.which(env_bin)):
        return env_bin
    if platform.system() == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        for cand in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        ):
            if cand and os.path.exists(cand):
                return cand
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("No Chrome/Chromium binary found.")


def find_jp_font() -> str:
    cands = [
        r"C:\Windows\Fonts\NotoSansJP-Bold.otf",
        r"C:\Windows\Fonts\meiryob.ttc",
        r"C:\Windows\Fonts\YuGothB.ttc",
        r"C:\Windows\Fonts\msgothic.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    raise RuntimeError("No Japanese Bold font found.")


# =============================================================================
# Audio Synthesis: 138 BPM Cosmic Arcade BGM + Bowling/Explosion SFX + Edge TTS
# =============================================================================

def _smooth_env(n: int, sr: int, att_s: float = 0.008, rel_s: float = 0.02) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    na = min(n, max(1, int(att_s * sr)))
    nr = min(n, max(1, int(rel_s * sr)))
    env[:na] *= np.linspace(0.0, 1.0, na, dtype=np.float32)
    env[-nr:] *= np.linspace(1.0, 0.0, nr, dtype=np.float32)
    return env


def _pink_noise(n: int, seed: int = 1, tilt: float = 0.85, sr: int = 48000) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n).astype(np.float32)
    X = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    freqs[0] = 1.0
    X /= (freqs ** (tilt * 0.5))
    y = np.fft.irfft(X, n=n).astype(np.float32)
    mx = float(np.max(np.abs(y))) if len(y) else 1.0
    return y / max(mx, 1e-6)


def _fft_filter(sig: np.ndarray, sr: int, low_hz: float = 60.0, high_hz: float = 8000.0, slope: float = 2.0) -> np.ndarray:
    n = len(sig)
    if n < 8:
        return sig
    X = np.fft.rfft(sig)
    f = np.fft.rfftfreq(n, d=1.0 / sr)
    hp = 1.0 / (1.0 + (np.maximum(low_hz, 1.0) / np.maximum(f, 1.0)) ** (2.0 * slope))
    lp = 1.0 / (1.0 + (f / np.maximum(high_hz, 10.0)) ** (2.0 * slope))
    return np.fft.irfft(X * hp * lp, n=n).astype(np.float32)


def _reverb(left: np.ndarray, right: np.ndarray, sr: int, wet: float = 0.16):
    taps = [(0.023, 0.34), (0.047, 0.25), (0.089, 0.18), (0.141, 0.12)]
    ol = left.copy()
    or_ = right.copy()
    for d_s, g in taps:
        d = int(d_s * sr)
        if d < len(left):
            ol[d:] += right[:-d] * g * wet
            or_[d:] += left[:-d] * g * wet
    return ol, or_


NARRATION_CUES = [
    (0.08, "100本ピンを、バナナ魔球でぶっ壊してみた！", "+22%", "+8Hz"),
    (2.75, "赤い障害物を、ギリギリでかわしてゴッドポケット！", "+20%", "+6Hz"),
    (6.45, "フィーバーメテオ覚醒！100本まとめて大爆砕！", "+22%", "+9Hz"),
    (10.65, "あっ滑りすぎた！4Kテレビ粉砕で、弁償58万！", "+22%", "+7Hz"),
    (12.55, "うわレンズ割れた！", "+26%", "+10Hz"),
]


def synthesize_tts_line(text: str, out_wav: Path, ffmpeg_bin: str, rate: str, pitch: str, sr: int = 48000) -> bool:
    try:
        import edge_tts
        mp3_path = out_wav.with_suffix(".mp3")

        async def _gen():
            comm = edge_tts.Communicate(text=text, voice="ja-JP-KeitaNeural", rate=rate, pitch=pitch)
            await comm.save(str(mp3_path))

        asyncio.run(_gen())
        if not mp3_path.exists() or mp3_path.stat().st_size < 200:
            return False
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(mp3_path), "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        mp3_path.unlink(missing_ok=True)
        return out_wav.exists() and out_wav.stat().st_size > 400
    except Exception as e:
        print(f"[TTS WARN] Failed for '{text}': {e}")
        return False


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str):
    sr = 48000
    n_samples = int(total_dur * sr)
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # 1. Energetic 138 BPM Cosmic Arcade BGM
    bpm = 138.0
    step_dur = 60.0 / bpm / 2.0  # 8th notes
    n_steps = int(total_dur / step_dur)
    bass_notes = [110.0, 110.0, 130.81, 146.83, 98.0, 98.0, 123.47, 130.81]
    lead_notes = [440.0, 523.25, 659.25, 587.33, 659.25, 783.99, 659.25, 523.25]

    for i in range(n_steps):
        t_step = i * step_dur
        s0 = int(t_step * sr)
        s_len = min(int(step_dur * 0.96 * sr), n_samples - s0)
        if s_len < 16:
            continue
        lt = np.arange(s_len, dtype=np.float32) / sr
        hype = 1.12 if t_step < T_SHOT3_END else 0.72

        # Kick on every quarter beat (even 8th)
        if i % 2 == 0:
            fk = 155.0 * np.exp(-lt * 28.0) + 46.0
            kick = np.sin(2 * math.pi * np.cumsum(fk) / sr) * np.exp(-lt * 11.5) * 0.34 * hype
            bgm_l[s0:s0 + s_len] += kick
            bgm_r[s0:s0 + s_len] += kick

        # Crisp offbeat hi-hat
        if i % 2 == 1:
            hh = _fft_filter(_pink_noise(s_len, seed=200 + i, tilt=0.2, sr=sr), sr, 6000.0, 14000.0) * np.exp(-lt * 28.0) * 0.08 * hype
            bgm_l[s0:s0 + s_len] += hh * 0.9
            bgm_r[s0:s0 + s_len] += hh * 1.1

        # Driving synth bass
        fb = bass_notes[(i // 2) % len(bass_notes)] * (1.0 if i % 2 == 0 else 1.5)
        bass = np.tanh(np.sin(2 * math.pi * fb * lt) * 2.2) * np.exp(-lt * 7.5) * 0.11 * hype
        bgm_l[s0:s0 + s_len] += bass
        bgm_r[s0:s0 + s_len] += bass

        # Bright arcade lead riff
        if t_step < T_SHOT3_END:
            fl = lead_notes[i % len(lead_notes)]
            lead = (np.sin(2 * math.pi * fl * lt) + 0.35 * np.sin(4 * math.pi * fl * lt)) * np.exp(-lt * 6.5) * 0.048 * hype
            pan = 0.35 if i % 2 == 0 else 0.65
            bgm_l[s0:s0 + s_len] += lead * pan
            bgm_r[s0:s0 + s_len] += lead * (1.0 - pan)

    bgm_l, bgm_r = _reverb(bgm_l, bgm_r, sr, wet=0.14)

    # 2. Layered Bowling, 100-Pin Explosion, TV Glass Shatter & Lens Crack SFX
    def add_sfx(t_ev: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig_l), n_samples - idx)
            sfx_l[idx:idx + ln] += sig_l[:ln]
            sfx_r[idx:idx + ln] += sig_r[:ln]

    def sfx_roll(t0: float, dur: float, gain: float = 0.25):
        ln = int(dur * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        rum = _fft_filter(_pink_noise(ln, seed=int(t0 * 1000) + 1, tilt=1.1, sr=sr), sr, 75.0, 420.0)
        rum *= _smooth_env(ln, sr, 0.08, 0.12) * gain * (0.7 + 0.3 * (lt / dur))
        add_sfx(t0, rum)

    def sfx_pin_boom(t0: float, massive: bool, gain: float = 1.0):
        ln = int((1.15 if massive else 0.65) * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        fb = 165.0 * np.exp(-lt * 14.0) + 38.0
        sub = np.sin(2 * math.pi * np.cumsum(fb) / sr) * np.exp(-lt * (6.0 if massive else 10.0)) * 0.65
        add_sfx(t0, (sub * gain).astype(np.float32))
        taps = 22 if massive else 10
        for k in range(taps):
            tl = int(0.11 * sr)
            tt = np.arange(tl, dtype=np.float32) / sr
            fc = 950.0 + (k * 137) % 1600
            tap = _fft_filter(_pink_noise(tl, seed=500 + k + int(t0 * 100), tilt=0.25, sr=sr), sr, fc * 0.7, fc * 1.4)
            tap *= np.exp(-tt * 28.0) * (0.34 if massive else 0.28) * (1.0 - k / (taps + 8)) * gain
            pan = 0.3 + 0.4 * ((k * 3) % 7) / 6.0
            add_sfx(t0 + k * (0.024 if massive else 0.030), (tap * pan * 1.3).astype(np.float32), (tap * (1.0 - pan) * 1.3).astype(np.float32))

    def sfx_tv_smash(t0: float):
        ln = int(0.75 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        glass = _fft_filter(_pink_noise(ln, seed=901, tilt=0.05, sr=sr), sr, 2400.0, 10800.0) * np.exp(-lt * 8.5) * 0.62
        fb = 180.0 * np.exp(-lt * 16.0) + 42.0
        boom = np.sin(2 * math.pi * np.cumsum(fb) / sr) * np.exp(-lt * 10.0) * 0.48
        add_sfx(t0, (glass + boom).astype(np.float32))
        # Cash register "¥580,000!" double bell chime!
        for k, f in enumerate((1318.5, 1760.0)):
            bl = int(0.32 * sr)
            bt = np.arange(bl, dtype=np.float32) / sr
            bell = np.sin(2 * math.pi * f * bt) * np.exp(-bt * 8.0) * 0.24
            add_sfx(t0 + 0.26 + k * 0.11, bell.astype(np.float32))

    def sfx_lens_crack(t0: float):
        ln = int(0.55 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        fb = 210.0 * np.exp(-lt * 19.0) + 34.0
        thud = np.sin(2 * math.pi * np.cumsum(fb) / sr) * np.exp(-lt * 9.0) * 0.78
        cr = _fft_filter(_pink_noise(ln, seed=991, tilt=0.05, sr=sr), sr, 2600.0, 11000.0) * np.exp(-lt * 14.0) * 0.60
        add_sfx(t0, ((thud + cr) * _smooth_env(ln, sr, 0.001, 0.04)).astype(np.float32))

    # Shot 1: Blender hook roll + massive 100-pin blast!
    sfx_roll(0.05, 0.66, 0.28)
    sfx_pin_boom(0.72, massive=True, gain=1.05)
    # Shot 2: Banana curve roll + GOD POCKET hitstop!
    sfx_roll(2.85, 1.32, 0.24)
    sfx_pin_boom(4.18, massive=False, gain=1.0)
    # Shot 3: FEVER Meteor roll + 100-pin explosion!
    sfx_roll(6.50, 1.15, 0.30)
    sfx_pin_boom(7.65, massive=True, gain=1.12)
    # Shot 4: Foul slip whoosh -> TV smash -> lens crack!
    sfx_roll(10.75, 0.58, 0.20)
    sfx_tv_smash(11.35)
    sfx_lens_crack(12.48)

    sfx_l, sfx_r = _reverb(sfx_l, sfx_r, sr, wet=0.18)

    # 3. Neural Japanese VO + sidechain ducking + -14 LUFS mastering!
    with tempfile.TemporaryDirectory() as tmpd:
        prev_end = 0
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            cw = Path(tmpd) / f"cue_{idx}.wav"
            if synthesize_tts_line(line_txt, cw, ffmpeg_bin=ffmpeg_bin, rate=rate, pitch=pitch, sr=sr):
                with wave.open(str(cw), "rb") as wf:
                    arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                pk = float(np.max(np.abs(arr))) if len(arr) else 0.0
                if pk > 0.01:
                    arr = (arr / pk) * 0.90
                s0 = max(int(cue_t * sr), prev_end + int(0.03 * sr))
                ln = min(len(arr), n_samples - s0)
                if ln > 0:
                    voice[s0:s0 + ln] += arr[:ln] * _smooth_env(ln, sr, 0.006, 0.016)
                    prev_end = s0 + ln

    active = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.075 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    duck = 1.0 - 0.65 * np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)

    mix_l = np.tanh((bgm_l * duck * 0.85 + sfx_l * 0.96 + voice * 1.12) * 0.92) * 0.92
    mix_r = np.tanh((bgm_r * duck * 0.85 + sfx_r * 0.96 + voice * 1.12) * 0.92) * 0.92
    stereo = np.column_stack([
        np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16),
        np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16),
    ])

    raw_wav = wav_path.with_name(wav_path.stem + "_raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    master_af = "aresample=48000,highpass=f=32,loudnorm=I=-14:TP=-1.5:LRA=11"
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(raw_wav), "-af", master_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)


# =============================================================================
# Kinetic Broadcast Overlay (Hook Title + DAY 22 Badge + Subtitles + Impact FX)
# =============================================================================

def draw_overlay(frame_img: Image.Image, t: float, segments: list, font_path: str, fonts: dict) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    impact_pulse = max((math.exp(-(t - pt) * 12.0) for pt in IMPACT_PEAKS if 0.0 <= t - pt < 0.28), default=0.0)
    blast_pulse = max((math.exp(-(t - bt) * 10.5) for bt in BLAST_PEAKS if 0.0 <= t - bt < 0.30), default=0.0)

    if impact_pulse > 0.05:
        zoom = 1.0 + 0.045 * impact_pulse
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(18 * impact_pulse * math.sin(t * 96.0))
        dy = int(18 * impact_pulse * math.cos(t * 82.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    if blast_pulse > 0.16:
        sh = int(12 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        dtc = abs(t - ct)
        if dtc < 0.06:
            flash = max(flash, (1.0 - dtc / 0.06) ** 2.0 * 0.65)
    for bt in BLAST_PEAKS:
        dtb = t - bt
        if 0.0 <= dtb < 0.08:
            flash = max(flash, (1.0 - dtb / 0.08) ** 1.6 * 0.45)

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top 12px red -> yellow gradient brand bar (Day 32+ SHORTS_RULES)
    for gx in range(0, W, 12):
        r_ratio = gx / max(1, W - 1)
        cr = 255
        cg = int(42 + 190 * r_ratio)
        cb = int(52 * (1.0 - r_ratio))
        draw.rectangle((gx, 0, gx + 12, 12), fill=(cr, cg, cb, 255))

    # Top dark scrim so hook text pops cleanly
    for gy in range(12, 260, 14):
        alpha = int(180 * (1.0 - (gy - 12) / 248.0) ** 1.45)
        draw.rectangle((0, gy, W, gy + 14), fill=(4, 8, 22, alpha))

    def draw_rich_line(cx: int, y: int, tokens: list, base_key: str, base_sz: int, outer: int = 12):
        max_w = W - 64
        font = fonts[base_key]
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        total_w = sum(widths)
        if total_w > max_w and total_w > 0:
            font = ImageFont.truetype(font_path, max(26, int(base_sz * (max_w / total_w))))
            widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
            total_w = sum(widths)
        x = cx - total_w * 0.5
        for (tx, col), tw in zip(tokens, widths):
            draw.text((x, y), tx, font=font, fill=col + (255,), stroke_width=outer, stroke_fill=(4, 8, 20, 255))
            x += tw

    # Fixed Genkai-kun mascot (120x120 top-left) + DAY 34 badge neatly beside it
    mascot = load_mascot_120()
    if mascot is not None:
        overlay.alpha_composite(mascot, (18, 20))
    badge_x = 148 if mascot is not None else 28
    draw.rounded_rectangle((badge_x, 38, badge_x + 158, 90), radius=12, fill=(6, 14, 38, 232), outline=(254, 224, 71, 255), width=3)
    draw.text((badge_x + 20, 48), "DAY 34", font=fonts["mini"], fill=(254, 224, 71, 255))

    # Active segment hook title & bottom punchline caption (placed below mascot y=150!)
    for (t0, t1, hook_tokens, sub_tokens) in segments:
        if t0 <= t < t1:
            draw_rich_line(W // 2, 148, hook_tokens, "hook", 54, outer=13)
            if sub_tokens:
                draw.rounded_rectangle((64, H - 255, W - 64, H - 155), radius=20, fill=(4, 8, 24, 214), outline=(56, 189, 248, 185), width=3)
                draw_rich_line(W // 2, H - 232, sub_tokens, "sub", 44, outer=10)
            break

    # Final 1.0s: "100日まであと66日" + NEXT silhouette pill (Day 32+ SHORTS_RULES)
    if t >= TOTAL_DUR - 1.0:
        draw.rounded_rectangle((W - 418, 38, W - 26, 118), radius=16, fill=(10, 14, 34, 236), outline=(254, 224, 71, 255), width=3)
        draw.text((W - 396, 48), "100日まであと66日", font=fonts["mini"], fill=(254, 224, 71, 255))
        draw.text((W - 396, 82), "NEXT: ???", font=ImageFont.truetype(font_path, 22), fill=(186, 230, 253, 255))

    # Thin progress bar along very bottom edge
    prog = min(1.0, max(0.0, t / TOTAL_DUR))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(254, 224, 71, 255))

    out = Image.alpha_composite(img, overlay).convert("RGB")
    if flash > 0.02:
        white = Image.new("RGB", (W, H), (255, 255, 255))
        out = Image.blend(out, white, min(0.75, flash))
    return out


def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    O = (251, 146, 60)
    R = (251, 113, 133)
    return [
        (0.00, 1.30, [("100本ピン", Y), ("一撃で倒せる!?", W)], [("バナナ魔球で ", C), ("100本まとめて突撃!!", Y)]),
        (1.30, T_SHOT1_END, [("100本ピン", Y), ("一撃で倒せる!?", W)], [("★ ", Y), ("100本まとめて吹き飛んだｗｗ", O)]),
        (T_SHOT1_END, 4.45, [("赤バンパー紙一重で", C), ("神カーブ!!", Y)], [("障害物を回避して → ", W), ("急カーブ!!", C)]),
        (4.45, T_SHOT2_END, [("赤バンパー紙一重で", C), ("神カーブ!!", Y)], [("GOD POCKET!! ", Y), ("完璧なポケット着弾!!", W)]),
        (T_SHOT2_END, 8.60, [("全部倒れる？ ", Y), ("残る？", R)], [("炎のメテオ球で ", O), ("ピン100本に突撃!!", W)]),
        (8.60, T_SHOT3_END, [("全部倒れる？ ", Y), ("残る？", R)], [("爽快ドミノ爆発!! ", Y), ("全部ぶっ飛んだ!!", C)]),
        (T_SHOT3_END, 12.35, [("滑って", W), ("4Kテレビ弁償58万ｗ", R)], [("ファウルライン滑りで ", W), ("頭上テレビ直撃!!", R)]),
        (12.35, TOTAL_DUR + 0.1, [("滑って", W), ("4Kテレビ弁償58万ｗ", R)], [("跳ね返り直撃 ", W), ("レンズ粉砕したｗｗ", R)]),
    ]


# =============================================================================
# Blender Hook Runner + Headless Chrome Worker
# =============================================================================

def ensure_blender_hook(blender_bin: str | None, hook_dir: Path, n_frames: int, samples: int, force_rerender: bool) -> bool:
    if not blender_bin:
        return False
    existing = sorted(hook_dir.glob("frame_*.jpg"))
    if not force_rerender and len(existing) >= n_frames:
        print(f"[Blender Hook] Reusing {len(existing)} cached frames in {hook_dir}")
        return True
    shutil.rmtree(hook_dir, ignore_errors=True)
    hook_dir.mkdir(parents=True, exist_ok=True)
    script_path = DAY34_SHORTS_DIR / "blender_hook_render.py"
    cmd = [
        blender_bin, "--background", "--python", str(script_path), "--",
        "--assets-dir", str(ASSETS_DIR),
        "--out-dir", str(hook_dir),
        "--fps", str(FPS),
        "--frames", str(n_frames),
        "--width", "1080", "--height", "1920",
        "--samples", str(samples),
    ]
    print(f"[Blender Hook] Rendering {n_frames} frames @ 1080x1920 60fps via EEVEE Next RTX...")
    t0 = time.time()
    subprocess.run(cmd, check=True)
    print(f"[Blender Hook] Done in {time.time() - t0:.1f}s!")
    return len(list(hook_dir.glob("frame_*.jpg"))) >= n_frames


def composite_blender_hook(hook_dir: Path, frames_dir: Path, n_frames: int, font_path: str, segments: list):
    fonts = {
        "hook": ImageFont.truetype(font_path, 54),
        "sub": ImageFont.truetype(font_path, 44),
        "mini": ImageFont.truetype(font_path, 28),
    }
    for i in range(n_frames):
        src = hook_dir / f"frame_{i + 1:04d}.jpg"
        raw = Image.open(src).convert("RGB")
        out = draw_overlay(raw, i / FPS, segments, font_path, fonts)
        out.save(frames_dir / f"frame_{i:04d}.jpg", quality=93)
    print(f"[Blender Hook] Composited {n_frames} frames with broadcast overlay.")


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass


def start_static_server(root: Path):
    handler = lambda *a, **kw: QuietHandler(*a, directory=str(root), **kw)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


class SimpleCDP:
    def __init__(self, ws_url: str, timeout: float = 120.0):
        rest = ws_url[5:]
        host_port, path = rest.split("/", 1)
        host, port = host_port.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\n"
            f"Host: {host_port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.sock.recv(4096)
        self.msg_id = 0

    def _send(self, text: str):
        payload = text.encode("utf-8")
        header = bytearray([0x81])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", n))
        mask = os.urandom(4)
        header.extend(mask)
        self.sock.sendall(bytes(header) + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def _recv_exact(self, n: int) -> bytes:
        out = bytearray()
        while len(out) < n:
            c = self.sock.recv(n - len(out))
            if not c:
                raise ConnectionError("WebSocket closed")
            out.extend(c)
        return bytes(out)

    def _recv_frame(self) -> str:
        while True:
            b1, b2 = self._recv_exact(2)
            op = b1 & 0x0F
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack("!H", self._recv_exact(2))[0]
            elif ln == 127:
                ln = struct.unpack("!Q", self._recv_exact(8))[0]
            if b2 & 0x80:
                mask = self._recv_exact(4)
                pl = self._recv_exact(ln)
                pl = bytes(b ^ mask[i % 4] for i, b in enumerate(pl))
            else:
                pl = self._recv_exact(ln)
            if op == 1:
                return pl.decode("utf-8", errors="replace")
            if op == 8:
                raise ConnectionError("WebSocket closed by server")
            if op == 9:
                pong = bytearray([0x8A, 0x80]) + os.urandom(4)
                self.sock.sendall(bytes(pong))

    def call(self, method: str, params: dict | None = None):
        self.msg_id += 1
        cid = self.msg_id
        self._send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self._recv_frame())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error: {msg['error']}")
                return msg.get("result", {})

    def eval_js(self, expr: str):
        res = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        return res.get("result", {}).get("value")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def render_chrome_worker(wid: int, scenario: str, f_start: int, f_end: int, port: int, browser: str, font_path: str, segments: list, frames_dir: Path):
    dt_sec = 1.0 / FPS
    fonts = {
        "hook": ImageFont.truetype(font_path, 54),
        "sub": ImageFont.truetype(font_path, 44),
        "mini": ImageFont.truetype(font_path, 28),
    }
    use_hw_gpu = platform.system() == "Windows" and not os.environ.get("CI") and os.environ.get("USE_SWIFTSHADER") != "1"
    time.sleep(wid * (0.35 if use_hw_gpu else 1.2))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    prof = tempfile.mkdtemp(prefix=f"cdp_d22_w{wid}_")
    flags = [
        browser, "--headless=new", "--no-sandbox", "--disable-dev-shm-usage",
        "--disable-extensions", "--mute-audio", "--remote-allow-origins=*",
        f"--user-data-dir={prof}", f"--remote-debugging-port={dbg_port}",
        "--window-size=540,960",
    ]
    if use_hw_gpu:
        flags += ["--use-gl=angle", "--use-angle=d3d11", "--ignore-gpu-blocklist"]
    else:
        flags += ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
    flags.append("about:blank")

    proc = subprocess.Popen(flags, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        ws_url = None
        for _ in range(200):
            if proc.poll() is not None:
                raise RuntimeError(f"Worker {wid}: Chrome exited early.")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=2.0) as resp:
                    for p in json.loads(resp.read()):
                        if p.get("type") == "page":
                            ws_url = p["webSocketDebuggerUrl"]
                            break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError(f"Worker {wid}: Failed to connect to Chrome.")

        cdp = SimpleCDP(ws_url, timeout=120.0)
        dpr = 2.0 if use_hw_gpu else 1.0
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": dpr, "mobile": True})
        cdp.call("Page.enable")
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day34-strike-break-3d/index.html?demo=1"})

        ready = False
        for _ in range(300):
            if cdp.eval_js("Boolean(window.__STRIKE_DEMO__ && window.__STRIKE_DEMO__.isReady().ready)"):
                ready = True
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {wid}: window.__STRIKE_DEMO__ did not become ready.")

        cdp.eval_js(f"window.__STRIKE_DEMO__.startScenario({json.dumps(scenario)});")
        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            cdp.eval_js(f"window.__STRIKE_DEMO__.step({dt_sec:.6f});")
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            raw = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            draw_overlay(raw, t, segments, font_path, fonts).save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=93)

        cdp.close()
        print(f"[Chrome Worker {wid} ({scenario})] Finished {f_start}..{f_end - 1}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except Exception:
            proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Generate Day 34 YouTube Short (1080x1920, 60fps, 14.6s)")
    parser.add_argument("--no-blender", action="store_true")
    parser.add_argument("--rerender-hook", action="store_true")
    parser.add_argument("--blender-samples", type=int, default=16)
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    blender_bin = None if args.no_blender else find_blender()
    segments = build_segments()

    print(f"[Day 34 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 34 Shorts] Browser: {browser}")
    print(f"[Day 34 Shorts] Font   : {font_path}")
    print(f"[Day 34 Shorts] Blender: {blender_bin or 'None (Chrome fallback)'}")

    frames_dir = RENDER_CACHE_DIR / "final_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    f_s1_end = int(round(T_SHOT1_END * FPS))  # 150
    f_s2_end = int(round(T_SHOT2_END * FPS))  # 372
    f_s3_end = int(round(T_SHOT3_END * FPS))  # 630

    hook_cache = RENDER_CACHE_DIR / "hook_frames"
    use_blender = False
    if not args.no_blender:
        use_blender = ensure_blender_hook(blender_bin, hook_cache, f_s1_end, args.blender_samples, args.rerender_hook)
        if use_blender:
            composite_blender_hook(hook_cache, frames_dir, f_s1_end, font_path, segments)

    srv, port = start_static_server(ROOT)
    try:
        chunks = []
        if not use_blender:
            chunks.append((0, "ci_hook_fallback", 0, f_s1_end))
        chunks.extend([
            (1, "god_pocket_curve", f_s1_end, f_s2_end),
            (2, "mega_100pin_fever", f_s2_end, f_s3_end),
            (3, "tv_smash_lens_crack", f_s3_end, TOTAL_FRAMES),
        ])
        max_w = 3 if (platform.system() == "Windows" and not os.environ.get("CI")) else 2
        with ThreadPoolExecutor(max_workers=min(len(chunks), max_w)) as pool:
            futs = [pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir) for (wid, sc, fs, fe) in chunks]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 34 Shorts] Synthesizing Edge TTS VO + 138 BPM BGM + Bowling/TV/Lens SFX (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin)

        out_mp4 = OUT_DIR / "day34_short.mp4"
        print(f"[Day 34 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
        subprocess.run(
            [
                ffmpeg_bin, "-y",
                "-framerate", str(FPS),
                "-i", str(frames_dir / "frame_%04d.jpg"),
                "-i", str(wav_path),
                "-vf", "format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        src_meta = DAY34_SHORTS_DIR / "youtube_metadata.txt"
        if src_meta.exists():
            (OUT_DIR / "youtube_metadata.txt").write_text(src_meta.read_text(encoding="utf-8"), encoding="utf-8")

        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 34 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
