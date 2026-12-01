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


def similarity(src_pts, dst_pts):
    """src の点 → dst の点 の相似変換（拡大・回転・平行移動）を最小二乗で。dst ≒ M @ src + t（x, y）"""
    s, d = np.asarray(src_pts, float), np.asarray(dst_pts, float)
    sc, dc = s.mean(0), d.mean(0)
    s0, d0 = s - sc, d - dc
    n = (s0 ** 2).sum()
    a = (s0 * d0).sum() / n
    b = (s0[:, 0] * d0[:, 1] - s0[:, 1] * d0[:, 0]).sum() / n
    M = np.array([[a, -b], [b, a]])
    return M, dc - M @ sc


def warp(img, M, t):
    """img を dst の座標にうつす（M, t は similarity の結果。平行移動だけなら M＝単位行列）。"""
    Mi = np.linalg.inv(M)
    A = np.array([[Mi[1, 1], Mi[1, 0]], [Mi[0, 1], Mi[0, 0]]])  # (y, x) の順
    o = -Mi @ t
    return np.stack([ndimage.affine_transform(img[..., c], A, offset=(o[1], o[0]), order=3, mode="nearest") for c in range(3)], 2)


def lid_shape(shape, corners, pad, up, down):
    """目・口の形の領域（0〜1・ふちはぼかす）。corners＝両はしの点。up・down＝はしを結ぶ線から上・下へどこまで"""
    (x0, y0), (x1, y1) = corners
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ang = np.arctan2(y1 - y0, x1 - x0)
    ra = np.hypot(x1 - x0, y1 - y0) / 2 + pad
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    u = (xx - cx) * np.cos(ang) + (yy - cy) * np.sin(ang)
    v = -(xx - cx) * np.sin(ang) + (yy - cy) * np.cos(ang)
    r = np.where(v < 0, up, down)
    q = np.sqrt((u / ra) ** 2 + (v / r) ** 2)
    return np.clip((1.0 - q) / 0.2, 0, 1)


def fill_specks(img, box):
    """線の上の小さな明るい点（元の絵のまま）を、まわりの線の色でうめる。box＝(x0, y0, x1, y1)"""
    x0, y0, x1, y1 = box
    part = img[y0:y1, x0:x1]
    L = part.mean(2)
    dark = L < np.percentile(L, 40)
    color = np.median(part[dark], axis=0)
    part[L > np.median(L[dark]) + 30] = color
    return img


# 夜の色（multiply の色と強さ）。人は左から右へ暖かい色 → 暗い青（人の層の幅で）、マグは1色
CHAR_TINT = {"stops": [(0.0, (255, 214, 172)), (0.45, (186, 152, 150)), (1.0, (92, 86, 118))], "strength": 0.85}
MUG_TINT = {"stops": [(0.0, (108, 92, 112)), (1.0, (108, 92, 112))], "strength": 0.9}


def night_factor(width, tint, anchor=None):
    """夜の色をかける倍率（列ごと・(width, 3)）。anchor＝色の帯をのばす人の層の [x, y, w, h]"""
    x0, w = (anchor[0], anchor[2]) if anchor else (0, width)
    pos = np.clip((np.arange(width) - x0) / max(w, 1), 0, 1)
    p = [s for s, _ in tint["stops"]]
    color = np.stack([np.interp(pos, p, [c[i] for _, c in tint["stops"]]) for i in range(3)], 1)
    return 1 - tint["strength"] * (1 - color / 255.0)


def feature_patch(kv, layers, src, id_, regions, M=np.eye(2), t=(0.0, 0.0), keep_hair=None, specks=(), night=None):
    """目・口だけの差分：元の絵を KV の顔の位置にうつして（M, t）、regions（lid_shape の重ね）だけを使う。
    輪郭・髪・耳・鼻は KV のまま。keep_hair を渡すと、その所（KV の髪の束）は KV を上に残す"""
    img = load(src)
    for box in specks:
        img = fill_specks(img, box)
    img = warp(img, M, np.asarray(t, float))
    alpha = np.zeros(kv.shape[:2], np.float32)
    for r in regions:
        alpha = np.maximum(alpha, r)
    if keep_hair is not None:
        alpha *= 1 - keep_hair
    # 色は、領域の中で両方とも肌の所（形がそろっている所）で KV に合わせる。
    # 肌だけだと明るさの幅がせまく、傾きを合わせると暗い所がつぶれる → 色ごとのかけ算だけ（黒は黒のまま）
    skin = (alpha > 0.02) & (kv.mean(2) > 175) & (img.mean(2) > 175) & (np.abs(img - kv).mean(2) < 25)
    gain = (kv[skin] * img[skin]).sum(0) / ((img[skin] ** 2).sum(0) + 1e-6)
    rgb = np.clip(img * gain, 0, 255)
    save(id_, rgb, alpha, layers)
    if night is not None:  # 夜の版（夜の人と同じ色をのせる）
        save(id_ + "_NIGHT", rgb * night, alpha, layers)


def hair_near(kv, area, eyes):
    """area の中の KV の髪の束（暗い茶色）。eyes（KV の目の中）はのぞく。ふちは少しぼかす"""
    L = kv.mean(2)
    skin_l = np.median(L[area & (L > 175)])
    hair = area & (L < skin_l - 45) & (eyes < 0.01)
    hair = ndimage.binary_opening(hair, iterations=1)
    return np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(hair, iterations=1).astype(np.float32), 0.8) * 1.3, 0, 1)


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
    mug_rgb = edge_from_inside(kv, matte(mug))
    save("BG01_PROP_MUG", mug_rgb, ma, layers)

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

    # 夜の人（Claude の加工・形はそのまま）：
    # 1) 昼の窓のうしろからの光で明るくなった髪・服のふちを、内側の明るさまでおさえる（半分すけた一番外のふちも）
    # 2) 夜の色（左が暖かく右が暗い）を絵にのせておく。前は画面で色を重ねていたが、半分すけたふちに色をぬって
    #    うすい光の線（オーラ）に見えたため（12/1 しょーくん「夜だと輪郭が明るいオーラに見える」）
    inside = pa > 0.5
    dist = ndimage.distance_transform_edt(inside)  # 外までの近さ（外と半分すけたふちは 0）
    lum = person_rgb.mean(2)
    inner = (inside & (dist > 12)).astype(np.float32)

    def local_mean(v, s):
        return ndimage.gaussian_filter(v * inner, s) / (ndimage.gaussian_filter(inner, s) + 1e-3)

    near, far = local_mean(lum, 12), local_mean(lum, 40)
    w_near = np.clip(ndimage.gaussian_filter(inner, 12) / 0.15, 0, 1)  # 近くに内側がないとき（はなれた毛の束）は広く見る
    inner_lum = near * w_near + far * (1 - w_near)
    band = np.clip((14 - dist) / 8, 0, 1) * (pa > 0.001)
    k = np.minimum(1, (inner_lum + 4) / (lum + 1e-3))
    person_night = person_rgb * (1 - band * (1 - k))[..., None]
    save("CH01_READ_BASE_NIGHT", person_night * night_factor(kv.shape[1], CHAR_TINT, layers["CH01_READ_BASE"]["anchor"]), pa, layers)
    # マグの夜（前は画面で色を重ねていた）
    save("BG01_PROP_MUG_NIGHT", mug_rgb * night_factor(kv.shape[1], MUG_TINT), ma, layers)

    # 顔の差分（12/1 点検で作りなおし）：目と口の形のまわりだけを使う。輪郭・髪・耳・鼻・眉は KV のまま
    # （表情の絵は顔ぜんたいが少し描きなおされていて、大きめに切ると輪郭や髪の毛先・眉まで動いて見えたため）
    # - 目のまわりの KV の髪の束は上に残す（前髪がちらつかない）
    # - こっちを見るの絵は顔が少し大きく正面向きで、目・鼻・口が右上（約 4・7px）にずれている
    #   → 目は目じり・目がしらが KV と重なるようにうつす（相似変換）・口は測った量だけうつす
    # 目と口は別々に切る（こっちを見る目と話す口を組み合わせられるように）
    KV_EYE_L, KV_EYE_R = ((798, 318), (846, 321)), ((897, 300), (950, 287.5))  # KV の目じり・目がしら（左目・右目）
    LOOK_EYE_L, LOOK_EYE_R = ((798, 309), (849, 313)), ((905, 290), (954, 284))  # こっちを見るの絵の同じ所
    KV_MOUTH = ((874.5, 383), (918, 374))  # KV の口の両はし
    char_night = night_factor(kv.shape[1], CHAR_TINT, layers["CH01_READ_BASE"]["anchor"])  # 差分の夜の版にも同じ色
    kv_eyes = np.maximum(lid_shape(kv.shape, KV_EYE_L, 3, 9, 13), lid_shape(kv.shape, KV_EYE_R, 3, 9, 17))  # KV の目の中

    # 瞬き：位置は KV のまま（ずれなし）。閉じたまぶたは KV の目の中におさまる
    blink = [lid_shape(kv.shape, KV_EYE_L, 5, 12, 15), lid_shape(kv.shape, KV_EYE_R, 5, 12, 19)]
    hair = hair_near(kv, np.maximum(*blink) > 0.001, kv_eyes)
    # 閉じ目の右目の線の上に小さな白い点がある（元の絵のまま）→ 線の色でうめる
    for src, id_, specks in (("ch01-read-blink-02", "CH01_READ_BLINK_02", ()), ("ch01-read-blink-03", "CH01_READ_BLINK_03", ((922, 307, 926, 310),))):
        if (SRC / f"{src}.png").exists():
            feature_patch(kv, layers, src, id_, blink, keep_hair=hair, specks=specks, night=char_night)

    # こっちを見る目：見開くので上を広めに（二重の線まで）
    if (SRC / "ch01-read-look.png").exists():
        M, t = similarity(LOOK_EYE_L + LOOK_EYE_R, KV_EYE_L + KV_EYE_R)
        eyes = [lid_shape(kv.shape, KV_EYE_L, 5, 16, 14), lid_shape(kv.shape, KV_EYE_R, 5, 20, 18)]
        feature_patch(kv, layers, "ch01-read-look", "CH01_READ_LOOK_EYES", eyes, M, t, keep_hair=hair_near(kv, np.maximum(*eyes) > 0.001, kv_eyes), night=char_night)

    # 口：見る口と話す口は同じ形・同じ所で切る（話すとき交互に出しても口の角がそろう）
    mouth = [lid_shape(kv.shape, KV_MOUTH, 7, 11, 19)]
    for src, id_, shift in (("ch01-read-look", "CH01_READ_LOOK_MOUTH", (-3.75, 6.5)), ("ch01-read-talk", "CH01_READ_TALK_MOUTH", (0.5, 0.5))):
        if (SRC / f"{src}.png").exists():
            feature_patch(kv, layers, src, id_, mouth, t=shift, night=char_night)  # くちびるを KV の口の位置に（測った量）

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
