"""ほかの服の髪は、いつもの服の人の層（原画）のまま（12/8 しょーくん「1で作り直そう」・make_layers.py が最後に呼ぶ）

12/8 しょーくん「前も今も毛先が寸断されている」→ KV の髪を服の絵に合成した（v70）が「どうしても浮いてしまう」「フチがギザギザ」：
  服の層は Codex の人の絵の形で切っていたので、原画の毛が削れた。いつもの服の人の層は、原画と部屋の絵の差で毛だけ抜く（strand_day）ので、ふちがなめらか
→ 服の層を作ったあとで、髪のまわり（KV の髪から reach 点）は「いつもの服の人の層」を上にのせる。その下の服の層は、髪らしい所（Codex の毛）を消して服と肌だけ残す
  （毛のすき間から服が見える）。ただし KV で服（フード・カーディガン）の上にある所のまわり（body_gap 点）は、いままでの服の層のまま（原画は毛のすき間に
  前の服が見えていて、どう切っても浮くため。しょーくん「違う絵になっても大丈夫」）
昼・光のふち・うしろ・夜・夜のうしろ（_RIM・_BACK・_NIGHT・_BACKN）は同じ所を入れかえ、四角は いつもの服と服の層を合わせた大きさにそろえる

art.json の "hair_from_base"：{hue, lmax, hmax, cmax, reach, body_gap, room}（KV の髪の見分けは Lab の色あい・明るさ・あざやかさ）。服ごとに "hair_from_base": false で使わない
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from lib import OUT, save, matte, load, despill, fit_color

GREEN = np.array([0.0, 255.0, 0.0], np.float32)
SUFFIXES = ["", "_RIM", "_BACK", "_NIGHT", "_BACKN"]


def to_lab(rgb):
    a = np.clip(rgb, 0, 255) / 255.0
    a = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = a @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def big_only(m, n):
    lab, k = ndimage.label(m)
    if not k:
        return m
    sz = np.bincount(lab.ravel())
    sz[0] = 0
    return np.isin(lab, np.nonzero(sz >= n)[0])


def hairness(rgb, P):
    """KV の色の髪らしさ 0〜1（こはる：髪 色あい 47〜53・フード 40〜47／しおり：髪 L 35・C 11〜18・カーディガン 色あい 60〜68）"""
    L = to_lab(rgb)
    C = np.hypot(L[..., 1], L[..., 2])
    h = np.degrees(np.arctan2(L[..., 2], L[..., 1]))
    H0, LMAX = P.get("hue", 45.5), P.get("lmax", 62)
    s = np.clip((h - H0) / 3, 0, 1) * np.clip((LMAX - L[..., 0]) / 6, 0, 1) * np.clip((C - 8) / 4, 0, 1)
    s *= np.clip((P.get("hmax", 90) - h) / 3, 0, 1) * np.clip((P.get("cmax", 99) - C) / 3, 0, 1)
    return s, L, C, h


def masks(kv_person, pm, room, keep, keep_face, P):
    """H＝KV の髪（頭とつながった所）・NH＝KV で髪でない体（服・首の肌。顔は入れない）"""
    x0, y0, x1, y1 = keep
    yy = np.arange(pm.shape[0])[:, None]
    s, L, C, h = hairness(kv_person, P)
    on = pm > 0.5
    core = (s > 0.5) & on
    line = (L[..., 0] < 32) & ndimage.binary_dilation(core, iterations=1) & on  # 毛のりんかく
    lab, _ = ndimage.label(core | line)
    top = np.unique(lab[y0:y1, x0:x1])
    H = np.isin(lab, top[top > 0])
    H = ndimage.binary_closing(H, iterations=2) & on

    def skin(A):
        r, g, b = A[..., 0], A[..., 1], A[..., 2]
        return (r > 190) & (r - b > 25) & (g > 130) & (r - g > 8) & (r - g < 75) & (g - b > 5)

    face = big_only(ndimage.binary_opening(skin(kv_person) & (pm > 0.99), iterations=2), 2000)
    face_top = face & (yy < keep_face)
    hood = (h < P.get("hue", 45.5)) & (C > 18) & (L[..., 0] > 28) & (pm > 0.99)  # 赤よりの服（こはるのフード）：小さいかけらも
    hood = ndimage.binary_opening(hood, iterations=1)
    dR = np.abs(kv_person - room).mean(2)
    light = (L[..., 0] > P.get("lmax", 62)) & ((dR > 25) if P.get("room", True) else True) & (pm > 0.99) & ~face_top
    body = on & ~ndimage.binary_dilation(H, iterations=2) & ~face_top
    NH = big_only(body, 2000) | hood | big_only(light, 400) | (face & (yy >= keep_face))
    H &= ~NH
    return H, NH


def load_full(id_, layers, shape):
    """層を舞台の大きさの RGBA（0〜1・色は乗算ずみ）に"""
    v = layers[id_]
    x, y, w, hh = v["anchor"]
    a = np.asarray(Image.open(OUT / v["file"]).convert("RGBA")).astype(np.float32) / 255
    full = np.zeros(shape + (4,), np.float32)
    full[y:y + hh, x:x + w] = a
    full[..., :3] *= full[..., 3:4]
    return full


def union_box(boxes):
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes)
    y1 = max(b[1] + b[3] for b in boxes)
    return [x0, y0, x1 - x0, y1 - y0]


def weight(P, person_src, pm, room, keep, keep_face):
    """いつもの服の層をのせる重み 0〜1（make_layers と原画くらべ check_orig で同じ所）。髪のまわり（reach 点）・KV の服のまわり（body_gap 点）は入れない。
    KV の服に近づくと、だんだんうすく（ramp 点）＝毛先が切り口でなく、細くなって消える"""
    H, NH = masks(person_src, pm, room, keep, keep_face, P)
    Zr = ndimage.binary_dilation(H, iterations=P.get("reach", 24))
    dN = ndimage.distance_transform_edt(~NH)
    w_body = np.clip((dN - P.get("body_gap", 4)) / max(1, P.get("ramp", 8)), 0, 1)
    w = np.clip(ndimage.gaussian_filter(Zr.astype(np.float32), P.get("soft", 1.5)), 0, 1) * w_body
    return w, H, Zr & (w_body > 0)


def apply(cfg, layers, base_id, person_src, pm, room, keep, keep_face):
    P = cfg.get("hair_from_base")
    if not P:
        return
    shape = pm.shape
    w, H, Z = weight(P, person_src, pm, room, keep, keep_face)
    w = w[..., None]
    person = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(pm > 0.5, iterations=2).astype(np.float32), 1.0), 0, 1)[..., None]
    print(f"髪はいつもの服の層（hair_from_base）：髪 {int(H.sum())} 点・入れかえ {int(Z.sum())} 点")
    cfg = dict(cfg, outfits=[O for O in cfg.get("outfits", []) if not O.get("single")])  # 1枚の絵の服（make_layers が作る）はさわらない
    if P.get("whole"):  # 12/8 15:07 しょーくん「完全に直る形だったらなんでもいいから作り直して」→ つぎはぎをやめて、髪は1枚の絵
        return whole_head(cfg, dict(P, _keep=keep, _room=room), layers, base_id, person_src, pm, keep_face)
    part = hair_part(P, person_src, layers, base_id, shape) if P.get("part") else None
    if part is not None:  # 髪のパーツを使うのは KV の服（フード）のまわりだけ（耳やほほのふちまで服の絵の毛を消すと、すき間がすけた）
        s0, L0, C0, h0 = hairness(person_src, P)
        hood = big_only(ndimage.binary_opening((h0 < P.get("hue", 45.5)) & (C0 > 18) & (L0[..., 0] > 28) & (pm > 0.99), iterations=1), 500)
        near = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(hood, iterations=P.get("part_reach", 20)).astype(np.float32), 2.0), 0, 1)[..., None]
        for k in ("", "_NIGHT", "_RIM", "_BACK", "_BACKN", "a", "zone", "gap"):
            part[k] = part[k] * near
        part["near"] = near
    for O in cfg.get("outfits", []):
        if not O.get("hair_from_base", True) or O["id"] not in layers or base_id not in layers:
            continue
        sufs = [s for s in SUFFIXES if base_id + s in layers and O["id"] + s in layers]
        box = union_box([layers[base_id + s]["anchor"] for s in sufs] + [layers[O["id"] + s]["anchor"] for s in sufs])
        # 服の層の髪らしい所（Codex の毛）：昼の色で決めて、どの版も同じ所を消す
        od = load_full(O["id"], layers, shape)
        rgb_d = od[..., :3] / np.maximum(od[..., 3:4], 1e-3) * 255
        hs = hairness(rgb_d, P)[0] * (od[..., 3] > 0.02)
        # 毛のふち（半とうめい・色がまざった所）までは広げるが、服の中（すけない・髪らしくない所）には広げない（しおりの冬のえりのふちがけずれた）
        grow = (od[..., 3] < 0.9) | (hs > 0.1)
        hs = np.maximum(hs, ndimage.grey_dilation(hs, size=3) * grow)
        hs = np.clip(ndimage.gaussian_filter(hs, 0.5), 0, 1)[..., None]
        # 12/8 10:10 しょーくん「完璧に原画通りじゃなくてOK・切れやギザギザを無くすことを優先」：
        # KV の服のまわり（w が 0 へ）で Codex の毛にもどすと、形のちがう毛がまざって切れ端になった → 髪のまわり（far 点）では Codex の毛を使わない
        # （いつもの服の毛は KV の服に近づくと細くうすく消える＝毛先）。far より遠い Codex の毛（原画より長い毛）はそのまま
        far = P.get("far", 0)
        Zf = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(H, iterations=far).astype(np.float32), 2.0), 0, 1)[..., None] if far else 0
        gap_o, brown = 0, 0
        if part is not None:  # 髪のパーツの毛束がある所のまわりは、Codex の服の絵の毛を使わない（毛のふちのうすい所も残さない＝ギザギザのふちになった）
            Zf = np.maximum(Zf, part["zone"])
            # 毛束のまわり（KV のフードのそば）で服の絵から残すのは、服（青・灰・うす紫など＝B が R に近いか、色の少ない所）と明るい所（肌）だけ。
            # 茶色で暗い所（Codex の毛先とかげ）は消す（夏：赤よりの暗い毛先が残った・冬：髪らしさで消すと灰色のニットのえりまで消えた）
            lum_o = (0.3 * rgb_d[..., 0] + 0.59 * rgb_d[..., 1] + 0.11 * rgb_d[..., 2])
            Rd, Bd = rgb_d[..., 0], rgb_d[..., 2]
            keep_o = np.maximum.reduce([np.clip((Bd - Rd + 18) / 8, 0, 1), np.clip((30 - (Rd - Bd)) / 8, 0, 1), np.clip((lum_o - 150) / 15, 0, 1)])
            zm = np.clip((part["zone"][..., 0] - 0.2) / 0.2, 0, 1)
            hs = (hs[..., 0] * (1 - zm) + zm * (1 - keep_o))[..., None]  # 広げない（耳のりんかくまで消えて、耳のまわりがすけた）
            # すき間の中は、服の絵の暗い所（毛とかげ）も消す（服は残す）
            gap = part["gap"]
            gap_o = gap * (np.clip((P.get("gap_lum", 150) - lum_o) / 20, 0, 1) * (1 - keep_o))[..., None]
            # 毛束から離れた所に残る服の絵の毛先は、服ごとに四角で（art.json の outfits の erase_hair：[x0, y0, x1, y1]・服と肌は残す）
            # （広い所でまとめて消すと、服まで消えたり形がくずれたりした）
            for x0, y0, x1, y1 in O.get("erase_hair", []):
                bx = np.zeros(shape, np.float32)
                bx[y0:y1, x0:x1] = 1
                bx = np.clip(ndimage.gaussian_filter(bx, 1.5), 0, 1)
                brown = np.maximum(brown, (bx * (1 - keep_o))[..., None])
        outs = {}
        for s in sufs:
            b = load_full(base_id + s, layers, shape)
            o = od if s == "" else load_full(O["id"] + s, layers, shape)
            under = o * (1 - hs)  # 服と肌だけ（毛のすき間から見える）
            # いつもの服の層の、人の外のふちどりの帯（しおりは原画の窓や部屋の色ごと）は、服の上にはのせない（しおりの冬のえりの右上に窓が出た）
            b = b * (person + (1 - person) * (1 - under[..., 3:4]))
            over = b + under * (1 - b[..., 3:4])  # いつもの服の人の層を上に
            fb = o * (1 - hs * Zf) * (1 - brown)
            ww = w
            if part is not None:  # KV の服の前の毛束は、髪のパーツ（Codex の「服と体だけ緑」の絵）の毛束を服の絵の上に
                fb = part[s] + fb * (1 - part["a"]) * (1 - gap_o)
                ww = w * (1 - gap)  # すき間には、いつもの服の層（KV のかげ）ものせない
            outs[s] = over * ww + fb * (1 - ww)
        keep = tidy_mask(outs[""][..., 3], P) if P.get("tidy", True) else None
        for s in ("_BACK", "_BACKN"):  # 人のいない所にふちどりのうしろを残さない（夜に部屋の色の四角いかたまりが出た）
            if s in outs:
                outs[s] = outs[s] * (outs[""][..., 3:4] > 0.001)
        for s, out in outs.items():
            if keep is not None:
                out = out * keep[..., None]
            a = out[..., 3]
            rgb = out[..., :3] / np.maximum(a, 1e-4)[..., None] * 255
            save(O["id"] + s, rgb, a, layers, box=box)


def hair_part(P, person_src, layers, base_id, shape):
    """髪のパーツ（12/8 しょーくん「Codexに頼んでしっかり直して」・art.json の hair_from_base.part＝art/source の絵の名前）：
    Codex の「服と体だけ緑（顔・首・髪は残す）」の絵から毛だけを取る。KV では服（フード）の前にあって、色がまざって取り出せない毛束の代わりに、
    服の絵の上にのせる（apply の w が 0 の所）。色は人の層（KV）に合わせ、夜はいつもの服の層の髪の昼⇔夜の比。光のふち（_RIM）は足さない・うしろ（_BACK）は使わない"""
    img = load(P["part"])
    a = np.clip(ndimage.gaussian_filter(matte(img), P.get("part_blur", 0.8)), 0, 1)  # Codex の絵のふちの段（ギザギザ）をならす
    rgb = despill(img)
    # 毛は「顔と首（肌のかたまりと、その中の目・口）でない所」（Codex の髪は KV より赤より＝色あいでは見分けにくい）
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    skin = big_only((r > 190) & (r - b > 25) & (g > 130) & (r - g > 8) & (r - g < 75) & (g - b > 5) & (a > 0.99), 2000)
    face = ndimage.binary_dilation(ndimage.binary_fill_holes(skin), iterations=2)
    Lp = to_lab(rgb)[..., 0]
    lmax = P.get("lmax", 62)
    hm = big_only((a > 0.5) & ~face & (Lp < lmax + 4), P.get("part_min", 200))  # 明るい肌（首のかげのかけら）は毛でない
    # 12/8 12:45 しょーくん「何も変わってない気がする」：ほほの下（KV でフードがあった所）は、Codex の絵でも緑がまざった暗いかげのかたまり（形がぐちゃっとしている）
    # → そこは毛として使わず、その所の服の絵の毛も消して、すき間（うしろの部屋が見える）にする
    olive = big_only((rgb[..., 1] > P.get("part_olive", 0.88) * rgb[..., 0]) & (a > 0.6), 150)
    olive = ndimage.binary_dilation(olive, iterations=2)
    hm = big_only(hm & ~olive, P.get("part_min", 200))
    hm = ndimage.binary_dilation(hm, iterations=2) & (a > 0.02) & ~face & ~((Lp > lmax + 8) & (a > 0.9)) & ~olive  # ふち（半とうめい）まで
    # ほほの下のかげ（Codex の絵は緑がまざった暗いオリーブ色）と、ふちの緑のにじみは、緑を R より下にして茶色に（消すと切れ端が残った）
    rgb[..., 1] = np.minimum(rgb[..., 1], rgb[..., 0] - 4)
    ha = np.clip(ndimage.gaussian_filter(hm.astype(np.float32), 0.6), 0, 1) * a
    s_src = hairness(person_src, P)[0]
    same = (ha > 0.95) & (s_src > 0.5) & (np.abs(rgb - person_src).mean(2) < P.get("part_same", 40))
    if same.sum() > 500:
        rgb = fit_color(rgb, person_src, same, robust=True)
    # 緑がまざった所（ほほの下のかげ・毛のふち）は、明るさはそのまま、色あいを髪の色に（緑を下げるだけではオリーブ色に見えた）
    Y = (0.3 * rgb[..., 0] + 0.59 * rgb[..., 1] + 0.11 * rgb[..., 2])[..., None]
    gr = rgb[..., 1] / np.maximum(rgb[..., 0], 1)
    cont = np.clip((gr - P.get("part_gr", 0.8)) / 0.1, 0, 1)[..., None]
    ok = (ha > 0.95) & (cont[..., 0] == 0)
    ref = np.median(rgb[ok], 0) if ok.sum() > 500 else np.array([150.0, 105.0, 80.0])
    rgb = np.clip(rgb * (1 - cont) + Y * (ref / (0.3 * ref[0] + 0.59 * ref[1] + 0.11 * ref[2])) * cont, 0, 255)
    bd, bn = load_full(base_id, layers, shape), load_full(base_id + "_NIGHT", layers, shape)
    bh = (bd[..., 3] > 0.98) & (hairness(bd[..., :3] / np.maximum(bd[..., 3:4], 1e-3) * 255, P)[0] > 0.5)
    ratio = bn[..., :3][bh].mean(0) / np.maximum(bd[..., :3][bh].mean(0), 1e-3) if bh.sum() > 500 else np.array([0.75, 0.65, 0.63])
    A = ha[..., None]
    day = np.concatenate([rgb / 255 * A, A], -1)
    zero = np.zeros(shape + (4,), np.float32)
    print(f"髪のパーツ {P['part']}：毛 {int((ha > 0.5).sum())} 点・色合わせ {int(same.sum())} 点・夜の比 {np.round(ratio, 3).tolist()}")
    return {"": day, "_NIGHT": np.concatenate([np.clip(rgb / 255 * ratio, 0, 1) * A, A], -1),
            "_RIM": np.concatenate([np.zeros(shape + (3,), np.float32), A], -1), "_BACK": zero, "_BACKN": zero,
            "a": A, "zone": np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(hm | olive, iterations=6).astype(np.float32), 2.0), 0, 1)[..., None],
            "gap": np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(olive, iterations=3).astype(np.float32), 1.5), 0, 1)[..., None]}


def whole_head(cfg, P, layers, base_id, person_src, pm, keep_face):
    """ほかの服の頭を1枚の絵で（12/8 15:07 しょーくん「完全に直る形だったらなんでもいいから作り直して」・art.json の hair_from_base.whole＝art/source の絵の名前）。
    原画の髪（KV）・服の絵（Codex）の毛・髪のパーツをつぎはぎすると、つぎ目で毛の位置がずれて、切れ・もやが残った。
    whole は Codex の「服と体だけ緑（顔・首・髪は残す）」の絵（目・口・前髪・横の毛の位置が原画とずれ 0 を確かめた）。上から：
      1) 髪＝whole の毛（頭のてっぺんから毛先まで1枚）
      2) 顔と耳＝いつもの服の人の層（原画のまま・顔は服で変わらない＝keep_face）
      3) 服＝服の層から服と肌だけ（毛・茶色の暗い所は消す）
      4) すき間うめ＝whole の肌（首・耳のりんかく・原画の毛を消したあとの顔のふち）
    夜は いつもの服の層の昼⇔夜の比（髪と肌で別）・光のふち（_RIM）は髪は いつもの服の層の光・うしろ（_BACK）は顔と服だけ"""
    shape = pm.shape
    yy = np.arange(shape[0])[:, None]
    img = load(P["whole"])
    a2 = np.clip(ndimage.gaussian_filter(matte(img), P.get("part_blur", 0.8)), 0, 1)
    rgb2 = despill(img)
    r, g, b = rgb2[..., 0], rgb2[..., 1], rgb2[..., 2]
    skin2 = big_only((r > 190) & (r - b > 25) & (g > 130) & (r - g > 8) & (r - g < 75) & (g - b > 5) & (a2 > 0.99), 300)
    face2 = ndimage.binary_dilation(ndimage.binary_fill_holes(skin2), iterations=2)
    L2 = to_lab(rgb2)[..., 0]
    lmax = P.get("lmax", 62)
    # ほほの下（KV でフードがあった所）の緑がまざった暗いかげは、毛でも肌でもない＝すき間
    olive = ndimage.binary_dilation(big_only((g > P.get("part_olive", 0.88) * r) & (a2 > 0.6), 150), iterations=2)
    hm = big_only((a2 > 0.5) & ~face2 & (L2 < lmax + 4) & ~olive, P.get("whole_min", 1500))  # かげをぬいたあとに残る小さな毛先（ほほの下の三角）も
    hm = ndimage.binary_dilation(hm, iterations=2) & (a2 > 0.02) & ~face2 & ~((L2 > lmax + 8) & (a2 > 0.9)) & ~olive
    HA = np.clip(ndimage.gaussian_filter(hm.astype(np.float32), 0.6), 0, 1) * a2
    fill_m = (a2 > 0.02) & ~olive & (HA < 0.98) & ndimage.binary_dilation(face2, iterations=1)  # 毛でない所（顔・耳・首と、そのりんかく）だけ。ぬいた小さな毛先は入れない
    fill_m &= yy < keep_face - P.get("fill_above", 30)  # 首は服の層の首だけ（2つの首のふちが重なってギザギザになった）
    FA = np.where(fill_m, a2, 0) * (1 - HA)
    # 色：髪は KV の髪に、肌は KV の肌に（同じ所どうし・ずれ 0）
    s_src = hairness(person_src, P)[0]
    hair_rgb = rgb2.copy()
    hair_rgb[..., 1] = np.minimum(hair_rgb[..., 1], hair_rgb[..., 0] - 4)
    same = (HA > 0.95) & (s_src > 0.5) & (np.abs(hair_rgb - person_src).mean(2) < 40)
    if same.sum() > 500:
        hair_rgb = fit_color(hair_rgb, person_src, same, robust=True)
    Y = (0.3 * hair_rgb[..., 0] + 0.59 * hair_rgb[..., 1] + 0.11 * hair_rgb[..., 2])[..., None]
    # 毛のふちの緑のにじみ（G/R が原画の髪の 97% より上＝0.75 から）は、明るさのまま髪の色に（左の毛のふちが緑がかって見えた）
    cont = np.clip((hair_rgb[..., 1] / np.maximum(hair_rgb[..., 0], 1) - P.get("whole_gr", 0.74)) / 0.06, 0, 1)[..., None]
    ok = (HA > 0.95) & (cont[..., 0] == 0)
    ref = np.median(hair_rgb[ok], 0) if ok.sum() > 500 else np.array([150.0, 105.0, 80.0])
    hair_rgb = np.clip(hair_rgb * (1 - cont) + Y * (ref / (0.3 * ref[0] + 0.59 * ref[1] + 0.11 * ref[2])) * cont, 0, 255)
    sk_same = skin2 & ~ndimage.binary_dilation(~skin2, iterations=3) & (pm > 0.99) & (np.abs(rgb2 - person_src).mean(2) < 40)
    skin_rgb = fit_color(rgb2, person_src, sk_same, robust=True) if sk_same.sum() > 500 else rgb2
    # すき間うめのりんかく（Codex の絵の暗い線）にも緑がまざっていた（まゆの上に緑の線が出た）→ 緑を R より下に・明るさのまま茶色に
    Ys = (0.3 * skin_rgb[..., 0] + 0.59 * skin_rgb[..., 1] + 0.11 * skin_rgb[..., 2])[..., None]
    cs = np.clip((skin_rgb[..., 1] / np.maximum(skin_rgb[..., 0], 1) - 0.82) / 0.08, 0, 1)[..., None]
    skin_rgb = np.clip(skin_rgb * (1 - cs) + Ys * (ref / (0.3 * ref[0] + 0.59 * ref[1] + 0.11 * ref[2])) * cs, 0, 255)
    H_kv = masks(person_src, pm, P["_room"], P["_keep"], keep_face, P)[0]
    # 2) 顔と耳（原画）：KV の肌のかたまり（耳も）の中（目・口をふくむ）・keep_face より上
    r1, g1, b1 = person_src[..., 0], person_src[..., 1], person_src[..., 2]
    skin1 = big_only(ndimage.binary_opening((r1 > 190) & (r1 - b1 > 25) & (g1 > 130) & (r1 - g1 > 8) & (r1 - g1 < 75) & (g1 - b1 > 5) & (pm > 0.99), iterations=1), 300)
    # りんかく（あごの線）も原画から：肌のかたまりから 2 点まで（すき間うめの線とつぐと、あごの線がとぎれた）
    FM = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(ndimage.binary_fill_holes(skin1), iterations=2).astype(np.float32), 0.6), 0, 1)
    FM = FM * np.clip((keep_face - yy) / P.get("face_ramp", 20), 0, 1)  # 首は服の層へなめらかに（keep_face で横の段が出た）
    # 夜・光のふち
    bd, bn, br = (load_full(base_id + s, layers, shape) for s in ("", "_NIGHT", "_RIM"))
    def ratio(m):
        return bn[..., :3][m].mean(0) / np.maximum(bd[..., :3][m].mean(0), 1e-3) if m.sum() > 500 else np.array([0.75, 0.65, 0.63])
    bh = (bd[..., 3] > 0.98) & (s_src > 0.5)
    rh, rs = ratio(bh), ratio((bd[..., 3] > 0.98) & skin1)
    rim = br[..., :3] / np.maximum(br[..., 3:4], 1e-3)
    A, F = HA[..., None], FA[..., None]
    zero3 = np.zeros(shape + (3,), np.float32)
    hair = {"": hair_rgb / 255 * A, "_NIGHT": np.clip(hair_rgb / 255 * rh, 0, 1) * A, "_RIM": rim * A, "_BACK": zero3, "_BACKN": zero3}
    fill = {"": skin_rgb / 255 * F, "_NIGHT": np.clip(skin_rgb / 255 * rs, 0, 1) * F, "_RIM": zero3, "_BACK": zero3, "_BACKN": zero3}
    print(f"頭は1枚（whole {P['whole']}）：毛 {int((HA > 0.5).sum())} 点・顔（原画） {int((FM > 0.5).sum())} 点・すき間うめ {int((FA > 0.5).sum())} 点・夜の比 髪 {np.round(rh, 3).tolist()} 肌 {np.round(rs, 3).tolist()}")
    for O in cfg.get("outfits", []):
        if not O.get("hair_from_base", True) or O["id"] not in layers or base_id not in layers:
            continue
        sufs = [s for s in SUFFIXES if base_id + s in layers and O["id"] + s in layers]
        box = union_box([layers[base_id + s]["anchor"] for s in sufs] + [layers[O["id"] + s]["anchor"] for s in sufs])
        od = load_full(O["id"], layers, shape)
        rgb_d = od[..., :3] / np.maximum(od[..., 3:4], 1e-3) * 255
        # 3) 服の層から残すのは服（青・灰・うす紫など＝B が R に近いか、色の少ない所）と明るい所（肌）だけ。毛（原画の毛・Codex の毛先とかげ）は消す
        lum = 0.3 * rgb_d[..., 0] + 0.59 * rgb_d[..., 1] + 0.11 * rgb_d[..., 2]
        Rd, Bd = rgb_d[..., 0], rgb_d[..., 2]
        # 色の少なさは R に対する割合で（冬のニットの灰色は R−B が 28 でも割合 0.24・髪は暗くても 0.45 くらい）
        # 肌は かげでも R が高い（首のかげ R 186〜215・髪は R 150 くらい）：明るさだけで見ると首のかげが消えて、首にすき間が出た
        keep_o = np.maximum.reduce([np.clip((Bd - Rd + 18) / 8, 0, 1), np.clip((0.40 - (Rd - Bd) / np.maximum(Rd, 1)) / 0.08, 0, 1),
                                    np.clip((lum - 150) / 15, 0, 1), np.clip((Rd - P.get("skin_r", 180)) / 8, 0, 1)])
        hs = hairness(rgb_d, P)[0]
        skin_r = np.clip((Rd - P.get("skin_r", 180)) / 8, 0, 1)
        keep_o = keep_o * (1 - np.clip(hs * 2, 0, 1) * (1 - skin_r) * (yy < keep_face + P.get("whole_hs_rows", 10)))  # 頭のまわりは髪らしい明るい毛も消す（肌の R のかげは残す）
        # 消すのは毛のそば（原画の毛・whole の毛・服の絵の毛から 4 点）だけ。あごの下の首のかげ（茶色で暗い肌）は残す（消すとえりのそばが白くぬけた）
        near_hair = ndimage.binary_dilation(H_kv | hm | ((hs > 0.3) & (od[..., 3] > 0.05)), iterations=P.get("whole_near", 4))
        keep_o = 1 - (1 - keep_o) * np.clip(ndimage.gaussian_filter(near_hair.astype(np.float32), 1.0), 0, 1)
        # 服の中のすき間と、服のりんかく（服のそばの暗い線）は残す（えりのふちが点々になり、デニムに白い点が出た）
        clothes = ((Bd >= Rd - 12) | ((Rd - Bd) / np.maximum(Rd, 1) < 0.25)) & (od[..., 3] > 0.5) & (lum > 40)
        clothes = big_only(ndimage.binary_closing(clothes, iterations=2), 300)
        keep_o = np.maximum(keep_o, (clothes | ((lum < 120) & ndimage.binary_dilation(clothes, iterations=2) & (yy > keep_face - 10))).astype(np.float32))
        for x0, y0, x1, y1 in O.get("erase_hair", []):
            keep_o[y0:y1, x0:x1] = np.minimum(keep_o[y0:y1, x0:x1], np.clip((Bd - Rd + 18) / 8, 0, 1)[y0:y1, x0:x1] + np.clip((lum - 150) / 15, 0, 1)[y0:y1, x0:x1])
        K = np.clip(ndimage.gaussian_filter(keep_o, 0.5), 0, 1)[..., None]
        outs = {}
        for s in sufs:
            bs = load_full(base_id + s, layers, shape)
            os_ = od if s == "" else load_full(O["id"] + s, layers, shape)
            fa = F if s in ("", "_NIGHT", "_RIM") else F * 0
            fill_s = np.concatenate([fill[s], fa], -1) if s not in ("_BACK", "_BACKN") else np.zeros(shape + (4,), np.float32)
            hair_s = np.concatenate([hair[s], A], -1) if s not in ("_BACK", "_BACKN") else np.zeros(shape + (4,), np.float32)
            face_s = bs * FM[..., None]
            clo_s = os_ * K
            low = clo_s + fill_s * (1 - clo_s[..., 3:4])
            mid = face_s + low * (1 - face_s[..., 3:4])
            outs[s] = hair_s + mid * (1 - hair_s[..., 3:4])
        # 人の中の細いすき間（服の絵の えりと首のあいだ・原画ではフードがうめていた）は、まわりの色でうめる（首のよこに白い線が出た）
        da = outs[""][..., 3]
        # 囲まれたすき間と、外に口のある細い切れこみ（えりと首のあいだ：幅 6 点まで）の両方
        closed = ndimage.grey_closing(da, size=(P.get("notch", 7),) * 2)
        holes = ((ndimage.binary_fill_holes(da > 0.5) & (da < 0.5)) | (closed - da > 0.3)) & (yy > keep_face - P.get("hole_rows", 60))
        hair_near = ndimage.binary_dilation(HA > 0.3, iterations=2)  # 毛にふれるすき間（毛と毛・毛と首のあいだ＝うしろの部屋が見える所）は、まるごとうめない（耳のよこに黒い線が出た）
        lab, k = ndimage.label(holes)
        thin = np.zeros_like(holes)
        if k:
            sz = np.bincount(lab.ravel())
            wide = ndimage.binary_opening(holes, iterations=P.get("hole_w", 5))
            # うめるのは、服の絵（Codex）でも人がかいてある所（肌・服）だけ。服の絵で緑の所（毛と毛のすき間・あごと えりのあいだ）はうしろの部屋のまま
            src_on = matte(load(O["src"])) > 0.5
            thin = holes & ~ndimage.binary_dilation(wide, iterations=1) & src_on & ~ndimage.binary_dilation(HA > 0.05, iterations=3)  # 毛のそばはうめない（毛のふちが黒くギザギザになった）
        if thin.any():
            import cv2
            hm8 = ndimage.binary_dilation(thin, iterations=1).astype(np.uint8)
            for s in list(outs):
                o4 = outs[s]
                if s in ("_BACK", "_BACKN", "_RIM"):  # うしろと光のふちは、うめた所にはのせない（光のふち＝色 0・すけない）
                    a_new = np.where(hm8[..., None] > 0, 1.0 if s == "_RIM" else 0.0, o4[..., 3:4])
                    outs[s] = np.concatenate([o4[..., :3] * (1 - hm8[..., None]), a_new], -1)
                    continue
                aa = np.maximum(o4[..., 3:4], 1e-4)
                col = np.clip(o4[..., :3] / aa * 255, 0, 255).astype(np.uint8)
                col = cv2.inpaint(col, hm8, 3, cv2.INPAINT_TELEA).astype(np.float32) / 255
                a_new = np.where(hm8[..., None] > 0, 1.0, o4[..., 3:4])
                outs[s] = np.concatenate([col * a_new, a_new], -1)
            print(f"  {O['id']}：人の中の細いすき間 {int(thin.sum())} 点をうめた")
        for s in ("_BACK", "_BACKN"):
            if s in outs:
                outs[s] = outs[s] * (outs[""][..., 3:4] > 0.001)
        keep = tidy_mask(outs[""][..., 3], P) if P.get("tidy", True) else None
        for s, out in outs.items():
            if keep is not None:
                out = out * keep[..., None]
            a = out[..., 3]
            rgb = out[..., :3] / np.maximum(a, 1e-4)[..., None] * 255
            save(O["id"] + s, rgb, a, layers, box=box)


def kv_face_mask(person_rgb, pm, grow=3, seeds=None):
    """原画（人の層）の顔の中（12/9 表情の差分は顔の外をぬらない）：口と目の点をふくむ肌のかたまり（かげの肌もふくむ）・中の穴（目・眉・口）をうめて、りんかく grow 点まで。
    seeds＝art.json の face の目と口の点（なければ、いちばん大きい肌のかたまり）"""
    r, g, b = person_rgb[..., 0], person_rgb[..., 1], person_rgb[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    sk = (r > 150) & (r > g + 12) & (g > b) & (r - b > 35) & (lum > 115) & (pm > 0.9)
    sk = ndimage.binary_opening(sk, iterations=1)
    lab, n = ndimage.label(sk)
    if not n:
        return np.zeros(pm.shape, bool)
    ids = set()
    for x, y in (seeds or []):
        x, y = int(x), int(y)
        win = lab[max(0, y - 6):y + 7, max(0, x - 6):x + 7]
        vals = win[win > 0]
        if vals.size:
            ids.add(int(np.bincount(vals).argmax()))
    if not ids:
        ids = {1 + int(np.argmax(ndimage.sum(sk, lab, index=np.arange(1, n + 1))))}
    face = np.isin(lab, list(ids))
    face = ndimage.binary_fill_holes(ndimage.binary_closing(face, iterations=4))
    return ndimage.binary_dilation(face, iterations=grow)


def face_overlays(layers, char_prefix, shape, kinds=("_EYES", "_MOUTH", "_BLINK")):
    """表情・まばたきの差分がぬる所（どの差分でも）。ここは いつもの服の層（原画）のままにする（表情が出たときに色や毛が変わらない）"""
    m = np.zeros(shape, bool)
    disk = json.loads((OUT / "layers.json").read_text(encoding="utf-8"))["layers"]  # 表情の層は make_layers のあとのほうで作るので、前に作ったものを読む
    for k, v in {**disk, **layers}.items():
        if k.startswith(char_prefix) and any(s in k for s in kinds) and not k.endswith("_NIGHT"):
            x, y, w, h = v["anchor"]
            a = np.asarray(Image.open(OUT / v["file"]).convert("RGBA"))[..., 3] > 8
            m[y:y + h, x:x + w] |= a
    return m


def single_outfits(cfg, P, layers, base_id, pm):
    """ほかの服は、その服の1枚の絵（12/8 17:05 しょーくん「なんで作り直してるのに まだ髪の毛が途切れてたり、別の色が残ってたりするの？」）。
    原画の顔・Codex の髪・服の絵をつぎはぎすると、つぎ目（あごの下・首のよこ・毛先）に色と形のずれが出た
    → art.json の outfits の "single"＝Codex が髪も服もいっしょに描いた1枚の絵（art/source の名前）。緑をぬいて、色をいつもの服の層にそろえるだけ。
    原画のままにするのは、表情・まばたきの差分がぬる所とそのまわり（face_pad 点・ぼかして入れる）だけ（表情が出ても色が変わらない）。
    夜はいつもの服の層の昼⇔夜の比（場所ごと・ぼかす）、光のふちはいつもの服の層の光、うしろ（_BACK）は 0（部屋を焼きこんでいない）。
    机のふち（絵の下のはし）は make_layers が作った服の層のまま"""
    shape = pm.shape
    yy = np.arange(shape[0])[:, None]
    bd, bn, br = (load_full(base_id + s, layers, shape) for s in ("", "_NIGHT", "_RIM"))
    base_rgb = bd[..., :3] / np.maximum(bd[..., 3:4], 1e-3) * 255
    # 夜の比（場所ごと）：いつもの服の層のすけない所の 夜÷昼 を、ぼかして、ない所は近い所から
    on = bd[..., 3] > 0.9
    ratio = np.where(on[..., None], bn[..., :3] / np.maximum(bd[..., :3], 1e-3), 0)
    idx = ndimage.distance_transform_edt(~on, return_distances=False, return_indices=True)
    ratio = ratio[idx[0], idx[1]]
    ratio = np.stack([ndimage.gaussian_filter(ratio[..., c], 3) for c in range(3)], -1)
    rim_rgb = np.where(on[..., None], br[..., :3] / np.maximum(br[..., 3:4], 1e-3), 0)[idx[0], idx[1]]
    # 原画のままの所：表情の差分がぬる所＋まわり face_pad 点（ぼかして入れる）
    ov = face_overlays(layers, base_id.rsplit("_READ_", 1)[0] + "_READ_", shape)
    pad = P.get("face_pad", 4)
    FM = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(ov, iterations=pad + 3).astype(np.float32), 2.0), 0, 1)
    FM = np.maximum(FM, ndimage.binary_dilation(ov, iterations=pad).astype(np.float32))
    print(f"服ごとに1枚の絵（single）：原画のままの所（表情の差分＋{pad} 点） {int((FM > 0.5).sum())} 点")
    for O in cfg.get("outfits", []):
        if not O.get("single") or O["id"] not in layers:
            continue
        img = load(O["single"])
        a = np.clip(ndimage.gaussian_filter(matte(img), P.get("single_blur", 0.7)), 0, 1)
        rgb = despill(img)
        # 毛のふちの緑のにじみ・ほほの下の緑がまざったかげは、明るさのまま髪の色に
        same = (a > 0.99) & on & (np.abs(rgb - base_rgb).mean(2) < 14)
        rgb = fit_color(rgb, base_rgb, same, robust=True) if same.sum() > 2000 else rgb
        gr = rgb[..., 1] / np.maximum(rgb[..., 0], 1)
        s_b = hairness(base_rgb, P)[0] * on
        ref = np.median(base_rgb[s_b > 0.5], 0) if (s_b > 0.5).sum() > 500 else np.array([150.0, 105.0, 80.0])
        Y = (0.3 * rgb[..., 0] + 0.59 * rgb[..., 1] + 0.11 * rgb[..., 2])[..., None]
        # 緑がかった所だけ（G が R と B のまん中より大きい・暗め）：灰色のニット（G が R と B のまん中より小さい）・青い服はさわらない
        cont = (np.clip((rgb[..., 1] - (rgb[..., 0] + rgb[..., 2]) / 2 + 2) / 8, 0, 1) * (Y[..., 0] < 170) * (rgb[..., 1] > rgb[..., 2] + 6))[..., None]
        rgb = np.clip(rgb * (1 - cont) + Y * (ref / (0.3 * ref[0] + 0.59 * ref[1] + 0.11 * ref[2])) * cont, 0, 255)
        A = a[..., None]
        F = FM[..., None] * on[..., None]
        day = np.concatenate([rgb / 255 * A, A], -1)
        day = bd * F + day * (1 - F)
        night = np.concatenate([np.clip(rgb / 255 * ratio, 0, 1) * A, A], -1)
        night = bn * F + night * (1 - F)
        rim = np.concatenate([rim_rgb * A, A], -1)
        rim = br * F + rim * (1 - F)
        zero = np.zeros(shape + (4,), np.float32)
        outs = {"": day, "_NIGHT": night, "_RIM": rim, "_BACK": zero, "_BACKN": zero}
        # 机のふち：絵の下のはしより下は make_layers の服の層のまま
        ob = int(np.where((a > 0.5).any(1))[0].max())
        sufs = [s for s in SUFFIXES if O["id"] + s in layers]
        old = {s: load_full(O["id"] + s, layers, shape) for s in sufs}
        low = np.clip((yy - (ob - 6)) / 6, 0, 1)[..., None] * np.ones((1, shape[1], 1), np.float32)
        for s in sufs:
            if s in outs:
                o2 = outs[s] * (1 - low) + old[s] * low
                outs[s] = o2 if s not in ("_BACK", "_BACKN") else old[s] * low
        keep = tidy_mask(outs[""][..., 3], P) if P.get("tidy", True) else None
        box = union_box([layers[O["id"] + s]["anchor"] for s in sufs] + [layers[base_id + s]["anchor"] for s in sufs if base_id + s in layers])
        for s in sufs:
            out = outs[s] * (keep[..., None] if keep is not None else 1)
            aa = out[..., 3]
            save(O["id"] + s, out[..., :3] / np.maximum(aa, 1e-4)[..., None] * 255, aa, layers, box=box)
        print(f"  {O['id']}：{O['single']}・色合わせ {int(same.sum())} 点・緑のにじみ {int((cont[..., 0] > 0.5).sum())} 点")


def tidy_mask(a, P):
    """切れ端ともやを消す（12/8 しょーくん「切れてたり、ギザギザを無くすことを優先」）：
    こい所（0.3 より上）で人とつながらない小さなかけら（frag 点より小さい）と、こい所から near 点より遠いうすい毛（すき間の中のりんかくの残りなど）は消す。
    ふちは少しぼかして切り口にしない。どの版（_RIM・_BACK・_NIGHT・_BACKN）にも同じ重みをかける"""
    strong = a > P.get("tidy_a", 0.3)
    lab, k = ndimage.label(strong, structure=np.ones((3, 3)))
    if not k:
        return np.ones_like(a)
    sz = np.bincount(lab.ravel())
    sz[0] = 0
    body = np.isin(lab, np.nonzero(sz >= P.get("frag", 2000))[0])
    near = ndimage.binary_dilation(body, iterations=P.get("near", 2))
    keep = np.clip(ndimage.gaussian_filter(near.astype(np.float32), 0.7) * 1.25, 0, 1)
    keep[ndimage.binary_dilation(body, iterations=1)] = 1
    return keep
