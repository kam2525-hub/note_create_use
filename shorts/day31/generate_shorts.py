#!/usr/bin/env python3
"""
Day 31 YouTube Shorts (1080x1920 native, 60fps, 14.4s) — 限界カレーうどん (NO-SPLASH SLURP 3D)
4-shot high-retention vertical edit:
  - Shot 1 (0.00s - 2.60s): 0.00s Hook — Curry udon reckless slurp -> whip snaps -> lens & white shirt curry splat!
  - Shot 2 (2.60s - 6.30s): Curry Udon redemption — Pause & counter-steer -> clean 0-drop slurp!
  - Shot 3 (6.30s - 10.10s): Stage 4 Mapo Noodles x White Suit (¥280,000) -> Wait too long -> plop splat!
  - Shot 4 (10.10s - 14.40s): Stage 5 Squid Ink x Wedding Dress (¥1,200,000) -> Dodge & 0-drop GOD SLURP finale!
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

try:
    import numpy as np
except ImportError:
    np = None

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY31_SHORTS_DIR = ROOT / "shorts" / "day31"
OUT_DIR = DAY31_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY31_SHORTS_DIR / "render_cache"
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
T_SHOT2_END = 6.30
T_SHOT3_END = 10.10
T_SHOT4_END = 14.40

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
BEAT_PULSES = [0.00, 0.80, 1.60, 2.40, 3.20, 4.00, 4.80, 5.60, 6.40, 7.20, 8.00, 8.80, 9.60, 10.40, 11.20, 12.00, 12.80, 13.60]
IMPACT_PEAKS = [0.75, 1.25, 5.10, 7.80, 12.80]
BLAST_PEAKS = [1.25, 7.80]

NARRATION_CUES = [
    (0.05, "白シャツでカレーうどん攻めすぎて大惨事ｗ", "+20%", "+3Hz"),
    (2.66, "箸で揺れを相殺して0滴の神すすり！", "+20%", "+3Hz"),
    (6.36, "麺を止めすぎて丼にポチャンｗ 28万円弁償！", "+20%", "+3Hz"),
    (10.16, "最後は120万円の純白ドレスでイカスミに挑戦！", "+20%", "+3Hz"),
]

SFX_CUES = [
    (0.10, "slurp_zuzu", 1.05),
    (0.75, "micro_dodge", 1.00),
    (1.25, "curry_splat", 1.35),
    (2.85, "slurp_zuzu", 0.95),
    (4.20, "micro_dodge", 1.10),
    (5.10, "god_clear", 1.35),
    (6.55, "slurp_zuzu", 0.90),
    (7.80, "curry_splat", 1.40),
    (10.35, "slurp_zuzu", 1.00),
    (11.60, "micro_dodge", 1.15),
    (12.80, "god_clear", 1.42),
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
    if np is None:
        raise RuntimeError("numpy is required for audio synthesis.")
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
            sn = _fft_filter(_pink_noise(sn_len, seed=700 + i, tilt=0.4, sr=sr), sr, 1400.0, 7600.0) * np.exp(-st * 22.0) * 0.13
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
        if et == "slurp_zuzu":
            ln = int(0.85 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            mod = 0.55 + 0.45 * np.sin(2 * math.pi * 19.0 * lt)
            zuzu = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 11, tilt=0.5, sr=sr), sr, 850.0, 2900.0) * mod * 0.36
            add_sfx(t_ev, (zuzu * _smooth_env(ln, sr, 0.04, 0.08) * p).astype(np.float32))
        elif et == "micro_dodge":
            ln = int(0.18 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sig = np.sin(2 * math.pi * (980.0 + 520.0 * (lt / 0.18)) * lt) * np.exp(-lt * 14.0) * 0.25 * p
            add_sfx(t_ev, (sig * _smooth_env(ln, sr, 0.002, 0.02)).astype(np.float32))
        elif et == "curry_splat":
            ln = int(0.82 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sub = np.sin(2 * math.pi * np.cumsum(190.0 * np.exp(-lt * 14.0) + 42.0) / sr) * np.exp(-lt * 6.5) * 0.78
            splash = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 555, tilt=0.85, sr=sr), sr, 260.0, 4800.0) * np.exp(-lt * 4.8) * 0.62
            add_sfx(t_ev, ((sub + splash) * _smooth_env(ln, sr, 0.002, 0.08) * p).astype(np.float32))
        elif et == "god_clear":
            ln = int(0.70 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            drop = np.sin(2 * math.pi * np.cumsum(130.0 * np.exp(-lt * 10.0) + 46.0) / sr) * np.exp(-lt * 6.0) * 0.48
            add_sfx(t_ev, (drop * _smooth_env(ln, sr, 0.003, 0.08) * p).astype(np.float32))
            for ni, nf in enumerate([523.25, 659.25, 783.99, 1046.50, 1318.51]):
                cn = int(0.42 * sr)
                ct = np.arange(cn, dtype=np.float32) / sr
                sig = (np.sin(2 * math.pi * nf * ct) + 0.3 * np.sin(2 * math.pi * nf * 2 * ct)) * np.exp(-ct * 6.5) * 0.22 * p
                add_sfx(t_ev + 0.02 + ni * 0.042, (sig * _smooth_env(cn, sr, 0.003, 0.04)).astype(np.float32))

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

    mix_l = bgm_l * 0.92 * duck_bgm + sfx_l * 0.92 + voice * 1.15
    mix_r = bgm_r * 0.92 * duck_bgm + sfx_r * 0.92 + voice * 1.15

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


def build_static_top_layer(title_font: ImageFont.FreeTypeFont) -> Image.Image:
    W, H = 1080, 1920
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for gy in range(0, 290, 2):
        alpha = int(172 * (1.0 - gy / 290.0) ** 1.3)
        draw.rectangle((0, gy, W, gy + 2), fill=(12, 8, 4, alpha))
    for gy in range(1480, H, 2):
        alpha = int(145 * ((gy - 1480) / (H - 1480)) ** 1.4)
        draw.rectangle((0, gy, W, gy + 2), fill=(12, 8, 4, alpha))

    tokens = [("限界", (254, 224, 71)), ("カレーうどん", (255, 255, 255))]
    widths = [draw.textlength(tx, font=title_font) for tx, _ in tokens]
    cur_x = W // 2 - sum(widths) / 2.0
    y = 114
    outer, inner = 20, 7
    for pass_i in range(3):
        px = cur_x
        for (tx, col), w in zip(tokens, widths):
            if pass_i == 0:
                draw.text((px + 5, y + 7), tx, font=title_font, fill=(0, 0, 0, 235), stroke_width=outer + 3, stroke_fill=(0, 0, 0, 220))
            elif pass_i == 1:
                draw.text((px, y), tx, font=title_font, fill=(14, 10, 6, 255), stroke_width=outer, stroke_fill=(14, 10, 6, 255))
            else:
                draw.text((px, y), tx, font=title_font, fill=(*col, 255), stroke_width=inner, stroke_fill=(14, 10, 6, 255))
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

    zoom = 1.0 + 0.012 * beat_pulse + 0.042 * impact_pulse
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
            flash = max(flash, (1.0 - dt_c / 0.055) ** 2.0 * 0.56)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.76)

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
                    draw.text((px, y), tx, font=font, fill=(14, 10, 6, 255), stroke_width=outer, stroke_fill=(14, 10, 6, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(14, 10, 6, 255))
                px += w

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
        draw.rounded_rectangle((bx0, 1834, bx1, 1890), radius=24, fill=(14, 10, 6, 240), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - tw) / 2, 1848), badge_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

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
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d31_w{worker_id}_")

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
    cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day31-curry-udon/index.html?demo=1"})

    ready = False
    for _ in range(400):
        ready = cdp.eval_js("Boolean(window.__SLURP_3D__ && typeof window.__SLURP_3D__.advance === 'function')")
        if ready:
            break
        time.sleep(0.15)
    if not ready:
        cdp.close()
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: __SLURP_3D__ not ready")

    return proc, profile_dir, cdp


def get_shot_events(scenario: str) -> tuple[dict, list[tuple[float, str]]]:
    if scenario == "s1_curry_hook":
        # 0.00 - 2.60s: Curry Udon (stageIdx=1) reckless slurp -> whip snaps -> lens & white shirt splat!
        setup = {"stageIdx": 1, "progress": 0.42, "whip": 0.48, "hold": True, "chopX": 0.0}
        events = [
            (0.45, "window.__SLURP_3D__.setControl({whip: 0.78}); window.__SLURP_3D__.triggerDropletBurst(6);"),
            (0.85, "window.__SLURP_3D__.setControl({whip: 0.92, chopX: 0.14});"),
            (1.25, "window.__SLURP_3D__.triggerSplatDemo('ビチャァァァッ!!');"),
        ]
    elif scenario == "s2_curry_god":
        # 2.60 - 6.30s (3.70s local): Curry Udon smooth pause + chopstick counter-steer -> 0-drop GOD SLURP!
        setup = {"stageIdx": 1, "progress": 0.30, "whip": 0.25, "hold": True, "chopX": -0.18}
        events = [
            (0.70, "window.__SLURP_3D__.setControl({hold: false, chopX: 0.22});"),
            (1.25, "window.__SLURP_3D__.setControl({hold: true, chopX: -0.24, whip: 0.35});"),
            (2.05, "window.__SLURP_3D__.setControl({chopX: 0.18, whip: 0.22});"),
            (2.50, "window.__SLURP_3D__.triggerGodClearDemo('0滴 GOD SLURP!!');"),
        ]
    elif scenario == "s3_mapo_plop":
        # 6.30 - 10.10s (3.80s local): Mapo Noodles x White Suit (stageIdx=3) -> paused too long -> plop splat!
        setup = {"stageIdx": 3, "progress": 0.28, "whip": 0.22, "hold": True, "chopX": 0.0}
        events = [
            (0.45, "window.__SLURP_3D__.setControl({hold: false});"),
            (1.50, "window.__SLURP_3D__.triggerSplatDemo('ポチャン落下!!');"),
        ]
    else:
        # 10.10 - 14.40s (4.30s local): Squid Ink x ¥1,200,000 Wedding Dress (stageIdx=4) -> counter-steer & clear!
        setup = {"stageIdx": 4, "progress": 0.26, "whip": 0.30, "hold": True, "chopX": 0.22}
        events = [
            (0.85, "window.__SLURP_3D__.setControl({chopX: -0.28, whip: 0.52});"),
            (1.55, "window.__SLURP_3D__.setControl({hold: false, chopX: 0.20});"),
            (2.15, "window.__SLURP_3D__.setControl({hold: true, chopX: -0.10, whip: 0.25});"),
            (2.70, "window.__SLURP_3D__.triggerGodClearDemo('¥1,200,000 死守!!');"),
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
        "title": ImageFont.truetype(font_path, 96),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
    }
    top_layer = build_static_top_layer(fonts["title"])

    time.sleep(worker_id * 0.45)
    proc, profile_dir, cdp = _launch_chrome_cdp(worker_id, browser, port)
    try:
        cdp.eval_js(f"window.__SLURP_3D__.setupDemoShot({json.dumps(setup)});")
        ev_idx = 0
        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            local_t = (f_idx - f_start) * dt_sec
            while ev_idx < len(events) and local_t >= events[ev_idx][0] - 1e-4:
                cdp.eval_js(events[ev_idx][1])
                ev_idx += 1
            if f_idx > f_start:
                cdp.eval_js(f"window.__SLURP_3D__.advance({dt_sec:.6f});")

            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 95})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, fonts, top_layer)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=94)

        st = cdp.eval_js("window.__SLURP_3D__.getState()")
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
        (0.35, 1.25, None, [
            [("白シャツで ", W), ("カレーうどん全速すすり…", Y)],
        ]),
        (1.25, T_SHOT1_END, None, [
            [("ムチ暴発ビチャァｗ ", R), ("弁償 ¥18,000!!", Y)],
        ]),
        (T_SHOT1_END, 5.05, None, [
            [("離して鎮静＆箸で相殺!! ", Y), ("揺れを止めろ!!", W)],
        ]),
        (5.05, T_SHOT2_END, None, [
            [("0滴 GOD SLURP!! ", G), ("白シャツ無傷完食!!", Y)],
        ]),
        (T_SHOT2_END, 7.80, None, [
            [("高級白スーツで ", W), ("激辛麻婆麺を止めすぎ…", R)],
        ]),
        (7.80, T_SHOT3_END, None, [
            [("ポチャン落下で大噴射ｗ ", R), ("弁償 ¥280,000!!", Y)],
        ]),
        (T_SHOT3_END, 12.75, None, [
            [("¥1,200,000 純白ドレスで ", C), ("イカスミ極限挑戦!!", W)],
        ]),
        (12.75, TOTAL_DUR + 0.1, None, [
            [("0滴完全防衛!! ", Y), ("君は何円守れる？", G)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY31_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 31 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    args = parser.parse_args()

    browser = find_browser()
    ffmpeg_bin = find_ffmpeg()
    font_path = find_jp_font()
    segments = build_segments()

    print(f"[Day 31 Shorts] FFmpeg : {ffmpeg_bin}", flush=True)
    print(f"[Day 31 Shorts] Browser: {browser}", flush=True)
    print(f"[Day 31 Shorts] Font   : {font_path}", flush=True)

    srv, port = start_static_server(ROOT)
    try:
        frames_dir = RENDER_CACHE_DIR / "final_frames"
        shutil.rmtree(frames_dir, ignore_errors=True)
        frames_dir.mkdir(parents=True, exist_ok=True)

        f_s1_end = int(round(T_SHOT1_END * FPS))
        f_s2_end = int(round(T_SHOT2_END * FPS))
        f_s3_end = int(round(T_SHOT3_END * FPS))

        chunks = [
            (0, "s1_curry_hook", 0, f_s1_end),
            (1, "s2_curry_god", f_s1_end, f_s2_end),
            (2, "s3_mapo_plop", f_s2_end, f_s3_end),
            (3, "s4_squid_finale", f_s3_end, TOTAL_FRAMES),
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
        print("[Day 31 Shorts] Synthesizing BGM + SFX + Japanese VO (-14 LUFS)...", flush=True)
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin)

        out_mp4 = OUT_DIR / "day31_short.mp4"
        print(f"[Day 31 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...", flush=True)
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
        print(f"[Day 31 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
