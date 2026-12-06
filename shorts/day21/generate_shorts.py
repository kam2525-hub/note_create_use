#!/usr/bin/env python3
"""
Day 21 YouTube Shorts (1080x1920, 60fps, 14.4s) — HOMERUN DERBY 3D
High-retention 4-shot vertical production:
  - Shot 1 (0.00s - 2.50s, 150 frames): Blender 4.5 (EEVEE Next + RTX) 3D cinematic 195km/h flaming meteor pitch
                                        -> GOD BARREL bat smash -> exploding TARGET 122M LED scoreboard!
                                        (Clean Chrome fallback if NO_BLENDER=1 / CI)
  - Shot 2 (2.50s - 6.20s, 222 frames): 60fps gameplay — 165km/h straight -> real 4.8G G-Scope whip spike
                                        -> 184.2m GOD BARREL + 3D Bat Flip + LED scoreboard blast!
  - Shot 3 (6.20s - 10.60s, 264 frames): 60fps gameplay — FEVER x3 flame bat vs 195km/h Inferno Fastball
                                         -> 214.8m cosmic blast smashing BLAZE BAT giant billboard!
  - Shot 4 (10.60s - 14.40s, 228 frames): 60fps gameplay — Foul ball (parking lot car ¥480,000!)
                                          -> crimson DANGER beanball -> camera lens spiderweb crack punchline!

Cross-platform: Runs locally on Windows (Blender 4.5 + RTX + Windows JP fonts + FFmpeg + Chrome)
AND on GitHub Actions ubuntu-latest (Chrome SwiftShader + Noto Sans CJK + apt FFmpeg).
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
DAY21_SHORTS_DIR = ROOT / "shorts" / "day21"
OUT_DIR = DAY21_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY21_SHORTS_DIR / "render_cache"
ASSETS_DIR = ROOT / "games" / "day21-homerun-derby-3d" / "assets"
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
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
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
    raise RuntimeError("No Japanese bold font found")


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
# Timeline (14.40s @ 60fps = 864 frames), Narration, Stadium BGM & SFX Mastering
# =============================================================================

FPS = 60
TOTAL_DUR = 14.40
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 864 frames

T_SHOT1_END = 2.50   # 0.00 - 2.50s (150f): Blender 4.5 Cinematic Hook (195km/h -> GOD BARREL -> Scoreboard Smash!)
T_SHOT2_END = 6.20   # 2.50 - 6.20s (222f): 165km/h Straight -> Real 4.8G Whip -> 184.2m Scoreboard Blast!
T_SHOT3_END = 10.60  # 6.20 - 10.60s (264f): FEVER x3 Flame Bat vs 195km/h Inferno -> 214.8m Billboard Blast!
T_SHOT4_END = 14.40  # 10.60 - 14.40s (228f): Foul Car ¥480,000 -> Crimson Beanball Lens Spiderweb Crack!

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
IMPACT_PEAKS = [0.65, 1.83, 3.65, 5.15, 7.30, 8.95, 13.54]
BLAST_PEAKS = [0.65, 1.83, 5.15, 8.95, 13.54]

NARRATION_CUES = [
    (0.04, "スマホをガチ振りして電光掲示板ぶっ壊してみたｗ", "+20%", "+3Hz"),
    (2.58, "実機ブン振りで184メートル場外弾！掲示板が爆散！", "+20%", "+3Hz"),
    (6.28, "195キロの炎の魔球も看板ごと粉砕！", "+21%", "+4Hz"),
    (10.68, "ファウルで弁償48万！からの顔面直撃レンズ粉砕ｗ", "+20%", "+3Hz"),
]

SFX_CUES = [
    # Shot 1 (Blender Hook): 195km/h flame jet -> GOD BARREL crack -> crowd roar -> LED scoreboard explosion!
    (0.05, "flame_pitch", 0.58),
    (0.65, "god_crack", 1.15),
    (0.74, "crowd_roar", 1.55),
    (1.83, "scoreboard_boom", 1.15),
    # Shot 2 (165km/h Straight -> 184.2m): pitch whoosh -> whip crack -> crowd -> scoreboard blast!
    (3.04, "pitch_whoosh", 0.56),
    (3.65, "god_crack", 1.10),
    (3.78, "crowd_roar", 1.80),
    (5.15, "scoreboard_boom", 1.05),
    # Shot 3 (FEVER x3 vs 195km/h Flame Meteor): roaring jet -> cosmic crack -> crowd -> billboard explosion!
    (6.72, "flame_pitch", 0.56),
    (7.30, "god_crack", 1.22),
    (7.42, "crowd_roar", 2.20),
    (8.95, "scoreboard_boom", 1.15),
    # Shot 4 (Foul Car ¥480,000 -> Crimson Beanball Lens Crack!)
    (10.86, "pitch_whoosh", 0.42),
    (11.28, "foul_crack", 0.90),
    (11.65, "car_shatter", 1.10),
    (12.50, "danger_alarm", 0.72),
    (13.54, "lens_crack", 1.25),
]


def _fft_filter(sig: np.ndarray, sr: int, low_hz: float = 0.0, high_hz: float = 20000.0, slope: float = 2.0) -> np.ndarray:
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


def _pink_noise(n: int, seed: int, tilt: float = 1.0, sr: int = 44100) -> np.ndarray:
    rng = np.random.default_rng(seed=seed)
    white = rng.standard_normal(n).astype(np.float32)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, d=1.0 / sr)
    shaping = 1.0 / np.maximum(freqs, 25.0) ** (tilt * 0.5)
    shaping[0] = 0.0
    out = np.fft.irfft(spec * shaping, n=n).astype(np.float32)
    pk = float(np.max(np.abs(out))) if n > 0 else 1.0
    return out / max(pk, 1e-6)


def _smooth_env(n: int, sr: int, attack_s: float = 0.006, release_s: float = 0.020) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a_n = min(n // 2, max(1, int(attack_s * sr)))
    r_n = min(n // 2, max(1, int(release_s * sr)))
    env[:a_n] = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32)))
    env[-r_n:] *= 0.5 * (1.0 + np.cos(math.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32)))
    return env


def _stadium_reverb(sig_l: np.ndarray, sig_r: np.ndarray, sr: int, wet: float = 0.24) -> tuple[np.ndarray, np.ndarray]:
    n = len(sig_l)
    wet_l = np.zeros(n, dtype=np.float32)
    wet_r = np.zeros(n, dtype=np.float32)
    taps = [
        (0.029, 0.36, 0.14), (0.047, 0.16, 0.34),
        (0.073, 0.26, 0.15), (0.109, 0.14, 0.24),
        (0.163, 0.18, 0.11), (0.227, 0.10, 0.16),
        (0.311, 0.11, 0.08), (0.409, 0.07, 0.09),
    ]
    for delay_s, gl, gr in taps:
        d = int(delay_s * sr)
        if d < n:
            wet_l[d:] += sig_l[: n - d] * gl + sig_r[: n - d] * (gr * 0.4)
            wet_r[d:] += sig_r[: n - d] * gr + sig_l[: n - d] * (gl * 0.4)
    wet_l = _fft_filter(wet_l, sr, low_hz=140.0, high_hz=4200.0, slope=1.8)
    wet_r = _fft_filter(wet_r, sr, low_hz=140.0, high_hz=4200.0, slope=1.8)
    return sig_l + wet_l * wet, sig_r + wet_r * wet


def synthesize_tts_line(text: str, out_wav: Path, ffmpeg_bin: str, rate: str = "+20%", pitch: str = "+3Hz", sr: int = 44100) -> bool:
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
            af = (
                f"aresample={sr},"
                "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,areverse,"
                "highpass=f=100,lowpass=f=8200:p=2,"
                "equalizer=f=220:t=q:w=1.2:g=1.6,"
                "equalizer=f=3000:t=q:w=1.4:g=2.4,"
                "acompressor=threshold=-16dB:ratio=2.8:attack=6:release=80:makeup=1.8"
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
    # 1. HIGH-VOLTAGE STADIUM NIGHT-GAME SYNTH-BRASS & ROCK DRUM BGM @ 142 BPM
    # =========================================================================
    bpm = 142.0
    beat_dur = 60.0 / bpm
    step_dur = beat_dur / 2.0  # driving eighth notes

    # Heroic baseball sports anthem progression: D5 -> Bb5 -> C5 -> A5 (stadium horn power!)
    roots = [73.42, 58.27, 65.41, 55.00]
    brass_chords = [
        [293.66, 440.00, 587.33],  # D5 power
        [233.08, 349.23, 466.16],  # Bb5 power
        [261.63, 392.00, 523.25],  # C5 power
        [220.00, 329.63, 440.00],  # A5 power
    ]
    lead_riff = [587.33, 587.33, 659.25, 698.46, 880.00, 698.46, 659.25, 587.33]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        t_step = i * step_dur
        s0 = int(t_step * sr)
        s_len = min(int(step_dur * 0.96 * sr), n_samples - s0)
        if s_len <= 16:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bar_idx = (i // 8) % len(roots)
        bf = roots[bar_idx] * (2.0 if (i % 2 == 1) else 1.0)
        hype = 1.18 if (T_SHOT2_END <= t_step < T_SHOT3_END) else 1.0

        # Driving octave rock/synth bass on every eighth note
        b_env = np.exp(-lt * 7.5) * _smooth_env(s_len, sr, 0.004, 0.015)
        bass = (np.sin(2 * math.pi * bf * lt) * 0.72 + np.sin(4 * math.pi * bf * lt) * 0.28 + np.tanh(np.sin(2 * math.pi * bf * lt) * 2.2) * 0.22) * b_env * 0.14
        bgm_l[s0 : s0 + s_len] += bass
        bgm_r[s0 : s0 + s_len] += bass

        # Punchy stadium kick on beats 1, 3 (and syncopated &)
        if i % 4 == 0 or i % 8 == 5:
            kf = 150.0 * np.exp(-lt * 32.0) + 46.0
            k_env = np.exp(-lt * 14.0) * _smooth_env(s_len, sr, 0.002, 0.015)
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * k_env * 0.22
            bgm_l[s0 : s0 + s_len] += kick
            bgm_r[s0 : s0 + s_len] += kick

        # Tight stadium rock snare on beats 2 & 4
        if i % 4 == 2:
            sn_len = min(int(0.14 * sr), n_samples - s0)
            if sn_len > 32:
                st = np.arange(sn_len, dtype=np.float32) / sr
                sn_n = _fft_filter(_pink_noise(sn_len, seed=4000 + i, tilt=0.5, sr=sr), sr, low_hz=900.0, high_hz=6800.0, slope=2.0)
                sn_body = np.sin(2 * math.pi * (210.0 * np.exp(-st * 24.0) + 120.0) * st) * np.exp(-st * 22.0) * 0.12
                sn = (sn_n * np.exp(-st * 19.0) * 0.16 + sn_body) * _smooth_env(sn_len, sr, 0.002, 0.02)
                bgm_l[s0 : s0 + sn_len] += sn * 0.95
                bgm_r[s0 : s0 + sn_len] += sn * 1.05

        # Crisp closed hi-hat eighth pulse
        hh_len = min(int(0.055 * sr), n_samples - s0)
        if hh_len > 24:
            ht = np.arange(hh_len, dtype=np.float32) / sr
            hh = _fft_filter(_pink_noise(hh_len, seed=5000 + i, tilt=0.2, sr=sr), sr, low_hz=5500.0, high_hz=11000.0, slope=2.0)
            hh *= np.exp(-ht * 45.0) * (0.045 if i % 2 == 1 else 0.028)
            bgm_l[s0 : s0 + hh_len] += hh * 0.65
            bgm_r[s0 : s0 + hh_len] += hh * 0.35

        # Punchy stadium synth-brass stabs on bar accents (steps 0, 3, 6)
        if i % 8 in (0, 3, 6):
            br_len = min(int(step_dur * 1.45 * sr), n_samples - s0)
            if br_len > 32:
                bt = np.arange(br_len, dtype=np.float32) / sr
                stab = np.zeros(br_len, dtype=np.float32)
                for f in brass_chords[bar_idx]:
                    # Rich brassy saw-like harmonic stack (1..4)
                    stab += (
                        np.sin(2 * math.pi * f * bt) * 1.0
                        + np.sin(4 * math.pi * f * bt) * 0.55
                        + np.sin(6 * math.pi * f * bt) * 0.28
                        + np.sin(8 * math.pi * f * bt) * 0.14
                    ) * 0.024 * hype
                stab = _fft_filter(stab, sr, low_hz=180.0, high_hz=4200.0, slope=2.0)
                stab *= np.exp(-bt * 4.2) * _smooth_env(br_len, sr, 0.012, 0.04)
                bgm_l[s0 : s0 + br_len] += stab * 1.08
                bgm_r[s0 : s0 + br_len] += stab * 0.92

        # Bright arcade brass/synth lead riff on hype segments
        if i % 2 == 0 and t_step < T_SHOT3_END:
            lf = lead_riff[i % len(lead_riff)]
            l_sig = (np.sin(2 * math.pi * lf * lt) + 0.35 * np.sin(4 * math.pi * lf * lt)) * np.exp(-lt * 6.0) * _smooth_env(s_len, sr, 0.005, 0.02) * 0.042 * hype
            pan = 0.35 if (i % 4 == 0) else 0.65
            bgm_l[s0 : s0 + s_len] += l_sig * pan
            bgm_r[s0 : s0 + s_len] += l_sig * (1.0 - pan)

    bgm_l, bgm_r = _stadium_reverb(bgm_l, bgm_r, sr, wet=0.18)
    bgm_l = _fft_filter(bgm_l, sr, low_hz=35.0, high_hz=9200.0, slope=1.8)
    bgm_r = _fft_filter(bgm_r, sr, low_hz=35.0, high_hz=9200.0, slope=1.8)

    # =========================================================================
    # 2. EXPLOSIVE BASEBALL & DESTRUCTION SFX LAYER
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
        if et == "pitch_whoosh":
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            air = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 11, tilt=0.8, sr=sr), sr, low_hz=450.0, high_hz=2600.0, slope=2.0)
            env = np.sin(math.pi * lt / dur) ** 1.3
            add_sfx(t_ev, (air * env * 0.32).astype(np.float32))

        elif et == "flame_pitch":
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            jet = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 21, tilt=1.1, sr=sr), sr, low_hz=180.0, high_hz=2400.0, slope=2.0)
            roar_f = 155.0 - 75.0 * (lt / dur)
            roar = np.tanh(np.sin(2 * math.pi * np.cumsum(roar_f) / sr) * 2.5) * 0.16
            env = np.sin(math.pi * lt / dur) ** 1.1
            add_sfx(t_ev, ((jet * 0.42 + roar) * env).astype(np.float32))

        elif et in ("god_crack", "foul_crack"):
            # Iconic resonant "カキィィィン!!" pro bat crack + sub-bass shock punch!
            gain = float(param)
            is_god = et == "god_crack"
            ln = int((0.78 if is_god else 0.32) * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            f_sub = 240.0 * np.exp(-lt * 26.0) + 50.0
            sub = np.sin(2 * math.pi * np.cumsum(f_sub) / sr) * np.exp(-lt * 16.0) * 0.56
            snap = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 31, tilt=0.3, sr=sr), sr, low_hz=1600.0, high_hz=7200.0, slope=2.0)
            snap *= np.exp(-lt * 46.0) * 0.65
            ring = (
                np.sin(2 * math.pi * 1240.0 * lt) * np.exp(-lt * (5.2 if is_god else 14.0)) * 0.32
                + np.sin(2 * math.pi * 2520.0 * lt) * np.exp(-lt * (7.8 if is_god else 22.0)) * 0.22
                + np.sin(2 * math.pi * 3840.0 * lt) * np.exp(-lt * (11.0 if is_god else 30.0)) * 0.12
            )
            sig = (sub + snap + ring) * _smooth_env(ln, sr, 0.001, 0.03) * gain
            add_sfx(t_ev, sig.astype(np.float32))

        elif et == "crowd_roar":
            dur = float(param)
            ln = int(dur * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            n_l = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 41, tilt=1.15, sr=sr), sr, low_hz=320.0, high_hz=3200.0, slope=1.8)
            n_r = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 42, tilt=1.15, sr=sr), sr, low_hz=320.0, high_hz=3200.0, slope=1.8)
            env = _smooth_env(ln, sr, 0.12, 0.45) * (0.65 + 0.35 * np.exp(-lt * 0.8))
            add_sfx(t_ev, (n_l * env * 0.30).astype(np.float32), (n_r * env * 0.30).astype(np.float32))

        elif et == "scoreboard_boom":
            # Deep stadium boom + electric LED glass explosion + firework pops!
            gain = float(param)
            ln = int(0.95 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            f_b = 145.0 * np.exp(-lt * 10.0) + 34.0
            boom = np.sin(2 * math.pi * np.cumsum(f_b) / sr) * np.exp(-lt * 5.5) * 0.62
            blast = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 51, tilt=0.9, sr=sr), sr, low_hz=120.0, high_hz=3400.0, slope=1.8)
            blast *= np.exp(-lt * 6.5) * 0.52
            glass = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 52, tilt=0.1, sr=sr), sr, low_hz=3200.0, high_hz=9500.0, slope=2.0)
            glass *= np.exp(-lt * 12.0) * 0.38
            sig = (boom + blast + glass) * _smooth_env(ln, sr, 0.002, 0.05) * gain
            add_sfx(t_ev, sig.astype(np.float32))
            # Firework pops
            for k in range(3):
                p_ln = int(0.18 * sr)
                pt = np.arange(p_ln, dtype=np.float32) / sr
                fw = _fft_filter(_pink_noise(p_ln, seed=6100 + k, tilt=0.4, sr=sr), sr, low_hz=1400.0, high_hz=6800.0, slope=2.0)
                fw *= np.exp(-pt * 18.0) * 0.28
                pan = 0.25 if k % 2 == 0 else 0.75
                add_sfx(t_ev + 0.16 + k * 0.15, (fw * pan * 1.4).astype(np.float32), (fw * (1.0 - pan) * 1.4).astype(np.float32))

        elif et == "car_shatter":
            # Off-screen parking lot luxury car glass smash + comedic double car alarm chirp!
            gain = float(param)
            ln = int(0.65 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sh = _fft_filter(_pink_noise(ln, seed=7100, tilt=0.05, sr=sr), sr, low_hz=2800.0, high_hz=10500.0, slope=2.0)
            sh *= np.exp(-lt * 10.5) * 0.56
            # Car alarm chirps
            alarm = np.zeros(ln, dtype=np.float32)
            for k in range(2):
                i0 = int((0.20 + k * 0.19) * sr)
                al = min(int(0.13 * sr), ln - i0)
                if al > 16:
                    at = np.arange(al, dtype=np.float32) / sr
                    f_a = 760.0 + 340.0 * (at / 0.13)
                    alarm[i0 : i0 + al] += np.tanh(np.sin(2 * math.pi * np.cumsum(f_a) / sr) * 2.2) * _smooth_env(al, sr, 0.005, 0.015) * 0.16
            add_sfx(t_ev, ((sh + alarm) * gain).astype(np.float32))

        elif et == "danger_alarm":
            dur = float(param)
            for k in range(3):
                ln = int(0.11 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                be = np.tanh(np.sin(2 * math.pi * 1040.0 * lt) * 2.0) * _smooth_env(ln, sr, 0.004, 0.015) * 0.16
                add_sfx(t_ev + k * 0.18, be.astype(np.float32))

        elif et == "lens_crack":
            # Heavy "ゴツンッ!!" camera glass impact + sharp spiderweb fracture!
            gain = float(param)
            ln = int(0.55 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            f_th = 190.0 * np.exp(-lt * 18.0) + 36.0
            thud = np.sin(2 * math.pi * np.cumsum(f_th) / sr) * np.exp(-lt * 9.5) * 0.72
            crack = _fft_filter(_pink_noise(ln, seed=8100, tilt=0.05, sr=sr), sr, low_hz=2600.0, high_hz=10000.0, slope=2.0)
            crack *= np.exp(-lt * 15.0) * 0.58
            add_sfx(t_ev, ((thud + crack) * _smooth_env(ln, sr, 0.001, 0.04) * gain).astype(np.float32))

    sfx_l, sfx_r = _stadium_reverb(sfx_l, sfx_r, sr, wet=0.22)

    # =========================================================================
    # 3. ENERGETIC JAPANESE VO + SIDECHAIN DUCKING + -14 LUFS LOUDNORM MASTER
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
                    arr = (arr / pk) * 0.88
                s0 = max(int(cue_t * sr), prev_end + int(0.03 * sr))
                ln = min(len(arr), n_samples - s0)
                if ln > 0:
                    voice[s0 : s0 + ln] += arr[:ln] * _smooth_env(ln, sr, 0.006, 0.015)
                    prev_end = s0 + ln

    active = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.075 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_act = np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)
    duck = 1.0 - 0.65 * smooth_act

    mix_l = bgm_l * duck * 0.88 + sfx_l * 0.94 + voice * 1.08
    mix_r = bgm_r * duck * 0.88 + sfx_r * 0.94 + voice * 1.08
    raw_l = np.tanh(mix_l * 0.92) * 0.92
    raw_r = np.tanh(mix_r * 0.92) * 0.92

    pcm_l = np.clip(raw_l * 32767.0, -32767, 32767).astype(np.int16)
    pcm_r = np.clip(raw_r * 32767.0, -32767, 32767).astype(np.int16)
    stereo = np.column_stack([pcm_l, pcm_r])

    raw_wav = wav_path.with_name(wav_path.stem + "_raw.wav")
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())

    # Broadcast -14 LUFS loudness mastering with true-peak ceiling (-1.5 dBTP)
    master_af = "aresample=48000,highpass=f=32,loudnorm=I=-14:TP=-1.5:LRA=11"
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(raw_wav), "-af", master_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)


# =============================================================================
# Sports Broadcast Kinetic Typography, Impact Shake & Chromatic Blast Overlay
# =============================================================================

def draw_overlay(frame_img: Image.Image, t: float, total_dur: float, segments: list, font_path: str, fonts: dict) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    impact_pulse = 0.0
    blast_pulse = 0.0
    for pt in IMPACT_PEAKS:
        dt = t - pt
        if 0.0 <= dt < 0.28:
            impact_pulse = max(impact_pulse, math.exp(-dt * 12.0))
    for bt in BLAST_PEAKS:
        dt = t - bt
        if 0.0 <= dt < 0.30:
            blast_pulse = max(blast_pulse, math.exp(-dt * 10.5))

    # Impact zoom punch + damped spatial camera shake
    if impact_pulse > 0.05:
        zoom = 1.0 + 0.05 * impact_pulse
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(20 * impact_pulse * math.sin(t * 98.0))
        dy = int(20 * impact_pulse * math.cos(t * 82.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    # RGB chromatic burst on explosions & lens crack!
    if blast_pulse > 0.15:
        sh = int(14 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.065:
            flash = max(flash, (1.0 - dt_c / 0.065) ** 2.0 * 0.75)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.85)

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Sleek top night-navy scrim so giant hook title pops cleanly
    for gy in range(0, 210, 14):
        alpha = int(165 * (1.0 - gy / 210.0) ** 1.45)
        draw.rectangle((0, gy, W, gy + 14), fill=(6, 12, 28, alpha))

    def draw_rich_line_autofit(cx: int, y: int, tokens: list, base_font_key: str, base_size: int, outer: int = 14, inner: int = 5):
        max_w = W - 64
        font = fonts[base_font_key]
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        total_w = sum(widths)
        if total_w > max_w and total_w > 0:
            scaled_sz = max(26, int(base_size * (max_w / total_w)))
            font = ImageFont.truetype(font_path, scaled_sz)
            widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
            total_w = sum(widths)

        cur_x = cx - total_w / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 4, y + 6), tx, font=font, fill=(0, 0, 0, 235), stroke_width=outer + 2, stroke_fill=(0, 0, 0, 220))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(7, 13, 30, 255), stroke_width=outer, stroke_fill=(7, 13, 30, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(7, 13, 30, 255))
                px += w

    # Compact DAY 21 corner badge (obeying SHORTS_RULES.md Section 4)
    day_txt = "DAY 21"
    d_tw = draw.textlength(day_txt, font=fonts["mini"])
    draw.polygon([(28, 18), (int(28 + d_tw + 44), 18), (int(28 + d_tw + 32), 62), (16, 62)], fill=(225, 29, 72, 248), outline=(253, 224, 71, 255))
    draw.text((44, 25), day_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    # Active caption lookup
    hook_top, sub_lines, seg_start = [], [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, hook_top, sub_lines = seg
            break

    age = max(0.0, t - seg_start)
    spring_y = int(24 * math.exp(-age * 16.0) * math.cos(age * 24.0))

    if hook_top:
        draw_rich_line_autofit(W // 2, 82 + spring_y // 2, hook_top, "hook", 54, outer=15, inner=6)

    if sub_lines:
        base_y = 1480 if len(sub_lines) == 2 else 1530
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 76 + spring_y, line_tokens, "sub", 46, outer=13, inner=5)

    # Subtle compact bottom pill ONLY in the last 1.0s (NO 8-second CTA ending!)
    if t >= total_dur - 1.0:
        badge_txt = "▶ 説明欄から無料で遊べる"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        pad_x = 30
        bx0 = int((W - tw) / 2 - pad_x)
        bx1 = int((W + tw) / 2 + pad_x)
        draw.rounded_rectangle((bx0, 1836, bx1, 1892), radius=24, fill=(8, 16, 38, 238), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - tw) / 2, 1850), badge_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    # Slim electric cyan/gold progress bar at very bottom
    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(8, 15, 34, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(34, 211, 238, 255))

    # Alpha-composite white impact/cut flash onto scene BEFORE overlay so DAY 21 & captions never flicker out!
    if flash > 0.02:
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(145 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


# =============================================================================
# Shot 1: Blender 4.5 RTX 3D Cinematic Hook Integration (0- or 1-indexed auto)
# =============================================================================

def locate_hook_frame(hook_frames_dir: Path, idx0: int) -> Path | None:
    p1 = hook_frames_dir / f"frame_{idx0 + 1:04d}.jpg"
    if p1.exists():
        return p1
    p0 = hook_frames_dir / f"frame_{idx0:04d}.jpg"
    if p0.exists():
        return p0
    return None


def ensure_blender_hook(blender_bin: str | None, hook_frames_dir: Path, n_frames: int, samples: int, force_rerender: bool) -> bool:
    # Reuse already-rendered frames from @blender-artist automatically if complete!
    if not force_rerender and locate_hook_frame(hook_frames_dir, 0) and locate_hook_frame(hook_frames_dir, n_frames - 1):
        print(f"[Blender Hook] Using {n_frames} rendered Blender 4.5 frames from {hook_frames_dir}")
        return True

    if not blender_bin:
        return False

    script_path = DAY21_SHORTS_DIR / "blender_hook_render.py"
    if not script_path.exists():
        print(f"[WARN] Missing {script_path}, falling back to Chrome hook.")
        return False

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
    ok = (res.returncode == 0) and (locate_hook_frame(hook_frames_dir, n_frames - 1) is not None)
    if not ok:
        print(f"[WARN] Blender hook render failed (rc={res.returncode}), falling back to Chrome.\n{res.stdout[-600:]}")
        return False
    print(f"[Blender Hook] Rendered {n_frames} frames in {time.time() - t0:.1f}s!")
    return True


def composite_blender_hook_frames(hook_frames_dir: Path, out_frames_dir: Path, n_frames: int, font_path: str, segments: list):
    fonts = {
        "hook": ImageFont.truetype(font_path, 54),
        "sub": ImageFont.truetype(font_path, 46),
        "mini": ImageFont.truetype(font_path, 28),
    }
    dt_sec = 1.0 / FPS
    for f_idx in range(n_frames):
        t = f_idx * dt_sec
        src = locate_hook_frame(hook_frames_dir, f_idx)
        if src is None:
            raise FileNotFoundError(f"Missing hook frame index {f_idx} in {hook_frames_dir}")
        raw_img = Image.open(src).convert("RGB")
        frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts)
        frame.save(out_frames_dir / f"frame_{f_idx:04d}.jpg", quality=93)
    print(f"[Blender Hook] Composited {n_frames} frames with kinetic typography & FX!")


# =============================================================================
# Chrome 60fps Deterministic Gameplay Capture Workers
# =============================================================================

def render_chrome_worker(
    worker_id: int,
    scenario: str,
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
        "hook": ImageFont.truetype(font_path, 54),
        "sub": ImageFont.truetype(font_path, 46),
        "mini": ImageFont.truetype(font_path, 28),
    }

    use_hw_gpu = (
        platform.system() == "Windows"
        and os.environ.get("USE_SWIFTSHADER") != "1"
        and not os.environ.get("CI")
        and not os.environ.get("GITHUB_ACTIONS")
    )

    time.sleep(worker_id * (0.35 if use_hw_gpu else 1.4))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d21_w{worker_id}_")

    chrome_flags = [
        browser, "--headless=new", "--no-sandbox",
        "--disable-dev-shm-usage", "--disable-extensions", "--disable-background-networking",
        "--mute-audio", "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={dbg_port}",
        "--window-size=540,960",
    ]
    if use_hw_gpu:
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
        dpr = 2.0 if use_hw_gpu else 1.0
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": dpr, "mobile": True})
        cdp.call("Page.enable")
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day21-homerun-derby-3d/index.html?demo=1"})

        ready = False
        for _ in range(400):
            ready = cdp.eval_js("Boolean(window.__HR_DEMO__ && window.__HR_DEMO__.isReady().ready)")
            if ready:
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {worker_id}: window.__HR_DEMO__.isReady().ready did not become true")

        cdp.eval_js(f"window.__HR_DEMO__.startScenario({json.dumps(scenario)});")

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            cdp.eval_js(f"window.__HR_DEMO__.step({dt_sec:.6f});")
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=93)

        cdp.close()
        print(f"[Chrome Worker {worker_id} ({scenario})] Finished frames {f_start}..{f_end - 1}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


def write_youtube_metadata(out_path: Path):
    src = DAY21_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    O = (251, 146, 60)
    R = (251, 113, 133)

    return [
        # Shot 1 (0.00 - 2.50s): Blender 4.5 Cinematic Hook
        (0.00, 1.75, [("スマホをガチ振り!! ", Y), ("電光掲示板ぶっ壊してみたｗ", W)], [
            [("195km/h 炎の魔球を ", O), ("芯でフルスイング!!", Y)],
        ]),
        (1.75, T_SHOT1_END, [("スマホをガチ振り!! ", Y), ("電光掲示板ぶっ壊してみたｗ", W)], [
            [("★ 電光掲示板 ", R), ("ド真ん中から大爆破!!", Y)],
        ]),
        # Shot 2 (2.50 - 6.20s): 165km/h Straight -> Real 4.8G Whip -> 184.2m Scoreboard Blast
        (T_SHOT1_END, 5.05, [("実機ブン振りで ", C), ("184.2m 場外弾!!", Y)], [
            [("スマホ4.8G実測 → ", C), ("確信バットフリップ!!", Y)],
        ]),
        (5.05, T_SHOT2_END, [("実機ブン振りで ", C), ("184.2m 場外弾!!", Y)], [
            [("TARGET 122M ", W), ("直撃ブチ抜き爆破!!", Y)],
        ]),
        # Shot 3 (6.20 - 10.60s): FEVER x3 Flame Bat vs 195km/h Inferno -> Billboard Blast
        (T_SHOT2_END, 8.85, [("195km/h 炎の魔球も", O), ("看板ごと粉砕!!", Y)], [
            [("FEVER覚醒!! ", O), ("炎バットで214.8m宇宙弾!!", Y)],
        ]),
        (8.85, T_SHOT3_END, [("195km/h 炎の魔球も", O), ("看板ごと粉砕!!", Y)], [
            [("巨大スポンサー看板 ", W), ("木っ端微塵!!", R)],
        ]),
        # Shot 4 (10.60 - 14.40s): Foul Car ¥480,000 -> Crimson Beanball Camera Lens Crack!
        (T_SHOT3_END, 12.42, [("ファウルで弁償48万", R), ("→顔面直撃ｗ", Y)], [
            [("駐車場の高級車ガラス粉砕 ", W), ("弁償¥480,000!!", R)],
        ]),
        (12.42, TOTAL_DUR + 0.1, [("ファウルで弁償48万", R), ("→顔面直撃ｗ", Y)], [
            [("危険球を振ったら ", W), ("レンズ粉砕したｗｗ", R)],
        ]),
    ]


def main():
    parser = argparse.ArgumentParser(description="Generate Day 21 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--no-blender", action="store_true", help="Force Chrome fallback for Shot 1")
    parser.add_argument("--rerender-hook", action="store_true", help="Force fresh Blender hook render even if cached")
    parser.add_argument("--blender-samples", type=int, default=16, help="EEVEE samples if invoking Blender hook")
    parser.add_argument("--keep-frames", action="store_true", help="Keep rendered frames directory")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    blender_bin = None if args.no_blender else find_blender()
    segments = build_segments()

    print(f"[Day 21 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 21 Shorts] Browser: {browser}")
    print(f"[Day 21 Shorts] Font   : {font_path}")
    print(f"[Day 21 Shorts] Blender: {blender_bin or 'None (Chrome fallback)'}")

    frames_dir = RENDER_CACHE_DIR / "final_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    f_s1_end = int(round(T_SHOT1_END * FPS))   # 150
    f_s2_end = int(round(T_SHOT2_END * FPS))   # 372
    f_s3_end = int(round(T_SHOT3_END * FPS))   # 636

    hook_cache = RENDER_CACHE_DIR / "hook_frames"
    use_blender_hook = False
    if not args.no_blender:
        use_blender_hook = ensure_blender_hook(
            blender_bin=blender_bin,
            hook_frames_dir=hook_cache,
            n_frames=f_s1_end,
            samples=args.blender_samples,
            force_rerender=args.rerender_hook,
        )
        if use_blender_hook:
            composite_blender_hook_frames(hook_cache, frames_dir, f_s1_end, font_path, segments)

    srv, port = start_static_server(ROOT)
    try:
        chunks = []
        if not use_blender_hook:
            chunks.append((0, "ci_hook_fallback", 0, f_s1_end))
        chunks.extend([
            (1, "god_barrel_straight", f_s1_end, f_s2_end),
            (2, "flame_meteor_fever", f_s2_end, f_s3_end),
            (3, "foul_car_then_beanball", f_s3_end, TOTAL_FRAMES),
        ])

        is_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
        max_w = 2 if (is_ci or platform.system() != "Windows" or os.environ.get("USE_SWIFTSHADER") == "1") else 3
        workers = max(1, min(len(chunks), max_w))
        print(f"[Day 21 Shorts] Rendering Chrome 60fps gameplay shots ({len(chunks)} chunks across {workers} workers)...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 21 Shorts] Synthesizing VO + Stadium BGM + Baseball/Explosion SFX (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day21_short.mp4"
        print(f"[Day 21 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
        subprocess.run(
            [
                ffmpeg_bin, "-y",
                "-framerate", str(FPS),
                "-i", str(frames_dir / "frame_%04d.jpg"),
                "-i", str(wav_path),
                "-vf", "format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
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
        print(f"[Day 21 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
