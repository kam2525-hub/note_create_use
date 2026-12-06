#!/usr/bin/env python3
"""
Day 22 YouTube Shorts (1080x1920, 60fps, 14.4s) — FILM MASTER 3D
High-retention 4-shot vertical production:
  - Shot 1 (0.00s - 2.60s, 156 frames): 0.00s Hook — ¥1,200,000 Gold VIP phone panic scrub -> SHATTER & lens crack!
  - Shot 2 (2.60s - 6.60s, 240 frames): Clean 0.00mm dust-dodge drop + ASMR squeegee -> GOD FIT!
  - Shot 3 (6.60s - 10.60s, 240 frames): LV.4 Foldable FOLD ¥298,000 -> 91% stress clutch save!
  - Shot 4 (10.60s - 14.40s, 228 frames): LV.5 VIP dust-trapped drop -> violent shatter ¥1,200,000 loop punchline!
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
DAY22_SHORTS_DIR = ROOT / "shorts" / "day22"
OUT_DIR = DAY22_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY22_SHORTS_DIR / "render_cache"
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
# Timeline (14.40s @ 60fps = 864 frames), Narration, Synth BGM & Glass ASMR SFX
# =============================================================================

FPS = 60
TOTAL_DUR = 14.40
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 864

T_SHOT1_END = 2.60   # 0.00 - 2.60s (156f)
T_SHOT2_END = 6.60   # 2.60 - 6.60s (240f)
T_SHOT3_END = 10.60  # 6.60 - 10.60s (240f)
T_SHOT4_END = 14.40  # 10.60 - 14.40s (228f)

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
IMPACT_PEAKS = [1.06, 3.55, 5.25, 7.35, 9.45, 11.50, 12.85]
BLAST_PEAKS = [1.06, 12.85]

NARRATION_CUES = [
    (0.05, "保護フィルム焦ってゴシゴシしたら120万円割れたｗ", "+20%", "+3Hz"),
    (2.68, "ホコリを見切って0.00ミリ！気泡ゼロの神密着！", "+19%", "+3Hz"),
    (6.68, "折りたたみスマホも割れ寸前91%から神リカバリー！", "+20%", "+3Hz"),
    (10.68, "なのに純金スマホにホコリ挟んでゴリ押した結果ｗ", "+20%", "+3Hz"),
]

SFX_CUES = [
    # Shot 1: creak -> violent glass shatter + register ding!
    (0.35, "glass_creak", 0.65),
    (1.06, "glass_shatter", 1.25),
    # Shot 2: align lock -> crisp suction drop -> squeegee slide -> GOD FIT chime!
    (3.38, "align_tick", 0.9),
    (3.55, "suction_drop", 1.05),
    (4.05, "bubble_slide", 1.1),
    (4.65, "bubble_pop", 1.0),
    (5.25, "god_chime", 1.15),
    # Shot 3: drop -> tension creak -> clutch pop -> god chime!
    (7.35, "suction_drop", 0.95),
    (8.10, "glass_creak", 0.85),
    (8.90, "bubble_pop", 1.0),
    (9.45, "god_chime", 1.05),
    # Shot 4: drop on dust -> creak -> explosive shatter!
    (11.50, "suction_drop", 0.95),
    (12.15, "glass_creak", 0.95),
    (12.85, "glass_shatter", 1.30),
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
                "highpass=f=100,lowpass=f=8200:p=2,"
                "equalizer=f=240:t=q:w=1.2:g=1.5,"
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

    # Crisp upbeat 134 BPM tech-pop groove
    bpm = 134.0
    step_dur = (60.0 / bpm) / 2.0
    chords = [
        [261.63, 329.63, 392.00, 493.88],  # Cmaj7
        [220.00, 261.63, 329.63, 392.00],  # Am7
        [174.61, 220.00, 261.63, 349.23],  # Fmaj7
        [196.00, 246.94, 293.66, 392.00],  # G6
    ]
    roots = [65.41, 55.00, 43.65, 49.00]
    arp = [523.25, 659.25, 783.99, 987.77, 783.99, 659.25, 587.33, 659.25]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.94 * sr), n_samples - s0)
        if s_len <= 16:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bar_idx = (i // 8) % len(roots)
        bf = roots[bar_idx] * (2.0 if i % 2 == 1 else 1.0)
        bass = np.sin(2 * math.pi * bf * lt) * np.exp(-lt * 6.8) * _smooth_env(s_len, sr, 0.004, 0.015) * 0.13
        bgm_l[s0:s0 + s_len] += bass
        bgm_r[s0:s0 + s_len] += bass

        if i % 4 == 0:
            kf = 135.0 * np.exp(-lt * 30.0) + 46.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 13.0) * 0.19
            bgm_l[s0:s0 + s_len] += kick
            bgm_r[s0:s0 + s_len] += kick

        if i % 4 == 2:
            sn_len = min(int(0.11 * sr), n_samples - s0)
            st = np.arange(sn_len, dtype=np.float32) / sr
            sn = _fft_filter(_pink_noise(sn_len, seed=100 + i, tilt=0.4, sr=sr), sr, 1200.0, 6800.0) * np.exp(-st * 22.0) * 0.11
            bgm_l[s0:s0 + sn_len] += sn
            bgm_r[s0:s0 + sn_len] += sn

        if i % 2 == 0:
            af = arp[i % len(arp)]
            pl = (np.sin(2 * math.pi * af * lt) + 0.3 * np.sin(4 * math.pi * af * lt)) * np.exp(-lt * 8.5) * 0.045
            pan = 0.35 if i % 4 == 0 else 0.65
            bgm_l[s0:s0 + s_len] += pl * pan
            bgm_r[s0:s0 + s_len] += pl * (1.0 - pan)

        if i % 8 == 0:
            p_len = min(int(step_dur * 7.5 * sr), n_samples - s0)
            pt = np.arange(p_len, dtype=np.float32) / sr
            pad = np.zeros(p_len, dtype=np.float32)
            for cf in chords[bar_idx]:
                pad += np.sin(2 * math.pi * cf * pt) * 0.018
            pad *= _smooth_env(p_len, sr, 0.04, 0.12)
            bgm_l[s0:s0 + p_len] += pad
            bgm_r[s0:s0 + p_len] += pad

    def add_sfx(t_ev: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig_l), n_samples - idx)
            sfx_l[idx:idx + ln] += sig_l[:ln]
            sfx_r[idx:idx + ln] += sig_r[:ln]

    for t_ev, et, param in SFX_CUES:
        if et == "align_tick":
            ln = int(0.08 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sig = np.sin(2 * math.pi * 1720.0 * lt) * np.exp(-lt * 42.0) * 0.18 * float(param)
            add_sfx(t_ev, sig.astype(np.float32))
        elif et == "suction_drop":
            ln = int(0.55 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            tap = np.sin(2 * math.pi * (820.0 * np.exp(-lt * 28.0) + 140.0) * lt) * np.exp(-lt * 24.0) * 0.34
            whoosh = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 5, tilt=0.8, sr=sr), sr, 850.0, 4200.0)
            whoosh *= np.sin(math.pi * np.clip(lt / 0.45, 0, 1)) * np.exp(-lt * 3.5) * 0.35
            add_sfx(t_ev, ((tap + whoosh) * float(param)).astype(np.float32))
        elif et == "bubble_slide":
            ln = int(0.95 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            for k in range(3):
                off = int(k * 0.28 * sr)
                sl = min(int(0.22 * sr), ln - off)
                st = np.arange(sl, dtype=np.float32) / sr
                sw = _fft_filter(_pink_noise(sl, seed=300 + k, tilt=0.6, sr=sr), sr, 1500.0, 4800.0) * _smooth_env(sl, sr, 0.01, 0.04) * 0.24
                add_sfx(t_ev + k * 0.28, sw.astype(np.float32))
        elif et == "bubble_pop":
            ln = int(0.11 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            f = 680.0 + 950.0 * (lt / 0.11)
            sig = np.sin(2 * math.pi * np.cumsum(f) / sr) * np.exp(-lt * 28.0) * 0.32 * float(param)
            add_sfx(t_ev, sig.astype(np.float32))
        elif et == "god_chime":
            notes = [587.33, 739.99, 880.0, 1174.66, 1479.98]
            for k, f in enumerate(notes):
                ln = int(0.65 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                ch = np.sin(2 * math.pi * f * lt) * np.exp(-lt * 5.2) * _smooth_env(ln, sr, 0.005, 0.04) * 0.18 * float(param)
                add_sfx(t_ev + k * 0.055, ch.astype(np.float32))
        elif et == "glass_creak":
            ln = int(0.50 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            cr = np.tanh(np.sin(2 * math.pi * (2150.0 + 380.0 * np.sin(2 * math.pi * 22.0 * lt)) * lt) * 1.8)
            cr *= np.exp(-lt * 5.5) * _smooth_env(ln, sr, 0.01, 0.04) * 0.16 * float(param)
            add_sfx(t_ev, cr.astype(np.float32))
        elif et == "glass_shatter":
            ln = int(0.85 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            thud = np.sin(2 * math.pi * np.cumsum(180.0 * np.exp(-lt * 20.0) + 38.0) / sr) * np.exp(-lt * 10.0) * 0.65
            sh = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 99, tilt=0.05, sr=sr), sr, 2400.0, 10500.0)
            sh *= np.exp(-lt * 10.5) * 0.62
            # Cash register ding at +0.34s
            d_off = int(0.34 * sr)
            d_ln = ln - d_off
            if d_ln > 32:
                dt_arr = np.arange(d_ln, dtype=np.float32) / sr
                ding = np.sin(2 * math.pi * 2093.0 * dt_arr) * np.exp(-dt_arr * 6.5) * 0.22
                thud[d_off:] += ding
            add_sfx(t_ev, ((thud + sh) * _smooth_env(ln, sr, 0.001, 0.04) * float(param)).astype(np.float32))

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
                    voice[s0:s0 + ln] += arr[:ln] * _smooth_env(ln, sr, 0.006, 0.015)
                    prev_end = s0 + ln

    active = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.075 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_act = np.clip(np.convolve(active, kernel, mode="same") * 3.2, 0.0, 1.0)
    duck = 1.0 - 0.65 * smooth_act

    mix_l = bgm_l * duck * 0.85 + sfx_l * 0.94 + voice * 1.08
    mix_r = bgm_r * duck * 0.85 + sfx_r * 0.94 + voice * 1.08
    raw_l = np.tanh(mix_l * 0.92) * 0.92
    raw_r = np.tanh(mix_r * 0.92) * 0.92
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


def draw_overlay(frame_img: Image.Image, t: float, total_dur: float, segments: list, font_path: str, fonts: dict) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.BILINEAR)

    impact_pulse = 0.0
    blast_pulse = 0.0
    for pt in IMPACT_PEAKS:
        dt = t - pt
        if 0.0 <= dt < 0.28:
            impact_pulse = max(impact_pulse, math.exp(-dt * 12.0))
    for bt in BLAST_PEAKS:
        dt = t - bt
        if 0.0 <= dt < 0.32:
            blast_pulse = max(blast_pulse, math.exp(-dt * 10.0))

    if impact_pulse > 0.05:
        zoom = 1.0 + 0.045 * impact_pulse
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(18 * impact_pulse * math.sin(t * 98.0))
        dy = int(18 * impact_pulse * math.cos(t * 82.0))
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
        if dt_c < 0.065:
            flash = max(flash, (1.0 - dt_c / 0.065) ** 2.0 * 0.72)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.85)

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for gy in range(0, 210, 14):
        alpha = int(165 * (1.0 - gy / 210.0) ** 1.45)
        draw.rectangle((0, gy, W, gy + 14), fill=(10, 18, 36, alpha))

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
                    draw.text((px, y), tx, font=font, fill=(10, 18, 36, 255), stroke_width=outer, stroke_fill=(10, 18, 36, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(10, 18, 36, 255))
                px += w

    day_txt = "DAY 22"
    d_tw = draw.textlength(day_txt, font=fonts["mini"])
    draw.polygon([(28, 18), (int(28 + d_tw + 44), 18), (int(28 + d_tw + 32), 62), (16, 62)], fill=(2, 132, 199, 248), outline=(253, 224, 71, 255))
    draw.text((44, 25), day_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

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

    if t >= total_dur - 1.0:
        badge_txt = "▶ 説明欄から無料で遊べる"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        pad_x = 30
        bx0 = int((W - tw) / 2 - pad_x)
        bx1 = int((W + tw) / 2 + pad_x)
        draw.rounded_rectangle((bx0, 1836, bx1, 1892), radius=24, fill=(10, 18, 36, 238), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - tw) / 2, 1850), badge_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(10, 18, 36, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(56, 189, 248, 255))

    if flash > 0.02:
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(145 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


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

    time.sleep(worker_id * 0.8)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d22_w{worker_id}_")

    chrome_flags = [
        browser, "--headless=new", "--no-sandbox",
        "--disable-dev-shm-usage", "--disable-extensions", "--disable-background-networking",
        "--mute-audio", "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={dbg_port}",
        "--window-size=540,960",
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--enable-webgl", "--ignore-gpu-blocklist",
        "about:blank",
    ]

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
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 1.0, "mobile": True})
        cdp.call("Page.enable")
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day22-film-master-3d/index.html?demo=1"})

        ready = False
        for _ in range(400):
            ready = cdp.eval_js("Boolean(window.__FILM_DEMO__ && window.__FILM_DEMO__.isReady().ready)")
            if ready:
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {worker_id}: __FILM_DEMO__ not ready")

        cdp.eval_js(f"window.__FILM_DEMO__.startScenario({json.dumps(scenario)});")

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            cdp.eval_js(f"window.__FILM_DEMO__.step({dt_sec:.6f});")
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


def build_segments():
    W = (255, 255, 255)
    Y = (254, 224, 71)
    C = (56, 189, 248)
    G = (74, 222, 128)
    R = (251, 113, 133)

    return [
        (0.00, 1.05, [("保護フィルム焦って ", W), ("ゴシゴシした結果ｗ", Y)], [
            [("¥1,200,000 純金スマホ ", Y), ("気泡を強引に押すと…", W)],
        ]),
        (1.05, T_SHOT1_END, [("保護フィルム焦って ", W), ("ゴシゴシした結果ｗ", Y)], [
            [("バキィィッ!! ", R), ("弁償 ¥1,200,000!!", Y)],
        ]),
        (T_SHOT1_END, 5.20, [("ホコリ見切って ", C), ("0.00mm 一発貼り!!", Y)], [
            [("ホコリ回避 → ", C), ("優し〜く気泡押し出し！", G)],
        ]),
        (5.20, T_SHOT2_END, [("ホコリ見切って ", C), ("0.00mm 一発貼り!!", Y)], [
            [("気泡 0個!! ", G), ("極上 GOD FIT 0.00mm", Y)],
        ]),
        (T_SHOT2_END, 9.40, [("折りたたみスマホ ", C), ("ストレス91%寸止め!!", Y)], [
            [("ヒンジ溝の気泡を ", W), ("割れ寸前で神回避!!", Y)],
        ]),
        (9.40, T_SHOT3_END, [("折りたたみスマホ ", C), ("ストレス91%寸止め!!", Y)], [
            [("ギリギリ ", Y), ("気泡ゼロ神クリア!!", G)],
        ]),
        (T_SHOT3_END, 12.82, [("ホコリ挟んで ", R), ("ゴリ押した結果ｗｗ", Y)], [
            [("赤いホコリ気泡を ", R), ("無理やり擦ると…", W)],
        ]),
        (12.82, TOTAL_DUR + 0.1, [("ホコリ挟んで ", R), ("ゴリ押した結果ｗｗ", Y)], [
            [("また粉砕!! ", R), ("弁償 ¥1,200,000!!", Y)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY22_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 22 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    segments = build_segments()

    print(f"[Day 22 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 22 Shorts] Browser: {browser}")
    print(f"[Day 22 Shorts] Font   : {font_path}")

    frames_dir = RENDER_CACHE_DIR / "final_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    f_s1_end = int(round(T_SHOT1_END * FPS))   # 156
    f_s2_end = int(round(T_SHOT2_END * FPS))   # 396
    f_s3_end = int(round(T_SHOT3_END * FPS))   # 636

    srv, port = start_static_server(ROOT)
    try:
        chunks = [
            (0, "hook_shatter", 0, f_s1_end),
            (1, "god_fit_clean", f_s1_end, f_s2_end),
            (2, "fold_clutch_fit", f_s2_end, f_s3_end),
            (3, "vip_disaster_end", f_s3_end, TOTAL_FRAMES),
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 22 Shorts] Synthesizing VO + BGM + Glass ASMR/Shatter SFX (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day22_short.mp4"
        print(f"[Day 22 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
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
        print(f"[Day 22 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
