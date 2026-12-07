# 原画とくらべる（ゲームには入らない）
# 12/7 しょーくん「悪化してきてないかな」「原画との相違点を各時間で確認するのはどうだろう」：
#   直すたびに目で見るだけだと、原画にない線や切れた毛先が入っても気づけなかった → 原画を正解にして、ずれた所を数と絵で出す
# 1) 昼（春・晴れ・12時）の画面 ⇔ 原画：いつもの服は完成画面（KV）。ほかの服は、変わった所だけ服の絵（緑の背景）をいまの部屋にのせた絵
# 2) 明け方・夕方・夜の画面 ⇔ 昼の画面：時間で色は変わってよいので、形だけ（ふち・毛先・線がずれたり消えたりしていないか）
# くらべ方：明るさを引いた「形の似かた」（SSIM のコントラストと構造の項・σ1.5 の窓）。人の形とそのまわり 24 点（--pad）の中だけ・呼吸と動きは止めて撮る
# 使い方: python3 tools/check/check_orig.py --out <dir> [--root <別の版のフォルダ>] [--chars ch01,ch02] [--wears -,winter] [--hours 12,17.5,21]
#   出す：<dir>/score.txt（服×時間ごとの「ずれた所」の割合〔千分率〕と大きい順の場所）・<dir>/<キャラ>_<服>_<時間>.png（左：正解・右：ゲーム・赤：ずれ）
import argparse, json, os, sys, threading, http.server, functools
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/art"))
from lib import despill, load, matte  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=str(REPO))
ap.add_argument("--out", required=True)
ap.add_argument("--chars", default="ch01,ch02,ch03")
ap.add_argument("--wears", default="-,summer,autumn,winter,roomwear")
ap.add_argument("--hours", default="12,6.5,17.5,21")
ap.add_argument("--thresh", type=float, default=0.55)
ap.add_argument("--pad", type=int, default=24)  # 人の形のまわり何点まで見るか
ap.add_argument("--save", action="store_true")  # 正解（_ref.png）とゲーム（_<時間>_game.png）の絵も残す
args = ap.parse_args()
OUT = Path(args.out); OUT.mkdir(parents=True, exist_ok=True)
hours = [float(h) for h in args.hours.split(",")]
if 12.0 not in hours:
    hours = [12.0] + hours


def render(char, wears):
    """その版の画面を撮る（動きは止める）。{(wear, hour): RGB}、{wear: 人をかくした部屋（昼）}"""
    from playwright.sync_api import sync_playwright
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=args.root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    shots, rooms = {}, {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1536, "height": 1024}, device_scale_factor=1, reduced_motion="reduce")  # 呼吸も止める（人の形が数点上下して、ぜんぶずれに見えた）
        pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/index.html?check&char={char}&season=spring&weather=clear")
        pg.wait_for_timeout(3500)
        pg.evaluate("() => OT.debug.blink && OT.debug.blink.stop()")  # まばたきも止める（夕方の目がずれに出た）
        pg.wait_for_timeout(400)
        settle = "() => new Promise(r => { const t0 = performance.now(); (function w() { const B = OT.debug.st.bake; if ((!B.busy && performance.now() - t0 > 400) || performance.now() - t0 > 6000) r(); else setTimeout(w, 100); })(); })"
        for w in wears:
            if w != "-":
                pg.evaluate(f"() => OT.wardrobe && OT.wardrobe.test('{w}')")
            for h in hours:
                pg.evaluate(f"() => {{ OT.timeOverride={h}; OT.debug.daylight.apply(true); }}")
                pg.wait_for_timeout(300); pg.evaluate(settle); pg.wait_for_timeout(200)
                shots[(w, h)] = np.asarray(Image.open(__import__("io").BytesIO(pg.screenshot()))).astype(np.float32)[..., :3]
                if h == 12.0:
                    pg.evaluate("() => { const M = OT.debug.motion; M.holder.el.style.visibility = 'hidden'; if (M.canvas) M.canvas.style.visibility = 'hidden'; }")
                    pg.wait_for_timeout(150)
                    rooms[w] = np.asarray(Image.open(__import__("io").BytesIO(pg.screenshot()))).astype(np.float32)[..., :3]
                    pg.evaluate("() => { const M = OT.debug.motion; M.holder.el.style.visibility = ''; if (M.canvas) M.canvas.style.visibility = ''; }")
        b.close()
    srv.shutdown()
    return shots, rooms


def lum(a):
    return a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11


def cs_map(x, y, s=1.5):
    """SSIM のコントラスト×構造の項（明るさのちがいは見ない）"""
    g = lambda v: ndimage.gaussian_filter(v, s)
    mx, my = g(x), g(y)
    vx, vy, cxy = g(x * x) - mx * mx, g(y * y) - my * my, g(x * y) - mx * my
    C2 = (0.03 * 255) ** 2
    return (2 * cxy + C2) / (vx + vy + C2), np.sqrt(np.maximum(vx, 0)), np.sqrt(np.maximum(vy, 0))


def compare(ref, img, region, name, note):
    L1, L2 = lum(ref), lum(img)
    m = region > 0.5
    k = (L1[m].std() + 1e-3) / (L2[m].std() + 1e-3)  # 時間で下がったコントラストをそろえる
    L2 = (L2 - L2[m].mean()) * k + L1[m].mean()
    cs, s1, s2 = cs_map(L1, L2)
    bad = (cs < args.thresh) & ((s1 > 5) | (s2 > 5)) & m
    bad = ndimage.binary_opening(bad, iterations=1)
    per = 1000.0 * bad.sum() / max(m.sum(), 1)
    lab, n = ndimage.label(ndimage.binary_dilation(bad, iterations=4))
    cl = []
    if n:
        sz = ndimage.sum(bad, lab, index=np.arange(1, n + 1))
        for i, o in sorted(enumerate(ndimage.find_objects(lab)), key=lambda t: -sz[t[0]])[:8]:
            if sz[i] < 12:
                continue
            cl.append((int(sz[i]), o[1].start, o[0].start, o[1].stop - o[1].start, o[0].stop - o[0].start))
    # 絵：大きい順に 6 か所（左：正解・右：ゲーム・赤：ずれ）
    tiles = []
    for (sz_, x, y, w, h) in cl[:6]:
        cx, cy = x + w // 2, y + h // 2
        hw = max(w, h, 40) // 2 + 14
        x0, y0, x1, y1 = max(0, cx - hw), max(0, cy - hw), min(1536, cx + hw), min(1024, cy + hw)
        a = Image.fromarray(np.clip(ref[y0:y1, x0:x1], 0, 255).astype(np.uint8))
        bimg = img[y0:y1, x0:x1].copy()
        rb = bad[y0:y1, x0:x1]
        edge = rb & ~ndimage.binary_erosion(rb)
        bimg[edge] = [255, 0, 0]
        bb = Image.fromarray(np.clip(bimg, 0, 255).astype(np.uint8))
        sc = 220 / max(a.size)
        a = a.resize((int(a.width * sc), int(a.height * sc)), Image.LANCZOS); bb = bb.resize(a.size, Image.LANCZOS)
        t = Image.new("RGB", (a.width * 2 + 6, a.height + 18), "white"); t.paste(a, (0, 18)); t.paste(bb, (a.width + 6, 18))
        ImageDraw.Draw(t).text((2, 2), f"x{x} y{y} ({sz_})", fill="black")
        tiles.append(t)
    if tiles:
        W = max(t.width for t in tiles); H = sum(t.height + 4 for t in tiles)
        sh = Image.new("RGB", (W, H + 20), "white"); ImageDraw.Draw(sh).text((2, 2), f"{name}  {note}  ずれ {per:.1f}‰", fill="black")
        yy = 20
        for t in tiles:
            sh.paste(t, (0, yy)); yy += t.height + 4
        sh.save(OUT / f"{name}.png")
    return per, cl


lines = []
for char in args.chars.split(","):
    cfg = json.loads((REPO / f"chars/{char}/art.json").read_text(encoding="utf-8"))
    wears = args.wears.split(",")
    names = {o["id"].split("_")[-1].lower(): o for o in cfg.get("outfits", [])}
    wears = [w for w in wears if w == "-" or w in names]
    shots, rooms = render(char, wears)
    kv = load(cfg["kv"])
    base = load(cfg["person"]["src"]); pm = matte(base)
    for w in wears:
        # 正解：いつもの服は完成画面（KV）＝人の層の色のもと（人の層は KV を人の絵の形で切ったもの）。
        # ほかの服は、いつもの服の人の絵と同じ所は KV・ちがう所（服・フードがなくなった所）は服の絵（緑の背景）をいまの部屋にのせたもの
        if w == "-":
            ref, pmask = kv, pm
        else:
            img = load(names[w]["src"]); om = matte(img)
            O = names[w]
            yy = np.arange(1024)[:, None]
            dif = ((np.abs(img - base).mean(2) > O.get("thresh", 28)) | (np.abs(om - pm) > 0.5)) & (yy >= O["below"] - O.get("band", 30))  # make_layers と同じ「服で変わる所」
            U = O.get("unmix")
            if U:  # フードがなくなった所など（unmix の四角）
                for Bx in U.get("boxes") or [{"rows": U["rows"], "x": U["x"]}]:
                    ub = np.zeros(dif.shape, bool); ub[Bx["rows"][0]:Bx["rows"][1], Bx["x"][0]:Bx["x"][1]] = True
                    dif |= ub & (np.abs(om - pm) > 0.3)
            # 顔は服で変わらない：あご（keep_face の行・なければ motion の chin＋12）より上の顔の肌とりんかく 2 点は KV のまま（服の絵の顔の線は Codex が描きなおした線）
            kf = O.get("keep_face", cfg["motion"]["chin"] + 12)
            Rb, Gb, Bb = base[..., 0], base[..., 1], base[..., 2]
            sk = (pm > 0.5) & (Rb > 190) & (Rb - Bb > 25) & (Gb > 130) & (Rb - Gb > 8) & (Rb - Gb < 75) & (Gb - Bb > 5) & (yy < kf)
            lab_s, n_s = ndimage.label(sk)
            if n_s:
                face = lab_s == (1 + int(np.argmax(ndimage.sum(sk, lab_s, index=np.arange(1, n_s + 1)))))
                lb_ = 0.3 * Rb + 0.59 * Gb + 0.11 * Bb  # make_layers の keep_face と同じ（線は 2 点・線の外の明るい所は 1 点）
                fp = (ndimage.binary_dilation(face, iterations=1) | (ndimage.binary_dilation(face, iterations=2) & (lb_ < 150))) & (yy < kf + 2)
                if U:  # フードがなくなった顔のよこ（unmix の 1 つめの四角）は服の絵
                    Bx = (U.get("boxes") or [{"rows": U["rows"], "x": U["x"]}])[0]
                    fp[Bx["rows"][0]:Bx["rows"][1], Bx["x"][0]:Bx["x"][1]] = False
                dif &= ~fp
            wmix = np.clip(ndimage.gaussian_filter(ndimage.binary_dilation(dif, iterations=4).astype(np.float32), 2), 0, 1)
            if n_s:
                wmix *= 1 - np.clip(ndimage.gaussian_filter(fp.astype(np.float32), 1.0), 0, 1)
            comp = despill(img) * om[..., None] + rooms[w] * (1 - om[..., None])
            ref = kv * (1 - wmix[..., None]) + comp * wmix[..., None]
            pmask = np.maximum(pm, om)
        region = ndimage.binary_dilation(pmask > 0.5, iterations=args.pad).astype(np.float32)
        region[np.arange(1024) > cfg["motion"].get("hair_below", 450) + 60] = 0  # 机・手・本は見ない（髪と顔と首まで）
        day = shots[(w, 12.0)]
        nm = f"{char}_{'base' if w == '-' else w}"
        if args.save:  # 正解とゲームの絵をまるごと残す（場所をしぼって見くらべるとき）
            Image.fromarray(np.clip(ref, 0, 255).astype(np.uint8)).save(OUT / f"{nm}_ref.png")
            for h in hours:
                Image.fromarray(np.clip(shots[(w, h)], 0, 255).astype(np.uint8)).save(OUT / f"{nm}_{h:g}_game.png")
        per, cl = compare(ref, day, region, f"{nm}_12", "原画 ⇔ 昼")
        lines.append(f"{nm} 昼⇔原画 {per:5.1f}‰  " + "  ".join(f"({x},{y},{ww}x{hh}:{s})" for s, x, y, ww, hh in cl[:5]))
        for h in hours:
            if h == 12.0:
                continue
            per, cl = compare(day, shots[(w, h)], region, f"{nm}_{h:g}", f"昼 ⇔ {h:g}時")
            lines.append(f"{nm} {h:g}時⇔昼 {per:5.1f}‰  " + "  ".join(f"({x},{y},{ww}x{hh}:{s})" for s, x, y, ww, hh in cl[:5]))
        print(lines[-len(hours)] if len(hours) else "", flush=True)
(OUT / "score.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
