"""場面の層を作る（Codex の絵 → 透明つきの層・夜の版・表情の差分）。

使い方:  python3 tools/art/make_layers.py [chars/ch01/art.json]
入力:    art/source/ の PNG（Codex の絵のまま）と、場面の設定 art.json（何をどう作るか・座標）
出力:    art/layers/<ID>.png と art/layers/layers.json（KV 1536×1024 での位置・ガラスの外わく）
         art/web/<ID>.webp（ゲームで読む形・試し）
考え方・新しい表情やキャラの足し方・点検は docs/art-pipeline.md

- 人の下のふちはすけさせない・机の手前は KV の机のふち（の暗い線）から始め、人の幅のいちばん上の帯は KV のふちの色（部屋の絵の椅子の柄がすき間に見えないように）
- 人と小物は、Codex の絵の形だけを使い、色は承認済みの完成画面（KV）からとる（Codex の編集で色が濃く・赤くなる）
- 部屋は消していない所で KV の色に合わせる・窓の外はガラスの所の色を KV に合わせる・机の手前は人の下のふちから下
- 夜：部屋・窓・机は夜の絵。人は明るいふちをおさえて夜の色をのせる。小物と表情の差分も夜の色をのせた _NIGHT
- 表情の差分は目と口の形のまわりだけ（頬の赤みは目の下の形を足す）。表情の絵の目・口を KV の目じり・目がしら・口の角に合わせてうつす
- 服（outfits）は首から下の服の所だけ Codex の絵。顔・髪・手・本は人の層のまま
"""
import json
import os, sys
from pathlib import Path

import numpy as np
from scipy import ndimage

from lib import (OUT, ROOT, SRC, despill, edge_from_inside, export_web, feature_patch, fit_color, glass_box, hair_near, hair_holes, kv_off_room, KV_OFF_ROOM_MAX, bar_map, apply_bar_map, mirror_bottom, extract_strands, crisp,
                 lid_shape, load, match_stats, matte, fit_ab, night_factor, night_person, prop_shadow, save, similarity, soften)
from own_eyes import face_shapes, match_eyes, own_eyes, pack_sheets


def rebuild_chair(kv, cm, full, rgb, RB):
    """椅子の背の柱（post）と たて木（slat）を、原画で人にかくれていた所までまっすぐ作りなおす（12/11 総点検）。
    clear：[x0, x1, y0, y1] の四角の原画（アーチの中のかべ・袖の形の切れはし）を外す（部屋の絵が見える）
    post：rows の行で、原画の柱（暗い木）の右のふちを直線で合わせ、左のふち＝右−width。かくれた所の色は ref の行の同じ「右からの近さ」の色
    slat：rows の行で、左右のふちを top・bottom の2点で結ぶ。色は原画で見えている ref の行の、左から右への色の並びの平均（柄なしのきれいな棒）
    ふちは点の中の割合（なめらか・段にならない）"""
    keep = full.astype(np.float32)
    for x0, x1, y0, y1 in RB.get("clear", []):
        keep[y0:y1, x0:x1] = 0
    Lk = ndimage.uniform_filter(kv[..., 0] * .3 + kv[..., 1] * .59 + kv[..., 2] * .11, 3)

    def bar(y, xl, xr, color):
        for x in range(int(np.floor(xl)), int(np.ceil(xr)) + 1):
            c = min(x + 0.5 - xl, xr - (x - 0.5), 1.0)
            if c <= 0: continue
            if c > keep[y, x]:
                rgb[y, x] = color(x)
                keep[y, x] = c
    P = RB.get("post")
    if P:
        y0, y1 = P["rows"]
        xs = []
        for y in range(*P["fit"]):  # 原画の柱（暗い木）の右のふち
            row = np.nonzero(Lk[y, P["box_x"][0]:P["box_x"][1]] < P.get("dark", 140))[0]
            if len(row): xs.append((y, P["box_x"][0] + row.max() + 1))
        a, b = np.polyfit([q[0] for q in xs], [q[1] for q in xs], 1)
        r = lambda y: a * y + b
        w0, w1 = P["width"]
        r0, r1 = P["ref"]
        for y in range(y0, y1):
            ry = r(y); wy = w0 + (w1 - w0) * (y - y0) / max(1, y1 - y0 - 1)
            yr = r0 + (y - y0) % (r1 - r0)
            keep[y, int(np.ceil(ry - wy)) + 1:int(np.floor(ry))] = 0  # 中は作りなおす（原画が見えている所も、同じ ref の色の並びに）
            bar(y, ry - wy, ry, lambda x: kv[yr, int(round(r(yr) - (ry - x)))] if not cm[y, x] else kv[y, x])
    S = RB.get("slat")
    if S:
        n = 16
        prof = []
        for yr in range(*S["ref"]):
            sx0, sx1 = S["search"]
            row = np.nonzero(Lk[yr, sx0:sx1] < S.get("dark", 140))[0]
            if len(row) < 4: continue
            a_, b_ = sx0 + row.min(), sx0 + row.max()
            prof.append([kv[yr, int(round(a_ + (b_ - a_) * (i + 0.5) / n))] for i in range(n)])
        prof = np.mean(np.array(prof, np.float32), 0)
        y0, y1 = S["rows"]
        (tl, tr), (bl, br) = S["top"], S["bottom"]
        for y in range(y0, y1):
            t = (y - y0) / max(1, y1 - y0 - 1)
            xl, xr = tl + (bl - tl) * t, tr + (br - tr) * t
            bar(y, xl, xr, lambda x: prof[min(n - 1, max(0, int((x - xl) / max(1, xr - xl) * n)))])
    return keep, rgb


def pick(v, i):
    """左目・右目でちがう値は [左, 右]、同じなら1つの数"""
    return v[i] if isinstance(v, list) else v


def main(cfg_path):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    kv = load(cfg["kv"])
    layers = {}
    has = lambda name: (SRC / f"{name}.png").exists()  # まだ届いていない絵はとばす
    # 部屋の絵の窓の横木を原画の高さと太さに（12/7 しょーくん「しおりの窓わく」・room の bars・lib.bar_map）。昼・夜・くもりの部屋に同じだけ
    RBars = cfg["room"].get("bars")
    if RBars:
        bmap = bar_map(load(cfg["room"]["src"]), kv, matte(load(cfg["person"]["src"])), RBars["box"], RBars.get("fade", 80))
        load_room = lambda name: apply_bar_map(load(name), bmap, RBars["box"])
    else:
        load_room = load

    spans = {}  # 夜の色の幅（人＝人の形の四角。ふちどりで層が広がっても、夜の色の幅は人の形のまま）

    def tint(name):
        t = cfg["tints"][name]
        span = (spans.get(t["span"]) or layers[cfg[t["span"]]["id"]]["anchor"]) if t.get("span") else None
        return night_factor(kv.shape[1], t, span)

    # 小物：形は Codex、色は KV。動かすので、ふちの色は内側から広げて机の色を残さない。影は KV と部屋の明るさの比から
    room_l = load_room(cfg["room"]["src"]).mean(2)
    prop_alpha = np.zeros(kv.shape[:2], np.float32)
    props = []
    for p in cfg.get("props", []):
        raw = matte(load(p["src"]))
        if "box" in p:  # 1枚の絵に小物が2つ（12/3 こはる：タブレットとマグ）・机のふちより下だけ（タブレット。上は人の層）
            bx0, by0, bx1, by1 = p["box"]
            keep = np.zeros(raw.shape, bool)
            keep[by0:by1, bx0:bx1] = True
            raw = np.where(keep, raw, 0)
        a = soften(raw, grow=0, blur=0.8)
        # edge_depth（12/7 しょーくん「あおいのパソコンの右」）：KV のふちの線（明るい光の線と暗いうしろの色）が Codex の形と1〜3点ずれていて、
        # ふちの色が行ごとに明るい・暗いと入れかわり、のこぎりの歯のように見えた → その小物は、もっと内側（edge_depth 点）の色でふちをぬる
        rgb = edge_from_inside(kv, raw, depth=p.get("edge_depth", 2))
        a_save = a
        if p.get("extend_top"):
            # 12/7 総点検「こはるのタブレットの背中に横の明るさの段（夜に強い）」：机のふちより上は人の層（呼吸でゆれる・人の夜の色）、下は小物の層だったので
            # 机のふちの所で色と位置がずれた → 小物の層を [行, ぼかし点] の行から下まで出し、上のふちは少しずつ濃くする（人の層の同じタブレットに重ねる）
            ey, ef = p["extend_top"]
            k3 = np.zeros(raw.shape, bool)
            k3[ey:by1, bx0:bx1] = True
            raw3 = np.where(k3, matte(load(p["src"])), 0)
            yy3 = np.arange(raw.shape[0], dtype=np.float32)[:, None]
            a_save = np.maximum(a, soften(raw3, grow=0, blur=0.8) * np.clip((yy3 - ey) / ef, 0, 1))
            rgb = edge_from_inside(kv, raw3, depth=p.get("edge_depth", 2))
        save(p["id"], rgb, a_save, layers)
        if "shadow" in p:
            dark, shadow = prop_shadow(kv, room_l, raw, layers[p["id"]]["anchor"], p["shadow"]["color"], **({"box": tuple(p["shadow"]["box"])} if "box" in p["shadow"] else {}))  # box＝(上, 下, 左, 右)（12/7 こはるのマグの下の机のしみ）
            save(p["shadow"]["id"], dark, shadow, layers)
        prop_alpha = np.maximum(prop_alpha, a)
        props.append((p, rgb, a_save))
        if "away" in p:  # 人がいないときだけ出す所（12/5 こはるのタブレット：上の半分は手が前にある＝人の層 → 席をはずすと消えていた）
            A = p["away"]
            src = load(p["src"])
            full = matte(src)
            ax0, ay0, ax1, ay1 = A["box"]
            k2 = np.zeros(full.shape, bool)
            k2[ay0:ay1, ax0:ax1] = True
            raw2 = np.where(k2, full, 0)
            pm0 = matte(load(cfg["person"]["src"])) > 0.5  # 人の絵が前にある所（手）
            over = ndimage.binary_dilation(pm0 & (raw2 > 0.02), iterations=2)
            # 見えている所は KV の色。手の下は小物の絵（Codex）を KV の色に合わせて
            seen = (raw2 > 0.99) & ~ndimage.binary_dilation(over, iterations=6)
            fitted = fit_color(despill(src), kv, seen)
            rgb2 = edge_from_inside(np.where(over[..., None], fitted, kv), raw2)
            a2 = soften(raw2, grow=0, blur=0.8)
            save(A["id"], rgb2, a2, layers)
            if p.get("night"):
                props.append(({"night": {"id": A["night"], "tint": "person"}}, rgb2, a2))  # 人の層の一部だった所なので、夜も人の色（12/5 総デバッグ）

    # 人：形は Codex、色は KV。KV で小物にかくれていた所（マグのうしろの袖）は、Codex の絵を KV の色に合わせて使う
    # ふちは内側の色を広げる（KV のうしろの椅子や緑が細い線で残らないように）
    R = cfg["person"]
    person = load(R["src"])
    pm = matte(person)
    if R.get("extend_to"):  # 12/3 こはる：Codex が体を机のふちより上で切った → 下の数行の形を机のふちまでのばす（色は KV）
        rows = np.nonzero(pm.max(1) > 0.5)[0]
        b, to = int(rows.max()), int(R["extend_to"])
        pm[b - 2:to] = pm[b - 3][None, :]
        person = person.copy()
        person[b - 2:to] = kv[b - 2:to]
    if (R.get("halo") or {}).get("strand_day"):  # 12/7 再発防止：strand_day は KV が部屋の絵から作ったもの（compose_kv）のキャラだけ
        off = kv_off_room(kv, load(cfg["room"]["src"]), pm > 0.5, cfg.get("motion", {}).get("hair_below", 450))
        if off > KV_OFF_ROOM_MAX:
            sys.exit(f"止めた：{cfg_path} の halo の strand_day は使えない（KV のうしろが部屋の絵と {off:.0%} ちがう・{KV_OFF_ROOM_MAX:.0%} まで）。"
                     "描いた原画の KV は、ちがいが毛になってしみが出る → strand_day をはずして cut の四角で（docs/art-pipeline.md 12/7）")
    pa0 = pa = soften(pm, grow=0, blur=0.8)
    # 毛先のすき間（12/7 しょーくん「しおりとこはるの髪の左下が切れてる」・lib.hair_holes）：halo の holes（点）より小さい穴は、原画（KV）のまま人の中と同じに
    Hh = None
    if (R.get("halo") or {}).get("holes"):
        Mo = cfg.get("motion", {})
        hh_ = hair_holes(pm > 0.5, R["halo"]["holes"], Mo.get("hair_below", 450) + Mo.get("hair_tail", 0))
        Hh = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(hh_, iterations=1).astype(np.float32), 0.7) * 1.5, 0, 1)
    ys_, xs_ = np.nonzero(pa > 0.01)
    spans["person"] = [int(xs_.min()), int(ys_.min()), int(xs_.max() + 1 - xs_.min()), int(ys_.max() + 1 - ys_.min())]
    hidden = ndimage.binary_dilation(prop_alpha > 0.01, iterations=6)

    # 部屋：窓ガラスを透明に。消していない所で KV の色に合わせる
    room = load_room(cfg["room"]["src"])
    ra = soften(matte(room), grow=0, blur=0.6)
    keep = (ra > 0.99) & ~ndimage.binary_dilation(pa0 > 0.01, iterations=12) & ~ndimage.binary_dilation(prop_alpha > 0.01, iterations=40)
    room_c = fit_color(despill(room), kv, keep, robust=True)
    save(cfg["room"]["id"], room_c, ra, layers, crop=False)

    # 窓の外：ガラスの所（人のうしろ以外）の色を KV に合わせる
    glass = (ra < 0.01) & (pa0 < 0.01)
    win_src = load(cfg["window"]["src"])
    win_c = match_stats(win_src, kv, glass, glass)
    # 窓の外はガラスの所だけ見えるので、ガラスの外わくで切って保存する（12/3 最適化：ファイルが 1/4 くらい）。外わくは最後に決まるので、保存はあと
    win_saves = [(cfg["window"]["id"], win_c)]
    # 季節・天気の窓の外（12/3・src/world.js）：春の昼と同じ式（a×色＋b）で色を合わせる（季節の色のちがいは残す）
    WD = cfg.get("world", {})
    win_ab = [(kv[..., c][glass].std() / (win_src[..., c][glass].std() + 1e-6), 0.0) for c in range(3)]
    win_ab = [(a, kv[..., c][glass].mean() - a * win_src[..., c][glass].mean()) for c, (a, _) in enumerate(win_ab)]
    for v in WD.get("window_day", []):
        if has(v["src"]):
            s = load(v["src"])
            win_saves.append((v["id"], np.clip(np.stack([a * s[..., c] + b for c, (a, b) in enumerate(win_ab)], 2) + 0.5, 0, 255).astype(np.uint8)))
    for v in WD.get("window_night", []):  # 夜は春の夜と同じ（そのまま）
        if has(v["src"]):
            win_saves.append((v["id"], np.clip(load(v["src"]) + 0.5, 0, 255).astype(np.uint8)))
    # 部屋のくもり（陽だまりなし）：昼の部屋と同じ式で色を合わせる
    room_ab = [fit_ab(despill(room)[..., c][keep], kv[..., c][keep], robust=True) for c in range(3)]
    room_vars = []
    for v in WD.get("room", []):
        if has(v["src"]):
            s = load_room(v["src"])
            va = soften(matte(s), grow=0, blur=0.6)
            vc = np.clip(np.stack([a * despill(s)[..., c] + b for c, (a, b) in enumerate(room_ab)], 2), 0, 255)
            save(v["id"], vc, va, layers, crop=False)
            room_vars.append((v, vc, va))

    person_fit = fit_color(despill(person), kv, (pm > 0.99) & ~ndimage.binary_dilation(hidden, iterations=10))
    w = np.clip(ndimage.gaussian_filter(hidden.astype(np.float32), 3), 0, 1)[..., None]
    person_src = kv * (1 - w) + person_fit * w
    person_rgb = edge_from_inside(person_src, pm)
    person_rgb = mirror_bottom(person_rgb, pa0, person_src, rows=5)  # 体の下のふちに縦の筋を出さない（層のいちばん下まで）
    hard = cfg["desk"].get("harden", 4)

    # 夜の部屋（人のまわりのふちどりの夜の版に使う）
    rn_cfg = cfg["room"].get("night")
    rn_c = rna = None
    if rn_cfg and has(rn_cfg["src"]):
        rn = load_room(rn_cfg["src"])
        rna = soften(matte(rn), grow=0, blur=0.6)
        rn_c = despill(rn)

    # 椅子の背もたれ（12/7 しょーくん「肩の右の椅子の背もたれ」）：原画は人の肩の右に椅子の背もたれが見えるが、部屋の絵の椅子は人のうしろ（場所がちがう）
    # → 原画の椅子を「人がいるときだけ出す層」（scene の with_person）に。物は足さない（いないときは部屋の絵の椅子のまま）。
    #   形：box の中で、部屋の絵がガラスの所は原画の木の色・ほかは原画と部屋の絵のちがいが大きい所（人と小物の外）をつないでうめる。人の下へ under 点のばす（呼吸ですき間が出ない）
    #   色：昼は原画。夜・くもりは、まわりの部屋の絵（ガラスでない所）の「夜÷昼」「くもり÷昼」をかける（ランプのあたり方もそのまま）
    #   人のふちどりのうしろにも椅子を入れる（ないと肩のまわりの帯に窓が出る・季節や夜の入れかえで椅子が窓になる）
    ca = np.zeros(pm.shape, np.float32)
    ch_rgb = ch_night = None
    CH = cfg.get("chair")
    if CH:
        cx0, cy0, cx1, cy1 = CH["box"]
        kb = np.zeros(pm.shape, bool); kb[cy0:cy1, cx0:cx1] = True
        roomr = room  # 窓の横木をそろえた部屋の絵（緑のガラスつき）
        lk = kv[..., 0] * .3 + kv[..., 1] * .59 + kv[..., 2] * .11
        woodk = (kv[..., 0] - kv[..., 2] > 22) & (lk < 175)
        cand = np.where(ra < 0.5, woodk, np.abs(kv - roomr).max(2) > CH.get("diff", 18)) & (pm < 0.3) & kb
        cand &= ~ndimage.binary_dilation(prop_alpha > 0.01, iterations=3)
        cand = ndimage.binary_closing(ndimage.binary_opening(cand, iterations=1), iterations=6) & kb
        cand = ndimage.binary_fill_holes(cand | ((pm > 0.3) & kb)) & ~(pm > 0.3)
        cand = ndimage.binary_opening(cand, iterations=3)  # 窓わくの細いずれ（すじ）は入れない
        lab_c, n_c = ndimage.label(cand)
        if n_c:
            szc = ndimage.sum(cand, lab_c, index=np.arange(1, n_c + 1))
            cm = np.isin(lab_c, 1 + np.nonzero(szc > 300)[0])
            cm = (ndimage.gaussian_filter(cm.astype(np.float32), 2.0) > 0.45) & kb & ~(pm > 0.3)  # ふちをなめらかに（12/7 総点検「こはるの椅子の右のふちがざらざら」）
            full = cm | (ndimage.binary_dilation(cm, iterations=CH.get("under", 8)) & (pm > 0.3) & kb)
            _, ci = ndimage.distance_transform_edt(~ndimage.binary_erosion(cm, iterations=1), return_indices=True)
            ch_rgb = np.where(ndimage.binary_erosion(cm, iterations=1)[..., None], kv, kv[ci[0], ci[1]])  # ふちと人の下は内側の色
            if CH.get("rebuild"):  # 12/11 ほかの服（袖が細い）で、原画の袖の形に切れた椅子の柱・横木が見えた → まっすぐな柱と横木に作りなおす
                full, ch_rgb = rebuild_chair(kv, cm, full, ch_rgb, CH["rebuild"])
            ca = np.clip(ndimage.gaussian_filter(full.astype(np.float32), 0.7), 0, 1)
            save(CH["id"], ch_rgb, ca, layers)
            kbig = ndimage.binary_dilation(kb, iterations=30)
            wv = ((ra > 0.5) & kbig & ~(pm > 0.3)).astype(np.float32)
            gw = ndimage.gaussian_filter(wv, 6)

            def ratio_to(other):  # まわりの部屋（ガラスでない所）の other ÷ 昼の部屋（ゲームが出す色どうし）。ガラスの中ほどは中央値へなめらかに（切りかえると椅子に縦のすじが出た）
                mo, md, kq = np.median(other[wv > 0.5], 0), np.median(room_c[wv > 0.5], 0), 0.03
                o = (np.stack([ndimage.gaussian_filter(other[..., c] * wv, 6) for c in range(3)], 2) + kq * mo) / (gw + kq)[..., None]
                d_ = (np.stack([ndimage.gaussian_filter(room_c[..., c] * wv, 6) for c in range(3)], 2) + kq * md) / (gw + kq)[..., None]
                return (o + 1) / (d_ + 1)
            if CH.get("night") and rn_c is not None:
                ch_night = np.clip(ch_rgb * ratio_to(rn_c), 0, 255)
                save(CH["night"], ch_night, ca, layers)
            for v, vc, va in room_vars:
                if CH.get("cloudy") and v["id"].endswith("CLOUDY"):
                    save(CH["cloudy"], np.clip(ch_rgb * ratio_to(vc), 0, 255), ca, layers)

    # ふちどり（12/2 しょーくん「原画のままフィルター」「ざっくり髪の毛・セーターの境界線にフィルターをかけて切り抜いて合わせる」）：
    # 人のまわりを原画（KV）ごとざっくり切り抜く（毛先・交わった毛・セーターのふちは原画のまま＝ジャギジャギにならない）。
    # 切り抜いたうしろは、昼は「部屋の絵（壁・窓の外）＋原画との細かいちがい（毛先）」・夜は夜の部屋と夜の窓の外。
    # 時間の色は bake.js がうしろと同じフィルターをかける（窓の前は窓の外と同じ光の色と空の色＝光のふちの層のすけ具合で印をつける）。マグのまわりは人の形のまま
    HL = R.get("halo")
    cut_mask = None  # halo の cut の所（足す窓の光ものせない）
    no_halo = np.zeros(pm.shape, np.float32)  # mismatch・cut でふちどらない所（毛だけの層にもしない）
    inside = pm > 0.5
    d_out = ndimage.distance_transform_edt(~inside)
    wn_cfg = cfg["window"].get("night")
    wn = load(wn_cfg["src"]) if wn_cfg and has(wn_cfg["src"]) else None
    if HL:
        back = np.ones(pm.shape, np.float32)
        if not HL.get("glass", True):  # 窓の前はふちどらない
            back = ndimage.binary_erosion(ra > 0.99, iterations=6).astype(np.float32)
            back = np.clip(ndimage.gaussian_filter(back, 3) * 1.6 - 0.3, 0, 1)
        back *= 1 - np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(hidden, iterations=8).astype(np.float32), 3) * 1.5, 0, 1)
        tight_bot = int(np.where(pa.max(1) > 0.001)[0].max())
        back[tight_bot - 2:] = 0  # 机のふちより下へ出さない（机の層は人の下のふちから）
        zone = np.clip((HL["out"] + HL["feather"] - d_out) / HL["feather"], 0, 1) * back  # ざっくり切り抜く所（すけ具合）
        kvw = (d_out <= HL["out"] + HL["feather"] + 1) * back  # 原画の色を使う所（ふちどりの中はぜんぶ）
        if ch_rgb is not None:  # 椅子の上はふちどらない（うしろの椅子の層を見せる。ふちどりに椅子を入れると、くもり・夕方・夜で人の層と椅子の層の色の焼き方がちがい、帯のふちで段になった）
            zone = zone * (1 - ca * (1 - pa)); kvw = kvw * (1 - ca * (1 - pa))
        bg = room_c * ra[..., None] + win_c * (1 - ra[..., None])  # 昼のうしろ（部屋の絵と窓の外）
        if ch_rgb is not None:  # 椅子（いるときだけの層）もうしろ
            bg = bg * (1 - ca[..., None]) + ch_rgb * ca[..., None]
        strands, _ =extract_strands(kv, pm, bg, {"out": HL["out"], "in": 3, "below": HL.get("strand_below", 460), "max_floor": 40, "min_px": 8})
        strands *= kvw  # 原画の毛先（光のふちのおさえに使う。色は原画のまま）
        # うしろの絵と原画は、日だまりの形・窓の外のぼけ方などが少しちがう（原画のまま使うと人のまわりに切り抜きの形が見えた）。
        # → うしろの絵に、原画との「細かいちがい」（毛先・交わった毛）だけをのせる。大きなちがい（光の形・ぼけ）はうしろの絵のまま
        D = kv - bg
        m = ((pm < 0.02) & (back > 0.5)).astype(np.float32)
        sg = HL.get("detail", 3.0)
        LP = np.stack([ndimage.gaussian_filter(D[..., c] * m, sg) for c in range(3)], 2) / np.maximum(ndimage.gaussian_filter(m, sg), 1e-3)[..., None]
        if HL.get("mismatch"):  # 12/3 こはる：部屋の絵の椅子が原画と別の形 → 肩のよこで原画の椅子のふちが部屋の植木にかさなってにじんだ。
            # 原画と部屋の絵が大きくちがう所（ぼかしたちがいが大きい所）はふちどらない（人の形で切って、うしろは部屋の絵）
            t0, t1 = HL["mismatch"]
            mis = np.abs(LP).mean(2)
            w_mis = np.clip(ndimage.gaussian_filter(np.clip((mis - t0) / (t1 - t0), 0, 1), 4) * 1.5, 0, 1)
            zone *= 1 - w_mis
            kvw *= 1 - w_mis
            strands *= 1 - w_mis
            no_halo = np.maximum(no_halo, w_mis)
        if HL.get("cut"):  # 12/7 総点検「しおりの髪の右のふちに窓の横木がにじむ」：原画の窓わくの線が部屋の絵と数点ずれていて、ふちどりに二重の横木が出た
            # → [x0, y0, x1, y1] の四角の中はふちどらない（人の形で切って、うしろは部屋の絵）
            cm = np.zeros(pm.shape, np.float32)
            for bx0_, by0_, bx1_, by1_ in HL["cut"]:
                cm[by0_:by1_, bx0_:bx1_] = 1
            cm = np.clip(ndimage.gaussian_filter(cm, 3) * 1.5, 0, 1)
            cut_mask = cm
            no_halo = np.maximum(no_halo, cm)
            zone *= 1 - cm
            kvw *= 1 - cm
            strands *= 1 - cm
        LPd = LP
        if Hh is not None:  # 毛先のすき間は原画のまま：大きなちがいを取りのぞかない（すき間いっぱいの毛が「大きなちがい」として部屋の明るさにされ、うすくなった）
            if cut_mask is not None:  # cut の四角（原画の窓わくがずれている所）はいままでどおり
                Hh = Hh * (1 - cut_mask)
            zone = np.maximum(zone, Hh)
            kvw = np.maximum(kvw, Hh)
            no_halo = no_halo * (1 - Hh)
            LPd = LP * (1 - Hh[..., None])
        kv_back = np.clip(bg + D - LPd, 0, 255)
        halo_rim = np.clip(D - LPd, 0, 255) * (1 - pa[..., None])  # うしろの上の明るい毛先（窓の光）＝光のふちの層へ
        if Hh is not None:
            halo_rim = halo_rim * (1 - Hh[..., None])
        kv_use = kv * pa[..., None] + kv_back * (1 - pa[..., None])
        glassy = (1 - np.maximum(ra, ca)) * (1 - pa)  # 窓の前のふちどり（bake.js が窓の外と同じ色のフィルターをかける）
    else:
        zone = kvw = strands = glassy = np.zeros(pm.shape, np.float32)
        kv_use = kv
        halo_rim = 0
    bg_night = None
    if rn_c is not None:
        bg_night = rn_c * rna[..., None] + (wn if wn is not None else rn_c) * (1 - rna[..., None])
        if ch_night is not None:  # 夜の椅子もうしろ
            bg_night = bg_night * (1 - ca[..., None]) + ch_night * ca[..., None]
    # 夜のふち（12/2 16:14「夜だけ左の肩の毛がボケる」「脳天から窓にかけてオーラ」）：
    # 昼のふちは原画（KV）のピクセル、夜は Codex の切り抜き（毛のループの形が少しちがう）＋原画の毛先のなごり → 二重になってボケていた。
    # → 夜も原画から作る：人のいない部屋の絵（bg）があるので、原画と部屋の絵のちがいの大きさで毛のすけ具合（a_kv）を出し、
    #    部屋の色を取りのぞいた毛の色を、内側の髪の昼→夜の割合で夜の色にして、夜の部屋にのせる（窓の前と人の奥は、いままでどおり）
    NH_ = (HL or {}).get("night", {})
    kvn_ok = bool(HL and rn_c is not None and R.get("night"))
    if kvn_ok:
        NH = NH_
        _, near_idx = ndimage.distance_transform_edt(~ndimage.binary_erosion(pm > 0.9, iterations=NH.get("depth", 12)), return_indices=True)  # ふちの光より内側の髪の色
        cdist = np.sqrt(((D - LP) ** 2).sum(2))
        far = ((d_out > HL["out"] + 4) & (d_out < HL["out"] + 30)).astype(np.float32)
        fs = NH.get("floor_sigma", 6)
        floor_c = ndimage.gaussian_filter(cdist * far, fs) / np.maximum(ndimage.gaussian_filter(far, fs), 1e-3)  # 部屋の絵と原画のふだんのずれ（壁の日なたのふちなど）
        cd = ndimage.gaussian_filter(cdist, NH["alpha_smooth"]) if NH.get("alpha_smooth") else cdist  # ほんの少しだけならす（毛のふちが点々にならない）
        num_w = cd - floor_c * NH.get("floor", 2.0)  # 毛らしさ（原画と部屋の絵のちがい − ふだんのずれ）
        d_in = ndimage.distance_transform_edt(inside)
        u_in = np.clip((d_in - NH.get("inner", [5, 4])[0]) / NH.get("inner", [5, 4])[1], 0, 1)  # 人の奥（Codex の絵のまま）
        # 窓の前（12/2 16:43「夜の窓際の切り抜きがおかしい」）：窓の外の絵は原画とずれが大きいので、うしろは「原画の窓の外をぼかした色」（毛のない所だけでぼかす）で見る
        rs = ndimage.gaussian_filter(np.clip((np.maximum(ra, ca) - 0.5) * 2, 0, 1), 1.5)  # 壁 1・窓の前 0（椅子は壁と同じ）
        m_np = (pm < 0.02).astype(np.float32)
        gs = NH.get("glass_sigma", 3.0)
        LPk = np.stack([ndimage.gaussian_filter(kv[..., c] * m_np, gs) for c in range(3)], 2) / np.maximum(ndimage.gaussian_filter(m_np, gs), 1e-3)[..., None]
        cdg = np.sqrt(((kv - LPk) ** 2).sum(2))
        floor_g = ndimage.gaussian_filter(cdg * far, fs) / np.maximum(ndimage.gaussian_filter(far, fs), 1e-3)
        cdg = ndimage.gaussian_filter(cdg, NH["alpha_smooth"]) if NH.get("alpha_smooth") else cdg
        num_kv = num_w * rs + (cdg - floor_g * NH.get("floor", 2.0)) * (1 - rs)
        # 人の形の外へ出た毛は、はなれるほどうすく（12/2 16:52「夜は違和感」：昼は窓の光で光る細い毛が、夜はこげ茶のひっかき線に見えた）
        fade_out = np.where(d_in > 0, 1.0, 1 - NH.get("fade", 0.0) * np.clip(d_out / NH.get("fade_px", 8), 0, 1))
        B_dec = bg * rs[..., None] + LPk * (1 - rs[..., None])  # 取りのぞく部屋の色（壁は部屋の絵・窓の前は原画の窓の外をぼかした色）
        h0, h1 = NH.get("hair_rows", [415, 435])
        w_kv = (1 - u_in) * np.clip((h1 - np.arange(pm.shape[0], dtype=np.float32)) / (h1 - h0), 0, 1)[:, None]  # 髪だけ（セーターのふちはいままで）

    RL = R.get("rim_light")
    NR = R.get("night")
    LA = R.get("light_add")

    def window_light(a):
        """窓の光をあとから足す（12/2 描きなおし：人の絵は光の向きなしで描いてもらい、光は Claude が足す）。
        人の形のふちの細い光（窓のほうを向いたふちほど強い）＋窓のほうのやわらかい光。足したぶんは光のふちの層にも入れる＝時間の表の rim で強さと色が変わる（夜は 0）"""
        if not LA:
            return 0.0
        a = np.clip(a, 0, 1).astype(np.float32)
        din = ndimage.distance_transform_edt(a > 0.5)
        sm = ndimage.gaussian_filter(a, LA.get("normal_blur", 4.0))
        gy, gx = np.gradient(sm)
        n = np.sqrt(gx ** 2 + gy ** 2) + 1e-6
        L = np.array(LA.get("dir", [0.85, -0.5]), np.float32); L /= np.linalg.norm(L)
        facing = np.clip((-gx / n) * L[0] + (-gy / n) * L[1], 0, 1)  # 外向きの向きと光の向き
        facing = ndimage.gaussian_filter(facing, 2.0)
        base = LA.get("base", 0.25)
        w = base + (1 - base) * facing
        r0, r1 = LA.get("rows", [470, 560])
        w *= np.clip((r1 - np.arange(a.shape[0], dtype=np.float32)) / (r1 - r0), 0, 1)[:, None]  # 本・手・机のふちは光らせない
        amt = np.exp(-din / LA.get("width", 2.5)) * LA.get("amount", 70)
        sw, sa = LA.get("soft", [14, 18])
        amt = amt + np.exp(-din / sw) * sa * facing
        col = np.array(LA.get("color", [255, 238, 210]), np.float32) / 255
        return (amt * w * a)[..., None] * col

    def finish(id_, rgb, a_tight, rows=None, gone=None, nolight=None, keep=None, plain=False):
        """人の層（いつもの服・ほかの服）を仕上げる：昼・夜・光のふちを同じ四角で保存。rows＝ふちどりはこの行より上だけ（服で形が変わる所はふちどらない）。
        keep＝rows より下でも、ふちどり（原画の毛先・毛先のすき間）をする所（ほかの服の毛先のまわり・0〜1）"""
        z, kw, st = zone.copy(), kvw.copy(), strands.copy()
        if rows is not None:
            fade = np.clip((rows - np.arange(z.shape[0], dtype=np.float32)) / 12, 0, 1)[:, None]
            if keep is not None:
                fade = np.maximum(fade, keep)
            z *= fade; kw *= fade; st *= fade
        if gone is not None:  # 服でなくなった所のふちどり（12/7 こはるのフード）は、ふちどらない
            z *= 1 - gone; kw *= 1 - gone; st *= 1 - gone
        hh = 0.0
        if Hh is not None:  # 毛先のすき間：すけさせない・原画の色（服で形が変わる行より下・服でなくなった所は入れない）
            hh = Hh * (fade if rows is not None else 1.0)
            if gone is not None:
                hh = hh * (1 - gone)
            z = np.maximum(z, hh); kw = np.maximum(kw, hh)
        a_day = np.maximum(a_tight, z)
        bot_ = int(np.where(a_day.max(1) > 0.001)[0].max())
        for y in range(bot_ - hard + 1, bot_ + 1):  # 人の下のふちはすけさせない
            a_day[y] = np.maximum(a_day[y], a_day[bot_ - hard])
        day = rgb * (1 - kw[..., None]) + kv_use * kw[..., None]
        a_out, wd, day_s = a_day, None, day  # 保存する昼のすけ具合と色（下の strand_day で毛だけにする。夜は day＝いままでの色から作る）
        if HL and kvn_ok and HL.get("strand_day"):
            # 12/7 しょーくん「こはるの髪のまわりのボードや絵もキャラに連動してずれる。人物と背景は別のレイヤーなのになんで？」：
            # ふちどりの帯は原画（部屋ごと）を切り抜いていたので、頭が動くと帯の中の部屋（掲示板のわく・絵）もいっしょに動いた
            # → 髪の行（night の hair_rows より上）の帯は「毛だけ」にする：原画と部屋の絵のちがいで毛のすけ具合を出し、部屋の色を取りのぞいた毛の色にする
            #    （夜の毛のふちと同じやり方）。うしろは本物の部屋と窓の外の層が見える＝頭が動いても部屋は動かない。帯を毛先まで少し広げる（strand_out）
            so = HL.get("strand_out", 24)
            kws = np.clip((so - d_out) / 4.0, 0, 1) * back * (1 - no_halo)
            if rows is not None:
                kws *= fade
            if gone is not None:
                kws *= 1 - gone
            kws = kws * (1 - hh)  # 毛先のすき間は毛だけにしない（原画のまま）
            inner_d = (a_tight > 0.9).astype(np.float32)
            bl_d = lambda v: np.stack([ndimage.gaussian_filter(v[..., c] * inner_d, 5) for c in range(3)], 2) / np.maximum(ndimage.gaussian_filter(inner_d, 5), 1e-3)[..., None]
            db_d = bl_d(day)[near_idx[0], near_idx[1]]
            den_d = np.maximum(NH_.get("full", 40), np.sqrt(((db_d - B_dec) ** 2).sum(2)) * NH_.get("norm", 0.0))
            a_s = np.clip(num_kv / den_d, 0, 1)
            a_s = np.where(d_in > 0, np.maximum(a_s, np.clip((d_in - 1) / 2, 0, 1) * (a_tight > 0.5)), a_s)
            src_d = kv_use * rs[..., None] + kv * (1 - rs[..., None])
            F_d = np.where((d_in > 0)[..., None], day, B_dec + (src_d - B_dec) / np.maximum(a_s, NH_.get("dec_min", 0.3))[..., None])
            F_d = np.clip(F_d, 0, 255)
            wd = w_kv * kws
            P_d = day * (a_day * (1 - wd))[..., None] + F_d * (a_s * wd)[..., None]
            a_out = a_day * (1 - wd) + a_s * wd
            day_s = np.where(a_out[..., None] > 1e-3, P_d / np.maximum(a_out, 1e-3)[..., None], day)
        add = window_light(np.maximum(a_tight, hh))  # 毛先のすき間のふちに窓の光の白いすじを足さない
        if nolight is not None:  # 足す窓の光をのせない所（服でりんかくが外に出たあご＝原画では光っていない所）
            add = add * (1 - nolight[..., None])
        if cut_mask is not None:  # ふちどらない四角では、ふちの足す光も白いかたまりに見えた（12/7 総点検 2回目・しおりの髪の右の窓の所）
            add = add * (1 - cut_mask[..., None])
        box_like = np.maximum(a_day, a_out)  # 昼・夜・光のふち・うしろを同じ四角に
        save(id_, np.clip(day_s + add, 0, 255), a_out, layers, like=box_like)
        nw = 1 - wd if wd is not None else 1.0  # 毛だけにした所は、うしろ（部屋の色）が入っていない
        if HL:  # ふちどりのうしろの昼の絵（部屋＋春の窓の外）とその重み（12/3 季節・天気：bake.js がいまの部屋と窓の外に入れかえる）
            save(id_ + "_BACK", np.clip(bg, 0, 255), np.clip(kw * (1 - pa) * nw, 0, 1) * (a_out > 0.001) * (1 - ca), layers, like=box_like)  # 椅子の所は入れかえない
        who = np.maximum(a_tight, st)  # 人らしさ（光のふちのおさえ・昼と夜のまぜ方）
        if RL:  # 窓の光で明るく描かれたふち（髪・服）だけの層。すけ具合＝人らしさ（壁は 0）
            # plain（12/9 服ごとに1枚の絵）：Codex の絵は窓の光のふちを描いていない（やわらかい一様な光）ので、ふちの光をおさえない
            #   （おさえると、はなれた細い毛束がまるごと「ふち」とみなされて暗くなり、夜に毛先が部屋にとけて、しみのように見えた）
            H = (np.zeros_like(day_s) if plain else np.clip(day_s - night_person(day_s, who, RL), 0, 255)) * (1 - (kw * (1 - pa) * nw)[..., None])
            H = H + halo_rim * (kw * nw)[..., None]  # ふちどりの壁の上の毛先は、明るいぶんをそのまま（夜明け・夕方は弱く＝白く浮かない）
            H = H + add  # 足した窓の光（時間で強さと色が変わる）
            g = glassy * kw  # すけ具合に「窓の前」の印：1（ふつう）〜 0.5（窓の前）。半分より下にしない（色をくずさない）
            save(id_ + "_RIM", np.clip(H, 0, 255), (a_out > 0.001) * (1 - 0.5 * g), layers, like=box_like)
        if NR:  # 夜：人は明るいふちをおさえて夜の色。ふちどりの壁は夜の部屋の絵
            def night_of(bgN):  # 夜の色（ふちどりのうしろ＝bgN。12/3 うしろの重みを測るために関数に）
                np_rgb = (rgb if plain else night_person(rgb, a_tight, NR["rim"])) * tint(NR["tint"])
                a_n = a_day
                if bgN is not None:  # ふちどりのうしろは夜の部屋と夜の窓の外
                    A = np.maximum(a_day, 1e-3)[..., None]
                    at = np.minimum(a_tight, a_day)[..., None]
                    np_rgb = np.where(a_day[..., None] > a_tight[..., None] + 1e-3, (np_rgb * at + bgN * (A - at)) / A, np_rgb)
                    if kvn_ok:
                        inner_m = (a_tight > 0.9).astype(np.float32)
                        bl = lambda v: np.stack([ndimage.gaussian_filter(v[..., c] * inner_m, 5) for c in range(3)], 2) / np.maximum(ndimage.gaussian_filter(inner_m, 5), 1e-3)[..., None]
                        nb = bl(np_rgb)[near_idx[0], near_idx[1]]
                        db3 = bl(day)[near_idx[0], near_idx[1]]
                        # すけ具合：毛らしさを「内側の髪の色とうしろの色の差」で割る（ふちが原画どおりなめらか・ガタガタにならない）
                        den = np.maximum(NH_.get("full", 40), np.sqrt(((db3 - B_dec) ** 2).sum(2)) * NH_.get("norm", 0.0))
                        a_kv = np.clip(num_kv / den, 0, 1) * fade_out
                        a_kv = np.where(d_in > 0, np.maximum(a_kv, np.clip((d_in - 1) / 2, 0, 1) * (a_tight > 0.5)), a_kv)  # 人の形の奥はすかさない
                        src = kv_use * rs[..., None] + kv * (1 - rs[..., None])  # 窓の前は原画そのもの（帯の中は day＝kv_use と同じ。帯の外の毛先も原画から）
                        F = np.where((d_in > 0)[..., None], day, B_dec + (src - B_dec) / np.maximum(a_kv, NH_.get("dec_min", 0.3))[..., None])  # 部屋の色を取りのぞいた毛の色
                        Fn = np.clip(F, 0, 255) * ((nb + 4) / (db3 + 4))  # 内側の髪の昼→夜の割合
                        lum = Fn.mean(2)
                        cap = nb.mean(2) + NH_.get("lift", 4)
                        low = ndimage.gaussian_filter(lum, NH_["smooth"]) if NH_.get("smooth") else lum
                        low2 = np.where(low > cap, cap + (low - cap) * NH_.get("keep", 0.15), low)  # 窓の光で明るい毛は内側の髪くらいに（髪のふちのおさえと同じ）
                        Fn = Fn * np.clip(low2 / np.maximum(low, 1e-3), 0, 1)[..., None]
                        hu = NH_.get("hue", 0.85)  # 色あいは内側の夜の髪（部屋の色が残って灰色・クリーム色に浮かない）
                        Fn = Fn * (1 - hu) + nb / np.maximum(nb.mean(2, keepdims=True), 1e-3) * Fn.mean(2, keepdims=True) * hu
                        w = (w_kv * kw)[..., None]
                        C0 = np_rgb * a_day[..., None] + bgN * (1 - a_day[..., None])  # いままでの夜（夜の部屋にのせた色）
                        C = C0 * (1 - w) + (Fn * a_kv[..., None] + bgN * (1 - a_kv[..., None])) * w
                        a_n = np.maximum(a_day, a_kv * w[..., 0])
                        np_rgb = np.where(a_n[..., None] > 1e-3, bgN + (C - bgN) / np.maximum(a_n, 1e-3)[..., None], np_rgb)
                        if wd is not None:  # 毛だけにした所（昼と同じ）：夜の部屋の色をのせない（頭が動いても夜の部屋が動かない）
                            Pn = np_rgb * (a_n * (1 - wd))[..., None] + Fn * (a_kv * wd)[..., None]
                            a_n = a_n * (1 - wd) + a_kv * wd
                            np_rgb = np.where(a_n[..., None] > 1e-3, Pn / np.maximum(a_n, 1e-3)[..., None], np_rgb)
                return np_rgb, a_n
            np_rgb, a_n = night_of(bg_night)
            if HL and bg_night is not None:  # ふちどりのうしろの夜の絵とその重み（うしろを少し明るくしたときの変わり方）。bake.js がいまの夜の窓の外に入れかえる（季節・雪）
                np2, _ = night_of(bg_night + 16.0)
                wnb = np.clip((np2 - np_rgb).mean(2) / 16.0, 0, 1) * (a_n > 0.001) * (1 - ca)
                save(id_ + "_BACKN", np.clip(bg_night, 0, 255), wnb, layers, like=box_like)
            save(id_ + "_NIGHT", np.clip(np_rgb, 0, 255), a_n, layers, like=box_like)
        return a_day

    finish(R["id"], person_rgb, pa)
    person_bottom = int(np.where(pa.max(1) > 0.001)[0].max()) + 1

    # 服（12/2・src/wardrobe.js）：服の所だけ Codex の服の絵（色は顔・髪・手の同じ所で人の層＝KV に合わせる）。
    # 首から上（below より上）は人の層のまま＝服を変えても顔は同じ（表情・瞬きの差分がそのまま重なる）。下は服の絵（手・本も。着がえは席をはずしたときだけなので見えない）
    base_src = load(R["src"])
    for O in cfg.get("outfits", []):
        if O.get("single") and has(O["single"]):
            # 12/8 17:05 しょーくん「なんで作り直してるのに まだ髪の毛が途切れてたり、別の色が残ってたりするの？」：
            # 原画の顔・髪と服の絵をつぎはぎすると、つぎ目（あごの下・首のよこ・毛先）に色と形のずれが出た
            # → 服ごとに1枚の絵（Codex が髪も服もいっしょに描いた絵）をそのまま使う。原画のままにするのは表情・まばたきの差分がぬる所とそのまわりだけ
            #    （差分が出ても色が変わらない・ぼかして入れる）。ふちどり（原画の帯・毛先のすき間）はしない＝rows を絵の上より上に
            import hair_base
            img = load(O["single"])
            if O.get("alpha"):
                # 12/9 10:50 しょーくん「最初から背景透過されたキャラクター素材」：Codex が本当に透明（RGBA）で描いた絵は、緑を抜かない・切り抜かない。すけ具合は絵のまま
                from PIL import Image as _ImA
                rgba = np.asarray(_ImA.open(SRC / f"{O['single']}.png").convert("RGBA")).astype(np.float32)
                if rgba.shape[:2] != pm.shape:
                    raise SystemExit(f"{O['single']}.png の大きさ {rgba.shape[1]}×{rgba.shape[0]} が原画とちがう（取りこむときに原画の位置にそろえる）")
                img = rgba[..., :3].copy()
                a8 = rgba[..., 3]
                # 取りこむときの手直し（game-art-rule の「透明の背景」・12/9 司令塔）：アルファ 32 以下は 0（人のまわりと下の薄いもや）・250 以上は 255（人は 253〜254 で来る）
                om = np.where(a8 <= 32, 0.0, np.where(a8 >= 250, 1.0, a8 / 255.0)).astype(np.float32)
                lab_a, n_a = ndimage.label(om > 0, structure=np.ones((3, 3)))
                if n_a > 1:  # 人とつながらない小さな点（数点）も消す
                    sz_a = np.bincount(lab_a.ravel()); sz_a[0] = 0
                    om[np.isin(lab_a, np.nonzero((sz_a > 0) & (sz_a < O.get("alpha_frag_px", 60)))[0])] = 0
                have_a = om > 0
                if have_a.any():  # すっかりすけた所の色（黒・白など）は使わない：近くの人の色に（ぼかし・色合わせでにじまない）
                    _, idx_a = ndimage.distance_transform_edt(~have_a, return_indices=True)
                    img = np.where(have_a[..., None], img, img[idx_a[0], idx_a[1]])
                g_ex = img[..., 1] - np.maximum(img[..., 0], img[..., 2])
                keyed = om > 0.5
            else:
                om = matte(img)
                # 12/9 点検「毛先がちぎれて破片・夜は点々」：Codex の絵の毛のふちには、緑がまざった半すけの色（緑のかげ）が残り、
                # 半すけのまま使うと、茶色にぬっても黒い点・ちぎれた毛先・もやになった → ふちは「人か緑か」をはっきり分けてから、うすく（0.6 点）ぼかす。
                #   人＝緑の強さ（G − max(R, B)）が key より小さい所。人とつながらない小さなかけら（frag_px より小さい）と、人の中の小さな穴（hole_px）はうめる・消す
                g_ex = img[..., 1] - np.maximum(img[..., 0], img[..., 2])
                keyed = g_ex < O.get("key", 12)
                lab_k, n_k = ndimage.label(keyed, structure=np.ones((3, 3)))
                if n_k:
                    sz_k = np.bincount(lab_k.ravel()); sz_k[0] = 0
                    keyed = np.isin(lab_k, np.nonzero(sz_k >= O.get("frag_px", 2000))[0])
                holes_k = ndimage.binary_fill_holes(keyed) & ~keyed
                lab_h, n_h = ndimage.label(holes_k)
                if n_h:
                    sz_h = np.bincount(lab_h.ravel()); sz_h[0] = 0
                    keyed |= np.isin(lab_h, np.nonzero((sz_h > 0) & (sz_h < O.get("hole_px", 12)))[0])
                # 12/9 点検 8回目「こはるの髪のふちが点線・二重」：人か緑かで切ると、まざった所がオリーブ色の点や点線になった
                #   → ふちは「人の色 × すけ具合 ＋ 緑」に分ける（green_unmix.py）。ふちは人の色のままなめらかにすけ、細い毛もとぎれない
                from green_unmix import unmix
                img, om = unmix(img, keyed, **O.get("green_unmix", {}))
                g_ex = img[..., 1] - np.maximum(img[..., 0], img[..., 2])
                keyed = om > 0.5
            same = (om > 0.99) & (pm > 0.99) & (np.abs(img - base_src).mean(2) < 14) & ~hidden
            # 色：原画（KV の絵）→ 人の層 の色の合わせ方を、そのまま服の絵にかける（12/9 しおりのお風呂上がりの青いパジャマがベージュになった：
            #   新しい絵と原画で同じ所＝顔だけで合わせると、肌の色の合わせ方が服にまで広がった）。顔と髪の色のちがいは下の場所ごとの比で
            kv_m = (pm > 0.99) & ~hidden
            o_fit = despill(img).copy()
            for ch in range(3):
                a_c, b_c = fit_ab(base_src[..., ch][kv_m], person_rgb[..., ch][kv_m], robust=True)
                o_fit[..., ch] = a_c * o_fit[..., ch] + b_c
            o_fit = np.clip(o_fit, 0, 255)
            kfq = O.get("head_rows", O.get("keep_face", O.get("below", 436)))  # 頭の行（キャラごと）
            yy = np.arange(pm.shape[0], dtype=np.float32)[:, None]
            def skinish(A):  # 肌らしい（かげの首もふくむ）：赤みがあって明るい
                return (A[..., 0] > 150) & (A[..., 0] - A[..., 1] > 30) & (A[..., 0] - A[..., 2] > 60) & ((0.3 * A[..., 0] + 0.59 * A[..., 1] + 0.11 * A[..., 2]) > 110)
            # 頭より下の「肌」「髪」は、頭の肌・頭の髪と色み（明るさで割った R−G・G−B）が近い所だけ。そのうえ頭につながるか大きいかたまりだけ
            #   （12/9：しおりの冬のバラ色のセーター・夏の黄緑のブラウスの明るい目や暗い目が肌や髪とみなされ、顔の色合わせがかかって赤い点・ピンクのまだらになった）
            below_q = np.broadcast_to(yy >= kfq - O.get("head_up", 40), pm.shape)  # 見本は顔の行より 40 点上まで（しおりは肩が顔の行にかかる）
            def chroma_q(A):
                Yc = 0.3 * A[..., 0] + 0.59 * A[..., 1] + 0.11 * A[..., 2] + 8
                return np.stack([(A[..., 0] - A[..., 1]) / Yc, (A[..., 1] - A[..., 2]) / Yc], -1)
            def like_head(M, lim, A):
                Xq = chroma_q(A)
                ref = M & ~below_q
                if ref.sum() < 300:
                    return M
                s_ = Xq[ref]; mu_ = s_.mean(0); Ci_ = np.linalg.inv(np.cov(s_.T) + np.eye(2) * 1e-4)
                d_ = Xq - mu_
                ok = M & (~below_q | (np.einsum("...i,ij,...j->...", d_, Ci_, d_) < lim))
                lab_, n_ = ndimage.label(ok)
                if n_:
                    sz_ = np.bincount(lab_.ravel()); sz_[0] = 0
                    top_ = np.zeros(n_ + 1, bool); top_[np.unique(lab_[~below_q & ok])] = True; top_[0] = False
                    ok = np.isin(lab_, np.nonzero(top_ | (sz_ >= O.get("below_min_px", 400)))[0])
                return ok
            # 緑がかった所（毛のかげ・毛のふち）は、明るさのまま髪の色に（灰色・青の服はさわらない）
            Yq = (0.3 * o_fit[..., 0] + 0.59 * o_fit[..., 1] + 0.11 * o_fit[..., 2])[..., None]
            gq = np.clip((o_fit[..., 1] - (o_fit[..., 0] + o_fit[..., 2]) / 2 + 2) / 8, 0, 1) * (Yq[..., 0] < 170) * (o_fit[..., 1] > o_fit[..., 2] + 6)
            # 一面が明るい緑っぽい服（しおりの夏の黄緑のブラウス・青灰色のパジャマ・クリーム色）の中とそばはさわらない
            #   （12/9：ブラウスの暗い目が髪の色にぬられ、ピンクと緑のまだらになった。髪らしさで決めると、毛先のオリーブ色のすじが残った）
            gx_q = o_fit[..., 1] - (o_fit[..., 0] + o_fit[..., 2]) / 2
            light_g = ((Yq[..., 0] >= 150) & (gx_q > 2) & (om > 0.5)).astype(np.float32)
            garment_q = np.clip((ndimage.gaussian_filter(light_g, 2.5) - 0.2) / 0.2, 0, 1)
            gq = gq * (1 - garment_q)
            Pq = person_rgb
            hq = (pm > 0.9) & (0.3 * Pq[..., 0] + 0.59 * Pq[..., 1] + 0.11 * Pq[..., 2] < 140) & (Pq[..., 0] - Pq[..., 1] > 20) & (Pq[..., 0] - Pq[..., 1] < 72)
            refq = np.median(Pq[hq], 0) if hq.sum() > 500 else np.array([150.0, 105.0, 80.0])
            o_fit = np.clip(o_fit * (1 - gq[..., None]) + Yq * (refq / (0.3 * refq[0] + 0.59 * refq[1] + 0.11 * refq[2])) * gq[..., None], 0, 255)
            # 色は場所ごとにも合わせる（顔の肌は Codex の絵のほうが白っぽく、髪は赤より＝全体の合わせ方だけでは顔に原画の所の色のちがいが出た）：
            # 同じ所の 原画÷絵 の比（log・ぼかした平均）をかける。比のない所（形が変わった毛先）は近い所の比
            # 比をとるのは頭（顔の行 head_rows より上）だけ（服は原画がフードなので入れない＝服が赤くなった）。かけるのも頭（ぼかして）と、下にたれた毛だけ
            # 場所ごとの比は頭の行と首の肌で取り、かけるのは肌だけ（12/9：髪にもかけると、原画と毛の位置がちがう所で毛先がまだらに暗くなった・
            #   肌どうしだけで取ると、点がまばらで顔がまだらになった）
            sk_o = like_head(skinish(o_fit) & (om > 0.9), O.get("skin_lim", 9.0), o_fit)
            mq = (om > 0.99) & (pm > 0.99) & ~hidden & (np.abs(o_fit - person_rgb).mean(2) < O.get("local_diff", 60)) & ((yy < kfq) | (sk_o & skinish(person_rgb)))
            # 色み（明るさで割った R−G・G−B）が原画とちがう所の比はとらない（12/9：こはるの原画の首の白い T シャツと肌の比をとって、胸の肌に白いしみが出た）
            #   顔（頭の行より head_up 上まで）はとる（とらないと、ほほに白っぽいまだらが出た）
            mq &= ~below_q | (np.abs(chroma_q(o_fit) - chroma_q(person_rgb)).sum(-1) < O.get("local_chroma", 0.2))
            mq &= ndimage.gaussian_gradient_magnitude(0.3 * Pq[..., 0] + 0.59 * Pq[..., 1] + 0.11 * Pq[..., 2], 1.5) < 12  # 線・ふちは入れない
            lr = np.clip(np.log(np.maximum(person_rgb, 1) / np.maximum(o_fit, 1)), -0.5, 0.5) * mq[..., None]
            sg = O.get("local_sigma", 10)
            wsum = ndimage.gaussian_filter(mq.astype(np.float32), sg)
            lr_s = np.stack([ndimage.gaussian_filter(lr[..., c], sg) for c in range(3)], -1) / np.maximum(wsum, 1e-4)[..., None]
            wbig = ndimage.gaussian_filter(mq.astype(np.float32), sg * 4)
            lr_b = np.stack([ndimage.gaussian_filter(lr[..., c], sg * 4) for c in range(3)], -1) / np.maximum(wbig, 1e-4)[..., None]
            tq = np.clip(wsum / 0.15, 0, 1)[..., None]
            field = lr_s * tq + lr_b * (1 - tq)
            # 髪の比（頭の髪どうしの log 比のまん中）：下にたれた毛にかける
            hm_o = (o_fit[..., 0] - o_fit[..., 1] > 20) & (o_fit[..., 0] - o_fit[..., 1] < 90) & ((0.3 * o_fit[..., 0] + 0.59 * o_fit[..., 1] + 0.11 * o_fit[..., 2]) < 170) & (om > 0.5)
            hm_o &= (o_fit[..., 0] - o_fit[..., 2]) > 0.38 * o_fit[..., 0]  # 灰色のニットの暗い所（R−B が小さい）は髪にしない（冬のセーターに橙のしみが出た）
            hm_o = like_head(hm_o, O.get("hair_lim", 6.0), o_fit)
            hb = (om > 0.99) & (pm > 0.99) & ~hidden & hm_o & hq & (np.abs(o_fit - person_rgb).mean(2) < O.get("local_diff", 60))
            lr_h = np.median(np.log(np.maximum(person_rgb[hb], 1) / np.maximum(o_fit[hb], 1)), 0) if hb.sum() > 500 else np.zeros(3)
            head_w = np.clip((kfq + 10 - yy) / 20, 0, 1)[..., None] * np.ones((1, pm.shape[1], 1), np.float32)
            # 肌（顔と首）は場所ごとの比・髪は髪の比を一様に（頭の上も下も）。服はさわらない
            #   頭の行（髪でない所＝顔・耳・ハイライトの明るい肌も）と、頭より下の肌は場所ごとの比。髪は髪の比を一様に（12/9：肌らしさだけで決めると、
            #   顔の明るい所が肌とみなされず、まだらに白っぽく残った）
            skin_w = np.clip(ndimage.gaussian_filter(sk_o.astype(np.float32), 1.0), 0, 1)[..., None]
            hair0 = np.clip(ndimage.gaussian_filter(hm_o.astype(np.float32), 0.8), 0, 1)[..., None]
            # 頭より下の肌（首・胸・手）は、場所ごとの比を大きくぼかしたもの（12/9：細かい比だと、原画の首の T シャツや影の所の比がまざって胸に白いしみ）
            field_w = np.maximum(head_w * (1 - hair0), skin_w * head_w)
            sk_b = skin_w * (1 - head_w)
            hair_w = hair0 * (1 - np.maximum(field_w, sk_b))
            o_fit = np.clip(o_fit * np.exp(field * field_w + lr_b * sk_b + lr_h * hair_w), 0, 255)
            # ふちの色：緑がまざっていない所（緑の強さが −4 より小さい・人の所）の色はそのまま。緑がまざった所だけ、いちばん近い「まざっていない所」の色に
            #   （12/9：edge_from_inside は内側〔すけない所から 2 点内〕の色をもってくるので、細い毛束には内側がなく、はなれた所の色がまだらに入り、夜にしみに見えた）
            edge_k = ndimage.binary_dilation(~keyed, iterations=O.get("clean_reach", 3))  # 緑のそば（3 点）だけ。中の色（灰色・青い服など）はそのまま
            clean = keyed & (g_ex < O.get("key", 12)) & ((g_ex < O.get("clean_g", -4)) | ~edge_k)  # うめた小さな穴（緑のまま）は中の色に（12/9 首の毛の中の緑の点）
            _, idx_c = ndimage.distance_transform_edt(~clean, return_indices=True)
            o_rgb = np.where(clean[..., None], o_fit, o_fit[idx_c[0], idx_c[1]])
            # 緑が勝っている小さな所（G が R・B より大きい・green_spot_px より小さいかたまり）は、まわりの色に
            #   （12/9：しおりの首の毛のすき間に Codex が描いた緑のかげ・うめた穴が、緑の点で残った。一面の服の色＝大きいかたまりはそのまま）
            gd_q = keyed & (o_rgb[..., 1] - np.maximum(o_rgb[..., 0], o_rgb[..., 2]) > 5) & (o_rgb[..., 1] - np.minimum(o_rgb[..., 0], o_rgb[..., 2]) > 15)  # 青灰色のパジャマの目（ほぼ灰色）は入れない
            lab_g, n_g = ndimage.label(gd_q, structure=np.ones((3, 3)))
            if n_g:
                sz_g = np.bincount(lab_g.ravel()); sz_g[0] = 0
                spot_q = ndimage.binary_dilation(np.isin(lab_g, np.nonzero((sz_g > 0) & (sz_g < O.get("green_spot_px", 300)))[0]), iterations=1) & keyed
                if spot_q.any():
                    _, idx_g = ndimage.distance_transform_edt(spot_q | ~keyed, return_indices=True)
                    o_rgb = np.where(spot_q[..., None], o_rgb[idx_g[0], idx_g[1]], o_rgb)
                    print(f"  {O['id']}：緑の小さな所 {int(spot_q.sum())} 点をまわりの色に")
            ov = hair_base.face_overlays(layers, R["id"].rsplit("_READ_", 1)[0] + "_READ_", pm.shape)
            pad = O.get("face_pad", 4)
            FMq = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(ov, iterations=pad + 3).astype(np.float32), 2.0), 0, 1)
            FMq = np.maximum(FMq, ndimage.binary_dilation(ov, iterations=pad).astype(np.float32)) * (pm > 0.99) * (om > 0.99)
            Fc = cfg.get("face") or {}
            seeds = (Fc.get("eyes", {}).get("left", []) + Fc.get("eyes", {}).get("right", []) + Fc.get("mouth", [])) if Fc else None
            FMq = FMq * np.clip(ndimage.gaussian_filter((hair_base.kv_face_mask(person_rgb, pm, seeds=seeds) | ndimage.binary_dilation(ov, iterations=1) & (om > 0.99)).astype(np.float32), 1.0), 0, 1)  # 顔の中だけ（12/9）
            # 目のまわり（まばたき・目の差分のまわり eye_pad 点）は、肌でなくても原画のまま（12/9 しょーくん「瞬きをしたときに、瞼が残ってる」：
            #   Codex の絵の上まつげが差分の上のふちより 2〜4 点上まで描かれていて、目を閉じても上に残った）
            ov_eye = hair_base.face_overlays(layers, R["id"].rsplit("_READ_", 1)[0] + "_READ_", pm.shape, kinds=("_BLINK", "_EYES"))
            if ov_eye.any():
                ring = ndimage.binary_dilation(ov_eye, iterations=O.get("eye_pad", 5)) & (pm > 0.99) & (om > 0.99)
                FMq = np.maximum(FMq, np.clip(ndimage.gaussian_filter(ring.astype(np.float32), 1.2) * 1.4, 0, 1) * (pm > 0.99) * (om > 0.99))
            if O.get("alpha"):
                # 12/9 点検（作っていないエージェント）「髪に横の色の段」「夏のブラウスにピンクのまだら」：原画（KV）への色合わせ
                #   （全体・髪・頭より下の肌・緑がかった所）が、透明で描いた絵の色をよごしていた
                #   → 透明の絵は Codex の色のまま。原画の目と口（表情の差分）がのる所のまわり（face_zone 点）だけ、色を原画に寄せる（ぼかしてなじませる）
                mq0 = mq & (np.abs(img - person_rgb).mean(2) < O.get("local_diff", 60)) & skinish(img) & skinish(person_rgb)  # 比は肌どうしだけ（髪と肌の組で顔が緑がかった）
                lr0 = np.clip(np.log(np.maximum(person_rgb, 1) / np.maximum(img, 1)), -0.5, 0.5) * mq0[..., None]
                w0 = ndimage.gaussian_filter(mq0.astype(np.float32), sg)
                w0b = ndimage.gaussian_filter(mq0.astype(np.float32), sg * 4)
                f_s = np.stack([ndimage.gaussian_filter(lr0[..., c], sg) for c in range(3)], -1) / np.maximum(w0, 1e-4)[..., None]
                f_b = np.stack([ndimage.gaussian_filter(lr0[..., c], sg * 4) for c in range(3)], -1) / np.maximum(w0b, 1e-4)[..., None]
                t0 = np.clip(w0 / 0.15, 0, 1)[..., None]
                # 色を寄せるのは顔（頭の行の、髪でない所＝肌・ハイライト・耳）だけ。首で少しずつ Codex の色に戻す（face_fade 行）
                #   （12/9 点検：目と口のまわりの肌だけ寄せると、寄せない所〔おでこ・鼻のハイライト〕が白い点や筋に見え、
                #    前髪にもかけると一束だけ灰緑になった）。比は大きくぼかした1つの場（まだらにしない）
                lum_c = 0.3 * img[..., 0] + 0.59 * img[..., 1] + 0.11 * img[..., 2]
                hairy = lambda c, l: (l >= 55) & (l < 150) & (c[..., 0] - c[..., 1] > 12) & (c[..., 2] < c[..., 1] + 10)
                kvf = ndimage.binary_dilation(hair_base.kv_face_mask(person_rgb, pm, seeds=seeds), iterations=O.get("face_reach", 40))  # 原画の顔のまわりだけ（明るい茶色の髪〔こはる〕を肌とみなさない）
                face_m = ndimage.binary_fill_holes(ndimage.binary_closing(skinish(img) & (om > 0.5) & kvf, iterations=3)) & ~hairy(img, lum_c)  # 肌とそれにかこまれた所（目・鼻のハイライト）。服はさわらない
                rows_w = np.clip((kfq + O.get("face_fade", 50) - yy) / O.get("face_fade", 50), 0, 1)
                zw = (np.clip(ndimage.gaussian_filter(face_m.astype(np.float32), 1.0), 0, 1) * rows_w)[..., None]
                fld_e = f_s * t0 + f_b * (1 - t0)  # 表情の絵（expr）にも同じ色の比をかける（own_eyes）
                o_rgb = np.clip(img * np.exp(fld_e * zw), 0, 255)  # 近くの比も使う（大きくぼかした比だけだと、原画の顔とのさかいに色の段）
                # 顔の肌は原画のまま（12/9 15:59 しょーくん「全員、表情が変わったとき、大丈夫？」→ 点検「こはるの照れ顔で目のまわりが黄みがかった四角・
                #   閉じたまぶたが白っぽい・上まつげが二重」：差分〔原画〕のまわりだけ原画で、その外は Codex の顔だった）。
                #   原画の顔の肌のかたまり（kv_face_mask）で、Codex の絵も肌の所。髪（どちらかの絵で髪の所）はのせない
                lum_k = 0.3 * person_rgb[..., 0] + 0.59 * person_rgb[..., 1] + 0.11 * person_rgb[..., 2]
                hair_c = ndimage.binary_closing(hairy(img, lum_c), iterations=2)  # 毛束の明るい所（ハイライト）も髪に
                face_k = hair_base.kv_face_mask(person_rgb, pm, seeds=seeds) & face_m & ~hair_c & ~ndimage.binary_dilation(hairy(person_rgb, lum_k), iterations=1)
                FMq = np.maximum(FMq, np.clip(ndimage.gaussian_filter(face_k.astype(np.float32), 1.5), 0, 1) * rows_w[:, :1] * (pm > 0.99) * (om > 0.99))
                # 原画の顔をのせる所でも、原画が肌で Codex の絵が髪（またはその逆）の所はのせない（12/9 点検「しおりのお風呂上がりの
                #   右の眉の上にクリーム色の筋」：ピンでとめた前髪の上に原画のおでこがのっていた）。差分がぬる所そのもの（ov）はのせる
                skinny = lambda c, l: (l >= 165) & (c[..., 0] > c[..., 2] + 25)
                clash = (hair_c & skinny(person_rgb, lum_k)) | (skinny(img, lum_c) & hairy(person_rgb, lum_k))
                clash = ndimage.binary_dilation(clash, iterations=1) & ~ndimage.binary_dilation(ov, iterations=1)
                FMq = FMq * np.clip(1 - ndimage.gaussian_filter(clash.astype(np.float32), 1.0) * 1.5, 0, 1)
                if O.get("expr"):
                    # 12/10 しょーくん「表情を変えた時に、まだ目尻が髪の毛に残ってたり、髪の位置が少し変わってたりする」：
                    #   表情の差分（原画から作った・髪の毛の位置がちがう）を全部の服で使いまわしていた → 服ごとの絵から
                    #   目だけ変えた絵（art.json の expr・Codex が髪を1本も動かさずに描く）。目のまわりと頬には原画をのせず、この服の絵のまま
                    Fq = cfg["face"]
                    ez = np.maximum.reduce(face_shapes(Fq, pm.shape, [Fq["eye_zone"], "cheeks"])) > 0.05
                    ez_s = np.clip(ndimage.gaussian_filter(ez.astype(np.float32), 4.0) * 1.3, 0, 1)
                    FMq = FMq * (1 - ez_s)
                    own_eyes(O, rgba, fld_e, zw, skinish, ez, Fq, pm.shape, layers, tint(R["night"]["tint"]) if R.get("night") else None)
            o_rgb = person_rgb * FMq[..., None] + o_rgb * (1 - FMq[..., None])
            # ほほの下（フードがあった所）に Codex が描いた、緑がすけた暗いかげ（オリーブ色）は背景にする（白いもやに見えた）。毛（赤茶）は残す
            lum_s = 0.3 * img[..., 0] + 0.59 * img[..., 1] + 0.11 * img[..., 2]
            ol_s = (om > 0.03) & (img[..., 1] >= img[..., 0] - 5) & (img[..., 1] > img[..., 2] + 20) & (lum_s < 170) & (yy < kfq + 40) & bool(O.get("hood_clean", False))  # こはるだけ
            lab_s, n_s = ndimage.label(ndimage.binary_opening(ol_s, iterations=1))
            om_s = om
            if n_s:
                sz_s = np.bincount(lab_s.ravel()); sz_s[0] = 0
                patch_s = ndimage.binary_fill_holes(ndimage.binary_dilation(np.isin(lab_s, np.nonzero(sz_s >= O.get("shade_px", 60))[0]), iterations=2))
                patch_s &= ~((img[..., 0] - img[..., 1] > 20) & (lum_s < 150))
                om_s = om * (1 - np.clip(ndimage.gaussian_filter(patch_s.astype(np.float32), 0.7) * 1.4, 0, 1))
                print(f"  {O['id']}：ほほの下のかげを背景に {int(patch_s.sum())} 点")
            # フードがあった所（KV のフード＋まわり）では、Codex の絵に「あごのうしろの髪のかげ」がすけた形で描かれていて、
            # 毛のかけら・白っぽいもやになった → ここで残すのは、顔と首の肌（いちばん大きいかたまり）とそのりんかく・服・大きい毛束（頭とつながった太い毛）だけ
            s_kv, L_kv, C_kv, h_kv = hair_base.hairness(person_rgb, cfg.get("hair_from_base") or {})
            hood_kv = hair_base.big_only(ndimage.binary_opening((h_kv < (cfg.get("hair_from_base") or {}).get("hue", 45.5)) & (C_kv > 18) & (L_kv[..., 0] > 28) & (pm > 0.99), iterations=1), 500)
            zone_s = ndimage.binary_dilation(hood_kv, iterations=O.get("hood_pad", 6)) & (yy < kfq + 40)
            if zone_s.any() and O.get("hood_clean", False):  # こはるだけ（フードのある いつもの服）。ほかのキャラは服を消さないように off
                Ri, Gi, Bi = img[..., 0], img[..., 1], img[..., 2]
                # 肌は かげの首（赤みが強い・R−G 90 くらい）もふくめる：明るさ 140 より上の赤い所（髪は 140 より下）。500 点より大きいかたまりはぜんぶ（顔と首は りんかくの線で分かれる）
                sk_i = (Ri > 175) & (Ri - Bi > 25) & (Gi > 105) & (Ri > Gi + 5) & (Gi > Bi) & (lum_s > 140) & (om > 0.9)
                skin_big = ndimage.binary_fill_holes(hair_base.big_only(sk_i, O.get("skin_px", 500)))
                outline = (lum_s < 120) & ndimage.binary_dilation(skin_big, iterations=3) & (om > 0.5)
                clothes_i = ((Bi >= Ri - 12) | ((Ri - Bi) / np.maximum(Ri, 1) < 0.25)) & (lum_s > 40) & (om > 0.9) & ~((Gi >= Ri - 5) & (Gi > Bi + 15))
                hair_i = (Ri - Gi > 15) & (lum_s < 175) & (om > 0.9) & ~((Gi >= Ri - 5) & (Gi > Bi + 15))
                lab_h, n_h = ndimage.label(ndimage.binary_opening(hair_i, iterations=1))
                big_h = np.isin(lab_h, np.nonzero(np.bincount(lab_h.ravel()) >= O.get("lock_px", 3000))[0][1:]) if n_h else hair_i
                big_h = ndimage.binary_dilation(big_h, iterations=1) & (om > 0.3)  # 毛束のふち（半すけ）まで
                keep_z = skin_big | outline | clothes_i | big_h
                kz = np.clip(ndimage.gaussian_filter(keep_z.astype(np.float32), 0.6) * 1.3, 0, 1)
                zw = np.clip(ndimage.gaussian_filter(zone_s.astype(np.float32), 2.0), 0, 1)
                om_s = om_s * (1 - zw * (1 - kz))
                print(f"  {O['id']}：フードがあった所で消した所 {int((zone_s & ~keep_z & (om > 0.1)).sum())} 点")
            # Codex の絵に1つだけ残った小さなよごれ（冬：あごに向かう短い毛のかけら・夏：耳の下の丸いもの）は、服ごとの四角で消す（肌とあごの線は残す）
            for x0e, y0e, x1e, y1e in O.get("erase", []):
                sub = img[y0e:y1e, x0e:x1e]
                sk_e = (sub[..., 0] > 175) & (sub[..., 0] - sub[..., 2] > 40) & (sub[..., 0] > sub[..., 1] + 25) & (om[y0e:y1e, x0e:x1e] > 0.9)
                sk_e = ndimage.binary_dilation(sk_e, iterations=2)
                om_s[y0e:y1e, x0e:x1e] = om_s[y0e:y1e, x0e:x1e] * ndimage.gaussian_filter(sk_e.astype(np.float32), 0.5)
            o_a = om_s if O.get("alpha") else soften(om_s, grow=0, blur=0.8)  # 透明で描いた絵のふちはそのまま（ぼかさない）
            w_t = None
            if O.get("alpha") and O.get("prop_poly", False):  # 12/9 12:34 しょーくん「消し方が上手くないよ…また境界線の無限修正に入っちゃう」→ コードでペンタブを直すのはやめた（ふつうは off）。Codex に原画と同じペンタブで描いてもらう
                # 机に残る持ち物（ペンタブ）は、どの服でも原画の形と色（12/9 しょーくん「タブレットから突出してるこの黒い部分は何？」
                #   「タブレットの下のほうの縁取りの黒い線がないかも」：Codex はペンタブにふちの線を足して少しずらして描き、原画のペンタブ〔机の手前の層・席をはずしたとき〕とつながらなかった）
                #   → 原画の人の層の暗い灰色のいちばん大きいかたまり＝ペンタブの左右のふちに直線をあて、角の丸い台形（4 倍で数えたなめらかなふち）を作り、中は原画の色。上にのる指は Codex の絵のまま
                Yk = 0.3 * person_rgb[..., 0] + 0.59 * person_rgb[..., 1] + 0.11 * person_rgb[..., 2]
                tab_k = ndimage.binary_opening((Yk < 95) & (person_rgb.max(-1) - person_rgb.min(-1) < 30) & (pm > 0.5), iterations=2)
                lab_t, n_t = ndimage.label(tab_k)
                pb0 = int(np.where((pm > 0.5).any(1))[0].max())
                if n_t:
                    sz_t = np.bincount(lab_t.ravel()); sz_t[0] = 0
                    tm = lab_t == sz_t.argmax()
                    ys_t = np.nonzero(tm.any(1))[0]
                    tops = [np.nonzero(tm[:, x])[0].min() for x in range(tm.shape[1]) if tm[:, x].any()]
                    y_t = float(np.percentile(tops, 30))
                    yr = np.arange(int(y_t) + 12, min(pb0, ys_t.max()) - 1)
                    xl = np.array([np.nonzero(tm[y])[0].min() for y in yr], float); xr = np.array([np.nonzero(tm[y])[0].max() for y in yr], float)
                    aL, bL = np.polyfit(yr, xl, 1); aR, bR = np.polyfit(yr, xr + 1, 1)
                    rad = O.get("prop_radius", 11.0)
                    x0p, x1p = int(min(bL + aL * y_t, bL + aL * pb0)) - 3, int(max(bR + aR * y_t, bR + aR * pb0)) + 4
                    y0p, y1p = int(y_t) - 2, pb0 + 1
                    ss = 4
                    gy, gx = np.mgrid[y0p * ss:(y1p + 1) * ss, x0p * ss:(x1p + 1) * ss].astype(np.float32)
                    gy = (gy + 0.5) / ss; gx = (gx + 0.5) / ss
                    inset = 0.5
                    XL = aL * gy + bL + inset; XR = aR * gy + bR - inset
                    ins = (gy >= y_t + inset) & (gx >= XL) & (gx <= XR)
                    cy = y_t + rad
                    cxl = aL * cy + bL + inset + rad; cxr = aR * cy + bR - inset - rad
                    ins &= ~((gy < cy) & (gx < cxl) & ((gx - cxl) ** 2 + (gy - cy) ** 2 > rad ** 2))
                    ins &= ~((gy < cy) & (gx > cxr) & ((gx - cxr) ** 2 + (gy - cy) ** 2 > rad ** 2))
                    cov = ins.reshape(y1p - y0p + 1, ss, x1p - x0p + 1, ss).mean((1, 3))
                    w_t = np.zeros(pm.shape, np.float32); w_t[y0p:y1p + 1, x0p:x1p + 1] = cov
                    skin_c = (img[..., 0] > 150) & (img[..., 0] - img[..., 2] > 45) & (img[..., 0] > img[..., 1] + 15)
                    w_t *= 1 - np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(skin_c, iterations=1).astype(np.float32), 0.7) * 1.5, 0, 1)
                    # 中の色：原画のペンタブの、ふちから 2.5 点より中の色（ふちの原画の服とのまざりを使わない）
                    deep = ndimage.binary_erosion(cov > 0.99, iterations=3)
                    deep_f = np.zeros(pm.shape, bool); deep_f[y0p:y1p + 1, x0p:x1p + 1] = deep
                    deep_f &= tm
                    _, idx_t = ndimage.distance_transform_edt(~deep_f, return_indices=True)
                    T_rgb = person_rgb[idx_t[0], idx_t[1]]
                    T_rgb = np.where(deep_f[..., None], person_rgb, T_rgb)
                    # 外の 5 点以内に残った Codex のふちの線（暗い所）は、となりの服の色に
                    polyf = np.zeros(pm.shape, bool); polyf[y0p:y1p + 1, x0p:x1p + 1] = cov > 0.02
                    d_out = ndimage.distance_transform_edt(~polyf)
                    lum_o = 0.3 * o_rgb[..., 0] + 0.59 * o_rgb[..., 1] + 0.11 * o_rgb[..., 2]
                    ring_t = (d_out > 0) & (d_out <= 6) & (lum_o < 140) & ~skin_c & (o_a > 0.3) & (yy >= y_t - 3)
                    good_t = (o_a > 0.5) & ~ring_t & (d_out > 1) & ((lum_o >= 140) | (d_out > 6))
                    if ring_t.any() and good_t.any():  # まわりの服の色をぼかしてうめる（いちばん近い1点だと のこぎりの歯になった）
                        gw = ndimage.gaussian_filter(good_t.astype(np.float32), 2.5)
                        fillc = np.stack([ndimage.gaussian_filter(o_rgb[..., c] * good_t, 2.5) for c in range(3)], -1) / np.maximum(gw, 1e-4)[..., None]
                        _, idx_g = ndimage.distance_transform_edt(~good_t, return_indices=True)
                        fillc = np.where((gw > 0.02)[..., None], fillc, o_rgb[idx_g[0], idx_g[1]])
                        o_rgb = np.where(ring_t[..., None], fillc, o_rgb)
                    o_rgb = T_rgb * w_t[..., None] + o_rgb * (1 - w_t[..., None])
                    o_a = np.maximum(o_a, w_t)
                    print(f"  {O['id']}：ペンタブは原画の形と色（上 {y_t:.1f} 行・左 {aL:.3f}y+{bL:.1f}・右 {aR:.3f}y+{bR:.1f}・ふちの線 {int(ring_t.sum())} 点）")
            ob = int(np.where((om > 0.5).any(1))[0].max())
            pb = int(np.where((pm > 0.5).any(1))[0].max())
            if pb > ob + 1 and O.get("alpha"):  # 透明で描いた絵の下のはし（12/9 しょーくん「縁取り線が途中で消えてる・結合部分に黒い線」）：
                # 鏡うつしだと、そでとペンタブのふちの線がとちゅうで消え、絵のいちばん下の暗い行がつぎ目の線になった
                # → 下のふちの暗い行（3 行）は使わない。すけ具合はその上の行をまっすぐのばし（たての線がまっすぐつづく）、色はその上の行の鏡うつし（布の目がのびない）
                #   持ち物（ペンタブなど暗い灰色の所）は原画の人の層のまま（原画の持ち物は机の手前の層へまっすぐつづく。鏡うつしだと ふちが「く」の字に折れた）
                a0 = ob - 3
                wt0 = w_t[a0] if w_t is not None else np.zeros(pm.shape[1], np.float32)
                m0 = (o_a[a0] > 0.5) & (wt0 < 0.5)  # その行の人のふち（外から 4 点）は、色もまっすぐのばす（そでのふちの線がつづく）
                edge0 = (m0 & ~ndimage.binary_erosion(m0, structure=np.ones(9, bool))) | ((o_a[a0] > 0.03) & (o_a[a0] <= 0.5))
                tcol = wt0 > 0.02
                if tcol.any():  # ペンタブだった列の「服の色」：となりの服の色を横にのばす（台形が下で細くなる所に、ペンタブの暗い色や すき間が出ないように）
                    _, ix_c = ndimage.distance_transform_edt(tcol, return_indices=True)
                for r in range(a0 + 1, pb + 1):
                    row = np.where(edge0[:, None], o_rgb[a0], o_rgb[max(2 * a0 - r, 0)])
                    ar = o_a[a0].copy()
                    if tcol.any():
                        row = np.where(tcol[:, None], row[ix_c[0]], row)
                        ar = np.where(tcol, ar[ix_c[0]], ar)
                    if w_t is not None:
                        row = T_rgb[r] * w_t[r][:, None] + row * (1 - w_t[r][:, None])
                        ar = np.maximum(ar, w_t[r])
                    o_rgb[r] = row
                    o_a[r] = ar
            elif pb > ob + 1:  # 絵の下のはしが人の層より短いときは、下の行を鏡うつしで机のふちまで
                a0 = ob - 2
                for r in range(a0 + 1, pb + 1):
                    src_r = 2 * a0 - r
                    fill = (pm[r] > 0.02) & (o_a[r] < 0.98)
                    o_rgb[r][fill] = o_rgb[src_r][fill]
                    o_a[r] = np.maximum(o_a[r], pm[r])
            o_rgb = mirror_bottom(o_rgb, o_a, o_rgb, rows=5)
            print(f"  {O['id']}：1枚の絵 {O['single']}（色合わせ {int(same.sum())} 点・緑がかった所 {int((gq > 0.5).sum())} 点・原画のままの顔 {int((FMq > 0.5).sum())} 点）")
            # 浮いた毛のかけら（人とつながらない小さなこい所・Codex の絵の毛先のちぎれ）は消す（関門の 1b と同じ見方）
            lab_f, n_f = ndimage.label(o_a > 0.3, structure=np.ones((3, 3)))
            if n_f and not O.get("alpha"):  # 透明の絵は取りこむときに小さな点だけ消した（ここで消すと、うすい所でつながる毛先が欠けてギザギザになった・12/9 点検）
                sz_f = np.bincount(lab_f.ravel()); sz_f[0] = 0
                body_f = ndimage.binary_dilation(np.isin(lab_f, np.nonzero(sz_f >= 2000)[0]), iterations=2)
                frag_f = (lab_f > 0) & ~body_f
                frag_f = ndimage.binary_dilation(frag_f, iterations=1) & ~body_f
                if frag_f.any():
                    o_a = o_a * (1 - frag_f)
                    print(f"  {O['id']}：浮いた毛のかけらを消した {int(frag_f.sum())} 点")
            finish(O["id"], o_rgb, o_a, rows=-1000, plain=True)
            continue
        if not has(O["src"]):
            continue
        img = load(O["src"])
        om = matte(img)
        diff = np.abs(img - base_src).mean(2)
        same = (om > 0.99) & (pm > 0.99) & (diff < 12) & ~hidden
        o_fit = fit_color(despill(img), person_rgb, same)
        # below より下はぜんぶ服の絵（色が近い服でも前の服が透けて残らないように＝12/2 夏・秋でカーディガンの柄が残った）。
        # 境い目は 12px でなめらかに。below の少し上（band）は、変わった所だけ（えり・タートルネックのふち）
        yy = np.arange(img.shape[0], dtype=np.float32)[:, None]
        vert = np.clip((yy - O["below"]) / 12.0, 0, 1) * np.ones((1, img.shape[1]), np.float32)
        ch = (diff > O.get("thresh", 28)) | (np.abs(om - pm) > 0.5)
        band = O.get("band", 30)
        ch[: O["below"] - band] = False
        # 12/3 しょーくん「ネックの右うしろが切れてる」：below で ch を切ると、ぼかした ch が below の上でうすくなり、vert もまだ 0 なので、
        # タートルネックの上が横一線にすけていた → below より下は ch もぜんぶ服（ぼかしても below のまわりで服がうすくならない）
        ch[O["below"]:] = True
        ch = ndimage.binary_closing(ndimage.binary_opening(ch, iterations=2), iterations=4)
        wo = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(ch, iterations=3).astype(np.float32), 2.0), 0, 1)
        wo = np.maximum(wo, vert)
        # 12/7 原画くらべ（tools/check/check_orig.py）：こはるの服で、あごの線が服の絵の線（Codex が描きなおした線・1 点ずれ・うすい）になり、
        # 首よこの四角のふち（x=866）であごの線に段ができた・あごの下の線もずれた。顔は服で変わらない
        # → keep_face の行より上の、人の層の顔（いちばん大きい肌のかたまり）とそのりんかく 2 点は人の層（原画）のまま。フードがなくなった顔のよこ（unmix の 1 つめの四角）は別（線を引く）
        prot_face = np.zeros(pm.shape, bool)
        if O.get("keep_face"):
            kf = O["keep_face"]
            Rq, Gq, Bq = person_rgb[..., 0], person_rgb[..., 1], person_rgb[..., 2]
            sq = (pm > 0.5) & (Rq > 190) & (Rq - Bq > 25) & (Gq > 130) & (Rq - Gq > 8) & (Rq - Gq < 75) & (Gq - Bq > 5) & (yy < kf)
            lab_q, n_q = ndimage.label(sq)
            if n_q:
                face_q = lab_q == (1 + int(np.argmax(ndimage.sum(sq, lab_q, index=np.arange(1, n_q + 1)))))
                lum_q = 0.3 * Rq + 0.59 * Gq + 0.11 * Bq  # りんかくの線（暗い所）は 2 点まで・線の外の明るい所（前の服・首）は 1 点だけ（服の上に前の色のふちが出ない）
                prot_face = (ndimage.binary_dilation(face_q, iterations=1) | (ndimage.binary_dilation(face_q, iterations=2) & (lum_q < 150))) & (yy < kf + 2)
                Ub = (O.get("unmix") or {}).get("boxes") or ([{"rows": O["unmix"]["rows"], "x": O["unmix"]["x"]}] if O.get("unmix") else [])
                if Ub:  # 1つめの四角（顔のよこ）だけは別
                    prot_face[Ub[0]["rows"][0]:Ub[0]["rows"][1], Ub[0]["x"][0]:Ub[0]["x"][1]] = False
            wo = wo * ~prot_face
        # 12/3 しょーくん「髪の左下の跳ねてる所が緑」：below より下の毛先も服の絵だったので、緑の背景が毛先に残っていた。
        # 毛先は人の層と同じ髪なので、人の層が髪の所（こい茶色・すけない）は人の層の色にする（服の絵の毛先の緑を使わない）
        P = person_rgb
        lum = 0.3 * P[..., 0] + 0.59 * P[..., 1] + 0.11 * P[..., 2]
        gb = O.get("hair_gb", -6)  # 12/6 あおい：青みの髪（G−B −6〜−1）は −14 まで髪に（しおり・こはるは −6 のまま）
        hair = (pm > 0.9) & (lum < 140) & (P[..., 0] - P[..., 1] > -6) & (P[..., 0] - P[..., 1] < 45) & (P[..., 1] - P[..., 2] > gb) & (P[..., 1] - P[..., 2] < 40)
        lab, _ = ndimage.label(hair)  # 頭の髪とつながっている所だけ（カーディガンの中の暗いシャツは髪ではない）
        top = np.unique(lab[: O["below"] - band - 20][lab[: O["below"] - band - 20] > 0])
        hair = np.isin(lab, top)
        hair_base = hair.copy()  # いつもの服の人の層の髪（服の絵は見ない・下の keep_tips）
        Q = img  # 服の絵のその点も髪らしい（こい茶色。毛先の緑はゆるす・服の色〔ピンク・青・うすい緑〕はちがう）
        lq = 0.3 * Q[..., 0] + 0.59 * Q[..., 1] + 0.11 * Q[..., 2]
        hair &= (lq < 140) & (Q[..., 0] - Q[..., 1] > -40) & (Q[..., 0] - Q[..., 1] < 45) & (Q[..., 2] < Q[..., 1] + 10) & (Q[..., 2] < Q[..., 0] + 15)
        hair &= (yy >= O["below"] - band) & (om > 0.5)  # 服の絵でも同じ所に髪がある所だけ
        # 12/7 総点検「しおりの夏・部屋着のえりの下に茶色のかけら」：人の層の暗い T シャツ（髪とつながる茶色）と服の絵のえりのかげ（暗い）が
        # どちらも「髪」に入り、T シャツの色が残った → 髪の下の行（hair_rows）より下は髪にしない・服の絵の色が茶色（R−G が hair_qrg より上）の所だけ
        if "hair_rows" in O:
            hair &= yy < O["hair_rows"]
        if "hair_qrg" in O:
            hair &= (Q[..., 0] - Q[..., 1]) > O["hair_qrg"]
        # 服でなくなった大きい所（前の服・フード）：いつもの服の人の中で、服の絵では背景の所（細い毛先はのぞく）。この近くは原画のふちどり・毛先を使わない（フードのふちの線がうすく残った）
        vanished = ndimage.binary_opening((pm > 0.5) & (om < 0.5) & (yy >= O["below"] - band - 20), iterations=3)
        lq0 = 0.3 * img[..., 0] + 0.59 * img[..., 1] + 0.11 * img[..., 2]
        qh = (om > 0.5) & (lq0 < 150) & (img[..., 0] - img[..., 1] > -40) & (img[..., 0] - img[..., 1] < 75) & (img[..., 2] < img[..., 1] + 10) & (img[..., 2] < img[..., 0] + 15)  # 服の絵で髪らしい所
        ureg = np.zeros(pm.shape, bool)
        for Bx in ((O.get("unmix") or {}).get("boxes") or ([{"rows": O["unmix"]["rows"], "x": O["unmix"]["x"]}] if O.get("unmix") else [])):
            ureg[Bx["rows"][0]:Bx["rows"][1], Bx["x"][0]:Bx["x"][1]] = True
        if O.get("keep_tips", False):  # 12/7 ためしてやめた（ふだん off）：原画の毛先のまわりのふちどりが、部屋の日だまりの上で灰色にすけて、細いすじが出た（docs/art-pipeline.md）
            # 12/7 総点検（エージェント）「ほかの服の左下の毛先がうすく灰色」：いつもの服の毛先で、服の絵にない所（服の絵は背景）は、すけていた
            # → 人の層（原画）の毛先のまま（服の絵の服から 2 点・服でなくなった所から 3 点・unmix の四角は入れない）
            tips = hair_base & (yy >= O["below"] - band) & ~ndimage.binary_dilation((om > 0.5) & ~qh, iterations=2) & ~ndimage.binary_dilation(vanished, iterations=3) & ~ureg
            if "hair_rows" in O:
                tips &= yy < O["hair_rows"]
            hair |= tips
        hair = ndimage.binary_opening(hair, iterations=1)
        wh = np.clip(ndimage.gaussian_filter(hair.astype(np.float32), 0.8), 0, 1)
        wo = wo * (1 - wh)
        raw = pm * (1 - wo) + om * wo
        o_in = edge_from_inside(o_fit, om)
        # 12/5 総デバッグ：服の絵は下のふちが人の絵より短いことがある（こはる 790 ↔ 人 811）→ 机のふちまでのすき間から椅子が見えていた。
        # 服の絵の下より下で人の層がある行は、服の絵の下の行を鏡うつしで下へのばす（形は人の層）
        ob = int(np.where((om > 0.5).any(1))[0].max())
        pb = int(np.where((pm > 0.5).any(1))[0].max())
        if pb > ob + 1:
            a0 = ob - 2  # いちばん下のふち（半とうめい）の少し上から
            for r in range(a0 + 1, pb + 1):
                src_r = max(O["below"], 2 * a0 - r)
                fill = (pm[r] > 0.02) & (om[r] < 0.98)
                o_in[r][fill] = o_in[src_r][fill]
                raw[r] = np.maximum(raw[r], pm[r])
        # のこった毛先のまわり（髪から 4px）の、こい緑がかった点は、同じ明るさの髪の色にする（明るい服の色〔夏のブラウスのうすい緑〕はさわらない）
        near = ndimage.binary_dilation(hair, iterations=O.get("tips_near", 4))  # あおいは 9（前の服のえりが髪の下にあって、髪の見分けが切れる所がある）
        lo = 0.3 * o_in[..., 0] + 0.59 * o_in[..., 1] + 0.11 * o_in[..., 2]
        hl = 0.3 * P[hair][:, 0] + 0.59 * P[hair][:, 1] + 0.11 * P[hair][:, 2]
        ratio = (P[hair] / np.maximum(hl, 1)[:, None]).mean(0) if hair.any() else np.array([1.1, 0.95, 0.85])
        lo_cap = 150
        if O.get("strands"):
            # 12/4 こはる：髪が赤みの茶（R−G 34〜68）で上の見分け（R−G 45 まで）に入らない。フードがなくなると細いおくれ毛が緑の背景の上になり、
            # 緑がかった毛先が残った → 人の層で頭の髪とつながった赤茶の所（赤みをゆるく）のまわりも、緑がかった点を髪の色に。服の色（青・グレー・ラベンダー）は緑がかっていないのでさわらない
            loose = (pm > 0.9) & (lum < 150) & (P[..., 0] - P[..., 1] > O.get("loose_rg", 20)) & (P[..., 0] - P[..., 1] < 72) & (P[..., 1] - P[..., 2] > min(0, gb)) & (P[..., 1] - P[..., 2] < 40)
            lb, _ = ndimage.label(loose)
            lt = np.unique(lb[: O["below"] - band - 20][lb[: O["below"] - band - 20] > 0])
            loose = np.isin(lb, lt)
            hair_base |= loose
            near |=ndimage.binary_dilation(loose & (yy >= O["below"] - band), iterations=O.get("tips_near", 4))
            hp = loose & (yy < O["below"] - band)
            if hp.any():
                ratio = (P[hp] / np.maximum(lum[hp], 1)[:, None]).mean(0)
            lo_cap = O.get("strands_lo", 175)
        if "tips_rg" in O:  # 12/6 あおい：青みの髪（R−G 約25・B≧G）は、R−G が小さい（緑・オリーブに寄った）毛先を髪の色に
            k = np.clip((O["tips_rg"] - (o_in[..., 0] - o_in[..., 1])) / 10, 0, 1) * (near & (lo < lo_cap))
        else:
            k = np.clip((o_in[..., 1] - (o_in[..., 0] + o_in[..., 2]) / 2) / 10, 0, 1) * (near & (lo < lo_cap))
        if O.get("strands"):  # 青みのある服（デニムの緑がかった青など）は髪にしない：緑の毛先は G が B よりはっきり大きい
            k *= np.clip((o_in[..., 1] - o_in[..., 2] - O.get("tips_gb", 12)) / 10, 0, 1)
        o_in = o_in * (1 - k[..., None]) + (lo[..., None] * ratio) * k[..., None]
        # 12/7 総点検 2回目「しおりの冬・秋の毛先にうすい緑」：人の層の髪の所は、Codex の人の絵の色（髪の奥に緑がまざったオリーブ色・赤むらさきの点）ではなく
        # いつもの服と同じ KV の色にする（いつもの服は finish の kw で KV の色・ほかの服は below より下で kw が 0 になっていた）
        P_use = person_rgb * (1 - wh[..., None]) + kv * wh[..., None] if O.get("hair_kv", True) else person_rgb
        o_rgb = P_use * (1 - wo[..., None]) + o_in * wo[..., None]
        gone = fline = neckline = None
        if O.get("unmix"):
            # 12/7 しょーくん「こはるの夜の髪の毛の左下」：前の服（フード）の上にあったおくれ毛は、服の絵では背景（緑）の上。
            # 前は「フードの行より上は人の層のまま・髪は人の層の色」だったので、フードがなくなった所に人の層の毛のかけら（不透明）・フードの色のにじみ・
            # フードのまわりのふちどり（部屋の色を焼いた所＝夜にうき出る四角）が残った
            # → この四角の中で、服の絵と人の層がちがう所（背景になった所・毛）は、服の絵の毛（緑を抜いた形と色）をそのまま使い、フードのふちどりも消す
            U = O["unmix"]
            # 四角は1つ（rows・x）か、いくつか（boxes：[{rows, x, hairy}]）。1つめが顔のよこ（あごの線をさがす所）
            # 12/7 総点検 2回目「こはるの右の首よこ」：右は毛を服の絵にすると上の髪がぼけたので、首よこの小さな四角だけ・毛は人の層のまま（hairy: false）
            boxes = U.get("boxes") or [{"rows": U["rows"], "x": U["x"]}]
            reg = np.zeros(pm.shape, bool)
            hreg = np.zeros(pm.shape, bool)
            for Bx in boxes:
                reg[Bx["rows"][0]:Bx["rows"][1], Bx["x"][0]:Bx["x"][1]] = True
                if Bx.get("hairy", True):
                    hreg[Bx["rows"][0]:Bx["rows"][1], Bx["x"][0]:Bx["x"][1]] = True
            r0, r1 = boxes[0]["rows"]
            x0, x1 = boxes[0]["x"]
            # 12/7 総点検：服の絵の毛は、人の層と同じ所に毛があっても服の絵の色で（人の層の色は、KV の首の明るい所が入っていて、夏の毛のすきまが白く光った）
            lum_i = 0.3 * img[..., 0] + 0.59 * img[..., 1] + 0.11 * img[..., 2]
            hairy = hreg & (om > 0.03) & (lum_i < 160) & (img[..., 0] - img[..., 1] > 10)
            # ただし人の層がふつうの髪の色の所は人の層のまま（上の髪から続く毛が四角の上のふちで切れた＝12/7 総点検 2回目「こはるの秋・部屋着の髪に横の段」）
            lum_p = 0.3 * person_rgb[..., 0] + 0.59 * person_rgb[..., 1] + 0.11 * person_rgb[..., 2]
            hairy &= ~((lum_p < 150) & (person_rgb[..., 0] - person_rgb[..., 1] > 10) & (pm > 0.9))
            chU = reg & ((diff > O.get("thresh", 28)) | (np.abs(om - pm) > 0.3) | hairy)
            # 顔（keep_face・下の wo の所）は、この四角の中でも人の層のまま
            prot = prot_face & reg
            chU &= ~prot
            chU = ndimage.binary_closing(chU, iterations=2)
            wu = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(chU, iterations=2).astype(np.float32), 1.2), 0, 1) * reg * ~prot
            raw = raw * (1 - wu) + om * wu
            # 服の絵に残ったフードの中のかげ（緑がかったオリーブ色のかたまり・夏）は背景にする（毛は残す）
            ol = reg & (om > 0.03) & (img[..., 1] >= img[..., 0] - 5) & (img[..., 1] > img[..., 2] + 20) & (lum_i < 170)
            yy2, xx2 = np.mgrid[-2:3, -2:3]
            ob = ndimage.binary_opening(ol & (om > 0.5), structure=(xx2 * xx2 + yy2 * yy2) <= 4)
            lab_o, n_o = ndimage.label(ob)
            if n_o:
                sz_o = np.bincount(lab_o.ravel()); sz_o[0] = 0
                patch = ndimage.binary_fill_holes(ndimage.binary_dilation(np.isin(lab_o, np.nonzero(sz_o >= U.get("shade_px", 100))[0]), iterations=2))
                patch &= reg & ~((img[..., 0] - img[..., 1] > 20) & (lum_i < 150))
                raw = raw * (1 - np.clip(ndimage.gaussian_filter(patch.astype(np.float32), 0.7) * 1.4, 0, 1))
            o_rgb = o_rgb * (1 - wu[..., None]) + o_in * wu[..., None]
            # 細い毛（2〜4点）は、内側の色でぬる edge_from_inside だと、内側がなくて遠くの色（顔・服）になり、緑のにじみも残った
            # → 細い所は、服の絵の色から緑の背景を取りのぞき（すけ具合 om で割る）、明るさはそのまま髪の色の割合にする
            big = ndimage.binary_opening(om > 0.5, iterations=U.get("thin", 6))
            thin = reg & (om > 0.03) & ~ndimage.binary_dilation(big, iterations=1)
            tw = np.clip(ndimage.gaussian_filter(thin.astype(np.float32), 0.8) * 1.6, 0, 1) * wu
            green = np.array([0, 255, 0], np.float32)
            un = np.clip((img - (1 - om[..., None]) * green) / np.maximum(om, 0.25)[..., None], 0, 255)
            lu = 0.3 * un[..., 0] + 0.59 * un[..., 1] + 0.11 * un[..., 2]
            hairc = np.clip(lu[..., None] * ratio * U.get("gain", 1.0), 0, 255)
            # 太めの毛の束のふちに残った緑（緑抜きでは不透明あつかいの所）も、毛の近くなら髪の色に
            hl_ = (lu < 165) & (un[..., 0] - un[..., 1] > 15) & (un[..., 1] - un[..., 2] > -5)
            gr_ = (un[..., 1] >= un[..., 0] - 5) & (om > 0.03)
            nearh = ndimage.binary_dilation(thin | (hl_ & reg & (om > 0.03)), iterations=2)
            fw = np.clip(ndimage.gaussian_filter((reg & gr_ & nearh).astype(np.float32), 0.6) * 1.5, 0, 1) * wu
            tw = np.maximum(tw, fw) * (lu < U.get("thin_lum", 175))  # 明るい細い所（服のえり先など）は毛の色にしない
            # とてもうすい細い毛（すけ具合 0.3 より下）は、灰色の点線に見えたので消す（12/7 総点検 2回目「あごと髪のあいだの灰色の切れはし」）
            faint = thin & (om < U.get("faint", 0.3))
            raw = raw * (1 - np.clip(ndimage.gaussian_filter(faint.astype(np.float32), 0.5) * 1.3, 0, 1) * reg)
            # えり先などの白い所に残った緑のにじみ（緑を抜くとむらさきに見える）は、もっと内側の服の色に（12/7 総点検 2回目）
            lav = reg & (om > 0.03) & (img[..., 2] > img[..., 1] + 6) & (img[..., 0] > img[..., 1] + 6) & (lum_i > 140)
            lav &= ndimage.binary_dilation(om < 0.9, iterations=3)
            if lav.any():  # 内側もむらさきがかっていたので、明るさはそのまま白っぽい青に（シャツのえりの色）
                lum_l = (0.3 * o_rgb[..., 0] + 0.59 * o_rgb[..., 1] + 0.11 * o_rgb[..., 2])[..., None]
                o_rgb = np.where(lav[..., None], np.clip(lum_l * np.array([0.96, 0.99, 1.06]), 0, 255), o_rgb)
            o_rgb = o_rgb * (1 - tw[..., None]) + hairc * tw[..., None]
            # 12/7 しょーくん「こはるの頬の左下がなんか白い」「あご尖ってた？」：服の絵は、フードがあった所のあごに、りんかくの線がほとんどない
            # （肌のふちが半分すけて、日の当たる壁の前で白い帯に見え、あごの線が右だけになった）
            # → 服の絵の顔（鼻からつながる肌）が背景に出るふちに、人の層のりんかくと同じ色の線（1 点＋ぼかし）を引く。ふちの半分すけた肌は線にする
            if U.get("line", True):
                def skin_of(A, m):
                    Rr, Gg, Bb = A[..., 0], A[..., 1], A[..., 2]
                    return (m > 0.5) & (Rr > 190) & (Rr - Bb > 25) & (Gg > 130) & (Rr - Gg > 8) & (Rr - Gg < 75) & (Gg - Bb > 5)
                fs = skin_of(img, om)
                lab_f, _ = ndimage.label(fs)
                fr = np.zeros(pm.shape, bool); fr[max(0, r0 - 120):r1, x0:x1 + 60] = True
                ids_f, cnt_f = np.unique(lab_f[fr & fs], return_counts=True)
                ids_f, cnt_f = ids_f[ids_f > 0], cnt_f[ids_f > 0]
                if len(ids_f):
                    F = ndimage.binary_fill_holes(lab_f == ids_f[np.argmax(cnt_f)])
                    Fs = ndimage.gaussian_filter(ndimage.binary_closing(F, iterations=2).astype(np.float32), 1.6)  # ふちをなめらかに
                    F = Fs > 0.5
                    # 点より細かい距離（ぼかした形の 0.5 の線から）：線が点の階段にならない（12/7 総点検：拡大すると階段に見えた）
                    gy_, gx_ = np.gradient(Fs)
                    dsub = (0.5 - Fs) / np.maximum(np.hypot(gx_, gy_), 1e-3)
                    dout = np.where(np.abs(dsub) < 3, dsub, np.where(F, -ndimage.distance_transform_edt(F), ndimage.distance_transform_edt(~F)))
                    # 線の色：人の層の顔のりんかく（四角の外の、顔のすぐ外の暗い点）のまん中の色
                    Fb = ndimage.binary_fill_holes(skin_of(person_rgb, pm) & ndimage.binary_dilation(F, iterations=4))
                    rb = ndimage.binary_dilation(Fb, iterations=1) & ~Fb & ~reg & (lum < 140) & (pm > 0.9)
                    lc = np.median(person_rgb[rb], 0) if rb.sum() > 20 else np.array([125.0, 68.0, 50.0])
                    expo = ndimage.binary_dilation(raw < 0.5, iterations=3) & reg  # 背景になった所（オリーブ色のかげを消した所もふくむ＝夏のあご）
                    M = (dout > -0.6) & (dout <= 3.5) & expo
                    la = np.clip(1.4 - np.abs(dout - 0.9) * 1.2, 0, 1) * M
                    E0 = F & expo  # 顔の肌は線までしっかり（ぼかしで半分すけた肌を残さない）。顔の内がわの線のぶんは色だけ線に
                    # 足す窓の光（window_light）も、このあごのふちにはのせない（白いふちに見えた。フードのときは光っていなかった所）
                    din = ndimage.distance_transform_edt(F)
                    nl = np.clip(ndimage.gaussian_filter((((din <= 16) & F) | M).astype(np.float32) * expo, 2.0) * 1.3, 0, 1)
                    # 首の肌のふち（顔ではない肌が背景に出る所）は、ぼかしたあとで少しなめらかに（点の階段に見えた＝12/7 総点検 2回目）
                    nk = reg & ndimage.binary_dilation(skin_of(img, om) & ~ndimage.binary_dilation(F, iterations=3), iterations=2) & ndimage.binary_dilation(raw < 0.5, iterations=2)
                    M &= ~prot; E0 &= ~prot; nk &= ~prot; la = la * ~prot; nl = nl * ~prot  # 首よこの四角の顔のふちには線を引かない（人の層の線のまま）
                    fline = (M, la, E0, lc, nl, nk)
            # 首の肌のふちの線は、人の層の線（同じ首の絵・フードの前にあった細い線）を 1 点だけ残す（12/7 総点検 2回目「こはるの右の首よこ」：
            # 服の絵の線は点々・線を引きなおすと首の形のでこぼこでくねくねになった）
            Rp, Gp, Bp = person_rgb[..., 0], person_rgb[..., 1], person_rgb[..., 2]
            sp = (pm > 0.5) & (Rp > 190) & (Rp - Bp > 25) & (Gp > 130) & (Rp - Gp > 8) & (Rp - Gp < 75) & (Gp - Bp > 5)
            lab_p, _ = ndimage.label(sp)
            nreg = reg & ~hreg  # 首の線は首よこの四角（hairy: false）だけ（顔のよこの四角では、人の層のフードの内がわの明るい所が肌に入り、白いかたまりが出た）
            ids_p = np.unique(lab_p[nreg & sp])
            big_p = [i for i in ids_p if i > 0 and np.sum(lab_p == i) >= 150]
            if big_p and U.get("neckline", True):  # 12/7 原画くらべ：首よこの線を引くと、あごの線が四角のふち（x=866）で段になった → こはるは引かない（服の絵のまま）
                # 人の層の首の形（描いた線どおりでなめらか）のふちに、点より細かい距離で線を引く（暗い点だけ残すと点線に見えた）
                Fp = ndimage.binary_fill_holes(np.isin(lab_p, big_p))
                Fps = ndimage.gaussian_filter(ndimage.binary_closing(Fp, iterations=2).astype(np.float32), 1.2)
                gyp, gxp = np.gradient(Fps)
                dp = (0.5 - Fps) / np.maximum(np.hypot(gxp, gyp), 1e-3)
                rb_p = ndimage.binary_dilation(Fp, iterations=1) & ~Fp & (lum_p < 120) & (pm > 0.9)
                lc_p = np.median(person_rgb[rb_p], 0) if rb_p.sum() > 20 else np.array([125.0, 68.0, 50.0])
                expN = ndimage.binary_dilation(raw < 0.5, iterations=3) & nreg
                lineN = expN & (dp > -0.6) & (dp < 3)
                laN = np.clip(1.4 - np.abs(dp - 0.9) * 1.2, 0, 1) * lineN
                inN = expN & (dp <= 0.3) & (dp > -6)  # 首の内がわは、ぼかしたあともすけさせない（線と肌のあいだに白いすきまが出た）
                neckline = (inN, lineN, laN, lc_p)
            # 消えたフードのまわりのふちどり（人の層では人・服の絵では背景の所と、そのまわり out＋feather 点）
            g0 = reg & (pm > 0.5) & (om < 0.5)
            gone = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(g0, iterations=(HL["out"] + HL["feather"]) if HL else 18).astype(np.float32), 2.0), 0, 1)
        o_a = soften(raw, grow=0, blur=0.8)
        if neckline is not None:  # 首の線（上の unmix）：ぼかしたあとに置く（点線にならない）
            inN, lineN, laN, lc_p = neckline
            o_rgb = np.where((inN & (o_a < 0.9))[..., None], person_rgb, o_rgb)
            o_a = np.where(inN, 1.0, o_a)
            o_rgb = np.where(lineN[..., None], (o_rgb * (o_a * (1 - laN))[..., None] + lc_p * laN[..., None]) / np.maximum(o_a * (1 - laN) + laN, 1e-3)[..., None], o_rgb)
            o_a = np.where(lineN, np.maximum(o_a, laN), o_a)
        if fline is not None:  # あごの線（上の unmix）：ぼかしたあとに置く（線がうすくならない）。肌色のふちは線に・毛（暗い所）は残して線を下に
            M, la, E0, lc, _, nk = fline
            o_a = np.where(nk, np.clip(ndimage.gaussian_filter(o_a, 1.0), 0, 1), o_a)
            inn = M & E0  # 顔の内がわ（線のふち）：すけさせず色だけ線に
            o_rgb = np.where(inn[..., None], o_rgb * (1 - la[..., None]) + lc * la[..., None], o_rgb)
            M = M & ~E0
            lum_o = 0.3 * o_rgb[..., 0] + 0.59 * o_rgb[..., 1] + 0.11 * o_rgb[..., 2]
            sk = M & (lum_o > 150)
            dk = M & ~sk
            o_a = np.where(sk, la, o_a)
            o_rgb = np.where(sk[..., None], lc, o_rgb)
            na = np.maximum(o_a, la)
            o_rgb = np.where(dk[..., None], (o_rgb * o_a[..., None] + lc * (la * (1 - o_a))[..., None]) / np.maximum(na, 1e-3)[..., None], o_rgb)
            o_a = np.where(dk, na, o_a)
            o_a = np.where(E0, 1.0, o_a)
        o_rgb = mirror_bottom(o_rgb, o_a, o_rgb, rows=5)
        # 12/7 しょーくん「ほかの服の毛先」・関門「すき間 0.58」：服で変わる行（rows）より下はふちどりをしないので、毛先は服の絵の形のまま・
        # 毛先のすき間は（halo の holes も行で切れて）すけていた。顔（keep_face）と同じく毛先は服で変わらない
        # → 毛先のまわりで、いつもの服でも服の絵でも背景の所（人の外・服の外）は、行より下でも原画のふちどり（毛先・すき間）のまま。
        #    いちばん近い人の点が「どちらの絵でも髪」の所だけ（前の服〔フード〕のふちの色が出ないように）。服の絵の服・いつもの服の髪でない所から 3 点は入れない
        rows_o = O["below"] - band - 10
        keep_o = None
        if HL and O.get("keep_tips", False):
            low = yy >= rows_o - 12
            _, nidx = ndimage.distance_transform_edt(~(pm > 0.5), return_indices=True)
            near_hair = ndimage.binary_dilation(hair_base & qh, iterations=4)[nidx[0], nidx[1]]
            body0 = (pm > 0.5) & low & ~ndimage.binary_dilation(hair_base, iterations=4)
            body1 = (om > 0.5) & ~ndimage.binary_dilation(hair_base, iterations=1) & low
            ok = ((d_out <= HL["out"] + HL["feather"] + 1) & (pm < 0.5) & (om < 0.5) & low & near_hair
                  & ~ndimage.binary_dilation(body0, iterations=3) & ~ndimage.binary_dilation(body1, iterations=3)
                  & ~ndimage.binary_dilation(vanished, iterations=4) & ~ureg)
            if gone is not None:
                ok &= gone < 0.5
            keep_o = np.clip(ndimage.gaussian_filter(ok.astype(np.float32), 1.2) * 1.3, 0, 1)
        finish(O["id"], o_rgb, o_a, rows=rows_o, gone=gone, nolight=fline[4] if fline is not None else None, keep=keep_o)

    # 机の手前：人の層の下のふち（机のふち）の少し上から下
    desk_y = int(person_bottom) - cfg["desk"]["above_person_bottom"]
    da = np.zeros(ra.shape, np.float32)
    da[desk_y:] = 1.0
    # 机のふち（12/2 しょーくん「人物と机の境界線に隙間」）：部屋の絵の机のふちには、人のうしろの椅子の柄が入っている
    # → 人の幅の机の手前のいちばん上の帯を、KV の「机のふちの暗い線」にする（KV でマグにかくれていた所は、左どなりのふち）。下へなめらかに部屋の絵へ
    # すそは入れない（人の層の下のふちをすけさせない＝上の hard）
    S = cfg["desk"].get("seam", {"rows": 6, "blend": 3, "pad": 30})
    px = np.where(pa0.max(0) > 0.01)[0]
    x0, x1 = max(0, px.min() - S["pad"]), min(kv.shape[1], px.max() + 1 + S["pad"])
    wseam = np.zeros(ra.shape, np.float32)
    for i in range(S["rows"] + S["blend"]):
        wseam[desk_y + i, x0:x1] = 1.0 if i < S["rows"] else 1 - (i - S["rows"] + 1) / (S["blend"] + 1)
    ramp = np.ones(x1 - x0, np.float32)  # 帯の左右のはしは、外の机へなめらかに
    k = min(S["pad"], (x1 - x0) // 2)
    ramp[:k] = np.linspace(0, 1, k); ramp[-k:] = np.linspace(1, 0, k)
    wseam[:, x0:x1] *= ramp
    edge = kv.copy()
    for y in range(desk_y, desk_y + S["rows"] + S["blend"]):
        ref = None
        for x in range(x0, x1):
            if hidden[y, x]:
                if ref is not None:
                    edge[y, x] = kv[y, ref]
            else:
                ref = x
    w3 = wseam[..., None]
    save(cfg["desk"]["id"], room_c * (1 - w3) + edge * w3, da, layers)
    glass_alphas = [ra]
    # 机の手前のくもり：くもりの部屋の絵から。机のふちの帯は KV に「くもり ÷ 昼」の色の比をかける（夜と同じやり方）
    for v, vc, va in room_vars:
        if v.get("desk"):
            body = (slice(desk_y + 12, desk_y + 60), slice(x0, x1))
            ratio = vc[body].mean((0, 1)) / (room_c[body].mean((0, 1)) + 1e-3)
            save(v["desk"], vc * (1 - w3) + edge * ratio * w3, da, layers)
        glass_alphas.append(va)

    # 夜：部屋・机の手前・窓の外は夜の絵
    if rn_c is not None:
        save(rn_cfg["id"], rn_c, rna, layers, crop=False)
        # 夜の帯：KV の机のふちに「夜の机 ÷ 昼の机」の色の比をかける
        body = (slice(desk_y + 12, desk_y + 60), slice(x0, x1))
        ratio = rn_c[body].mean((0, 1)) / (room_c[body].mean((0, 1)) + 1e-3)
        save(cfg["desk"]["night"], rn_c * (1 - w3) + edge * ratio * w3, da, layers)
        glass_alphas.append(rna)
    if wn is not None:
        win_saves.append((wn_cfg["id"], wn))

    # 小物の夜：夜の色をのせる
    for p, rgb, a in props:
        if p.get("night"):
            save(p["night"]["id"], rgb * tint(p["night"]["tint"]), a, layers)

    # 顔の差分：目と口の形のまわりだけ。輪郭・髪・耳・鼻・眉は KV のまま。目のまわりの KV の髪の束は上に残す
    F = cfg.get("face")
    if F:
        eyes = [F["eyes"]["left"], F["eyes"]["right"]]

        def shapes(name):
            if isinstance(name, list):  # いくつかの形を1枚に（目と頬など）
                return [r for n in name for r in shapes(n)]
            s = F["shapes"][name]
            dy = s.get("dy", 0)  # はしを結ぶ線を下へずらす（頬＝目の下）
            if s["on"] == "mouth":
                return [lid_shape(kv.shape, F["mouth"], s["pad"], s["up"], s["down"])]
            return [lid_shape(kv.shape, [[x, y + pick(dy, i)] for x, y in c], pick(s["pad"], i), pick(s["up"], i), pick(s["down"], i))
                    for i, c in enumerate(eyes)]

        kv_eyes = np.maximum.reduce(shapes("eyes_inside"))  # KV の目の中（ここは髪の束として残さない）
        # 12/9 20:17 しょーくん「髪の毛の部分に残ってることない？」：原画の開いた目の線（上のまつげ・二重の線・目じりのはね）が、
        #   形の外や髪のすきまに残っていた → 原画で暗く、閉じた目の絵（ink_refs）ではどれも明るい所＝原画の目の線（kv_ink）として、
        #   どの表情でも元の絵でぬりかえる。さがすのは face.eye_zone の中だけ
        kv_ink = kv_ink_soft = None
        if F.get("eye_zone"):
            from lib import load as _load, warp as _warp
            zone = np.maximum.reduce(shapes(F["eye_zone"])) > 0.05
            Lk = kv.mean(2)
            skin_l = np.median(Lk[zone & (Lk > 175)])
            ink = zone & (Lk < skin_l - 35)
            for part in F["parts"]:
                if part["id"] not in F.get("ink_refs", []):
                    continue
                Mr, tr = np.eye(2), part.get("shift", (0.0, 0.0))
                if "eyes_in_src" in part:
                    Mr, tr = similarity(part["eyes_in_src"]["left"] + part["eyes_in_src"]["right"], eyes[0] + eyes[1])
                ink &= _warp(_load(part["src"]), Mr, np.asarray(tr, float)).mean(2) > skin_l - 25
            lab_i, n_i = ndimage.label(ink, structure=np.ones((3, 3)))
            if n_i:
                sz = ndimage.sum(ink, lab_i, range(1, n_i + 1))
                ink = np.isin(lab_i, 1 + np.nonzero(sz >= 4)[0])
            kv_ink = ndimage.binary_dilation(ink, iterations=2)
            kv_ink_soft = np.clip(ndimage.gaussian_filter(kv_ink.astype(np.float32), 0.8) * 1.5, 0, 1)
            print(f"原画の目の線 {int(ink.sum())} 点")
        night = tint(R["night"]["tint"]) if R.get("night") else None  # 差分の夜の版にも人と同じ色
        for part in F["parts"]:
            if not has(part["src"]):
                continue
            names = part["shape"] if isinstance(part["shape"], list) else [part["shape"]]
            regions = shapes([n for n in names if not F["shapes"][n].get("tint")])
            tints = shapes([n for n in names if F["shapes"][n].get("tint")])  # 頬の赤み：色の変わり方だけ
            on_eyes = any(F["shapes"][n]["on"] == "eyes" for n in names)
            M, t = np.eye(2), part.get("shift", (0.0, 0.0))
            if "eyes_in_src" in part:  # 目じり・目がしらが KV と重なるようにうつす（相似変換）
                src_pts = part["eyes_in_src"]["left"] + part["eyes_in_src"]["right"]
                M, t = similarity(src_pts, eyes[0] + eyes[1])
            # 目の中（髪の束として残さない所）：閉じた笑い目は KV の上のまつげも消す（no_hair_in＝もっと大きい形の名前）
            inside = np.maximum.reduce(shapes(part["no_hair_in"])) if "no_hair_in" in part else kv_eyes
            hair = hair_near(kv, np.maximum.reduce(regions) > 0.001, inside) if on_eyes and part.get("keep_hair", True) else None
            core = np.maximum.reduce(shapes(part["eye_core"])) if "eye_core" in part else None  # 目とまつげの所（この外の元の絵の前髪は使わない）
            force = None
            if on_eyes and kv_ink is not None:  # 原画の目の線（ink）は、どの表情でも元の絵でぬりかえる（髪の束として残さない）
                regions = list(regions) + [kv_ink_soft]
                force = kv_ink_soft
                if hair is not None:
                    hair = hair_near(kv, np.maximum.reduce(regions) > 0.001, np.maximum(inside, kv_ink_soft))
            feature_patch(kv, layers, part["src"], part["id"], regions, M, t, keep_hair=hair, specks=part.get("specks", ()), night=night,
                          tint_regions=tints, eye_core=core, sharp=R.get("sharp"),
                          fit_skip=kv_eyes if part.get("fit") == "around" else None, force=force)

        # 12/9 しょーくん「背景をぶつぎってない？」：目のまわりの差分が顔の外（ほほの横＝原画ではフードや髪・ほかの服では部屋）までぬっていて、
        # ほかの服の上で四角く切れて見えた → 差分（昼と夜）は原画の顔の中（肌のかたまり＋りんかく 2 点）だけにする
        import hair_base
        from PIL import Image as _Im
        fm = hair_base.kv_face_mask(person_rgb, pm, seeds=eyes[0] + eyes[1] + F["mouth"])
        # 目と口の形（頬の赤みの形はのぞく）は、肌のかたまりからはみ出しても入れる（目じりが顔のふちにかかるキャラ＝こはるの左目）
        own = [n for part in F["parts"] for n in (part["shape"] if isinstance(part["shape"], list) else [part["shape"]]) if not F["shapes"][n].get("tint")]
        if F.get("eye_zone"):
            own.append(F["eye_zone"])
        if own:
            fm |= np.maximum.reduce(shapes(sorted(set(own)))) > 0.3
        fm_s = np.clip(ndimage.gaussian_filter(fm.astype(np.float32), 0.8), 0, 1)
        for part in F["parts"]:
            for k in (part["id"], part["id"] + "_NIGHT"):
                if k not in layers:
                    continue
                x0, y0, w0, h0 = layers[k]["anchor"]
                fpath = OUT / layers[k]["file"]
                arr = np.asarray(_Im.open(fpath).convert("RGBA")).astype(np.float32)
                arr[..., 3] *= fm_s[y0:y0 + h0, x0:x0 + w0]
                _Im.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGBA").save(fpath)
        print(f"顔の差分は顔の中だけ（{int(fm.sum())} 点）")

    # 12/8 ほかの服の髪は、いつもの服の人の層（原画）のまま（tools/art/hair_base.py・art.json の hair_from_base）
    if cfg.get("hair_from_base"):
        import hair_base
        look = json.loads((Path(cfg_path).parent / "look.json").read_text(encoding="utf-8"))
        kf = next((O["keep_face"] for O in cfg.get("outfits", []) if O.get("keep_face")), look["keep"][3])
        hair_base.apply(cfg, layers, R["id"], person_src, pm, load_room(cfg["room"]["src"]), look["keep"], kf)
    # 12/9 しょーくん「呼吸のときにペンタブとかも胎動してしまうくない？」：手と持ち物の行（art.json の breath_line より下）は、
    #   呼吸しない層 <ID>_LOW に分ける（夜・光のふち・うしろも同じ名前の _LOW_<…>）。呼吸する入れ物はその行を中心にのび、その行で切る（src/wardrobe.js）
    line = cfg.get("breath_line")
    if line:
        from PIL import Image as _ImL
        for id_ in [R["id"]] + [O["id"] for O in cfg.get("outfits", [])]:
            for suf in ("", "_NIGHT", "_RIM", "_BACK", "_BACKN"):
                k = id_ + suf
                if k not in layers:
                    continue
                x0, y0, w0, h0 = layers[k]["anchor"]
                r = int(line) - y0 - 1  # 1 行重ねる
                if r <= 0 or r >= h0:
                    continue
                arr = np.asarray(_ImL.open(OUT / layers[k]["file"]).convert("RGBA"))
                kk = id_ + "_LOW" + suf
                _ImL.fromarray(np.ascontiguousarray(arr[r:]), "RGBA").save(OUT / f"{kk}.png", optimize=True)
                layers[kk] = {"file": f"{kk}.png", "anchor": [int(x0), int(y0 + r), int(w0), int(h0 - r)]}
        print(f"手と持ち物の行（{line} 行より下）は呼吸しない層 _LOW に")
    G = glass_box(*glass_alphas)
    for id_, rgb in win_saves:  # 窓の外（春・季節・くもり・雪・夜）：ガラスの外わくだけ
        save(id_, rgb.astype(np.float32), np.ones(ra.shape, np.float32), layers, box=G)
    # layers.json は全キャラで1つ（12/3 こはる・あおい）：前のキャラの層はのこして、このキャラの層を足す・入れかえる。
    # 場面ごとの値（ガラスの外わく・机の行）は scenes.<キャラ> に。しおり（ch01）は前と同じ上の段にも書く（道具とビルドがそのまま読める）
    char = Path(cfg_path).parent.name
    old = json.loads((OUT / "layers.json").read_text(encoding="utf-8")) if (OUT / "layers.json").exists() else {}
    here = {"base_size": [kv.shape[1], kv.shape[0]], "from": f"art/source（Codex の絵）・色は {cfg['kv']}", "desk_y": desk_y, "glass": G}
    meta = {k: v for k, v in old.items() if k not in ("layers", "scenes")}
    if char == "ch01" or not meta:
        meta.update(here)
    meta["scenes"] = {**old.get("scenes", {}), char: here}
    meta["layers"] = {**old.get("layers", {}), **layers}
    (OUT / "layers.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    match_eyes(layers, cfg)  # 服ごとの目の差分の色を、できあがった服の層にそろえる（12/10）
    export_web(layers, cfg.get("web", {}))
    pack_sheets(layers, cfg)  # 服ごとの目の差分は服ごとに1枚に（tools/art/own_eyes.py）
    # 12/7 原画くらべ：しおりの人の層の四角が変わったのに、動きの地図（make_person_flex）が前の大きさのままだった → 大きさがちがえば知らせる
    flex = json.loads((Path(cfg_path).parent / "scene.json").read_text(encoding="utf-8")).get("motion", {}).get("flex")
    if flex and (ROOT / flex).exists():
        from PIL import Image
        fw, fh = Image.open(ROOT / flex).size
        _, _, pw, ph = layers[R["id"]]["anchor"]
        if (fw, fh) != (pw, ph):
            print(f"！ 動きの地図 {flex} が {fw}x{fh}・人の層は {pw}x{ph} → python3 tools/art/make_person_flex.py {cfg_path}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "chars" / "ch01" / "art.json")
