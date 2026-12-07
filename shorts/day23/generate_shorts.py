#!/usr/bin/env python3
"""
Day 23 YouTube Shorts (1080x1920, 60fps, 14.4s) — RUSH PACKER 3D
High-retention 4-shot vertical production with bold Game Name thumbnail branding:
  - Shot 1 (0.00s - 2.60s, 156 frames): 0.00s Hook — Packed train pressure 100% -> POPCORN EXPLOSION!
  - Shot 2 (2.60s - 6.60s, 240 frames): Shinjuku Station clean crowd squish -> Window-squish PERFECT departure!
  - Shot 3 (6.60s - 10.60s, 240 frames): Limit 300% Challenge + Player Crowd Summon -> 308%+ S+ Clear!
  - Shot 4 (10.60s - 14.40s, 228 frames): Sumo + Panda + VIP hyper-crowd -> 300% Popcorn Burst loop punchline!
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
DAY23_SHORTS_DIR = ROOT / "shorts" / "day23"
OUT_DIR = DAY23_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY23_SHORTS_DIR / "render_cache"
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
# Timeline (14.40s @ 60fps = 864 frames), Narration, Synth BGM & Commuter SFX
# =============================================================================

FPS = 60
TOTAL_DUR = 14.40
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 864

T_SHOT1_END = 2.60   # 0.00 - 2.60s (156f)
T_SHOT2_END = 6.60   # 2.60 - 6.60s (240f)
T_SHOT3_END = 10.60  # 6.60 - 10.60s (240f)
T_SHOT4_END = 14.40  # 10.60 - 14.40s (228f)

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
IMPACT_PEAKS = [0.92, 3.32, 4.25, 7.85, 8.85, 12.75]
BLAST_PEAKS = [0.92, 12.75]

NARRATION_CUES = [
    (0.04, "満員電車に300パーセント詰め込んだら大爆散したｗ", "+21%", "+3Hz"),
    (2.68, "お相撲さんもパンダもドアへ押し込んで、ほっぺ密着発車！", "+20%", "+3Hz"),
    (6.68, "限界モードは自分で客を呼んで300パーセント超え！", "+21%", "+3Hz"),
    (10.68, "調子に乗ってさらに押し込んだ結果ｗ", "+20%", "+3Hz"),
]

SFX_CUES = [
    # Shot 1: urgent whistle -> popcorn explosion
    (0.18, "whistle", 0.9),
    (0.55, "super_push", 1.0),
    (0.92, "popcorn_boom", 1.25),
    # Shot 2: squish pops -> super push -> door close + departure melody
    (3.32, "super_push", 1.0),
    (3.75, "squish_pop", 1.0),
    (4.25, "door_chime", 1.15),
    # Shot 3: summon whistles -> super push x2 -> 300% S+ chime!
    (6.85, "whistle", 0.85),
    (7.25, "whistle", 0.95),
    (7.85, "super_push", 1.05),
    (8.45, "super_push", 1.1),
    (8.85, "door_chime", 1.2),
    # Shot 4: vip summon -> creak -> explosive boom loop
    (10.80, "whistle", 0.95),
    (11.95, "creak", 0.9),
    (12.75, "popcorn_boom", 1.3),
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

    # Energetic 142 BPM rush-hour arcade groove
    bpm = 142.0
    step_dur = (60.0 / bpm) / 2.0
    chords = [
        [293.66, 369.99, 440.00, 554.37],  # Dmaj7
        [246.94, 293.66, 369.99, 440.00],  # Bm7
        [196.00, 246.94, 293.66, 369.99],  # Gmaj7
        [220.00, 277.18, 329.63, 440.00],  # A6
    ]
    roots = [73.42, 61.74, 49.00, 55.00]
    arp = [587.33, 739.99, 880.00, 1108.73, 880.00, 739.99, 659.25, 739.99]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.94 * sr), n_samples - s0)
        if s_len <= 16:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bar_idx = (i // 8) % len(roots)
        bf = roots[bar_idx] * (2.0 if i % 2 == 1 else 1.0)
        bass = np.sin(2 * math.pi * bf * lt) * np.exp(-lt * 6.5) * _smooth_env(s_len, sr, 0.004, 0.015) * 0.14
        bgm_l[s0:s0 + s_len] += bass
        bgm_r[s0:s0 + s_len] += bass

        if i % 4 == 0:
            kf = 140.0 * np.exp(-lt * 32.0) + 48.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 13.0) * 0.21
            bgm_l[s0:s0 + s_len] += kick
            bgm_r[s0:s0 + s_len] += kick

        if i % 4 == 2:
            sn_len = min(int(0.11 * sr), n_samples - s0)
            st = np.arange(sn_len, dtype=np.float32) / sr
            sn = _fft_filter(_pink_noise(sn_len, seed=200 + i, tilt=0.4, sr=sr), sr, 1300.0, 7000.0) * np.exp(-st * 22.0) * 0.12
            bgm_l[s0:s0 + sn_len] += sn
            bgm_r[s0:s0 + sn_len] += sn

        if i % 2 == 0:
            af = arp[i % len(arp)]
            pl = (np.sin(2 * math.pi * af * lt) + 0.3 * np.sin(4 * math.pi * af * lt)) * np.exp(-lt * 8.5) * 0.048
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
        if et == "whistle":
            ln = int(0.28 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            mod = 2640.0 + 90.0 * np.sin(2 * math.pi * 28.0 * lt)
            sig = np.sin(2 * math.pi * mod * lt) * _smooth_env(ln, sr, 0.01, 0.04) * 0.16 * float(param)
            add_sfx(t_ev, sig.astype(np.float32))
        elif et == "squish_pop":
            for k in range(3):
                ln = int(0.10 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                f = 340.0 + k * 140.0 + 480.0 * (lt / 0.10)
                sig = np.sin(2 * math.pi * np.cumsum(f) / sr) * np.exp(-lt * 24.0) * 0.24 * float(param)
                add_sfx(t_ev + k * 0.12, sig.astype(np.float32))
        elif et == "super_push":
            ln = int(0.32 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sweep = np.sin(2 * math.pi * np.cumsum(160.0 + 680.0 * (lt / 0.32)) / sr) * np.exp(-lt * 8.0) * 0.30
            whoosh = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 17, tilt=0.7, sr=sr), sr, 600.0, 3800.0) * np.exp(-lt * 7.0) * 0.32
            add_sfx(t_ev, ((sweep + whoosh) * float(param)).astype(np.float32))
        elif et == "door_chime":
            # Sliding hiss + crisp Yamanote departure arpeggio
            ln_d = int(0.25 * sr)
            lt_d = np.arange(ln_d, dtype=np.float32) / sr
            hiss = _fft_filter(_pink_noise(ln_d, seed=91, tilt=0.5, sr=sr), sr, 1800.0, 6200.0) * _smooth_env(ln_d, sr, 0.01, 0.05) * 0.20
            add_sfx(t_ev, hiss.astype(np.float32))
            notes = [523.25, 659.25, 783.99, 1046.5, 987.77, 1046.5]
            times = [0.18, 0.29, 0.40, 0.51, 0.65, 0.78]
            for f, off in zip(notes, times):
                ln = int(0.38 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                ch = np.sin(2 * math.pi * f * lt) * np.exp(-lt * 5.8) * _smooth_env(ln, sr, 0.005, 0.04) * 0.18 * float(param)
                add_sfx(t_ev + off, ch.astype(np.float32))
        elif et == "creak":
            ln = int(0.45 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            cr = np.tanh(np.sin(2 * math.pi * (120.0 + 45.0 * np.sin(2 * math.pi * 16.0 * lt)) * lt) * 2.1)
            cr *= _smooth_env(ln, sr, 0.02, 0.06) * 0.20 * float(param)
            add_sfx(t_ev, cr.astype(np.float32))
        elif et == "popcorn_boom":
            ln = int(0.85 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            thud = np.sin(2 * math.pi * np.cumsum(190.0 * np.exp(-lt * 18.0) + 36.0) / sr) * np.exp(-lt * 8.5) * 0.72
            sh = _fft_filter(_pink_noise(ln, seed=int(t_ev * 1000) + 55, tilt=0.25, sr=sr), sr, 420.0, 5200.0) * np.exp(-lt * 7.5) * 0.58
            pops = np.zeros(ln, dtype=np.float32)
            for k in range(7):
                p_off = int((0.06 + k * 0.075) * sr)
                pln = min(int(0.09 * sr), ln - p_off)
                if pln > 16:
                    plt = np.arange(pln, dtype=np.float32) / sr
                    pf = 320.0 + k * 110.0 + 620.0 * (plt / 0.09)
                    pops[p_off:p_off + pln] += np.sin(2 * math.pi * np.cumsum(pf) / sr) * np.exp(-plt * 22.0) * 0.22
            add_sfx(t_ev, ((thud + sh + pops) * _smooth_env(ln, sr, 0.002, 0.04) * float(param)).astype(np.float32))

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

    # Top dark header backdrop so Game Name & Hook pop cleanly even at Shorts thumbnail size
    for gy in range(0, 240, 14):
        alpha = int(175 * (1.0 - gy / 240.0) ** 1.35)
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

    # Top clean sky-zone branding bar below game HUD so HUD numbers + Game Name + Hook never collide!
    day_txt = "DAY 23"
    title_txt = "RUSH PACKER 3D"
    d_tw = draw.textlength(day_txt, font=fonts["mini"])
    t_tw = draw.textlength(title_txt, font=fonts["brand"])
    gap = 12
    day_w = int(d_tw + 36)
    title_w = int(t_tw + 44)
    total_badge_w = day_w + gap + title_w
    bx_start = (W - total_badge_w) // 2

    draw.polygon(
        [(bx_start + 8, 152), (bx_start + day_w + 8, 152), (bx_start + day_w - 4, 200), (bx_start - 4, 200)],
        fill=(22, 163, 74, 248), outline=(253, 224, 71, 255)
    )
    draw.text((bx_start + 20, 160), day_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    tx0 = bx_start + day_w + gap
    tx1 = tx0 + title_w
    draw.rounded_rectangle((tx0, 150, tx1, 202), radius=14, fill=(15, 23, 42, 245), outline=(253, 224, 71, 255), width=3)
    draw.text((tx0 + 22, 156), title_txt, font=fonts["brand"], fill=(253, 224, 71, 255))

    hook_top, sub_lines, seg_start = [], [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, hook_top, sub_lines = seg
            break

    age = max(0.0, t - seg_start)
    spring_y = int(24 * math.exp(-age * 16.0) * math.cos(age * 24.0))

    if hook_top:
        draw_rich_line_autofit(W // 2, 222 + spring_y // 2, hook_top, "hook", 56, outer=15, inner=6)

    if sub_lines:
        base_y = 1480 if len(sub_lines) == 2 else 1530
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 76 + spring_y, line_tokens, "sub", 46, outer=13, inner=5)

    if t >= total_dur - 1.0:
        badge_txt = "▶ 説明欄＆コメントから無料で遊べる"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        pad_x = 28
        bx0 = int((W - tw) / 2 - pad_x)
        bx1 = int((W + tw) / 2 + pad_x)
        draw.rounded_rectangle((bx0, 1836, bx1, 1892), radius=24, fill=(10, 18, 36, 238), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - tw) / 2, 1850), badge_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(10, 18, 36, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(34, 197, 94, 255))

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
        "hook": ImageFont.truetype(font_path, 56),
        "sub": ImageFont.truetype(font_path, 46),
        "mini": ImageFont.truetype(font_path, 28),
        "brand": ImageFont.truetype(font_path, 32),
    }

    time.sleep(worker_id * 0.6)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d23_w{worker_id}_")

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
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day23-rush-packer-3d/index.html?demo=1"})

        ready = False
        for _ in range(400):
            ready = cdp.eval_js("Boolean(window.__RUSH_DEMO__ && window.__RUSH_DEMO__.isReady().ready)")
            if ready:
                break
            time.sleep(0.15)
        if not ready:
            raise RuntimeError(f"Worker {worker_id}: __RUSH_DEMO__ not ready")

        cdp.eval_js(f"window.__RUSH_DEMO__.startScenario({json.dumps(scenario)});")

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            cdp.eval_js(f"window.__RUSH_DEMO__.step({dt_sec:.6f});")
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
        (0.00, 0.92, [("満員電車 ", W), ("300%で爆散ｗ", Y)], [
            [("押し込みすぎ ", Y), ("車内圧力 99%!!", R)],
        ]),
        (0.92, T_SHOT1_END, [("満員電車 ", W), ("300%で爆散ｗ", Y)], [
            [("ドカンッ!! ", R), ("ポップコーン大噴射!!", Y)],
        ]),
        (T_SHOT1_END, 4.25, [("新宿ラッシュ ", C), ("全員詰め込め!!", Y)], [
            [("お相撲・パンダも ", W), ("指1本で押し込む！", G)],
        ]),
        (4.25, T_SHOT2_END, [("新宿ラッシュ ", C), ("全員詰め込め!!", Y)], [
            [("窓ペタ密着!! ", G), ("PERFECT 定刻発車!!", Y)],
        ]),
        (T_SHOT2_END, 8.85, [("限界300% ", Y), ("乗客呼び放題!!", G)], [
            [("乗客＆お相撲招集 ", C), ("→ スーパープッシュ!!", Y)],
        ]),
        (8.85, T_SHOT3_END, [("限界300% ", Y), ("乗客呼び放題!!", G)], [
            [("300%超え達成!! ", G), ("伝説の押し屋 爆誕!!", Y)],
        ]),
        (T_SHOT3_END, 12.75, [("調子に乗って ", R), ("さらに詰めた結果ｗ", Y)], [
            [("VIP連打で ", W), ("車内ストレス限界突破…", R)],
        ]),
        (12.75, TOTAL_DUR + 0.1, [("調子に乗って ", R), ("さらに詰めた結果ｗ", Y)], [
            [("全員大噴射!! ", R), ("もう乗れませんｗｗ", Y)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY23_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 23 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()
    browser = find_browser()
    font_path = find_jp_font()
    segments = build_segments()

    print(f"[Day 23 Shorts] FFmpeg : {ffmpeg_bin}")
    print(f"[Day 23 Shorts] Browser: {browser}")
    print(f"[Day 23 Shorts] Font   : {font_path}")

    frames_dir = RENDER_CACHE_DIR / "final_frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    f_s1_end = int(round(T_SHOT1_END * FPS))   # 156
    f_s2_end = int(round(T_SHOT2_END * FPS))   # 396
    f_s3_end = int(round(T_SHOT3_END * FPS))   # 636

    srv, port = start_static_server(ROOT)
    try:
        chunks = [
            (0, "hook_explosion", 0, f_s1_end),
            (1, "rush_perfect", f_s1_end, f_s2_end),
            (2, "limit_300", f_s2_end, f_s3_end),
            (3, "panda_avalanche_end", f_s3_end, TOTAL_FRAMES),
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, segments, frames_dir)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 23 Shorts] Synthesizing VO + BGM + Rush-Hour SFX (-14 LUFS)...")
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day23_short.mp4"
        print(f"[Day 23 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...")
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
        print(f"[Day 23 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
