"""緑の背景の絵のふちを「人の色」と「すけ具合」に分ける（12/9・服ごとに1枚の絵のふち）。

Codex の絵の毛のふち・細い毛は、人の色と緑の背景がまざった色で描かれている。
「人か緑か」を決めて切ると、まざった所がオリーブ色の点や、ちぎれた点線になった（こはるのお風呂上がりの髪のふち）。
ここでは、ふちの1点ごとに
    いまの色 = a × (人の色) + (1 − a) × (緑の背景の色)
とみなし、人の色は「近くの、緑がまざっていない所の色」と同じ色み（明るさだけちがう）として、a（すけ具合）と人の色を求める。
→ ふちは人の色のまま、なめらかにすける（点線・オリーブ色にならない）。細い毛も、とぎれずにうすく残る。
"""
import numpy as np
from scipy import ndimage


def unmix(img, keyed, zone_in=3, zone_out=2, solid_d=3, s_lo=0.2, s_hi=1.5, frag_px=60, tint_g=4, tint_reach=12, ref_sigma=4, edge_sigma=0.7):
    """img: 緑の背景の絵（H×W×3・0〜255）。keyed: 人とみなした所（bool・かけらと穴はかたづけ済み）。
    返す: (F, alpha) F＝人の色（ふちは求めた色・中は img のまま）、alpha＝すけ具合（0〜1）"""
    img = img.astype(np.float32)
    g_ex = img[..., 1] - np.maximum(img[..., 0], img[..., 2])
    far_bg = (g_ex > 60) & ~ndimage.binary_dilation(keyed, iterations=8)
    B = np.median(img[far_bg], 0) if far_bg.sum() > 500 else np.array([0.0, 250.0, 0.0], np.float32)
    d_in = ndimage.distance_transform_edt(keyed)
    d_out = ndimage.distance_transform_edt(~keyed)
    gx = img[..., 1] - (img[..., 0] + img[..., 2]) / 2
    Y = 0.3 * img[..., 0] + 0.59 * img[..., 1] + 0.11 * img[..., 2]
    # 色のお手本にする所：ふちから solid_d 点より中・緑が勝っていない・暗いのに緑がかった所（毛のオリーブ色のかげ）でない
    solid = keyed & (d_in >= solid_d) & (g_ex < -4) & ((gx < tint_g) | (Y > 150))
    if not solid.any():
        return img, keyed.astype(np.float32)
    # お手本の色は、まわりの「お手本にする所」のぼかした平均（1点だけだと、毛の中の赤茶の線の色をひろって毛先が赤紫になった）
    w = ndimage.gaussian_filter(solid.astype(np.float32), ref_sigma)
    Sc = np.stack([ndimage.gaussian_filter(img[..., c] * solid, ref_sigma) for c in range(3)], -1) / np.maximum(w, 1e-6)[..., None]
    okw = w > 0.05
    _, idx = ndimage.distance_transform_edt(~okw, return_indices=True)
    Fr = Sc[idx[0], idx[1]]
    zone = (keyed & (d_in < zone_in)) | (~keyed & (d_out <= zone_out))
    # 中のほうでも、緑がうつった所（G が R と B のまん中より tint_g より大きい・まわりの人の色ではない所）は、色だけ同じやり方で直す（すけさせない）
    #   （しおり・あおいの細い毛先の中のオリーブ色のすじ・首の毛の中の緑の点）
    d_s = ndimage.distance_transform_edt(~solid)
    tint = keyed & ~zone & ~solid & (gx > tint_g) & (d_s <= tint_reach)
    zone = zone | tint
    P = img[zone]; R = Fr[zone]
    r = P - B
    a11 = (R * R).sum(1); a12 = -(R * B).sum(1); a22 = float((B * B).sum())
    b1 = (R * r).sum(1); b2 = -(r * B).sum(1)
    det = np.maximum(a11 * a22 - a12 * a12, 1e-3)
    u = (a22 * b1 - a12 * b2) / det
    a = np.clip((a11 * b2 - a12 * b1) / det, 0, 1)
    s = np.clip(u / np.maximum(a, 0.05), s_lo, s_hi)
    Fz = np.clip(R * s[:, None], 0, 255)
    F = img.copy(); F[zone] = Fz
    alpha = keyed.astype(np.float32)
    alpha[zone] = a
    alpha[tint] = 1.0
    # ふちのすけ具合をうすくならす（1点の線の階段が、点線のこい・うすいのくり返しに見えた：こはるの休みの日のセーターの肩）
    if edge_sigma > 0:
        edge = ~(keyed & ~zone) | tint
        alpha = np.where(edge & ~tint, ndimage.gaussian_filter(alpha, edge_sigma), alpha)
        have = keyed | zone
        _, idx2 = ndimage.distance_transform_edt(~have, return_indices=True)
        F = np.where(have[..., None], F, F[idx2[0], idx2[1]])
    # 人とつながらない小さなうすいかけらは消す（浮いた点）
    lab, n = ndimage.label(alpha > 0.25, structure=np.ones((3, 3)))
    if n:
        sz = np.bincount(lab.ravel()); sz[0] = 0
        small = np.isin(lab, np.nonzero((sz > 0) & (sz < frag_px))[0])
        alpha[small] = 0
    alpha[alpha < 0.04] = 0
    return F, alpha
