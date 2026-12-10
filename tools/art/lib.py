"""絵の層を作る道具（make_layers.py と measure.py が使う）。場面ごとのちがいは chars/<場面>/art.json に書く。

くわしい考え方は docs/art-pipeline.md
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


def hair_holes(mask, max_px=1000, below=None):
    """人の形（Codex の人だけの絵）の中の小さな穴＝毛先のあいだのすき間（make_layers.py と make_person_flex.py で同じ所）。
    12/7 しょーくん「しおりとこはるの髪の左下が切れてる」：Codex の毛先のすき間に原画（KV）の毛先が入っていたが、
    すき間は「人の外」あつかい → 昼は部屋の明るさで毛先がうすくなり（ふちどりの色の取りのぞき・mismatch）、動くと「人がよけた所」として消えた。
    → max_px 点より小さく、いちばん下の行が below より上の穴だけ（腕と体のあいだのような大きいすき間は入れない）"""
    hl = ndimage.binary_fill_holes(mask) & ~mask
    lab, n = ndimage.label(hl)
    out = np.zeros(mask.shape, bool)
    for i, o in enumerate(ndimage.find_objects(lab)):
        part = lab[o] == i + 1
        if part.sum() <= max_px and (below is None or o[0].stop <= below):
            out[o] |= part
    return out


def kv_off_room(kv, room, mask, hair_below):
    """KV のうしろが部屋の絵とどれだけちがうか（0〜1）。halo の strand_day の見張り（12/7 再発防止）：
    strand_day（毛だけの帯）は「原画と部屋の絵のちがい＝毛」とみなすので、KV が部屋の絵から作ったもの（compose_kv）でないと、
    窓わく・壁のちがいまで毛になって、四角いしみと暗い点が出る（しおり・12/7 15:37）。
    人の形から 34〜70 点はなれた輪（髪の行より上）で、色が 12 より大きくちがう点の割合。こはる 0.10・あおい 0.15・しおり 0.48"""
    ring = ndimage.binary_dilation(mask, iterations=70) & ~ndimage.binary_dilation(mask, iterations=34)
    ring[int(hair_below):] = False
    if not ring.any():
        return 0.0
    return float((np.abs(kv - room).mean(2)[ring] > 12).mean())


KV_OFF_ROOM_MAX = 0.30  # これより大きいキャラに strand_day は使えない


def _runs(v, lo, hi):
    out, s = [], None
    for i, b in enumerate(list(v) + [False]):
        if b and s is None:
            s = i
        if not b and s is not None:
            if lo <= i - s <= hi:
                out.append((s, i - 1))
            s = None
    return out


def bar_map(room, kv, pm, box, fade=80, step=4):
    """部屋の絵の窓の横木を、原画（KV）の高さと太さにそろえる「縦のずらし地図」（12/7 しょーくん「しおりの窓わく」）。
    しおりの KV は描いた原画で、部屋の絵（Codex）の横木は人の近くで 1〜4 点高く・細い → 人のまわりのふちどり（原画）と部屋の絵のつなぎ目で
    横木が段になった（halo の cut でかくしていた）。物は足さない：横木の上と下のふちの行を原画にそろえ、あいだのガラス（緑＝すける所）をのばす。
    box＝[x0, y0, x1, y1]（窓の中・人の近く）。右の fade 点でずらしを 0 へ。
    はかり方：4 点の列ごとに、部屋の絵の横木（緑でない行のかたまり 5〜25 点）と原画の横木（こげ茶 5〜30 点・人から 16 点より遠い所だけ）。
    横木ごとに上と下のふちを x の直線で近づけ、人のうしろ（原画で見えない所）は直線をのばす（見えた所のずれの幅まで）。
    もどり値：{x: (出す行の点, 読む行の点)}（apply_bar_map で部屋の絵・夜の部屋・くもりの部屋に同じだけかける）"""
    x0, y0, x1, y1 = box
    green = (room[..., 1] - np.maximum(room[..., 0], room[..., 2])) > 40
    lum = kv[..., 0] * .3 + kv[..., 1] * .59 + kv[..., 2] * .11
    wood = (kv[..., 0] - kv[..., 2] > 25) & (lum < 125)
    near = ndimage.binary_dilation(pm > 0.1, iterations=16)
    samp = []  # (x, 中心, 部屋の上, 部屋の下, 原画の上 or None, 原画の下 or None)
    for x in range(x0, x1, step):
        cs = slice(x, x + step)
        rb = _runs((~green[y0:y1, cs]).mean(1) > 0.9, 5, 25)
        kb = _runs(wood[y0:y1, cs].mean(1) > 0.75, 5, 30)
        nr = near[y0:y1, cs].any(1)
        for a, b in rb:
            m = [(p, q) for p, q in kb if abs(p - a) <= 8 and abs(q - b) <= 14]
            ok = m and not nr[max(0, min(a, m[0][0]) - 4):max(b, m[0][1]) + 5].any()
            samp.append((x, (a + b) / 2 + y0, a + y0, b + y0, (m[0][0] + y0) if ok else None, (m[0][1] + y0) if ok else None))
    if not samp:
        return {}
    # 横木ごとに分ける（中心の行が 30 点よりはなれたら別の横木）
    cs_ = sorted(s[1] for s in samp)
    groups, cur = [], [cs_[0]]
    for c in cs_[1:]:
        if c - cur[-1] > 30:
            groups.append(cur); cur = [c]
        else:
            cur.append(c)
    groups.append(cur)
    bars = []
    for g in groups:
        lo_, hi_ = min(g) - 0.1, max(g) + 0.1
        S = [s for s in samp if lo_ <= s[1] <= hi_]
        if len(S) < 6:
            continue

        def fit(xs, ys, robust=True):
            xs, ys = np.asarray(xs, float), np.asarray(ys, float)
            keep = np.ones(len(xs), bool)
            for _ in range(3):
                if keep.sum() < 3:
                    break
                A = np.stack([xs[keep], np.ones(keep.sum())], 1)
                k, c = np.linalg.lstsq(A, ys[keep], rcond=None)[0]
                res = np.abs(ys - (k * xs + c))
                keep = res <= max(1.5, np.percentile(res[keep], 80)) if robust else keep
            return k, c
        rt = fit([s[0] for s in S], [s[2] for s in S]); rbt = fit([s[0] for s in S], [s[3] for s in S])
        V = [s for s in S if s[4] is not None]
        if len(V) >= 3:
            dt = [s[4] - s[2] for s in V]; db = [s[5] - s[3] for s in V]
            ft, fb = fit([s[0] for s in V], dt), fit([s[0] for s in V], db)
            rng = (min(dt), max(dt), min(db), max(db))
        else:
            ft = fb = (0.0, 0.0); rng = (0, 0, 0, 0)
        bars.append((rt, rbt, ft, fb, rng))
    out = {}
    for x in range(x0, x1):
        w = min(1.0, (x - x0 + 1) / 8.0, max(0.0, (x1 - x) / float(fade)))
        T, S_ = [float(y0)], [float(y0)]
        for rt, rbt, ft, fb, (t0, t1, b0, b1) in bars:
            a, b = rt[0] * x + rt[1], rbt[0] * x + rbt[1] + 1
            da = float(np.clip(ft[0] * x + ft[1], min(t0, 0), max(t1, 0))) * w
            dbm = float(np.clip(fb[0] * x + fb[1], min(b0, 0), max(b1, 0))) * w
            da, dbm = np.clip(da, -6, 6), np.clip(dbm, -6, 6)
            if a + da <= T[-1] + 2 or b + dbm <= a + da + 2:
                continue
            T += [a + da, b + dbm]; S_ += [a, b]
        T.append(float(y1)); S_.append(float(y1))
        out[x] = (np.array(T), np.array(S_))
    return out


def apply_bar_map(img, M, box):
    """bar_map の地図で、box の中の列を縦にずらす（読む行は直線でおぎなう）。img は (H, W) か (H, W, C)"""
    if not M:
        return img
    x0, y0, x1, y1 = box
    out = img.copy()
    ys = np.arange(y0, y1, dtype=np.float64)
    for x, (T, S) in M.items():
        src = np.interp(ys, T, S)
        i0 = np.clip(np.floor(src).astype(int), 0, img.shape[0] - 1); i1 = np.clip(i0 + 1, 0, img.shape[0] - 1)
        f = (src - np.floor(src))
        if img.ndim == 3:
            f = f[:, None]
        out[y0:y1, x] = img[i0, x] * (1 - f) + img[i1, x] * f
    return out


def despill(a):
    out = a.copy()
    out[..., 1] = np.minimum(a[..., 1], np.maximum(a[..., 0], a[..., 2]) + 6)
    return out


def soften(alpha, grow=1, blur=0.7):
    al = ndimage.grey_dilation(alpha, size=(2 * grow + 1, 2 * grow + 1)) if grow else alpha
    return np.clip(ndimage.gaussian_filter(al, blur), 0.0, 1.0)


def extract_strands(kv, pm, bg, cfg):
    """原画（KV）から、人の形（pm＝Codex の絵）のまわりの細い毛先を切り出す（12/2 しょーくん「原画から線を切り出して整える」）。
    KV と、うしろ（人のいない部屋と窓の外）の差を、毛の色（近くの内側の色）の方向に測って、すけ具合と色を出す。
    うしろの絵が KV とずれている所（窓の外など＝ふだんの差が大きい所）は使わない。小さな切れはしは消す。
    返す：a（0〜1・切り出した毛先だけ）・fg（うしろをのぞいた毛の色）"""
    inside = pm > 0.5
    d_out = ndimage.distance_transform_edt(~inside)
    d_in = ndimage.distance_transform_edt(inside)
    band = (d_out <= cfg["out"]) & (d_in <= cfg.get("in", 3))
    band[cfg["below"]:] = False
    core = inside & (d_in > cfg.get("in", 3))
    _, idx = ndimage.distance_transform_edt(~core, return_indices=True)
    F = kv[idx[0], idx[1]]  # 毛の色の見こみ
    diff = np.sqrt(((kv - bg) ** 2).sum(2))
    far = ((d_out > cfg["out"] + 4) & (d_out < cfg["out"] + 30)).astype(np.float32)
    floor = ndimage.gaussian_filter(diff * far, 18) / np.maximum(ndimage.gaussian_filter(far, 18), 1e-3) * 1.4 + 6
    v = F - bg
    a = np.clip(((kv - bg) * v).sum(2) / np.maximum((v ** 2).sum(2), 1e-3), 0, 1)
    a[(diff < floor * 0.7) | (np.sqrt((v ** 2).sum(2)) < 25)] = 0
    a *= band * np.clip((cfg["max_floor"] - floor) / 10, 0, 1)  # うしろがずれている所は使わない
    if cfg.get("boxes"):  # 切り出す所（うしろの絵が KV とそろっている壁の前）
        m = np.zeros_like(a)
        for x0, y0, x1, y1 in cfg["boxes"]:
            m[y0:y1, x0:x1] = 1
        a *= ndimage.gaussian_filter(m, 4)
    a = ndimage.gaussian_filter(a, 0.5)  # 毛にそってつなげる（点々にしない）
    a = np.clip((a - 0.06) / 0.6, 0, 1)  # 整える：うすいもやは消し、毛はくっきり
    lab, n = ndimage.label(a > 0.15)
    if n:
        size = ndimage.sum(np.ones_like(a), lab, index=np.arange(1, n + 1))
        touch = ndimage.maximum(ndimage.binary_dilation(inside, iterations=2).astype(np.float32), lab, index=np.arange(1, n + 1))
        drop = np.zeros(n + 1, bool)
        drop[1:] = (size < cfg.get("min_px", 10)) & (touch < 0.5)
        a[drop[lab] | ((a > 0) & (lab == 0) & ~ndimage.binary_dilation(lab > 0, iterations=1))] = 0
    ad = np.maximum(a, 0.4)[..., None]  # うすい所で割りすぎない（色がざらつく）
    fg = np.clip((kv - (1 - ad) * bg) / ad, 0, 255)
    return a, fg


def crisp(rgb, alpha, amount=0.5, sigma=1.0):
    """くっきり（アンシャープ）：明るさの細かい所だけ強める（色はにじませない）。すけている所の外は変えない"""
    L = rgb.mean(2)
    detail = L - ndimage.gaussian_filter(L, sigma)
    m = ndimage.binary_erosion(alpha > 0.98, iterations=2).astype(np.float32)  # ふちはくっきりさせない（とげにならない）
    m = ndimage.gaussian_filter(m, 1.0)
    return np.clip(rgb + (amount * detail * m)[..., None], 0, 255)


def mirror_bottom(rgb, alpha, src, rows=3, keep=4):
    """体の下のふち（机にかくれる所）：いちばん下の rows 行は、その上の行を鏡うつしに（内側の色を下へのばすと縦の筋になった＝12/2）。
    その上の keep 行は src（元の絵の色）のまま"""
    bot = int(np.where(alpha.max(1) > 0.001)[0].max())
    out = rgb.copy()
    top = bot - rows
    out[top - keep + 1:top + 1] = src[top - keep + 1:top + 1]
    for i in range(1, rows + 1):
        out[top + i] = out[top - i + 1]
    return out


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


def night_factor(width, tint, anchor=None):
    """夜の色をかける倍率（列ごと・(width, 3)）。anchor＝色の帯をのばす人の層の [x, y, w, h]"""
    x0, w = (anchor[0], anchor[2]) if anchor else (0, width)
    pos = np.clip((np.arange(width) - x0) / max(w, 1), 0, 1)
    p = [s for s, _ in tint["stops"]]
    color = np.stack([np.interp(pos, p, [c[i] for _, c in tint["stops"]]) for i in range(3)], 1)
    return 1 - tint["strength"] * (1 - color / 255.0)


def feature_patch(kv, layers, src, id_, regions, M=np.eye(2), t=(0.0, 0.0), keep_hair=None, specks=(), night=None,
                  tint_regions=(), eye_core=None, sharp=None, fit_skip=None, diff=None, force=None):
    """目・口だけの差分：元の絵を KV の顔の位置にうつして（M, t）、regions（lid_shape の重ね）だけを使う。
    輪郭・髪・耳・鼻は KV のまま。keep_hair を渡すと、その所（KV の髪の束）は KV を上に残す。
    eye_core（目とまつげの所）を渡すと、その外の元の絵の髪の束は使わない（顔がずれた絵の前髪が二重・切れて見えないように）。
    tint_regions（頬の赤み）：元の絵の線は使わず、肌の色の変わり方（ぼかした色の比）だけを KV の肌にのせる＝輪郭・髪・耳はそのまま"""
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
    area = np.maximum.reduce(list(regions) + list(tint_regions))
    skin = (area > 0.02) & (kv.mean(2) > 175) & (img.mean(2) > 175) & (np.abs(img - kv).mean(2) < 25)
    if fit_skip is not None:  # 閉じ目：KV の白目と元の絵のまぶたの肌がまざらないよう、目の外の肌だけで合わせる（12/5 あおい）
        skin &= fit_skip < 0.01
    gain = (kv[skin] * img[skin]).sum(0) / ((img[skin] ** 2).sum(0) + 1e-6)
    rgb = np.clip(img * gain, 0, 255)
    if eye_core is not None:  # 元の絵の前髪（目とまつげの外の暗い所）は使わない → 下の KV（前髪か肌）が見える
        L = rgb.mean(2)
        skin_l = np.median(L[skin]) if skin.any() else 220.0
        hair_src = (alpha > 0.001) & (L < skin_l - 45) & (eye_core < 0.5)
        hair_src = ndimage.binary_dilation(ndimage.binary_opening(hair_src, iterations=1), iterations=1)
        alpha *= 1 - np.clip(ndimage.gaussian_filter(hair_src.astype(np.float32), 0.8) * 1.3, 0, 1)
    if force is not None:  # ここは必ず元の絵（原画の目の線を残さない）
        alpha = np.maximum(alpha, force)
    if diff is not None:
        # 12/9 20:17 しょーくん「髪の毛の部分に残ってることない？」：形（だ円）で切ると、原画の目のまつげのはし・二重の線が
        #   形の外や髪のすきまに残った・元の絵の肌が原画の細い毛をうすくした → 形をやめ、元の絵と原画が「ちがう所」だけを使う
        #   （ちがう所＝目・まつげ・描きかわった毛。同じ所は原画のままなので、さかいめが見えない）。diff＝{"zone": 一番大きい所, "thr": 色の差}
        d = np.abs(rgb - kv).mean(2)
        zone = diff["zone"]
        m = (d > diff.get("thr", 20)) & (zone > 0.05)
        m = ndimage.binary_closing(m, iterations=2)
        lab, n = ndimage.label(m)
        if n:
            sz = ndimage.sum(m, lab, range(1, n + 1))
            m = np.isin(lab, 1 + np.nonzero(sz >= diff.get("min_px", 12))[0])
        m = ndimage.binary_fill_holes(ndimage.binary_dilation(m, iterations=diff.get("grow", 2)))
        alpha = np.clip(ndimage.gaussian_filter(m.astype(np.float32), 1.0) * 1.4, 0, 1) * np.clip(zone * 3, 0, 1)
    if len(tint_regions):
        tr = np.maximum.reduce(list(tint_regions))
        kl = kv.mean(2)
        kv_skin = (kl > 170) & (np.abs(kv[..., 0] - kv[..., 2]) < 120)
        kv_skin = ndimage.binary_erosion(kv_skin, iterations=4)  # 輪郭・髪・耳のふちから少しはなす
        both = (kv_skin & (rgb.mean(2) > 165)).astype(np.float32)
        G = lambda a: ndimage.gaussian_filter(a, 6)
        ratio = np.stack([G(both * rgb[..., c]) / (G(both * kv[..., c]) + 1e-3) for c in range(3)], 2)
        ratio = np.clip(np.nan_to_num(ratio, nan=1.0), 0.8, 1.12)
        t_a = tr * np.clip(ndimage.gaussian_filter(kv_skin.astype(np.float32), 2.0), 0, 1)
        t_rgb = np.clip(kv * ratio, 0, 255)
        use = (alpha >= t_a)[..., None]
        rgb = np.where(use, rgb, t_rgb)
        alpha = np.maximum(alpha, t_a)
    if sharp:
        rgb = crisp(rgb, np.ones_like(alpha), sharp["amount"], sharp["sigma"])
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


def fit_ab(x, y, robust=False):
    """y ≒ a*x + b。robust：かたむきが 0.75〜1.33 の外なら、ばらつきの比で（12/3 こはる：明るい部屋で赤が 255 近くに集まり、
    少しのずれでかたむきが 0.48 につぶれて、部屋の赤がうすくなった）"""
    a, b = np.polyfit(x, y, 1)
    if robust and not 0.75 <= a <= 1.33:
        a = y.std() / (x.std() + 1e-6)
        b = y.mean() - a * x.mean()
    return a, b


def fit_color(src, ref, mask, robust=False):
    """色ごとに ref ≒ a*src + b を合わせる。"""
    out = src.copy()
    for c in range(3):
        a, b = fit_ab(src[..., c][mask], ref[..., c][mask], robust)
        out[..., c] = a * src[..., c] + b
    return np.clip(out, 0, 255)


def match_stats(src, ref, src_mask, ref_mask):
    out = src.copy()
    for c in range(3):
        s, r = src[..., c][src_mask], ref[..., c][ref_mask]
        out[..., c] = (src[..., c] - s.mean()) / (s.std() + 1e-6) * r.std() + r.mean()
    return np.clip(out, 0, 255)


def save(id_, rgb, alpha, layers, crop=True, like=None, box=None):
    """like＝この すけ具合 と同じ四角で切る（昼・夜・光のふちを同じ四角にそろえる）。box＝この四角 [x, y, w, h] で切る（窓の外＝ガラスの所だけ）"""
    h, w = alpha.shape
    if box is not None:
        x0, y0 = box[0], box[1]
        x1, y1 = x0 + box[2], y0 + box[3]
    elif crop:
        ys, xs = np.nonzero((alpha if like is None else like) > 0.01)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    else:
        y0, y1, x0, x1 = 0, h, 0, w
    rgba = np.dstack([rgb, alpha * 255.0])[y0:y1, x0:x1]
    Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), "RGBA").save(OUT / f"{id_}.png", optimize=True)
    layers[id_] = {"file": f"{id_}.png", "anchor": [int(x0), int(y0), int(x1 - x0), int(y1 - y0)]}
    return y0, y1


def prop_shadow(kv, room_l, raw, anchor, color, box=(40, 45, 30, 40)):
    """小物の下の影：KV と部屋（小物なし）の明るさの比から取り出す。小物にかくれた所は近くの影でうめる。
    box＝小物の下のふちから (上へ, 下へ, 左へ, 右へ) の範囲"""
    x0, y0, w0, h0 = anchor
    up, down, left, right = box
    shadow = np.zeros(raw.shape, np.float32)
    ys, ye, xs, xe = y0 + h0 - up, min(y0 + h0 + down, raw.shape[0]), x0 - left, x0 + w0 + right
    shadow[ys:ye, xs:xe] = np.clip(1 - (kv[ys:ye, xs:xe].mean(2) + 1) / (room_l[ys:ye, xs:xe] + 1), 0, 1)
    shadow = np.clip((shadow - 0.06) / 0.6, 0, 0.85)
    hidden = raw > 0.02
    _, idx = ndimage.distance_transform_edt(hidden, return_indices=True)
    shadow = np.where(hidden, shadow[idx[0], idx[1]], shadow)
    shadow = np.clip(ndimage.gaussian_filter(shadow, 1.5), 0, 1)
    shadow[:ys] = 0
    return np.zeros(kv.shape, np.float32) + np.array(color, np.float32), shadow


def night_person(rgb, alpha, rim):
    """ふちの光をおさえる（夜の人・昼のふちの光も rim を弱くして使う）。夜の人：昼の窓の光で明るくなった髪・服のふちを、いちばん外（半分すけた所）まで内側の明るさにおさえる。形はそのまま。
    rim: inner＝内側とみなす深さ(px)・full＝外からここまでは全部おさえる・fade＝そこから弱める幅・lift＝内側より明るくてよい量"""
    inside = alpha > 0.5
    dist = ndimage.distance_transform_edt(inside)  # 外までの近さ（外と半分すけたふちは 0）
    lum = rgb.mean(2)
    inner = (inside & (dist > rim["inner"])).astype(np.float32)

    def local_mean(v, s):
        return ndimage.gaussian_filter(v * inner, s) / (ndimage.gaussian_filter(inner, s) + 1e-3)

    near, far = local_mean(lum, 12), local_mean(lum, 40)
    w_near = np.clip(ndimage.gaussian_filter(inner, 12) / 0.15, 0, 1)  # 近くに内側がないとき（はなれた毛の束）は広く見る
    inner_lum = near * w_near + far * (1 - w_near)
    band = np.clip((rim["full"] + rim["fade"] - dist) / rim["fade"], 0, 1) * (alpha > 0.001)
    if rim.get("below") is not None:  # この行より下（体の下のほう）はおさえない
        band[rim["below"]:] = 0
    if "keep" in rim:  # 夜の人（12/2）：髪は明るいふちを「切る」のではなく「ちぢめる」（光沢のもようが残る）。服（hair_below より下）はぼかした明るさで割る（ふちに明るい線を残さない）
        cap = inner_lum + rim["lift"]
        kp = rim["keep"]
        if isinstance(kp, list):  # [左, 右]：人の幅で左から右へ（左はランプの暖かい色で暗くならないので、光沢を少なめに＝12/2）
            xs = np.nonzero(alpha.max(0) > 0.01)[0]
            t = np.clip((np.arange(alpha.shape[1], dtype=np.float32) - xs.min()) / max(1, xs.max() - xs.min()), 0, 1)
            kp = (kp[0] + (kp[1] - kp[0]) * t)[None, :]
        if rim.get("detail"):  # 12/2 15:47「夜の左の髪がぼやける」：ちぢめるのは「ふわっとした明るさ」（ぼかした明るさ）だけ。毛の線（細かいちがい）はそのまま残す
            low = ndimage.gaussian_filter(lum, rim["detail"])
            low2 = np.where(low > cap, cap + (low - cap) * kp, low)
            # 12/2 16:02「左の髪が黒い」：線の明るさの差をそのまま残すと、暗くした髪の上で毛のすき間が黒くなった →
            # 線は「割合」で残す（ぼかした明るさをちぢめた割合を、その所の色にかける＝毛の線の濃さの比は昼のまま・黒くならない）
            k = np.clip(low2 / np.maximum(low, 1e-3), 0, 1) ** rim.get("detail_pow", 1.0)
        else:
            k = np.where(lum > cap, (cap + (lum - cap) * kp) / (lum + 1e-3), 1.0)
        scaled = rgb * k[..., None]
        # 昼の窓の光で金色〜白に描かれたふちは、暗くするだけだとクリーム色に浮く（12/2 夜の左の髪）→ 明るい所ほど、内側の髪の色あいに（明るさの差＝光沢は残す）
        inner_rgb = np.stack([local_mean(rgb[..., c], 12) * w_near + local_mean(rgb[..., c], 40) * (1 - w_near) for c in range(3)], 2)
        hue = inner_rgb * (scaled.mean(2) / (inner_lum + 1e-3))[..., None]
        over = np.clip((lum - cap) / rim.get("hue_span", 30.0), 0, 1)[..., None] * rim.get("hue", 0.0)
        fixed = scaled * (1 - over) + hue * over
        out = rgb * (1 - band[..., None]) + fixed * band[..., None]
        hb = rim.get("hair_below")
        if hb is not None:  # 服は 12/2 の v29 のおさえ方（もようを残す・白いふちは内側の色あい）
            r2 = {kk: vv for kk, vv in rim.items() if kk not in ("keep", "hair_below")}
            r2["smooth"] = 1.5
            out[hb:] = night_person(rgb, alpha, r2)[hb:]
        return out
    if "smooth" not in rim:  # 夜の人（12/1）
        k = np.minimum(1, (inner_lum + rim["lift"]) / (lum + 1e-3))
        return rgb * (1 - band * (1 - k))[..., None]
    # もようを残す：1点ずつの明るさではなく、少しぼかした明るさで割る（全部が同じ明るさの平らな帯にならない＝12/2）
    lum_s = ndimage.gaussian_filter(lum, rim["smooth"])
    cap = inner_lum + rim["lift"]
    k = np.minimum(1, cap / (lum_s + 1e-3))
    scaled = rgb * k[..., None]
    # 白く光ったふちは、暗くするだけだと灰色になる（12/2）→ とても明るい所は、まわりの内側の色あいで cap の明るさに
    inner_rgb = np.stack([near_c * w_near + far_c * (1 - w_near) for near_c, far_c in
                          ((local_mean(rgb[..., c], 12), local_mean(rgb[..., c], 40)) for c in range(3))], 2)
    hue = inner_rgb * (cap / (inner_lum + 1e-3))[..., None]
    over = np.clip((lum_s - cap) / 40.0, 0, 1)[..., None]
    fixed = scaled * (1 - over) + hue * over
    b3 = band[..., None]
    return rgb * (1 - b3) + fixed * b3


def glass_box(*alphas):
    """部屋の絵が透けている所（窓のガラス）の外わく [x, y, w, h]。外の色を重ねる大きさに使う"""
    see = np.zeros(alphas[0].shape, bool)
    for a in alphas:
        see |= a < 0.998
    ys, xs = np.nonzero(see)
    return [int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)]


def export_web(layers, cfg):
    """ゲームで読む形（試し）：WebP。最終の形式と画質は未決定（仕様書 §19）なので、計測のあとで決める"""
    WEB.mkdir(parents=True, exist_ok=True)
    for k, v in layers.items():
        im = Image.open(OUT / v["file"])
        lossless = any(k.endswith(s) for s in cfg.get("lossless", ["_SHADOW"])) or k.endswith("_RIM")  # 光のふち：すけ具合を「人らしさ」に使うので、くずさない
        hq = any(k.startswith(p) for p in cfg.get("hq", []))  # 人は高画質（12/2 しょーくん「人は高画質でいい」）
        q = cfg.get("hq_quality", 96) if hq else cfg.get("quality", 86)
        aq = 100 if hq else cfg.get("alpha_quality", 90)
        if any(k.startswith(p) for p in cfg.get("lo", [])):  # 窓の外（12/5 しょーくん「外の景色は画質を落としても違和感ない」）：小さく書き出して、ゲームで大きさを戻す（src/bake.js の read）
            s = cfg.get("lo_scale", 0.75)
            im = im.convert("RGBA").convert("RGBa").resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS).convert("RGBA")
            q, lossless = cfg.get("lo_quality", 75), False
        im.save(WEB / f"{k}.webp", "WEBP", quality=q, alpha_quality=aq, method=6, lossless=lossless)
        print(k, v["anchor"], f"{(WEB / f'{k}.webp').stat().st_size // 1024}KB")
