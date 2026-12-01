#!/usr/bin/env python3
"""
Day 16 YouTube Shorts (1080x1920, 60fps, 14.0s) — FLIP MASTER 3D
High-retention 7-FLIP rapid-fire showcase across ALL 5 dishes:
- 0.00-2.35s: FLIP #1 (0.0s Hook!) LV.1 Pancake flipped TOO hard -> ceiling splat & lens drop!
- 2.35-4.35s: FLIP #2 LV.1 Pancake 96% GOD SEAR -> 4-spin -> pan-meet GOD CATCH!
- 4.35-6.20s: FLIP #3 LV.2 Osaka Okonomiyaki multi-spin -> sauce & mayo finish!
- 6.20-8.15s: FLIP #4 LV.3 3-Tier Tower Pancake -> mid-air 3-layer separation -> 3-beat stack + FEVER!
- 8.15-10.10s: FLIP #5 LV.4 Silky Omurice -> rainbow FEVER ceiling barrier bounce -> 3D ketchup wave!
- 10.10-14.00s: FLIPS #6 & #7 LV.5 Chahan Mountain double wok-toss (90 grains & shrimp scatter/gather) -> S+ Stratosphere!
- Output:
    shorts/day16/output/day16_short.mp4
    shorts/day16/output/youtube_metadata.txt
"""

import asyncio
import base64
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
OUT_DIR = ROOT / "shorts" / "day16" / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def find_browser() -> str:
    env_bin = os.environ.get("CHROME_BIN", "").strip()
    if env_bin and shutil.which(env_bin):
        return env_bin
    for name in ("google-chrome", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    raise RuntimeError("No Chrome/Chromium binary found on PATH")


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
        self.sock = socket.create_connection((host, int(port)), timeout=60)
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
                self._send("")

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
    (0.04, "フライパンで強く返しすぎたら、天井に張り付いて大惨事になったｗ", "+24%", "+3Hz"),
    (2.45, "焦げ寸前で4回転！ お好み焼きも、3段タワーも空中分離からの神キャッチ！！", "+24%", "+4Hz"),
    (8.15, "オムライスは天井バリア反射！ さらに爆盛チャーハン2連返しで成層圏フリップ！！ リンクはコメ欄へ！", "+24%", "+4Hz"),
]


def synthesize_tts_line(text: str, out_wav: Path, rate: str = "+22%", pitch: str = "+3Hz", sr: int = 44100) -> bool:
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
        print(f"[WARN] edge-tts failed for '{text}': {exc}")
        tmp_mp3.unlink(missing_ok=True)
    return False


def generate_audio(total_dur: float, sfx_cues: list, wav_path: Path):
    sr = 44100
    n_samples = int(total_dur * sr)
    bgm = np.zeros(n_samples, dtype=np.float32)
    sfx = np.zeros(n_samples, dtype=np.float32)
    voice = np.zeros(n_samples, dtype=np.float32)

    # 156 BPM Upbeat Kitchen Funk Arcade Groove
    bpm = 156.0
    step_dur = 60.0 / bpm / 2.0
    bass_prog = [130.81, 130.81, 164.81, 196.00, 146.83, 146.83, 174.61, 196.00]
    arp_notes = [523.25, 659.25, 783.99, 1046.50, 987.77, 880.00, 783.99, 659.25]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.92 * sr), n_samples - s0)
        if s_len <= 0:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bf = bass_prog[i % len(bass_prog)]
        af = arp_notes[i % len(arp_notes)]
        bass = (np.sin(2 * math.pi * bf * lt) + 0.32 * np.sin(4 * math.pi * bf * lt)) * np.exp(-lt * 9.5) * 0.13
        arp = np.sin(2 * math.pi * af * lt) * np.exp(-lt * 18.0) * 0.068
        kick = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 0:
            kf = 142.0 * np.exp(-lt * 27.0) + 48.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 16.0) * 0.23
        hat = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 1:
            rng = np.random.default_rng(seed=i + 616)
            hat = rng.uniform(-1.0, 1.0, s_len).astype(np.float32) * np.exp(-lt * 68.0) * 0.048
        bgm[s0 : s0 + s_len] += bass + arp + kick + hat

    def add_sfx(t_ev: float, sig: np.ndarray):
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig), n_samples - idx)
            sfx[idx : idx + ln] += sig[:ln]

    for t_ev, et in sfx_cues:
        if et == "sizzle":
            ln = int(0.80 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 1)
            raw = rng.uniform(-1, 1, ln).astype(np.float32)
            hp = np.diff(raw, prepend=0.0)
            env = np.minimum(1.0, lt / 0.05) * np.exp(-lt * 1.5)
            add_sfx(t_ev, hp * env * 0.28)
        elif et == "whoosh":
            ln = int(0.32 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sw = np.sin(2 * math.pi * (220 + 680 * lt) * lt) * np.exp(-lt * 9.0) * 0.36
            add_sfx(t_ev, sw.astype(np.float32))
        elif et == "splat":
            ln = int(0.60 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 2)
            boom = np.sin(2 * math.pi * (210 * np.exp(-lt * 11.0) + 46) * lt) * np.exp(-lt * 9.0) * 0.56
            wet = rng.uniform(-1, 1, ln).astype(np.float32) * np.exp(-lt * 5.0) * 0.42
            add_sfx(t_ev, (boom + wet).astype(np.float32))
        elif et == "god_catch":
            ln = int(0.75 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sub = np.sin(2 * math.pi * (160 * np.exp(-lt * 14.0) + 46) * lt) * np.exp(-lt * 11.0) * 0.55
            chime = (np.sin(2 * math.pi * 880.0 * lt) + np.sin(2 * math.pi * 1318.5 * lt)) * np.exp(-lt * 5.5) * 0.22
            add_sfx(t_ev, (sub + chime).astype(np.float32))
        elif et == "fever":
            ln = int(0.75 * sr)
            sig = np.zeros(ln, dtype=np.float32)
            for idx_n, freq in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5, 1568.0]):
                off = int(idx_n * 0.042 * sr)
                rem = ln - off
                if rem > 0:
                    t2 = np.arange(rem, dtype=np.float32) / sr
                    sig[off:] += np.sin(2 * math.pi * freq * t2) * np.exp(-t2 * 7.0) * 0.16
            add_sfx(t_ev, sig)
        elif et == "stratosphere":
            ln = int(0.95 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rocket = np.sin(2 * math.pi * (380 + 1900 * lt) * lt) * np.exp(-lt * 4.0) * 0.22
            chime = (np.sin(2 * math.pi * 1046.5 * lt) + np.sin(2 * math.pi * 1568.0 * lt) + np.sin(2 * math.pi * 2093.0 * lt)) * np.exp(-lt * 4.5) * 0.18
            add_sfx(t_ev, (rocket + chime).astype(np.float32))

    with tempfile.TemporaryDirectory() as tmpd:
        prev_end = 0
        for idx, (cue_t, line_txt, rate, pitch) in enumerate(NARRATION_CUES):
            cw = Path(tmpd) / f"cue_{idx}.wav"
            if synthesize_tts_line(line_txt, cw, rate=rate, pitch=pitch, sr=sr):
                with wave.open(str(cw), "rb") as wf:
                    arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                pk = float(np.max(np.abs(arr))) if len(arr) else 0.0
                if pk > 0.01:
                    arr = (arr / pk) * 0.94
                s0 = max(int(cue_t * sr), prev_end + int(0.03 * sr))
                ln = min(len(arr), n_samples - s0)
                if ln > 0:
                    voice[s0 : s0 + ln] += arr[:ln]
                    prev_end = s0 + ln

    duck = np.ones(n_samples, dtype=np.float32)
    active = np.abs(voice) > 0.02
    duck[active] = 0.34
    mix = np.tanh((bgm * duck + sfx + voice * 1.15) * 0.92)
    pcm = np.clip(mix * 32767.0, -32767, 32767).astype(np.int16)
    stereo = np.column_stack([pcm, pcm])
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def draw_overlay(frame_img, t, total_dur, hook_top, sub_lines, seg_start, pulse, flash, fonts):
    if frame_img.size != (1080, 1920):
        frame_img = frame_img.resize((1080, 1920), Image.Resampling.BILINEAR)

    if pulse > 0.18:
        sh = int(11 * pulse)
        r, g, b = frame_img.split()
        frame_img = Image.merge("RGB", (ImageChops.offset(r, sh, 0), g, ImageChops.offset(b, -sh, 0)))

    img = frame_img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    W, H = img.size

    def draw_rich_line(cx, y, tokens, font, outer=13, inner=5):
        widths = [draw.textlength(tx, font=font) for tx, _ in tokens]
        cur_x = cx - sum(widths) / 2.0
        for pass_i in range(3):
            px = cur_x
            for (tx, col), w in zip(tokens, widths):
                if pass_i == 0:
                    draw.text((px + 4, y + 6), tx, font=font, fill=(0, 0, 0, 215), stroke_width=outer + 2, stroke_fill=(0, 0, 0, 200))
                elif pass_i == 1:
                    draw.text((px, y), tx, font=font, fill=(28, 25, 23, 255), stroke_width=outer, stroke_fill=(28, 25, 23, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(28, 25, 23, 255))
                px += w

    # Subtle bottom gradient for crisp captions
    for gy in range(0, 380, 14):
        alpha = int(135 * (gy / 380.0) ** 1.4)
        draw.rectangle((0, H - 380 + gy, W, H - 380 + gy + 14), fill=(28, 25, 23, alpha))

    # Compact series progress badge: DAY 16 / 100
    draw.rounded_rectangle((34, 34, 274, 80), radius=12, fill=(217, 119, 6, 242), outline=(255, 255, 255, 235), width=2)
    draw.text((50, 42), "DAY 16 / 100", font=fonts["mini"], fill=(255, 255, 255, 255))

    if hook_top:
        draw_rich_line(W // 2, 98, hook_top, fonts["hook"], outer=15, inner=6)

    if sub_lines:
        age = max(0.0, t - seg_start)
        pop_y = int(20 * math.exp(-age * 20.0))
        base_y = 1425 if len(sub_lines) == 2 else 1480
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line(W // 2, base_y + li * 82 + pop_y, line_tokens, fonts["sub"], outer=13, inner=5)

    if t >= total_dur - 2.4:
        badge_txt = "🔥 毎日新作！チャンネル登録＆コメ欄へ👇"
        outline_col = (250, 204, 21, 245)
        fill_col = (185, 28, 28, 225)
    else:
        badge_txt = "▼ 無料で遊べるリンクはコメント欄へ！"
        outline_col = (251, 191, 36, 235)
        fill_col = (28, 25, 23, 210)

    tw = draw.textlength(badge_txt, font=fonts["mini"])
    pad_x = 34
    bx0 = int((W - tw) / 2 - pad_x)
    bx1 = int((W + tw) / 2 + pad_x)
    draw.rounded_rectangle((bx0, 1662, bx1, 1718), radius=26, fill=fill_col, outline=outline_col, width=3)
    draw.text(((W - tw) / 2, 1676), badge_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    if flash > 0.02:
        draw.rectangle((0, 0, W, H), fill=(255, 255, 255, int(118 * flash)))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(28, 25, 23, 150))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))
    return Image.alpha_composite(img, overlay).convert("RGB")


def write_youtube_metadata(out_path: Path):
    src = ROOT / "shorts" / "day16" / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    browser = find_browser()
    srv, port = start_static_server(ROOT)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix="cdp_day16_")
    proc = subprocess.Popen(
        [
            browser, "--headless=new", "--no-sandbox",
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-dev-shm-usage", "--remote-allow-origins=*",
            f"--user-data-dir={profile_dir}",
            f"--remote-debugging-port={dbg_port}", "--window-size=540,960",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

    try:
        ws_url = None
        for _ in range(80):
            try:
                targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{dbg_port}/json/list", timeout=1).read())
                for tab in targets:
                    if tab.get("type") == "page":
                        ws_url = tab["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Failed to connect CDP")

        cdp = SimpleCDP(ws_url)
        cdp.call("Page.enable")
        cdp.call("Runtime.enable")
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": 540, "height": 960, "deviceScaleFactor": 1.0, "mobile": True})
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day16-flip-3d/index.html?shorts=1"})

        for _ in range(80):
            time.sleep(0.15)
            if cdp.eval_js("typeof window.__FLIP_DEMO__ === 'object'"):
                break
        else:
            raise RuntimeError("Timed out waiting for __FLIP_DEMO__")

        font_sans = find_jp_font()
        fonts = {
            "hook": ImageFont.truetype(font_sans, 62),
            "sub": ImageFont.truetype(font_sans, 56),
            "mini": ImageFont.truetype(font_sans, 26),
        }

        frames_dir = OUT_DIR / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        for old in frames_dir.glob("*.*"):
            old.unlink()

        fps = 60
        dt_sec = 1.0 / fps
        total_dur = 14.0
        total_frames = int(fps * total_dur)

        W_WHITE = (255, 255, 255)
        C_GOLD = (250, 204, 21)
        C_RED = (239, 68, 68)
        C_CYAN = (34, 211, 238)

        segments = [
            (0.00, 0.52, [("強く返しすぎたら…", C_RED)], []),
            (0.52, 2.35, [("天井ベチャァ!!", C_RED), ("顔面直撃したｗ", W_WHITE)], [
                [("張り付いてから", W_WHITE), ("落ちてきたｗ", C_RED)],
            ]),
            (2.35, 4.45, [("🥞 LV.1 焦げ寸前96%", C_GOLD), ("4回転フリップ!!", W_WHITE)], [
                [("フライパンが迎えに行って", C_CYAN), ("⚡ 0.00mm神着地!!", C_GOLD)],
            ]),
            (4.45, 6.30, [("🥬 LV.2 お好み焼き", C_GOLD), ("かつお節舞う3回転!!", W_WHITE)], [
                [("着地した瞬間に", W_WHITE), ("ソース＆マヨ仕上げ!!", C_GOLD)],
            ]),
            (6.30, 8.25, [("🥞 LV.3 3段タワー", C_GOLD), ("空中3枚分離!!", C_CYAN)], [
                [("パ・パ・パン!!", C_GOLD), ("3拍子合体→FEVER!!", C_RED)],
            ]),
            (8.25, 9.95, [("🍳 LV.4 特大オムライス", C_GOLD), ("天井バリア反射!!", C_RED)], [
                [("虹色バリアで跳ね返り", C_CYAN), ("ケチャップ一気描き!!", C_GOLD)],
            ]),
            (9.95, 12.85, [("🍚 LV.5 爆盛チャーハン", C_GOLD), ("2連パラパラ返し!!", W_WHITE)], [
                [("エビ＆米粒が爆散して", W_WHITE), ("一瞬で鍋に収束!!", C_GOLD)],
            ]),
            (12.85, 14.00, [("🚀 成層圏フリップ!!", C_GOLD)], [
                [("何回転決められる？", C_CYAN), ("登録＆コメ欄へ👇", W_WHITE)],
            ]),
        ]

        cut_times = [2.35, 4.45, 6.30, 8.25, 9.95]
        impact_peaks = [0.55, 1.45, 7.80, 12.88]
        sfx_cues = [
            (0.02, "whoosh"),
            (0.55, "splat"),
            (1.45, "splat"),
            (2.38, "sizzle"),
            (2.55, "whoosh"),
            (4.58, "whoosh"),
            (6.42, "whoosh"),
            (7.80, "fever"),
            (8.38, "whoosh"),
            (10.05, "whoosh"),
        ]

        print(f"Capturing {total_frames} frames ({total_dur}s @ {fps}fps)...")
        scene_caught = False
        chahan_flip2_frame = -1
        chahan_clear_frame = -1
        last_st = None

        for f_idx in range(total_frames):
            t = f_idx * dt_sec

            if f_idx == 0:
                # FLIP #1 (0.0s Hook): Too strong flip straight into range hood ceiling!
                cdp.eval_js("window.__FLIP_DEMO__.start(1); window.__FLIP_DEMO__.setSear(88); window.__FLIP_DEMO__.launch(1.26);")
            elif f_idx == int(2.35 * fps):
                # FLIP #2: LV.1 Pancake 96% GOD SEAR -> 4-spin -> pan-meet GOD CATCH!
                scene_caught = False
                cdp.eval_js("window.__FLIP_DEMO__.start(1); window.__FLIP_DEMO__.setSear(95.2); window.__FLIP_DEMO__.setCharging(true, 0.94);")
            elif f_idx == int(2.55 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.setSear(96.4); window.__FLIP_DEMO__.launch(0.94);")
            elif f_idx == int(4.45 * fps):
                # FLIP #3: LV.2 Osaka Okonomiyaki -> 3-spin dancing bonito -> sauce & mayo finish!
                scene_caught = False
                cdp.eval_js("window.__FLIP_DEMO__.start(2); window.__FLIP_DEMO__.setSear(91.0); window.__FLIP_DEMO__.setCharging(true, 0.84);")
            elif f_idx == int(4.58 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.launch(0.84);")
            elif f_idx == int(6.30 * fps):
                # FLIP #4: LV.3 3-Tier Tower Pancake -> 3-layer separation -> 3-beat stack + FEVER!
                scene_caught = False
                cdp.eval_js("window.__FLIP_DEMO__.start(3); window.__FLIP_DEMO__.setSear(93.5); window.__FLIP_DEMO__.setCharging(true, 0.90);")
            elif f_idx == int(6.42 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.launch(0.90);")
            elif f_idx == int(7.80 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.forceFever();")
            elif f_idx == int(8.25 * fps):
                # FLIP #5: LV.4 Omurice -> rainbow FEVER ceiling barrier bounce -> 3D ketchup zigzag!
                scene_caught = False
                cdp.eval_js("window.__FLIP_DEMO__.start(4); window.__FLIP_DEMO__.forceFever(); window.__FLIP_DEMO__.setSear(94.5); window.__FLIP_DEMO__.setCharging(true, 1.15);")
            elif f_idx == int(8.38 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.launch(1.18);")
            elif f_idx == int(9.95 * fps):
                # FLIPS #6 & #7: LV.5 Chahan Mountain double rapid-fire wok-toss!
                scene_caught = False
                chahan_flip2_frame = -1
                chahan_clear_frame = -1
                cdp.eval_js("window.__FLIP_DEMO__.start(5); window.__FLIP_DEMO__.forceFever(); window.__FLIP_DEMO__.setSear(92.0); window.__FLIP_DEMO__.setCharging(true, 0.78);")
            elif f_idx == int(10.05 * fps):
                cdp.eval_js("window.__FLIP_DEMO__.launch(0.78);")
            elif chahan_flip2_frame > 0 and f_idx == chahan_flip2_frame:
                # FLIP #7: Immediate second high-spin Chahan wok-toss!
                scene_caught = False
                cdp.eval_js("window.__FLIP_DEMO__.setSear(96.2); window.__FLIP_DEMO__.launch(0.94);")
                sfx_cues.append((t, "whoosh"))
            elif chahan_clear_frame > 0 and f_idx == chahan_clear_frame:
                cdp.eval_js("window.__FLIP_DEMO__.forceClearGod();")
                sfx_cues.append((t, "stratosphere"))
                impact_peaks.append(t)

            # Frame-accurate GOD CATCH trigger on descent for Flips #2 through #7!
            if (
                f_idx > int(2.60 * fps)
                and not scene_caught
                and last_st
                and last_st.get("phase") == "airborne"
                and last_st.get("foodVy", 0) < 0
            ):
                catch_y = 0.50
                if t >= 9.95:
                    catch_y = 0.68
                elif t >= 8.25:
                    catch_y = 0.60
                elif t >= 6.30:
                    catch_y = 0.72
                elif t >= 4.45:
                    catch_y = 0.52
                if last_st.get("foodY", 9) <= catch_y:
                    scene_caught = True
                    cdp.eval_js("window.__FLIP_DEMO__.catchNow();")
                    sfx_cues.append((t, "god_catch"))
                    impact_peaks.append(t)
                    if t >= 9.95 and chahan_flip2_frame < 0:
                        chahan_flip2_frame = f_idx + int(0.24 * fps)
                    elif chahan_flip2_frame > 0 and chahan_clear_frame < 0:
                        chahan_clear_frame = f_idx + int(0.12 * fps)

            last_st = cdp.eval_js(f"window.__FLIP_DEMO__.step({dt_sec:.6f});")
            res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 93})
            raw_img = Image.open(io.BytesIO(base64.b64decode(res["data"]))).convert("RGB")

            hook_top, sub_lines, s0 = [], [], t
            for seg in segments:
                if seg[0] <= t < seg[1]:
                    s0, _, hook_top, sub_lines = seg
                    break

            pulse = 0.0
            for pt in impact_peaks:
                if 0.0 <= (t - pt) < 0.24:
                    pulse = max(pulse, math.exp(-(t - pt) * 13.0))

            t_flash = 0.0
            for ct in cut_times:
                dt_c = abs(t - ct)
                if dt_c < 0.085:
                    t_flash = max(t_flash, (1.0 - dt_c / 0.085) ** 1.8)

            frame = draw_overlay(raw_img, t, total_dur, hook_top, sub_lines, s0, pulse, t_flash, fonts)
            frame.save(frames_dir / f"frame_{f_idx:04d}.jpg", quality=92)

        cdp.close()
        print(f"Captured {total_frames} frames cleanly!")

        wav_path = OUT_DIR / "audio.wav"
        print("Synthesizing audio (156 BPM kitchen funk + sizzle/splat SFX + Keita voiceover)...")
        generate_audio(total_dur, sfx_cues, wav_path)

        out_mp4 = OUT_DIR / "day16_short.mp4"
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
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        shutil.rmtree(profile_dir, ignore_errors=True)
        srv.shutdown()


if __name__ == "__main__":
    main()
