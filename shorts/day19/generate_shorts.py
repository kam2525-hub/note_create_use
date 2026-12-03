#!/usr/bin/env python3
"""
Day 19 YouTube Shorts (1080x1920, 60fps, 14.4s) — CLOTH SNAP 3D
Parallel 4-worker high-retention 6-shot tablecloth snap showcase & 24-dish MAX SNAP finale.
"""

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
OUT_DIR = ROOT / "shorts" / "day19" / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_browser() -> str:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin and shutil.which(env_bin):
        return env_bin
    for fixed in (
        "/opt/ms-playwright/chromium-1255/chrome-linux64/chrome",
        "/opt/google/chrome/chrome",
    ):
        if os.path.exists(fixed):
            return fixed
    for name in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("No Chrome/Chromium binary found")


def find_jp_font() -> str:
    for cand in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    ):
        if os.path.exists(cand):
            return cand
    out = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Sans CJK JP:bold"], text=True).strip()
    if out and os.path.exists(out):
        return out
    raise RuntimeError("Japanese Noto Sans CJK font not found")


class SimpleCDP:
    def __init__(self, ws_url: str):
        rest = ws_url[5:]
        host_port, path = rest.split("/", 1)
        host, port = host_port.split(":")
        self.sock = socket.create_connection((host, int(port)), timeout=20)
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


NARRATION_CUES = [
    (0.02, "スマホでテーブルクロス引き！上に引いたら1000万円の壺が顔面直撃したｗ", "+25%", "+3Hz"),
    (2.78, "引きが遅いと3段ケーキも床へ全崩壊ｗ", "+26%", "+3Hz"),
    (5.28, "マイナス8度で一瞬で引けば、ラーメンもシャンパンもズレ0.00ミリ!!", "+25%", "+4Hz"),
    (8.68, "1000万円の壺も金魚鉢も、水面すら揺れない神業!!", "+25%", "+4Hz"),
    (11.18, "限界モードは24品を一気抜き!! コメ欄から遊べます！", "+26%", "+4Hz"),
]


def synthesize_tts_line(text: str, out_wav: Path, rate: str = "+25%", pitch: str = "+3Hz", sr: int = 44100) -> bool:
    tmp_mp3 = out_wav.with_suffix(".mp3")
    if not os.environ.get("REQUESTS_CA_BUNDLE") and os.path.exists("/etc/ssl/certs/ca-certificates.crt"):
        os.environ["REQUESTS_CA_BUNDLE"] = "/etc/ssl/certs/ca-certificates.crt"
    try:
        import edge_tts

        async def _gen():
            comm = edge_tts.Communicate(text, voice="ja-JP-KeitaNeural", rate=rate, pitch=pitch)
            await asyncio.wait_for(comm.save(str(tmp_mp3)), timeout=12.0)

        asyncio.run(_gen())
        if tmp_mp3.exists() and tmp_mp3.stat().st_size > 500:
            af = (
                "silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,"
                "areverse,silenceremove=start_periods=1:start_silence=0.02:start_threshold=-45dB,areverse,"
                "highpass=f=85,equalizer=f=220:t=q:w=1.2:g=2.0,equalizer=f=3200:t=q:w=1.4:g=2.4,"
                "acompressor=threshold=-16dB:ratio=2.8:attack=6:release=80:makeup=1.8"
            )
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(tmp_mp3), "-af", af, "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(out_wav)],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            tmp_mp3.unlink(missing_ok=True)
            return True
    except Exception as exc:
        print(f"[WARN] edge-tts skipped for '{text}': {exc}")
        tmp_mp3.unlink(missing_ok=True)
    return False


PENTA_SCALE = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 1174.66, 1318.51, 1567.98, 1760.00, 2093.00]

SFX_CUES = [
    (0.16, "whoosh", 0), (0.18, "cloth_snap", 1), (0.45, "disaster", 0),
    (2.95, "drag_scrape", 0), (3.76, "disaster", 0),
    (5.45, "cloth_snap", 0), (5.63, "godsnap", 0),
    (7.15, "cloth_snap", 0), (7.33, "godsnap", 0),
    (8.90, "cloth_snap", 0), (9.07, "godsnap", 0),
    (11.45, "cloth_snap", 0), (11.48, "item_ticks", 24), (11.72, "godsnap", 0),
]

IMPACT_PEAKS = [0.45, 3.76, 5.63, 7.33, 9.07, 11.72]
CUT_TIMES = [2.75, 5.25, 6.95, 8.65, 11.15]


def generate_audio(total_dur: float, wav_path: Path):
    sr = 44100
    n_samples = int(total_dur * sr)
    bgm = np.zeros(n_samples, dtype=np.float32)
    sfx = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # Crisp upbeat restaurant-chase electro/jazz-groove BGM @ 162 BPM
    bpm = 162.0
    step_dur = 60.0 / bpm / 2.0
    bass_prog = [146.83, 146.83, 174.61, 196.00, 220.00, 196.00, 174.61, 164.81]
    chime_riff = [587.33, 783.99, 880.00, 1046.50, 1174.66, 880.00, 783.99, 659.25]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.92 * sr), n_samples - s0)
        if s_len <= 0:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bf = bass_prog[i % len(bass_prog)]
        sf = chime_riff[i % len(chime_riff)]
        bass = (np.sin(2 * math.pi * bf * lt) + 0.35 * np.sin(4 * math.pi * bf * lt)) * np.exp(-lt * 9.5) * 0.13
        pluck = (
            np.sin(2 * math.pi * sf * lt)
            + 0.45 * np.sin(4 * math.pi * sf * lt)
        ) * np.exp(-lt * 19.0) * 0.052
        kick = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 0:
            kf = 148.0 * np.exp(-lt * 26.0) + 45.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 14.0) * 0.21
        hat = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 1:
            rng = np.random.default_rng(seed=i + 919)
            hat = rng.uniform(-1.0, 1.0, s_len).astype(np.float32) * np.exp(-lt * 65.0) * 0.042
        bgm[s0 : s0 + s_len] += bass + pluck + kick + hat

    def add_sfx(t_ev: float, sig: np.ndarray):
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig), n_samples - idx)
            sfx[idx : idx + ln] += sig[:ln]

    for t_ev, et, param in SFX_CUES:
        if et == "whoosh":
            ln = int(0.14 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 5)
            sw = (
                np.sin(2 * math.pi * (560 - 340 * (lt / 0.14)) * lt) * 0.20
                + rng.uniform(-1, 1, ln).astype(np.float32) * np.sin(math.pi * lt / 0.14) * 0.14
            )
            add_sfx(t_ev, sw.astype(np.float32))
        elif et == "cloth_snap":
            # Crisp ASMR silk-damask tablecloth snap!
            ln = int(0.22 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 19)
            noise = rng.uniform(-1, 1, ln).astype(np.float32)
            # Envelope with razor sharp whip crack transient
            env = np.exp(-lt * 22.0) * (1.0 - np.exp(-lt * 420.0))
            pitch = (1650 if param else 1280) * np.exp(-lt * 14.0) + 220.0
            crack = np.sin(2 * math.pi * pitch * lt) * np.exp(-lt * 38.0) * 0.34
            swish = np.convolve(noise, np.array([0.25, -0.5, 0.25], dtype=np.float32), mode="same") * env * 0.55
            add_sfx(t_ev, (crack + swish).astype(np.float32))
        elif et == "drag_scrape":
            ln = int(0.55 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 29)
            scrape = (
                np.sin(2 * math.pi * (165 + 45 * np.sin(2 * math.pi * 12 * lt)) * lt) * 0.18
                + rng.uniform(-1, 1, ln).astype(np.float32) * 0.18
            ) * np.exp(-lt * 3.5)
            add_sfx(t_ev, scrape.astype(np.float32))
        elif et == "item_ticks":
            n_items = int(param)
            spacing = 0.012
            for k in range(n_items):
                ln = int(0.09 * sr)
                lt = np.arange(ln, dtype=np.float32) / sr
                f_note = PENTA_SCALE[k % len(PENTA_SCALE)] * (1.5 if k >= len(PENTA_SCALE) else 1.0)
                chime = np.sin(2 * math.pi * f_note * lt) * np.exp(-lt * 22.0) * 0.16
                add_sfx(t_ev + k * spacing, chime.astype(np.float32))
        elif et == "godsnap":
            ln = int(0.90 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            chime_hit = np.sin(2 * math.pi * (150 * np.exp(-lt * 14.0) + 46.0) * lt) * np.exp(-lt * 8.5) * 0.34
            chord = np.zeros(ln, dtype=np.float32)
            for idx_n, freq in enumerate([523.25, 659.25, 783.99, 1046.50, 1318.51, 1567.98]):
                off = int(idx_n * 0.036 * sr)
                rem = ln - off
                if rem > 0:
                    t2 = np.arange(rem, dtype=np.float32) / sr
                    chord[off:] += np.sin(2 * math.pi * freq * t2) * np.exp(-t2 * 5.6) * 0.17
            add_sfx(t_ev, (chime_hit + chord).astype(np.float32))
        elif et == "disaster":
            ln = int(0.75 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 41)
            crash = (
                np.sin(2 * math.pi * 2820 * lt) * np.exp(-lt * 12.0) * 0.28
                + np.sin(2 * math.pi * 4120 * lt) * np.exp(-lt * 16.0) * 0.22
                + rng.uniform(-1, 1, ln).astype(np.float32) * np.exp(-lt * 8.5) * 0.34
            )
            boom = np.sin(2 * math.pi * (150 * np.exp(-lt * 10.0) + 36.0) * lt) * np.exp(-lt * 7.0) * 0.42
            buz = np.where((lt > 0.12) & (lt < 0.48), np.sign(np.sin(2 * math.pi * 138 * lt)) * 0.13, 0.0)
            add_sfx(t_ev, (crash + boom + buz).astype(np.float32))

    with tempfile.TemporaryDirectory() as tmpd:
        prev_end = 0
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            cw = Path(tmpd) / f"cue_{idx}.wav"
            if synthesize_tts_line(line_txt, cw, rate=rate, pitch=pitch, sr=sr):
                with wave.open(str(cw), "rb") as wf:
                    arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                pk = float(np.max(np.abs(arr))) if len(arr) else 0.0
                if pk > 0.01:
                    arr = (arr / pk) * 0.92
                s0 = max(int(cue_t * sr), prev_end + int(0.02 * sr))
                ln = min(len(arr), n_samples - s0)
                if ln > 0:
                    voice[s0 : s0 + ln] += arr[:ln]
                    prev_end = s0 + ln

    duck = np.ones(n_samples, dtype=np.float32)
    active = np.abs(voice) > 0.02
    duck[active] = 0.32
    mix = np.tanh((bgm * duck + sfx * 0.88 + voice * 1.12) * 0.90)
    pcm = np.clip(mix * 32767.0, -32767, 32767).astype(np.int16)
    stereo = np.column_stack([pcm, pcm])
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def draw_phone_pull_pip(overlay: Image.Image, pull_state: tuple | None, font_mini):
    if not pull_state:
        return
    angle_deg, g_txt, is_hot, is_good = pull_state
    pip = Image.new("RGBA", (236, 236), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pip)

    if is_good:
        border_col = (74, 222, 128, 245)
        badge_bg = (22, 163, 74, 245)
    elif is_hot:
        border_col = (248, 113, 113, 245)
        badge_bg = (220, 38, 38, 245)
    else:
        border_col = (250, 204, 21, 235)
        badge_bg = (30, 41, 59, 235)

    pd.ellipse((18, 18, 218, 218), fill=(15, 23, 42, 205), outline=border_col, width=4)

    # Target -8° line on PiP dial
    pd.line((52, 118, 184, 102), fill=(74, 222, 128, 130), width=4)

    # Pull motion arrow indicator
    if is_hot or is_good:
        arrow_col = (74, 222, 128, 230) if is_good else (248, 113, 113, 230)
        dy_off = -22 if angle_deg > 0 else 22
        pd.line((118, 108, 118, 108 + dy_off * 2), fill=arrow_col, width=6)

    # Phone side profile holding cloth edge
    ph = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
    phd = ImageDraw.Draw(ph)
    scr_col = (74, 222, 128, 255) if is_good else ((239, 68, 68, 255) if is_hot else (250, 204, 21, 255))
    phd.rounded_rectangle((30, 62, 120, 88), radius=8, fill=(30, 41, 59, 255), outline=(255, 255, 255, 245), width=4)
    phd.rounded_rectangle((36, 67, 114, 74), radius=3, fill=scr_col)
    rot_ph = ph.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=False)
    pip.alpha_composite(rot_ph, (43, 34))

    tw = pd.textlength(g_txt, font=font_mini)
    pd.rounded_rectangle((118 - tw / 2 - 14, 168, 118 + tw / 2 + 14, 206), radius=12, fill=badge_bg)
    pd.text((118 - tw / 2, 173), g_txt, font=font_mini, fill=(255, 255, 255, 255))

    overlay.alpha_composite(pip, (822, 365))


def draw_overlay(frame_img, t, total_dur, segments, pull_pip, fonts):
    if frame_img.size != (1080, 1920):
        frame_img = frame_img.resize((1080, 1920), Image.Resampling.BILINEAR)

    pulse = 0.0
    for pt in IMPACT_PEAKS:
        if 0.0 <= (t - pt) < 0.25:
            pulse = max(pulse, math.exp(-(t - pt) * 13.0))

    flash = 0.0
    for ct in CUT_TIMES:
        dt_c = abs(t - ct)
        if dt_c < 0.08:
            flash = max(flash, (1.0 - dt_c / 0.08) ** 1.8)

    if pulse > 0.16:
        sh = int(13 * pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    W, H = img.size

    def draw_rich_line(cx, y, tokens, font, outer=14, inner=5):
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        cur_x = cx - sum(widths) / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 4, y + 6), tx, font=font, fill=(0, 0, 0, 220), stroke_width=outer + 2, stroke_fill=(0, 0, 0, 205))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(24, 18, 15, 255), stroke_width=outer, stroke_fill=(24, 18, 15, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(24, 18, 15, 255))
                px += w

    for gy in range(0, 190, 14):
        alpha = int(135 * (1.0 - gy / 190.0) ** 1.4)
        draw.rectangle((0, gy, W, gy + 14), fill=(15, 10, 8, alpha))
    for gy in range(0, 390, 14):
        alpha = int(155 * (gy / 390.0) ** 1.35)
        draw.rectangle((0, H - 390 + gy, W, H - 390 + gy + 14), fill=(15, 10, 8, alpha))

    draw.rounded_rectangle((32, 20, 264, 64), radius=12, fill=(220, 38, 38, 248), outline=(253, 224, 71, 245), width=3)
    draw.text((48, 27), "DAY 19 / 100", font=fonts["mini"], fill=(255, 255, 255, 255))

    hook_top, sub_lines, seg_start = [], [], t
    for seg in segments:
        if seg[0] <= t < seg[1]:
            seg_start, _, hook_top, sub_lines = seg
            break

    if hook_top:
        draw_rich_line(W // 2, 74, hook_top, fonts["hook"], outer=15, inner=6)

    draw_phone_pull_pip(overlay, pull_pip, fonts["mini"])

    if sub_lines:
        age = max(0.0, t - seg_start)
        pop_y = int(22 * math.exp(-age * 20.0))
        base_y = 1435 if len(sub_lines) == 2 else 1495
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line(W // 2, base_y + li * 82 + pop_y, line_tokens, fonts["sub"], outer=13, inner=5)

    if t >= total_dur - 2.1:
        badge_txt = "★ 毎日新作！チャンネル登録＆コメ欄から挑戦 ▼"
        outline_col = (250, 204, 21, 248)
        fill_col = (220, 38, 38, 235)
    else:
        badge_txt = "▼ スマホで本当に引いて遊べるURLはコメ欄へ！"
        outline_col = (250, 204, 21, 235)
        fill_col = (24, 18, 15, 218)

    tw = draw.textlength(badge_txt, font=fonts["mini"])
    pad_x = 32
    bx0 = int((W - tw) / 2 - pad_x)
    bx1 = int((W + tw) / 2 + pad_x)
    draw.rounded_rectangle((bx0, 1666, bx1, 1722), radius=26, fill=fill_col, outline=outline_col, width=3)
    draw.text(((W - tw) / 2, 1680), badge_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    if flash > 0.02:
        draw.rectangle((0, 0, W, H), fill=(255, 255, 255, int(128 * flash)))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(24, 18, 15, 160))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))
    return Image.alpha_composite(img, overlay).convert("RGB")


def get_pull_pip(t: float):
    if 0.0 <= t < 0.16:
        return (16, "+16° 構え…", True, False)
    if 0.16 <= t < 1.15:
        return (16, "+16° 上煽り!!", True, False)
    if 2.75 <= t < 2.95:
        return (-8, "-8° 構え…", False, False)
    if 2.95 <= t < 4.10:
        return (-8, "1.3G 遅すぎ!!", True, False)
    if 5.25 <= t < 5.45:
        return (-8, "-8° 狙い!", False, False)
    if 5.45 <= t < 6.45:
        return (-8, "3.7G 0.00mm!!", False, True)
    if 6.95 <= t < 7.15:
        return (-8, "-8° 狙い!", False, False)
    if 7.15 <= t < 8.15:
        return (-8, "3.9G 神業!!", False, True)
    if 8.65 <= t < 8.90:
        return (-8, "-8° 集中…", False, False)
    if 8.90 <= t < 10.20:
        return (-8, "4.0G GOD!!", False, True)
    if 11.15 <= t < 11.45:
        return (-8, "全力チャージ!", False, False)
    if 11.45 <= t < 13.10:
        return (-8, "6.8G 24品突破!!", False, True)
    return None


def render_worker(worker_id: int, f_start: int, f_end: int, port: int, browser: str, font_path: str, segments: list, frames_dir: Path, total_dur: float):
    fps = 60
    dt_sec = 1.0 / fps
    fonts = {
        "hook": ImageFont.truetype(font_path, 50),
        "sub": ImageFont.truetype(font_path, 48),
        "mini": ImageFont.truetype(font_path, 28),
    }

    time.sleep(worker_id * 0.4)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix=f"cdp_d19_w{worker_id}_")
    proc = subprocess.Popen(
        [
            browser, "--headless=new", "--no-sandbox",
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-dev-shm-usage", "--disable-extensions", "--disable-background-networking",
            "--mute-audio", "--remote-allow-origins=*",
            f"--user-data-dir={profile_dir}",
            f"--remote-debugging-port={dbg_port}", "--window-size=540,960",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    try:
        ws_url = None
        for _ in range(150):
            if proc.poll() is not None:
                err_out = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
                raise RuntimeError(f"Worker {worker_id}: Chrome exited early ({proc.returncode}): {err_out[-400:]}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json", timeout=1.0) as resp:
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
            raise RuntimeError(f"Worker {worker_id}: Failed to connect to page target")

        cdp = SimpleCDP(ws_url)
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 1.0, "mobile": True})
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day19-cloth-snap-3d/index.html?demo=1"})
        for _ in range(100):
            ready = cdp.eval_js("Boolean(window.__SNAP_DEMO__)")
            if ready:
                break
            time.sleep(0.1)
        cdp.eval_js("document.querySelector('.top-row').style.display='none'; document.querySelector('.top-hud').style.marginTop='78px';")

        for f_idx in range(f_start, f_end):
            t = f_idx * dt_sec

            if f_idx == 0:
                cdp.eval_js("window.__SNAP_DEMO__.initStage(4, false); window.__SNAP_DEMO__.setAngle(16.0);")
            elif f_idx == int(0.16 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(4.2, 16.0, 0);")

            elif f_idx == int(2.75 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.initStage(2, false); window.__SNAP_DEMO__.setAngle(-8.0);")
            elif f_idx == int(2.95 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(1.25, -8.0, 0);")

            elif f_idx == int(5.25 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.initStage(1, false); window.__SNAP_DEMO__.setAngle(-8.0);")
            elif f_idx == int(5.45 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(3.65, -8.0, 0);")

            elif f_idx == int(6.95 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.initStage(3, true); window.__SNAP_DEMO__.setAngle(-8.0);")
            elif f_idx == int(7.15 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(3.88, -8.0, 0);")

            elif f_idx == int(8.65 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.initStage(4, true); window.__SNAP_DEMO__.setAngle(-8.0);")
            elif f_idx == int(8.90 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(4.00, -8.0, 0);")

            elif f_idx == int(11.15 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.initPower(); window.__SNAP_DEMO__.setAngle(-8.0);")
            elif f_idx == int(11.45 * fps):
                cdp.eval_js("window.__SNAP_DEMO__.fire(6.80, -8.0, 0);")

            cdp.eval_js(f"window.__SNAP_DEMO__.step({dt_sec:.6f});")
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 92})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")
            frame = draw_overlay(raw_img, t, total_dur, segments, get_pull_pip(t), fonts)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=92)

        cdp.close()
        print(f"[Worker {worker_id}] Finished frames {f_start}..{f_end - 1}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)


def write_youtube_metadata(out_path: Path):
    src = ROOT / "shorts" / "day19" / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    preview_only = os.environ.get("PREVIEW_ONLY") == "1"
    browser = find_browser()
    font_path = find_jp_font()
    srv, port = start_static_server(ROOT)

    fps = 60
    total_dur = 14.4
    total_frames = int(total_dur * fps)

    W_COL = (255, 255, 255)
    Y_COL = (253, 224, 71)
    R_COL = (255, 75, 95)
    C_COL = (56, 189, 248)
    G_COL = (74, 222, 128)

    segments = [
        (0.00, 2.75, [("スマホテーブルクロス引き ", Y_COL), ("1000万弁償ｗ", R_COL)], [
            [("【悲報】上煽りで", W_COL), ("壺も金魚も顔面直撃!!", R_COL)],
            [("弁償 ¥10,000,000 大惨事ｗｗ", Y_COL)],
        ]),
        (2.75, 5.25, [("引きが遅いと ", W_COL), ("3段ケーキ全崩壊ｗ", R_COL)], [
            [("摩擦に負けて ", W_COL), ("丸ごと床へダイブ!!", R_COL)],
            [("力みすぎ暴走波も即アウト!!", Y_COL)],
        ]),
        (5.25, 8.65, [("-8°で鋭く引けば ", C_COL), ("ズレ0.00mm神業!!", G_COL)], [
            [("★ 満杯ラーメン＆シャンパン", W_COL)],
            [("1ミリも揺れず鎮座!!", G_COL)],
        ]),
        (8.65, 11.15, [("1000万円の壺＆金魚鉢 ", Y_COL), ("水面ピタ止め!!", G_COL)], [
            [("★ 水面無振動 GOD SNAP", W_COL), (" 0.00mm達成!!", G_COL)],
        ]),
        (11.15, 14.40, [("限界測定モード ", C_COL), ("24品を一気抜き!!", Y_COL)], [
            [("★ 6.80G・100.6 km/h で", W_COL)],
            [("ロング晩餐会24品を一閃突破!!", Y_COL)],
        ]),
    ]

    frames_dir = OUT_DIR / "frames"
    shutil.rmtree(frames_dir, ignore_errors=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    try:
        if preview_only:
            render_worker(0, 0, 42, port, browser, font_path, segments, frames_dir, total_dur)
            return

        # 4 independent shot-aligned chunks so each worker starts cleanly on a shot boundary!
        chunks = [
            (0, 0, int(2.75 * fps)),                   # 0..165 (Shot 1: ¥10M Whip Hook)
            (1, int(2.75 * fps), int(6.95 * fps)),     # 165..417 (Shot 2 + Shot 3A)
            (2, int(6.95 * fps), int(11.15 * fps)),    # 417..669 (Shot 3B + Shot 4)
            (3, int(11.15 * fps), total_frames),       # 669..864 (Shot 5: 24-Item MAX SNAP)
        ]
        workers = max(1, min(4, os.cpu_count() or 2))
        print(f"Rendering {total_frames} frames @ 60fps across {workers} workers...")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(render_worker, wid, fs, fe, port, browser, font_path, segments, frames_dir, total_dur)
                for (wid, fs, fe) in chunks
            ]
            for fut in futs:
                fut.result()

        wav_path = OUT_DIR / "audio.wav"
        print("Synthesizing audio...")
        generate_audio(total_dur, wav_path)

        out_mp4 = OUT_DIR / "day19_short.mp4"
        print("Encoding 60fps MP4...")
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-i", str(frames_dir / "frame_%04d.jpg"),
                "-i", str(wav_path),
                "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                "-pix_fmt", "yuv420p", "-r", str(fps),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                "-shortest", "-movflags", "+faststart",
                str(out_mp4),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

        write_youtube_metadata(OUT_DIR / "youtube_metadata.txt")
        shutil.rmtree(frames_dir, ignore_errors=True)
        wav_path.unlink(missing_ok=True)
        print(f"DONE! Generated {out_mp4} ({out_mp4.stat().st_size:,} bytes)")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    main()
