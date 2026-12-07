"""見た目の点検：届いた絵が、作品の基準（art/standard.json）とキャラの基準（chars/<キャラ>/look.json）にそろっているか。
Codex の絵を組みこむ前・しょーくんに見せる前に通す（12/3 しょーくん「この方法を再現できるように」「シーン別や人別もズレないように」）。

使い方:
  python3 tools/check/check_look.py person <絵> [--char ch02] [--from <元の絵>] [--keep x0,y0,x1,y1]
      人だけの絵（緑の背景）：机の線・頭の高さと大きさ・目の高さ（art.json に目があれば）・光の向きなし・はみ出した細い毛なし・描きこみ・色・残りもの
      --from：同じキャラの編集（服など）。変えない所（--keep。ふだんは look.json の keep＝首から上）が元の絵からずれていないか・keep の外の毛先が元の絵と同じ所にあるか（12/8）
  python3 tools/check/check_look.py scene <絵> --from <元の絵> [--boxes "x0,y0,x1,y1;…"]
      部屋・窓・完成画面（季節・天気・新しいキャラの完成画面）：大きさ・カメラが動いていないか（目印の四角の線が元の絵と重なるか）・色の強さ
  python3 tools/check/check_look.py save <人だけの絵> --char ch02 --name こはる --kv <完成画面>
      しょーくんが OK した人だけの絵から、キャラの基準 chars/<キャラ>/look.json を書く（art.json に目があれば目も）
<絵> は art/source の名前か PNG のパス。結果：✅ 合格・⚠️ 目で見る・❌ 頼みなおし（1つでもあれば終わりのコード 1）。
並べた画像は --out（ふだん <一時フォルダ>/otomo-look）。くわしくは docs/recipe.md
"""
import argparse
import datetime
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "art"))
from lib import SRC, matte  # noqa: E402
from measure import best_shift, font, line_map  # noqa: E402

STD = json.loads((ROOT / "art" / "standard.json").read_text(encoding="utf-8"))
P = STD["person"]
MARK = ["✅", "⚠️ ", "❌"]


def load_any(name):
    p = Path(name)
    if not p.suffix:
        p = SRC / f"{name}.png"
    return np.asarray(Image.open(p).convert("RGB")).astype(np.float32), p.stem


def char_file(char, name):
    p = ROOT / "chars" / char / name
    return json.loads(p.read_text(encoding="utf-8")) if char and p.exists() else None


class Report:
    def __init__(self):
        self.rows = []

    def add(self, what, value, level=0, note=""):
        self.rows.append((level, what, value, note))

    def limit(self, what, v, lim, note="", fmt="{:.2f}"):
        """lim＝[合格, 目で見る]。v が大きいほど悪い"""
        level = 0 if v <= lim[0] else 1 if v <= lim[1] else 2
        self.add(what, fmt.format(v), level, note)

    def show(self):
        for level, what, value, note in self.rows:
            print(f"{MARK[level]} {what}：{value}" + (f"（{note}）" if note else ""))
        worst = max([r[0] for r in self.rows] or [0])
        print({0: "→ 合格", 1: "→ ⚠️ の所を目で見る（並べた画像）", 2: "→ ❌ があるので頼みなおし"}[worst])
        return worst


def to_lab(rgb):
    c = np.asarray(rgb, np.float64) / 255
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def measure_person(a):
    """人だけの絵（緑の背景）を測る。頭＝人のいちばん上から、人の高さの head_part まで"""
    H, W, _ = a.shape
    m = matte(a) > 0.5
    lab, n = ndimage.label(m)
    if n == 0:
        sys.exit("人が見つからない（緑の背景の、人だけの絵？）")
    sizes = ndimage.sum(m, lab, range(1, n + 1))
    big = lab == 1 + int(np.argmax(sizes))
    ys, xs = np.nonzero(big)
    top, bot = int(ys.min()), int(ys.max())
    rows = np.arange(H)[:, None] < top + P["head_part"] * (bot - top)
    head = big & rows
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a.mean(2)
    skin = (r > 170) & (r - b > 25) & (g > 120) & head
    sl, sn = ndimage.label(skin)
    face = sl == 1 + int(np.argmax(ndimage.sum(skin, sl, range(1, sn + 1)))) if sn else skin
    hx, hy = np.nonzero(head)[1], np.nonzero(head)[0]
    cx = float(np.nonzero(face)[1].mean()) if face.any() else float(hx.mean())
    dist = ndimage.distance_transform_edt(big)
    hair = head & ~skin
    outer, inner = hair & (dist <= 3), hair & (dist > 8) & (dist <= 16)
    cols = np.arange(W)[None, :]
    left, right = hair & (dist > 4) & (cols < cx), hair & (dist > 4) & (cols >= cx)
    thin = big & ~ndimage.binary_opening(big, structure=np.ones((7, 7))) & rows
    edge = head & ~ndimage.binary_erosion(big)
    ins = head & (dist > 6)
    hf = np.abs(lum - ndimage.gaussian_filter(lum, 1.5))
    sat = (a.max(2) - a.min(2)) / np.maximum(a.max(2), 1)
    widths = [np.ptp(np.nonzero(big[y])[0]) for y in range(top, int(top + P["head_part"] * (bot - top))) if big[y].any()]
    labs = to_lab(a)
    return {
        "top": top, "bottom": bot, "leftover": int(m.sum() - big.sum()),
        "head_box": [int(hx.min()), top, int(hx.max()) + 1, int(hy.max()) + 1],
        "head_width": int(max(widths)),
        "rim": float(lum[outer].mean() / max(lum[inner].mean(), 1)),
        "bright_edge": float((lum[outer] > np.median(lum[inner]) + 45).mean()),
        "lr": float(abs(lum[right].mean() / max(lum[left].mean(), 1) - 1)),
        "thin_per_edge": float(thin.sum() / max(edge.sum(), 1)),
        "render": {"hf": float(hf[ins].mean()), "sat": float(sat[ins].mean()), "con": float(lum[ins].std())},
        "palette": {"hair": [round(float(v), 1) for v in labs[hair & (dist > 4)].mean(0)],
                    "skin": [round(float(v), 1) for v in labs[face].mean(0)] if face.any() else None},
        "mask": big,
    }


def eyes_of(char):
    art = char_file(char, "art.json")
    if not art or "face" not in art:
        return None
    L, R = art["face"]["eyes"]["left"], art["face"]["eyes"]["right"]
    return {"y": float(np.mean([p[1] for p in L + R])), "span": float(R[1][0] - L[0][0])}


def size(a, rep):
    W, H = STD["canvas"]
    ok = a.shape[:2] == (H, W)
    rep.add("大きさ", f"{a.shape[1]}×{a.shape[0]}", 0 if ok else 1, "" if ok else f"決まりは {W}×{H}。位置を合わせて切ってから組みこむ")


def check_person(a, name, args, rep):
    size(a, rep)
    m = measure_person(a)
    b0, b1 = P["bottom"]
    rep.add("体の下のふち（机の線）", f"{m['bottom']} 行", 0 if b0 <= m["bottom"] <= b1 else 2, f"{b0}〜{b1}・机のふちは {STD['desk_row']} 行")
    rep.limit("緑の中の残りもの", m["leftover"], P["leftover_px"], "点の数。椅子・机・ほかの物が残っていないか", "{:.0f}")
    L = P["light"]
    rep.limit("光の向きなし：髪のふちの明るさ", m["rim"], L["rim"], "外 3px ÷ 内側。窓の光のふちがあると 1.3 より上")
    rep.limit("光の向きなし：光るふちの点", m["bright_edge"], L["bright_edge"], "割合")
    rep.limit("光の向きなし：左右の髪の明るさの差", m["lr"], L["lr"])
    rep.limit("はみ出した細い毛なし", m["thin_per_edge"], P["strays"]["thin_per_edge"], "細い所 ÷ 頭のふち。前の絵は 0.92〜1.02")
    S = P["scale"]
    rep.limit("頭のいちばん上", abs(m["top"] - S["head_top"][0]), S["head_top"][1:], f"{m['top']} 行・基準 {S['head_top'][0]}", "{:.0f}px ずれ")
    rep.limit("頭のはば", abs(m["head_width"] / S["head_width"][0] - 1), S["head_width"][1:], f"{m['head_width']}px・基準 {S['head_width'][0]}", "{:.0%} ちがう")
    eyes = eyes_of(args.char)
    if eyes:
        rep.limit("目の高さ", abs(eyes["y"] - S["eye_y"][0]), S["eye_y"][1:], f"{eyes['y']:.0f} 行・基準 {S['eye_y'][0]:.0f}", "{:.0f}px ずれ")
        rep.limit("目のはば", abs(eyes["span"] / S["eye_span"][0] - 1), S["eye_span"][1:], f"{eyes['span']:.0f}px・基準 {S['eye_span'][0]}", "{:.0%} ちがう")
    else:
        rep.add("目の高さ・はば", "まだ", 0, "art.json に face.eyes を書いたら測れる（measure.py grid）")
    own = char_file(args.char, "look.json")
    ref = own or char_file(STD["ref_char"], "look.json")
    if ref:
        tol = P["render"]["same_char" if own else "other_char"]
        for k, label in (("hf", "細かい線"), ("sat", "色の濃さ"), ("con", "明るさの幅")):
            d = m["render"][k] / ref["render"][k] - 1
            rep.add(f"描きこみ：{label}", f"{d:+.0%}", 0 if abs(d) <= tol else 1, f"{'このキャラの基準' if own else ref['name'] + '（基準のキャラ）'}とくらべて・±{tol:.0%} まで")
    if own:
        for k, label in (("hair", "髪の色"), ("skin", "肌の色")):
            if own["palette"].get(k) and m["palette"].get(k):
                de = float(np.linalg.norm(np.subtract(m["palette"][k], own["palette"][k])))
                rep.limit(label, de, P["palette"]["delta_e"], "ΔE・このキャラの基準とくらべて", "{:.1f}")
    if args.src:
        b, _ = load_any(args.src)
        keep = [int(v) for v in args.keep.split(",")] if args.keep else (own or {}).get("keep")
        if not keep:
            sys.exit("--from には --keep（変えない所の四角）か、look.json の keep がいる")
        x0, y0, x1, y1 = keep
        dx, dy, _ = best_shift(line_map(b), line_map(a), keep, R=6)
        E = STD["same_char_edit"]
        rep.limit("変えない所のずれ", max(abs(dx), abs(dy)), E["shift"], f"{dx:+.2f}, {dy:+.2f}px・{keep}", "{:.2f}px")
        rep.limit("変えない所の色の差", float(np.abs(a - b)[y0:y1, x0:x1].mean()), E["diff"], "0〜255 の平均", "{:.1f}")
        if own and own["palette"].get("hair"):
            r = tips_match(b, a, keep, own["palette"]["hair"])
            rep.add("毛先の重なり（keep の外の髪）", f"{r:.2f}", 0 if r >= TIPS_OK else (1 if r >= TIPS_WARN else 2),
                    f"元の絵と同じ所に毛があるか（1＝同じ）。{TIPS_OK} より下は目で・{TIPS_WARN} より下は頼みなおし")
    return m


# 12/8 しょーくん「やっぱし変わってない」（こはるの冬の左の毛先）：服の絵の毛先が元の絵と別の所に描かれていて、
# ゲームで原画の毛とつなぐ所で切れて見えた。keep（首から上）の外の髪が、元の絵と同じ所にあるかを数で見る
# はかり方：keep のまわり（左右と下に TIPS_PAD 点）の髪の色の所で、細かい明暗（線と毛のすじ）の重なり（正規化した相関）
# 12/8 の数：表情（髪はそのまま）こはる 0.91・いまの服 こはる 冬 0.50 夏 0.65・しおり 冬 0.46 夏 0.63・Codex の描きなおし 0.20・0.24・髪だけ元の絵の合成 0.79
TIPS_PAD, TIPS_OK, TIPS_WARN = 150, 0.8, 0.6


def tips_match(b, a, keep, hair_lab, pad=TIPS_PAD):
    x0, y0, x1, y1 = keep
    box = np.zeros(b.shape[:2], bool)
    box[y0:y1 + pad, max(0, x0 - pad):x1 + pad] = True
    box[y0:y1, x0:x1] = False
    # 髪の色の近く・赤みの強い服（こはるのフード G/R 0.5 前後）は入れない（髪は G/R 0.6 より上）
    hair = [(np.linalg.norm(to_lab(v) - np.array(hair_lab), axis=2) < 18) & (v[..., 1] > 0.56 * v[..., 0]) for v in (b, a)]
    for i, h in enumerate(hair):  # 頭の髪とつながっている所だけ（服の柄やふちの線の点を入れない）
        lab, _ = ndimage.label(h)
        top = np.unique(lab[y0:y1, x0:x1])
        hair[i] = np.isin(lab, top[top > 0])
    m = ndimage.binary_dilation((hair[0] | hair[1]) & box, iterations=2)
    p, q = [(v.mean(2) - ndimage.gaussian_filter(v.mean(2), 3))[m] for v in (b, a)]
    return float((p * q).sum() / max(1e-6, np.sqrt((p * p).sum() * (q * q).sum())))


def panel(rgb, mask=None, scale=0.5):
    im = rgb.copy()
    if mask is not None:  # 緑をうすい灰色に（はみ出した毛が見えるように）
        al = matte(rgb)[..., None]
        im = rgb * al + 228 * (1 - al)
    p = Image.fromarray(np.clip(im, 0, 255).astype(np.uint8))
    return p.resize((int(p.width * scale), int(p.height * scale)), Image.LANCZOS)


def sheet_person(a, name, m, args, out):
    ref_look = char_file(args.char, "look.json") or char_file(STD["ref_char"], "look.json")
    ref_name = ref_look["base"] if ref_look else None
    pairs = [(name, a, m)]
    if ref_name and ref_name != name:
        r, _ = load_any(ref_name)
        pairs.insert(0, (f"基準 {ref_name}", r, measure_person(r)))
    s = 0.5
    W, H = STD["canvas"]
    hb = np.array([p[2]["head_box"] for p in pairs])
    box = (max(0, hb[:, 0].min() - 30), max(0, hb[:, 1].min() - 30), min(W, hb[:, 2].max() + 30), min(H, hb[:, 3].max() + 10))
    cw, ch = box[2] - box[0], box[3] - box[1]
    full_w = int(W * s)
    col_w = max(full_w, cw)
    sheet = Image.new("RGB", (col_w * len(pairs) + 20 * (len(pairs) - 1), int(H * s) + ch + 80), (250, 248, 244))
    d = ImageDraw.Draw(sheet)
    f = font(22)
    eyes = eyes_of(args.char)
    S = P["scale"]
    for i, (label, img, mm) in enumerate(pairs):
        x = i * (col_w + 20)
        d.text((x + 6, 6), label, fill=(40, 40, 40), font=f)
        sheet.paste(panel(img, True, s), (x, 40))
        for row, color in ((STD["desk_row"], (220, 40, 40)), (S["head_top"][0], (40, 90, 220)), (S["eye_y"][0], (40, 160, 80))):
            d.line([(x, 40 + row * s), (x + full_w, 40 + row * s)], fill=color, width=1)
        if eyes and i == len(pairs) - 1:
            d.line([(x, 40 + eyes["y"] * s), (x + full_w, 40 + eyes["y"] * s)], fill=(40, 160, 80), width=3)
        crop = panel(img[box[1]:box[3], box[0]:box[2]], True, 1.0)
        sheet.paste(crop, (x, int(H * s) + 70))
    d.text((6, int(H * s) + 44), "赤＝机のふち・青＝基準の頭の上・緑＝基準の目の高さ（太い線＝このキャラの目）。下は頭のアップ（等倍）", fill=(90, 90, 90), font=font(16))
    path = out / f"{name}.png"
    sheet.save(path)
    return path


def check_scene(a, name, args, rep):
    W, H = STD["canvas"]
    size(a, rep)
    if not args.src:
        sys.exit("scene には --from（くらべる元の絵）がいる")
    b, src_name = load_any(args.src)
    boxes = [[int(v) for v in s.split(",")] for s in args.boxes.split(";")] if args.boxes else STD["camera"]["anchors"]
    K, B = line_map(b), line_map(a)
    shifts = []
    for box in boxes:
        x0, y0, x1, y1 = box
        k, bb = K[y0:y1, x0:x1].ravel(), B[y0:y1, x0:x1].ravel()
        corr = float(np.corrcoef(k, bb)[0, 1]) if k.std() > 0 and bb.std() > 0 else 0.0
        dx, dy, _ = best_shift(K, B, box, R=8)
        shifts.append((box, dx, dy, corr))
        rep.limit(f"カメラ {box}", max(abs(dx), abs(dy)), STD["camera"]["shift"], f"{dx:+.2f}, {dy:+.2f}px・線の重なり {corr:.2f}", "{:.2f}px")
    both = (matte(a) > 0.5) & (matte(b) > 0.5)  # 緑（あとで抜く所・窓ガラス）はくらべない
    la, lb = to_lab(a)[both], to_lab(b)[both]
    rep.add("明るさ（元の絵とくらべて）", f"{la[:, 0].mean() - lb[:, 0].mean():+.1f}", 0, "L の差。季節・時刻で変わってよい")
    ca, cb = np.hypot(la[:, 1], la[:, 2]).mean(), np.hypot(lb[:, 1], lb[:, 2]).mean()
    rep.add("色の濃さ（元の絵とくらべて）", f"{ca / max(cb, 1e-6) - 1:+.0%}", 0 if abs(ca / max(cb, 1e-6) - 1) <= 0.2 else 1, "±20% より大きいと、ほかの絵とならべて浮くかも")
    s = 0.5
    sheet = Image.new("RGB", (int(W * s) * 2 + 20, int(H * s) + 50), (250, 248, 244))
    d = ImageDraw.Draw(sheet)
    for i, (label, img) in enumerate(((f"元 {src_name}", b), (name, a))):
        x = i * (int(W * s) + 20)
        d.text((x + 6, 8), label, fill=(40, 40, 40), font=font(22))
        sheet.paste(panel(img, None, s), (x, 44))
        for box, dx, dy, corr in shifts:
            ok = max(abs(dx), abs(dy)) <= STD["camera"]["shift"][0]
            d.rectangle([x + box[0] * s, 44 + box[1] * s, x + box[2] * s, 44 + box[3] * s], outline=(40, 160, 80) if ok else (220, 40, 40), width=2)
    path = args.out / f"{name}.png"
    sheet.save(path)
    return path


def save_look(a, name, args):
    if not args.char:
        sys.exit("save には --char（例 ch02）がいる")
    m = measure_person(a)
    x0, y0, x1, y1 = m["head_box"]
    look = {
        "about": "このキャラの基準（tools/check/check_look.py save で、しょーくんが OK した人だけの絵から作った）。服・表情・季節の絵は、これとそろっているかを点検する。手順は docs/recipe.md",
        "char": args.char, "name": args.name or args.char,
        "approved": args.date or datetime.date.today().isoformat(),
        "base": name, "kv": args.kv,
        "keep": [max(x0 - 12, 10), max(y0 - 6, 10), x1 + 12, min(int(y0 + P["head_part"] * (m["bottom"] - y0)) - 10, y1)],
        "head_top": m["top"], "head_width": m["head_width"],
        "eyes": eyes_of(args.char),
        "light": {k: round(m[k], 3) for k in ("rim", "bright_edge", "lr", "thin_per_edge")},
        "render": {k: round(v, 3) for k, v in m["render"].items()},
        "palette": m["palette"],
    }
    path = ROOT / "chars" / args.char / "look.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(look, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"書いた：{path.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["person", "scene", "save"])
    ap.add_argument("image")
    ap.add_argument("--char", help="キャラ（chars/ の名前。例 ch01）")
    ap.add_argument("--from", dest="src", help="くらべる元の絵（同じキャラの編集・同じ部屋の絵）")
    ap.add_argument("--keep", help="変えない所 x0,y0,x1,y1（person --from のとき。ふだんは look.json の keep）")
    ap.add_argument("--boxes", help="scene の目印の四角 \"x0,y0,x1,y1;…\"（ふだんは standard.json の camera.anchors）")
    ap.add_argument("--name", help="save：キャラの名前")
    ap.add_argument("--kv", help="save：承認した完成画面の名前")
    ap.add_argument("--date", help="save：承認した日（ふだんは今日）")
    ap.add_argument("--out", type=Path, default=Path(tempfile.gettempdir()) / "otomo-look")
    args = ap.parse_args()
    a, name = load_any(args.image)
    if args.what == "save":
        return save_look(a, name, args)
    args.out.mkdir(parents=True, exist_ok=True)
    rep = Report()
    print(f"■ {name}（{args.what}）")
    if args.what == "person":
        m = check_person(a, name, args, rep)
        path = sheet_person(a, name, m, args, args.out)
    else:
        path = check_scene(a, name, args, rep)
    worst = rep.show()
    print("並べた画像:", path)
    sys.exit(1 if worst == 2 else 0)


if __name__ == "__main__":
    main()
