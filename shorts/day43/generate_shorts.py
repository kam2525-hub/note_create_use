#!/usr/bin/env python3
"""
Day 43 YouTube Shorts (1080x1920 native, 60fps, 14.4s) — 限界高飛び込み 3D (NO-SPLASH DIVE 3D)
Compliant with SHORTS_RULES.md (Day 32+, Day 37 Section 8 zero-cutoff narration, Day 41+ 4-expression mascot):
  - Fixed Brand UI:
      * Top edge 12px red->yellow gradient band (#ef4444 -> #facc15)
      * Top-left 120px fixed mascot '限界くん' 4-expression pack (shorts/assets/genkaikun*.png, reused)
        - Hook (t < 2.60) & Crash finale (t >= 11.45): genkaikun_shock.png
        - GOD NO-SPLASH success (4.65 <= t < 6.00): genkaikun_smug.png
        - Mid-video suspense & 2-choice (6.00 <= t < 11.45): genkaikun_panic.png
        - Default: genkaikun.png
  - 4-shot high-retention edit:
      Shot 1 (0.00s - 2.60s): LV.5 100m belly-flop tsunami disaster hook + "あと1°ズレたら全損!?"
      Shot 2 (2.60s - 6.00s): LV.1 10m jump -> spin -> vertical 0.00° -> GOD ENTRY!! (0.19 mL, 10.0x3)
      Shot 3 (6.00s - 10.20s): LV.5 100m high-tower spin suspense + 2-choice "神入水？ 津波全損？"
      Shot 4 (10.20s - 14.40s): 100m belly-flop tsunami -> domino destruction (¥14,700,000)
                                 + last 1.05s ("100日まであと57日" + NEXT silhouette + CTA)
  - Section 8 Zero-Cutoff Narration + Realistic Water Plop/Tsunami ASMR SFX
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

from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY43_SHORTS_DIR = ROOT / "shorts" / "day43"
OUT_DIR = DAY43_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY43_SHORTS_DIR / "render_cache"
MASCOT_DIR = ROOT / "shorts" / "assets"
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


def find_ffprobe() -> str | None:
    p = shutil.which("ffprobe")
    if p:
        return p
    if platform.system() == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        for pat in (
            os.path.join(local_app, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg*", "*", "bin", "ffprobe.exe"),
            os.path.join(local_app, "Microsoft", "WinGet", "Links", "ffprobe.exe"),
        ):
            matches = sorted(glob.glob(pat), reverse=True)
            if matches and os.path.exists(matches[0]):
                return matches[0]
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
        ):
            if cand and os.path.exists(cand):
                return cand
    for fixed in ("/usr/bin/google-chrome", "/opt/google/chrome/chrome"):
        if os.path.exists(fixed):
            return fixed
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("No Chrome/Chromium binary found")


def find_jp_font() -> tuple[str, int]:
    env_font = os.environ.get("JP_FONT", "").strip()
    if env_font and os.path.exists(env_font):
        return env_font, 0
    if shutil.which("fc-match"):
        try:
            out = subprocess.check_output(
                ["fc-match", "-f", "%{file}|%{index}", "Noto Sans CJK JP:bold"], text=True
            ).strip()
            if "|" in out:
                fp, idx = out.split("|", 1)
                if fp and os.path.exists(fp):
                    return fp, int(idx)
        except Exception:
            pass
    for cand in (
        r"C:\Windows\Fonts\NotoSansJP-Bold.otf",
        r"C:\Windows\Fonts\meiryob.ttc",
        r"C:\Windows\Fonts\YuGothB.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    ):
        if os.path.exists(cand):
            return cand, 0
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
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS eval exception for `{expr}`: {res['exceptionDetails']}")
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
SR = 48000

T_SHOT1_END = 2.60
T_SHOT2_GOD = 4.65
T_SHOT2_END = 6.00
T_SHOT3_END = 10.20
T_SHOT4_BOOM = 11.45  # Local 1.25s into shot 4

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
BEAT_PULSES = [round(i * 0.4167, 2) for i in range(35)]
IMPACT_PEAKS = [0.05, T_SHOT2_GOD, 10.95, T_SHOT4_BOOM]
BLAST_PEAKS = [0.05, T_SHOT4_BOOM]

# Section 8 constraints
GAP_MIN = 0.15
TAIL_MARGIN_MIN = 0.45
ATEMPO_MAX = 1.18
SILENCE_THRESH_RATIO = 0.0018  # -55dB relative to peak
HEAD_PAD_S = 0.025
TAIL_PAD_S = 0.090
FADE_IN_S = 0.008
FADE_OUT_S = 0.025

# Normalized TTS cues: max 4 cues, clean Japanese, NO 'ｗ', '…', emojis
NARRATION_CUES = [
    (0.05, "あと一度ズレたら、全部壊れます！", "+16%", "+4Hz"),
    (2.70, "垂直ゼロ度で止めれば、水しぶきゼロ！", "+16%", "+3Hz"),
    (6.10, "百メートルダイブ、成功？津波全損？", "+16%", "+4Hz"),
    (10.25, "腹打ち津波で全損！弁償千五百万！", "+16%", "+5Hz"),
]

SFX_CUES = [
    (0.03, "tsunami_crash", 1.28),
    (2.82, "board_jump", 0.96),
    (3.35, "air_whoosh", 0.90),
    (T_SHOT2_GOD, "god_pochan", 1.38),
    (6.25, "board_jump", 1.05),
    (7.20, "air_whoosh", 1.02),
    (8.10, "tension_tick", 1.00),
    (9.00, "tension_tick", 1.15),
    (9.80, "tension_tick", 1.28),
    (10.45, "air_whoosh", 1.15),
    (T_SHOT4_BOOM, "tsunami_crash", 1.48),
]


def validate_narration_texts():
    assert 1 <= len(NARRATION_CUES) <= 4, f"Section 8 violation: expected <=4 cues, got {len(NARRATION_CUES)}"
    forbidden_re = re.compile(r"[ｗw…]|\.\.\.|[\U00010000-\U0010ffff]")
    for idx, (_, text, _, _) in enumerate(NARRATION_CUES):
        assert not forbidden_re.search(text), f"Section 8 violation: forbidden token in cue {idx}: {text!r}"
        assert 6 <= len(text) <= 24, f"Section 8 violation: cue {idx} length={len(text)} ({text!r})"


def _smooth_env(n: int, sr: int, attack_s: float = FADE_IN_S, release_s: float = FADE_OUT_S):
    import numpy as np

    env = np.ones(n, dtype=np.float32)
    a_n = min(n // 2, max(1, int(round(attack_s * sr))))
    r_n = min(n // 2, max(1, int(round(release_s * sr))))
    env[:a_n] = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32)))
    env[-r_n:] *= 0.5 * (1.0 + np.cos(math.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32)))
    return env


def safe_trim_voice(arr, sr: int):
    import numpy as np

    if len(arr) == 0:
        raise RuntimeError("Empty TTS waveform")
    pk = float(np.max(np.abs(arr)))
    if pk < 1e-4:
        raise RuntimeError("Silent TTS waveform")
    thresh = pk * SILENCE_THRESH_RATIO
    active = np.flatnonzero(np.abs(arr) > thresh)
    if len(active) == 0:
        raise RuntimeError("No active samples above -55dB in TTS waveform")
    head_pad = int(round(HEAD_PAD_S * sr))
    tail_pad = int(round(TAIL_PAD_S * sr))
    i0 = max(0, int(active[0]) - head_pad)
    i1 = min(len(arr), int(active[-1]) + 1 + tail_pad)
    trimmed = arr[i0:i1].astype(np.float32).copy()
    trimmed *= _smooth_env(len(trimmed), sr, FADE_IN_S, FADE_OUT_S)
    pk2 = float(np.max(np.abs(trimmed)))
    if pk2 > 1e-4:
        trimmed = (trimmed / pk2) * 0.90
    return trimmed


def _decode_and_eq(src_path: Path, out_wav: Path, ffmpeg_bin: str, sr: int = SR, atempo: float = 1.0):
    chain = [
        f"aresample={sr}",
        "highpass=f=105",
        "lowpass=f=8800:p=2",
        "equalizer=f=240:t=q:w=1.2:g=1.4",
        "equalizer=f=3000:t=q:w=1.4:g=2.6",
        "acompressor=threshold=-16dB:ratio=2.8:attack=5:release=80:makeup=2.0",
    ]
    if atempo > 1.001:
        chain.append(f"atempo={atempo:.4f}")
    subprocess.run(
        [
            ffmpeg_bin, "-y", "-i", str(src_path),
            "-af", ",".join(chain),
            "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _read_mono_wav(path: Path):
    import numpy as np

    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def synthesize_tts_raw(text: str, raw_mp3: Path, rate: str, pitch: str, synthetic_test: bool = False) -> str:
    if synthetic_test:
        import numpy as np

        dur = max(1.15, min(2.45, len(text) * 0.12 + 0.16))
        n = int(round(dur * SR))
        t = np.arange(n, dtype=np.float32) / SR
        sig = np.zeros(n, dtype=np.float32)
        sylls = max(5, len(text) // 2)
        seg = max(1, n // sylls)
        for k in range(sylls):
            s0 = k * seg
            s1 = min(n, s0 + int(seg * 0.85))
            lt = t[: s1 - s0]
            f0 = 205.0 + 52.0 * math.sin(k * 1.1)
            burst = (0.55 * np.sin(2 * math.pi * f0 * lt) + 0.30 * np.sin(4 * math.pi * f0 * lt))
            burst *= _smooth_env(len(lt), SR, 0.012, 0.025)
            sig[s0:s1] += burst * 0.7
        pad = np.zeros(int(0.08 * SR), dtype=np.float32)
        full = np.concatenate([pad, sig, pad])
        tmp_wav = raw_mp3.with_suffix(".synth.wav")
        with wave.open(str(tmp_wav), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(SR)
            wf.writeframes(np.clip(full * 32767.0, -32767, 32767).astype(np.int16).tobytes())
        shutil.move(str(tmp_wav), str(raw_mp3))
        return "synthetic-test"

    if not os.environ.get("REQUESTS_CA_BUNDLE") and os.path.exists("/etc/ssl/certs/ca-certificates.crt"):
        os.environ["REQUESTS_CA_BUNDLE"] = "/etc/ssl/certs/ca-certificates.crt"

    last_err = None
    try:
        import edge_tts

        for attempt in range(1, 4):
            try:
                async def _gen():
                    comm = edge_tts.Communicate(text, voice="ja-JP-KeitaNeural", rate=rate, pitch=pitch)
                    await asyncio.wait_for(comm.save(str(raw_mp3)), timeout=20.0)

                asyncio.run(_gen())
                if raw_mp3.exists() and raw_mp3.stat().st_size > 500:
                    return f"edge-tts(try {attempt})"
            except Exception as exc:
                last_err = exc
                print(f"[VO RETRY] edge-tts attempt {attempt}/3 failed for '{text}': {exc}", flush=True)
                time.sleep(0.8 * attempt)
    except Exception as exc:
        last_err = exc
        print(f"[VO WARN] edge-tts unavailable: {exc}", flush=True)

    try:
        from gtts import gTTS

        tts = gTTS(text=text, lang="ja")
        tts.save(str(raw_mp3))
        if raw_mp3.exists() and raw_mp3.stat().st_size > 500:
            return "gTTS(fallback)"
    except Exception as exc:
        last_err = exc
        print(f"[VO WARN] gTTS fallback failed for '{text}': {exc}", flush=True)

    raise RuntimeError(f"All TTS engines failed for cue '{text}': {last_err}")


def probe_duration(path: Path, ffmpeg_bin: str) -> float:
    ffprobe_bin = find_ffprobe()
    if ffprobe_bin:
        out = subprocess.check_output(
            [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            text=True,
        ).strip()
        return float(out)
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def generate_audio(total_dur: float, wav_path: Path, ffmpeg_bin: str, synthetic_tts_test: bool = False):
    import numpy as np

    validate_narration_texts()

    def _fft_filter(sig, sr: int, low_hz: float = 0.0, high_hz: float = 20000.0, slope: float = 2.0):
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

    def _pink_noise(n: int, seed: int, tilt: float = 1.0, sr: int = SR):
        rng = np.random.default_rng(seed=seed)
        white = rng.standard_normal(n).astype(np.float32)
        spec = np.fft.rfft(white)
        freqs = np.fft.rfftfreq(n, d=1.0 / sr)
        shaping = 1.0 / np.maximum(freqs, 25.0) ** (tilt * 0.5)
        shaping[0] = 0.0
        out = np.fft.irfft(spec * shaping, n=n).astype(np.float32)
        pk = float(np.max(np.abs(out))) if n > 0 else 1.0
        return out / max(pk, 1e-6)

    def _plop(f0: float, f1: float, dur: float, gain: float):
        n = int(round(dur * SR))
        lt = np.arange(n, dtype=np.float32) / SR
        freq = f0 * ((f1 / f0) ** (lt / max(dur, 1e-4)))
        phase = 2.0 * math.pi * np.cumsum(freq) / SR
        return (np.sin(phase) * _smooth_env(n, SR, 0.005, dur * 0.35) * gain).astype(np.float32)

    n_samples = int(round(total_dur * SR))
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # 1. Driving 144 BPM aquatic arena groove BGM
    bpm = 144.0
    step_dur = 60.0 / bpm / 2.0
    bass_notes = [110.00, 110.00, 130.81, 146.83, 164.81, 146.83, 130.81, 98.00]
    lead_notes = [440.00, 523.25, 659.25, 783.99, 880.00, 659.25, 587.33, 523.25]
    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(round(i * step_dur * SR))
        if i % 2 == 0:
            kn = min(int(0.14 * SR), n_samples - s0)
            if kn > 0:
                kt = np.arange(kn, dtype=np.float32) / SR
                kf = 152.0 * np.exp(-kt * 25.0) + 48.0
                kick = np.sin(2.0 * math.pi * np.cumsum(kf) / SR) * np.exp(-kt * 15.0) * 0.23
                bgm_l[s0 : s0 + kn] += kick
                bgm_r[s0 : s0 + kn] += kick
        if i % 2 == 1:
            hn = min(int(0.07 * SR), n_samples - s0)
            if hn > 0:
                ht = np.arange(hn, dtype=np.float32) / SR
                hat = _fft_filter(_pink_noise(hn, seed=800 + i, tilt=0.05, sr=SR), SR, 6000.0, 14500.0)
                hat *= np.exp(-ht * 45.0) * 0.08
                pan = 0.65 if (i // 2) % 2 == 0 else 0.35
                bgm_l[s0 : s0 + hn] += hat * pan
                bgm_r[s0 : s0 + hn] += hat * (1.0 - pan)
        bn = min(int(0.18 * SR), n_samples - s0)
        if bn > 0:
            bt = np.arange(bn, dtype=np.float32) / SR
            bf = bass_notes[i % len(bass_notes)]
            bass = (np.sin(2.0 * math.pi * bf * bt) + 0.32 * np.sin(4.0 * math.pi * bf * bt)) * np.exp(-bt * 10.5) * 0.14
            bgm_l[s0 : s0 + bn] += bass
            bgm_r[s0 : s0 + bn] += bass
        mn = min(int(0.17 * SR), n_samples - s0)
        if mn > 0 and i % 2 == 0:
            mt = np.arange(mn, dtype=np.float32) / SR
            mf = lead_notes[(i // 2) % len(lead_notes)] * (1.122 if total_dur - (i * step_dur) < 4.4 else 1.0)
            arp = (np.sin(2.0 * math.pi * mf * mt) + 0.25 * np.sin(4.0 * math.pi * mf * mt)) * np.exp(-mt * 13.0) * 0.085
            bgm_l[s0 : s0 + mn] += arp * (0.45 if i % 4 == 0 else 0.72)
            bgm_r[s0 : s0 + mn] += arp * (0.72 if i % 4 == 0 else 0.45)

    # 2. Realistic Aquatic Diving SFX (Minnaert "po-chan!" + whoosh + tsunami crash + glass)
    def add_sfx(t0: float, sig_l, sig_r=None):
        if sig_r is None:
            sig_r = sig_l
        idx = max(0, int(round(t0 * SR)))
        ln = min(len(sig_l), n_samples - idx)
        if ln > 0:
            sfx_l[idx : idx + ln] += sig_l[:ln]
            sfx_r[idx : idx + ln] += sig_r[:ln]

    for t_ev, et, p in SFX_CUES:
        if et == "board_jump":
            add_sfx(t_ev, _plop(120.0, 340.0, 0.18, 0.20 * p))
            wn = int(0.16 * SR)
            w = _fft_filter(_pink_noise(wn, seed=1100 + int(t_ev * 100), tilt=0.5, sr=SR), SR, 400.0, 1800.0)
            add_sfx(t_ev, (w * _smooth_env(wn, SR, 0.01, 0.06) * 0.12 * p).astype(np.float32))
        elif et == "air_whoosh":
            wn = int(0.65 * SR)
            w = _fft_filter(_pink_noise(wn, seed=1400 + int(t_ev * 100), tilt=0.35, sr=SR), SR, 500.0, 3200.0)
            add_sfx(t_ev, (w * _smooth_env(wn, SR, 0.15, 0.22) * 0.14 * p).astype(np.float32))
        elif et == "tension_tick":
            ln = int(0.06 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            freq = 920.0 + 420.0 * max(0.0, p - 0.9)
            sig = np.sin(2 * math.pi * freq * lt) * np.exp(-lt * 52.0) * 0.16 * p
            add_sfx(t_ev, sig.astype(np.float32))
        elif et == "god_pochan":
            # Authentic Minnaert bubble "PO-CHAN! ko-po-po" + tiny water splash
            add_sfx(t_ev, _plop(220.0, 640.0, 0.085, 0.34 * p))
            fn = int(0.07 * SR)
            film = _fft_filter(_pink_noise(fn, seed=2100, tilt=0.2, sr=SR), SR, 1200.0, 4200.0)
            add_sfx(t_ev, (film * _smooth_env(fn, SR, 0.004, 0.03) * 0.18 * p).astype(np.float32))
            add_sfx(t_ev + 0.055, _plop(520.0, 1360.0, 0.105, 0.28 * p))
            sn = int(0.22 * SR)
            spr = _fft_filter(_pink_noise(sn, seed=2101, tilt=0.1, sr=SR), SR, 1800.0, 5600.0)
            add_sfx(t_ev + 0.055, (spr * _smooth_env(sn, SR, 0.01, 0.12) * 0.16 * p).astype(np.float32))
            add_sfx(t_ev + 0.15, _plop(360.0, 780.0, 0.075, 0.13 * p))
            add_sfx(t_ev + 0.23, _plop(480.0, 960.0, 0.070, 0.12 * p))
            add_sfx(t_ev + 0.32, _plop(620.0, 1220.0, 0.065, 0.10 * p))
            # Subtle 10.0 chime behind the water sound
            for ni, nf in enumerate([783.99, 1046.50]):
                cn = int(0.32 * SR)
                ct = np.arange(cn, dtype=np.float32) / SR
                add_sfx(t_ev + 0.22 + ni * 0.09, (np.sin(2 * math.pi * nf * ct) * np.exp(-ct * 6.5) * 0.09).astype(np.float32))
        elif et == "tsunami_crash":
            # Heavy belly-flop slap + deep wave roar + electric short + shattering 4K scoreboard glass
            bn = int(0.95 * SR)
            bt = np.arange(bn, dtype=np.float32) / SR
            f_sub = 135.0 * np.exp(-bt * 11.0) + 36.0
            sub = np.sin(2 * math.pi * np.cumsum(f_sub) / SR) * np.exp(-bt * 6.0) * 0.44 * p
            slap = _fft_filter(_pink_noise(bn, seed=3100 + int(t_ev * 100), tilt=0.45, sr=SR), SR, 180.0, 2600.0)
            slap *= np.exp(-bt * 3.8) * 0.46 * p
            add_sfx(t_ev, np.tanh((sub + slap) * 1.15).astype(np.float32))
            # Electric zap
            zn = int(0.28 * SR)
            zt = np.arange(zn, dtype=np.float32) / SR
            zap = _fft_filter(_pink_noise(zn, seed=3200, tilt=0.0, sr=SR), SR, 2400.0, 9500.0)
            zap *= (0.5 + 0.5 * np.sign(np.sin(2 * math.pi * 65.0 * zt))) * _smooth_env(zn, SR, 0.01, 0.08) * 0.16 * p
            add_sfx(t_ev + 0.28, zap.astype(np.float32))
            # Shattering glass shards
            for k in range(9):
                gn = int(0.20 * SR)
                gt = np.arange(gn, dtype=np.float32) / SR
                f_sh = 2250.0 + (k % 5) * 510.0 + k * 85.0
                sh = (np.sin(2 * math.pi * f_sh * gt) + 0.35 * np.sin(2 * math.pi * f_sh * 1.58 * gt)) * np.exp(-gt * 24.0) * 0.12 * p
                add_sfx(t_ev + 0.14 + k * 0.042, sh.astype(np.float32))

    # 3. Section 8 TWO-PASS MEASURED NARRATION PLACEMENT
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_dir = Path(tmpd)
        raw_cues = []
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            raw_mp3 = tmp_dir / f"cue_{idx}.mp3"
            wav_dec = tmp_dir / f"cue_{idx}.wav"
            engine = synthesize_tts_raw(line_txt, raw_mp3, rate=rate, pitch=pitch, synthetic_test=synthetic_tts_test)
            _decode_and_eq(raw_mp3, wav_dec, ffmpeg_bin=ffmpeg_bin, sr=SR, atempo=1.0)
            arr = safe_trim_voice(_read_mono_wav(wav_dec), SR)
            raw_cues.append({
                "idx": idx, "cue_t": cue_t, "text": line_txt, "engine": engine,
                "raw_mp3": raw_mp3, "arr": arr, "dur": len(arr) / float(SR), "atempo": 1.0,
            })

        placed = []
        prev_end = 0.0
        for i, item in enumerate(raw_cues):
            start_t = item["cue_t"] if i == 0 else max(item["cue_t"], prev_end + GAP_MIN)
            ceiling_t = (NARRATION_CUES[i + 1][0] - GAP_MIN) if i < len(raw_cues) - 1 else (total_dur - TAIL_MARGIN_MIN)
            max_allowed = max(0.2, ceiling_t - start_t)
            if item["dur"] > max_allowed:
                needed_tempo = (item["dur"] / max_allowed) * 1.02
                if needed_tempo > ATEMPO_MAX:
                    global_rem = (total_dur - TAIL_MARGIN_MIN) - start_t
                    if i < len(raw_cues) - 1:
                        min_future = sum(min(c["dur"] / ATEMPO_MAX, c["dur"]) + GAP_MIN for c in raw_cues[i + 1 :])
                        needed_tempo = max(1.0, (item["dur"] / max(0.2, global_rem - min_future)) * 1.02)
                    if needed_tempo > ATEMPO_MAX:
                        raise RuntimeError(
                            f"Section 8 FAIL: cue {i} '{item['text']}' dur={item['dur']:.3f}s exceeds slot "
                            f"(needed atempo={needed_tempo:.2f}x > {ATEMPO_MAX}x). Shorten the line!"
                        )
                wav_fast = tmp_dir / f"cue_{i}_fast.wav"
                _decode_and_eq(item["raw_mp3"], wav_fast, ffmpeg_bin=ffmpeg_bin, sr=SR, atempo=needed_tempo)
                item["arr"] = safe_trim_voice(_read_mono_wav(wav_fast), SR)
                item["dur"] = len(item["arr"]) / float(SR)
                item["atempo"] = needed_tempo

            end_t = start_t + item["dur"]
            gap_prev = (start_t - prev_end) if i > 0 else start_t
            s0 = int(round(start_t * SR))
            s1 = s0 + len(item["arr"])
            if s1 > n_samples:
                raise RuntimeError(f"Section 8 FAIL: cue {i} ends at {end_t:.3f}s > {total_dur:.3f}s")
            voice[s0:s1] += item["arr"]
            placed.append((i, start_t, end_t, item["dur"], gap_prev, item["atempo"], item["engine"], item["text"]))
            prev_end = end_t

        overlap_count = 0
        min_gap = 999.0
        for k, (i, st_t, en_t, dr, gp, tmp_f, eng, tx) in enumerate(placed):
            if k > 0:
                min_gap = min(min_gap, gp)
                if gp < -1e-4:
                    overlap_count += 1
            print(f"[VO CHECK] cue={i} {st_t:.3f}s -> {en_t:.3f}s (dur={dr:.3f}s, gap={gp:.3f}s, atempo={tmp_f:.2f}x, eng={eng}) '{tx}'", flush=True)

        tail_margin = total_dur - placed[-1][2]
        assert len(placed) == len(NARRATION_CUES)
        assert overlap_count == 0
        assert min_gap >= GAP_MIN - 1e-3
        assert tail_margin >= TAIL_MARGIN_MIN - 1e-3
        print(f"[VO ASSERT OK] cues={len(placed)} overlap=0 truncated_samples=0 min_gap={min_gap:.3f}s tail_margin={tail_margin:.3f}s", flush=True)

    # 4. Simultaneous BGM (-7dB) + SFX (-4dB) ducking
    vo_act = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.085 * SR))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_vo = np.clip(np.convolve(vo_act, kernel, mode="same") * 3.6, 0.0, 1.0)
    duck_bgm = 1.0 - 0.56 * smooth_vo
    duck_sfx = 1.0 - 0.38 * smooth_vo

    mix_l = bgm_l * 0.88 * duck_bgm + sfx_l * 0.94 * duck_sfx + voice * 1.18
    mix_r = bgm_r * 0.88 * duck_bgm + sfx_r * 0.94 * duck_sfx + voice * 1.18
    raw_l = np.tanh(mix_l * 0.90) * 0.94
    raw_r = np.tanh(mix_r * 0.90) * 0.94
    stereo = np.column_stack([
        np.clip(raw_l * 32767.0, -32767, 32767).astype(np.int16),
        np.clip(raw_r * 32767.0, -32767, 32767).astype(np.int16),
    ])

    raw_wav = wav_path.with_name(wav_path.stem + "_raw.wav")
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(raw_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(stereo.tobytes())

    master_af = f"aresample=48000,highpass=f=32,loudnorm=I=-14:TP=-1.5:LRA=11,apad,atrim=0:{total_dur:.3f}"
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(raw_wav), "-af", master_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)
    out_dur = probe_duration(wav_path, ffmpeg_bin)
    print(f"[AUDIO CHECK] mastered_wav={wav_path.name} duration={out_dur:.4f}s (target={total_dur:.3f}s)", flush=True)
    assert abs(out_dur - total_dur) < 0.02


def build_brand_top_layers(font_path: str, font_idx: int) -> dict[str, Image.Image]:
    W, H = 1080, 1920
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base)

    # Top edge 12px red -> yellow gradient band
    for x in range(0, W, 4):
        t = x / float(W)
        r = int(239 + (250 - 239) * t)
        g = int(68 + (204 - 68) * t)
        b = int(68 + (21 - 68) * t)
        draw.rectangle((x, 0, x + 4, 12), fill=(r, g, b, 255))

    f_brand = ImageFont.truetype(font_path, 26, index=font_idx)
    f_sub = ImageFont.truetype(font_path, 22, index=font_idx)
    draw.text((146, 36), "100日ゲーム制作", font=f_brand, fill=(253, 224, 71, 255), stroke_width=5, stroke_fill=(10, 12, 24, 245))
    draw.text((146, 70), "DAY 43｜限界高飛び込み 3D", font=f_sub, fill=(255, 251, 235, 245), stroke_width=4, stroke_fill=(10, 12, 24, 245))

    for gy in range(1500, H, 2):
        alpha = int(172 * ((gy - 1500) / (H - 1500)) ** 1.35)
        draw.rectangle((0, gy, W, gy + 2), fill=(8, 10, 22, alpha))

    layers = {}
    pack = {
        "normal": "genkaikun.png",
        "shock": "genkaikun_shock.png",
        "smug": "genkaikun_smug.png",
        "panic": "genkaikun_panic.png",
    }
    for key, fname in pack.items():
        p = MASCOT_DIR / fname
        if not p.exists():
            raise FileNotFoundError(f"Fixed mascot image missing: {p}")
        layer = base.copy()
        mascot = Image.open(p).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
        layer.alpha_composite(mascot, (18, 20))
        layers[key] = layer
    return layers


def pick_mascot_key(t: float) -> str:
    if t < T_SHOT1_END or t >= T_SHOT4_BOOM:
        return "shock"
    if T_SHOT2_GOD <= t < T_SHOT2_END:
        return "smug"
    if T_SHOT2_END <= t < T_SHOT4_BOOM:
        return "panic"
    return "normal"


def draw_overlay(frame_img, t, total_dur, segments, font_path, font_idx, fonts, brand_layers):
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.LANCZOS)

    beat_pulse = max(((1.0 - (t - bp) / 0.14) ** 2.0 for bp in BEAT_PULSES if 0.0 <= t - bp < 0.14), default=0.0)
    blast_pulse = max(((1.0 - (t - bp) / 0.34) ** 1.6 for bp in BLAST_PEAKS if 0.0 <= t - bp < 0.34), default=0.0)
    impact_pulse = max(((1.0 - (t - ip) / 0.22) ** 1.8 for ip in IMPACT_PEAKS if 0.0 <= t - ip < 0.22), default=0.0)

    zoom = 1.0 + 0.012 * beat_pulse + 0.042 * blast_pulse + 0.018 * impact_pulse
    if zoom > 1.003:
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(14 * blast_pulse * math.sin(t * 96.0))
        dy = int(14 * blast_pulse * math.cos(t * 82.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    if blast_pulse > 0.18:
        sh = int(10 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        if abs(t - ct) < 0.055:
            flash = max(flash, (1.0 - abs(t - ct) / 0.055) ** 2.0 * 0.48)
    for bt in BLAST_PEAKS:
        if 0.0 <= t - bt < 0.085 and bt > 0.06:
            flash = max(flash, (1.0 - (t - bt) / 0.085) ** 1.6 * 0.62)

    brand_layer = brand_layers[pick_mascot_key(t)]
    img = Image.alpha_composite(frame_img.convert("RGBA"), brand_layer)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    def draw_rich_line_autofit(cx, y, tokens, base_font_key, base_size, outer=16, inner=6):
        max_w = W - 76
        font = fonts[base_font_key]
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        total_w = sum(widths)
        if total_w > max_w and total_w > 0:
            scaled_sz = max(32, int(base_size * (max_w / total_w)))
            font = ImageFont.truetype(font_path, scaled_sz, index=font_idx)
            widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
            total_w = sum(widths)
        cur_x = cx - total_w / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 5, y + 7), tx, font=font, fill=(0, 0, 0, 235), stroke_width=outer + 3, stroke_fill=(0, 0, 0, 220))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(10, 12, 24, 255), stroke_width=outer, stroke_fill=(10, 12, 24, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(10, 12, 24, 255))
                px += w

    # 0.00s HOOK (cleanly below Genkai-kun)
    if t < 2.25:
        spring_y = int(16 * math.exp(-t * 14.0) * math.cos(t * 22.0))
        draw_rich_line_autofit(W // 2, 162 + spring_y, [("あと1°ズレたら", (255, 255, 255)), ("全損!?", (253, 224, 71))], "hook", 78, outer=18, inner=7)

    # Mid-video 2-choice banner (Shot 3: 6.25s .. 9.95s)
    if 6.25 <= t < 9.95:
        age = t - 6.25
        sy = int(14 * math.exp(-age * 16.0) * math.cos(age * 24.0))
        draw_rich_line_autofit(W // 2, 1410 + sy, [("神入水？ ", (74, 222, 128)), ("津波全損？", (251, 113, 133))], "hook", 68, outer=16, inner=6)

    # Subtitles at bottom safe area
    sub_lines, seg_start = [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, _, sub_lines = seg
            break
    if sub_lines:
        age = max(0.0, t - seg_start)
        spring_y = int(18 * math.exp(-age * 17.0) * math.cos(age * 24.0))
        base_y = 1525 if len(sub_lines) == 2 else 1570
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 74 + spring_y, line_tokens, "sub", 48, outer=14, inner=5)

    # Last 1.05s: Countdown badge ("100日まであと57日") + NEXT silhouette + CTA
    if t >= total_dur - 1.05:
        badge_txt = "100日まであと57日"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        draw.rounded_rectangle((46, 1735, int(46 + tw + 44), 1792), radius=20, fill=(15, 23, 42, 240), outline=(253, 224, 71, 255), width=3)
        draw.text((68, 1749), badge_txt, font=fonts["mini"], fill=(253, 224, 71, 255))

        nx0, ny0, nx1, ny1 = 760, 1700, 930, 1810
        draw.rounded_rectangle((nx0, ny0, nx1, ny1), radius=18, fill=(15, 23, 42, 240), outline=(255, 255, 255, 215), width=3)
        draw.text((nx0 + 16, ny0 + 10), "NEXT: ???", font=fonts["tiny"], fill=(254, 240, 138, 255))
        draw.rounded_rectangle((nx0 + 58, ny0 + 44, nx0 + 112, ny0 + 96), radius=14, fill=(30, 41, 59, 255), outline=(253, 224, 71, 220), width=2)

        play_txt = "▶ 固定コメントから無料で遊べる"
        pw = draw.textlength(play_txt, font=fonts["mini"])
        bx0 = int((W - pw) / 2 - 26)
        bx1 = int((W + pw) / 2 + 26)
        draw.rounded_rectangle((bx0, 1830, bx1, 1886), radius=22, fill=(15, 23, 42, 244), outline=(253, 224, 71, 250), width=3)
        draw.text(((W - pw) / 2, 1844), play_txt, font=fonts["mini"], fill=(254, 240, 138, 255))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(10, 12, 24, 180))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))

    if flash > 0.02:
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(120 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


def _launch_chrome_cdp(worker_id: int, browser: str, port: int):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d42_w{worker_id}_")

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
    cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 1.25, "mobile": True})
    cdp.call("Page.enable")
    cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day43-no-splash-dive-3d/index.html?demo=1"})

    ready = False
    for _ in range(400):
        ready = cdp.eval_js("Boolean(window.__DAY43_DEMO__ && window.__DAY43_DEMO__.isReady && window.__DAY43_DEMO__.isReady())")
        if ready:
            break
        time.sleep(0.15)
    if not ready:
        cdp.close()
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: __DAY43_DEMO__ not ready")

    return proc, profile_dir, cdp


def render_chrome_worker(worker_id, scenario, f_start, f_end, port, browser, font_path, font_idx, segments, frames_dir, capture_frames_set=None):
    dt_sec = 1.0 / FPS
    fonts = {
        "hook": ImageFont.truetype(font_path, 76, index=font_idx),
        "sub": ImageFont.truetype(font_path, 48, index=font_idx),
        "mini": ImageFont.truetype(font_path, 28, index=font_idx),
        "tiny": ImageFont.truetype(font_path, 22, index=font_idx),
    }
    brand_layers = build_brand_top_layers(font_path, font_idx)
    time.sleep(worker_id * 0.45)
    proc, profile_dir, cdp = _launch_chrome_cdp(worker_id, browser, port)
    try:
        cdp.eval_js("""
          window.__CAP_C__ = document.createElement('canvas');
          window.__CAP_X__ = window.__CAP_C__.getContext('2d');
          window.__CAP_GRAB__ = () => {
            const g = document.getElementById('gl-canvas');
            const f = document.getElementById('fx-canvas');
            if (window.__CAP_C__.width !== g.width || window.__CAP_C__.height !== g.height) {
              window.__CAP_C__.width = g.width; window.__CAP_C__.height = g.height;
            }
            window.__CAP_X__.drawImage(g, 0, 0);
            window.__CAP_X__.drawImage(f, 0, 0);
            return window.__CAP_C__.toDataURL('image/jpeg', 0.94);
          };
        """)
        s1_done = s2_god = s4_crash = False
        if scenario == "s1_hook_crash":
            cdp.eval_js("window.__DAY43_DEMO__.startStage(5, { hideHud: true });")
        elif scenario == "s2_god_entry":
            cdp.eval_js("window.__DAY43_DEMO__.startStage(1, { hideHud: true });")
        else:
            cdp.eval_js("window.__DAY43_DEMO__.startStage(5, { hideHud: true });")

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            local_t = (f_idx - f_start) * dt_sec
            is_captured = capture_frames_set is None or (f_idx in capture_frames_set)

            if scenario == "s1_hook_crash":
                if not s1_done:
                    cdp.eval_js("window.__DAY43_DEMO__.forceCrashTsunami(22);")
                    s1_done = True
                elif is_captured:
                    cdp.eval_js(f"window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                else:
                    cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")
            elif scenario == "s2_god_entry":
                if t < T_SHOT2_GOD:
                    p = local_t / max(0.01, T_SHOT2_GOD - T_SHOT1_END)
                    y_ratio = max(0.18, 0.92 - 0.72 * p)
                    rot_z = -0.25 - (3.0 * math.pi - 0.25) * min(1.0, p * 1.04)
                    tuck = 1.0 if p < 0.72 else max(0.0, 1.0 - (p - 0.72) / 0.22)
                    x_pos = -2.2 + 2.4 * p
                    if is_captured:
                        cdp.eval_js(f"window.__DAY43_DEMO__.forceMidairSpin({rot_z:.4f}, {tuck:.3f}, {y_ratio:.3f}, {x_pos:.3f}); window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")
                else:
                    if not s2_god:
                        cdp.eval_js("window.__DAY43_DEMO__.forceGodEntry(8);")
                        s2_god = True
                    elif is_captured:
                        cdp.eval_js(f"window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")
            elif scenario == "s3_tower_suspense":
                p = min(1.0, local_t / max(0.01, T_SHOT3_END - T_SHOT2_END))
                y_ratio = max(0.24, 0.88 - 0.62 * p)
                rot_z = -0.4 - p * 18.2
                tuck = 0.95 if p < 0.8 else 0.25
                x_pos = -2.0 + 3.0 * p
                if is_captured:
                    cdp.eval_js(f"window.__DAY43_DEMO__.forceMidairSpin({rot_z:.4f}, {tuck:.3f}, {y_ratio:.3f}, {x_pos:.3f}); window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                else:
                    cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")
            else:  # s4_crash_finale
                if t < T_SHOT4_BOOM:
                    p = local_t / max(0.01, T_SHOT4_BOOM - T_SHOT3_END)
                    y_ratio = max(0.06, 0.28 - 0.22 * p)
                    rot_z = -1.35 - 0.28 * p  # tilting straight into brutal belly-flop!
                    if is_captured:
                        cdp.eval_js(f"window.__DAY43_DEMO__.forceMidairSpin({rot_z:.4f}, 0.0, {y_ratio:.3f}, 1.2); window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")
                else:
                    if not s4_crash:
                        cdp.eval_js("window.__DAY43_DEMO__.forceCrashTsunami(22);")
                        s4_crash = True
                    elif is_captured:
                        cdp.eval_js(f"window.__DAY43_DEMO__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__DAY43_DEMO__.stepOnly({dt_sec:.6f});")

            if not is_captured:
                continue
            data_url = cdp.eval_js("window.__CAP_GRAB__()")
            raw_img = Image.open(io.BytesIO(base64.b64decode(data_url.split(",", 1)[1]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, font_idx, fonts, brand_layers)
            out_name = f"preview_{f_idx:04d}_{t:.2f}s.jpg" if capture_frames_set is not None else f"frame_{f_idx:04d}.jpg"
            frame.save(frames_dir / out_name, quality=94)
            if capture_frames_set is None and ((f_idx - f_start + 1) % 60 == 0 or f_idx == f_end - 1):
                print(f"[Chrome Worker {worker_id}] progress {f_idx - f_start + 1}/{f_end - f_start}", flush=True)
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
        (0.00, 1.00, None, [[("100m高飛び込みで", W), ("腹打ちすると…", Y)]]),
        (1.00, T_SHOT1_END, None, [[("巨大津波!! ", R), ("電光掲示板が全損!!", Y)]]),
        (T_SHOT1_END, T_SHOT2_GOD, None, [[("離してピタッと ", C), ("垂直 0.00° ロック!!", W)]]),
        (T_SHOT2_GOD, T_SHOT2_END, None, [[("GOD ENTRY!! ", Y), ("水しぶき 0.19 mL!!", G)]]),
        (T_SHOT2_END, 8.20, None, [[("伝説の100mダイブ… ", Y), ("6回転できるか!?", W)]]),
        (8.20, T_SHOT3_END, None, [[("神入水？津波全損？ ", C), ("コメントで予想!!", W)]]),
        (T_SHOT3_END, T_SHOT4_BOOM, None, [[("角度ズレ直撃… ", R), ("腹打ちコース確定!!", Y)]]),
        (T_SHOT4_BOOM, TOTAL_DUR + 0.1, None, [[("津波全損!! ", R), ("弁償 ¥14,700,000!!", Y)]]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY43_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 43 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    parser.add_argument("--preview-frames", action="store_true")
    parser.add_argument("--test-audio", action="store_true")
    parser.add_argument("--synthetic-tts-test", action="store_true")
    args = parser.parse_args()

    if args.test_audio:
        ffmpeg_bin = find_ffmpeg()
        RENDER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        out_wav = RENDER_CACHE_DIR / "test_audio.wav"
        generate_audio(TOTAL_DUR, out_wav, ffmpeg_bin=ffmpeg_bin, synthetic_tts_test=args.synthetic_tts_test)
        dur = probe_duration(out_wav, ffmpeg_bin)
        print(f"[Day 43 Audio Test] PASS! {out_wav} duration={dur:.4f}s", flush=True)
        return

    browser = find_browser()
    font_path, font_idx = find_jp_font()
    segments = build_segments()
    srv, port = start_static_server(ROOT)
    try:
        f_s1_end = int(round(T_SHOT1_END * FPS))
        f_s2_end = int(round(T_SHOT2_END * FPS))
        f_s3_end = int(round(T_SHOT3_END * FPS))
        chunks = [
            (0, "s1_hook_crash", 0, f_s1_end),
            (1, "s2_god_entry", f_s1_end, f_s2_end),
            (2, "s3_tower_suspense", f_s2_end, f_s3_end),
            (3, "s4_crash_finale", f_s3_end, TOTAL_FRAMES),
        ]
        if args.preview_frames:
            preview_dir = RENDER_CACHE_DIR / "preview"
            shutil.rmtree(preview_dir, ignore_errors=True)
            preview_dir.mkdir(parents=True, exist_ok=True)
            capture_set = {min(TOTAL_FRAMES - 1, int(round(t * FPS))) for t in (0.00, 4.90, 8.50, 11.75, 13.70)}
            with ThreadPoolExecutor(max_workers=min(4, max(2, os.cpu_count() or 2))) as pool:
                for fut in [pool.submit(render_chrome_worker, w, sc, fs, fe, port, browser, font_path, font_idx, segments, preview_dir, capture_set) for (w, sc, fs, fe) in chunks]:
                    fut.result()
            print(f"[Day 43 Shorts] Preview frames written to {preview_dir}", flush=True)
            return

        ffmpeg_bin = find_ffmpeg()
        wav_path = RENDER_CACHE_DIR / "audio.wav"
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin, synthetic_tts_test=args.synthetic_tts_test)
        frames_dir = RENDER_CACHE_DIR / "final_frames"
        shutil.rmtree(frames_dir, ignore_errors=True)
        frames_dir.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(max_workers=min(4, max(2, os.cpu_count() or 2))) as pool:
            for fut in [pool.submit(render_chrome_worker, w, sc, fs, fe, port, browser, font_path, font_idx, segments, frames_dir, None) for (w, sc, fs, fe) in chunks]:
                fut.result()

        out_mp4 = OUT_DIR / "day43_short.mp4"
        subprocess.run(
            [
                ffmpeg_bin, "-y", "-framerate", str(FPS),
                "-i", str(frames_dir / "frame_%04d.jpg"),
                "-i", str(wav_path),
                "-vf", "format=yuv420p",
                "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart", str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        write_youtube_metadata(OUT_DIR / "youtube_metadata.txt")
        if not args.keep_frames:
            shutil.rmtree(frames_dir, ignore_errors=True)
            wav_path.unlink(missing_ok=True)
        print(f"[Day 43 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
