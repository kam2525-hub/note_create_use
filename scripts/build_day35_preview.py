#!/usr/bin/env python3
"""Bundle Day 35 限界スウィッシュ 3D (SWISH BREAK 3D) into a 100% self-contained single HTML file."""

import base64
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME_DIR = ROOT / "games" / "day35-swish-break-3d"
ASSETS_DIR = GAME_DIR / "assets"


def build_preview(out_path: Path):
    html = (GAME_DIR / "index.html").read_text(encoding="utf-8")
    three_js = (GAME_DIR / "three.min.js").read_text(encoding="utf-8")
    gltf_js = (GAME_DIR / "GLTFLoader.js").read_text(encoding="utf-8")

    embedded = {}
    for key in ("arena", "hoop_gear", "props"):
        glb_path = ASSETS_DIR / f"{key}.glb"
        embedded[key] = base64.b64encode(glb_path.read_bytes()).decode("ascii")

    embed_script = f"<script>window.__EMBEDDED_GLBS__ = {json.dumps(embedded)};</script>"
    three_tag = f"<script>{three_js}</script>"
    gltf_tag = f"<script>{gltf_js}</script>"

    bundled = html.replace('<script src="./three.min.js"></script>', f"{embed_script}\n{three_tag}")
    bundled = bundled.replace('<script src="./GLTFLoader.js"></script>', gltf_tag)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(bundled, encoding="utf-8")
    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"[BUNDLE] Wrote {out_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    default_out = Path(r"C:\Users\akeer.AKERU\.gemini\antigravity\brain\4ba75e85-59e1-4f65-9c20-3729aa9496ed\day35_swish_break_3d_preview.html")
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else default_out
    build_preview(target)
