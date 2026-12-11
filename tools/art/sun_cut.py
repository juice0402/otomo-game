"""陽だまりの地図から、物の上を外す（12/11 しょーくん「日光のゆらぎの範囲を全部点検」）。
陽だまりのゆれは「絵に描いてある光の所だけ」。地図（art/web/FX_SUN_*.png）が写真の白いふち・植木ばち・机の本の山・椅子の背の木などを
半分だけ拾っていて、物の途中で光がゆれたり止まったりした → scene の fx.suns の `cut` に書いた所を外す。
  cut の形：{"rect": [x, y, 幅, 高さ]}・{"poly": [[x, y], ...]}（舞台の点＝1536×1024）・{"leaf": true}（部屋の絵の緑の葉）
           ・{"leaf": true, "in": [x, y, 幅, 高さ]}（その中の葉だけ。本だなの緑の本を葉とまちがえないように・12/11 2周目）
           ・{"halo": 点, "dark": 明るさ}（暗い物〔椅子など〕から その点までのかべ＝物の形をなぞる光の帯）
           ・{"glass": true}（部屋の絵のない所＝窓のガラス。光が外の景色の上にのらないように・12/11 2周目）
  四角で外すと、物のない所にまっすぐな光の切れ目ができる → 物の形にそった poly にする（12/11 2周目）
  `cut_feather`：外す所のふちのぼかし（点・ふつう 4）。rect・poly に "feather" を書くと、その形だけ広くぼかす
  地図を作りなおすときは make_sun_mask.py --only=ID（cut のある地図は art/sun に書く）→ このツール
地図の正本は art/sun/<ID>.png（外す前の地図。はじめて動かしたときに art/web から写す）。何回動かしても同じ結果。
使い方: python3 tools/art/sun_cut.py ch01  （そのあと node tools/build.mjs）
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, binary_dilation

ROOT = Path(__file__).resolve().parents[2]
CHAR = next((a for a in sys.argv[1:] if not a.startswith("-")), "ch01")
SCENE = json.loads((ROOT / f"chars/{CHAR}/scene.json").read_text())
LAYERS = ROOT / "art/layers"


def room(alpha=False):
    meta = json.loads((LAYERS / "layers.json").read_text())["layers"]
    rid = next(L["id"] for L in SCENE["layers"] if L["slot"] == "room" and not L.get("phase"))
    im = Image.open(LAYERS / meta[rid]["file"])
    if alpha:
        return np.asarray(im.convert("RGBA"))[..., 3].astype(np.float32) / 255
    return np.asarray(im.convert("RGB")).astype(np.float32) / 255


def main():
    pic = None
    alpha = None
    for cfg in SCENE["fx"]["suns"]:
        if not cfg.get("cut"):
            continue
        web = ROOT / cfg["mask"]
        orig = ROOT / "art/sun" / web.name
        if not orig.exists():
            orig.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(web, orig)
        src = Image.open(orig).convert("RGBA")
        x0, y0, w, h = cfg["rect"]
        a = np.asarray(src.getchannel("A").resize((w, h), Image.LANCZOS)).astype(np.float32) / 255
        cut = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(cut)
        leaf = np.zeros((h, w), np.float32)
        for c in cfg["cut"]:
            if ("rect" in c or "poly" in c) and c.get("feather"):
                # その形だけ広くぼかす（花びんの花のように、ふちがはっきりしない物のかげ・12/11 2周目）
                t = Image.new("L", (w, h), 0)
                td = ImageDraw.Draw(t)
                if "rect" in c:
                    x, y, cw, ch = c["rect"]
                    td.rectangle([x - x0, y - y0, x - x0 + cw - 1, y - y0 + ch - 1], fill=255)
                else:
                    td.polygon([(px - x0, py - y0) for px, py in c["poly"]], fill=255)
                leaf = np.maximum(leaf, gaussian_filter(np.asarray(t).astype(np.float32) / 255, c["feather"]))
            elif "rect" in c:
                x, y, cw, ch = c["rect"]
                d.rectangle([x - x0, y - y0, x - x0 + cw - 1, y - y0 + ch - 1], fill=255)
            elif "poly" in c:
                d.polygon([(px - x0, py - y0) for px, py in c["poly"]], fill=255)
            elif c.get("leaf"):
                if pic is None:
                    pic = room()
                im = pic[max(0, y0):y0 + h, max(0, x0):x0 + w]
                g = np.zeros((h, w), np.float32)
                hh, ww = im.shape[:2]
                # 緑の葉：(緑−青) ＋ 0.8×(緑−赤) が大きい所（葉 +7〜+59・かべ・紙・植木ばち・木は −14〜−2。12/11 に部屋の絵で測った）
                sm = gaussian_filter(im, (1.5, 1.5, 0)) * 255
                score = (sm[..., 1] - sm[..., 2]) + 0.8 * (sm[..., 1] - sm[..., 0])
                g[max(0, -y0):max(0, -y0) + hh, max(0, -x0):max(0, -x0) + ww] = score > 4
                if c.get("in"):
                    ix, iy, iw, ih = c["in"]
                    keep = np.zeros((h, w), bool)
                    keep[max(0, iy - y0):max(0, iy - y0 + ih), max(0, ix - x0):max(0, ix - x0 + iw)] = True
                    g = g * keep
                leaf = np.maximum(leaf, binary_dilation(g > 0, iterations=3).astype(np.float32))
            elif c.get("glass"):
                # 部屋の絵がすけている所（窓）。光をのせると外の景色の上に陽だまりが出る
                if alpha is None:
                    alpha = room(True)
                ra = np.ones((h, w), np.float32)
                sub = alpha[max(0, y0):y0 + h, max(0, x0):x0 + w]
                ra[max(0, -y0):max(0, -y0) + sub.shape[0], max(0, -x0):max(0, -x0) + sub.shape[1]] = sub
                leaf = np.maximum(leaf, binary_dilation(ra < 0.99, iterations=2).astype(np.float32))
            elif c.get("halo"):
                # 暗い物（椅子・たんすのふち・窓わく）のまわりのかべ：「近くより明るい」で拾った光の帯が物の形をなぞっていた → 物から halo 点までは外す
                if pic is None:
                    pic = room()
                im = pic[max(0, y0):y0 + h, max(0, x0):x0 + w]
                L = gaussian_filter(0.3 * im[..., 0] + 0.59 * im[..., 1] + 0.11 * im[..., 2], 2)
                dk = np.zeros((h, w), bool)
                hh, ww = L.shape
                dk[max(0, -y0):max(0, -y0) + hh, max(0, -x0):max(0, -x0) + ww] = L < c.get("dark", cfg.get("min_l", 0.5))
                leaf = np.maximum(leaf, binary_dilation(dk, iterations=int(c["halo"])).astype(np.float32))
        k = np.maximum(np.asarray(cut).astype(np.float32) / 255, leaf)
        k = gaussian_filter(k, cfg.get("cut_feather", 4))
        out = a * (1 - np.clip(k, 0, 1))
        img = Image.new("RGBA", src.size, (255, 255, 255, 0))
        img.putalpha(Image.fromarray((out * 255).round().astype(np.uint8)).resize(src.size, Image.LANCZOS))
        img.save(web, optimize=True)
        print(f"{web.relative_to(ROOT)} {src.size} 外した所 {(k > 0.5).mean():.1%}・残り {(out > 0.25).mean():.1%}（前 {(a > 0.25).mean():.1%}）")


if __name__ == "__main__":
    main()
