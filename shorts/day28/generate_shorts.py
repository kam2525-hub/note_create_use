#!/usr/bin/env python3
"""
Day 28 YouTube Shorts (1080x1920 native, 60fps, 14.4s) — 限界餅つき (HYPER MOCHI RUSH 3D)
Features:
  - Google Flow Music ("Hyper Rush") energy/beat-analyzed peak drop (150 BPM, 134.25s..148.65s)
  - Automatic sidechain-style BGM ducking during Japanese edge-tts narration + -14 LUFS mastering
  - Native 1080x1920 (540x960 @ DPR 2.0) lossless capture + beat-synced impact/crash FX
  - Clean simple Japanese game title ("限界餅つき") following SHORTS_RULES.md Sec 4 & Sec 6
"""

from __future__ import annotations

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
import re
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

try:
    import numpy as np
except ImportError:
    np = None

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY28_SHORTS_DIR = ROOT / "shorts" / "day28"
OUT_DIR = DAY28_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY28_SHORTS_DIR / "render_cache"
BGM_CLIP_PATH = DAY28_SHORTS_DIR / "bgm_hyper_rush.m4a"
DEFAULT_FLOW_URL = "https://www.flowmusic.app/song/02b15172-9171-4f9a-beee-7a8769c97bca"
OUT_DIR.mkdir(parents=True, exist_ok=True)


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
    raise RuntimeError("FFmpeg binary not found.")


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
        ):
            if cand and os.path.exists(cand):
                return cand
    for fixed in ("/usr/bin/google-chrome", "/opt/google/chrome/chrome", "/opt/ms-playwright/chromium-1255/chrome-linux64/chrome"):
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
    ]
    for cand in candidates:
        if os.path.exists(cand):
            return cand
    if shutil.which("fc-match"):
        out = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans CJK JP:bold"], text=True).strip()
        if out and os.path.exists(out):
            return out
    raise RuntimeError("No Japanese bold font found")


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
# Google Flow Music Highlight Extractor (SHORTS_RULES Sec 6)
# =============================================================================

def fetch_flow_music_audio(flow_url: str, dest_path: Path) -> Path:
    req = urllib.request.Request(flow_url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")
    m = re.search(r'<meta[^>]+property=["\']og:audio["\'][^>]+content=["\']([^"\']+)["\']', html)
    if not m:
        m = re.search(r'https://media\.flowmusic\.app/clips/[a-zA-Z0-9\-]+\.m4a', html)
    if not m:
        raise RuntimeError(f"Could not find og:audio in Flow Music page: {flow_url}")
    audio_url = m.group(1) if m.lastindex else m.group(0)
    data = urllib.request.urlopen(urllib.request.Request(audio_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
    dest_path.write_bytes(data)
    return dest_path


def analyze_peak_highlight(audio_path: Path, target_dur: float, ffmpeg_bin: str, sr: int = 44100) -> float:
    """Analyze RMS + Sub-bass + Spectral Onset Flux + Drop Impact to locate peak drop start timestamp."""
    with tempfile.TemporaryDirectory() as tmpd:
        pcm_path = Path(tmpd) / "full.pcm"
        subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(audio_path), "-ar", str(sr), "-ac", "2", "-f", "s16le", str(pcm_path)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        raw = np.fromfile(str(pcm_path), dtype=np.int16).astype(np.float32) / 32768.0
    mono = raw.reshape(-1, 2).mean(axis=1)
    if len(mono) / sr <= target_dur + 1.0:
        return 0.0

    hop = int(0.1 * sr)
    win = int(0.2 * sr)
    n_f = (len(mono) - win) // hop
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    bass_mask = (freqs >= 35) & (freqs <= 160)
    bright_mask = (freqs >= 1800) & (freqs <= 9000)

    rms = np.zeros(n_f, dtype=np.float32)
    bass = np.zeros(n_f, dtype=np.float32)
    onset = np.zeros(n_f, dtype=np.float32)
    bright = np.zeros(n_f, dtype=np.float32)
    prev_spec = None
    hann = np.hanning(win).astype(np.float32)

    for i in range(n_f):
        seg = mono[i * hop : i * hop + win]
        rms[i] = float(np.sqrt(np.mean(seg ** 2)))
        sp = np.abs(np.fft.rfft(seg * hann))
        bass[i] = float(np.sqrt(np.mean(sp[bass_mask] ** 2)))
        bright[i] = float(np.sqrt(np.mean(sp[bright_mask] ** 2)))
        if prev_spec is not None:
            onset[i] = float(np.sum(np.maximum(0.0, sp - prev_spec)))
        prev_spec = sp

    def _norm(x):
        return (x - np.min(x)) / max(float(np.max(x) - np.min(x)), 1e-9)

    rms_n, bass_n, onset_n, bright_n = _norm(rms), _norm(bass), _norm(onset), _norm(bright)
    w_len = int(round(target_dur * 10))
    best_score = -1.0
    best_t = 0.0
    for i in range(0, max(1, n_f - w_len)):
        if rms_n[i + w_len - 15 : i + w_len].mean() < 0.22:
            continue
        pre = rms_n[max(0, i - 10) : max(1, i)].mean()
        drop_bonus = max(0.0, rms_n[i : i + 5].mean() - pre) * 0.45 + onset_n[i : i + 3].mean() * 0.20
        score = (
            0.34 * rms_n[i : i + w_len].mean()
            + 0.28 * bass_n[i : i + w_len].mean()
            + 0.22 * onset_n[i : i + w_len].mean()
            + 0.16 * bright_n[i : i + w_len].mean()
            + 0.25 * drop_bonus
        )
        if score > best_score:
            best_score = float(score)
            best_t = i * 0.1

    # Snap precisely to local kick transient within +-0.18s
    scan_s = max(0.0, best_t - 0.15)
    scan_e = min(len(mono) / sr - target_dur, best_t + 0.18)
    step = int(0.005 * sr)
    w_t = int(0.025 * sr)
    best_snap = best_t
    best_jump = -1.0
    t_cur = scan_s
    while t_cur <= scan_e:
        s0 = int(t_cur * sr)
        prev_e = float(np.sqrt(np.mean(mono[max(0, s0 - w_t) : max(1, s0)] ** 2)))
        cur_e = float(np.sqrt(np.mean(mono[s0 : s0 + w_t] ** 2)))
        jump = cur_e - prev_e * 0.7
        if jump > best_jump:
            best_jump = jump
            best_snap = t_cur
        t_cur += 0.005
    return round(best_snap, 3)


def load_bgm_stereo(total_dur: float, sr: int, ffmpeg_bin: str, flow_url: str | None = None, start_sec: float | None = None) -> tuple[np.ndarray, np.ndarray]:
    if BGM_CLIP_PATH.exists() and not flow_url and start_sec is None:
        src_path = BGM_CLIP_PATH
        ss = 0.0
    else:
        url = flow_url or DEFAULT_FLOW_URL
        raw_dl = RENDER_CACHE_DIR / "flow_full.m4a"
        raw_dl.parent.mkdir(parents=True, exist_ok=True)
        if not raw_dl.exists():
            print(f"[Day 28 Shorts] Downloading Flow Music from {url}...", flush=True)
            fetch_flow_music_audio(url, raw_dl)
        src_path = raw_dl
        if start_sec is not None:
            ss = float(start_sec)
        else:
            ss = analyze_peak_highlight(src_path, total_dur, ffmpeg_bin=ffmpeg_bin, sr=sr)
            print(f"[Day 28 Shorts] Auto-selected peak drop highlight: {ss:.3f}s .. {ss + total_dur:.3f}s", flush=True)

    with tempfile.TemporaryDirectory() as tmpd:
        pcm = Path(tmpd) / "bgm.pcm"
        subprocess.run(
            [
                ffmpeg_bin, "-y",
                "-ss", f"{ss:.3f}",
                "-i", str(src_path),
                "-t", f"{total_dur:.3f}",
                "-af", f"aresample={sr},highpass=f=36",
                "-ar", str(sr), "-ac", "2", "-f", "s16le", str(pcm),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        arr = np.fromfile(str(pcm), dtype=np.int16).astype(np.float32) / 32768.0
    stereo = arr.reshape(-1, 2)
    n_samples = int(total_dur * sr)
    l = np.zeros(n_samples, dtype=np.float32)
    r = np.zeros(n_samples, dtype=np.float32)
    ln = min(len(stereo), n_samples)
    l[:ln] = stereo[:ln, 0]
    r[:ln] = stereo[:ln, 1]
    env = _smooth_env(n_samples, sr, attack_s=0.05, release_s=0.28)
    return l * env, r * env


# =============================================================================
# Timeline (14.40s @ 60fps = 864 frames, exact 9 bars at 150 BPM = 0.400s/beat)
# =============================================================================

FPS = 60
TOTAL_DUR = 14.40
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 864

T_SHOT1_END = 2.40   # 0.00 - 2.40s (144f, 6 beats): Mortar Smash + Sticky Lens Goo Hook!
T_SHOT2_END = 6.40   # 2.40 - 6.40s (240f, 10 beats): Sakura Stage Combo + Double Feint + FEVER!
T_SHOT3_END = 10.40  # 6.40 - 10.40s (240f, 10 beats): Golden Shogun Mochi Bomb Explosion!
T_SHOT4_END = 14.40  # 10.40 - 14.40s (240f, 10 beats): Space Festival HYPER FEVER Finale!

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]

# Beat & Crash peaks synced directly to Hyper Rush 150 BPM!
BEAT_PULSES = [0.00, 0.80, 1.60, 2.40, 3.20, 4.00, 4.80, 5.60, 6.40, 7.20, 8.00, 8.80, 9.60, 10.40, 11.20, 12.00, 12.80, 13.60]
IMPACT_PEAKS = [0.80, 3.20, 4.00, 4.80, 5.60, 6.80, 7.40, 8.00, 11.20, 12.00, 12.80, 13.60]
BLAST_PEAKS = [0.80, 8.00]

NARRATION_CUES = [
    (0.06, "手が引いてないのに叩いて臼粉砕したｗ", "+20%", "+3Hz"),
    (2.50, "フェイントのダブル返しを見切って超連打フィーバー！", "+20%", "+3Hz"),
    (6.50, "黄金餅でモタついたら九谷焼の大壺ごと大爆発ｗ", "+20%", "+3Hz"),
    (10.50, "最後はBPM230のハイパーラッシュで0.00秒神決着！", "+20%", "+3Hz"),
]

# Frame-accurate multi-layer SFX aligned to choreography & Hyper Rush beats
SFX_CUES = [
    # Shot 1: Hand pat -> 0.80s Mortar Smash + Lens Goo!
    (0.18, "pat", 1.05),
    (0.80, "mortar_smash", 1.38),
    # Shot 2: Sakura rapid combo + Double-pat feint + 5.60s FEVER!
    (2.75, "pat", 0.95),
    (3.20, "pound_god", 1.15),
    (3.55, "pat", 1.00),
    (4.00, "pound_god", 1.18),
    (4.32, "pat", 1.02),
    (4.52, "pat", 1.08),
    (4.80, "pound_god", 1.20),
    (5.20, "pat", 1.02),
    (5.60, "fever_god", 1.32),
    # Shot 3: Gold Mochi beats -> hesitation -> 8.00s MOCHI BOMB!
    (6.55, "pat", 1.00),
    (6.80, "pound_god", 1.15),
    (7.15, "pat", 1.00),
    (7.40, "pound_god", 1.15),
    (8.00, "mochi_bomb", 1.42),
    # Shot 4: Cosmic Space Festival HYPER RUSH finale!
    (10.75, "pat", 1.05),
    (11.20, "pound_god", 1.24),
    (11.60, "pat", 1.05),
    (12.00, "pound_god", 1.26),
    (12.40, "pat", 1.05),
    (12.80, "pound_god", 1.28),
    (13.20, "pat", 1.08),
    (13.60, "fever_god", 1.38),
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


def _smooth_env(n: int, sr: int, attack_s: float = 0.005, release_s: float = 0.020) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a_n = min(n // 2, max(1, int(attack_s * sr)))
    r_n = min(n // 2, max(1, int(release_s * sr)))
    env[:a_n] = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32)))
    env[-r_n:] *= 0.5 * (1.0 + np.cos(math.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32)))
    return env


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
                "highpass=f=110,lowpass=f=8500:p=2,"
                "equalizer=f=240:t=q:w=1.2:g=1.4,"
                "equalizer=f=3100:t=q:w=1.4:g=2.8,"
                "acompressor=threshold=-16dB:ratio=3.0:attack=5:release=75:makeup=2.0"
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


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str, flow_url: str | None = None, bgm_start: float | None = None):
    if np is None:
        raise RuntimeError("numpy is required for audio synthesis.")
    sr = 44100
    n_samples = int(total_dur * sr)

    # 1. Google Flow Music ("Hyper Rush") highlight clip
    bgm_l, bgm_r = load_bgm_stereo(total_dur, sr, ffmpeg_bin=ffmpeg_bin, flow_url=flow_url, start_sec=bgm_start)

    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    def add_sfx(t_ev: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig_l), n_samples - idx)
            sfx_l[idx : idx + ln] += sig_l[:ln]
            sfx_r[idx : idx + ln] += sig_r[:ln]

    for t_ev, et, param in SFX_CUES:
        p = float(param)
        if et == "pat":
            ln = int(0.14 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            slap = np.sin(2 * math.pi * np.cumsum(380.0 * np.exp(-lt * 22.0) + 140.0) / sr) * np.exp(-lt * 26.0) * 0.45
            flour = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 7, tilt=0.4, sr=sr), sr, 1400.0, 5200.0) * np.exp(-lt * 24.0) * 0.34
            add_sfx(t_ev, ((slap + flour) * _smooth_env(ln, sr, 0.002, 0.02) * p).astype(np.float32))
        elif et in ("pound_god", "fever_god"):
            ln = int(0.46 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            # Deep wooden Usu mortar thud + elastic mochi crack + crisp bell
            thud = np.sin(2 * math.pi * np.cumsum(175.0 * np.exp(-lt * 16.0) + 46.0) / sr) * np.exp(-lt * 9.5) * 0.72
            crack = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 19, tilt=0.25, sr=sr), sr, 1200.0, 7400.0) * np.exp(-lt * 18.0) * 0.46
            bell = (np.sin(2 * math.pi * 1174.66 * lt) + 0.45 * np.sin(2 * math.pi * 1760.0 * lt)) * np.exp(-lt * 12.0) * 0.24
            add_sfx(t_ev, ((thud + crack + bell) * _smooth_env(ln, sr, 0.002, 0.04) * p).astype(np.float32))
            if et == "fever_god":
                notes = [587.33, 739.99, 880.00, 1174.66]
                for ni, nf in enumerate(notes):
                    cn = int(0.36 * sr)
                    ct = np.arange(cn, dtype=np.float32) / sr
                    sig = np.sin(2 * math.pi * nf * ct) * np.exp(-ct * 7.5) * 0.18 * p
                    add_sfx(t_ev + 0.03 + ni * 0.04, (sig * _smooth_env(cn, sr, 0.003, 0.04)).astype(np.float32))
        elif et == "mortar_smash":
            ln = int(0.92 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sub = np.sin(2 * math.pi * np.cumsum(210.0 * np.exp(-lt * 16.0) + 38.0) / sr) * np.exp(-lt * 6.8) * 0.85
            wood_break = _fft_filter(_pink_noise(ln, seed=801, tilt=0.18, sr=sr), sr, 900.0, 9500.0) * np.exp(-lt * 7.5) * 0.65
            splat = _fft_filter(_pink_noise(ln, seed=802, tilt=1.1, sr=sr), sr, 240.0, 2200.0) * np.exp(-lt * 8.5) * 0.50
            add_sfx(t_ev, ((sub + wood_break + splat) * _smooth_env(ln, sr, 0.002, 0.07) * p).astype(np.float32))
        elif et == "mochi_bomb":
            ln = int(1.05 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            boom = np.sin(2 * math.pi * np.cumsum(195.0 * np.exp(-lt * 11.0) + 34.0) / sr) * np.exp(-lt * 4.8) * 0.92
            porcelain = _fft_filter(_pink_noise(ln, seed=901, tilt=0.08, sr=sr), sr, 2600.0, 11000.0) * np.exp(-lt * 6.2) * 0.62
            add_sfx(t_ev, ((boom + porcelain) * _smooth_env(ln, sr, 0.002, 0.08) * p).astype(np.float32))

    # 2. Japanese VO (edge-tts)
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
                    voice[s0 : s0 + ln] += arr[:ln] * _smooth_env(ln, sr, 0.006, 0.015)
                    prev_end = s0 + ln

    # 3. Sidechain-style automatic BGM ducking during VO + Impact ducking
    vo_act = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.085 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_vo = np.clip(np.convolve(vo_act, kernel, mode="same") * 3.4, 0.0, 1.0)
    duck_bgm = 1.0 - 0.56 * smooth_vo  # ~ -7 dB smooth ducking during speech

    # Normalize BGM RMS relative to SFX/VO so Flow Music drives hard without drowning SFX or VO
    bgm_rms = float(np.sqrt(np.mean(0.5 * (bgm_l ** 2 + bgm_r ** 2)))) + 1e-6
    bgm_gain = 0.24 / bgm_rms

    mix_l = bgm_l * bgm_gain * duck_bgm + sfx_l * 0.88 + voice * 1.12
    mix_r = bgm_r * bgm_gain * duck_bgm + sfx_r * 0.88 + voice * 1.12

    raw_l = np.tanh(mix_l * 0.90) * 0.94
    raw_r = np.tanh(mix_r * 0.90) * 0.94
    stereo = np.column_stack([
        np.clip(raw_l * 32767.0, -32767, 32767).astype(np.int16),
        np.clip(raw_r * 32767.0, -32767, 32767).astype(np.int16),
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
# High-Craft 1080x1920 Compositing & Beat-Synced Overlay
# =============================================================================

def build_static_top_layer(font_path: str, title_font: ImageFont.FreeTypeFont) -> Image.Image:
    W, H = 1080, 1920
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for gy in range(0, 290, 2):
        alpha = int(172 * (1.0 - gy / 290.0) ** 1.3)
        draw.rectangle((0, gy, W, gy + 2), fill=(12, 8, 6, alpha))
    for gy in range(1480, H, 2):
        alpha = int(145 * ((gy - 1480) / (H - 1480)) ** 1.4)
        draw.rectangle((0, gy, W, gy + 2), fill=(12, 8, 6, alpha))

    tokens = [("限界", (255, 255, 255)), ("餅つき", (254, 224, 71))]
    widths = [draw.textlength(tx, font=title_font) for tx, _ in tokens]
    cur_x = W // 2 - sum(widths) / 2.0
    y = 114
    outer, inner = 22, 8
    for pass_i in range(3):
        px = cur_x
        for (tx, col), w in zip(tokens, widths):
            if pass_i == 0:
                draw.text((px + 5, y + 7), tx, font=title_font, fill=(0, 0, 0, 235), stroke_width=outer + 3, stroke_fill=(0, 0, 0, 220))
            elif pass_i == 1:
                draw.text((px, y), tx, font=title_font, fill=(18, 10, 6, 255), stroke_width=outer, stroke_fill=(18, 10, 6, 255))
            else:
                draw.text((px, y), tx, font=title_font, fill=(*col, 255), stroke_width=inner, stroke_fill=(18, 10, 6, 255))
            px += w
    return layer


def draw_overlay(frame_img: Image.Image, t: float, total_dur: float, segments: list, font_path: str, fonts: dict, top_layer: Image.Image) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BICUBIC)

    beat_pulse = 0.0
    for bt in BEAT_PULSES:
        dt = t - bt
        if 0.0 <= dt < 0.18:
            beat_pulse = max(beat_pulse, math.exp(-dt * 16.0))

    impact_pulse = 0.0
    for pt in IMPACT_PEAKS:
        dt = t - pt
        if 0.0 <= dt < 0.24:
            impact_pulse = max(impact_pulse, math.exp(-dt * 12.0))

    blast_pulse = 0.0
    for bt in BLAST_PEAKS:
        dt = t - bt
        if 0.0 <= dt < 0.30:
            blast_pulse = max(blast_pulse, math.exp(-dt * 10.0))

    zoom = 1.0 + 0.014 * beat_pulse + 0.044 * impact_pulse
    if zoom > 1.003:
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(18 * blast_pulse * math.sin(t * 102.0))
        dy = int(18 * blast_pulse * math.cos(t * 84.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    if blast_pulse > 0.14:
        sh = int(14 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.055:
            flash = max(flash, (1.0 - dt_c / 0.055) ** 2.0 * 0.58)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.78)

    img = Image.alpha_composite(frame_img.convert("RGBA"), top_layer)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    def draw_rich_line_autofit(cx: int, y: int, tokens: list, base_font_key: str, base_size: int, outer: int = 16, inner: int = 6):
        max_w = W - 76
        font = fonts[base_font_key]
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        total_w = sum(widths)
        if total_w > max_w and total_w > 0:
            scaled_sz = max(32, int(base_size * (max_w / total_w)))
            font = ImageFont.truetype(font_path, scaled_sz)
            widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
            total_w = sum(widths)

        cur_x = cx - total_w / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 5, y + 7), tx, font=font, fill=(0, 0, 0, 235), stroke_width=outer + 3, stroke_fill=(0, 0, 0, 220))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(18, 10, 6, 255), stroke_width=outer, stroke_fill=(18, 10, 6, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(18, 10, 6, 255))
                px += w

    # Bottom reaction captions (suppressed on t < 0.35s so initial thumbnail frame stays pure!)
    if t >= 0.35:
        sub_lines, seg_start = [], t
        for seg in segments:
            if seg[0] <= t < seg[1]:
                seg_start, _, _, sub_lines = seg
                break
        if sub_lines:
            age = max(0.0, t - seg_start)
            spring_y = int(20 * math.exp(-age * 17.0) * math.cos(age * 24.0))
            base_y = 1535 if len(sub_lines) == 2 else 1575
            for li, line_tokens in enumerate(sub_lines):
                draw_rich_line_autofit(W // 2, base_y + li * 74 + spring_y, line_tokens, "sub", 48, outer=14, inner=5)

    if t >= total_dur - 1.0:
        badge_txt = "▶ 説明欄＆コメントから無料で遊べる"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        pad_x = 28
        bx0 = int((W - tw) / 2 - pad_x)
        bx1 = int((W + tw) / 2 + pad_x)
        draw.rounded_rectangle((bx0, 1834, bx1, 1890), radius=24, fill=(18, 10, 6, 240), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - tw) / 2, 1848), badge_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(18, 10, 6, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))

    if flash > 0.02:
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(130 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


# =============================================================================
# Chrome 60fps Worker & Choreography
# =============================================================================

def _launch_chrome_cdp(worker_id: int, browser: str, port: int):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d28_w{worker_id}_")

    chrome_flags = [
        browser, "--headless=new", "--no-sandbox",
        "--disable-dev-shm-usage", "--disable-extensions", "--disable-background-networking",
        "--mute-audio", "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={dbg_port}",
        "--window-size=540,960",
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist",
        "about:blank",
    ]
    proc = subprocess.Popen(chrome_flags, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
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
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: Failed to connect to Chrome DevTools")

    cdp = SimpleCDP(ws_url, timeout=120.0)
    cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 1.0, "mobile": True})
    cdp.call("Page.enable")
    cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day28-hyper-mochi/index.html?demo=1"})

    ready = False
    for _ in range(400):
        ready = cdp.eval_js("Boolean(window.__MOCHI__ && typeof window.__MOCHI__.advance === 'function')")
        if ready:
            break
        time.sleep(0.15)
    if not ready:
        cdp.close()
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: __MOCHI__ not ready")

    return proc, profile_dir, cdp


def get_shot_events(scenario: str) -> tuple[dict, list[tuple[float, str]]]:
    if scenario == "s1_mortar_smash":
        setup = {"mode": "STAGES", "stageIdx": 0, "bpm": 135, "autoPlay": False, "cycleNorm": 0.05}
        events = [
            (0.80, "window.__MOCHI__.poundNow('MORTAR_SMASH');"),
        ]
    elif scenario == "s2_sakura_feint_fever":
        # 2.40s .. 6.40s (4.00s local)
        setup = {"mode": "STAGES", "stageIdx": 2, "bpm": 170, "combo": 2, "autoPlay": False, "cycleNorm": 0.12}
        events = [
            (0.80, "window.__MOCHI__.poundNow('GOD');"),
            (1.10, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:2,bpm:178,combo:3,autoPlay:false,cycleNorm:0.15});"),
            (1.60, "window.__MOCHI__.poundNow('GOD');"),
            (1.90, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:2,bpm:186,combo:4,feint:true,autoPlay:false,cycleNorm:0.12});"),
            (2.40, "window.__MOCHI__.poundNow('GOD');"),
            (2.75, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:2,bpm:196,combo:5,isFever:true,autoPlay:false,cycleNorm:0.15});"),
            (3.20, "window.__MOCHI__.poundNow('GOD');"),
        ]
    elif scenario == "s3_gold_mochi_bomb":
        # 6.40s .. 10.40s (4.00s local) -> 8.00s global = 1.60s local!
        setup = {"mode": "STAGES", "stageIdx": 3, "bpm": 192, "combo": 7, "isFever": True, "autoPlay": False, "cycleNorm": 0.14}
        events = [
            (0.40, "window.__MOCHI__.poundNow('GOD');"),
            (0.75, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:3,bpm:198,combo:8,isFever:true,autoPlay:false,cycleNorm:0.16});"),
            (1.00, "window.__MOCHI__.poundNow('GOD');"),
            (1.60, "window.__MOCHI__.poundNow('MOCHI_BOMB');"),
        ]
    else:
        # s4_space_hyper_rush: 10.40s .. 14.40s (4.00s local)
        setup = {"mode": "STAGES", "stageIdx": 4, "bpm": 215, "combo": 12, "isFever": True, "autoPlay": False, "cycleNorm": 0.14}
        events = [
            (0.80, "window.__MOCHI__.poundNow('GOD');"),
            (1.18, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:4,bpm:222,combo:13,isFever:true,autoPlay:false,cycleNorm:0.14});"),
            (1.60, "window.__MOCHI__.poundNow('GOD');"),
            (1.98, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:4,bpm:228,combo:14,isFever:true,autoPlay:false,cycleNorm:0.14});"),
            (2.40, "window.__MOCHI__.poundNow('GOD');"),
            (2.78, "window.__MOCHI__.setupDemoShot({mode:'STAGES',stageIdx:4,bpm:235,combo:15,isFever:true,autoPlay:false,cycleNorm:0.14});"),
            (3.20, "window.__MOCHI__.poundNow('GOD');"),
        ]
    return setup, events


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
    setup, events = get_shot_events(scenario)
    fonts = {
        "title": ImageFont.truetype(font_path, 112),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
    }
    top_layer = build_static_top_layer(font_path, fonts["title"])

    time.sleep(worker_id * 0.45)
    proc, profile_dir, cdp = _launch_chrome_cdp(worker_id, browser, port)
    try:
        cdp.eval_js(f"window.__MOCHI__.setupDemoShot({json.dumps(setup)});")
        ev_idx = 0
        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            local_t = (f_idx - f_start) * dt_sec
            if f_idx > f_start:
                while ev_idx < len(events) and local_t >= events[ev_idx][0] - 1e-4:
                    cdp.eval_js(events[ev_idx][1])
                    ev_idx += 1
                cdp.eval_js(f"window.__MOCHI__.advance({dt_sec:.6f}, {dt_sec:.6f});")

            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 96})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts, top_layer)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=94)

        st = cdp.eval_js("window.__MOCHI__.getState()")
        print(f"[Chrome Worker {worker_id} ({scenario})] Rendered {f_start}..{f_end - 1} | final={st}", flush=True)
    finally:
        try:
            cdp.close()
        except Exception:
            pass
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    G = (74, 222, 128)
    R = (251, 113, 133)

    return [
        (0.35, 0.80, None, [
            [("手が入ってるのに ", R), ("フルスイング!!ｗ", Y)],
        ]),
        (0.80, T_SHOT1_END, None, [
            [("臼粉砕＆顔面直撃 ", R), ("弁償 ¥480,000!!ｗ", Y)],
        ]),
        (T_SHOT1_END, 4.75, None, [
            [("フェイント「ダブル返し」 ", C), ("見切って連打!!", W)],
        ]),
        (4.75, T_SHOT2_END, None, [
            [("5連続GOD ", G), ("→ HYPER FEVER覚醒!!", Y)],
        ]),
        (T_SHOT2_END, 8.00, None, [
            [("黄金将軍餅 ", Y), ("一瞬モタつくと…", R)],
        ]),
        (8.00, T_SHOT3_END, None, [
            [("九谷焼大壺ごと大爆発ｗ ", R), ("弁償 ¥2,800,000!!", Y)],
        ]),
        (T_SHOT3_END, 12.60, None, [
            [("宇宙祭 ", C), ("BPM230超の鬼連打!!", W)],
        ]),
        (12.60, TOTAL_DUR + 0.1, None, [
            [("超GOD 0.00s ", Y), ("神リズム決着!!", G)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY28_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 28 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    parser.add_argument("--flow-url", default="", help="Optional Google Flow Music share URL")
    parser.add_argument("--bgm-start", type=float, default=None, help="Optional manual BGM start timestamp (sec)")
    args = parser.parse_args()

    browser = find_browser()
    ffmpeg_bin = find_ffmpeg()
    font_path = find_jp_font()
    segments = build_segments()

    print(f"[Day 28 Shorts] FFmpeg : {ffmpeg_bin}", flush=True)
    print(f"[Day 28 Shorts] Browser: {browser}", flush=True)
    print(f"[Day 28 Shorts] Font   : {font_path}", flush=True)

    srv, port = start_static_server(ROOT)
    try:
        frames_dir = RENDER_CACHE_DIR / "final_frames"
        shutil.rmtree(frames_dir, ignore_errors=True)
        frames_dir.mkdir(parents=True, exist_ok=True)

        f_s1_end = int(round(T_SHOT1_END * FPS))   # 144
        f_s2_end = int(round(T_SHOT2_END * FPS))   # 384
        f_s3_end = int(round(T_SHOT3_END * FPS))   # 624

        chunks = [
            (0, "s1_mortar_smash", 0, f_s1_end),
            (1, "s2_sakura_feint_fever", f_s1_end, f_s2_end),
            (2, "s3_gold_mochi_bomb", f_s2_end, f_s3_end),
            (3, "s4_space_hyper_rush", f_s3_end, TOTAL_FRAMES),
        ]
        workers = min(4, max(2, os.cpu_count() or 2))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 28 Shorts] Synthesizing Flow Music BGM + SFX + VO (-14 LUFS)...", flush=True)
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin, flow_url=(args.flow_url or None), bgm_start=args.bgm_start)

        out_mp4 = OUT_DIR / "day28_short.mp4"
        print(f"[Day 28 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...", flush=True)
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

        write_youtube_metadata(OUT_DIR / "youtube_metadata.txt")
        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 28 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
