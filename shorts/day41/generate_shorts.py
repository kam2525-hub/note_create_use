#!/usr/bin/env python3
"""
Day 41 YouTube Shorts (1080x1920, 60fps, 14.6s) — 限界スキージャンプ 3D (SKY JUMP BREAK 3D)
========================================================================================
High-retention 4-shot vertical production (SHORTS_RULES.md Day 33+ & Section 8 compliant):
  - Shot 1 (0.00s - 2.50s, 150f): Blender 4.5 (EEVEE Next) 0.00s mid-destruction disaster hook!
                                  Giant snow boulder smashing straight through the glass Broadcast Booth
                                  & 4K Jumbotron with 48 glass shards + 36 snow chunks exploding!
                                  Top Hook Question: 「踏切ミスるとこうなる!?」
  - Shot 2 (2.50s - 6.20s, 222f): 60fps gameplay — LV.2 K-125 night approach -> 0.00m GOD TAKEOFF!!
                                  -> dramatic V-flight over the illuminated alpine hill!
  - Shot 3 (6.20s - 10.50s, 258f): 60fps gameplay — Mid-video 2-choice question 「無事に着地？ 大惨事？」
                                   -> Golden ring boost -> GOD TELEMARK!! landing success!
  - Shot 4 (10.50s - 14.60s, 246f): 60fps gameplay — Missed takeoff -> Giant Snowball avalanche
                                    -> Sponsor / Broadcast Booth / 4K Jumbotron domino smash (弁償¥8,500,000!!)
                                    & camera lens spiderweb crack!
                                    Final 1.0s: 「100日まであと59日」 + 「NEXT: ???」 silhouette & seamless loop!
  - Section 8 audio rules: 2-pass measured TTS placement, -55dB NumPy trim (25ms lead / 90ms tail pad,
    8ms/25ms cosine fade), zero overlap/truncation, gap>=0.15s, tail_margin>=0.45s, BGM+SFX ducking,
    and loudnorm + apad + atrim=0:TOTAL_DUR exact duration lock.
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
DAY41_SHORTS_DIR = ROOT / "shorts" / "day41"
OUT_DIR = DAY41_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY41_SHORTS_DIR / "render_cache"
ASSETS_DIR = ROOT / "games" / "day41-ski-jump-3d" / "assets"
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

# Clean natural Japanese TTS lines (no emoji/w/ellipsis, 12-20 chars each per Section 8-3)
NARRATION_CUES = [
    (0.08, "踏切ミスると、実況ブース粉砕します！", "+22%", "+4Hz", 2.30),
    (2.65, "まずはゼロメートルで、神踏切！", "+20%", "+2Hz", 3.40),
    (6.35, "無事に着地か、大惨事か？", "+20%", "+4Hz", 3.90),
    (10.60, "ミスると雪だるま、弁償850万円！", "+22%", "+6Hz", 3.55),
]


def load_mascot_120():
    global _MASCOT_CACHE
    if _MASCOT_CACHE is None and MASCOT_PATH.exists():
        _MASCOT_CACHE = Image.open(MASCOT_PATH).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
    return _MASCOT_CACHE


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
# Audio Synthesis: Section 8 Zero-Cutoff TTS + 140 BPM Beat + Ski/Glass ASMR
# =============================================================================
def _smooth_env(n: int, sr: int, att_s: float = 0.006, rel_s: float = 0.025) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    na = min(n, max(1, int(att_s * sr)))
    nr = min(n, max(1, int(rel_s * sr)))
    env[:na] *= np.linspace(0.0, 1.0, na, dtype=np.float32)
    env[-nr:] *= np.linspace(1.0, 0.0, nr, dtype=np.float32)
    return env


def _fft_bandpass(sig: np.ndarray, sr: int, low_hz: float, high_hz: float) -> np.ndarray:
    n = len(sig)
    if n < 4:
        return sig
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    spec = np.fft.rfft(sig)
    mask = np.ones_like(freqs, dtype=np.float32)
    if low_hz > 0:
        mask *= np.clip((freqs - low_hz * 0.65) / max(1.0, low_hz * 0.35), 0.0, 1.0)
    if high_hz < sr * 0.49:
        mask *= np.clip((high_hz * 1.25 - freqs) / max(1.0, high_hz * 0.25), 0.0, 1.0)
    return np.fft.irfft(spec * mask, n=n).astype(np.float32)


def _trim_silence_safe(samples: np.ndarray, sr: int) -> np.ndarray:
    """Section 8-1: Trim only true silence (<= -55dB = peak * 0.0018), keep 25ms lead / 90ms tail pad."""
    if len(samples) == 0:
        return samples
    peak = float(np.max(np.abs(samples)))
    if peak <= 1e-6:
        return samples
    thresh = peak * 0.0018
    idx = np.flatnonzero(np.abs(samples) > thresh)
    if len(idx) == 0:
        return samples
    lead_pad = int(0.025 * sr)
    tail_pad = int(0.090 * sr)
    i0 = max(0, int(idx[0]) - lead_pad)
    i1 = min(len(samples), int(idx[-1]) + 1 + tail_pad)
    out = samples[i0:i1].copy()
    # Short cosine fade: 8ms head / 25ms tail
    nh = min(len(out), max(1, int(0.008 * sr)))
    nt = min(len(out), max(1, int(0.025 * sr)))
    out[:nh] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, math.pi, nh, dtype=np.float32)))
    out[-nt:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, math.pi, nt, dtype=np.float32)))
    return out


def _read_wav_mono(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return raw


def synthesize_tts_line(text: str, out_wav: Path, ffmpeg_bin: str, rate: str, pitch: str, sr: int = 48000) -> bool:
    mp3 = out_wav.with_suffix(".mp3")
    ok = False
    for attempt in range(2):
        try:
            import edge_tts

            async def _run():
                comm = edge_tts.Communicate(text, "ja-JP-KeitaNeural", rate=rate, pitch=pitch)
                await comm.save(str(mp3))

            asyncio.run(_run())
            if mp3.exists() and mp3.stat().st_size > 200:
                ok = True
                break
        except Exception as e:
            print(f"[TTS retry {attempt + 1}] edge_tts failed for '{text}': {e}")
            time.sleep(0.5)
    if not ok:
        try:
            from gtts import gTTS
            gTTS(text=text, lang="ja").save(str(mp3))
            ok = mp3.exists() and mp3.stat().st_size > 200
        except Exception as e:
            print(f"[TTS fallback] gTTS failed for '{text}': {e}")
            return False
    if not ok:
        return False
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(mp3), "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    mp3.unlink(missing_ok=True)
    return out_wav.exists()


def _apply_atempo(src_wav: Path, dst_wav: Path, tempo: float, ffmpeg_bin: str, sr: int = 48000):
    subprocess.run(
        [
            ffmpeg_bin, "-y", "-i", str(src_wav),
            "-af", f"atempo={tempo:.4f}",
            "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le",
            str(dst_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str, events: dict, sr: int = 48000):
    n_samples = int(round(total_dur * sr))
    rng = np.random.default_rng(41)

    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # 1. Crisp 140 BPM Winter Electro Beat
    beat_sec = 60.0 / 140.0
    n_beats = int(total_dur / beat_sec) + 1
    bass_notes = [110.0, 110.0, 130.81, 146.83]
    for b in range(n_beats):
        tb = b * beat_sec
        s0 = int(tb * sr)
        if s0 >= n_samples:
            break
        kl = min(int(0.18 * sr), n_samples - s0)
        kt = np.arange(kl, dtype=np.float32) / sr
        f_k = 135.0 * np.exp(-kt * 22.0) + 46.0
        kick = np.sin(2 * math.pi * np.cumsum(f_k) / sr) * np.exp(-kt * 11.0) * 0.44
        bgm_l[s0:s0 + kl] += kick
        bgm_r[s0:s0 + kl] += kick

        hs0 = s0 + int(beat_sec * 0.5 * sr)
        if hs0 < n_samples:
            hl = min(int(0.055 * sr), n_samples - hs0)
            hat = _fft_bandpass(rng.standard_normal(hl).astype(np.float32), sr, 6000, 14000) * np.exp(-np.arange(hl) / sr * 55) * 0.14
            bgm_l[hs0:hs0 + hl] += hat * 0.9
            bgm_r[hs0:hs0 + hl] += hat * 1.1

        bf = bass_notes[(b // 4) % len(bass_notes)]
        bl = min(int(beat_sec * 0.85 * sr), n_samples - s0)
        bt = np.arange(bl, dtype=np.float32) / sr
        bass = (np.sin(2 * math.pi * bf * bt) * 0.65 + np.sin(4 * math.pi * bf * bt) * 0.25) * np.exp(-bt * 6.5) * 0.20
        bgm_l[s0:s0 + bl] += bass
        bgm_r[s0:s0 + bl] += bass

    def add_sfx(t0: float, sig: np.ndarray, pan: float = 0.0):
        s0 = max(0, int(t0 * sr))
        if s0 >= n_samples:
            return
        ln = min(len(sig), n_samples - s0)
        lg = math.sqrt(0.5 * (1.0 - max(-1.0, min(1.0, pan))))
        rg = math.sqrt(0.5 * (1.0 + max(-1.0, min(1.0, pan))))
        sfx_l[s0:s0 + ln] += sig[:ln] * lg * 1.35
        sfx_r[s0:s0 + ln] += sig[:ln] * rg * 1.35

    def sfx_glass_shatter(t0: float, gain: float = 1.0):
        ln = int(0.65 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        hi = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 3200, 14000) * np.exp(-lt * 6.8) * 0.85
        lo = np.sin(2 * math.pi * np.cumsum(140 * np.exp(-lt * 16) + 34) / sr) * np.exp(-lt * 8.0) * 0.65
        tink = np.zeros(ln, dtype=np.float32)
        for _ in range(14):
            d0 = int(rng.uniform(0.0, 0.36) * sr)
            dl = min(int(0.09 * sr), ln - d0)
            if dl > 0:
                dt = np.arange(dl, dtype=np.float32) / sr
                tink[d0:d0 + dl] += np.sin(2 * math.pi * rng.uniform(2600, 6200) * dt) * np.exp(-dt * 45) * 0.16
        add_sfx(t0, (hi + lo + tink) * _smooth_env(ln, sr, 0.002, 0.05) * gain)

    def sfx_boom(t0: float, gain: float = 1.0):
        ln = int(0.58 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        sub = np.sin(2 * math.pi * np.cumsum(115 * np.exp(-lt * 10) + 28) / sr) * np.exp(-lt * 6.5) * 0.9
        rum = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 120, 750) * np.exp(-lt * 5.0) * 0.6
        add_sfx(t0, (sub + rum) * _smooth_env(ln, sr, 0.003, 0.05) * gain)

    def sfx_takeoff_god(t0: float):
        ln = int(0.45 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        whoosh = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 600, 3200) * np.exp(-lt * 7.5) * 0.65
        chord = sum(np.sin(2 * math.pi * f * lt) * np.exp(-lt * 4.5) * 0.22 for f in (587.33, 880.0, 1174.66))
        add_sfx(t0, (whoosh + chord) * _smooth_env(ln, sr, 0.003, 0.04))

    def sfx_telemark(t0: float):
        ln = int(0.55 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        spray = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 1100, 5200) * np.exp(-lt * 4.2) * 0.72
        chord = sum(np.sin(2 * math.pi * f * lt) * np.exp(-lt * 3.8) * 0.18 for f in (523.25, 659.25, 783.99, 1046.5))
        add_sfx(t0, (spray + chord) * _smooth_env(ln, sr, 0.005, 0.05))

    def sfx_ring(t0: float):
        ln = int(0.30 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        sig = (np.sin(2 * math.pi * 1046.5 * lt) * 0.30 + np.sin(2 * math.pi * 1568 * lt) * 0.24) * np.exp(-lt * 10)
        add_sfx(t0, sig * _smooth_env(ln, sr, 0.002, 0.03))

    def sfx_lens_crack(t0: float):
        ln = int(0.45 * sr)
        lt = np.arange(ln, dtype=np.float32) / sr
        thud = np.sin(2 * math.pi * np.cumsum(210 * np.exp(-lt * 20) + 32) / sr) * np.exp(-lt * 10) * 0.8
        crunch = _fft_bandpass(rng.standard_normal(ln).astype(np.float32), sr, 2800, 12000) * np.exp(-lt * 13) * 0.78
        add_sfx(t0, (thud + crunch) * _smooth_env(ln, sr, 0.001, 0.03))

    # Frame-synced SFX
    sfx_glass_shatter(0.02, 0.95)
    sfx_boom(0.04, 0.90)
    sfx_glass_shatter(0.75, 0.72)
    sfx_takeoff_god(events.get("s2_takeoff", 3.35))
    sfx_ring(events.get("s3_ring", 7.80))
    sfx_telemark(events.get("s3_land", 8.95))
    sfx_boom(events.get("s4_sponsor", 11.07), 0.95)
    sfx_glass_shatter(events.get("s4_booth", 11.25), 1.15)
    sfx_boom(events.get("s4_jumbo", 11.53), 1.10)
    sfx_lens_crack(events.get("s4_lens", 11.53))

    # 2. Section 8 TWO-PASS TTS Synthesis & Guaranteed Non-Overlapping Placement
    tts_dir = RENDER_CACHE_DIR / "tts_cache"
    shutil.rmtree(tts_dir, ignore_errors=True)
    tts_dir.mkdir(parents=True, exist_ok=True)

    synthesized = []
    for idx, (t_cue, text, rate, pitch, max_slot) in enumerate(NARRATION_CUES):
        w_raw = tts_dir / f"vo_{idx:02d}.wav"
        ok = synthesize_tts_line(text, w_raw, ffmpeg_bin, rate, pitch, sr=sr)
        if not ok:
            raise RuntimeError(f"TTS synthesis failed for cue {idx}: '{text}'")
        samples = _trim_silence_safe(_read_wav_mono(w_raw), sr)
        dur = len(samples) / sr
        if dur > max_slot:
            tempo = dur / (max_slot - 0.04)
            if tempo > 1.18:
                raise RuntimeError(f"Cue {idx} ('{text}') too long: {dur:.2f}s > {max_slot:.2f}s (needs tempo {tempo:.2f}x > 1.18x)")
            w_fast = tts_dir / f"vo_{idx:02d}_fast.wav"
            _apply_atempo(w_raw, w_fast, tempo, ffmpeg_bin, sr=sr)
            samples = _trim_silence_safe(_read_wav_mono(w_fast), sr)
            dur = len(samples) / sr
        mx = float(np.max(np.abs(samples))) if len(samples) else 1.0
        if mx > 1e-4:
            samples = samples / mx * 0.90
        synthesized.append((idx, t_cue, text, samples, dur))

    # Place strictly without overlap or tail truncation
    MIN_GAP = 0.15
    MIN_TAIL = 0.45
    placements = []
    prev_end = -MIN_GAP
    truncated_samples = 0
    for idx, t_cue, text, samples, dur in synthesized:
        start_t = max(t_cue, prev_end + MIN_GAP)
        end_t = start_t + dur
        s0 = int(round(start_t * sr))
        s1 = s0 + len(samples)
        if s1 > n_samples:
            truncated_samples += s1 - n_samples
            raise RuntimeError(f"Cue {idx} ('{text}') overflows total duration ({end_t:.2f}s > {total_dur:.2f}s)")
        voice[s0:s1] += samples
        gap = (start_t - prev_end) if placements else start_t
        placements.append((idx, start_t, end_t, dur, gap, text))
        prev_end = end_t

    tail_margin = total_dur - prev_end
    print("[Audio Sec8 Verification]")
    for idx, st, en, dr, gp, tx in placements:
        print(f"  VO#{idx}: {st:.3f}s -> {en:.3f}s (dur={dr:.3f}s, gap={gp:.3f}s) | {tx}")
    print(f"  tail_margin={tail_margin:.3f}s | truncated_samples={truncated_samples}")
    assert len(placements) == len(NARRATION_CUES), "Missing TTS cue!"
    assert truncated_samples == 0, f"Truncated {truncated_samples} samples!"
    assert tail_margin >= MIN_TAIL, f"tail_margin {tail_margin:.3f}s < {MIN_TAIL:.2f}s!"
    for i in range(1, len(placements)):
        gap_i = placements[i][1] - placements[i - 1][2]
        assert gap_i >= MIN_GAP - 1e-4, f"VO overlap/gap violation between {i-1} and {i}: {gap_i:.3f}s"

    # 3. Dual Ducking while speaking: BGM -7dB (~0.45x) AND SFX max -4dB (~0.62x)
    active = (np.abs(voice) > 0.018).astype(np.float32)
    win = max(1, int(0.08 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    env_sp = np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)
    duck_bgm = 1.0 - 0.55 * env_sp   # ~ -7 dB
    duck_sfx = 1.0 - 0.38 * env_sp   # ~ -4 dB (0.62x)

    mix_l = np.tanh((bgm_l * duck_bgm * 0.80 + sfx_l * duck_sfx * 0.96 + voice * 1.18) * 0.92) * 0.92
    mix_r = np.tanh((bgm_r * duck_bgm * 0.80 + sfx_r * duck_sfx * 0.96 + voice * 1.18) * 0.92) * 0.92

    raw_wav = wav_path.with_name("audio_pre_lufs.wav")
    stereo = np.empty(n_samples * 2, dtype=np.int16)
    stereo[0::2] = np.clip(mix_l * 32767.0, -32767, 32767).astype(np.int16)
    stereo[1::2] = np.clip(mix_r * 32767.0, -32767, 32767).astype(np.int16)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    # 4. EBU R128 -14 LUFS + exact apad/atrim duration lock (Section 8-5)
    subprocess.run(
        [
            ffmpeg_bin, "-y", "-i", str(raw_wav),
            "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11,apad,atrim=0:{total_dur:.3f}",
            "-ar", str(sr), "-ac", "2", "-c:a", "pcm_s16le",
            str(wav_path),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)


# =============================================================================
# Brand UI, Captions, 0.00s Hook & Final 1.0s Countdown/Silhouette
# =============================================================================
def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    O = (251, 146, 60)
    R = (251, 113, 133)
    return [
        (0.00, 1.25, [("踏切ミスると", Y), ("こうなる!?", R)], [("巨大雪だるま化して ", W), ("実況ブース大粉砕!!", R)]),
        (1.25, T_SHOT1_END, [("踏切ミスると", Y), ("こうなる!?", R)], [("4K電光掲示板も ", W), ("ドミノ全損 850万!!", Y)]),
        (T_SHOT1_END, 4.05, [("時速110kmで", C), ("0.00m神踏切!!", Y)], [("赤と金のラインで ", W), ("1タップ発射!!", O)]),
        (4.05, T_SHOT2_END, [("時速110kmで", C), ("0.00m神踏切!!", Y)], [("GOD TAKEOFF!! ", Y), ("V字で大空へ!!", C)]),
        (T_SHOT2_END, 8.35, [("無事に着地？ ", Y), ("大惨事？", R)], [("黄金リング突破で ", O), ("飛距離ブースト!!", W)]),
        (8.35, T_SHOT3_END, [("無事に着地？ ", Y), ("大惨事？", R)], [("GOD TELEMARK!! ", Y), ("着地ピタ止め成功!!", C)]),
        (T_SHOT3_END, 12.25, [("踏切ミスで", W), ("弁償850万円ｗ", R)], [("巨大雪だるま暴走 → ", W), ("実況ブース突撃!!", R)]),
        (12.25, TOTAL_DUR + 0.1, [("踏切ミスで", W), ("弁償850万円ｗ", R)], [("電光掲示板全損＆ ", W), ("レンズ割れたｗｗ", R)]),
    ]


def draw_overlay(frame_img: Image.Image, t: float, segments: list, font_path: str, fonts: dict, blast_peaks: list) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    flash = 0.0
    zoom = 1.0
    for ct in CUT_TIMES:
        dtc = abs(t - ct)
        if dtc < 0.06:
            flash = max(flash, (1.0 - dtc / 0.06) ** 2.0 * 0.56)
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

    # 1. Fixed top 12px red -> yellow channel bar
    for gx in range(0, W, 12):
        r_ratio = gx / max(1, W - 1)
        draw.rectangle((gx, 0, gx + 12, 12), fill=(255, int(44 + 188 * r_ratio), int(50 * (1.0 - r_ratio)), 255))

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

    # 2. Fixed Genkai-kun mascot (120px top-left) + DAY 41 badge
    mascot = load_mascot_120()
    if mascot is not None:
        overlay.alpha_composite(mascot, (18, 20))
    badge_x = 148 if mascot is not None else 28
    draw.rounded_rectangle((badge_x, 38, badge_x + 158, 90), radius=12, fill=(6, 14, 38, 232), outline=(254, 224, 71, 255), width=3)
    draw.text((badge_x + 20, 48), "DAY 41", font=fonts["mini"], fill=(254, 224, 71, 255))

    # 3. Captions
    for (t0, t1, hook_tokens, sub_tokens) in segments:
        if t0 <= t < t1:
            draw_rich_line(W // 2, 148, hook_tokens, "hook", 56, outer=13)
            if sub_tokens:
                draw.rounded_rectangle((56, H - 256, W - 56, H - 156), radius=20, fill=(4, 8, 24, 216), outline=(56, 189, 248, 190), width=3)
                draw_rich_line(W // 2, H - 232, sub_tokens, "sub", 43, outer=10)
            break

    # 4. Final 1.0s: 「100日まであと59日」 + 「NEXT: ???」
    if t >= TOTAL_DUR - 1.0:
        px0, py0, px1, py1 = W - 456, 30, W - 24, 128
        draw.rounded_rectangle((px0, py0, px1, py1), radius=16, fill=(8, 14, 36, 238), outline=(254, 224, 71, 255), width=3)
        draw.text((px0 + 18, py0 + 12), "100日まであと59日", font=fonts["mini"], fill=(254, 224, 71, 255))
        draw.text((px0 + 18, py0 + 54), "NEXT: ???", font=fonts["tiny"], fill=(186, 230, 253, 255))
        sx0, sy0, sx1, sy1 = px1 - 92, py0 + 12, px1 - 14, py1 - 12
        draw.rounded_rectangle((sx0, sy0, sx1, sy1), radius=10, fill=(22, 32, 68, 255), outline=(56, 189, 248, 200), width=2)
        cx_s, cy_s = (sx0 + sx1) // 2, (sy0 + sy1) // 2
        draw.ellipse((cx_s - 22, cy_s - 18, cx_s + 22, cy_s + 22), fill=(8, 10, 20, 255))
        draw.text((cx_s - 9, cy_s - 17), "?", font=fonts["mini"], fill=(254, 224, 71, 255))

    prog = min(1.0, max(0.0, t / TOTAL_DUR))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(254, 224, 71, 255))

    out = Image.alpha_composite(img, overlay).convert("RGB")
    if flash > 0.02:
        white = Image.new("RGB", (W, H), (255, 255, 255))
        out = Image.blend(out, white, min(0.75, flash))
    return out


def ensure_blender_hook(blender_bin: str | None, hook_dir: Path, n_frames: int, samples: int, rerender: bool) -> bool:
    existing = sorted(hook_dir.glob("frame_*.jpg")) if hook_dir.exists() else []
    if len(existing) >= n_frames and not rerender:
        print(f"[Blender Hook] Reusing cached {len(existing)} frames in {hook_dir}")
        return True
    if not blender_bin:
        return False
    shutil.rmtree(hook_dir, ignore_errors=True)
    hook_dir.mkdir(parents=True, exist_ok=True)
    cmd = [
        blender_bin, "--background",
        "--python", str(DAY41_SHORTS_DIR / "blender_hook_render.py"),
        "--",
        "--assets-dir", str(ASSETS_DIR),
        "--out-dir", str(hook_dir),
        "--fps", str(FPS),
        "--frames", str(n_frames),
        "--width", "1080", "--height", "1920",
        "--samples", str(samples),
    ]
    print(f"[Blender Hook] Rendering {n_frames} frames @ 1080x1920 60fps via Blender 4.5 EEVEE Next...")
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
    prof = tempfile.mkdtemp(prefix=f"cdp_d41_w{wid}_")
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
    recorded = {}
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
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day41-ski-jump-3d/index.html"})

        ready = False
        for _ in range(300):
            if cdp.eval_js("Boolean(window.__SKIJUMP_GAME__ && window.__SKIJUMP_GAME__.getState().ready)"):
                ready = True
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {wid}: window.__SKIJUMP_GAME__ did not become ready.")

        cdp.eval_js("window.__SKIJUMP_GAME__.setManualClock(true);")

        if scenario == "ci_hook_fallback":
            cdp.eval_js("window.__SKIJUMP_GAME__.start('challenge', 2); window.__SKIJUMP_GAME__.setPosForCapture(218, 2); window.__SKIJUMP_GAME__.triggerCrash('踏切ミス大惨事!!');")
            for _ in range(18):
                cdp.eval_js(f"window.__SKIJUMP_GAME__.step({dt_sec:.6f});")
        elif scenario == "approach_god_flight":
            cdp.eval_js("window.__SKIJUMP_GAME__.start('challenge', 2); window.__SKIJUMP_GAME__.setPosForCapture(-26.0, 0);")
        elif scenario == "ring_telemark":
            cdp.eval_js("window.__SKIJUMP_GAME__.start('challenge', 2); window.__SKIJUMP_GAME__.setPosForCapture(-0.10, 0); window.__SKIJUMP_GAME__.triggerTakeoff(); window.__SKIJUMP_GAME__.setPosForCapture(42.0, 14.0);")
        elif scenario == "crash_domino_lens":
            cdp.eval_js("window.__SKIJUMP_GAME__.start('challenge', 2); window.__SKIJUMP_GAME__.setPosForCapture(204.0, 1.5); window.__SKIJUMP_GAME__.triggerCrash('踏切オーバー!! 実況ブース激突!!');")

        prev_sp = prev_bt = prev_jb = prev_ln = False
        prev_rings = 0

        for f_idx in range(f_start, f_end):
            k = f_idx - f_start
            t = f_idx * dt_sec

            if scenario == "approach_god_flight":
                if k == 50:
                    cdp.eval_js("window.__SKIJUMP_GAME__.setPosForCapture(-0.12, 0); window.__SKIJUMP_GAME__.triggerTakeoff();")
                    recorded["s2_takeoff"] = t
            elif scenario == "ring_telemark":
                if k < 150:
                    cdp.eval_js("window.__SKIJUMP_GAME__.setFlightInput(0.0, 0.0);")
                elif k == 165:
                    cdp.eval_js("window.__SKIJUMP_GAME__.setPosForCapture(136.0, 0.9); window.__SKIJUMP_GAME__.triggerLanding();")
                    recorded["s3_land"] = t
                cdp.eval_js("document.getElementById('result-overlay').classList.add('hidden');")
            elif scenario == "crash_domino_lens":
                cdp.eval_js("document.getElementById('result-overlay').classList.add('hidden');")

            cdp.eval_js(f"window.__SKIJUMP_GAME__.step({dt_sec:.6f});")
            st = cdp.eval_js("window.__SKIJUMP_GAME__.getState()")
            if st:
                if st.get("ringsCleared", 0) > prev_rings and "s3_ring" not in recorded:
                    recorded["s3_ring"] = t
                prev_rings = st.get("ringsCleared", 0)
                if st.get("hitSponsor") and not prev_sp:
                    recorded["s4_sponsor"] = t
                    prev_sp = True
                if st.get("hitBooth") and not prev_bt:
                    recorded["s4_booth"] = t
                    prev_bt = True
                if st.get("hitJumbo") and not prev_jb:
                    recorded["s4_jumbo"] = t
                    prev_jb = True
                if st.get("lensCracked") and not prev_ln:
                    recorded["s4_lens"] = t
                    prev_ln = True

            local_blasts = [v for v in recorded.values() if isinstance(v, (int, float))]
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            raw = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            if raw.size != (1080, 1920):
                raw = raw.resize((1080, 1920), Image.Resampling.LANCZOS)
            draw_overlay(raw, t, segments, font_path, fonts, local_blasts).save(
                frames_dir / f"frame_{f_idx:04d}.jpg", quality=93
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
    parser = argparse.ArgumentParser(description="Generate Day 41 YouTube Short (1080x1920, 60fps, 14.6s)")
    parser.add_argument("--no-blender", action="store_true")
    parser.add_argument("--rerender-hook", action="store_true")
    parser.add_argument("--blender-samples", type=int, default=14)
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    blender_bin = None if args.no_blender else find_blender()
    segments = build_segments()

    print(f"[Day 41 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 41 Shorts] Browser: {browser}")
    print(f"[Day 41 Shorts] Font   : {font_path}")
    print(f"[Day 41 Shorts] Blender: {blender_bin or 'None (Chrome fallback)'}")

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
            composite_blender_hook(hook_cache, frames_dir, f_s1_end, font_path, segments, [0.02, 0.72])

    srv, port = start_static_server(ROOT)
    events = {}
    try:
        chunks = []
        if not use_blender:
            chunks.append((0, "ci_hook_fallback", 0, f_s1_end))
        chunks.extend([
            (1, "approach_god_flight", f_s1_end, f_s2_end),
            (2, "ring_telemark", f_s2_end, f_s3_end),
            (3, "crash_domino_lens", f_s3_end, TOTAL_FRAMES),
        ])
        max_w = 3 if (platform.system() == "Windows" and not os.environ.get("CI")) else 2
        with ThreadPoolExecutor(max_workers=min(len(chunks), max_w)) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                _, rec = fut.result()
                events.update(rec)

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 41 Shorts] Synthesizing Sec8-compliant Edge TTS + 140 BPM Beat + ASMR (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin, events)

        out_mp4 = OUT_DIR / "day41_short.mp4"
        print(f"[Day 41 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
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

        src_meta = DAY41_SHORTS_DIR / "youtube_metadata.txt"
        if src_meta.exists():
            (OUT_DIR / "youtube_metadata.txt").write_text(src_meta.read_text(encoding="utf-8"), encoding="utf-8")

        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 41 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
