#!/usr/bin/env python3
"""
Day 35 YouTube Shorts (1080x1920, 60fps, 14.6s) — 限界スウィッシュ 3D (SWISH BREAK 3D)
======================================================================================
High-retention 4-shot vertical production (SHORTS_RULES.md Day 33+ compliant):
  - Shot 1 (0.00s - 2.50s, 150 frames): Blender 4.5 (EEVEE Next + RTX) 0.00s mid-shatter disaster hook!
                                        Top glass backboard exploding into 64 crystal shards at 0.00s
                                        -> flaming ball diving straight down all 10 stacked hoops!
                                        Top Hook Question: 「10連ゴール全部抜ける!?」
  - Shot 2 (2.50s - 6.20s, 222 frames): 60fps gameplay — LV.3 Giant BLOCK! foam hand banana-spin curve
                                        -> 0.00mm GOD SWISH hitstop & upward woven net flip!
  - Shot 3 (6.20s - 10.50s, 258 frames): 60fps gameplay — Mid-video 2-choice question 「気持ちよく入る？ 割れる？」
                                         -> FEVER Flaming Ball ripping all 10 hoops in ascending ASMR cascade!
  - Shot 4 (10.50s - 14.60s, 246 frames): 60fps gameplay — 112% Overdrive greed -> Backboard Tempered Glass
                                          Explosion (弁償 ¥1,480,000!!) -> Ricochet Camera Lens Spiderweb Crack!
                                          Final 1.0s: 「100日まであと65日」 + 「NEXT: ???」 silhouette & seamless loop!

Cross-platform: Windows PC (Blender 4.5 RTX + Chrome D3D11 + Edge TTS + FFmpeg -14 LUFS) & Linux CI fallback.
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
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY35_SHORTS_DIR = ROOT / "shorts" / "day35"
OUT_DIR = DAY35_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY35_SHORTS_DIR / "render_cache"
ASSETS_DIR = ROOT / "games" / "day35-swish-break-3d" / "assets"
MASCOT_PATH = ROOT / "shorts" / "assets" / "genkaikun.png"
OUT_DIR.mkdir(parents=True, exist_ok=True)
_MASCOT_CACHE = None

FPS = 60
T_SHOT1_END = 2.50
T_SHOT2_END = 6.20
T_SHOT3_END = 10.50
TOTAL_DUR = 14.60
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 876
CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]


def load_mascot_120():
    global _MASCOT_CACHE
    if _MASCOT_CACHE is None and MASCOT_PATH.exists():
        _MASCOT_CACHE = Image.open(MASCOT_PATH).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
    return _MASCOT_CACHE


# =============================================================================
# Cross-Platform Binary & Font Discovery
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
# Multi-Layer ASMR Swish, Tempered-Glass Explosion, 140 BPM Beat & -14 LUFS Mix
# =============================================================================
def _smooth_env(n: int, sr: int, att_s: float = 0.006, rel_s: float = 0.025) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    na = min(n, max(1, int(att_s * sr)))
    nr = min(n, max(1, int(rel_s * sr)))
    env[:na] *= np.linspace(0.0, 1.0, na, dtype=np.float32)
    env[-nr:] *= np.linspace(1.0, 0.0, nr, dtype=np.float32)
    return env


def _fft_bandpass(sig: np.ndarray, sr: int, low_hz: float, high_hz: float, slope: float = 2.0) -> np.ndarray:
    n = len(sig)
    if n < 8:
        return sig
    X = np.fft.rfft(sig)
    f = np.fft.rfftfreq(n, d=1.0 / sr)
    hp = 1.0 / (1.0 + (np.maximum(low_hz, 1.0) / np.maximum(f, 1.0)) ** (2.0 * slope))
    lp = 1.0 / (1.0 + (f / np.maximum(high_hz, 20.0)) ** (2.0 * slope))
    return np.fft.irfft(X * hp * lp, n=n).astype(np.float32)


def _stereo_reverb(left: np.ndarray, right: np.ndarray, sr: int, wet: float = 0.17):
    taps = [(0.021, 0.35), (0.046, 0.25), (0.088, 0.18), (0.145, 0.11)]
    ol = left.copy()
    or_ = right.copy()
    for d_s, g in taps:
        d = int(d_s * sr)
        if d < len(left):
            ol[d:] += right[:-d] * g * wet
            or_[d:] += left[:-d] * g * wet
    return ol, or_


NARRATION_CUES = [
    (0.06, "10連バスケゴールに、魔球で挑んだ結果！", "+22%", "+8Hz"),
    (2.68, "ブロックの手をカーブでかわして、ゼロミリ神スウィッシュ！", "+21%", "+7Hz"),
    (6.35, "これ気持ちよく全部入ると思う？それとも割れる？", "+22%", "+8Hz"),
    (8.42, "10連まとめてシュパァァッ！脳汁やばすぎ！", "+24%", "+10Hz"),
    (10.62, "あっ力みすぎた！バックボード大粉砕で弁償148万！", "+23%", "+8Hz"),
    (12.60, "うわレンズ割れた！", "+26%", "+11Hz"),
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


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str, events: dict):
    sr = 48000
    n_samples = int(total_dur * sr)
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)
    rng = np.random.default_rng(3505)

    # 1. Punchy 140 BPM Stadium Hype Sports Beat
    bpm = 140.0
    step_dur = 60.0 / bpm / 2.0  # 8th notes
    n_steps = int(total_dur / step_dur)
    bass_notes = [110.0, 110.0, 130.81, 146.83, 164.81, 146.83, 130.81, 98.0]
    lead_notes = [440.0, 523.25, 659.25, 783.99, 659.25, 880.0, 783.99, 659.25]

    for i in range(n_steps):
        t_step = i * step_dur
        s0 = int(t_step * sr)
        s_len = min(int(step_dur * 0.95 * sr), n_samples - s0)
        if s_len < 32:
            continue
        lt = np.arange(s_len, dtype=np.float32) / sr
        hype = 1.10 if t_step < T_SHOT3_END else 0.70

        # Kick on beats (even 8ths) + crisp snare clap on backbeats
        if i % 2 == 0:
            fk = 140.0 * np.exp(-lt * 24.0) + 44.0
            kick = np.sin(2 * math.pi * np.cumsum(fk) / sr) * np.exp(-lt * 11.5) * 0.24 * hype
            bgm_l[s0:s0 + s_len] += kick
            bgm_r[s0:s0 + s_len] += kick
        if i % 4 == 2:
            clap = _fft_bandpass(rng.standard_normal(s_len).astype(np.float32), sr, 1200, 6500) * np.exp(-lt * 22.0) * 0.14 * hype
            bgm_l[s0:s0 + s_len] += clap
            bgm_r[s0:s0 + s_len] += clap

        # Hi-hat tick
        hh = _fft_bandpass(rng.standard_normal(s_len).astype(np.float32), sr, 6200, 14000) * np.exp(-lt * 46.0) * 0.06
        bgm_l[s0:s0 + s_len] += hh * 0.85
        bgm_r[s0:s0 + s_len] += hh * 1.15

        # Sub synth bass & bright stadium lead
        fb = bass_notes[i % len(bass_notes)]
        bass = np.tanh(np.sin(2 * math.pi * fb * lt) * 1.8) * np.exp(-lt * 5.2) * 0.12 * hype
        bgm_l[s0:s0 + s_len] += bass
        bgm_r[s0:s0 + s_len] += bass

        if t_step < T_SHOT3_END:
            fl = lead_notes[i % len(lead_notes)]
            lead = (np.sin(2 * math.pi * fl * lt) + 0.32 * np.sin(4 * math.pi * fl * lt)) * np.exp(-lt * 7.2) * 0.045 * hype
            pan = 0.36 if i % 2 == 0 else 0.64
            bgm_l[s0:s0 + s_len] += lead * pan
            bgm_r[s0:s0 + s_len] += lead * (1.0 - pan)

    # 2. Multi-Layer ASMR Basketball SFX Helpers
    def add_sfx(t0: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        s0 = max(0, int(t0 * sr))
        ln = min(len(sig_l), n_samples - s0)
        if ln > 0:
            sfx_l[s0:s0 + ln] += sig_l[:ln]
            sfx_r[s0:s0 + ln] += sig_r[:ln]

    def sfx_release(t0: float):
        ln = int(0.22 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        whoosh = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 420, 2800) * np.exp(-lt * 13.0) * 0.28
        snap = np.sin(2 * math.pi * (220 - 80 * lt / 0.22) * lt) * np.exp(-lt * 28.0) * 0.18
        sig = (whoosh + snap) * _smooth_env(ln, sr, 0.004, 0.03)
        add_sfx(t0, sig)

    def sfx_god_swish(t0: float, chain_idx: int = 0, is_god: bool = True, gain: float = 1.0):
        """Multi-layer braided-nylon net ASMR whip ('シュパァァッ!!') + chest sub-drop + ascending harmonic bell!"""
        ln = int(0.38 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        pm = 2.0 ** (min(12, chain_idx) / 12.0)

        # Layer A: Crisp stereo braided-nylon friction whip
        raw_l = rng.standard_normal(ln).astype(np.float32)
        raw_r = rng.standard_normal(ln).astype(np.float32)
        whip_env = np.exp(-((lt - 0.038) / 0.055) ** 2) + 0.45 * np.exp(-lt * 12.0)
        nylon_l = _fft_bandpass(raw_l, sr, 1850 * min(1.35, pm), 7800) * whip_env * 0.62
        nylon_r = _fft_bandpass(raw_r, sr, 1950 * min(1.35, pm), 8000) * whip_env * 0.62

        # Layer B: Hollow net air-pocket pop + deep GOD SWISH sub-punch
        f_pop = (310.0 * min(1.25, pm)) * np.exp(-lt * 18.0) + 88.0
        pop = np.sin(2 * math.pi * np.cumsum(f_pop) / sr) * np.exp(-lt * 16.0) * 0.34
        sub = np.zeros(ln, dtype=np.float32)
        if is_god:
            f_sub = 152.0 * np.exp(-lt * 15.0) + 38.0
            sub = np.sin(2 * math.pi * np.cumsum(f_sub) / sr) * np.exp(-lt * 8.5) * 0.48

        # Layer C: Shimmering ascending dopamine chime
        f_bell = 587.33 * pm
        bell = (
            np.sin(2 * math.pi * f_bell * lt) * 0.13
            + np.sin(2 * math.pi * f_bell * 1.5 * lt) * 0.10
            + np.sin(2 * math.pi * f_bell * 2.0 * lt) * 0.08
        ) * np.exp(-lt * 7.8)

        env = _smooth_env(ln, sr, 0.003, 0.03) * gain
        add_sfx(t0, (nylon_l + pop + sub + bell * 0.9) * env, (nylon_r + pop + sub + bell * 1.1) * env)

    def sfx_glass_shatter(t0: float, gain: float = 1.0):
        ln = int(0.88 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        f_boom = 178.0 * np.exp(-lt * 16.0) + 34.0
        boom = np.sin(2 * math.pi * np.cumsum(f_boom) / sr) * np.exp(-lt * 6.8) * 0.70
        burst_l = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 2400, 11000) * np.exp(-lt * 7.5) * 0.68
        burst_r = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 2600, 11500) * np.exp(-lt * 7.2) * 0.68
        # Sparkling individual crystal shard tinkles
        for k in range(14):
            d0 = int((0.05 + k * 0.045) * sr)
            cl = min(int(0.065 * sr), ln - d0)
            if cl > 16:
                ct = np.arange(cl, dtype=np.float32) / sr
                cf = 3100.0 + (k * 430) % 4200
                tink = np.sin(2 * math.pi * cf * ct) * np.exp(-ct * 42.0) * 0.16
                if k % 2 == 0:
                    burst_l[d0:d0 + cl] += tink
                else:
                    burst_r[d0:d0 + cl] += tink
        # Compensation cash register double chime ("チャリン♪")
        for idx, cf in enumerate((1318.5, 1760.0)):
            c0 = int((0.26 + idx * 0.10) * sr)
            cl = min(int(0.26 * sr), ln - c0)
            if cl > 16:
                ct = np.arange(cl, dtype=np.float32) / sr
                reg = np.sin(2 * math.pi * cf * ct) * np.exp(-ct * 9.5) * 0.22
                burst_l[c0:c0 + cl] += reg
                burst_r[c0:c0 + cl] += reg
        env = _smooth_env(ln, sr, 0.002, 0.04) * gain
        add_sfx(t0, (boom + burst_l) * env, (boom + burst_r) * env)

    def sfx_lens_crack(t0: float):
        ln = int(0.42 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        f_hit = 215.0 * np.exp(-lt * 20.0) + 34.0
        thud = np.sin(2 * math.pi * np.cumsum(f_hit) / sr) * np.exp(-lt * 10.0) * 0.76
        crunch = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 2800, 12000) * np.exp(-lt * 13.0) * 0.72
        sig = (thud + crunch) * _smooth_env(ln, sr, 0.001, 0.03)
        add_sfx(t0, sig)

    # Trigger Shot 1 (Blender Hook: 0.00s top backboard shatter + 10-Ring rapid swish dive!)
    sfx_glass_shatter(0.01, gain=0.92)
    for k in range(10):
        sfx_god_swish(0.58 + k * 0.165, chain_idx=k, is_god=(k in (0, 9)), gain=0.82)

    # Trigger Shot 2 (Banana Curve GOD SWISH — exact worker timestamps!)
    sfx_release(events.get("s2_shoot", 3.20))
    for idx, sw_t in enumerate(events.get("s2_swishes", [4.33])):
        sfx_god_swish(sw_t, chain_idx=idx, is_god=True, gain=1.12)

    # Trigger Shot 3 (10-Ring FEVER Cascade — exact worker timestamps!)
    sfx_release(events.get("s3_shoot", 6.80))
    s3_sw = events.get("s3_swishes") or [8.15 + k * 0.075 for k in range(10)]
    for idx, sw_t in enumerate(s3_sw):
        sfx_god_swish(sw_t, chain_idx=idx, is_god=(idx in (0, len(s3_sw) - 1)), gain=1.02)

    # Trigger Shot 4 (Overdrive Backboard Shatter + Camera Lens Crack — exact worker timestamps!)
    sfx_release(events.get("s4_shoot", 11.10))
    sfx_glass_shatter(events.get("s4_shatter", 11.98), gain=1.16)
    sfx_lens_crack(events.get("s4_lens", 12.42))

    sfx_l, sfx_r = _stereo_reverb(sfx_l, sfx_r, sr, wet=0.16)

    # 3. Synthesize Edge TTS Narration + Automatic BGM Ducking (-7dB while speaking)
    tts_dir = RENDER_CACHE_DIR / "tts_cache"
    tts_dir.mkdir(parents=True, exist_ok=True)
    for idx, (t_cue, text, rate, pitch) in enumerate(NARRATION_CUES):
        w_line = tts_dir / f"vo_{idx:02d}.wav"
        if synthesize_tts_line(text, w_line, ffmpeg_bin, rate, pitch, sr=sr):
            with wave.open(str(w_line), "rb") as wf:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            mx = float(np.max(np.abs(raw))) if len(raw) else 1.0
            if mx > 1e-4:
                raw = raw / mx * 0.88
            s0 = int(t_cue * sr)
            ln = min(len(raw), n_samples - s0)
            if ln > 0:
                voice[s0:s0 + ln] += raw[:ln]

    active = (np.abs(voice) > 0.02).astype(np.float32)
    win = max(1, int(0.08 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    duck = 1.0 - 0.65 * np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)

    mix_l = np.tanh((bgm_l * duck * 0.82 + sfx_l * 0.98 + voice * 1.14) * 0.92) * 0.92
    mix_r = np.tanh((bgm_r * duck * 0.82 + sfx_r * 0.98 + voice * 1.14) * 0.92) * 0.92

    raw_wav = wav_path.with_name("audio_pre_lufs.wav")
    raw_wav.parent.mkdir(parents=True, exist_ok=True)
    stereo = np.empty(n_samples * 2, dtype=np.int16)
    stereo[0::2] = np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16)
    stereo[1::2] = np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    # 4. EBU R128 -14 LUFS Broadcast Loudness Mastering via FFmpeg
    subprocess.run(
        [
            ffmpeg_bin, "-y", "-i", str(raw_wav),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar", str(sr), "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_path),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)


# =============================================================================
# SHORTS_RULES.md Brand UI, Captions, 0.00s Hook & Final 1.0s Countdown/Silhouette
# =============================================================================
def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    O = (251, 146, 60)
    R = (251, 113, 133)
    return [
        # Shot 1 (0.00s - 2.50s): 0.00s Disaster Hook + 13-char Question!
        (0.00, 1.15, [("10連ゴール", Y), ("全部抜ける!?", W)], [("最上段ガラス大粉砕から ", R), ("10連突入!!", Y)]),
        (1.15, T_SHOT1_END, [("10連ゴール", Y), ("全部抜ける!?", W)], [("★ ", Y), ("シュパッ×10連貫通が気持ちよすぎｗ", C)]),
        # Shot 2 (2.50s - 6.20s): Giant Blocker Banana Spin Curve -> 0.00mm GOD SWISH
        (T_SHOT1_END, 4.25, [("赤ブロック紙一重で", C), ("魔球カーブ!!", Y)], [("邪魔な手を巻いて → ", W), ("スピン変化!!", O)]),
        (4.25, T_SHOT2_END, [("赤ブロック紙一重で", C), ("魔球カーブ!!", Y)], [("GOD SWISH!! ", Y), ("ノータッチ中心 0.00mm!!", C)]),
        # Shot 3 (6.20s - 10.50s): Mid-video Two-Choice Question -> 10-Ring Cascade!
        (T_SHOT2_END, 8.30, [("気持ちよく入る？ ", Y), ("割れる？", R)], [("炎のメテオ球で ", O), ("縦10連ゴールへ発射!!", W)]),
        (8.30, T_SHOT3_END, [("気持ちよく入る？ ", Y), ("割れる？", R)], [("シュパァァッ×10連!! ", Y), ("全部抜けた!!", C)]),
        # Shot 4 (10.50s - 14.60s): 112% Overdrive Backboard Shatter -> Lens Crack & Loop!
        (T_SHOT3_END, 12.38, [("力みすぎて", W), ("ガラス弁償148万ｗ", R)], [("パワー100%超え暴投で ", W), ("バックボード爆砕!!", R)]),
        (12.38, TOTAL_DUR + 0.1, [("力みすぎて", W), ("ガラス弁償148万ｗ", R)], [("跳ね返り直撃 ", W), ("カメラのレンズ割れたｗｗ", R)]),
    ]


def draw_overlay(frame_img: Image.Image, t: float, segments: list, font_path: str, fonts: dict, blast_peaks: list) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    # Cut flash & impact micro-zoom punch
    flash = 0.0
    zoom = 1.0
    for ct in CUT_TIMES:
        dtc = abs(t - ct)
        if dtc < 0.06:
            flash = max(flash, (1.0 - dtc / 0.06) ** 2.0 * 0.58)
    for bt in blast_peaks:
        dtb = t - bt
        if 0.0 <= dtb < 0.10:
            p = 1.0 - dtb / 0.10
            flash = max(flash, (p ** 1.7) * 0.42)
            zoom = max(zoom, 1.0 + 0.045 * p)

    if zoom > 1.002:
        zw, zh = int(W * zoom), int(H * zoom)
        zf = frame_img.resize((zw, zh), Image.Resampling.BILINEAR)
        ox, oy = (zw - W) // 2, (zh - H) // 2
        frame_img = zf.crop((ox, oy, ox + W, oy + H))

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 1. Top 12px red -> yellow fixed channel gradient band (SHORTS_RULES.md Section 4-2)
    for gx in range(0, W, 12):
        r_ratio = gx / max(1, W - 1)
        draw.rectangle((gx, 0, gx + 12, 12), fill=(255, int(44 + 188 * r_ratio), int(50 * (1.0 - r_ratio)), 255))

    # Subtle top scrim so hook question pops cleanly without covering central 80%+ 3D scene
    for gy in range(12, 248, 12):
        alpha = int(172 * (1.0 - (gy - 12) / 236.0) ** 1.45)
        draw.rectangle((0, gy, W, gy + 12), fill=(4, 8, 22, alpha))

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

    # 2. Fixed Genkai-kun mascot (120x120 top-left reused asset!) + DAY 35 badge
    mascot = load_mascot_120()
    if mascot is not None:
        overlay.alpha_composite(mascot, (18, 20))
    badge_x = 148 if mascot is not None else 28
    draw.rounded_rectangle((badge_x, 38, badge_x + 158, 90), radius=12, fill=(6, 14, 38, 232), outline=(254, 224, 71, 255), width=3)
    draw.text((badge_x + 20, 48), "DAY 35", font=fonts["mini"], fill=(254, 224, 71, 255))

    # 3. Active Segment Hook Question & Bottom Punchline Caption (no emoji boxes!)
    for (t0, t1, hook_tokens, sub_tokens) in segments:
        if t0 <= t < t1:
            draw_rich_line(W // 2, 148, hook_tokens, "hook", 56, outer=13)
            if sub_tokens:
                draw.rounded_rectangle((56, H - 256, W - 56, H - 156), radius=20, fill=(4, 8, 24, 216), outline=(56, 189, 248, 190), width=3)
                draw_rich_line(W // 2, H - 232, sub_tokens, "sub", 43, outer=10)
            break

    # 4. Final 1.0s: 「100日まであと65日」 + 「NEXT: ???」 Silhouette Preview Window (SHORTS_RULES.md Section 4-1)
    if t >= TOTAL_DUR - 1.0:
        px0, py0, px1, py1 = W - 456, 30, W - 24, 128
        draw.rounded_rectangle((px0, py0, px1, py1), radius=16, fill=(8, 14, 36, 238), outline=(254, 224, 71, 255), width=3)
        draw.text((px0 + 18, py0 + 12), "100日まであと65日", font=fonts["mini"], fill=(254, 224, 71, 255))
        draw.text((px0 + 18, py0 + 54), "NEXT: ???", font=fonts["tiny"], fill=(186, 230, 253, 255))
        # Mystery silhouette preview box on right side of pill
        sx0, sy0, sx1, sy1 = px1 - 92, py0 + 12, px1 - 14, py1 - 12
        draw.rounded_rectangle((sx0, sy0, sx1, sy1), radius=10, fill=(22, 32, 68, 255), outline=(56, 189, 248, 200), width=2)
        # Mysterious dark silhouette + golden '?' mark
        cx_s, cy_s = (sx0 + sx1) // 2, (sy0 + sy1) // 2
        draw.ellipse((cx_s - 22, cy_s - 18, cx_s + 22, cy_s + 22), fill=(8, 10, 20, 255))
        draw.text((cx_s - 9, cy_s - 17), "?", font=fonts["mini"], fill=(254, 224, 71, 255))

    # Bottom thin progress bar
    prog = min(1.0, max(0.0, t / TOTAL_DUR))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(254, 224, 71, 255))

    out = Image.alpha_composite(img, overlay).convert("RGB")
    if flash > 0.02:
        white = Image.new("RGB", (W, H), (255, 255, 255))
        out = Image.blend(out, white, min(0.75, flash))
    return out


# =============================================================================
# Blender 4.5 Hook Runner & Parallel Chrome 60fps Gameplay Recorder
# =============================================================================
def ensure_blender_hook(blender_bin: str | None, hook_dir: Path, n_frames: int, samples: int, rerender: bool) -> bool:
    if not blender_bin:
        return False
    existing = sorted(hook_dir.glob("frame_*.jpg")) if hook_dir.exists() else []
    if len(existing) >= n_frames and not rerender:
        print(f"[Blender Hook] Reusing cached {len(existing)} frames in {hook_dir}")
        return True
    shutil.rmtree(hook_dir, ignore_errors=True)
    hook_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        blender_bin, "--background",
        "--python", str(DAY35_SHORTS_DIR / "blender_hook_render.py"),
        "--",
        "--assets-dir", str(ASSETS_DIR),
        "--out-dir", str(hook_dir),
        "--fps", str(FPS),
        "--frames", str(n_frames),
        "--width", "1080", "--height", "1920",
        "--samples", str(samples),
    ]
    print(f"[Blender Hook] Rendering {n_frames} frames @ 1080x1920 60fps via Blender 4.5 EEVEE Next RTX...")
    t0 = time.time()
    subprocess.run(cmd, check=True)
    print(f"[Blender Hook] Done in {time.time() - t0:.1f}s!")
    return len(list(hook_dir.glob("frame_*.jpg"))) >= n_frames


def composite_blender_hook(hook_dir: Path, frames_dir: Path, n_frames: int, font_path: str, segments: list, blast_peaks: list):
    fonts = {
        "hook": ImageFont.truetype(font_path, 56),
        "sub": ImageFont.truetype(font_path, 43),
        "mini": ImageFont.truetype(font_path, 28),
        "tiny": ImageFont.truetype(font_path, 22),
    }
    for f_idx in range(n_frames):
        src = hook_dir / f"frame_{f_idx + 1:04d}.jpg"
        raw = Image.open(src).convert("RGB")
        draw_overlay(raw, f_idx / FPS, segments, font_path, fonts, blast_peaks).save(
            frames_dir / f"frame_{f_idx:04d}.jpg", quality=94
        )


def start_static_server(root_dir: Path):
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root_dir), **kwargs)

        def log_message(self, fmt, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, port


class SimpleCDP:
    def __init__(self, ws_url: str, timeout: float = 120.0):
        rest = ws_url[5:]
        host_port, path = rest.split("/", 1)
        host, port = host_port.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            f"GET /{path} HTTP/1.1\r\nHost: {host_port}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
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
                pl = bytes(b ^ mask[i % 4] for i, b in enumerate(self._recv_exact(ln)))
            else:
                pl = self._recv_exact(ln)
            if op == 1:
                return pl.decode("utf-8", errors="replace")
            if op == 8:
                raise ConnectionError("WebSocket closed by server")
            if op == 9:
                self.sock.sendall(bytes(bytearray([0x8A, 0x80]) + os.urandom(4)))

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
        "hook": ImageFont.truetype(font_path, 56),
        "sub": ImageFont.truetype(font_path, 43),
        "mini": ImageFont.truetype(font_path, 28),
        "tiny": ImageFont.truetype(font_path, 22),
    }
    use_hw_gpu = platform.system() == "Windows" and not os.environ.get("CI") and os.environ.get("USE_SWIFTSHADER") != "1"
    time.sleep(wid * (0.30 if use_hw_gpu else 1.1))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    prof = tempfile.mkdtemp(prefix=f"cdp_d35_w{wid}_")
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
    recorded = {"swishes": [], "shoot": None, "shatter": None, "lens": None}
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
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day35-swish-break-3d/index.html?demo=1"})

        ready = False
        for _ in range(300):
            if cdp.eval_js("Boolean(window.__SWISH_GAME__ && window.__SWISH_GAME__.getState().ready)"):
                ready = True
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {wid}: window.__SWISH_GAME__ did not become ready.")

        cdp.eval_js("window.__SWISH_GAME__.setManualClock(true);")
        if scenario == "ci_hook_fallback":
            # CI fallback when Blender is unavailable: start straight at mid-shatter on 10-Ring Tower!
            cdp.eval_js("window.__SWISH_GAME__.start('tower10', 1, true); window.__SWISH_GAME__.shoot(1.08, 0, 0);")
            for _ in range(44):
                cdp.eval_js(f"window.__SWISH_GAME__.step({dt_sec:.6f});")
        elif scenario == "blocker_banana_god":
            cdp.eval_js("window.__SWISH_GAME__.start('challenge', 3, false);")
        elif scenario == "tower10_fever":
            cdp.eval_js("window.__SWISH_GAME__.start('tower10', 1, true);")
        elif scenario == "backboard_shatter_lens":
            cdp.eval_js("window.__SWISH_GAME__.start('challenge', 1, false);")

        prev_chain = 0
        prev_disaster = False
        prev_cracked = False

        for f_idx in range(f_start, f_end):
            k = f_idx - f_start
            t = f_idx * dt_sec

            if scenario == "blocker_banana_god":
                if k < 42:
                    u = k / 41.0
                    pwr = 0.42 + 0.38 * u
                    spin = -0.88 * u
                    cdp.eval_js(f"window.__SWISH_GAME__.previewAim({pwr:.4f}, 0.0, {spin:.4f});")
                elif k == 42:
                    cdp.eval_js("window.__SWISH_GAME__.shoot(0.80, 0.0, -0.88);")
                    recorded["shoot"] = t
            elif scenario == "tower10_fever":
                if k < 36:
                    u = k / 35.0
                    pwr = 0.46 + 0.34 * u
                    cdp.eval_js(f"window.__SWISH_GAME__.previewAim({pwr:.4f}, 0.0, 0.0);")
                elif k == 36:
                    cdp.eval_js("window.__SWISH_GAME__.shoot(0.80, 0.0, 0.0);")
                    recorded["shoot"] = t
            elif scenario == "backboard_shatter_lens":
                if k < 36:
                    u = k / 35.0
                    pwr = 0.55 + 0.57 * u
                    cdp.eval_js(f"window.__SWISH_GAME__.previewAim({pwr:.4f}, 0.0, 0.0);")
                elif k == 36:
                    cdp.eval_js("window.__SWISH_GAME__.shoot(1.12, 0.0, 0.0);")
                    recorded["shoot"] = t
                # Keep shattered scene & cracked lens visible at end instead of hiding behind result modal!
                cdp.eval_js("document.getElementById('result-overlay').classList.add('hidden');")

            if scenario == "blocker_banana_god":
                cdp.eval_js("document.getElementById('result-overlay').classList.add('hidden');")

            cdp.eval_js(f"window.__SWISH_GAME__.step({dt_sec:.6f});")
            st = cdp.eval_js("window.__SWISH_GAME__.getState()")
            if st:
                ch = st.get("maxChainThisShot", 0)
                if ch > prev_chain:
                    for _ in range(ch - prev_chain):
                        recorded["swishes"].append(t)
                    prev_chain = ch
                is_dis = (st.get("screen") == "disaster")
                if is_dis and not prev_disaster and recorded["shatter"] is None:
                    recorded["shatter"] = t
                prev_disaster = is_dis
                is_crk = bool(st.get("lensCracked"))
                if is_crk and not prev_cracked and recorded["lens"] is None:
                    recorded["lens"] = t
                prev_cracked = is_crk

            local_blasts = list(recorded["swishes"])
            if recorded["shatter"]:
                local_blasts.append(recorded["shatter"])
            if recorded["lens"]:
                local_blasts.append(recorded["lens"])

            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 94})
            raw = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            if raw.size != (1080, 1920):
                raw = raw.resize((1080, 1920), Image.Resampling.LANCZOS)
            draw_overlay(raw, t, segments, font_path, fonts, local_blasts).save(
                frames_dir / f"frame_{f_idx:04d}.jpg", quality=94
            )

        cdp.close()
        print(f"[Chrome Worker {wid} ({scenario})] Finished {f_start}..{f_end - 1} | events={recorded}")
        return scenario, recorded
    finally:
        if platform.system() == "Windows":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except Exception:
                proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description="Generate Day 35 YouTube Short (1080x1920, 60fps, 14.6s)")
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

    print(f"[Day 35 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 35 Shorts] Browser: {browser}")
    print(f"[Day 35 Shorts] Font   : {font_path}")
    print(f"[Day 35 Shorts] Blender: {blender_bin or 'None (Chrome fallback)'}")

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
            composite_blender_hook(hook_cache, frames_dir, f_s1_end, font_path, segments, [0.02, 0.60])

    srv, port = start_static_server(ROOT)
    events = {}
    try:
        chunks = []
        if not use_blender:
            chunks.append((0, "ci_hook_fallback", 0, f_s1_end))
        chunks.extend([
            (1, "blocker_banana_god", f_s1_end, f_s2_end),
            (2, "tower10_fever", f_s2_end, f_s3_end),
            (3, "backboard_shatter_lens", f_s3_end, TOTAL_FRAMES),
        ])
        max_w = 3 if (platform.system() == "Windows" and not os.environ.get("CI")) else 2
        with ThreadPoolExecutor(max_workers=min(len(chunks), max_w)) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                sc_name, rec = fut.result()
                if sc_name == "blocker_banana_god":
                    events["s2_shoot"] = rec["shoot"]
                    events["s2_swishes"] = rec["swishes"]
                elif sc_name == "tower10_fever":
                    events["s3_shoot"] = rec["shoot"]
                    events["s3_swishes"] = rec["swishes"]
                elif sc_name == "backboard_shatter_lens":
                    events["s4_shoot"] = rec["shoot"]
                    events["s4_shatter"] = rec["shatter"]
                    events["s4_lens"] = rec["lens"]

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 35 Shorts] Synthesizing Edge TTS VO + 140 BPM Beat + Multi-Layer Swish/Glass ASMR (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin, events)

        out_mp4 = OUT_DIR / "day35_short.mp4"
        print(f"[Day 35 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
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

        src_meta = DAY35_SHORTS_DIR / "youtube_metadata.txt"
        if src_meta.exists():
            (OUT_DIR / "youtube_metadata.txt").write_text(src_meta.read_text(encoding="utf-8"), encoding="utf-8")

        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 35 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
