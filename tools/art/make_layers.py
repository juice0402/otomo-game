"""しおり・春の午後の層を作る（Codex の絵 → 透明つきの層）。

使い方:  python3 tools/art/make_layers.py
入力:    art/source/ の PNG（Codex の絵のまま）
出力:    art/layers/<ID>.png（透明つき・要る所だけに切る）と art/layers/layers.json（元の絵 1536×1024 での位置）
         art/web/<ID>.webp（ゲームで読む形・試し）

やっていること
- 緑 #00FF00 を抜いて、ふちの緑を消す
- 人とマグは、Codex の絵の形だけを使い、色は承認済みの完成画面（KV）からとる
  （Codex の編集で色が濃く・赤くなるため。位置のずれはないことを確かめてある）
- 部屋は、消していない所で KV の色に合わせる
- 窓の外は、窓ガラスの所の色の平均と幅を KV に合わせる
- 机の手前は、部屋の絵の机のふちから下を切る（人の層の下のふちをかくす）
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "art" / "source"
OUT = ROOT / "art" / "layers"
WEB = ROOT / "art" / "web"


def load(name):
    return np.asarray(Image.open(SRC / f"{name}.png").convert("RGB")).astype(np.float32)


def matte(a, t0=30.0, t1=90.0):
    """緑の強さから透明度を作る（1＝絵・0＝緑）。"""
    s = a[..., 1] - np.maximum(a[..., 0], a[..., 2])
    return 1.0 - np.clip((s - t0) / (t1 - t0), 0.0, 1.0)


def despill(a):
    out = a.copy()
    out[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 6)
    return out


def soften(alpha, grow=1, blur=0.7):
    al = ndimage.grey_dilation(alpha, size=(2 * grow + 1, 2 * grow + 1)) if grow else alpha
    return np.clip(ndimage.gaussian_filter(al, blur), 0.0, 1.0)


def edge_from_inside(rgb, alpha_raw, inner_at=0.98, depth=2):
    """ふち（半とうめい）の色を、いちばん近い内側の色にする。うしろの色の線が残らない。"""
    inner = ndimage.binary_erosion(alpha_raw > inner_at, iterations=depth)
    _, idx = ndimage.distance_transform_edt(~inner, return_indices=True)
    fixed = rgb[idx[0], idx[1]]
    return np.where(inner[..., None], rgb, fixed)


def face_patch(kv, layers, names, region, ellipses=None):
    """names: {元の絵の名前: 層の ID}。同じ組は同じ大きさ・位置で切る。
    ellipses を渡すと、変わった所ではなく、そのだ円（目のまわり）だけを使う（前髪の描きなおしで線が出ないように）"""
    names = {n: i for n, i in names.items() if (SRC / f"{n}.png").exists()}
    if not names:
        return
    y0, y1, x0, x1 = region
    area = np.zeros(kv.shape[:2], bool)
    area[y0:y1, x0:x1] = True
    imgs = {n: load(n) for n in names}
    changed = np.zeros(area.shape, bool)
    for a in imgs.values():
        changed |= area & (np.abs(a - kv).mean(2) > 18)
    changed = ndimage.binary_opening(changed, iterations=1)
    ys, xs = np.nonzero(changed)
    box = np.zeros(area.shape, bool)
    box[max(ys.min() - 10, y0):min(ys.max() + 11, y1), max(xs.min() - 10, x0):min(xs.max() + 11, x1)] = True
    if ellipses:
        yy, xx = np.mgrid[0:area.shape[0], 0:area.shape[1]]
        core = np.zeros(area.shape, bool)
        for cx, cy, rx, ry in ellipses:
            core |= ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1
        box = ndimage.binary_dilation(core, iterations=14)
        alpha = np.clip(ndimage.gaussian_filter(core.astype(np.float32), 5) * 1.4, 0, 1) * box
    else:
        core = ndimage.binary_dilation(changed, iterations=8) & box
        alpha = np.clip(ndimage.gaussian_filter(core.astype(np.float32), 4) * 1.6, 0, 1) * box
    ring = box & ~ndimage.binary_dilation(changed, iterations=4)
    for n, id_ in names.items():
        save(id_, fit_color(imgs[n], kv, ring), alpha, layers)


def fit_color(src, ref, mask):
    """色ごとに ref ≒ a*src + b を合わせる。"""
    out = src.copy()
    for c in range(3):
        x, y = src[..., c][mask], ref[..., c][mask]
        a, b = np.polyfit(x, y, 1)
        out[..., c] = a * src[..., c] + b
    return np.clip(out, 0, 255)


def match_stats(src, ref, src_mask, ref_mask):
    out = src.copy()
    for c in range(3):
        s, r = src[..., c][src_mask], ref[..., c][ref_mask]
        out[..., c] = (src[..., c] - s.mean()) / (s.std() + 1e-6) * r.std() + r.mean()
    return np.clip(out, 0, 255)


def save(id_, rgb, alpha, layers, crop=True):
    h, w = alpha.shape
    if crop:
        ys, xs = np.nonzero(alpha > 0.01)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    else:
        y0, y1, x0, x1 = 0, h, 0, w
    rgba = np.dstack([rgb, alpha * 255.0])[y0:y1, x0:x1]
    Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), "RGBA").save(OUT / f"{id_}.png", optimize=True)
    layers[id_] = {"file": f"{id_}.png", "anchor": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]}
    return y0, y1


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    kv = load("ch01-spring-kv")
    room, person, window, mug = (load(n) for n in ("bg01-room-day", "ch01-read-base", "bg01-window-spring-day", "bg01-prop-mug"))
    layers = {}

    # マグ：形は Codex、色は KV。動かすので、ふちの色は内側から広げて机の色を残さない
    ma = soften(matte(mug), grow=0, blur=0.8)
    save("BG01_PROP_MUG", edge_from_inside(kv, matte(mug)), ma, layers)

    # マグの影：KV と部屋（マグなし）の明るさの比から、マグの下の影だけを取り出す
    x0, y0, w0, h0 = layers["BG01_PROP_MUG"]["anchor"]
    shadow = np.zeros(ma.shape, np.float32)
    ys, ye, xs, xe = y0 + h0 - 40, min(y0 + h0 + 45, ma.shape[0]), x0 - 30, x0 + w0 + 40
    roomL = load("bg01-room-day").mean(2)
    shadow[ys:ye, xs:xe] = np.clip(1 - (kv[ys:ye, xs:xe].mean(2) + 1) / (roomL[ys:ye, xs:xe] + 1), 0, 1)
    shadow = np.clip((shadow - 0.06) / 0.6, 0, 0.85)
    hidden_by_mug = matte(mug) > 0.02
    _, idx = ndimage.distance_transform_edt(hidden_by_mug, return_indices=True)
    shadow = np.where(hidden_by_mug, shadow[idx[0], idx[1]], shadow)
    shadow = np.clip(ndimage.gaussian_filter(shadow, 1.5), 0, 1)
    shadow[:ys] = 0
    dark = np.zeros(kv.shape, np.float32) + np.array([38, 22, 12], np.float32)
    save("BG01_PROP_MUG_SHADOW", dark, shadow, layers)

    # 人：形は Codex、色は KV。KV でマグにかくれていた袖は、Codex の絵を KV の色に合わせて使う
    # ふちは内側の色を広げる（KV のうしろの椅子や緑が細い線で残らないように）
    pm = matte(person)
    pa = soften(pm, grow=0, blur=0.8)
    hidden = ndimage.binary_dilation(ma > 0.01, iterations=6)
    person_fit = fit_color(despill(person), kv, (pm > 0.99) & ~ndimage.binary_dilation(hidden, iterations=10))
    w = np.clip(ndimage.gaussian_filter(hidden.astype(np.float32), 3), 0, 1)[..., None]
    person_rgb = edge_from_inside(kv * (1 - w) + person_fit * w, pm)
    _, person_bottom = save("CH01_READ_BASE", person_rgb, pa, layers)

    # 部屋：窓ガラスを透明に。消していない所で KV の色に合わせる
    ra = soften(matte(room), grow=0, blur=0.6)
    keep = (ra > 0.99) & ~ndimage.binary_dilation(pa > 0.01, iterations=12) & ~ndimage.binary_dilation(ma > 0.01, iterations=40)
    room_c = fit_color(despill(room), kv, keep)
    save("BG01_ROOM_DAY", room_c, ra, layers, crop=False)

    # 窓の外：ガラスの所（人のうしろ以外）の色を KV に合わせる
    glass = (ra < 0.01) & (pa < 0.01)
    window_c = match_stats(window, kv, glass, glass)
    save("BG01_WINDOW_SPRING_DAY", window_c, np.ones(ra.shape, np.float32), layers, crop=False)

    # 机の手前：人の層の下のふち（机のふち）の少し上から下
    desk_y = int(person_bottom) - 4
    da = np.zeros(ra.shape, np.float32)
    da[desk_y:] = 1.0
    save("BG01_DESK_FG", room_c, da, layers)

    # 夜（届いていれば）：部屋・机の手前・窓の外
    if (SRC / "bg01-room-night.png").exists():
        rn = load("bg01-room-night")
        rna = soften(matte(rn), grow=0, blur=0.6)
        rn_c = despill(rn)
        save("BG01_ROOM_NIGHT", rn_c, rna, layers, crop=False)
        save("BG01_DESK_FG_NIGHT", rn_c, da, layers)
    if (SRC / "bg01-window-night.png").exists():
        save("BG01_WINDOW_NIGHT", load("bg01-window-night"), np.ones(ra.shape, np.float32), layers, crop=False)

    # 夜の人：昼の窓のうしろからの光で明るくなった髪のふちをおさえる（形と色はそのまま・Claude の加工）
    inside = pa > 0.5
    dist = ndimage.distance_transform_edt(inside)
    lum = person_rgb.mean(2)
    inner = inside & (dist > 8)
    inner_lum = ndimage.gaussian_filter(np.where(inner, lum, 0), 10) / (ndimage.gaussian_filter(inner.astype(np.float32), 10) + 1e-3)
    band = np.clip((9 - dist) / 9, 0, 1) * inside
    k = 1 - np.clip(np.clip(lum - inner_lum - 6, 0, None) / (lum + 1), 0, 0.6) * band
    save("CH01_READ_BASE_NIGHT", person_rgb * k[..., None], pa, layers)

    # 顔の差分（届いていれば）：変わった所のまわりだけを切り、色を KV に合わせ、ふちをぼかして重ねる
    # 目と口は別々に切る（こっちを見る目と話す口を組み合わせられるように）
    EYES = (240, 360, 775, 985)   # 眉の少し上〜鼻の上
    MOUTH = (350, 430, 815, 965)  # 鼻の下〜あご
    face_patch(kv, layers, {"ch01-read-blink-02": "CH01_READ_BLINK_02", "ch01-read-blink-03": "CH01_READ_BLINK_03"}, EYES)
    EYE_SPOTS = [(828, 310, 44, 31), (933, 296, 46, 31)]  # 左目・右目（中心 x, y・半径 x, y）
    face_patch(kv, layers, {"ch01-read-look": "CH01_READ_LOOK_EYES"}, EYES, ellipses=EYE_SPOTS)
    face_patch(kv, layers, {"ch01-read-look": "CH01_READ_LOOK_MOUTH", "ch01-read-talk": "CH01_READ_TALK_MOUTH"}, MOUTH)

    meta ={"base_size": [1536, 1024], "from": "art/source（Codex の絵）・色は ch01-spring-kv", "desk_y": desk_y, "layers": layers}
    (OUT / "layers.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # ゲームで読む形（試し）：WebP。最終の形式と画質は未決定（仕様書 §19）なので、計測のあとで決める
    WEB.mkdir(parents=True, exist_ok=True)
    for k, v in layers.items():
        im = Image.open(OUT / v["file"])
        lossless = k.endswith("_SHADOW")
        im.save(WEB / f"{k}.webp", "WEBP", quality=86, alpha_quality=90, method=6, lossless=lossless)
        print(k, v["anchor"], f"{(WEB / f'{k}.webp').stat().st_size // 1024}KB")


if __name__ == "__main__":
    main()
