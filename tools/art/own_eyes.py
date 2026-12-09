"""服ごとの目（12/10）：服の透明の絵から目だけ変えた絵（Codex・髪は1本も動かさない）で、表情・まばたきの差分を作る。

12/9 22:31 しょーくん「表情を変えた時に、まだ目尻が髪の毛に残ってたり、髪の位置が少し変わってたりする」：
原画から作った表情の差分（髪の毛の位置が服の絵とちがう）を全部の服で使いまわしていた
→ art.json の outfits の expr＝{気分: art/source の名前}。差分は「服の絵とちがう所」だけ（1 点の毛のずれは opening で消す）。
   中身は表情の絵そのもの（髪も服の絵と同じなので、多めにぬっても見た目は変わらない）。
層の名前は <服の ID>_EYE_<気分>（_EYES・_BLINK を名前に入れない＝hair_base.face_overlays に入れない）。
小さな差分の絵は、服ごとに1枚にまとめる（pack_sheets・アーティファクトは1つの版が 511 ファイルまで）。
"""
import json

import numpy as np
from PIL import Image
from scipy import ndimage

from lib import OUT, SRC, WEB, lid_shape, save


def pick(v, i):
    return v[i] if isinstance(v, list) else v


def face_shapes(F, shape, name):
    """art.json の face.shapes の形（make_layers の shapes と同じ）"""
    if isinstance(name, list):
        return [r for n in name for r in face_shapes(F, shape, n)]
    s = F["shapes"][name]
    dy = s.get("dy", 0)
    if s["on"] == "mouth":
        return [lid_shape(shape, F["mouth"], s["pad"], s["up"], s["down"])]
    eyes = [F["eyes"]["left"], F["eyes"]["right"]]
    return [lid_shape(shape, [[x, y + pick(dy, i)] for x, y in c], pick(s["pad"], i), pick(s["up"], i), pick(s["down"], i))
            for i, c in enumerate(eyes)]


def own_eyes(O, rgba, fld, zw, skinish, ez, F, shape, layers, night):
    """O＝art.json の服・rgba＝服の透明の絵（そのまま）・fld と zw＝服の色の比（服の層＝絵×exp(fld×zw)）・ez＝目のまわりと頬
    表情の絵は、目のまわりの肌（閉じたまぶたなど・服の絵では目だった所）にも比をかける（12/10：かけないと、まぶたが白っぽいしみに見えた）"""
    zone = ndimage.binary_dilation(ez, iterations=4)
    cheeks = np.maximum.reduce(face_shapes(F, shape, "cheeks")) > 0.05
    for mood, name in O["expr"].items():
        e = np.asarray(Image.open(SRC / f"{name}.png").convert("RGBA")).astype(np.float32)
        if e.shape != rgba.shape:
            raise SystemExit(f"{name}.png の大きさが服の絵とちがう")
        d = np.maximum(np.abs(e[..., :3] - rgba[..., :3]).max(2), np.abs(e[..., 3] - rgba[..., 3]))
        m = (d > O.get("expr_thr", 22)) & zone
        m = ndimage.binary_opening(m, iterations=1)  # 毛のふちの 1 点のずれ（細い線）は入れない
        lab, n = ndimage.label(m, structure=np.ones((3, 3)))
        if n:
            sz = np.bincount(lab.ravel()); sz[0] = 0
            m = np.isin(lab, np.nonzero(sz >= 15)[0])
        m = ndimage.binary_fill_holes(ndimage.binary_closing(m, iterations=2))
        m = ndimage.binary_dilation(m, iterations=3) & zone
        a = np.clip(ndimage.gaussian_filter(m.astype(np.float32), 1.0) * 1.5, 0, 1)
        # 頬の赤み（色がうすく変わる所）：ぼかしたちがいで
        ds = ndimage.gaussian_filter(np.abs(e[..., :3] - rgba[..., :3]).mean(2), 3.0)
        blush = (ds > 3.0) & cheeks & zone
        if blush.any():
            a = np.maximum(a, np.clip(ndimage.gaussian_filter(blush.astype(np.float32), 3.0) * 1.5, 0, 1))
        a = a * (rgba[..., 3] > 250) * (e[..., 3] > 250)  # 人の中だけ
        er = e[..., :3]
        sk = np.clip(ndimage.gaussian_filter(skinish(er).astype(np.float32), 1.0), 0, 1) * np.clip(ndimage.gaussian_filter(ez.astype(np.float32), 3.0), 0, 1)
        rgb = np.clip(er * np.exp(fld * np.maximum(zw, sk[..., None])), 0, 255)
        pid = f"{O['id']}_EYE_{mood.upper()}"
        save(pid, rgb, a, layers)
        if night is not None:
            save(pid + "_NIGHT", rgb * night, a, layers)
        print(f"  {pid}：{name}（ちがう所 {int((a > 0.5).sum())} 点）")


def pack_sheets(layers, cfg):
    """服ごとの目の差分（<服>_EYE_*・夜も）を1枚の WebP にまとめる。layers[k]["sheet"]＝[まとめた名前, x, y]"""
    web = cfg.get("web", {})
    q, aq = web.get("hq_quality", 96), 100
    for O in cfg.get("outfits", []):
        keys = sorted(k for k in layers if k.startswith(O["id"] + "_EYE_"))
        if not keys:
            continue
        ims = [Image.open(OUT / layers[k]["file"]).convert("RGBA") for k in keys]
        pad = 4
        W = max(im.width for im in ims)
        H = sum(im.height + pad for im in ims)
        sheet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        y = 0
        name = f"{O['id']}_EYES_SHEET"
        for k, im in zip(keys, ims):
            sheet.paste(im, (0, y))
            layers[k]["sheet"] = [name, 0, y]
            (WEB / f"{k}.webp").unlink(missing_ok=True)
            y += im.height + pad
        sheet.save(WEB / f"{name}.webp", "WEBP", quality=q, alpha_quality=aq, method=6)
        print(name, f"{len(keys)} 枚", f"{(WEB / f'{name}.webp').stat().st_size // 1024}KB")
    path = OUT / "layers.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    for k, v in layers.items():
        if "sheet" in v:
            meta["layers"][k] = v
    # 前に作った目で、いまはない物（expr から外した気分・服）は消す（12/10：古い場所のまま残り、まとめた絵のちがう所を出していた）
    for O in cfg.get("outfits", []):
        for k in [k for k in meta["layers"] if k.startswith(O["id"] + "_EYE_") and k not in layers]:
            del meta["layers"][k]
            print("古い目の層を消した", k)
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
