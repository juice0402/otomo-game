"""陽だまりの地図：承認済みの絵に描いてある陽だまりの場所を、低い解像度の地図にする（scene.json の fx.suns の1つにつき1枚）

- spots（机・壁）：明るさが近くより高い所 × 暖かい色（日の光）。min_l より暗い所（椅子の木など）は外す
- area（本棚・ブランケット）：柄の線を拾わないよう、明るさをぼかした広い形
- src：desk＝机の手前の層（マグをぬいた絵）を完成画面にのせて測る／room＝部屋の層（人のうしろの壁・椅子も見える）
- 白い点＋とうめい度（A＝陽だまりの強さ）の PNG。ゲームはこの形の中だけで光と影をゆらす（src/light.js）
- 範囲と外す所は fx.suns の rect・skip・cloth

使い方: python3 tools/art/make_sun_mask.py [キャラ] [--only=ID,ID]（ふだんは ch01。12/3 こはるから：キャラの scene.json と art.json の kv を使う）
- `cut` のある地図は、外す前の正本 art/sun/<ID>.png に書く（このあと tools/art/sun_cut.py で art/web へ・12/11 2周目）
- 作りなおすと前の地図と少し変わるので、変えたい地図だけ --only で
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
CHAR = next((a for a in sys.argv[1:] if not a.startswith("-")), "ch01")
SCENE = ROOT / f"chars/{CHAR}/scene.json"
# しおりは最初の完成画面で測った（陽だまりの形は変えていない）。ほかのキャラは art.json の kv
KV = ROOT / ("art/source/ch01-spring-kv.png" if CHAR == "ch01" else f"art/source/{json.loads((ROOT / f'chars/{CHAR}/art.json').read_text())['kv']}.png")
LAYERS = ROOT / "art/layers"


def picture(src):
    meta = json.loads((LAYERS / "layers.json").read_text())["layers"]
    layers = json.loads(SCENE.read_text())["layers"]
    pick = lambda slot: next(L["id"] for L in layers if L["slot"] == slot and not L.get("phase"))  # そのキャラの部屋・机（12/11 まで BG01 のままだった）
    if src == "room":
        return np.asarray(Image.open(LAYERS / meta[pick("room")]["file"]).convert("RGB")).astype(np.float32) / 255
    kv = Image.open(KV).convert("RGBA")  # 机は、ゲームで出す机の手前の層（マグをぬいた絵）を完成画面にのせてから測る
    m = meta[pick("desk")]
    kv.alpha_composite(Image.open(LAYERS / m["file"]).convert("RGBA"), tuple(m["anchor"][:2]))
    return np.asarray(kv.convert("RGB")).astype(np.float32) / 255


def one(cfg, im):
    x0, y0, w, h = cfg["rect"]
    L = 0.3 * im[..., 0] + 0.59 * im[..., 1] + 0.11 * im[..., 2]
    yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]]
    zone = np.zeros_like(L)
    zone[y0:y0 + h, x0:x0 + w] = 1
    for sx, sy, sw, sh in cfg.get("skip", []):   # マグ・本・花びんなど
        zone[sy:sy + sh, sx:sx + sw] = 0
    if "cloth" in cfg:                            # テーブルクロス（右下の三角）の上は外す
        (ax, ay), (bx, by) = cfg["cloth"]
        zone[(yy - ay) * (bx - ax) - (xx - ax) * (by - ay) > 0] = 0
    zone = gaussian_filter(zone, 10)              # ふちはやわらかく
    if cfg.get("mode", "spots") == "spots":
        hp = L - gaussian_filter(L, 22)           # 近くより明るい所
        warm = np.clip((im[..., 0] - im[..., 2] - 0.08) / 0.15, 0, 1)
        H = np.clip((hp - cfg.get("thr", 0.015)) / 0.06, 0, 1) * warm
        if "min_l" in cfg:
            H *= np.clip((gaussian_filter(L, 2) - cfg["min_l"]) / 0.08, 0, 1)
        M = gaussian_filter(H * zone, cfg.get("blur", 5))
    else:
        M = gaussian_filter(L ** 1.5 * zone, cfg.get("blur", 14))
    M = M[y0:y0 + h, x0:x0 + w]
    f = cfg.get("feather", 28)  # 四角のふちが見えないよう、ふちへ向かってうすく（となりの範囲と少し重ねる）
    ry = np.clip(np.minimum(np.arange(h), h - 1 - np.arange(h)) / f, 0, 1)
    rx = np.clip(np.minimum(np.arange(w), w - 1 - np.arange(w)) / f, 0, 1)
    edge = np.sin(np.minimum(ry[:, None], rx[None, :]) * np.pi / 2) ** 2
    M = np.clip(M / (np.percentile(M[M > 0.01], 98) + 1e-6), 0, 1) ** 0.85 * edge
    s = cfg.get("scale", 0.5)
    a = Image.fromarray((M * 255).astype(np.uint8)).resize((round(w * s), round(h * s)), Image.LANCZOS)
    out = Image.new("RGBA", a.size, (255, 255, 255, 0))
    out.putalpha(a)
    path = ROOT / cfg["mask"]
    if cfg.get("cut"):  # 外す前の正本へ（art/web は sun_cut.py が書く）
        path = ROOT / "art/sun" / path.name
        path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path, optimize=True)
    print(f"{path.relative_to(ROOT)} {a.size} {path.stat().st_size // 1024}KB 強い所 {(np.asarray(a) > 64).mean():.0%}")


def main():
    pics = {}
    only = next((a.split("=", 1)[1].split(",") for a in sys.argv[1:] if a.startswith("--only=")), None)
    for cfg in json.loads(SCENE.read_text())["fx"]["suns"]:
        if only and cfg["id"] not in only:
            continue
        if cfg["src"] not in pics:
            pics[cfg["src"]] = picture(cfg["src"])
        one(cfg, pics[cfg["src"]])


if __name__ == "__main__":
    main()
