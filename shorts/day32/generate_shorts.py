#!/usr/bin/env python3
"""
Day 32 YouTube Shorts (1080x1920 native, 60fps, 14.4s) — 限界プリンタワー (PUDDING TOWER 3D)
Compliant with Day 32+ SHORTS_RULES.md:
  - 0.00s Hook: Mid-collapse/imminent collapse visual + punchy question ("あと1個で崩れる!?") — NO title-only opener
  - Unified Channel Brand Bar at top-left (mascot icon + 100日ゲーム制作) without blocking central 80%+ 3D view
  - 4-shot high-retention edit:
      Shot 1 (0.00s - 2.60s): 7-tier tower teetering -> collapses straight into camera lens!
      Shot 2 (2.60s - 6.00s): Redemption! 1-thumb hold & release -> 0.04mm GOD FIT calms wobble!
      Shot 3 (6.00s - 10.20s): Mid-video 2-choice question ("8段目、耐える？ 崩れる？") on slippery caramel & champagne stage!
      Shot 4 (10.20s - 14.40s): 9th/10th king pudding collapse -> ¥600,000 lens splat + last 1.0s ("100日まであと68日" & NEXT silhouette) looping cleanly into 0.00s!
"""

from __future__ import annotations

import argparse
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
import http.server
import io
import json
import math
import os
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
DAY32_SHORTS_DIR = ROOT / "shorts" / "day32"
OUT_DIR = DAY32_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY32_SHORTS_DIR / "render_cache"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_ffmpeg() -> str:
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    p = shutil.which("ffmpeg")
    if p:
        return p
    raise RuntimeError("FFmpeg binary not found.")


def find_browser() -> str:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin and (os.path.exists(env_bin) or shutil.which(env_bin)):
        return env_bin
    for fixed in ("/usr/bin/google-chrome", "/opt/google/chrome/chrome"):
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


FPS = 60
TOTAL_DUR = 14.40
TOTAL_FRAMES = int(round(TOTAL_DUR * FPS))  # 864

T_SHOT1_END = 2.60
T_SHOT2_END = 6.00
T_SHOT3_END = 10.20
T_SHOT4_END = 14.40

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
BEAT_PULSES = [round(i * 0.40, 2) for i in range(36)]
IMPACT_PEAKS = [0.78, 1.05, 3.85, 7.65, 12.15]
BLAST_PEAKS = [0.92, 12.25]

NARRATION_CUES = [
    (0.05, "プリン限界まで積んだら大惨事になったｗ", "+20%", "+3Hz"),
    (2.68, "0.04ミリ神着地で揺れピタッ！", "+20%", "+3Hz"),
    (6.08, "8段目、耐える？それとも崩れる？", "+20%", "+3Hz"),
    (10.28, "欲張って9段目いったらカメラ直撃ベチャァｗ", "+20%", "+3Hz"),
]

SFX_CUES = [
    (0.18, "snap", 1.00),
    (0.42, "creak", 1.00),
    (0.92, "splat_crash", 1.40),
    (3.10, "snap", 1.05),
    (3.85, "wobble_land", 0.90),
    (3.90, "god_clear", 1.35),
    (7.05, "snap", 1.00),
    (7.65, "wobble_land", 1.25),
    (8.30, "creak", 1.15),
    (11.35, "snap", 1.05),
    (11.80, "creak", 1.20),
    (12.25, "splat_crash", 1.45),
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


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str):
    sr = 44100
    n_samples = int(total_dur * sr)
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    bpm = 150.0
    step_dur = (60.0 / bpm) / 2.0
    chords = [
        [261.63, 329.63, 392.00, 493.88],
        [293.66, 349.23, 440.00, 523.25],
        [329.63, 392.00, 493.88, 587.33],
        [246.94, 329.63, 392.00, 493.88],
    ]
    roots = [65.41, 73.42, 82.41, 61.74]
    arp = [523.25, 659.25, 783.99, 987.77, 1046.50, 987.77, 783.99, 659.25]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.94 * sr), n_samples - s0)
        if s_len <= 16:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bar_idx = (i // 8) % len(roots)
        bf = roots[bar_idx] * (2.0 if i % 2 == 1 else 1.0)
        bass = np.sin(2 * math.pi * bf * lt) * np.exp(-lt * 6.0) * _smooth_env(s_len, sr, 0.004, 0.015) * 0.16
        bgm_l[s0 : s0 + s_len] += bass
        bgm_r[s0 : s0 + s_len] += bass

        if i % 4 == 0:
            kf = 152.0 * np.exp(-lt * 34.0) + 50.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 13.5) * 0.24
            bgm_l[s0 : s0 + s_len] += kick
            bgm_r[s0 : s0 + s_len] += kick

        if i % 4 == 2:
            sn_len = min(int(0.11 * sr), n_samples - s0)
            st = np.arange(sn_len, dtype=np.float32) / sr
            sn = _fft_filter(_pink_noise(sn_len, seed=900 + i, tilt=0.4, sr=sr), sr, 1400.0, 7600.0) * np.exp(-st * 22.0) * 0.13
            bgm_l[s0 : s0 + sn_len] += sn
            bgm_r[s0 : s0 + sn_len] += sn

        if i % 2 == 0:
            af = arp[i % len(arp)]
            pl = (np.sin(2 * math.pi * af * lt) + 0.32 * np.sin(4 * math.pi * af * lt)) * np.exp(-lt * 8.5) * 0.055
            pan = 0.35 if i % 4 == 0 else 0.65
            bgm_l[s0 : s0 + s_len] += pl * pan
            bgm_r[s0 : s0 + s_len] += pl * (1.0 - pan)

        if i % 8 == 0:
            p_len = min(int(step_dur * 7.5 * sr), n_samples - s0)
            pt = np.arange(p_len, dtype=np.float32) / sr
            pad = np.zeros(p_len, dtype=np.float32)
            for cf in chords[bar_idx]:
                pad += np.sin(2 * math.pi * cf * pt) * 0.017
            pad *= _smooth_env(p_len, sr, 0.04, 0.12)
            bgm_l[s0 : s0 + p_len] += pad
            bgm_r[s0 : s0 + p_len] += pad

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
        if et == "snap":
            ln = int(0.08 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            crack = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 17, tilt=0.2, sr=sr), sr, 2400.0, 9000.0) * np.exp(-lt * 45.0) * 0.7
            tone = np.sin(2 * math.pi * np.cumsum(1600.0 * np.exp(-lt * 32.0) + 280.0) / sr) * np.exp(-lt * 35.0) * 0.35
            add_sfx(t_ev, ((crack + tone) * _smooth_env(ln, sr, 0.001, 0.015) * p).astype(np.float32))
        elif et == "creak":
            ln = int(0.32 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            vib = 185.0 + 35.0 * np.sin(2 * math.pi * 12.0 * lt)
            sig = np.sin(2 * math.pi * np.cumsum(vib) / sr) * 0.22 * p
            add_sfx(t_ev, (sig * _smooth_env(ln, sr, 0.02, 0.08)).astype(np.float32))
        elif et == "wobble_land":
            ln = int(0.45 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            freq = 165.0 * np.exp(-lt * 1.4) + 38.0 * np.sin(2 * math.pi * 17.0 * lt) * np.exp(-lt * 3.0)
            sig = np.sin(2 * math.pi * np.cumsum(freq) / sr) * np.exp(-lt * 5.2) * 0.55 * p
            add_sfx(t_ev, (sig * _smooth_env(ln, sr, 0.003, 0.06)).astype(np.float32))
        elif et == "splat_crash":
            ln = int(0.88 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sub = np.sin(2 * math.pi * np.cumsum(210.0 * np.exp(-lt * 14.0) + 40.0) / sr) * np.exp(-lt * 6.0) * 0.80
            splash = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 555, tilt=0.80, sr=sr), sr, 240.0, 5200.0) * np.exp(-lt * 4.5) * 0.65
            glass = _fft_filter(_pink_noise(int(0.28 * sr), seed=int(t_ev * 100) + 777, tilt=0.1, sr=sr), sr, 3200.0, 9500.0) * np.exp(-lt[:int(0.28 * sr)] * 10.0) * 0.45
            sig = sub + splash
            sig[:len(glass)] += glass
            add_sfx(t_ev, (sig * _smooth_env(ln, sr, 0.002, 0.08) * p).astype(np.float32))
        elif et == "god_clear":
            for ni, nf in enumerate([587.33, 739.99, 880.00, 1174.66]):
                cn = int(0.40 * sr)
                ct = np.arange(cn, dtype=np.float32) / sr
                sig = (np.sin(2 * math.pi * nf * ct) + 0.25 * np.sin(2 * math.pi * nf * 2 * ct)) * np.exp(-ct * 6.2) * 0.23 * p
                add_sfx(t_ev + ni * 0.042, (sig * _smooth_env(cn, sr, 0.003, 0.04)).astype(np.float32))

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

    vo_act = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.085 * sr))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_vo = np.clip(np.convolve(vo_act, kernel, mode="same") * 3.4, 0.0, 1.0)
    duck_bgm = 1.0 - 0.56 * smooth_vo

    mix_l = bgm_l * 0.92 * duck_bgm + sfx_l * 0.94 + voice * 1.15
    mix_r = bgm_r * 0.92 * duck_bgm + sfx_r * 0.94 + voice * 1.15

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


def build_brand_top_layer(font_path: str) -> Image.Image:
    """
    Day 32+ Unified Channel Identity:
    Thin top color band + top-left mascot icon, leaving 80%+ center screen pure 3D gameplay.
    Does NOT put a huge game-title-only banner at 0.00s.
    """
    W, H = 1080, 1920
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Top thin unified brand bar (espresso + gold accent stripe)
    draw.rectangle((0, 0, W, 86), fill=(24, 14, 7, 232))
    draw.rectangle((0, 86, W, 92), fill=(245, 158, 11, 255))

    # Top-left unified mascot emblem (cute mini purin icon)
    mx, my = 56, 44
    draw.ellipse((mx - 28, my - 28, mx + 28, my + 28), fill=(254, 243, 199, 255), outline=(245, 158, 11, 255), width=3)
    draw.polygon([(mx - 15, my + 13), (mx + 15, my + 13), (mx + 11, my - 8), (mx - 11, my - 8)], fill=(251, 191, 36, 255))
    draw.polygon([(mx - 12, my - 5), (mx + 12, my - 5), (mx + 10, my - 13), (mx - 10, my - 13)], fill=(120, 53, 15, 255))

    f_brand = ImageFont.truetype(font_path, 26)
    f_sub = ImageFont.truetype(font_path, 22)
    draw.text((98, 16), "100日ゲーム制作", font=f_brand, fill=(253, 224, 71, 255))
    draw.text((98, 46), "DAY 32｜限界プリンタワー", font=f_sub, fill=(254, 243, 199, 235))

    # Bottom subtle gradient for high subtitle legibility
    for gy in range(1520, H, 2):
        alpha = int(155 * ((gy - 1520) / (H - 1520)) ** 1.35)
        draw.rectangle((0, gy, W, gy + 2), fill=(12, 8, 4, alpha))

    return layer


def draw_overlay(
    frame_img: Image.Image,
    t: float,
    total_dur: float,
    segments: list,
    font_path: str,
    fonts: dict,
    brand_layer: Image.Image,
) -> Image.Image:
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

    zoom = 1.0 + 0.012 * beat_pulse + 0.044 * impact_pulse
    if zoom > 1.003:
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(16 * blast_pulse * math.sin(t * 98.0))
        dy = int(16 * blast_pulse * math.cos(t * 82.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    if blast_pulse > 0.14:
        sh = int(13 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.055:
            flash = max(flash, (1.0 - dt_c / 0.055) ** 2.0 * 0.52)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.72)

    img = Image.alpha_composite(frame_img.convert("RGBA"), brand_layer)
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
                    draw.text((px, y), tx, font=font, fill=(14, 10, 6, 255), stroke_width=outer, stroke_fill=(14, 10, 6, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(14, 10, 6, 255))
                px += w

    # 0.00s HOOK (t=0.00 .. 1.95s): Question text on top of collapse action!
    if t < 1.95:
        spring_y = int(16 * math.exp(-t * 14.0) * math.cos(t * 22.0))
        draw_rich_line_autofit(
            W // 2,
            138 + spring_y,
            [("あと1個で", (255, 255, 255)), ("崩れる!?", (253, 224, 71))],
            "hook",
            78,
            outer=18,
            inner=7,
        )

    # Mid-video 2-choice question banner (Shot 3: 6.30s .. 9.80s)
    if 6.30 <= t < 9.80:
        age = t - 6.30
        sy = int(18 * math.exp(-age * 16.0) * math.cos(age * 24.0))
        draw_rich_line_autofit(
            W // 2,
            142 + sy,
            [("8段目、", (255, 255, 255)), ("耐える？ ", (74, 222, 128)), ("崩れる？", (251, 113, 133))],
            "hook",
            66,
            outer=16,
            inner=6,
        )

    # Subtitles at bottom safe area
    sub_lines, seg_start = [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, _, sub_lines = seg
            break
    if sub_lines:
        age = max(0.0, t - seg_start)
        spring_y = int(20 * math.exp(-age * 17.0) * math.cos(age * 24.0))
        base_y = 1525 if len(sub_lines) == 2 else 1570
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 74 + spring_y, line_tokens, "sub", 48, outer=14, inner=5)

    # Last 1.0s: Countdown badge ("100日まであと68日") + NEXT silhouette preview
    if t >= total_dur - 1.05:
        badge_txt = "100日まであと68日"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        draw.rounded_rectangle((46, 1735, int(46 + tw + 44), 1792), radius=20, fill=(24, 14, 7, 238), outline=(253, 224, 71, 255), width=3)
        draw.text((68, 1749), badge_txt, font=fonts["mini"], fill=(253, 224, 71, 255))

        # NEXT silhouette preview box (hints at Day 33 round object)
        nx0, ny0, nx1, ny1 = 760, 1700, 930, 1810
        draw.rounded_rectangle((nx0, ny0, nx1, ny1), radius=18, fill=(24, 14, 7, 238), outline=(255, 255, 255, 210), width=3)
        draw.text((nx0 + 16, ny0 + 10), "NEXT: ???", font=fonts["tiny"], fill=(254, 240, 138, 255))
        draw.ellipse((nx0 + 55, ny0 + 44, nx0 + 115, ny0 + 98), fill=(15, 23, 42, 255), outline=(253, 224, 71, 220), width=2)

    if t >= total_dur - 1.05:
        play_txt = "▶ 固定コメントから無料で遊べる"
        pw = draw.textlength(play_txt, font=fonts["mini"])
        bx0 = int((W - pw) / 2 - 26)
        bx1 = int((W + pw) / 2 + 26)
        draw.rounded_rectangle((bx0, 1830, bx1, 1886), radius=22, fill=(14, 10, 6, 242), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - pw) / 2, 1844), play_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(14, 10, 6, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))

    if flash > 0.02:
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(130 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


def _launch_chrome_cdp(worker_id: int, browser: str, port: int):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d32_w{worker_id}_")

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
    cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 2.0, "mobile": True})
    cdp.call("Page.enable")
    cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day32-pudding-tower/index.html?demo=1"})

    ready = False
    for _ in range(400):
        ready = cdp.eval_js("Boolean(window.__PUDDING_3D__ && typeof window.__PUDDING_3D__.advance === 'function')")
        if ready:
            break
        time.sleep(0.15)
    if not ready:
        cdp.close()
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: __PUDDING_3D__ not ready")

    return proc, profile_dir, cdp


def get_shot_events(scenario: str) -> tuple[dict, list[tuple[float, str]]]:
    if scenario == "s1_hook_collapse":
        # 0.00 - 2.60s: 6-tier tower teetering + 7th pudding dropped slightly off-center -> dramatic collapse into camera lens!
        setup = {
            "stageIdx": 1,
            "preStack": [
                {"flavor": "custard", "relX": 0.04, "relZ": 0.0},
                {"flavor": "berry", "relX": 0.05, "relZ": 0.0},
                {"flavor": "cream", "relX": 0.06, "relZ": 0.0},
                {"flavor": "matcha", "relX": 0.06, "relZ": 0.0},
                {"flavor": "mango", "relX": 0.07, "relZ": 0.0},
                {"flavor": "cream", "relX": 0.07, "relZ": 0.0, "wobbleX": 0.35},
            ],
            "nextFlavor": "jumbo",
            "cupX": 0.42,
        }
        events = [
            (0.18, "window.__PUDDING_3D__.dropNow();"),
            (0.45, "window.__PUDDING_3D__.triggerTeeter(1);"),
            (0.92, "window.__PUDDING_3D__.triggerCollapseDemo('ベチャァァッ!!');"),
        ]
    elif scenario == "s2_god_fit":
        # 2.60 - 6.00s (3.40s local): Redemption! Swaying tower stabilized by 0.04mm GOD FIT!
        setup = {
            "stageIdx": 0,
            "preStack": [
                {"flavor": "custard", "relX": -0.05, "relZ": 0.0, "wobbleX": -0.25},
                {"flavor": "cream", "relX": 0.08, "relZ": 0.0, "wobbleX": 0.30},
                {"flavor": "custard", "relX": 0.02, "relZ": 0.0, "wobbleX": 0.28},
            ],
            "nextFlavor": "cream",
            "cupX": -0.35,
        }
        events = [
            (0.15, "window.__PUDDING_3D__.setCup({cupX: 0.05});"),
            (0.50, "window.__PUDDING_3D__.dropNow();"),
            (1.25, "window.__PUDDING_3D__.triggerGodPopup('✨ GOD FIT! 0.04mm');"),
        ]
    elif scenario == "s3_8th_suspense":
        # 6.00 - 10.20s (4.20s local): Matcha/Ginza slippery 8th pudding teeters violently on edge!
        setup = {
            "stageIdx": 2,
            "preStack": [
                {"flavor": "custard", "relX": 0.0, "relZ": 0},
                {"flavor": "matcha", "relX": 0.05, "relZ": 0},
                {"flavor": "cream", "relX": -0.04, "relZ": 0},
                {"flavor": "matcha", "relX": 0.07, "relZ": 0},
                {"flavor": "berry", "relX": 0.05, "relZ": 0},
                {"flavor": "mango", "relX": 0.04, "relZ": 0},
                {"flavor": "matcha", "relX": 0.05, "relZ": 0, "wobbleX": 0.25},
            ],
            "nextFlavor": "rainbow",
            "cupX": -0.25,
        }
        events = [
            (0.40, "window.__PUDDING_3D__.setCup({cupX: 0.34});"),
            (1.05, "window.__PUDDING_3D__.dropNow();"),
            (2.20, "window.__PUDDING_3D__.triggerTeeter(1);"),
        ]
    else:
        # 10.20 - 14.40s (4.20s local): Stage 4 Ginza Champagne -> 9th jumbo pudding smashes champagne & camera!
        setup = {
            "stageIdx": 3,
            "preStack": [
                {"flavor": "custard", "relX": 0.02, "relZ": 0},
                {"flavor": "berry", "relX": 0.06, "relZ": 0},
                {"flavor": "matcha", "relX": 0.05, "relZ": 0},
                {"flavor": "mango", "relX": 0.06, "relZ": 0},
                {"flavor": "cream", "relX": 0.06, "relZ": 0},
                {"flavor": "rainbow", "relX": 0.06, "relZ": 0},
                {"flavor": "berry", "relX": 0.06, "relZ": 0},
                {"flavor": "mango", "relX": 0.05, "relZ": 0, "wobbleX": 0.38},
            ],
            "nextFlavor": "jumbo",
            "cupX": 0.44,
        }
        events = [
            (0.55, "window.__PUDDING_3D__.setCup({cupX: 0.62});"),
            (1.15, "window.__PUDDING_3D__.dropNow();"),
            (1.75, "window.__PUDDING_3D__.triggerTeeter(1);"),
            (2.05, "window.__PUDDING_3D__.triggerCollapseDemo('弁償 ¥600,000!!');"),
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
        "hook": ImageFont.truetype(font_path, 78),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
        "tiny": ImageFont.truetype(font_path, 22),
    }
    brand_layer = build_brand_top_layer(font_path)

    time.sleep(worker_id * 0.45)
    proc, profile_dir, cdp = _launch_chrome_cdp(worker_id, browser, port)
    try:
        cdp.eval_js(f"window.__PUDDING_3D__.setupDemoShot({json.dumps(setup)});")
        ev_idx = 0
        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            local_t = (f_idx - f_start) * dt_sec
            while ev_idx < len(events) and local_t >= events[ev_idx][0] - 1e-4:
                cdp.eval_js(events[ev_idx][1])
                ev_idx += 1
            if f_idx > f_start:
                cdp.eval_js(f"window.__PUDDING_3D__.advance({dt_sec:.6f});")

            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 95})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts, brand_layer)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=94)

        st = cdp.eval_js("window.__PUDDING_3D__.getState()")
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
        (0.05, 0.92, None, [
            [("プリンを", W), ("限界まで積んだ結果…", Y)],
        ]),
        (0.92, T_SHOT1_END, None, [
            [("カメラ直撃ベチャァｗ ", R), ("弁償 ¥120,000!!", Y)],
        ]),
        (T_SHOT1_END, 3.90, None, [
            [("長押し微調整で ", C), ("ど真ん中を狙え!!", W)],
        ]),
        (3.90, T_SHOT2_END, None, [
            [("0.04mm GOD FIT!! ", G), ("揺れ完全鎮静!!", Y)],
        ]),
        (T_SHOT2_END, 8.20, None, [
            [("黒蜜カラメルが滑る ", Y), ("魔の8段目…!!", R)],
        ]),
        (8.20, T_SHOT3_END, None, [
            [("グラグラ限界!! ", R), ("あなたはどっちだと思う？", Y)],
        ]),
        (T_SHOT3_END, 12.25, None, [
            [("銀座VIPで欲張りの ", C), ("9段目ジャンボ投下!!", W)],
        ]),
        (12.25, TOTAL_DUR + 0.1, None, [
            [("シャンパンごと全壊ｗ ", R), ("何段積めるか挑戦！", G)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY32_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 32 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    browser = find_browser()
    ffmpeg_bin = find_ffmpeg()
    font_path = find_jp_font()
    segments = build_segments()

    print(f"[Day 32 Shorts] FFmpeg : {ffmpeg_bin}", flush=True)
    print(f"[Day 32 Shorts] Browser: {browser}", flush=True)
    print(f"[Day 32 Shorts] Font   : {font_path}", flush=True)

    srv, port = start_static_server(ROOT)
    try:
        frames_dir = RENDER_CACHE_DIR / "final_frames"
        shutil.rmtree(frames_dir, ignore_errors=True)
        frames_dir.mkdir(parents=True, exist_ok=True)

        f_s1_end = int(round(T_SHOT1_END * FPS))
        f_s2_end = int(round(T_SHOT2_END * FPS))
        f_s3_end = int(round(T_SHOT3_END * FPS))

        chunks = [
            (0, "s1_hook_collapse", 0, f_s1_end),
            (1, "s2_god_fit", f_s1_end, f_s2_end),
            (2, "s3_8th_suspense", f_s2_end, f_s3_end),
            (3, "s4_vip_finale", f_s3_end, TOTAL_FRAMES),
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
        print("[Day 32 Shorts] Synthesizing BGM + SFX + Japanese VO (-14 LUFS)...", flush=True)
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day32_short.mp4"
        print(f"[Day 32 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...", flush=True)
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
        print(f"[Day 32 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
