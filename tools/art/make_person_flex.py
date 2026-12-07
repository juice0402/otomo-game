"""人の動きの地図（12/2 しょーくん「パーツも動く前提で」：顔・髪・首）。
人の層（art/layers/<ID>.png）の四角と同じ大きさの PNG を作る（art/web/FX_PERSON_FLEX.png・src/motion.js が読む）。
  R＝髪のゆれやすさ（横の髪の毛先ほど大きい。顔の差分〔目・口〕の所と前髪は 0＝差分とずれない）
  G＝人の形（Codex の人だけの絵の、緑でない所。動かすのはここだけ＝まわりのふちどり〔部屋の色〕は動かさない）
  B＝首のかたむきについてくる所（頭＝髪と顔は 1・体は 0・首でなめらかに）
  A＝255（色の変換をさせない）
使い方:  python3 tools/art/make_person_flex.py [chars/ch01/art.json]  （先に make_layers.py）
見る:    --show <出力.png>  で、地図を色にして人の絵に重ねた画像も作る
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]


def main(cfg_path, show=None):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    M = cfg["motion"]
    pid = cfg["person"]["id"]
    meta = json.loads((ROOT / "art/layers/layers.json").read_text(encoding="utf-8"))["layers"]
    x0, y0, w, h = meta[pid]["anchor"]
    lay = np.asarray(Image.open(ROOT / f"art/layers/{pid}.png").convert("RGBA")).astype(np.float32)
    kv = np.asarray(Image.open(ROOT / f"art/source/{cfg['kv']}.png").convert("RGB")).astype(np.float32)[y0:y0 + h, x0:x0 + w]
    a = lay[..., 3] / 255
    ys, xs = np.mgrid[y0:y0 + h, x0:x0 + w].astype(np.float32)
    r, g, b = kv[..., 0], kv[..., 1], kv[..., 2]
    lum = kv.mean(2)
    # 人の形は Codex の人だけの絵（緑の所が人の外）。人の層のすけ具合は、まわりのふちどり（部屋の色）もふくむので使わない
    src = np.asarray(Image.open(ROOT / f"art/source/{cfg['person']['src']}.png").convert("RGB")).astype(np.float32)[y0:y0 + h, x0:x0 + w]
    green = (src[..., 1] > 180) & (src[..., 0] < 110) & (src[..., 2] < 110)
    person = ndimage.binary_opening(~green, iterations=1)
    HO = (cfg["person"].get("halo") or {}).get("holes")
    if HO:  # 12/7 毛先のすき間（make_layers.py と同じ lib.hair_holes）も人の形＝原画の毛先が頭といっしょに動く（前は「人がよけた所」としてすけて、毛先が切れて見えた）
        sys.path.insert(0, str(ROOT / "tools/art"))
        from lib import hair_holes, matte
        full = np.asarray(Image.open(ROOT / f"art/source/{cfg['person']['src']}.png").convert("RGB")).astype(np.float32)
        hh = hair_holes(matte(full) > 0.5, HO, M.get("hair_below", 450) + M.get("hair_tail", 0))
        hh = ndimage.binary_dilation(hh, iterations=1)[y0:y0 + h, x0:x0 + w]
        person = person | hh
    # 肌（顔・耳・首・手）と髪（茶色で暗め）。髪は hair_below の行より上だけ（その下は服）
    skin = (r > 170) & (r - b > 25) & (g > 120) & person
    # 髪の色の決め方はキャラごとに art.json の motion で変えられる（明るい髪・黒い髪のキャラ。ふだんはしおりの値）
    rb0, rb1 = M.get("hair_rb", [8, 90])
    hair = (lum < M.get("hair_lum", 150)) & (r - b > rb0) & (r - b < rb1) & ~skin & person & (ys < M["hair_below"])
    hair = ndimage.binary_opening(hair, iterations=1)
    # 12/7 しょーくん「毛先が切れてる」：hair_below より下へのびた毛（こはるのおくれ毛）は動かず、上だけゆれて毛が hair_below の行で切れて見えた
    # → hair_tail 行ぶん下まで、同じ髪の色で上の髪とつながっている毛もゆらす（服の色は hair_rb で入らない）
    tail = M.get("hair_tail", 0)
    if tail:
        low = (lum < M.get("hair_lum", 150)) & (r - b > rb0) & (r - b < rb1) & ~skin & person & (ys >= M["hair_below"]) & (ys < M["hair_below"] + tail)
        yy_, xx_ = np.mgrid[-4:5, -4:5]
        low &= ~ndimage.binary_opening(low, structure=(xx_ * xx_ + yy_ * yy_) <= 16)  # 太いかたまり（服のかげ）は入れない＝細い毛だけ
        lab_t, _ = ndimage.label(hair | low, structure=np.ones((3, 3)))
        keep_ids = np.unique(lab_t[hair])
        hair = hair | (low & np.isin(lab_t, keep_ids[keep_ids > 0]))
    # 頭：髪と、顔（chin の行より上の肌）。中の穴（目・口・眉）はうめる
    head = hair | (skin & (ys < M["chin"]))
    head = ndimage.binary_closing(head, iterations=3)
    head = ndimage.binary_fill_holes(head)
    lab, n = ndimage.label(head)
    if n > 1:  # いちばん大きなかたまりだけ（本や手の肌をのぞく）
        sizes = ndimage.sum(np.ones_like(a), lab, index=np.arange(1, n + 1))
        head = lab == (1 + int(np.argmax(sizes)))
    # B：頭は 1・体は 0。首でなめらかに（neck＝[上の行, 下の行]）・人のまわりのすき間にも少し広げる
    B = head.astype(np.float32)
    B = ndimage.grey_dilation(B, size=(2 * M.get("spill", 4) + 1,) * 2)
    B = ndimage.gaussian_filter(B, M.get("soft", 3.0))
    n0, n1 = M["neck"]
    neck = np.clip((n1 - ys) / (n1 - n0), 0, 1)  # 首の所は上ほど頭についてくる
    B = np.where(ys > n0, np.minimum(B, neck), B)
    # R：横の髪の毛先ほどゆれる（root 行から tip 行へ 0→1）。顔の差分の所（parts の四角＋余白）と前髪（bangs の四角）は 0
    rt, tp = M["sway_rows"]
    R = hair.astype(np.float32) * np.clip((ys - rt) / (tp - rt), 0, 1) ** 1.3
    R = ndimage.grey_dilation(R, size=(5, 5))  # 動いた毛先のすぐ外も
    keep = np.zeros_like(R)
    for (bx0, by0, bx1, by1) in M["still"]:
        keep[max(0, by0 - y0):max(0, by1 - y0), max(0, bx0 - x0):max(0, bx1 - x0)] = 1
    keep = ndimage.gaussian_filter(keep, 6)
    R = ndimage.gaussian_filter(R, 2.0) * np.clip(1 - keep * 1.5, 0, 1)
    R = np.clip(R / max(R.max(), 1e-3), 0, 1)
    # G：人の形（ふちは少しなめらかに）
    G = ndimage.gaussian_filter(person.astype(np.float32), 0.7)
    out = np.stack([R, G, B, np.ones_like(R)], 2)
    dst = json.loads((Path(cfg_path).parent / "scene.json").read_text(encoding="utf-8"))["motion"]["flex"]  # キャラごと（scene の motion.flex）
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(ROOT / dst)
    print(f"{dst} {w}x{h}  髪 {int(hair.sum())} 点・頭 {int(head.sum())} 点")
    if show:
        base = lay[..., :3] * a[..., None] + 255 * (1 - a[..., None])
        vis = base * 0.45
        vis[..., 0] += R * 140
        vis[..., 2] += B * 120
        Image.fromarray(np.clip(vis, 0, 255).astype(np.uint8)).save(show)


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if not x.startswith("--")]
    show = sys.argv[sys.argv.index("--show") + 1] if "--show" in sys.argv else None
    if show in args:
        args.remove(show)
    main(args[0] if args else ROOT / "chars/ch01/art.json", show)
