"""窓の外の木のゆれ方の地図（src/trees.js が読む）

- R＝ゆれる大きさ（0〜1）：木の場所（scene.json の fx.trees.zones）× 幹のつけね（base）から遠いほど大きく。color が green の所は黄緑の葉だけ
- G＝ゆれのずれ（0〜1）：木ごとの phase（木の中はいっしょにゆれる。場所ごとにずらすと、さざなみに見えた 12/2）＋枝先ほどほんの少しおくれる
- 家・電柱・塀と道（fx.trees.keep）は 0（動かさない）。keep_any は色で見分けない木（桜）だけに効く（枝先のうしろの家）
- 座標はガラスの外わくの中。scale 倍の細かさの PNG（ゆれはなめらかなので小さくてよい）

使い方: python3 tools/art/make_tree_flex.py [キャラ]（ふだんは ch01）
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
SCENE = ROOT / f"chars/{next((a for a in sys.argv[1:] if not a.startswith('-')), 'ch01')}/scene.json"


def main():
    scene = json.loads(SCENE.read_text())
    cfg = scene["fx"]["trees"]
    meta = json.loads((ROOT / "art/layers/layers.json").read_text())
    gx, gy, gw, gh = scene.get("glass") or meta.get("scenes", {}).get(SCENE.parent.name, {}).get("glass") or meta["glass"]  # キャラごとのガラス（make_layers の scenes.<キャラ>）
    im = np.asarray(Image.open(ROOT / "art/layers" / meta["layers"][next(L["id"] for L in scene["layers"] if L.get("slot") == "window" and L.get("phase") != "night")]["file"]).convert("RGB")).astype(np.float32) / 255
    g = im if im.shape[:2] == (gh, gw) else im[gy:gy + gh, gx:gx + gw]  # 窓の外の層は 12/3 からガラスの外わくだけ
    r, gr, b = g[..., 0], g[..., 1], g[..., 2]
    sat = g.max(2) - g.min(2)
    green = gaussian_filter(np.clip(((gr - b) - 0.06) / 0.08, 0, 1) * np.clip((sat - 0.12) / 0.08, 0, 1), 2)
    # pink＝桜の花と枝（赤みのある所）だけ。うしろのビル（灰色・青）は動かさない（12/5 あおいの窓：桜がビルの前にかかる）
    pink = gaussian_filter(np.clip(((r - gr) - 0.025) / 0.05, 0, 1) * np.clip((sat - 0.05) / 0.06, 0, 1), 2)
    yy, xx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    def keep_mask(rects):
        k = np.ones((gh, gw), np.float32)
        for x, y, w, h in rects:
            k[max(0, y):y + h, max(0, x):x + w] = 0
        return gaussian_filter(k, 6)

    keep_any = keep_mask(cfg.get("keep_any", []))  # 色で見分けない所（桜）だけ外す所：桜の枝先のうしろの左の家
    R = np.zeros((gh, gw), np.float32)
    P = np.zeros((gh, gw), np.float32)  # ずれ（木ごと）
    for z in cfg["zones"]:
        x, y, w, h = z["box"]
        if z["shape"] == "ellipse":
            inside = (((xx - (x + w / 2)) / (w / 2)) ** 2 + ((yy - (y + h / 2)) / (h / 2)) ** 2 < 1).astype(np.float32)
        else:
            inside = ((xx >= x) & (xx < x + w) & (yy >= y) & (yy < y + h)).astype(np.float32)
        inside = gaussian_filter(inside, 14)
        d = np.hypot(xx - z["base"][0], yy - z["base"][1])
        far = np.clip((d - 40) / (z["dmax"] - 40), 0, 1) ** 0.8
        col = green if z["color"] == "green" else pink * keep_any if z["color"] == "pink" else keep_any
        c = inside * far * col * z["w"]
        P = np.where(c > R, z.get("phase", 0.0) + 0.08 * far, P)
        R = np.maximum(R, c)
    R *= keep_mask(cfg["keep"])
    R = gaussian_filter(R, 4)
    G = gaussian_filter(P, 20)  # 木と木のさかいもなめらかに
    s = cfg.get("scale", 0.5)
    size = (round(gw * s), round(gh * s))
    rgba = np.zeros((gh, gw, 4), np.uint8)
    rgba[..., 0] = np.clip(R, 0, 1) * 255
    rgba[..., 1] = np.clip(G, 0, 1) * 255
    rgba[..., 3] = 255
    out = ROOT / cfg["flex"]
    Image.fromarray(rgba).resize(size, Image.BILINEAR).save(out, optimize=True)
    print(f"{out.relative_to(ROOT)} {size} {out.stat().st_size // 1024}KB 動く所 {(R > 0.15).mean():.0%}")


if __name__ == "__main__":
    main()
