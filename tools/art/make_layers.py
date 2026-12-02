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
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

from lib import (OUT, ROOT, SRC, despill, edge_from_inside, export_web, feature_patch, fit_color, glass_box, hair_near, mirror_bottom, extract_strands, crisp,
                 lid_shape, load, match_stats, matte, night_factor, night_person, prop_shadow, save, similarity, soften)


def pick(v, i):
    """左目・右目でちがう値は [左, 右]、同じなら1つの数"""
    return v[i] if isinstance(v, list) else v


def main(cfg_path):
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    kv = load(cfg["kv"])
    layers = {}
    has = lambda name: (SRC / f"{name}.png").exists()  # まだ届いていない絵はとばす

    def tint(name):
        t = cfg["tints"][name]
        span = layers[cfg[t["span"]]["id"]]["anchor"] if t.get("span") else None
        return night_factor(kv.shape[1], t, span)

    # 小物：形は Codex、色は KV。動かすので、ふちの色は内側から広げて机の色を残さない。影は KV と部屋の明るさの比から
    room_l = load(cfg["room"]["src"]).mean(2)
    prop_alpha = np.zeros(kv.shape[:2], np.float32)
    props = []
    for p in cfg.get("props", []):
        raw = matte(load(p["src"]))
        a = soften(raw, grow=0, blur=0.8)
        rgb = edge_from_inside(kv, raw)
        save(p["id"], rgb, a, layers)
        if "shadow" in p:
            dark, shadow = prop_shadow(kv, room_l, raw, layers[p["id"]]["anchor"], p["shadow"]["color"])
            save(p["shadow"]["id"], dark, shadow, layers)
        prop_alpha = np.maximum(prop_alpha, a)
        props.append((p, rgb, a))

    # 人：形は Codex、色は KV。KV で小物にかくれていた所（マグのうしろの袖）は、Codex の絵を KV の色に合わせて使う
    # ふちは内側の色を広げる（KV のうしろの椅子や緑が細い線で残らないように）
    R = cfg["person"]
    person = load(R["src"])
    pm = matte(person)
    pa0 = soften(pm, grow=0, blur=0.8)  # 部屋・窓・机はこの形で（承認済みの絵の層は変えない）
    pa = soften(pm, grow=0, blur=R.get("edge_blur", 0.8))  # 人のふちのぼかし（小さいほどくっきり）
    hidden = ndimage.binary_dilation(prop_alpha > 0.01, iterations=6)

    # 部屋：窓ガラスを透明に。消していない所で KV の色に合わせる
    room = load(cfg["room"]["src"])
    ra = soften(matte(room), grow=0, blur=0.6)
    keep = (ra > 0.99) & ~ndimage.binary_dilation(pa0 > 0.01, iterations=12) & ~ndimage.binary_dilation(prop_alpha > 0.01, iterations=40)
    room_c = fit_color(despill(room), kv, keep)
    save(cfg["room"]["id"], room_c, ra, layers, crop=False)

    # 窓の外：ガラスの所（人のうしろ以外）の色を KV に合わせる
    glass = (ra < 0.01) & (pa0 < 0.01)
    win_c = match_stats(load(cfg["window"]["src"]), kv, glass, glass)
    save(cfg["window"]["id"], win_c, np.ones(ra.shape, np.float32), layers, crop=False)

    person_fit = fit_color(despill(person), kv, (pm > 0.99) & ~ndimage.binary_dilation(hidden, iterations=10))
    w = np.clip(ndimage.gaussian_filter(hidden.astype(np.float32), 3), 0, 1)[..., None]
    person_src = kv * (1 - w) + person_fit * w
    person_rgb = edge_from_inside(person_src, pm)
    person_rgb = mirror_bottom(person_rgb, pa0, person_src, rows=5)  # 体の下のふちに縦の筋を出さない（層のいちばん下まで）
    # 原画から毛先を切り出す（12/2 しょーくん「原画ベースのほうが良さそう」「原画から線を切り出して整える」）
    LX = R.get("strands")
    strands = np.zeros(pm.shape, np.float32)
    if LX:
        bg = room_c * ra[..., None] + win_c * (1 - ra[..., None])  # しおりのうしろ（人のいない部屋と窓の外）
        strands, fg = extract_strands(kv, pm, bg, LX)
        use = (strands > pa)[..., None]
        person_rgb = np.where(use, fg, person_rgb)
        pa = np.maximum(pa, strands)
    SH = R.get("sharp")  # くっきり（顔の差分・服も同じ）
    if SH:
        person_rgb = crisp(person_rgb, pa, SH["amount"], SH["sigma"])
    # 人の下のふち（机にかくれる所）はすけさせない（12/2）：すけた所から部屋の絵（人のうしろの椅子）が見えて、人と机のあいだがすき間に見えた
    # すそは人の層に入れる（机の層に入れると、しおりが席をはずしたとき、すそだけ机のふちに残る）
    hard = cfg["desk"].get("harden", 4)
    pa_person = pa.copy()
    bot = int(np.where(pa.max(1) > 0.001)[0].max())
    for y in range(bot - hard + 1, bot + 1):
        pa_person[y] = np.maximum(pa[y], pa[bot - hard])
    _, person_bottom = save(R["id"], person_rgb, pa_person, layers)
    # 窓の光で明るく描かれたふち（髪・服）だけの層：時間で強さと色を変える（12/2「光の加減を状況に合わせてフィルター」・src/bake.js）
    RL = R.get("rim_light")
    if RL:
        save(R["id"] + "_RIM", np.clip(person_rgb - night_person(person_rgb, pa, RL), 0, 255), pa_person, layers)

    # 服（12/2・src/wardrobe.js）：服の所だけ Codex の服の絵（色は顔・髪・手の同じ所で人の層＝KV に合わせる）。
    # 首から上（below より上）は人の層のまま＝服を変えても顔は同じ（表情・瞬きの差分がそのまま重なる）。下は服の絵（手・本も。着がえは席をはずしたときだけなので見えない）
    outfits = []
    base_src = load(R["src"])
    pm_x = np.maximum(pm, strands)  # 切り出した毛先もふくむ人の形
    for O in cfg.get("outfits", []):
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
        ch[O["below"]:] = False
        ch = ndimage.binary_closing(ndimage.binary_opening(ch, iterations=2), iterations=4)
        wo = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(ch, iterations=3).astype(np.float32), 2.0), 0, 1)
        wo = np.maximum(wo, vert)
        raw = pm_x * (1 - wo) + om * wo
        o_fit_e = edge_from_inside(o_fit, om)
        if SH:
            o_fit_e = crisp(o_fit_e, om, SH["amount"], SH["sigma"])
        o_rgb = person_rgb * (1 - wo[..., None]) + o_fit_e * wo[..., None]
        o_a = np.maximum(soften(raw, grow=0, blur=R.get("edge_blur", 0.8)), strands * (1 - wo))
        o_rgb = mirror_bottom(o_rgb, o_a, o_rgb, rows=5)
        o_hard = o_a.copy()
        ob = int(np.where(o_a.max(1) > 0.001)[0].max())
        for y in range(ob - hard + 1, ob + 1):
            o_hard[y] = np.maximum(o_a[y], o_a[ob - hard])
        save(O["id"], o_rgb, o_hard, layers)
        if RL:
            save(O["id"] + "_RIM", np.clip(o_rgb - night_person(o_rgb, o_a, RL), 0, 255), o_hard, layers)
        outfits.append((O, o_rgb, o_a, o_hard))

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

    # 夜：部屋・机の手前・窓の外は夜の絵
    rn_cfg, wn_cfg = cfg["room"].get("night"), cfg["window"].get("night")
    if rn_cfg and has(rn_cfg["src"]):
        rn = load(rn_cfg["src"])
        rna = soften(matte(rn), grow=0, blur=0.6)
        rn_c = despill(rn)
        save(rn_cfg["id"], rn_c, rna, layers, crop=False)
        # 夜の帯：KV の机のふちに「夜の机 ÷ 昼の机」の色の比をかける
        body = (slice(desk_y + 12, desk_y + 60), slice(x0, x1))
        ratio = rn_c[body].mean((0, 1)) / (room_c[body].mean((0, 1)) + 1e-3)
        save(cfg["desk"]["night"], rn_c * (1 - w3) + edge * ratio * w3, da, layers)
        glass_alphas.append(rna)
    if wn_cfg and has(wn_cfg["src"]):
        save(wn_cfg["id"], load(wn_cfg["src"]), np.ones(ra.shape, np.float32), layers, crop=False)

    # 夜の人：明るいふちをおさえて、夜の色を絵にのせる（画面で色を重ねると、半分すけたふちに色がぬられて光る線になる）
    if R.get("night"):
        save(R["night"]["id"], night_person(person_rgb, pa, R["night"]["rim"]) * tint(R["night"]["tint"]), pa_person, layers)
    # 服の夜：人と同じ（明るいふちをおさえて夜の色）
    for O, o_rgb, o_a, o_hard in outfits:
        if R.get("night"):
            save(O["id"] + "_NIGHT", night_person(o_rgb, o_a, R["night"]["rim"]) * tint(R["night"]["tint"]), o_hard, layers)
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
            feature_patch(kv, layers, part["src"], part["id"], regions, M, t, keep_hair=hair, specks=part.get("specks", ()), night=night,
                          tint_regions=tints, eye_core=core, sharp=R.get("sharp"))

    meta = {"base_size": [kv.shape[1], kv.shape[0]], "from": f"art/source（Codex の絵）・色は {cfg['kv']}", "desk_y": desk_y,
            "glass": glass_box(*glass_alphas), "layers": layers}
    (OUT / "layers.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    export_web(layers, cfg.get("web", {}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "chars" / "ch01" / "art.json")
