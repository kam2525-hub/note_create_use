#!/usr/bin/env python3
"""
Day 20 YouTube Shorts (1080x1920, 60fps, 14.6s) — SWIRL MASTER 3D
High-retention 4-shot vertical production:
  - Shot 1 (0.00s - 2.60s): Commercial-grade Blender 4.5 (EEVEE Next + RTX GPU) 3D cinematic mega-tower
                            wobble -> shear -> camera-lens splat (with clean Chrome fallback for CI)
  - Shot 2 (2.60s - 6.60s): 60fps gameplay — Matcha x Vanilla 2-tone 0.00mm GOD SWIRL & PERFECT PEAK + toppings
  - Shot 3 (6.60s - 11.00s): 60fps gameplay — 10-tier Golden Mango high-stakes wobble & clutch recovery
  - Shot 4 (11.00s - 14.60s): 60fps gameplay — 15-tier Rainbow Mega-Tower climax -> explosive camera splat loop!

Cross-platform: Runs locally on Windows (Blender 4.5 + RTX + Windows JP fonts + WinGet FFmpeg + Chrome)
AND on GitHub Actions ubuntu-latest (Chrome + Noto Sans CJK + apt FFmpeg).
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
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY20_SHORTS_DIR = ROOT / "shorts" / "day20"
OUT_DIR = DAY20_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY20_SHORTS_DIR / "render_cache"
ASSETS_DIR = ROOT / "games" / "day20-soft-swirl-3d" / "assets"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# =============================================================================
# Cross-Platform Tool & Font Discovery (Windows + Linux CI)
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
        patterns = [
            os.path.join(local_app, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffmpeg.exe"),
            os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffmpeg.exe"),
            r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
        ]
        for pat in patterns:
            matches = sorted(glob.glob(pat), reverse=True)
            if matches and os.path.exists(matches[0]):
                return matches[0]
    raise RuntimeError("FFmpeg binary not found. Install FFmpeg or set FFMPEG_BIN.")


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
            r"C:\Program Files\Blender Foundation\Blender 4.3\blender.exe",
        ):
            if os.path.exists(cand):
                return cand
    p = shutil.which("blender")
    if p:
        return p
    return None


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
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ):
            if cand and os.path.exists(cand):
                return cand
    for fixed in (
        "/opt/ms-playwright/chromium-1255/chrome-linux64/chrome",
        "/opt/google/chrome/chrome",
    ):
        if os.path.exists(fixed):
            return fixed
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("No Chrome/Chromium binary found")


def find_jp_font() -> str:
    env_font = os.environ.get("JP_FONT", "").strip()
    if env_font and os.path.exists(env_font):
        return env_font
    candidates = [
        # Linux (GitHub Actions ubuntu-latest)
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        # Windows bold Japanese gothic fonts (clean, punchy Shorts readability)
        r"C:\Windows\Fonts\BIZ-UDGothicB.ttc",
        r"C:\Windows\Fonts\YuGothB.ttc",
        r"C:\Windows\Fonts\meiryob.ttc",
        r"C:\Windows\Fonts\msgothic.ttc",
    ]
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    if shutil.which("fc-match"):
        out = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans CJK JP:bold"], text=True).strip()
        if out and os.path.exists(out):
            return out
    raise RuntimeError("No Japanese bold font found (install Noto Sans CJK or Windows Yu Gothic Bold)")


# =============================================================================
# Lightweight Zero-Dependency CDP Client & Local Static HTTP Server
# =============================================================================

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


def start_static_server(directory: Path):
    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def log_message(self, fmt, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


# =============================================================================
# Timeline, Audio Cues & Multi-Layer ASMR + Patisserie BGM + VO Mastering
# =============================================================================

FPS = 60
TOTAL_DUR = 14.60
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 876 frames

# Shot boundaries (in seconds)
T_SHOT1_END = 2.60   # 0.00 - 2.60s: Blender 4.5 Cinematic Mega-Tower Collapse & Camera Splat Hook
T_SHOT2_END = 6.60   # 2.60 - 6.60s: Matcha x Vanilla 2-tone 0.00mm GOD SWIRL & PERFECT PEAK + Toppings
T_SHOT3_END = 11.00  # 6.60 - 11.00s: 10-tier Golden Mango High-Stakes Wobble & Clutch Recovery
T_SHOT4_END = 14.60  # 11.00 - 14.60s: 15-tier Rainbow Mega-Tower Climax -> Explosive Camera Splat Loop

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
IMPACT_PEAKS = [1.63, 5.45, 9.85, 13.82]
SPLAT_PEAKS = [1.63, 13.82]

NARRATION_CUES = [
    (0.04, "限界までソフトクリーム積んだ結果、顔面ベチャァしたｗ", "+20%", "+2Hz"),
    (2.68, "抹茶バニラ2色巻き！中心0.00ミリで完璧なツノ完成！", "+19%", "+2Hz"),
    (6.66, "黄金マンゴー10段！グラグラ限界から奇跡の立て直し！", "+20%", "+2Hz"),
    (11.04, "伝説の虹色15段メガタワー！あなたは何段積める？", "+21%", "+3Hz"),
]

SFX_CUES = [
    # Shot 1: Blender 3D mega-tower playful elastic wobble -> soft whoosh -> juicy custard camera splat!
    (0.06, "wobble_tension", 1.04),
    (1.10, "whoosh_launch", 0.52),
    (1.63, "cream_splat", 1.00),
    (1.90, "drip_pops", 5),
    # Shot 2: Matcha x Vanilla 2-tone tactile lever -> velvety ASMR swirl -> pentatonic celesta -> harp peak -> cute plops!
    (2.64, "lever_clunk", 1.0),
    (2.70, "swirl_extrude", 2.55),
    (3.15, "swirl_ticks", 7),
    (5.28, "lever_clunk", 0.75),
    (5.32, "perfect_peak", 1.0),
    (5.65, "topping_plop", 4),
    # Shot 3: 10-tier Golden Mango tactile lever -> velvety swirl -> playful elastic wobble -> clutch harp save!
    (6.64, "lever_clunk", 1.0),
    (6.68, "swirl_extrude", 3.10),
    (7.75, "wobble_tension", 1.85),
    (9.75, "clutch_save", 1.0),
    (10.05, "topping_plop", 3),
    # Shot 4: 15-tier Rainbow Mega-Tower tactile lever -> lush ascending celesta -> juicy custard splat climax!
    (11.03, "lever_clunk", 1.0),
    (11.06, "swirl_extrude", 2.24),
    (11.18, "swirl_ticks", 14),
    (13.28, "whoosh_launch", 0.54),
    (13.82, "cream_splat", 1.10),
    (14.08, "drip_pops", 5),
]

# Warm major pentatonic scale (C5..G6) for dopamine celesta/kalimba chimes
PENTA_SCALE = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 1174.66, 1318.51, 1567.98]


def _fft_filter(sig: np.ndarray, sr: int, low_hz: float = 0.0, high_hz: float = 20000.0, slope: float = 2.0) -> np.ndarray:
    """Zero-phase studio-smooth Butterworth-style magnitude EQ filter via NumPy rFFT."""
    n = len(sig)
    if n < 8:
        return sig
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    gain = np.ones_like(freqs, dtype=np.float32)
    if low_hz > 1.0:
        hp = 1.0 / np.sqrt(1.0 + (low_hz / np.maximum(freqs, 1.0)) ** (2.0 * slope))
        hp[0] = 0.0
        gain *= hp.astype(np.float32)
    if high_hz < sr * 0.49:
        lp = 1.0 / np.sqrt(1.0 + (freqs / high_hz) ** (2.0 * slope))
        gain *= lp.astype(np.float32)
    return np.fft.irfft(np.fft.rfft(sig) * gain, n=n).astype(np.float32)


def _pink_brown_noise(n: int, seed: int, tilt: float = 1.35, sr: int = 44100) -> np.ndarray:
    """Generates silky 1/f^tilt pink/brown noise completely free of harsh static."""
    rng = np.random.default_rng(seed=seed)
    white = rng.standard_normal(n).astype(np.float32)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    shaping = 1.0 / np.maximum(freqs, 25.0) ** (tilt * 0.5)
    shaping[0] = 0.0
    out = np.fft.irfft(spec * shaping, n=n).astype(np.float32)
    pk = float(np.max(np.abs(out))) if n > 0 else 1.0
    return out / max(pk, 1e-6)


def _smooth_env(n: int, sr: int, attack_s: float = 0.008, release_s: float = 0.025) -> np.ndarray:
    """Click-free raised-cosine attack and release fade envelope."""
    env = np.ones(n, dtype=np.float32)
    a_n = min(n // 2, max(1, int(attack_s * sr)))
    r_n = min(n // 2, max(1, int(release_s * sr)))
    env[:a_n] = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32)))
    env[-r_n:] *= 0.5 * (1.0 + np.cos(math.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32)))
    return env


def _stereo_cafe_reverb(sig_l: np.ndarray, sig_r: np.ndarray, sr: int, wet: float = 0.24) -> tuple[np.ndarray, np.ndarray]:
    """Warm sunlit patisserie stereo room reverb with high-frequency air damping."""
    n = len(sig_l)
    wet_l = np.zeros(n, dtype=np.float32)
    wet_r = np.zeros(n, dtype=np.float32)
    # Golden-ratio diffused early reflections + cozy short cafe tail
    taps = [
        (0.017, 0.42, 0.14), (0.029, 0.16, 0.38),
        (0.043, 0.32, 0.18), (0.061, 0.15, 0.30),
        (0.089, 0.24, 0.14), (0.119, 0.12, 0.22),
        (0.157, 0.16, 0.10), (0.211, 0.09, 0.15),
        (0.277, 0.11, 0.07), (0.349, 0.06, 0.09),
    ]
    for delay_s, gl, gr in taps:
        d = int(delay_s * sr)
        if d < n:
            wet_l[d:] += sig_l[: n - d] * gl + sig_r[: n - d] * (gr * 0.45)
            wet_r[d:] += sig_r[: n - d] * gr + sig_l[: n - d] * (gl * 0.45)
    # Warm acoustic absorption on reverb tail (roll off above 3.4 kHz)
    wet_l = _fft_filter(wet_l, sr, low_hz=120.0, high_hz=3400.0, slope=1.8)
    wet_r = _fft_filter(wet_r, sr, low_hz=120.0, high_hz=3400.0, slope=1.8)
    return sig_l + wet_l * wet, sig_r + wet_r * wet


def _celesta_note(freq: float, dur: float, sr: int, amp: float = 0.16) -> np.ndarray:
    """Warm acoustic celesta / kalimba chime with gentle overtone shimmer & zero click."""
    ln = int(dur * sr)
    lt = np.arange(ln, dtype=np.float32) / sr
    # Soft mallet attack + warm fundamental + delicate 2nd/3rd bell overtones
    sig = (
        np.sin(2 * math.pi * freq * lt) * np.exp(-lt * 6.5) * 1.00
        + np.sin(2 * math.pi * freq * 2.0 * lt) * np.exp(-lt * 13.0) * 0.24
        + np.sin(2 * math.pi * freq * 3.0 * lt) * np.exp(-lt * 24.0) * 0.07
        + np.sin(2 * math.pi * freq * 4.0 * lt) * np.exp(-lt * 38.0) * 0.025
    )
    return (sig * _smooth_env(ln, sr, attack_s=0.005, release_s=0.035) * amp).astype(np.float32)


def synthesize_tts_line(text: str, out_wav: Path, ffmpeg_bin: str, rate: str = "+20%", pitch: str = "+2Hz", sr: int = 44100) -> bool:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    if not os.environ.get("REQUESTS_CA_BUNDLE") and os.path.exists("/etc/ssl/certs/ca-certificates.crt"):
        os.environ["REQUESTS_CA_BUNDLE"] = "/etc/ssl/certs/ca-certificates.crt"
    try:
        import edge_tts

        async def _gen():
            comm = edge_tts.Communicate(text, voice="ja-JP-KeitaNeural", rate=rate, pitch=pitch)
            await asyncio.wait_for(comm.save(str(tmp_mp3)), timeout=15.0)

        asyncio.run(_gen())
        if tmp_mp3.exists() and tmp_mp3.stat().st_size > 500:
            # Resample 24kHz edge-tts MP3 to 44.1kHz FIRST (prevents Nyquist biquad ringing!),
            # then apply warm radio-studio voice EQ + gentle de-ess + smooth compression
            af = (
                f"aresample={sr},"
                "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,areverse,"
                "highpass=f=95,lowpass=f=7600:p=2,"
                "equalizer=f=200:t=q:w=1.2:g=1.8,"
                "equalizer=f=2800:t=q:w=1.5:g=1.8,"
                "equalizer=f=6000:t=q:w=1.6:g=-3.0,"
                "acompressor=threshold=-16dB:ratio=2.4:attack=8:release=90:makeup=1.5"
            )
            subprocess.run(
                [ffmpeg_bin, "-y", "-i", str(tmp_mp3), "-af", af, "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            tmp_mp3.unlink(missing_ok=True)
            return True
    except Exception as exc:
        print(f"[WARN] edge-tts skipped for '{text}': {exc}")
        tmp_mp3.unlink(missing_ok=True)
    return False


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str):
    sr = 44100
    n_samples = int(total_dur * sr)
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # =========================================================================
    # 1. COZY-YET-PUNCHY PATISSERIE GROOVE BGM @ 126 BPM
    #    Warm Fender Rhodes maj9 chords + round upright sub-bass + soft brushed café groove
    # =========================================================================
    bpm = 126.0
    beat_dur = 60.0 / bpm
    step_dur = beat_dur / 2.0  # cozy eighth-note swing

    # Lush Japanese patisserie jazz-pop progression: Fmaj9 -> G13 -> Em9 -> Am9
    chords = [
        [174.61, 220.00, 261.63, 329.63, 392.00],  # Fmaj9
        [196.00, 246.94, 293.66, 349.23, 440.00],  # G9/13
        [164.81, 196.00, 246.94, 293.66, 369.99],  # Em9
        [220.00, 261.63, 329.63, 392.00, 493.88],  # Am9
    ]
    bass_roots = [87.31, 98.00, 82.41, 110.00]
    kalimba_riff = [659.25, 783.99, 880.00, 1046.50, 880.00, 783.99, 659.25, 587.33]

    # Warm Rhodes chord pads every 2 beats (half-bar) with gentle stereo tremolo!
    chord_dur = beat_dur * 2.0
    num_chords = int(math.ceil(total_dur / chord_dur))
    for c_idx in range(num_chords):
        s0 = int(c_idx * chord_dur * sr)
        s_len = min(int(chord_dur * 1.08 * sr), n_samples - s0)
        if s_len <= 0:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        notes = chords[c_idx % len(chords)]
        pad = np.zeros(s_len, dtype=np.float32)
        for ni, freq in enumerate(notes):
            # Subtle warm Rhodes tine bloom + smooth decay
            n_sig = (
                np.sin(2 * math.pi * freq * lt) * 1.0
                + np.sin(2 * math.pi * freq * 2.0 * lt) * np.exp(-lt * 4.5) * 0.18
                + np.sin(2 * math.pi * freq * 3.0 * lt) * np.exp(-lt * 18.0) * 0.05
            ) * np.exp(-lt * 1.65)
            # Micro strum delay (12ms per note) for genuine human keyboard feel!
            off = int(ni * 0.012 * sr)
            if off < s_len:
                pad[off:] += n_sig[: s_len - off] * 0.024
        pad *= _smooth_env(s_len, sr, attack_s=0.018, release_s=0.090)
        # Gentle stereo autopan tremolo (like a real Rhodes Suitcase!)
        trem_l = 0.85 + 0.15 * np.sin(2 * math.pi * 3.6 * lt)
        trem_r = 0.85 - 0.15 * np.sin(2 * math.pi * 3.6 * lt)
        bgm_l[s0 : s0 + s_len] += pad * trem_l
        bgm_r[s0 : s0 + s_len] += pad * trem_r

    # Eighth-note groove: round muted sub-bass, pillowy kick, warm rim-click, silky brushed shaker & kalimba
    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        t_step = i * step_dur
        # Gentle jazz swing on off-beats (+14ms)
        swing = 0.014 if (i % 2 == 1) else 0.0
        s0 = int((t_step + swing) * sr)
        s_len = min(int(step_dur * 0.96 * sr), n_samples - s0)
        if s_len <= 16:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        c_idx = (i // 4) % len(bass_roots)
        bf = bass_roots[c_idx] * (1.5 if (i % 4 == 3) else 1.0)
        hype = 1.14 if t_step >= T_SHOT3_END else 1.0

        # Warm round upright / sub-bass on syncopated groove beats (0, 2, 3)
        if i % 4 in (0, 2, 3):
            b_env = np.exp(-lt * 6.8) * _smooth_env(s_len, sr, attack_s=0.009, release_s=0.025)
            bass = (np.sin(2 * math.pi * bf * lt) + 0.22 * np.sin(4 * math.pi * bf * lt)) * b_env * 0.145
            bgm_l[s0 : s0 + s_len] += bass
            bgm_r[s0 : s0 + s_len] += bass

        # Soft pillowy round pop kick on beats 1 & 3 (even steps 0, 4...)
        if i % 2 == 0:
            kf = 112.0 * np.exp(-lt * 26.0) + 46.0
            k_env = np.exp(-lt * 13.0) * _smooth_env(s_len, sr, attack_s=0.004, release_s=0.02)
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * k_env * 0.175
            bgm_l[s0 : s0 + s_len] += kick
            bgm_r[s0 : s0 + s_len] += kick

        # Warm wooden cafe rim-tap on backbeats (beats 2 & 4)
        if i % 4 == 2:
            r_len = min(int(0.065 * sr), n_samples - s0)
            if r_len > 16:
                rt = np.arange(r_len, dtype=np.float32) / sr
                rim = (
                    np.sin(2 * math.pi * 780.0 * rt) * np.exp(-rt * 48.0) * 0.055
                    + np.sin(2 * math.pi * 1420.0 * rt) * np.exp(-rt * 75.0) * 0.032
                ) * _smooth_env(r_len, sr, attack_s=0.002, release_s=0.015)
                bgm_l[s0 : s0 + r_len] += rim * 0.85
                bgm_r[s0 : s0 + r_len] += rim * 1.15

        # Silky brushed cafe shaker (warm bandpass pink noise 2800..5800 Hz — NEVER harsh white hiss!)
        sh_len = min(int(0.095 * sr), n_samples - s0)
        if sh_len > 32:
            sh_noise = _pink_brown_noise(sh_len, seed=2020 + i, tilt=0.85, sr=sr)
            sh_filt = _fft_filter(sh_noise, sr, low_hz=2800.0, high_hz=5800.0, slope=2.2)
            sh_amp = 0.036 if (i % 2 == 1) else 0.020
            sh_sig = sh_filt * _smooth_env(sh_len, sr, attack_s=0.014, release_s=0.045) * sh_amp
            pan = 0.62 if (i % 2 == 1) else 0.38
            bgm_l[s0 : s0 + sh_len] += sh_sig * pan
            bgm_r[s0 : s0 + sh_len] += sh_sig * (1.0 - pan)

        # Delicate stereo kalimba / celesta sparkle accents
        if i % 2 == 0 or (t_step >= T_SHOT3_END):
            kf_note = kalimba_riff[i % len(kalimba_riff)]
            kal = _celesta_note(kf_note, min(0.32, (n_samples - s0) / sr), sr, amp=0.042 * hype)
            kl = len(kal)
            pan = 0.72 if (i % 4 < 2) else 0.28
            bgm_l[s0 : s0 + kl] += kal * pan
            bgm_r[s0 : s0 + kl] += kal * (1.0 - pan)

    # Apply silky patisserie room warmth & gentle high-frequency polish to BGM
    bgm_l, bgm_r = _stereo_cafe_reverb(bgm_l, bgm_r, sr, wet=0.22)
    bgm_l = _fft_filter(bgm_l, sr, low_hz=32.0, high_hz=7200.0, slope=1.8)
    bgm_r = _fft_filter(bgm_r, sr, low_hz=32.0, high_hz=7200.0, slope=1.8)

    # =========================================================================
    # 2. MOUTH-WATERING ASMR & DOPAMINE SFX LAYER
    # =========================================================================
    def add_sfx(t_ev: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig_l), n_samples - idx)
            sfx_l[idx : idx + ln] += sig_l[:ln]
            sfx_r[idx : idx + ln] += sig_r[:ln]

    for t_ev, et, param in SFX_CUES:
        if et == "lever_clunk":
            # Crisp tactile brushed-stainless dispenser lever pull clunk!
            gain = float(param)
            ln = int(0.11 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            f_thud = 215.0 * np.exp(-lt * 32.0) + 88.0
            body = np.sin(2 * math.pi * np.cumsum(f_thud) / sr) * np.exp(-lt * 28.0) * 0.26
            latch = np.sin(2 * math.pi * 1950.0 * lt) * np.exp(-lt * 85.0) * 0.08
            sig = (body + latch) * _smooth_env(ln, sr, attack_s=0.002, release_s=0.025) * gain
            add_sfx(t_ev, sig.astype(np.float32))

        elif et == "swirl_extrude":
            # Silky velvety ASMR cream extrusion (warm brown/pink cream flow + delicate whipped micro-bubbles!)
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            base_n = _pink_brown_noise(ln, seed=int(t_ev * 1000) + 33, tilt=1.75, sr=sr)
            velvet = _fft_filter(base_n, sr, low_hz=170.0, high_hz=880.0, slope=2.2)
            # Hypnotic orbital swirl modulation (gentle whoosh as cone circles under star nozzle!)
            mod_l = 0.78 + 0.22 * np.sin(2 * math.pi * 2.1 * lt)
            mod_r = 0.78 + 0.22 * np.cos(2 * math.pi * 2.1 * lt)
            env = _smooth_env(ln, sr, attack_s=0.08, release_s=0.11)
            flow_l = velvet * mod_l * env * 0.24
            flow_r = velvet * mod_r * env * 0.24
            # Soft delicate whipped-cream micro-bubble pops along extrusion
            rng_b = np.random.default_rng(seed=int(t_ev * 1000) + 99)
            t_b = 0.14
            while t_b < dur - 0.18:
                p_ln = int(0.045 * sr)
                pt = np.arange(p_ln, dtype=np.float32) / sr
                f0 = float(rng_b.uniform(300.0, 480.0))
                f_b = f0 + 260.0 * (pt / 0.045) ** 1.4
                pop = np.sin(2 * math.pi * np.cumsum(f_b) / sr) * np.exp(-pt * 52.0) * _smooth_env(p_ln, sr, 0.003, 0.012) * 0.065
                pan = float(rng_b.uniform(0.32, 0.68))
                idx_b = int(t_b * sr)
                rem = min(p_ln, ln - idx_b)
                if rem > 0:
                    flow_l[idx_b : idx_b + rem] += pop[:rem] * pan * 1.4
                    flow_r[idx_b : idx_b + rem] += pop[:rem] * (1.0 - pan) * 1.4
                t_b += float(rng_b.uniform(0.16, 0.27))
            add_sfx(t_ev, flow_l.astype(np.float32), flow_r.astype(np.float32))

        elif et == "swirl_ticks":
            # Lush ascending major-pentatonic celesta/kalimba chimes on 0.00mm locks!
            n_items = int(param)
            spacing = 0.28 if n_items <= 8 else 0.135
            for k in range(n_items):
                f_note = PENTA_SCALE[k % len(PENTA_SCALE)] * (1.25 if k >= len(PENTA_SCALE) else 1.0)
                chime = _celesta_note(f_note, 0.36, sr, amp=0.145)
                pan = 0.36 if (k % 2 == 0) else 0.64
                add_sfx(t_ev + k * spacing, (chime * pan * 1.35).astype(np.float32), (chime * (1.0 - pan) * 1.35).astype(np.float32))

        elif et in ("perfect_peak", "clutch_save"):
            # Crisp soft peak snap -> lush harp & celesta major-9th glissando shimmer!
            sn_ln = int(0.08 * sr)
            snt = np.arange(sn_ln, dtype=np.float32) / sr
            f_sn = 340.0 + 420.0 * (snt / 0.08) ** 1.3
            snap = np.sin(2 * math.pi * np.cumsum(f_sn) / sr) * np.exp(-snt * 32.0) * _smooth_env(sn_ln, sr, 0.003, 0.02) * 0.16
            add_sfx(t_ev, snap.astype(np.float32))

            notes = (
                [523.25, 659.25, 783.99, 987.77, 1174.66, 1567.98]
                if et == "perfect_peak"
                else [587.33, 739.99, 880.00, 1174.66, 1318.51, 1760.00]
            )
            for idx_n, freq in enumerate(notes):
                chime = _celesta_note(freq, 0.72, sr, amp=0.155)
                pan = 0.25 + 0.50 * (idx_n / max(1, len(notes) - 1))
                add_sfx(t_ev + 0.02 + idx_n * 0.036, (chime * (1.0 - pan) * 1.35).astype(np.float32), (chime * pan * 1.35).astype(np.float32))

        elif et == "topping_plop":
            # Cute bouncy bubble-pop + delicate warm marimba plink per gourmet topping!
            count = int(param)
            for k in range(count):
                ln = int(0.11 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                f0 = 380.0 + k * 95.0
                f_plop = f0 * (1.0 + 0.65 * (lt / 0.11) ** 1.2)
                plop = np.sin(2 * math.pi * np.cumsum(f_plop) / sr) * np.exp(-lt * 30.0) * _smooth_env(ln, sr, 0.004, 0.02) * 0.16
                bell = _celesta_note(PENTA_SCALE[(k + 2) % len(PENTA_SCALE)], 0.20, sr, amp=0.075)
                pan = 0.35 + 0.30 * (k % 2)
                add_sfx(t_ev + k * 0.095, (plop * pan * 1.3).astype(np.float32), (plop * (1.0 - pan) * 1.3).astype(np.float32))
                add_sfx(t_ev + k * 0.095 + 0.01, (bell * (1.0 - pan) * 1.2).astype(np.float32), (bell * pan * 1.2).astype(np.float32))

        elif et == "wobble_tension":
            # Playful elastic low-marimba / rubbery jelly throb (warm & fun, ZERO grating alarm!)
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            # Gentle rubbery jelly boing pulses every 0.28s
            sig = np.zeros(ln, dtype=np.float32)
            t_b = 0.06
            idx_p = 0
            while t_b < dur - 0.12:
                bln = min(int(0.22 * sr), ln - int(t_b * sr))
                if bln > 32:
                    bt = np.arange(bln, dtype=np.float32) / sr
                    prog = t_b / max(0.1, dur)
                    base_f = 135.0 + 35.0 * prog + (18.0 if idx_p % 2 == 0 else -12.0)
                    f_wob = base_f + 26.0 * np.sin(2 * math.pi * 9.0 * bt) * np.exp(-bt * 8.0)
                    pulse = (
                        np.sin(2 * math.pi * np.cumsum(f_wob) / sr) * 0.15
                        + np.sin(4 * math.pi * np.cumsum(f_wob) / sr) * 0.04
                    ) * np.exp(-bt * 9.5) * _smooth_env(bln, sr, 0.008, 0.03) * (0.7 + 0.5 * prog)
                    i0 = int(t_b * sr)
                    sig[i0 : i0 + bln] += pulse
                t_b += 0.27 - 0.05 * (t_b / max(0.1, dur))
                idx_p += 1
            add_sfx(t_ev, _fft_filter(sig, sr, low_hz=55.0, high_hz=900.0, slope=2.0))

        elif et == "whoosh_launch":
            # Silky warm velvet air-swoosh (zero ear-piercing hiss!)
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            air = _fft_filter(_pink_brown_noise(ln, seed=int(t_ev * 1000) + 7, tilt=1.2, sr=sr), sr, low_hz=240.0, high_hz=1750.0, slope=2.0)
            env = np.sin(math.pi * lt / dur) ** 1.4
            sweep = np.sin(2 * math.pi * (240.0 + 320.0 * (lt / dur) ** 1.5) * lt) * env * 0.11
            add_sfx(t_ev, (air * env * 0.24 + sweep).astype(np.float32))

        elif et == "cream_splat":
            # JUICY, BOUNCY, NON-HARSH CUSTARD CAMERA-SPLAT ("べちゃっ! ぷるんっ!")
            gain = float(param)
            ln = int(0.68 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            # 1. Warm pillowy sub-thud on camera glass (zero harsh crack!)
            f_thud = 135.0 * np.exp(-lt * 20.0) + 42.0
            thud = np.sin(2 * math.pi * np.cumsum(f_thud) / sr) * np.exp(-lt * 10.0) * _smooth_env(ln, sr, 0.004, 0.04) * 0.40
            # 2. Silky wet custard slap (warm bandpass pink noise 200..1350 Hz — creamy, NOT static!)
            wet_raw = _pink_brown_noise(ln, seed=int(t_ev * 1000) + 77, tilt=1.35, sr=sr)
            wet_custard = _fft_filter(wet_raw, sr, low_hz=200.0, high_hz=1350.0, slope=2.2)
            slap = wet_custard * np.exp(-lt * 11.5) * _smooth_env(ln, sr, 0.006, 0.05) * 0.42
            # 3. Comedic bouncy jelly wobble ("ぷるるんっ!" — round sine FM, zero harsh square!)
            f_jelly = 240.0 * np.exp(-lt * 6.0) + 165.0 + 75.0 * np.sin(2 * math.pi * 16.0 * lt) * np.exp(-lt * 5.0)
            jelly = np.sin(2 * math.pi * np.cumsum(f_jelly) / sr) * np.exp(-lt * 6.5) * _smooth_env(ln, sr, 0.015, 0.06) * 0.24
            sig = _fft_filter((thud + slap + jelly) * gain, sr, low_hz=38.0, high_hz=2600.0, slope=2.0)
            add_sfx(t_ev, sig.astype(np.float32))

        elif et == "drip_pops":
            # Cute wet cream droplet plops ("ぽたっ・ぽちゅっ") panned L/R!
            count = int(param)
            for k in range(count):
                ln = int(0.085 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                f0 = 360.0 + k * 65.0
                f_pop = f0 + 440.0 * (lt / 0.085) ** 1.45
                pop = np.sin(2 * math.pi * np.cumsum(f_pop) / sr) * np.exp(-lt * 32.0) * _smooth_env(ln, sr, 0.003, 0.018) * 0.135
                pan = 0.30 + 0.40 * (k % 2)
                add_sfx(t_ev + k * 0.095, (pop * pan * 1.25).astype(np.float32), (pop * (1.0 - pan) * 1.25).astype(np.float32))

    # Give SFX lush patisserie stereo room reverb & silky 6.8 kHz warmth ceiling!
    sfx_l, sfx_r = _stereo_cafe_reverb(sfx_l, sfx_r, sr, wet=0.26)
    sfx_l = _fft_filter(sfx_l, sr, low_hz=35.0, high_hz=6800.0, slope=1.8)
    sfx_r = _fft_filter(sfx_r, sr, low_hz=35.0, high_hz=6800.0, slope=1.8)

    # =========================================================================
    # 3. CRISP NATURAL JAPANESE VOICEOVER + SMOOTH SIDECHAIN DUCKING & MASTERING
    # =========================================================================
    with tempfile.TemporaryDirectory() as tmpd:
        prev_end = 0
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            cw = Path(tmpd) / f"cue_{idx}.wav"
            if synthesize_tts_line(line_txt, cw, ffmpeg_bin=ffmpeg_bin, rate=rate, pitch=pitch, sr=sr):
                with wave.open(str(cw), "rb") as wf:
                    arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                pk = float(np.max(np.abs(arr))) if len(arr) else 0.0
                if pk > 0.01:
                    arr = (arr / pk) * 0.86
                s0 = max(int(cue_t * sr), prev_end + int(0.03 * sr))
                ln = min(len(arr), n_samples - s0)
                if ln > 0:
                    voice[s0 : s0 + ln] += arr[:ln] * _smooth_env(ln, sr, attack_s=0.006, release_s=0.015)
                    prev_end = s0 + ln

    # Smooth musical sidechain ducking for BGM under VO (zero pumping, crystal-clear speech)
    active = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.075 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_act = np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)
    duck = 1.0 - 0.68 * smooth_act

    # Gentle warm analog-style mix bus + exact RMS loudness target (-15 dB) before true-peak limiter
    mix_l = bgm_l * duck * 0.96 + sfx_l * 0.92 + voice * 1.05
    mix_r = bgm_r * duck * 0.96 + sfx_r * 0.92 + voice * 1.05
    cur_rms = float(np.sqrt(0.5 * (np.mean(mix_l ** 2) + np.mean(mix_r ** 2))))
    if cur_rms > 1e-5:
        gain_norm = min(2.2, 0.185 / cur_rms)
        mix_l *= gain_norm
        mix_r *= gain_norm
    raw_l = np.tanh(mix_l * 0.95) * 0.92
    raw_r = np.tanh(mix_r * 0.95) * 0.92

    pcm_l = np.clip(raw_l * 32767.0, -32767, 32767).astype(np.int16)
    pcm_r = np.clip(raw_r * 32767.0, -32767, 32767).astype(np.int16)
    stereo = np.column_stack([pcm_l, pcm_r])

    raw_wav = wav_path.with_name(wav_path.stem + "_raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    # Final studio FFmpeg mastering pass: resample 48kHz -> warm tilt EQ -> true-peak limiter (<= -1.2 dBTP, zero clipping!)
    master_af = (
        "aresample=48000,"
        "highpass=f=32,"
        "equalizer=f=180:t=q:w=1.0:g=1.2,"
        "equalizer=f=4800:t=q:w=1.3:g=-1.2,"
        "lowpass=f=11000:p=2,"
        "alimiter=limit=0.87:attack=5:release=60:level=disabled"
    )
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(raw_wav), "-af", master_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)


# =============================================================================
# Pro Kinetic Typography, Impact Shake, Flash & Tension Overlay Compositor
# =============================================================================

def draw_overlay(frame_img: Image.Image, t: float, total_dur: float, segments: list, font_path: str, fonts: dict) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    # 1. Impact energy (camera shake + zoom punch + RGB chromatic burst on splats!)
    impact_pulse = 0.0
    splat_pulse = 0.0
    for pt in IMPACT_PEAKS:
        dt = t - pt
        if 0.0 <= dt < 0.30:
            impact_pulse = max(impact_pulse, math.exp(-dt * 11.5))
    for st in SPLAT_PEAKS:
        dt = t - st
        if 0.0 <= dt < 0.34:
            splat_pulse = max(splat_pulse, math.exp(-dt * 9.5))

    # Impact zoom punch + damped spatial camera shake
    if impact_pulse > 0.05:
        zoom = 1.0 + 0.045 * impact_pulse
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(18 * impact_pulse * math.sin(t * 95.0))
        dy = int(20 * impact_pulse * math.cos(t * 78.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    # RGB chromatic aberration burst on explosive camera splats!
    if splat_pulse > 0.14:
        sh = int(14 * splat_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    # Cut & Impact flash
    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.075:
            flash = max(flash, (1.0 - dt_c / 0.075) ** 1.9)
    for st in SPLAT_PEAKS:
        dt_s = t - st
        if 0.0 <= dt_s < 0.09:
            flash = max(flash, (1.0 - dt_s / 0.09) ** 1.6 * 0.85)

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Subtle top & bottom gradient scrims so captions pop cleanly over creamy whites
    for gy in range(0, 220, 14):
        alpha = int(145 * (1.0 - gy / 220.0) ** 1.45)
        draw.rectangle((0, gy, W, gy + 14), fill=(22, 12, 10, alpha))
    for gy in range(0, 410, 14):
        alpha = int(165 * (gy / 410.0) ** 1.35)
        draw.rectangle((0, H - 410 + gy, W, H - 410 + gy + 14), fill=(22, 12, 10, alpha))

    # Shot 3 high-stakes wobble pulsing danger edge glow (7.80s - 9.72s)
    if 7.80 <= t <= 9.72:
        p_warn = 0.5 + 0.5 * math.sin((t - 7.80) * 18.0)
        edge_a = int(68 * p_warn)
        for bw in range(0, 56, 8):
            a = int(edge_a * (1.0 - bw / 56.0))
            draw.rectangle((bw, bw, W - bw, H - bw), outline=(255, 62, 72, a), width=8)

    def draw_rich_line_autofit(cx: int, y: int, tokens: list, base_font_key: str, base_size: int, outer: int = 14, inner: int = 5):
        max_w = W - 64
        font = fonts[base_font_key]
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        total_w = sum(widths)
        if total_w > max_w and total_w > 0:
            scaled_sz = max(24, int(base_size * (max_w / total_w)))
            font = ImageFont.truetype(font_path, scaled_sz)
            widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
            total_w = sum(widths)

        cur_x = cx - total_w / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 4, y + 6), tx, font=font, fill=(0, 0, 0, 225), stroke_width=outer + 2, stroke_fill=(0, 0, 0, 210))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(32, 16, 12, 255), stroke_width=outer, stroke_fill=(32, 16, 12, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(32, 16, 12, 255))
                px += w

    # Compact corner DAY 20 / 100 badge (strictly obeying SHORTS_RULES.md)
    day_txt = "DAY 20 / 100"
    d_tw = draw.textlength(day_txt, font=fonts["mini"])
    draw.rounded_rectangle((32, 18, int(32 + d_tw + 36), 62), radius=14, fill=(232, 48, 86, 248), outline=(253, 224, 71, 250), width=3)
    draw.text((50, 26), day_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    # Active segment lookup
    hook_top, sub_lines, seg_start = [], [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, hook_top, sub_lines = seg
            break

    age = max(0.0, t - seg_start)
    # Kinetic spring pop-in (snappy overshoot settling in ~0.18s)
    spring_y = int(26 * math.exp(-age * 16.0) * math.cos(age * 24.0))

    if hook_top:
        draw_rich_line_autofit(W // 2, 86 + spring_y // 2, hook_top, "hook", 52, outer=15, inner=6)

    if sub_lines:
        base_y = 1426 if len(sub_lines) == 2 else 1492
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 82 + spring_y, line_tokens, "sub", 48, outer=13, inner=5)

    # Compact non-intrusive bottom URL / sub pill (NO trailing 7-8s CTA screen!)
    if t >= total_dur - 1.5:
        badge_txt = "★ 毎日新作！チャンネル登録＆コメ欄から挑戦 ▼"
        outline_col = (253, 224, 71, 250)
        fill_col = (232, 48, 86, 238)
    else:
        badge_txt = "▼ 今すぐスマホで巻けるURLはコメ欄へ！"
        outline_col = (253, 224, 71, 235)
        fill_col = (28, 16, 14, 218)

    tw = draw.textlength(badge_txt, font=fonts["mini"])
    pad_x = 30
    bx0 = int((W - tw) / 2 - pad_x)
    bx1 = int((W + tw) / 2 + pad_x)
    draw.rounded_rectangle((bx0, 1664, bx1, 1720), radius=26, fill=fill_col, outline=outline_col, width=3)
    draw.text(((W - tw) / 2, 1678), badge_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    if flash > 0.02:
        draw.rectangle((0, 0, W, H), fill=(255, 255, 255, int(142 * flash)))

    # Slim golden progress bar
    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(24, 14, 12, 165))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(253, 224, 71, 255))

    return Image.alpha_composite(img, overlay).convert("RGB")


# =============================================================================
# Shot 1: Blender 4.5 RTX 3D Cinematic Hook Renderer (Local High-Quality Path)
# =============================================================================

def render_blender_hook(blender_bin: str, hook_frames_dir: Path, n_frames: int, samples: int, reuse: bool) -> bool:
    script_path = DAY20_SHORTS_DIR / "blender_hook_render.py"
    if not script_path.exists():
        print(f"[WARN] Missing {script_path}, falling back to Chrome hook.")
        return False

    expected_last = hook_frames_dir / f"frame_{n_frames - 1:04d}.jpg"
    if reuse and expected_last.exists():
        print(f"[Blender Hook] Reusing cached {n_frames} frames from {hook_frames_dir}")
        return True

    shutil.rmtree(hook_frames_dir, ignore_errors=True)
    hook_frames_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        blender_bin, "--background",
        "--python", str(script_path),
        "--",
        "--assets-dir", str(ASSETS_DIR),
        "--out-dir", str(hook_frames_dir),
        "--fps", str(FPS),
        "--frames", str(n_frames),
        "--width", "1080",
        "--height", "1920",
        "--samples", str(samples),
    ]
    print(f"[Blender Hook] Launching Blender 4.5 EEVEE Next ({n_frames} frames @ {samples} samples)...")
    t0 = time.time()
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0 or not expected_last.exists():
        print(f"[WARN] Blender hook render failed (rc={res.returncode}), falling back to Chrome hook.\n{res.stdout[-800:]}")
        return False
    print(f"[Blender Hook] Rendered {n_frames} frames in {time.time() - t0:.1f}s!")
    return True


def composite_blender_hook_frames(hook_frames_dir: Path, out_frames_dir: Path, n_frames: int, font_path: str, segments: list):
    fonts = {
        "hook": ImageFont.truetype(font_path, 52),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
    }
    dt_sec = 1.0 / FPS
    for f_idx in range(n_frames):
        t = f_idx * dt_sec
        src = hook_frames_dir / f"frame_{f_idx:04d}.jpg"
        raw_img = Image.open(src).convert("RGB")
        frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts)
        frame.save(out_frames_dir / f"frame_{f_idx:04d}.jpg", quality=93)
    print(f"[Blender Hook] Composited {n_frames} frames with kinetic typography & FX!")


# =============================================================================
# Chrome 60fps Gameplay Workers (Shots 2, 3, 4 + Optional CI Fallback Shot 1)
# =============================================================================

def drive_demo_frame(cdp: SimpleCDP, f_idx: int, dt_sec: float):
    """
    Drives @game-dev's window.__SWIRL_DEMO__ deterministically at exact 60fps per frame.
    Uses __ADVANCE_RAF__ when in finishing/collapsed phases so toppings, camera orbit,
    and camera-lens cream drips animate at exact 1/60s steps regardless of screenshot latency.
    """
    t = f_idx * dt_sec
    f_s1_end = int(round(T_SHOT1_END * FPS))   # 156
    f_s2_end = int(round(T_SHOT2_END * FPS))   # 396
    f_s3_end = int(round(T_SHOT3_END * FPS))   # 660
    dt_ms = dt_sec * 1000.0

    # --- Shot 1 (CI Fallback when Blender is unavailable): 13-tier Rainbow Wobble -> Camera Splat ---
    if f_idx < f_s1_end:
        local_t = t
        if f_idx == 0:
            cdp.eval_js(
                "window.__SWIRL_DEMO__.setMode('order', 5);"
                "window.__SWIRL_DEMO__.setHudMinimal(true);"
                "window.__SWIRL_DEMO__.buildSwirlInstant(12.2, { flavor: 'rainbow', wobble: 0.52 });"
            )
        if local_t < 1.38:
            p = local_t / 1.38
            wob = 0.52 + 0.44 * (p ** 1.3)
            ox = 0.14 * math.sin(local_t * 10.5) * p
            cdp.eval_js(
                f"window.__SWIRL_DEMO__.stepDemoSwirl({dt_sec:.6f}, "
                f"{{ speed: 1.5, offsetX: {ox:.4f}, offsetZ: 0.04, wobbleOverride: {wob:.4f}, noCollapse: true }});"
            )
        elif f_idx == int(round(1.38 * FPS)):
            cdp.eval_js("window.__SWIRL_DEMO__.triggerCameraSplat({ stampText: '限界突破ベチャァ!!' });")
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")
        else:
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")

    # --- Shot 2 (2.60s - 6.60s): Matcha x Vanilla 2-tone 5-tier 0.00mm GOD SWIRL & PERFECT PEAK + Toppings ---
    elif f_idx < f_s2_end:
        local_t = t - T_SHOT1_END
        f_finish = int(round((T_SHOT1_END + 2.66) * FPS))
        if f_idx == f_s1_end:
            cdp.eval_js(
                "window.__SWIRL_DEMO__.setMode('order', 2);"
                "window.__SWIRL_DEMO__.setFlavor('matcha_mix');"
                "window.__SWIRL_DEMO__.setHudMinimal(true);"
                "window.__SWIRL_DEMO__.buildSwirlInstant(0.6, { flavor: 'matcha_mix', wobble: 0.02 });"
            )
        if f_idx < f_finish:
            cdp.eval_js(
                f"window.__SWIRL_DEMO__.stepDemoSwirl({dt_sec:.6f}, "
                f"{{ speed: 3.20, radiusScale: 1.0, offsetX: 0, offsetZ: 0, wobbleOverride: 0.02, noCollapse: true }});"
            )
        elif f_idx == f_finish:
            cdp.eval_js("window.__SWIRL_DEMO__.triggerPerfectFinish();")
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")
        else:
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")

    # --- Shot 3 (6.60s - 11.00s): 10-tier Golden Mango High-Stakes Wobble & Clutch Recovery ---
    elif f_idx < f_s3_end:
        local_t = t - T_SHOT2_END
        f_finish = int(round((T_SHOT2_END + 3.16) * FPS))
        if f_idx == f_s2_end:
            cdp.eval_js(
                "window.__SWIRL_DEMO__.setMode('order', 4);"
                "window.__SWIRL_DEMO__.setFlavor('mango_caramel');"
                "window.__SWIRL_DEMO__.setHudMinimal(true);"
                "window.__SWIRL_DEMO__.buildSwirlInstant(5.8, { flavor: 'mango_caramel', wobble: 0.14 });"
            )
        if f_idx < f_finish:
            if local_t < 1.10:
                p = local_t / 1.10
                wob = 0.14 + 0.42 * p
                ox = 0.04 * math.sin(local_t * 6.0)
                spd = 2.65
            elif local_t < 2.70:
                # High-stakes tension speed-ramp slowdown with dramatic 86% wobble!
                p = (local_t - 1.10) / 1.60
                wob = 0.56 + 0.32 * math.sin(p * math.pi * 0.85)
                ox = 0.11 * math.sin(local_t * 11.5)
                spd = 1.95
            else:
                # Clutch center-axis recovery locking 10.0 tiers!
                p = (local_t - 2.70) / 0.46
                wob = 0.72 * (1.0 - p) + 0.06 * p
                ox = 0.0
                spd = 2.80
            cdp.eval_js(
                f"window.__SWIRL_DEMO__.stepDemoSwirl({dt_sec:.6f}, "
                f"{{ speed: {spd:.3f}, radiusScale: 1.0, offsetX: {ox:.4f}, offsetZ: 0, wobbleOverride: {wob:.4f}, noCollapse: true }});"
            )
        elif f_idx == f_finish:
            cdp.eval_js("window.__SWIRL_DEMO__.triggerPerfectFinish();")
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")
        else:
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")

    # --- Shot 4 (11.00s - 14.60s): 15-tier Rainbow Mega-Tower Climax -> Explosive Camera Splat ---
    else:
        local_t = t - T_SHOT3_END
        f_splat = int(round((T_SHOT3_END + 2.30) * FPS))
        if f_idx == f_s3_end:
            cdp.eval_js(
                "window.__SWIRL_DEMO__.setMode('order', 5);"
                "window.__SWIRL_DEMO__.setFlavor('rainbow');"
                "window.__SWIRL_DEMO__.setHudMinimal(true);"
                "window.__SWIRL_DEMO__.buildSwirlInstant(9.6, { flavor: 'rainbow', wobble: 0.24 });"
            )
        if f_idx < f_splat:
            p = local_t / 2.30
            wob = 0.24 + 0.72 * (p ** 1.45)
            ox = 0.12 * math.sin(local_t * 11.0) * (p ** 1.2)
            cdp.eval_js(
                f"window.__SWIRL_DEMO__.stepDemoSwirl({dt_sec:.6f}, "
                f"{{ speed: 3.95, radiusScale: 1.0, offsetX: {ox:.4f}, offsetZ: 0.04, wobbleOverride: {wob:.4f}, noCollapse: true }});"
            )
        elif f_idx == f_splat:
            cdp.eval_js("window.__SWIRL_DEMO__.triggerCameraSplat({ stampText: '15段目で崩壊ベチャァ!!' });")
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")
        else:
            cdp.eval_js(f"window.__ADVANCE_RAF__({dt_ms:.4f});")


def render_chrome_worker(
    worker_id: int,
    f_start: int,
    f_end: int,
    port: int,
    browser: str,
    font_path: str,
    segments: list,
    frames_dir: Path,
):
    dt_sec = 1.0 / FPS
    fonts = {
        "hook": ImageFont.truetype(font_path, 52),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
    }

    use_hw_gpu = (
        platform.system() == "Windows"
        and os.environ.get("USE_SWIFTSHADER") != "1"
        and not os.environ.get("CI")
        and not os.environ.get("GITHUB_ACTIONS")
    )

    # Stagger worker startups more generously on software WebGL / CI so 2 processes don't spike CPU together
    time.sleep(worker_id * (0.4 if use_hw_gpu else 1.5))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d20_w{worker_id}_")

    chrome_flags = [
        browser, "--headless=new", "--no-sandbox",
        "--disable-dev-shm-usage", "--disable-extensions", "--disable-background-networking",
        "--mute-audio", "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={dbg_port}",
        "--window-size=540,960",
    ]
    if use_hw_gpu:
        # Hardware GPU WebGL on Windows RTX 3050!
        chrome_flags += ["--use-gl=angle", "--use-angle=d3d11", "--ignore-gpu-blocklist"]
    else:
        chrome_flags += [
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--enable-webgl", "--ignore-gpu-blocklist",
        ]
    chrome_flags.append("about:blank")

    proc = subprocess.Popen(chrome_flags, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        ws_url = None
        for _ in range(200):
            if proc.poll() is not None:
                err_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                raise RuntimeError(f"Worker {worker_id}: Chrome exited early ({proc.returncode}): {err_out[-400:]}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=2.0) as resp:
                    pages = json.loads(resp.read().decode("utf-8"))
                    for p in pages:
                        if p.get("type") == "page" and not p.get("url", "").startswith("chrome://"):
                            ws_url = p["webSocketDebuggerUrl"]
                            break
                    if ws_url:
                        break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError(f"Worker {worker_id}: Failed to connect to Chrome DevTools")

        cdp = SimpleCDP(ws_url, timeout=120.0)
        # Hardware GPU renders native 2x retina (1080x1920); SwiftShader/CI uses 1x (540x960 -> BICUBIC 1080x1920, 4x faster!)
        dpr = 2.0 if use_hw_gpu else 1.0
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": dpr, "mobile": True})
        # Lock requestAnimationFrame so every single captured frame advances by exact 1/60s (zero drift!)
        cdp.call("Page.enable")
        cdp.call("Page.addScriptToEvaluateOnNewDocument", {
            "source": (
                "window.__RAF_CBS__ = [];"
                "window.__NOW_MS__ = performance.now();"
                "window.requestAnimationFrame = function(cb){ window.__RAF_CBS__.push(cb); return window.__RAF_CBS__.length; };"
                "window.__ADVANCE_RAF__ = function(dtMs){"
                "  window.__NOW_MS__ += dtMs;"
                "  const cbs = window.__RAF_CBS__.splice(0);"
                "  for (let i = 0; i < cbs.length; i++) cbs[i](window.__NOW_MS__);"
                "};"
            )
        })
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day20-soft-swirl-3d/index.html?demo=1"})

        # Wait for game & all 4 Blender GLBs to load cleanly
        ready = False
        for _ in range(400):
            ready = cdp.eval_js("Boolean(window.__SWIRL_DEMO__ && window.__SWIRL_DEMO__.isReady().ready)")
            if ready:
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {worker_id}: window.__SWIRL_DEMO__.isReady().ready did not become true")

        # Hide title & push sleek top telemetry neatly below our Shorts top hook caption!
        cdp.eval_js(
            "window.__SWIRL_DEMO__.hideTitle();"
            "window.__SWIRL_DEMO__.setHudMinimal(true);"
            "const st = document.createElement('style');"
            "st.textContent = '.top-hud { margin-top: 84px !important; }';"
            "document.head.appendChild(st);"
        )

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            drive_demo_frame(cdp, f_idx, dt_sec)
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=93)

        cdp.close()
        print(f"[Chrome Worker {worker_id}] Finished frames {f_start}..{f_end - 1}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


def write_youtube_metadata(out_path: Path):
    src = DAY20_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def build_segments():
    W_COL = (255, 255, 255)
    Y_COL = (253, 224, 71)
    R_COL = (255, 78, 108)
    C_COL = (56, 189, 248)
    G_COL = (74, 222, 128)
    M_COL = (255, 196, 62)

    return [
        # Shot 1 (0.00 - 2.60s): Blender 4.5 Cinematic Mega-Tower Collapse & Camera Splat Hook
        (0.00, 1.62, [("限界までソフトクリーム", W_COL), ("積んだ結果ｗ", R_COL)], [
            [("欲張って積みすぎたら ", W_COL), ("グラグラ限界!!", Y_COL)],
        ]),
        (1.62, T_SHOT1_END, [("限界までソフトクリーム", W_COL), ("積んだ結果ｗ", R_COL)], [
            [("【悲報】カメラレンズに", W_COL), ("顔面ベチャァ!!", R_COL)],
        ]),
        # Shot 2 (2.60 - 6.60s): Matcha x Vanilla 2-tone 0.00mm GOD SWIRL + Toppings
        (T_SHOT1_END, 5.28, [("抹茶×バニラ 2色巻き ", G_COL), ("ズレ0.00mm神業!!", Y_COL)], [
            [("★ 星型ノズルで ", W_COL), ("とろ〜り理想の巻き!!", G_COL)],
        ]),
        (5.28, T_SHOT2_END, [("抹茶×バニラ 2色巻き ", G_COL), ("ズレ0.00mm神業!!", Y_COL)], [
            [("PERFECT PEAK 0.00mm!!", Y_COL)],
            [("マカロン＆ウェハース豪華トッピング!!", W_COL)],
        ]),
        # Shot 3 (6.60 - 11.00s): 10-tier Golden Mango Wobble & Clutch Recovery
        (T_SHOT2_END, 9.72, [("黄金マンゴー10段 ", M_COL), ("グラグラ限界寸前!!", R_COL)], [
            [("傾きMAX!! ", R_COL), ("落ちる…落ちるっ!!", Y_COL)],
        ]),
        (9.72, T_SHOT3_END, [("黄金マンゴー10段 ", M_COL), ("奇跡の立て直し!!", G_COL)], [
            [("★ 軸を戻して ", W_COL), ("10段ピタ止め成功!!", Y_COL)],
        ]),
        # Shot 4 (11.00 - 14.60s): 15-tier Rainbow Mega-Tower Climax -> Camera Splat Loop
        (T_SHOT3_END, 13.52, [("伝説の虹色15段 ", C_COL), ("限界メガタワー!!", Y_COL)], [
            [("天井突破!? ", W_COL), ("前代未聞のレインボー15段!!", C_COL)],
        ]),
        (13.52, TOTAL_DUR + 0.1, [("伝説の虹色15段 ", C_COL), ("限界メガタワー!!", Y_COL)], [
            [("15段目で顔面ベチャァｗｗ", R_COL)],
            [("あなたは何段まで積める？", Y_COL)],
        ]),
    ]


def main():
    parser = argparse.ArgumentParser(description="Generate Day 20 YouTube Short (1080x1920, 60fps)")
    parser.add_argument("--no-blender", action="store_true", help="Force Chrome fallback for Shot 1")
    parser.add_argument("--reuse-hook", action="store_true", help="Reuse cached Blender hook frames if present")
    parser.add_argument("--blender-samples", type=int, default=8, help="EEVEE TAA render samples for Shot 1")
    parser.add_argument("--keep-frames", action="store_true", help="Keep rendered frames directory for debugging")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    blender_bin = None if args.no_blender else find_blender()
    segments = build_segments()

    print(f"[Day 20 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 20 Shorts] Browser: {browser}")
    print(f"[Day 20 Shorts] Font   : {font_path}")
    print(f"[Day 20 Shorts] Blender: {blender_bin or 'None (CI Chrome fallback)'}")

    frames_dir = RENDER_CACHE_DIR / "final_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    f_s1_end = int(round(T_SHOT1_END * FPS))   # 156
    f_s2_end = int(round(T_SHOT2_END * FPS))   # 396
    f_s3_end = int(round(T_SHOT3_END * FPS))   # 660

    use_blender_hook = False
    if blender_bin and (ASSETS_DIR / "waffle_cone.glb").exists():
        hook_cache = RENDER_CACHE_DIR / "hook_frames"
        use_blender_hook = render_blender_hook(
            blender_bin=blender_bin,
            hook_frames_dir=hook_cache,
            n_frames=f_s1_end,
            samples=args.blender_samples,
            reuse=args.reuse_hook,
        )
        if use_blender_hook:
            composite_blender_hook_frames(hook_cache, frames_dir, f_s1_end, font_path, segments)

    srv, port = start_static_server(ROOT)
    try:
        chunks = []
        if not use_blender_hook:
            chunks.append((0, 0, f_s1_end))
        chunks.extend([
            (1, f_s1_end, f_s2_end),
            (2, f_s2_end, f_s3_end),
            (3, f_s3_end, TOTAL_FRAMES),
        ])

        is_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
        max_w = 2 if (is_ci or platform.system() != "Windows" or os.environ.get("USE_SWIFTSHADER") == "1") else 3
        workers = max(1, min(len(chunks), max_w))
        print(f"[Day 20 Shorts] Rendering Chrome gameplay chunks ({len(chunks)} shots across {workers} workers)...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 20 Shorts] Synthesizing VO + multi-layer ASMR SFX + Patisserie BGM...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day20_short.mp4"
        print(f"[Day 20 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
        subprocess.run(
            [
                ffmpeg_bin, "-y",
                "-framerate", str(FPS),
                "-i", str(frames_dir / "frame_%04d.jpg"),
                "-i", str(wav_path),
                "-c:v", "libx264", "-preset", "medium", "-crf", "16",
                "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        write_youtube_metadata(OUT_DIR / "youtube_metadata.txt")
        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 20 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
