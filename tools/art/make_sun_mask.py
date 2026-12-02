"""陽だまりの地図：承認済みの完成画面に描いてある「机の陽だまり」の場所を、低い解像度の地図にする

- 明るさが近くより高い所 × 暖かい色（日の光）→ 机の上だけ（本・マグ・テーブルクロスは外す）
- 机はゲームの層（マグをぬいた絵）で測る。マグはゲームで置く所を外す
- 白い点＋とうめい度（A＝陽だまりの強さ）の PNG。ゲームはこの形の中だけで光と影をゆらす（src/light.js）
- 範囲と外す所は scene.json の fx.sun（rect・skip・cloth）

使い方: python3 tools/art/make_sun_mask.py
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
SCENE = ROOT / "chars/ch01/scene.json"
KV = ROOT / "art/source/ch01-spring-kv.png"
OUT = ROOT / "art/web/FX_SUN_MASK.png"


def main():
    cfg = json.loads(SCENE.read_text())["fx"]["sun"]
    x0, y0, w, h = cfg["rect"]
    # 机は、ゲームで出す机の手前の層（マグをぬいた絵）を完成画面にのせてから測る
    kv = Image.open(KV).convert("RGBA")
    meta = json.loads((ROOT / "art/layers/layers.json").read_text())["layers"]["BG01_DESK_FG"]
    kv.alpha_composite(Image.open(ROOT / "art/layers" / meta["file"]).convert("RGBA"), tuple(meta["anchor"][:2]))
    im = np.asarray(kv.convert("RGB")).astype(np.float32) / 255
    L = 0.3 * im[..., 0] + 0.59 * im[..., 1] + 0.11 * im[..., 2]
    hp = L - gaussian_filter(L, 22)              # 近くより明るい所
    warm = np.clip((im[..., 0] - im[..., 2] - 0.08) / 0.15, 0, 1)  # 日の光の暖かい色
    H = np.clip((hp - cfg.get("thr", 0.015)) / 0.06, 0, 1) * warm
    yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]]
    zone = np.zeros_like(L)
    zone[y0:y0 + h, x0:x0 + w] = 1
    for sx, sy, sw, sh in cfg.get("skip", []):   # マグ・本など
        zone[sy:sy + sh, sx:sx + sw] = 0
    if "cloth" in cfg:                            # テーブルクロス（右下の三角）の上は外す
        (ax, ay), (bx, by) = cfg["cloth"]
        zone[(yy - ay) * (bx - ax) - (xx - ax) * (by - ay) > 0] = 0
    zone = gaussian_filter(zone, 10)              # ふちはやわらかく
    M = gaussian_filter(H * zone, cfg.get("blur", 5))
    M = np.clip(M / np.percentile(M[M > 0.01], 98), 0, 1) ** 0.85
    M = M[y0:y0 + h, x0:x0 + w]
    s = cfg.get("scale", 0.5)
    a = Image.fromarray((M * 255).astype(np.uint8)).resize((round(w * s), round(h * s)), Image.LANCZOS)
    out = Image.new("RGBA", a.size, (255, 255, 255, 0))
    out.putalpha(a)
    out.save(OUT, optimize=True)
    print(f"{OUT.relative_to(ROOT)} {a.size} {OUT.stat().st_size // 1024}KB 強い所 {(np.asarray(a) > 64).mean():.0%}")


if __name__ == "__main__":
    main()
