"""Photograph every sample colour with the same Three.js viewer the shop uses.

    CHROME=/path/to/chrome python tools/garments/photos.py [model ...]"""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "app/seed/photos"
SHOTS = {"front": (-24, 1.0, 0.0), "back": (180 + 22, 1.0, 0.0), "detail": (-12, 2.1, 0.24)}
DETAIL = {"tote": (24, 1.9, -0.2)}
JS = """async ([model, look, shots]) => {
  const { createViewer } = await import('/js/viewer3d.js');
  const c = document.createElement('canvas');
  c.style.cssText = 'width:1600px;height:2000px';
  document.body.append(c);
  const v = await createViewer(c, `/models/${model}.glb`, look, { pixelRatio: 1 });
  const out = {};
  for (const [name, [angle, zoom, lift]] of Object.entries(shots)) {
    Object.assign(v, { angle, zoom, lift });
    v.render();
    out[name] = c.toDataURL('image/png').split(',')[1];
  }
  v.dispose();
  c.remove();
  return out;
}"""


class Static(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(ROOT / "app/static"), **k)

    def log_message(self, *a) -> None:
        pass


def look(product: dict, color: dict) -> dict:
    return {"color": color["hex"], "fabric": product["fabric"], **{k: color[k] for k in ("stripe", "button") if k in color}}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Static)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    products = json.loads((ROOT / "app/seed/catalog.json").read_text())["products"]
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        page = b.new_page()
        page.goto(f"http://127.0.0.1:{srv.server_port}/js/")
        for prod in products:
            if len(sys.argv) > 1 and prod["model"] not in sys.argv[1:]:
                continue
            for c in prod["colors"]:
                for name, data in page.evaluate(JS, [prod["model"], look(prod, c), {**SHOTS, "detail": DETAIL.get(prod["model"], SHOTS["detail"])}]).items():
                    f = OUT / f"{prod['slug']}--{c['key']}--{name}.webp"
                    Image.open(io.BytesIO(base64.b64decode(data))).save(f, quality=88, method=5)
                print(prod["slug"], c["key"])
        b.close()


if __name__ == "__main__":
    main()
