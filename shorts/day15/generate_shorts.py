#!/usr/bin/env python3
"""
Day 15 YouTube Shorts (1080x1920, 60fps, 12.0s) — FIZZ MASTER 3D
High-retention 12.0s loop + series identity (DAY 15 / 100) + unobtrusive end sub/comment nudge:
- 0.00-2.80s: 0.0s Hook! Shaken Cola opened too hard -> 0.72s "ブシュワァァァ!!" lens splatter explosion!
- 2.80-7.20s: LV.2 Cola daring 0.00mm stop -> Bullet-time slow-mo -> 5.05s "🔥 FIZZ FEVER!!" rainbow/gold burst!
- 7.20-12.00s: Rare Golden Champagne -> 8.85s "🚀 成層圏ポォンッ!!" +2 LV jump + subtle subscribe & comment badge!
- Output:
    shorts/day15/output/day15_short.mp4
    shorts/day15/output/youtube_metadata.txt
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
OUT_DIR = ROOT / "shorts" / "day15" / "output"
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


# Ultra-snappy 12.0s narration: 0.0s hook + FEVER dopamine + Golden Champagne + comment/sub nudge!
NARRATION_CUES = [
    (0.04, "振ったコーラ開けるゲーム作ったら、開けすぎて大惨事になったｗ", "+24%", "+3Hz"),
    (2.90, "フチ0.00ミリ手前で神止めすると…無敵フィーバー発動！！", "+22%", "+4Hz"),
    (7.30, "レアの金シャンパンも成層圏ポォンッ！！ 遊べるリンクはコメント欄へ！", "+22%", "+4Hz"),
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

    # 152 BPM Fizzy Soda Arcade Groove (sparkling & energetic!)
    bpm = 152.0
    step_dur = 60.0 / bpm / 2.0
    bass_prog = [146.83, 146.83, 174.61, 220.00, 164.81, 164.81, 196.00, 220.00]
    arp_notes = [587.33, 739.99, 880.00, 1174.66, 987.77, 880.00, 739.99, 659.25]

    num_steps = int(total_dur / step_dur)
    for i in range(num_steps):
        s0 = int(i * step_dur * sr)
        s_len = min(int(step_dur * 0.92 * sr), n_samples - s0)
        if s_len <= 0:
            break
        lt = np.arange(s_len, dtype=np.float32) / sr
        bf = bass_prog[i % len(bass_prog)]
        af = arp_notes[i % len(arp_notes)]
        bass = (np.sin(2 * math.pi * bf * lt) + 0.3 * np.sin(4 * math.pi * bf * lt)) * np.exp(-lt * 9.5) * 0.13
        arp = np.sin(2 * math.pi * af * lt) * np.exp(-lt * 19.0) * 0.068
        kick = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 0:
            kf = 138.0 * np.exp(-lt * 27.0) + 48.0
            kick = np.sin(2 * math.pi * np.cumsum(kf) / sr) * np.exp(-lt * 16.0) * 0.23
        hat = np.zeros(s_len, dtype=np.float32)
        if i % 2 == 1:
            rng = np.random.default_rng(seed=i + 515)
            hat = rng.uniform(-1.0, 1.0, s_len).astype(np.float32) * np.exp(-lt * 68.0) * 0.048
        bgm[s0 : s0 + s_len] += bass + arp + kick + hat

    def add_sfx(t_ev: float, sig: np.ndarray):
        idx = int(t_ev * sr)
        if 0 <= idx < n_samples:
            ln = min(len(sig), n_samples - idx)
            sfx[idx : idx + ln] += sig[:ln]

    # Synced Fizzy ASMR + Explosion + Heartbeat + FEVER + Stratosphere Pop SFX!
    for t_ev, et in sfx_cues:
        if et == "fizz":
            ln = int(0.85 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 1)
            raw = rng.uniform(-1, 1, ln).astype(np.float32)
            # Crisp high-pass fizz via first difference
            hp = np.diff(raw, prepend=0.0)
            env = np.minimum(1.0, lt / 0.06) * np.exp(-lt * 1.4)
            add_sfx(t_ev, hp * env * 0.30)
        elif et == "explode":
            ln = int(1.05 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 2)
            boom = np.sin(2 * math.pi * (220 * np.exp(-lt * 11.0) + 42) * lt) * np.exp(-lt * 8.5) * 0.55
            spray = rng.uniform(-1, 1, ln).astype(np.float32) * np.exp(-lt * 2.4) * 0.48
            add_sfx(t_ev, (boom + spray).astype(np.float32))
        elif et == "heartbeat":
            ln = int(0.28 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            hb = np.sin(2 * math.pi * (86 * np.exp(-lt * 12.0) + 34) * lt) * np.exp(-lt * 16.0) * 0.45
            add_sfx(t_ev, hb.astype(np.float32))
        elif et == "fever":
            ln = int(0.68 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            sig = np.zeros(ln, dtype=np.float32)
            for idx_n, freq in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5, 1568.0]):
                off = int(idx_n * 0.042 * sr)
                rem = ln - off
                if rem > 0:
                    t2 = np.arange(rem, dtype=np.float32) / sr
                    sig[off:] += np.sin(2 * math.pi * freq * t2) * np.exp(-t2 * 7.0) * 0.16
            add_sfx(t_ev, sig)
        elif et == "pop_god":
            ln = int(0.82 * sr)
            lt = np.arange(ln, dtype=np.float32) / sr
            rng = np.random.default_rng(seed=int(t_ev * 1000) + 5)
            pop = np.sin(2 * math.pi * (210 + 700 * np.minimum(1.0, lt / 0.075)) * lt) * np.exp(-lt * 14.0) * 0.65
            whoosh = np.sin(2 * math.pi * (500 + 1800 * lt) * lt) * np.exp(-lt * 6.0) * 0.12
            mist = np.diff(rng.uniform(-1, 1, ln).astype(np.float32), prepend=0.0) * np.exp(-lt * 3.8) * 0.25
            chime = (np.sin(2 * math.pi * 1046.5 * lt) + np.sin(2 * math.pi * 1568.0 * lt)) * np.exp(-lt * 5.0) * 0.18
            add_sfx(t_ev, (pop + whoosh + mist + chime).astype(np.float32))

    # Synthesize voiceover with auto-ducking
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
                    draw.text((px, y), tx, font=font, fill=(15, 23, 42, 255), stroke_width=outer, stroke_fill=(15, 23, 42, 255))
                else:
                    draw.text((px, y), tx, font=font, fill=(*col, 255), stroke_width=inner, stroke_fill=(15, 23, 42, 255))
                px += w

    # Subtle bottom gradient for crisp captions
    for gy in range(0, 380, 14):
        alpha = int(135 * (gy / 380.0) ** 1.4)
        draw.rectangle((0, H - 380 + gy, W, H - 380 + gy + 14), fill=(15, 23, 42, alpha))

    # Compact series progress badge: DAY 15 / 100 (drives repeat viewers & subscriptions!)
    draw.rounded_rectangle((34, 34, 274, 80), radius=12, fill=(220, 38, 38, 240), outline=(255, 255, 255, 235), width=2)
    draw.text((50, 42), "DAY 15 / 100", font=fonts["mini"], fill=(255, 255, 255, 255))

    # 0.0s Instant Visual Top Hook (pure swipe-stopper!)
    if hook_top:
        draw_rich_line(W // 2, 98, hook_top, fonts["hook"], outer=15, inner=6)

    # Kinetic Captions
    if sub_lines:
        age = max(0.0, t - seg_start)
        pop_y = int(20 * math.exp(-age * 20.0))
        base_y = 1425 if len(sub_lines) == 2 else 1480
        for li, line_tokens in enumerate(sub_lines):
            draw_rich_line(W // 2, base_y + li * 82 + pop_y, line_tokens, fonts["sub"], outer=13, inner=5)

    # Unobtrusive bottom badge: switches to subtle Subscribe + Request nudge in final 2.4s (zero retention drop!)
    if t >= total_dur - 2.4:
        badge_txt = "🔥 毎日新作！チャンネル登録＆コメ欄へ👇"
        outline_col = (250, 204, 21, 245)
        fill_col = (185, 28, 28, 225)
    else:
        badge_txt = "▼ 無料で遊べるリンクはコメント欄へ！"
        outline_col = (56, 189, 248, 230)
        fill_col = (15, 23, 42, 205)

    tw = draw.textlength(badge_txt, font=fonts["mini"])
    pad_x = 34
    bx0 = int((W - tw) / 2 - pad_x)
    bx1 = int((W + tw) / 2 + pad_x)
    draw.rounded_rectangle((bx0, 1662, bx1, 1718), radius=26, fill=fill_col, outline=outline_col, width=3)
    draw.text(((W - tw) / 2, 1676), badge_txt, font=fonts["mini"], fill=(255, 255, 255, 255))

    if flash > 0.02:
        draw.rectangle((0, 0, W, H), fill=(255, 255, 255, int(118 * flash)))

    prog = min(1.0, t / total_dur)
    draw.rectangle((0, H - 10, W, H), fill=(15, 23, 42, 150))
    draw.rectangle((0, H - 10, int(W * prog), H), fill=(250, 204, 21, 255))
    return Image.alpha_composite(img, overlay).convert("RGB")


def write_youtube_metadata(out_path: Path):
    src = ROOT / "shorts" / "day15" / "youtube_metadata.txt"
    if src.exists():
        out_path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def main():
    browser = find_browser()
    srv, port = start_static_server(ROOT)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dbg_port = s.getsockname()[1]
    profile_dir = tempfile.mkdtemp(prefix="cdp_day15_")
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
        cdp.call("Page.navigate", {"url": f"http://127.0.0.1:{port}/games/day15-fizz-3d/index.html?shorts=1"})

        for _ in range(80):
            time.sleep(0.15)
            if cdp.eval_js("typeof window.__stepFrame === 'function'"):
                break
        else:
            raise RuntimeError("Timed out waiting for __stepFrame")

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
        total_dur = 12.0
        total_frames = int(fps * total_dur)

        W_WHITE = (255, 255, 255)
        C_GOLD = (250, 204, 21)
        C_RED = (239, 68, 68)
        C_CYAN = (34, 211, 238)

        # Ultra-tight 12.0s high-retention loop structure
        segments = [
            (0.00, 0.72, [("振ったコーラ", C_GOLD), ("開けすぎたら…", C_RED)], []),
            (0.72, 2.80, [("振ったコーラ", C_GOLD), ("大噴射したｗ", C_RED)], [
                [("ブシュワァァ!!", C_RED), ("画面びしょ濡れｗ", W_WHITE)],
            ]),
            (2.80, 5.05, [("0.00mm 手前で", C_GOLD), ("止めろ!!", W_WHITE)], [
                [("泡が迫る…", W_WHITE), ("スロー神止め!!", C_CYAN)],
            ]),
            (5.05, 7.20, [("🔥 FIZZ FEVER!!", C_GOLD)], [
                [("無敵オーラで", W_WHITE), ("爆速ガス抜き!!", C_GOLD)],
            ]),
            (7.20, 8.85, [("✨ レア出現!!", C_GOLD), ("金シャンパン", W_WHITE)], [
                [("クリアで一気に", W_WHITE), ("+2 LV 飛び級!!", C_GOLD)],
            ]),
            (8.85, 12.00, [("🚀 成層圏ポォンッ!!", C_GOLD)], [
                [("何LVまで行ける？", C_CYAN), ("登録＆挑戦してね👇", W_WHITE)],
            ]),
        ]

        cut_times = [2.80, 7.20]
        impact_peaks = [0.72, 5.05, 8.85]
        sfx_cues = [
            (0.02, "fizz"),
            (0.72, "explode"),
            (2.85, "fizz"),
            (4.15, "heartbeat"),
            (4.55, "heartbeat"),
            (5.05, "fever"),
            (7.25, "fizz"),
            (8.85, "pop_god"),
        ]

        print(f"Capturing {total_frames} frames ({total_dur}s @ {fps}fps)...")
        released_s2 = False
        released_s3 = False
        for f_idx in range(total_frames):
            t = f_idx * dt_sec

            if f_idx == 0:
                # 0.0s Hook: Shaken Cola opening fast toward explosion!
                cdp.eval_js("window.__shortsDemo.startLevel(2, true, false); window.__shortsDemo.setOpen(true);")
            elif f_idx == int(0.72 * fps):
                cdp.eval_js("window.__shortsDemo.forceExplode();")
            elif f_idx == int(2.80 * fps):
                # Scene 2: LV.2 Cola daring 0.00mm climb -> release early enough to coast into ~0.96 slow-mo god stop!
                released_s2 = False
                cdp.eval_js("window.__shortsDemo.startLevel(2, true, false); window.__shortsDemo.setOpen(true);")
            elif int(2.80 * fps) < f_idx < int(5.05 * fps) and not released_s2:
                st_foam = cdp.eval_js("window.__shortsDemo.getState().foam")
                if st_foam is not None and st_foam >= 0.54:
                    released_s2 = True
                    cdp.eval_js("window.__shortsDemo.setOpen(false);")
            elif f_idx == int(5.05 * fps):
                # Ensure FEVER is active and dramatic at 5.05s
                cdp.eval_js("if (window.__shortsDemo.getState().feverTimer <= 0.1) window.__shortsDemo.triggerFever();")
            elif f_idx == int(7.20 * fps):
                # Scene 3: Rare Golden Champagne -> safe build-up -> Stratosphere S+ Pop!
                released_s3 = False
                cdp.eval_js("window.__shortsDemo.startLevel(3, true, true); window.__shortsDemo.setOpen(true);")
            elif int(7.20 * fps) < f_idx < int(8.85 * fps) and not released_s3:
                st_foam = cdp.eval_js("window.__shortsDemo.getState().foam")
                if st_foam is not None and st_foam >= 0.44:
                    released_s3 = True
                    cdp.eval_js("window.__shortsDemo.setOpen(false);")
            elif f_idx == int(8.85 * fps):
                cdp.eval_js("window.__shortsDemo.forceClear(0.18);")

            cdp.eval_js(f"window.__stepFrame({dt_sec:.6f});")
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
        print("Synthesizing audio (152 BPM fizzy groove + ASMR SFX + Keita voiceover)...")
        generate_audio(total_dur, sfx_cues, wav_path)

        out_mp4 = OUT_DIR / "day15_short.mp4"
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
