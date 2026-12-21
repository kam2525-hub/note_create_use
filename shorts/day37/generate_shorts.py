#!/usr/bin/env python3
"""
Day 37 YouTube Shorts (1080x1920 native, 60fps, 14.4s) — 限界たまご割り (EGG CRACK 3D)
Compliant with SHORTS_RULES.md (Day 32+ & Day 37 Section 8 zero-cutoff narration rules):
  - 0.00s Hook: Pure Gold VIP egg CRUSH explosion mid-flight + bold question ("殻1ミリでも入ったら終了")
  - Fixed Brand UI:
      * Top edge 12px red->yellow gradient band (#ef4444 -> #facc15)
      * Top-left 120px fixed mascot '限界くん' loaded from shorts/assets/genkaikun.png (reused, never regenerated)
      * Central 80%+ pure 3D gameplay unobstructed
  - 4-shot high-retention edit:
      Shot 1 (0.00s - 2.60s): Pure Gold egg exploding into shards & yolk lens splatter (¥3,200,000!)
      Shot 2 (2.60s - 6.00s): LV.1 TKG charge -> GOD CRACK -> smooth open -> ✨GOD DROP!! (殻混入 0.00mm)
      Shot 3 (6.00s - 10.20s): LV.3 twin egg tense opening! Mid-video 2-choice ("綺麗に割れる？ 握り潰す？")
      Shot 4 (10.20s - 14.40s): Pure Gold egg over-charge -> 11.68s explosion + last 1.0s ("100日まであと63日" + NEXT silhouette)
  - Section 8 Zero-Cutoff Narration Pipeline:
      * NO FFmpeg silenceremove / NO areverse (preserves Japanese plosive/fricative heads & soft endings)
      * NumPy -55dB silence trim with mandatory 25ms head / 90ms tail padding + smooth cosine fades
      * 2-pass measured placement: >=0.15s inter-cue gap, >=0.45s tail margin, pitch-preserving atempo <=1.18x
      * Normalized TTS text (no 'ｗ', '…', emojis) + max 4 short cues
      * Simultaneous BGM (-7dB) and SFX (-4dB) ducking during speech
      * loudnorm + apad + atrim=0:TOTAL_DUR exact duration lock + build-time assertions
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

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
DAY37_SHORTS_DIR = ROOT / "shorts" / "day37"
OUT_DIR = DAY37_SHORTS_DIR / "output"
RENDER_CACHE_DIR = DAY37_SHORTS_DIR / "render_cache"
GENKAIKUN_PATH = ROOT / "shorts" / "assets" / "genkaikun.png"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_ffmpeg() -> str:
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin and os.path.exists(env_bin):
        return env_bin
    p = shutil.which("ffmpeg")
    if p:
        return p
    raise RuntimeError("FFmpeg binary not found.")


def find_ffprobe() -> str | None:
    p = shutil.which("ffprobe")
    return p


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
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    ]
    for cand in candidates:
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
T_SHOT2_END = 6.00
T_SHOT3_END = 10.20
T_SHOT4_END = 14.40

CUT_TIMES = [T_SHOT1_END, T_SHOT2_END, T_SHOT3_END]
BEAT_PULSES = [round(i * 0.40, 2) for i in range(36)]
IMPACT_PEAKS = [0.04, 3.50, 4.98, 11.68]
BLAST_PEAKS = [0.04, 11.68]

# Section 8 constraints
GAP_MIN = 0.15
TAIL_MARGIN_MIN = 0.45
ATEMPO_MAX = 1.18
SILENCE_THRESH_RATIO = 0.0018  # -55dB relative to peak
HEAD_PAD_S = 0.025
TAIL_PAD_S = 0.090
FADE_IN_S = 0.008
FADE_OUT_S = 0.025

# Normalized TTS cues: max 4 cues, ~15-17 chars each, NO 'ｗ', '…', emojis
NARRATION_CUES = [
    (0.05, "生卵を限界まで速く割ったら大惨事！", "+14%", "+3Hz"),
    (2.70, "緑ゾーンなら、黄身プルン神着地！", "+14%", "+3Hz"),
    (6.10, "双子卵、綺麗に割れる？握り潰す？", "+14%", "+3Hz"),
    (10.25, "力みすぎて大爆散！弁償320万！", "+14%", "+3Hz"),
]

SFX_CUES = [
    (0.02, "crush_boom", 1.38),
    (2.85, "shell_tick", 0.85),
    (3.50, "egg_crack", 1.28),
    (4.05, "shell_open", 0.90),
    (4.55, "shell_open", 0.95),
    (4.98, "yolk_plop", 1.35),
    (6.45, "shell_open", 0.95),
    (7.45, "shell_open", 1.05),
    (8.60, "shell_open", 1.18),
    (9.45, "creak_warn", 1.22),
    (10.65, "shell_tick", 0.95),
    (11.15, "creak_warn", 1.28),
    (11.68, "crush_boom", 1.48),
]


def validate_narration_texts():
    assert 1 <= len(NARRATION_CUES) <= 4, f"Section 8 violation: expected <=4 cues, got {len(NARRATION_CUES)}"
    forbidden_re = re.compile(r"[ｗw…]|\.\.\.|[\U00010000-\U0010ffff]")
    for idx, (_, text, _, _) in enumerate(NARRATION_CUES):
        assert not forbidden_re.search(text), f"Section 8 violation: forbidden token in cue {idx}: {text!r}"
        assert 6 <= len(text) <= 24, f"Section 8 warning/violation: cue {idx} length={len(text)} ({text!r})"


def _smooth_env(n: int, sr: int, attack_s: float = FADE_IN_S, release_s: float = FADE_OUT_S) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a_n = min(n // 2, max(1, int(round(attack_s * sr))))
    r_n = min(n // 2, max(1, int(round(release_s * sr))))
    env[:a_n] = 0.5 * (1.0 - np.cos(math.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32)))
    env[-r_n:] *= 0.5 * (1.0 + np.cos(math.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32)))
    return env


def safe_trim_voice(arr: np.ndarray, sr: int) -> np.ndarray:
    """Section 8 Rule 1: Trim ONLY true silence (<-55dB), keeping 25ms head & 90ms tail padding + cosine fades."""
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
    """Section 8 Rule 1: NO silenceremove / NO areverse! EQ + gentle compression + optional pitch-preserving atempo."""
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


def _read_mono_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def synthesize_tts_raw(
    text: str,
    raw_mp3: Path,
    rate: str,
    pitch: str,
    synthetic_test: bool = False,
) -> str:
    """Returns engine name used. Raises RuntimeError if all engines fail (no silent skip)."""
    if synthetic_test:
        # Offline deterministic speech-like tone burst matching Japanese reading speed (~0.14s/char)
        dur = max(1.15, min(2.85, len(text) * 0.14 + 0.18))
        n = int(round(dur * SR))
        t = np.arange(n, dtype=np.float32) / SR
        sig = np.zeros(n, dtype=np.float32)
        sylls = max(5, len(text) // 2)
        seg = max(1, n // sylls)
        for k in range(sylls):
            s0 = k * seg
            s1 = min(n, s0 + int(seg * 0.85))
            lt = t[: s1 - s0]
            f0 = 185.0 + 55.0 * math.sin(k * 1.1)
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
    # Primary: edge-tts (up to 3 retries)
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

    # Fallback: gTTS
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
    validate_narration_texts()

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

    def _pink_noise(n: int, seed: int, tilt: float = 1.0, sr: int = SR) -> np.ndarray:
        rng = np.random.default_rng(seed=seed)
        white = rng.standard_normal(n).astype(np.float32)
        spec = np.fft.rfft(white)
        freqs = np.fft.rfftfreq(n, d=1.0 / sr)
        shaping = 1.0 / np.maximum(freqs, 25.0) ** (tilt * 0.5)
        shaping[0] = 0.0
        out = np.fft.irfft(spec * shaping, n=n).astype(np.float32)
        pk = float(np.max(np.abs(out))) if n > 0 else 1.0
        return out / max(pk, 1e-6)

    n_samples = int(round(total_dur * SR))
    bgm_l = np.zeros(n_samples, dtype=np.float32)
    bgm_r = np.zeros(n_samples, dtype=np.float32)
    sfx_l = np.zeros(n_samples, dtype=np.float32)
    sfx_r = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # 1. Bright upbeat 150 BPM kitchen marimba/arcade groove
    bpm = 150.0
    step_dur = 60.0 / bpm / 2.0  # 0.20s eighth-note grid
    bass_notes = [130.81, 130.81, 164.81, 196.00, 146.83, 146.83, 174.61, 196.00]
    pluck_notes = [523.25, 659.25, 783.99, 1046.50, 880.00, 783.99, 659.25, 587.33]
    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(round(i * step_dur * SR))
        # Kick on quarter notes
        if i % 2 == 0:
            kn = min(int(0.14 * SR), n_samples - s0)
            if kn > 0:
                kt = np.arange(kn, dtype=np.float32) / SR
                kf = 148.0 * np.exp(-kt * 27.0) + 48.0
                kick = np.sin(2.0 * math.pi * np.cumsum(kf) / SR) * np.exp(-kt * 16.0) * 0.26
                bgm_l[s0 : s0 + kn] += kick
                bgm_r[s0 : s0 + kn] += kick
        # Crisp hat on off-beats
        if i % 2 == 1:
            hn = min(int(0.055 * SR), n_samples - s0)
            if hn > 0:
                ht = np.arange(hn, dtype=np.float32) / SR
                hat = _fft_filter(_pink_noise(hn, seed=700 + i, tilt=0.1, sr=SR), SR, 5200.0, 13000.0)
                hat *= np.exp(-ht * 68.0) * 0.085
                pan = 0.64 if (i // 2) % 2 == 0 else 0.36
                bgm_l[s0 : s0 + hn] += hat * pan
                bgm_r[s0 : s0 + hn] += hat * (1.0 - pan)
        # Bouncy bass
        bn = min(int(0.17 * SR), n_samples - s0)
        if bn > 0:
            bt = np.arange(bn, dtype=np.float32) / SR
            bf = bass_notes[i % len(bass_notes)]
            bass = (np.sin(2.0 * math.pi * bf * bt) + 0.32 * np.sin(4.0 * math.pi * bf * bt)) * np.exp(-bt * 12.0) * 0.14
            bgm_l[s0 : s0 + bn] += bass
            bgm_r[s0 : s0 + bn] += bass
        # Bright kitchen marimba/pluck melody
        mn = min(int(0.16 * SR), n_samples - s0)
        if mn > 0 and i % 2 == 0:
            mt = np.arange(mn, dtype=np.float32) / SR
            mf = pluck_notes[(i // 2) % len(pluck_notes)] * (1.122 if total_dur - (i * step_dur) < 5.0 else 1.0)
            mar = (np.sin(2.0 * math.pi * mf * mt) + 0.25 * np.sin(4.0 * math.pi * mf * mt)) * np.exp(-mt * 14.0) * 0.095
            bgm_l[s0 : s0 + mn] += mar * (0.45 if i % 4 == 0 else 0.72)
            bgm_r[s0 : s0 + mn] += mar * (0.72 if i % 4 == 0 else 0.45)

    # 2. Multi-layer kitchen egg ASMR SFX
    def add_sfx(t0: float, sig_l: np.ndarray, sig_r: np.ndarray | None = None):
        if sig_r is None:
            sig_r = sig_l
        idx = max(0, int(round(t0 * SR)))
        ln = min(len(sig_l), n_samples - idx)
        if ln > 0:
            sfx_l[idx : idx + ln] += sig_l[:ln]
            sfx_r[idx : idx + ln] += sig_r[:ln]

    for t_ev, et, p in SFX_CUES:
        if et == "shell_tick":
            ln = int(0.065 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = np.sin(2 * math.pi * 1150.0 * lt) * np.exp(-lt * 55.0) * 0.22 * p
            add_sfx(t_ev, sig.astype(np.float32))
        elif et == "egg_crack":
            # Crisp ceramic knock + 3 calcium crackle bursts
            ln = int(0.11 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            freq = 1480.0 * np.exp(-lt * 22.0) + 320.0
            knock = np.sin(2 * math.pi * np.cumsum(freq) / SR) * np.exp(-lt * 34.0) * 0.36 * p
            add_sfx(t_ev, knock.astype(np.float32))
            for k in range(3):
                cn = int(0.06 * SR)
                ct = np.arange(cn, dtype=np.float32) / SR
                crk = _fft_filter(_pink_noise(cn, seed=2100 + k * 19, tilt=0.05, sr=SR), SR, 2800.0 + k * 700.0, 9000.0)
                crk *= np.exp(-ct * 58.0) * 0.38 * p
                add_sfx(t_ev + k * 0.022, crk.astype(np.float32))
        elif et == "shell_open":
            ln = int(0.09 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            cr = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 41, tilt=0.1, sr=SR), SR, 2200.0, 6800.0)
            cr *= np.exp(-lt * 28.0) * 0.22 * p
            add_sfx(t_ev, cr.astype(np.float32))
        elif et == "creak_warn":
            ln = int(0.30 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            sig = np.sin(2 * math.pi * (420.0 + 360.0 * lt) * lt) * np.exp(-lt * 4.5) * 0.14 * p
            add_sfx(t_ev, (sig * _smooth_env(ln, SR, 0.01, 0.05)).astype(np.float32))
        elif et == "yolk_plop":
            # Wet glossy "tsurun / purun" + sparkling golden chord
            ln = int(0.28 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            f_plop = 320.0 * np.exp(-lt * 10.0) + 150.0 + 70.0 * np.sin(2 * math.pi * 6.5 * lt)
            plop = np.sin(2 * math.pi * np.cumsum(f_plop) / SR) * np.exp(-lt * 8.5) * 0.32 * p
            add_sfx(t_ev, (plop * _smooth_env(ln, SR, 0.01, 0.04)).astype(np.float32))
            for ni, nf in enumerate([523.25, 659.25, 783.99, 1046.50]):
                cn = int(0.45 * SR)
                ct = np.arange(cn, dtype=np.float32) / SR
                bell = (np.sin(2 * math.pi * nf * ct) + 0.24 * np.sin(4 * math.pi * nf * ct)) * np.exp(-ct * 5.8) * 0.20 * p
                add_sfx(t_ev + ni * 0.042, (bell * _smooth_env(cn, SR, 0.004, 0.05)).astype(np.float32))
        elif et == "crush_boom":
            # Sub thud + calcium crunch + wet splat + fail register sting
            ln = int(0.75 * SR)
            lt = np.arange(ln, dtype=np.float32) / SR
            f_sub = 165.0 * np.exp(-lt * 16.0) + 38.0
            sub = np.sin(2 * math.pi * np.cumsum(f_sub) / SR) * np.exp(-lt * 7.2) * 0.56 * p
            splat = _fft_filter(_pink_noise(ln, seed=int(t_ev * 100) + 99, tilt=0.35, sr=SR), SR, 300.0, 5200.0)
            splat *= np.exp(-lt * 5.5) * 0.42 * p
            add_sfx(t_ev, np.tanh((sub + splat) * 1.15).astype(np.float32))
            for k in range(4):
                sn = int(0.11 * SR)
                st_t = np.arange(sn, dtype=np.float32) / SR
                sh = _fft_filter(_pink_noise(sn, seed=3100 + k * 23, tilt=0.05, sr=SR), SR, 1800.0 + k * 500.0, 8200.0)
                sh *= np.exp(-st_t * 36.0) * 0.30 * p
                add_sfx(t_ev + k * 0.032, sh.astype(np.float32))

    # 3. Section 8 TWO-PASS MEASURED NARRATION PLACEMENT (ZERO SILENT TRUNCATION)
    with tempfile.TemporaryDirectory() as tmpd:
        tmp_dir = Path(tmpd)
        raw_cues = []
        # Pass 1: Synthesize all cues and safe-trim true silence only
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            raw_mp3 = tmp_dir / f"cue_{idx}.mp3"
            wav_dec = tmp_dir / f"cue_{idx}.wav"
            engine = synthesize_tts_raw(line_txt, raw_mp3, rate=rate, pitch=pitch, synthetic_test=synthetic_tts_test)
            _decode_and_eq(raw_mp3, wav_dec, ffmpeg_bin=ffmpeg_bin, sr=SR, atempo=1.0)
            arr = safe_trim_voice(_read_mono_wav(wav_dec), SR)
            raw_cues.append({
                "idx": idx,
                "cue_t": cue_t,
                "text": line_txt,
                "engine": engine,
                "raw_mp3": raw_mp3,
                "arr": arr,
                "dur": len(arr) / float(SR),
                "atempo": 1.0,
            })

        # Pass 2: Compute non-overlapping placement within slots; auto-speed up via pitch-preserving atempo <= 1.18x if needed
        placed = []
        prev_end = 0.0
        for i, item in enumerate(raw_cues):
            start_t = item["cue_t"] if i == 0 else max(item["cue_t"], prev_end + GAP_MIN)
            ceiling_t = (NARRATION_CUES[i + 1][0] - GAP_MIN) if i < len(raw_cues) - 1 else (total_dur - TAIL_MARGIN_MIN)
            # If next cue's target start gives too little room, still allow spilling up to a soft slot computed against remaining budget
            max_allowed = max(0.2, ceiling_t - start_t)
            if item["dur"] > max_allowed:
                needed_tempo = (item["dur"] / max_allowed) * 1.02
                if needed_tempo > ATEMPO_MAX:
                    # Try last-cue remaining global ceiling before failing hard
                    global_rem = (total_dur - TAIL_MARGIN_MIN) - start_t
                    if i < len(raw_cues) - 1:
                        # Shift into relaxed sequential budget (only if total remaining still fits with min gaps)
                        min_future = sum(min(c["dur"] / ATEMPO_MAX, c["dur"]) + GAP_MIN for c in raw_cues[i + 1 :])
                        global_slot = global_rem - min_future
                        needed_tempo = max(1.0, (item["dur"] / max(0.2, global_slot)) * 1.02)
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
                raise RuntimeError(
                    f"Section 8 FAIL: cue {i} '{item['text']}' ends at {end_t:.3f}s > total_dur {total_dur:.3f}s "
                    f"(silent truncation forbidden!)"
                )
            voice[s0:s1] += item["arr"]
            placed.append((i, start_t, end_t, item["dur"], gap_prev, item["atempo"], item["engine"], item["text"]))
            prev_end = end_t

        # Strict Section 8 Assertions & Diagnostic Logging
        overlap_count = 0
        min_gap = 999.0
        for k, (i, st_t, en_t, dr, gp, tmp_f, eng, tx) in enumerate(placed):
            if k > 0:
                min_gap = min(min_gap, gp)
                if gp < -1e-4:
                    overlap_count += 1
            print(
                f"[VO CHECK] cue={i} {st_t:.3f}s -> {en_t:.3f}s (dur={dr:.3f}s, gap={gp:.3f}s, atempo={tmp_f:.2f}x, eng={eng}) '{tx}'",
                flush=True,
            )

        tail_margin = total_dur - placed[-1][2]
        truncated_samples = 0
        assert len(placed) == len(NARRATION_CUES), "Missing narration cues"
        assert overlap_count == 0, f"Section 8 FAIL: overlap_count={overlap_count}"
        assert truncated_samples == 0, f"Section 8 FAIL: truncated_samples={truncated_samples}"
        assert min_gap >= GAP_MIN - 1e-3, f"Section 8 FAIL: min_gap={min_gap:.3f}s < {GAP_MIN}s"
        assert tail_margin >= TAIL_MARGIN_MIN - 1e-3, f"Section 8 FAIL: tail_margin={tail_margin:.3f}s < {TAIL_MARGIN_MIN}s"
        print(
            f"[VO ASSERT OK] cues={len(placed)} overlap=0 truncated_samples=0 "
            f"min_gap={min_gap:.3f}s tail_margin={tail_margin:.3f}s",
            flush=True,
        )

    # 4. Simultaneous BGM (-7dB) + SFX (-4dB) ducking during narration so explosions never mask voice
    vo_act = (np.abs(voice) > 0.015).astype(np.float32)
    win = max(1, int(0.085 * SR))
    kernel = np.hanning(win).astype(np.float32)
    kernel /= max(float(np.sum(kernel)), 1e-6)
    smooth_vo = np.clip(np.convolve(vo_act, kernel, mode="same") * 3.6, 0.0, 1.0)
    duck_bgm = 1.0 - 0.56 * smooth_vo   # ~ -7.1 dB
    duck_sfx = 1.0 - 0.38 * smooth_vo   # ~ -4.1 dB (floor 0.62x)

    mix_l = bgm_l * 0.90 * duck_bgm + sfx_l * 0.94 * duck_sfx + voice * 1.18
    mix_r = bgm_r * 0.90 * duck_bgm + sfx_r * 0.94 * duck_sfx + voice * 1.18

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

    # Section 8 Rule 5: loudnorm + apad + atrim to exact TOTAL_DUR
    master_af = f"aresample=48000,highpass=f=32,loudnorm=I=-14:TP=-1.5:LRA=11,apad,atrim=0:{total_dur:.3f}"
    subprocess.run(
        [ffmpeg_bin, "-y", "-i", str(raw_wav), "-af", master_af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    raw_wav.unlink(missing_ok=True)
    out_dur = probe_duration(wav_path, ffmpeg_bin)
    print(f"[AUDIO CHECK] mastered_wav={wav_path.name} duration={out_dur:.4f}s (target={total_dur:.3f}s)", flush=True)
    assert abs(out_dur - total_dur) < 0.02, f"Audio duration mismatch: {out_dur:.4f}s vs {total_dur:.3f}s"


def build_brand_top_layer(font_path: str, font_idx: int) -> Image.Image:
    if not GENKAIKUN_PATH.exists():
        raise FileNotFoundError(f"Fixed mascot image missing: {GENKAIKUN_PATH}")

    W, H = 1080, 1920
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    # Top edge 12px red -> yellow gradient band
    for x in range(0, W, 4):
        t = x / float(W)
        r = int(239 + (250 - 239) * t)
        g = int(68 + (204 - 68) * t)
        b = int(68 + (21 - 68) * t)
        draw.rectangle((x, 0, x + 4, 12), fill=(r, g, b, 255))

    # Fixed mascot '限界くん' 120px top-left (reused asset)
    mascot = Image.open(GENKAIKUN_PATH).convert("RGBA").resize((120, 120), Image.Resampling.LANCZOS)
    layer.alpha_composite(mascot, (18, 20))

    f_brand = ImageFont.truetype(font_path, 26, index=font_idx)
    f_sub = ImageFont.truetype(font_path, 22, index=font_idx)
    draw.text((146, 36), "100日ゲーム制作", font=f_brand, fill=(253, 224, 71, 255), stroke_width=5, stroke_fill=(10, 12, 24, 245))
    draw.text((146, 70), "DAY 37｜限界たまご割り", font=f_sub, fill=(255, 251, 235, 245), stroke_width=4, stroke_fill=(10, 12, 24, 245))

    for gy in range(1500, H, 2):
        alpha = int(172 * ((gy - 1500) / (H - 1500)) ** 1.35)
        draw.rectangle((0, gy, W, gy + 2), fill=(8, 10, 22, alpha))

    return layer


def draw_overlay(
    frame_img: Image.Image,
    t: float,
    total_dur: float,
    segments: list,
    font_path: str,
    font_idx: int,
    fonts: dict,
    brand_layer: Image.Image,
) -> Image.Image:
    W, H = 1080, 1920
    if frame_img.size != (W, H):
        frame_img = frame_img.resize((W, H), Image.Resampling.LANCZOS)

    beat_pulse = 0.0
    for bp in BEAT_PULSES:
        dt_b = t - bp
        if 0.0 <= dt_b < 0.14:
            beat_pulse = max(beat_pulse, (1.0 - dt_b / 0.14) ** 2.0)

    blast_pulse = 0.0
    for bp in BLAST_PEAKS:
        dt_b = t - bp
        if 0.0 <= dt_b < 0.34:
            blast_pulse = max(blast_pulse, (1.0 - dt_b / 0.34) ** 1.6)

    impact_pulse = 0.0
    for ip in IMPACT_PEAKS:
        dt_i = t - ip
        if 0.0 <= dt_i < 0.22:
            impact_pulse = max(impact_pulse, (1.0 - dt_i / 0.22) ** 1.8)

    zoom = 1.0 + 0.012 * beat_pulse + 0.042 * blast_pulse + 0.018 * impact_pulse
    if zoom > 1.003:
        nw, nh = int(W * zoom), int(H * zoom)
        zoomed = frame_img.resize((nw, nh), Image.Resampling.BILINEAR)
        dx = int(15 * blast_pulse * math.sin(t * 96.0))
        dy = int(15 * blast_pulse * math.cos(t * 82.0))
        x0 = max(0, min(nw - W, (nw - W) // 2 + dx))
        y0 = max(0, min(nh - H, (nh - H) // 2 + dy))
        frame_img = zoomed.crop((x0, y0, x0 + W, y0 + H))

    if blast_pulse > 0.18:
        sh = int(11 * blast_pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.055:
            flash = max(flash, (1.0 - dt_c / 0.055) ** 2.0 * 0.48)
    for bt in BLAST_PEAKS:
        dt_b = t - bt
        if 0.0 <= dt_b < 0.085 and bt > 0.05:
            flash = max(flash, (1.0 - dt_b / 0.085) ** 1.6 * 0.65)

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

    # 0.00s HOOK (cleanly below Genkai-kun so zero overlap)
    if t < 2.10:
        spring_y = int(16 * math.exp(-t * 14.0) * math.cos(t * 22.0))
        draw_rich_line_autofit(
            W // 2,
            162 + spring_y,
            [("殻1ミリでも", (255, 255, 255)), ("入ったら終了", (253, 224, 71))],
            "hook",
            76,
            outer=18,
            inner=7,
        )

    # Mid-video 2-choice question banner (Shot 3: 6.25s .. 9.95s) — below bowl, zero overlap with in-game bar!
    if 6.25 <= t < 9.95:
        age = t - 6.25
        sy = int(14 * math.exp(-age * 16.0) * math.cos(age * 24.0))
        draw_rich_line_autofit(
            W // 2,
            1420 + sy,
            [("綺麗に割れる？ ", (74, 222, 128)), ("握り潰す？", (251, 113, 133))],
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
        spring_y = int(18 * math.exp(-age * 17.0) * math.cos(age * 24.0))
        base_y = 1525 if len(sub_lines) == 2 else 1570
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line_autofit(W // 2, base_y + li * 74 + spring_y, line_tokens, "sub", 48, outer=14, inner=5)

    # Last 1.0s: Countdown badge ("100日まであと63日") + NEXT silhouette preview + CTA
    if t >= total_dur - 1.05:
        badge_txt = "100日まであと63日"
        tw = draw.textlength(badge_txt, font=fonts["mini"])
        draw.rounded_rectangle((46, 1735, int(46 + tw + 44), 1792), radius=20, fill=(15, 23, 42, 240), outline=(253, 224, 71, 255), width=3)
        draw.text((68, 1749), badge_txt, font=fonts["mini"], fill=(253, 224, 71, 255))

        nx0, ny0, nx1, ny1 = 760, 1700, 930, 1810
        draw.rounded_rectangle((nx0, ny0, nx1, ny1), radius=18, fill=(15, 23, 42, 240), outline=(255, 255, 255, 215), width=3)
        draw.text((nx0 + 16, ny0 + 10), "NEXT: ???", font=fonts["tiny"], fill=(254, 240, 138, 255))
        draw.ellipse((nx0 + 54, ny0 + 42, nx0 + 116, ny0 + 98), fill=(30, 41, 59, 255), outline=(253, 224, 71, 220), width=2)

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
        flash_layer = Image.new("RGBA", (W, H), (255, 255, 255, int(125 * flash)))
        img = Image.alpha_composite(img, flash_layer)

    return Image.alpha_composite(img, overlay).convert("RGB")


def _launch_chrome_cdp(worker_id: int, browser: str, port: int):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d37_w{worker_id}_")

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
    cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day37-egg-crack-3d/index.html?demo=1"})

    ready = False
    for _ in range(400):
        ready = cdp.eval_js("Boolean(window.__EGG_3D__ && typeof window.__EGG_3D__.advance === 'function')")
        if ready:
            break
        time.sleep(0.15)
    if not ready:
        cdp.close()
        proc.terminate()
        shutil.rmtree(profile_dir, ignore_errors=True)
        raise RuntimeError(f"Worker {worker_id}: __EGG_3D__ not ready")

    return proc, profile_dir, cdp


def get_shot_setup(scenario: str) -> dict:
    if scenario == "s1_hook_crush":
        return {"stageIdx": 4, "eggKey": "gold", "camY": 3.10, "camZ": 5.55, "lookAtY": 1.28, "hideHud": True}
    if scenario == "s2_tkg_god":
        return {"stageIdx": 0, "eggKey": "white", "camY": 3.12, "camZ": 5.65, "lookAtY": 1.28, "hideHud": True}
    if scenario == "s3_twin_suspense":
        return {"stageIdx": 2, "eggKey": "twin", "cracked": True, "camY": 3.12, "camZ": 5.65, "lookAtY": 1.28, "hideHud": True}
    return {"stageIdx": 4, "eggKey": "gold", "camY": 3.10, "camZ": 5.55, "lookAtY": 1.28, "hideHud": True}


def render_chrome_worker(
    worker_id: int,
    scenario: str,
    f_start: int,
    f_end: int,
    port: int,
    browser: str,
    font_path: str,
    font_idx: int,
    segments: list,
    frames_dir: Path,
    capture_frames_set: set[int] | None = None,
):
    dt_sec = 1.0 / FPS
    setup = get_shot_setup(scenario)
    fonts = {
        "hook": ImageFont.truetype(font_path, 76, index=font_idx),
        "sub": ImageFont.truetype(font_path, 48, index=font_idx),
        "mini": ImageFont.truetype(font_path, 28, index=font_idx),
        "tiny": ImageFont.truetype(font_path, 22, index=font_idx),
    }
    brand_layer = build_brand_top_layer(font_path, font_idx)

    time.sleep(worker_id * 0.45)
    proc, profile_dir, cdp = _launch_chrome_cdp(worker_id, browser, port)
    try:
        cdp.eval_js(f"window.__EGG_3D__.setupDemoShot({json.dumps(setup)});")
        s1_triggered = False
        s2_struck = False
        s2_dropped = False
        s4_crushed = False

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec
            local_t = (f_idx - f_start) * dt_sec
            is_captured = capture_frames_set is None or (f_idx in capture_frames_set)

            if scenario == "s1_hook_crush":
                if not s1_triggered:
                    cdp.eval_js("window.__EGG_3D__.triggerCrushDemo('グシャァァッ!!', '弁償 ¥3,200,000!!');")
                    s1_triggered = True
                elif is_captured:
                    cdp.eval_js(f"window.__EGG_3D__.advance({dt_sec:.6f});")
                else:
                    cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")

            elif scenario == "s2_tkg_god":
                if local_t < 0.90:
                    v = 0.18 + (0.57 - 0.18) * (local_t / 0.90)
                    if f_idx > f_start:
                        cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")
                    if is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.setCharge({v:.4f});")
                elif local_t < 1.25:
                    if not s2_struck:
                        cdp.eval_js("window.__EGG_3D__.triggerStrikeDemo(0.57);")
                        s2_struck = True
                    elif is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")
                elif local_t < 2.38:
                    p = (local_t - 1.25) / (2.38 - 1.25)
                    prog = 0.06 + (0.92 - 0.06) * p
                    stress = 0.12 + (0.24 - 0.12) * p
                    cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")
                    if is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.setOpenDemo({prog:.4f}, {stress:.4f});")
                else:
                    if not s2_dropped:
                        cdp.eval_js("window.__EGG_3D__.triggerGodDropDemo('✨ GOD DROP!!');")
                        s2_dropped = True
                    elif is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")

            elif scenario == "s3_twin_suspense":
                p = min(1.0, local_t / 4.20)
                prog = 0.18 + (0.84 - 0.18) * p
                stress = 0.22 + (0.86 - 0.22) * p + 0.03 * math.sin(local_t * 7.5)
                if f_idx > f_start:
                    cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")
                if is_captured:
                    cdp.eval_js(f"window.__EGG_3D__.setOpenDemo({prog:.4f}, {max(0.0, min(0.99, stress)):.4f});")

            else:  # s4_gold_finale
                if local_t < 1.48:
                    v = 0.56 + (0.99 - 0.56) * (local_t / 1.48)
                    if f_idx > f_start:
                        cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")
                    if is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.setCharge({v:.4f});")
                else:
                    if not s4_crushed:
                        cdp.eval_js("window.__EGG_3D__.triggerCrushDemo('グシャァァッ!!', '弁償 ¥3,200,000!!');")
                        s4_crushed = True
                    elif is_captured:
                        cdp.eval_js(f"window.__EGG_3D__.advance({dt_sec:.6f});")
                    else:
                        cdp.eval_js(f"window.__EGG_3D__.stepOnly({dt_sec:.6f});")

            if not is_captured:
                continue

            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 95})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, TOTAL_DUR, segments, font_path, font_idx, fonts, brand_layer)
            out_name = f"preview_{f_idx:04d}_{t:.2f}s.jpg" if capture_frames_set is not None else f"frame_{f_idx:04d}.jpg"
            frame.save(frames_dir / out_name, quality=94)

        st = cdp.eval_js("window.__EGG_3D__.getState()")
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
        (0.00, 0.90, None, [
            [("生卵を", W), ("限界まで速く割ったら…", Y)],
        ]),
        (0.90, T_SHOT1_END, None, [
            [("グシャァァッ!! 大爆散ｗ ", R), ("弁償 ¥3,200,000!!", Y)],
        ]),
        (T_SHOT1_END, 4.95, None, [
            [("緑ゾーンなら ", G), ("殻ゼロで綺麗に開けるのに…", W)],
        ]),
        (4.95, T_SHOT2_END, None, [
            [("✨GOD DROP!! ", Y), ("黄身プルン神着地!!", C)],
        ]),
        (T_SHOT2_END, 8.20, None, [
            [("双子ジャンボ卵… ", C), ("殻割れストレス限界寸前!!", R)],
        ]),
        (8.20, T_SHOT3_END, None, [
            [("ラスト1ミリ！ ", C), ("コメント欄で予想してね!!", W)],
        ]),
        (T_SHOT3_END, 11.68, None, [
            [("純金24Kたまご… ", Y), ("力みすぎ危険ゾーン突破…", R)],
        ]),
        (11.68, TOTAL_DUR + 0.1, None, [
            [("グシャァ大爆散ｗ ", R), ("弁償 ¥3,200,000!!", Y)],
        ]),
    ]


def write_youtube_metadata(out_path: Path):
    src = DAY37_SHORTS_DIR / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Generate Day 37 YouTube Short (1080x1920, 60fps, 14.4s)")
    parser.add_argument("--keep-frames", action="store_true")
    parser.add_argument("--preview-frames", action="store_true", help="Render 5 key timestamp frames for quick visual QA")
    parser.add_argument("--test-audio", action="store_true", help="Synthesize & verify Section 8 narration/audio only")
    parser.add_argument("--synthetic-tts-test", action="store_true", help="Use offline mock speech bursts for unit testing Section 8 placement")
    args = parser.parse_args()

    ffmpeg_bin = find_ffmpeg()

    if args.test_audio:
        RENDER_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        out_wav = RENDER_CACHE_DIR / "test_audio.wav"
        print(f"[Day 37 Audio Test] FFmpeg={ffmpeg_bin} synthetic={args.synthetic_tts_test}", flush=True)
        generate_audio(TOTAL_DUR, out_wav, ffmpeg_bin=ffmpeg_bin, synthetic_tts_test=args.synthetic_tts_test)
        dur = probe_duration(out_wav, ffmpeg_bin)
        print(f"[Day 37 Audio Test] PASS! {out_wav} duration={dur:.4f}s", flush=True)
        return

    browser = find_browser()
    font_path, font_idx = find_jp_font()
    segments = build_segments()

    print(f"[Day 37 Shorts] Browser: {browser}", flush=True)
    print(f"[Day 37 Shorts] Font   : {font_path} (idx={font_idx})", flush=True)
    print(f"[Day 37 Shorts] Mascot : {GENKAIKUN_PATH}", flush=True)
    print(f"[Day 37 Shorts] FFmpeg : {ffmpeg_bin}", flush=True)

    srv, port = start_static_server(ROOT)
    try:
        f_s1_end = int(round(T_SHOT1_END * FPS))
        f_s2_end = int(round(T_SHOT2_END * FPS))
        f_s3_end = int(round(T_SHOT3_END * FPS))

        chunks = [
            (0, "s1_hook_crush", 0, f_s1_end),
            (1, "s2_tkg_god", f_s1_end, f_s2_end),
            (2, "s3_twin_suspense", f_s2_end, f_s3_end),
            (3, "s4_gold_finale", f_s3_end, TOTAL_FRAMES),
        ]

        if args.preview_frames:
            preview_dir = RENDER_CACHE_DIR / "preview"
            shutil.rmtree(preview_dir, ignore_errors=True)
            preview_dir.mkdir(parents=True, exist_ok=True)
            key_times = [0.00, 0.85, 4.20, 8.20, 13.80]
            capture_set = {min(TOTAL_FRAMES - 1, int(round(t * FPS))) for t in key_times}
            workers = min(4, max(2, os.cpu_count() or 2))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [
                    pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, font_idx, segments, preview_dir, capture_set)
                    for (wid, sc, fs, fe) in chunks
                ]
                for fut in futs:
                    fut.result()
            print(f"[Day 37 Shorts] Preview frames written to {preview_dir}", flush=True)
            return

        # Run Section 8 audio check & synthesis BEFORE spending time rendering 864 frames!
        wav_path = RENDER_CACHE_DIR / "audio.wav"
        print("[Day 37 Shorts] Synthesizing BGM + Egg ASMR SFX + Section 8 Zero-Cutoff VO (-14 LUFS)...", flush=True)
        generate_audio(TOTAL_DUR, wav_path, ffmpeg_bin=ffmpeg_bin, synthetic_tts_test=args.synthetic_tts_test)

        frames_dir = RENDER_CACHE_DIR / "final_frames"
        shutil.rmtree(frames_dir, ignore_errors=True)
        frames_dir.mkdir(parents=True, exist_ok=True)

        workers = min(4, max(2, os.cpu_count() or 2))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(render_chrome_worker, wid, sc, fs, fe, port, browser, font_path, font_idx, segments, frames_dir, None)
                for (wid, sc, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        out_mp4 = OUT_DIR / "day37_short.mp4"
        print(f"[Day 37 Shorts] Encoding 1080x1920 @ {FPS}fps MP4 -> {out_mp4}...", flush=True)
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
        print(f"[Day 37 Shorts] DONE! {out_mp4} ({out_mp4.stat().st_size:,} bytes)", flush=True)
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
