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


ER_FIXED = {}  # <服>_EYE_<気分> → コードで直したあとの表情の絵（差分の四角で切った物）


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


def dashes(rgb, zone, v, cut, max_px, pale=False):
    """目の上（v が −cut〜−5）の、はなれた小さな暗い線・点（max_px 点まで）。髪の毛（目のまわりの外までつづく物・大きい物）は入れない
    pale：白っぽい・灰色の線（肌より赤みがうすい）も（12/10 10:17 しょーくん「こはるの秋の笑う右目のはしの白いすじ」：Codex が閉じた目の上に
    開いた目の上まつげのかけらを白っぽく残していた。閉じた目だけ＝開いた目では白目がこの帯に入るので使わない）"""
    L = rgb.mean(2)
    skin = zone & (L > 170)
    G = lambda x: ndimage.gaussian_filter(x, 6)
    wsk = np.maximum(G(skin.astype(np.float32)), 1e-3)
    loc = G(np.where(skin, L, 0)) / wsk
    dark = zone & (L < loc - 20)
    band = (v > -cut) & (v < -5)
    edge = ndimage.binary_dilation(~zone, iterations=1)

    def small(mask, on_skin=0.0):
        lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
        if not n:
            return np.zeros(L.shape, bool)
        sz = np.bincount(lab.ravel())
        touch = np.zeros(n + 1, bool); touch[np.unique(lab[edge & (lab > 0)])] = True
        inband = ndimage.sum(band, lab, np.arange(n + 1)) >= sz * 0.9  # ほとんど全部が目の上の帯の中
        keep = (sz <= max_px) & ~touch & inband
        if on_skin:
            # まわり（2 点の輪）が肌の明るさの物だけ（12/10：しおりの部屋着で、毛束の明るい所〔髪のつや〕を肌でうめて毛束に穴があいた）
            grown = ndimage.grey_dilation(lab, size=(5, 5)) * (lab == 0)
            ring_n = np.bincount(grown.ravel(), minlength=n + 1)
            ring_sk = np.bincount(grown.ravel(), weights=(L > loc - 25).ravel().astype(np.float64), minlength=n + 1)
            keep = keep & (ring_sk >= ring_n * on_skin)
        keep[0] = False
        return np.isin(lab, np.nonzero(keep)[0])

    out = small(dark)
    if pale:  # 暗い線とは別に数える（白いすじが髪の毛にふれていると、髪とつながって外された）
        s = rgb[..., 0] - rgb[..., 2]
        locs = G(np.where(skin, s, 0)) / wsk
        # 白いすじ（赤みがずっとうすい）と、そのふちの灰色の線（少し暗くて赤みがうすい＝白いすじを消したあとに残った）
        out = out | small(zone & (L > 140) & ((s < locs - 25) | ((L < loc - 8) & (s < locs - 8))), on_skin=0.7)
    return out


def tone_fix(er, base, d, changed, zone, skinish, cheeks):
    """12/10 10:17 しょーくん「あおいの秋のこっちを見る右目の下が少し明るい」：Codex の表情の絵は、肌の明るさが服の絵と少しちがう
    （目のまわりで −2〜+8）ことがあり、差分のふちで段になった → 変わっていない肌（両方の絵で肌・ちがいが小さい・差分から 3 点はなす・
    ほほはのぞく＝頬の赤みは別）で色の比を測り、大きくぼかして表情の絵にかける（変わった所は、まわりの比でうめる）。
    まぶたの所そのものでは測らない（12/10 朝：そこで明るさをそろえると、まぶたが灰色になった）"""
    near = ndimage.binary_dilation(zone, iterations=12)
    ok = near & skinish(er) & skinish(base) & (d < 30) & ~ndimage.binary_dilation(changed, iterations=3) & ~cheeks
    if ok.sum() < 200:
        return er
    lr = np.log(np.maximum(base, 1) / np.maximum(er, 1)) * ok[..., None]
    okf = ok.astype(np.float32)
    w, wb = ndimage.gaussian_filter(okf, 8), ndimage.gaussian_filter(okf, 24)
    f_s = np.stack([ndimage.gaussian_filter(lr[..., c], 8) for c in range(3)], -1) / np.maximum(w, 1e-4)[..., None]
    f_b = np.stack([ndimage.gaussian_filter(lr[..., c], 24) for c in range(3)], -1) / np.maximum(wb, 1e-4)[..., None]
    t = np.clip(w / 0.15, 0, 1)[..., None]
    f = np.clip(f_s * t + f_b * (1 - t), -0.1, 0.1)
    return np.clip(er * np.exp(f), 0, 255)


def lash_specks(rgb, zone, v, u, max_px=12):
    """閉じた目の線（こい線）の中にかこまれた、小さな明るい点（12/10 しおりの部屋着の笑う -3：右目の線に灰色の点）。
    まわり（1 点の輪）のほとんどがこい線の物だけ。目の線の上（|v|＜8・目がしらと目じりのあいだ）だけ（目の外の髪のすき間は入れない）"""
    L = rgb.mean(2)
    dark = L < 90
    # 線の中の、まわりの線より明るい所（12/10 しおりの休みの日・冬の笑う：線の中のつや〔L 70〜115・線は 40〜60〕は L < 90 でも点に見えた）
    core = dark & (L < 70)
    loc = ndimage.gaussian_filter(np.where(core, L, 0), 2) / np.maximum(ndimage.gaussian_filter(core.astype(np.float32), 2), 1e-3)
    filled = ndimage.binary_fill_holes(ndimage.binary_closing(dark, iterations=2))
    holes = filled & (L > loc + 20) & zone & (np.abs(v) < 8) & (u > 0.05) & (u < 0.95)
    lab, n = ndimage.label(holes, structure=np.ones((3, 3)))
    if not n:
        return np.zeros(L.shape, bool)
    sz = np.bincount(lab.ravel())
    grown = ndimage.grey_dilation(lab, size=(3, 3)) * (lab == 0)
    ring_n = np.bincount(grown.ravel(), minlength=n + 1)
    ring_d = np.bincount(grown.ravel(), weights=dark.ravel().astype(np.float64), minlength=n + 1)
    # 小さくまるい点だけ（線のはしの細くなる所・線の中の長いつやは絵のうち＝そのまま）
    sl = ndimage.find_objects(lab)
    small_box = np.array([True] + [max(q[0].stop - q[0].start, q[1].stop - q[1].start) <= 5 for q in sl])
    keep = (sz <= max_px) & (ring_d >= ring_n * 0.9) & small_box
    keep[0] = False
    return np.isin(lab, np.nonzero(keep)[0])


def fill_dark(rgb, mask):
    """mask の所を、まわりのこい線の色（ぼかした平均）でうめる"""
    dk = (rgb.mean(2) < 90) & ~mask
    w = ndimage.gaussian_filter(dk.astype(np.float32), 2)
    col = np.stack([ndimage.gaussian_filter(rgb[..., c] * dk, 2) for c in range(3)], -1) / np.maximum(w, 1e-3)[..., None]
    m = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(mask, iterations=1).astype(np.float32), 0.7) * 1.5, 0, 1)[..., None]
    return rgb * (1 - m) + col * m


def fill_skin(rgb, mask, zone):
    """mask の所を、まわりの肌の色（ぼかした平均）でうめる"""
    L = rgb.mean(2)
    good = zone & ~ndimage.binary_dilation(mask, iterations=2) & (L > 160)
    w = ndimage.gaussian_filter(good.astype(np.float32), 4)
    col = np.stack([ndimage.gaussian_filter(rgb[..., c] * good, 4) for c in range(3)], -1) / np.maximum(w, 1e-3)[..., None]
    m = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(mask, iterations=1).astype(np.float32), 0.8) * 1.5, 0, 1)[..., None]
    return rgb * (1 - m) + col * m


def own_eyes(O, rgba, fld, zw, skinish, ez, F, shape, layers, night):
    """O＝art.json の服・rgba＝服の透明の絵（そのまま）・fld と zw＝服の色の比（服の層＝絵×exp(fld×zw)）・ez＝目のまわりと頬
    表情の絵は、目のまわりの肌（閉じたまぶたなど・服の絵では目だった所）にも比をかける（12/10：かけないと、まぶたが白っぽいしみに見えた）"""
    zone = ndimage.binary_dilation(ez, iterations=4)
    cheeks = np.maximum.reduce(face_shapes(F, shape, "cheeks")) > 0.05
    # 12/10 8:00 しょーくん「表情変えたら、眉毛が二重になってたり、段がズレてたりする」：Codex が表情の絵で眉も少し動かしていて、
    #   差分が眉の一部だけをぬった → 眉は服の絵のまま（目じりと目がしらを結ぶ線から brow_cut 点より上は差分に入れない・4 点でぼかす）
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]].astype(np.float32)
    eyes = [F["eyes"]["left"], F["eyes"]["right"]]
    mids = [((a[0] + b[0]) / 2) for a, b in eyes]
    near = np.argmin(np.stack([np.abs(xx - m) for m in mids]), 0)
    v = np.zeros(shape, np.float32)
    u = np.zeros(shape, np.float32)  # 目がしら→目じりの向きの位置（0〜1）
    for i, ((x0, y0), (x1, y1)) in enumerate(eyes):
        ang = np.arctan2(y1 - y0, x1 - x0); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        vi = -(xx - cx) * np.sin(ang) + (yy - cy) * np.cos(ang)  # 線より上がマイナス
        v = np.where(near == i, vi, v)
        ln = max(np.hypot(x1 - x0, y1 - y0), 1.0)
        u = np.where(near == i, ((xx - x0) * (x1 - x0) + (yy - y0) * (y1 - y0)) / ln ** 2, u)
    below = np.clip((v + F.get("brow_cut", 24)) / 4.0, 0, 1)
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
        # 12/10 しょーくん「段がズレてたり」：服の絵の二重の線（うすい線）は、表情の絵で消えていても、ちがいが小さくて差分に入らず残った
        #   → 目の上の帯（眉より下）の肌の所は、小さなちがい（8 より上）も入れる（髪の毛のような こい所は入れない）
        Lb = rgba[..., :3].mean(2)
        skb = zone & (Lb > 170)
        locb = ndimage.gaussian_filter(np.where(skb, Lb, 0), 6) / np.maximum(ndimage.gaussian_filter(skb.astype(np.float32), 6), 1e-3)
        lidz = np.maximum.reduce([lid_shape(shape, c, 6, F.get("brow_cut", 24), 18) for c in eyes]) > 0.05  # 目のすぐ上（眉より下）と目の下（12/10：目の下の うすいちがいを入れないと、差分のふちがでこぼこの段に見えた）
        low = (ndimage.gaussian_filter(d, 0.7) > 8) & lidz & (Lb > locb - 32) & (e[..., :3].mean(2) > locb - 32)  # 髪の毛（こい所）は入れない
        m = m | low
        # 元の目の細い線（下まつげ・目の下の線）が肌になった所も入れる（12/10 こはるの笑う「目の下にうすいだ円」：細い線は
        #   上の opening で消えて差分に入らず、服の絵の元の目の下の線が うすく見えた）。表情の絵で肌の所だけ（髪は入れない）
        Le = e[..., :3].mean(2)
        sk_e = (Le > 150) & (e[..., 0] - e[..., 2] > 25)
        m = m | ((ndimage.gaussian_filter(d, 0.5) > 22) & lidz & sk_e & (Lb < locb - 25))
        er = tone_fix(e[..., :3], rgba[..., :3], d, m, zone, skinish, cheeks)  # 肌の明るさのゆるいずれをそろえる（12/10 10:17）
        m = ndimage.binary_fill_holes(ndimage.binary_closing(m, iterations=2))
        m = ndimage.binary_dilation(m, iterations=3)
        # ふちの形をなめらかに・すこし広くぼかす（12/10 しおりの休みの日の look「目の下にでこぼこの明るい帯」：差分のふちが
        #   ちがいの形のままでこぼこで、目の下のうすい明るさ〔涙袋〕をそこで切っていた）。ふちの所は2枚の絵がほぼ同じなので広くぼかしてよい
        m = (ndimage.gaussian_filter(m.astype(np.float32), 3.0) > 0.35) & zone
        a = np.clip(ndimage.gaussian_filter(m.astype(np.float32), 1.6) * 1.5, 0, 1)
        # 肌の所は、ふちをもっと広くぼかす（12/10 こはるの笑う「目の下に うすい色のかたまり」：表情の絵と服の層の色の数 % のちがいが、
        #   差分のふちで段になって見えた。肌どうしはほぼ同じなので、ゆっくりまぜると段が消える）。髪の所は今までどおり
        sk2 = np.clip(ndimage.gaussian_filter((skinish(rgba[..., :3]) & skinish(e[..., :3])).astype(np.float32), 2.0), 0, 1)
        a = np.maximum(a, np.clip(ndimage.gaussian_filter(m.astype(np.float32), 5.0) * 1.3, 0, 1) * sk2)
        # 12/10 8:00 しょーくん「段がズレてたり」：目を閉じた・細めた絵の目の上に、開いた目の二重の線のかけら（短い線・点）が残っていた
        #   → 目の上（眉より下）の、はなれた小さな暗い線は、まわりの肌の色でうめる（髪の毛＝大きい・目のまわりの外とつながる物は残す）
        fix = dashes(er, zone, v, F.get("brow_cut", 24), 150 if mood in ("closed", "laugh") else 40, pale=mood in ("closed", "laugh")) if mood in ("closed", "laugh", "shy") else np.zeros(v.shape, bool)
        if fix.any():
            er = fill_skin(er, fix, zone)
            a = np.maximum(a, np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(fix, iterations=2).astype(np.float32), 1.0) * 1.5, 0, 1))
            print(f"  {mood}：目の上の線のかけら {int(fix.sum())} 点を肌に")
        if mood in ("closed", "laugh"):
            sp = lash_specks(er, zone, v, u)
            if sp.any():
                er = fill_dark(er, sp)
                a = np.maximum(a, np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(sp, iterations=2).astype(np.float32), 1.0) * 1.5, 0, 1))
                print(f"  {mood}：閉じた目の線の中の明るい点 {int(sp.sum())} 点をうめた")
        inside = (rgba[..., 3] > 250) * (e[..., 3] > 250)
        a = a * inside * below  # 人の中だけ・眉より下だけ
        # 色の比：服の層と同じ（zw）。服の絵では目だった所（閉じたまぶたの肌など）だけ、肌の比も足す
        #   （12/10 しょーくん「段がズレてたり」：肌の所にも足していたので、目の下のほほが服の層と色がちがい、だ円の段に見えた）
        sk = np.clip(ndimage.gaussian_filter(skinish(er).astype(np.float32), 4.0), 0, 1) * np.clip(ndimage.gaussian_filter(ez.astype(np.float32), 3.0), 0, 1)
        sk_b = np.clip(ndimage.gaussian_filter(skinish(rgba[..., :3]).astype(np.float32), 4.0), 0, 1)  # 12/10 1→4：細かいと元の目の形の輪が色に出た（こはるの笑う「目の下のだ円」）
        w_e = zw + np.clip(sk[..., None] - zw, 0, None) * (1 - sk_b[..., None])
        rgb = np.clip(er * np.exp(fld * w_e), 0, 255)
        if mood in ("soft", "shy", "laugh"):
            # 頬の赤み：表情の絵の色を貼らず、色の変わり方（大きくぼかした比・赤くなる向きだけ）を服の層の色にかける＝ふちの段が出ない
            base_rgb = np.clip(rgba[..., :3] * np.exp(fld * zw), 0, 255)
            G = lambda x: ndimage.gaussian_filter(x, 5)
            ok = (cheeks & zone & (skinish(rgba[..., :3]) & skinish(er))).astype(np.float32)
            ratio = np.stack([G(ok * er[..., c]) / np.maximum(G(ok * rgba[..., c]), 1e-3) for c in range(3)], -1)
            ratio = np.clip(np.nan_to_num(ratio, nan=1.0), 0.8, 1.02)
            # 頬の赤みは、ほほの形の中ぜんぶに比のままかける（赤みのない所は比が 1 なので変わらない）。12/10 こはるの笑う「目の下にだ円」：
            #   赤みが強い所だけにかけていたので、差分（表情の絵の赤みがそのまま）のふちで赤みの強さが段になり、だ円に見えた
            t_a = np.clip(G((cheeks & zone).astype(np.float32)) * 1.5, 0, 1) * inside
            t_rgb = np.clip(base_rgb * ratio, 0, 255)
            # 12/10 こはるの笑う「目の下にうすいだ円のふち」：表情の絵の色と服の絵の色を、すけ具合の大小できっぱり切りかえていた → なめらかにまぜる
            # 差分の中（a >= t_a）は表情の絵の色、外は服の絵の色×比。服の絵が肌でない所（元の目の線・白目）は表情の絵の色
            #   （12/10 こはるの笑う：服の絵の元の目の下の線が うすく出た）。さかいは少しだけぼかす
            nb = ~ndimage.binary_erosion(skinish(rgba[..., :3]), iterations=1)
            wc = np.clip(ndimage.gaussian_filter(((a >= t_a) | nb).astype(np.float32), 0.8), 0, 1)[..., None]
            rgb = rgb * wc + t_rgb * (1 - wc)
            a = np.maximum(a, t_a)
        pid = f"{O['id']}_EYE_{mood.upper()}"
        save(pid, rgb, a, layers)
        bx, by, bw, bh = layers[pid]["anchor"]
        ER_FIXED[pid] = er[by:by + bh, bx:bx + bw].astype(np.float32).copy()  # コードで直した表情の絵（fill_holes が使う）
        if night is not None:
            save(pid + "_NIGHT", rgb * night, a, layers)
        print(f"  {pid}：{name}（ちがう所 {int((a > 0.5).sum())} 点）")


def _fill(lr, okf, scales=(3, 6, 12, 24, 48), thr=0.04):
    """okf の所の値（lr）を、小さいぼかしから順に、まわりへうめる"""
    f = np.zeros(lr.shape, np.float32)
    left = np.ones(okf.shape, np.float32)
    for sg in scales:
        wsg = ndimage.gaussian_filter(okf, sg)
        fsg = np.stack([ndimage.gaussian_filter(lr[..., c] * okf, sg) for c in range(3)], -1) / np.maximum(wsg, 1e-5)[..., None]
        t = np.clip(wsg / thr, 0, 1) * left
        f += fsg * t[..., None]
        left = left - t
    return f


def fill_holes(E, pr, O, mood, box, ch, is_plain, ref_g, ref_gw, kk=1.0):
    """12/10 しおりの休みの日の look「目の下にでこぼこの うすい色の帯」：服の絵では目だった所（いまは肌）は、色の比を測れず
    （make_layers の比は原画と服の絵の肌どうしで測る）大きくぼかした比になって、まわりより うすい色になった →
    「表情の絵 → できあがり」の色の比を、まわりの肌（服の層も肌の所）で測って、目だった所へうめなおす"""
    x, y, w, h = box
    er = ER_FIXED.get(f"{O['id']}_EYE_{mood}")
    if er is None or er.shape[:2] != (h, w):
        src = SRC / f"{O['expr'][mood.lower()]}.png"
        er = np.asarray(Image.open(src).convert("RGB")).astype(np.float32)[y:y + h, x:x + w]
    ea = E[..., 3] / 255.0
    # kk＝この層の明るさ（昼 1・夜は暗い）。12/10 夜の層は肌が「明るさ 120 より上」にならず、何も測れずに夜だけ色のかたまりが残った
    skin = lambda c, k=1.0: (c.mean(2) > 120 * k) & (c[..., 0] > c[..., 2] + 20 * k)
    g = np.log(np.maximum(E[..., :3], 1) / np.maximum(er, 1))
    rel = (ea > 0.98) & skin(E[..., :3], kk) & skin(er) & skin(pr, kk) & (np.abs(E[..., :3] - pr).max(2) < 30 * kk)
    if not is_plain:
        rel = rel & ~ch
    relf = rel.astype(np.float32)
    if is_plain:
        ref_g[y:y + h, x:x + w] += g * (relf * ch)[..., None]
        ref_gw[y:y + h, x:x + w] += relf * ch
        gl = g
    else:
        rw = ref_gw[y:y + h, x:x + w] * ch
        gl = np.where(rel[..., None], g, ref_g[y:y + h, x:x + w] / np.maximum(rw, 1e-4)[..., None])
        relf = np.maximum(relf, (rw > 0).astype(np.float32))
    if relf.sum() < 80:
        return E
    gf = _fill(gl, relf)
    # 測れなかった肌ぜんぶ（目が動いた所・差分のふちのすけている所）を、まわりで測った比 × 表情の絵（コードで直したあと）でぬりなおす。
    #   12/10：比の差だけをかける形だと、まわりとちがう色のかたまり（元の目の所）がそのまま残った。表情の絵の色に頬の赤みがあるので赤みは消えない
    hole = (ea > 0.3) & skin(er) & ~rel
    hm = np.clip(ndimage.gaussian_filter(hole.astype(np.float32), 1.2) * 1.6, 0, 1)[..., None]
    E[..., :3] = E[..., :3] * (1 - hm) + np.clip(er * np.exp(gf), 0, 255) * hm
    return E


def match_eyes(layers, cfg):
    """12/10 しおりの部屋着の soft「目の下のはしに明るいかたまり」：目のまわりのふち（ez のふち）では、服の層に原画の顔の色が
    まざっていて、差分のふちが段になった → できあがった服の層（昼・夜）と差分をくらべ、変わっていない肌（ちがい 30 より下）で
    色の比を測って大きくぼかし、差分にかけてから書きなおす。
    ・まぶたのまわり（目の上は眉の下まで）では測らない（ここで測ると、服の絵の開いた目の二重のかげの色を閉じたまぶたに写して、
      まぶたが灰色になった）
    ・ほほ：頬の赤みのない気分（closed・look）はほほでも測る。赤みのある気分（soft・shy・laugh）は、ほほでは赤みのない気分で
      測った比を使う（自分のほほで測ると赤みを消してしまう・測らないと目の下のはしに段が残った）"""
    F = cfg["face"]
    S = (1024, 1536)
    cheeks = np.maximum.reduce(face_shapes(F, S, "cheeks")) > 0.05
    lids = np.maximum.reduce([lid_shape(S, c, 8, F.get("brow_cut", 24), 12) for c in (F["eyes"]["left"], F["eyes"]["right"])]) > 0.05
    skin = lambda c: (c.mean(2) > 120) & (c[..., 0] > c[..., 2] + 20)
    plain = ("CLOSED", "LOOK")
    for O in cfg.get("outfits", []):
        if not O.get("expr"):
            continue
        for sfx in ("", "_NIGHT"):
            pk = O["id"] + sfx
            if pk not in layers:
                continue
            P = np.zeros(S + (3,), np.float32)
            px, py, pw, ph = layers[pk]["anchor"]
            P[py:py + ph, px:px + pw] = np.asarray(Image.open(OUT / layers[pk]["file"]).convert("RGB")).astype(np.float32)
            keys = [k for k in layers if k.startswith(O["id"] + "_EYE_") and k.endswith("_NIGHT") == bool(sfx)]
            mood = lambda k: k[len(O["id"] + "_EYE_"):].replace("_NIGHT", "")
            keys.sort(key=lambda k: mood(k) not in plain)  # 赤みのない気分を先に
            ref_n = np.zeros(S + (3,), np.float32)
            ref_w = np.zeros(S, np.float32)
            ref_g = np.zeros(S + (3,), np.float32)  # 赤みのない気分で測った「表情の絵 → できあがり」の色の比（ほほで使う）
            ref_gw = np.zeros(S, np.float32)
            for k in keys:
                x, y, w, h = layers[k]["anchor"]
                E = np.asarray(Image.open(OUT / layers[k]["file"]).convert("RGBA")).astype(np.float32)
                er, ea = E[..., :3], E[..., 3] / 255.0
                pr = P[y:y + h, x:x + w]
                ch, ld = cheeks[y:y + h, x:x + w], lids[y:y + h, x:x + w]
                is_plain = mood(k) in plain
                lp = pr.mean(2)[ea > 0.5]
                kk = float(np.clip(np.percentile(lp, 75) / 200.0, 0.3, 1.1)) if lp.size else 1.0  # 夜は暗い（12/10）
                skin = lambda c: (c.mean(2) > 120 * kk) & (c[..., 0] > c[..., 2] + 20 * kk)
                ok = (ea > 0.98) & skin(er) & skin(pr) & (np.abs(er - pr).max(2) < 30 * kk) & ~ld
                if not is_plain:
                    ok = ok & ~ch
                lr = np.log(np.maximum(pr, 1) / np.maximum(er, 1)) * ok[..., None]
                okf = ok.astype(np.float32)
                if is_plain:
                    ref_n[y:y + h, x:x + w] += lr * ch[..., None]
                    ref_w[y:y + h, x:x + w] += okf * ch
                else:
                    rw = ref_w[y:y + h, x:x + w] * ch
                    rn = ref_n[y:y + h, x:x + w] * ch[..., None]
                    norm = np.maximum(rw, 1e-4)
                    lr = lr + rn / norm[..., None] * (rw > 0)[..., None]
                    okf = np.maximum(okf, (rw > 0).astype(np.float32))
                if okf.sum() >= 80:
                    E[..., :3] = np.clip(er * np.exp(near_fill(lr, okf)), 0, 255)
                E = fill_holes(E, pr, O, mood(k), (x, y, w, h), ch, is_plain, ref_g, ref_gw, kk)
                E = touch_up(E, O.get("expr_fix", {}).get(mood(k).lower(), []), (x, y, w, h), kk)
                Image.fromarray(np.clip(E + 0.5, 0, 255).astype(np.uint8), "RGBA").save(OUT / layers[k]["file"], optimize=True)


def touch_up(E, fixes, box, kk=1.0):
    """12/10 夕：Codex の絵に残った、3倍に拡大してやっと見える小さなよごれを、art.json の outfits の
    expr_fix＝{気分: [{"op", "box": [x0, y0, x1, y1]（画面の点）}]} で場所を決めて直す（昼も夜も）。
    ・base：その四角では表情の層を消して、服の絵をそのまま見せる（目じりの上の灰色のにじみ・消えた毛先）
    ・smooth：その四角の肌だけ、まわりのきれいな肌でならす（閉じた線の上の点々・ほほの細い斜線）。
      まわりの肌から tol（ふつう 15）より離れた点（線・髪・まつげ）はさわらない"""
    if not fixes:
        return E
    x, y, w, h = box
    G = ndimage.gaussian_filter
    for f in fixes:
        x0, y0, x1, y1 = f["box"]
        m = np.zeros((h, w), np.float32)
        m[max(0, y0 - y):max(0, y1 - y), max(0, x0 - x):max(0, x1 - x)] = 1
        m = G(m, f.get("feather", 0.8))
        if f["op"] == "base":
            E[..., 3] *= 1 - m
            continue
        rgb = E[..., :3]
        sk = (rgb.mean(2) > 120 * kk) & (rgb[..., 0] > rgb[..., 2] + 20 * kk) & (E[..., 3] > 250)
        r = f.get("r", 3)

        def norm(mask):
            num = G(rgb * mask[..., None], (r, r, 0))
            return num / np.maximum(G(mask.astype(np.float32), r), 1e-3)[..., None]

        sm = norm(sk)
        clean = sk & (np.abs(rgb - sm).max(2) < 4 * kk) & (m < 0.05)  # 四角の外の、ならす元にするきれいな肌
        clean |= sk & (np.abs(rgb - sm).max(2) < 2 * kk)
        sm = norm(clean)
        t = m * (sk & (np.abs(rgb - sm).max(2) < f.get("tol", 15) * kk))
        E[..., :3] = rgb * (1 - t[..., None]) + sm * t[..., None]
    return E


def near_fill(lr, okf):
    """match_eyes の色の比（okf の所で測った lr）を、近くの肌から順に（小さいぼかしから）うめる。
    12/10：大きくぼかした比にすぐ切りかえると、目が動いて服の絵では肌でなかった所（目の下）に近くの比がとどかず、うすい色の帯が残った"""
    f = np.zeros(lr.shape, np.float32)
    left = np.ones(okf.shape, np.float32)
    for sg in (4, 8, 16, 32):
        wsg = ndimage.gaussian_filter(okf, sg)
        fsg = np.stack([ndimage.gaussian_filter(lr[..., c], sg) for c in range(3)], -1) / np.maximum(wsg, 1e-5)[..., None]
        t = np.clip(wsg / 0.04, 0, 1) * left
        f += fsg * t[..., None]
        left = left - t
    return np.clip(f, -0.12, 0.12)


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
