# 原画とくらべる（ゲームには入らない）
# 12/7 しょーくん「悪化してきてないかな」「原画との相違点を各時間で確認するのはどうだろう」：
#   直すたびに目で見るだけだと、原画にない線や切れた毛先が入っても気づけなかった → 原画を正解にして、ずれた所を数と絵で出す
# 1) 昼（春・晴れ・12時）の画面 ⇔ 原画：いつもの服は完成画面（KV）。ほかの服は、変わった所だけ服の絵（緑の背景）をいまの部屋にのせた絵
# 2) 明け方・夕方・夜の画面 ⇔ 昼の画面：時間で色は変わってよいので、形だけ（ふち・毛先・線がずれたり消えたりしていないか）
# くらべ方：明るさを引いた「形の似かた」（SSIM のコントラストと構造の項・σ1.5 の窓）。人の形とそのまわり 24 点（--pad）の中だけ・呼吸と動きは止めて撮る
# 3)（--move・12/7 再発防止）動かしたとき：首のかたむきの両はし（＋・−）で止めて撮る。12/7 16:38「相変わらず切れてる」は、止まった絵では出ず、
#    動いたときだけ毛先のすき間がすけて消えていた → ①動き⇔止まり：止まった昼の絵と形くらべ（頭が数点動くぶんは ±shift 点ずらして一番合う所）
#    ②すき間の消え：毛先のすき間（lib.hair_holes）が動くと消える分（止まった 2D の絵 − 動いた WebGL の絵のすけなさ・0＝消えない）③抜け：人の中（ふちから 4 点内側）で半分よりすけた所の千分率
# 撮るとき：目線（gaze）と表情を止め、服がその服か・表情が出ていないかを毎回たしかめる（12/7：ときどき表情や服がちがう絵が撮れた）
# 使い方: python3 tools/check/check_orig.py --out <dir> [--root <別の版のフォルダ>] [--chars ch01,ch02] [--wears -,winter] [--hours 12,17.5,21] [--move]
#   出す：<dir>/score.txt（服×時間ごとの「ずれた所」の割合〔千分率〕と大きい順の場所）・<dir>/score.json（同じ数・関門 gate.py が読む）
#         <dir>/<キャラ>_<服>_<時間>.png（左：正解・右：ゲーム・赤：ずれ）・動きは <キャラ>_<服>_m+.png（左：止まり・右：動き）
import argparse, json, os, sys, threading, http.server, functools
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools/art"))
from lib import despill, hair_holes, load, matte  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--root", default=str(REPO))
ap.add_argument("--out", required=True)
ap.add_argument("--chars", default="ch01,ch02,ch03")
ap.add_argument("--wears", default="-,summer,autumn,winter,roomwear")
ap.add_argument("--hours", default="12,6.5,17.5,21")
ap.add_argument("--thresh", type=float, default=0.55)
ap.add_argument("--pad", type=int, default=24)  # 人の形のまわり何点まで見るか
ap.add_argument("--save", action="store_true")  # 正解（_ref.png）とゲーム（_<時間>_game.png）の絵も残す
ap.add_argument("--move", action="store_true")  # 動かしたとき（首のかたむきの両はし）も撮る
ap.add_argument("--shift", type=int, default=3)  # 動き⇔止まりで、ずらして合わせる点
args = ap.parse_args()
OUT = Path(args.out); OUT.mkdir(parents=True, exist_ok=True)
hours = [float(h) for h in args.hours.split(",")]
if 12.0 not in hours:
    hours = [12.0] + hours


QUIET = """() => { // 目線と表情を止める（開いてから delay 秒で顔を上げることがあった）・まばたきも止める（夕方の目がずれに出た）
  const G = OT.debug.gaze, F = OT.debug.face, B = OT.debug.blink;
  if (G) { G.pause && G.pause(); G.fire = () => {}; G.greet = () => {}; G.arm = () => {}; }
  if (F && F.now) F.back();
  if (F) F.clear();
  if (B) B.stop();
  document.querySelectorAll('canvas.fx').forEach((c) => (c.style.visibility = 'hidden')); // 花びら・空気の粒・陽だまりのゆれ・木のゆれ（WebGL）も止まった絵に（動く粒がずれに出た）
}"""
STATE = "() => ({ wear: OT.debug.wardrobe ? OT.debug.wardrobe.now : 'base', face: OT.debug.face ? OT.debug.face.now : null })"
# 動かしたとき：首のかたむきの両はし（sgn ＝ 1・−1）で t を止めて描き、WebGL の絵のすけ具合を読む（描いたすぐあとなら読める）
MOVE = """(sgn) => {
  const M = OT.debug.motion;
  if (!M || !M.ok || !M.gl) return null;
  if (!M._step) { M._step = M.step.bind(M); M.still = { matches: false }; } // 呼吸は止めたまま（reduced_motion）、首だけ動かす
  let best = -1, bt = 0;
  for (let t = 0; t < 400; t += 0.05) { const a = M.angle(t) * sgn; if (a > best) { best = a; bt = t; } }
  OT.motionOff = false;
  M.step = () => { M.t = bt; M.acc = 1; M._step(0); };
  M.texKey = ""; M.last = null; M.step();
  const gl = M.gl, w = gl.drawingBufferWidth, h = gl.drawingBufferHeight, px = new Uint8Array(w * h * 4);
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
  const pack = (src, n, step) => { const a = new Uint8Array(n); let s = ""; for (let i = 0; i < n; i++) a[i] = src[i * step + 3];
    for (let i = 0; i < a.length; i += 0x8000) s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000)); return btoa(s); };
  // 止まったときの絵（2D の服の canvas）のすけ具合も：動くと消えた分＝止まり − 動き
  const cur = M.current(), el = cur.b.item.el, r = cur.rect, c2 = document.createElement("canvas");
  c2.width = Math.round(r[2]); c2.height = Math.round(r[3]);
  const g2 = c2.getContext("2d"); g2.drawImage(el, 0, 0, c2.width, c2.height);
  const st = g2.getImageData(0, 0, c2.width, c2.height).data;
  return { w, h, deg: best * sgn * 180 / Math.PI, a: pack(px, w * h, 4), anchor: M.holder.anchor, shown: M.canvas.style.display !== "none",
           sw: c2.width, sh: c2.height, s: pack(st, c2.width * c2.height, 4), rect: r };
}"""
UNMOVE = "() => { const M = OT.debug.motion; if (M && M._step) { M.step = M._step; delete M._step; } OT.motionOff = true; if (M) { M.texKey = ''; M.last = null; M.step(0); } }"


def render(char, wears):
    """その版の画面を撮る（動きは止める）。{(wear, hour): RGB}、{wear: 人をかくした部屋（昼）}、{(wear, ±): RGB}、{(wear, ±): すけ具合の情報}"""
    import base64, io
    from playwright.sync_api import sync_playwright
    http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=args.root))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    shots, rooms, moved, alphas = {}, {}, {}, {}
    grab = lambda pg: np.asarray(Image.open(io.BytesIO(pg.screenshot()))).astype(np.float32)[..., :3]
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1536, "height": 1024}, device_scale_factor=1, reduced_motion="reduce")  # 呼吸も止める（人の形が数点上下して、ぜんぶずれに見えた）
        pg.goto(f"http://127.0.0.1:{srv.server_address[1]}/index.html?check&char={char}&season=spring&weather=clear")
        pg.wait_for_function("() => window.OT && OT.debug && OT.debug.gaze", timeout=20000)
        pg.add_style_tag(content=".ui,.clock,.now-chip,.panel-btn,.board-btn,.sound-btn,.say{display:none!important}")  # 絵だけをくらべる（12/10 UI の刷新で時計の場所が変わった・前の版も同じに隠す）
        pg.evaluate(QUIET)
        pg.wait_for_timeout(3500)
        pg.evaluate(QUIET)
        pg.wait_for_timeout(400)
        settle = "() => new Promise(r => { const t0 = performance.now(); (function w() { const B = OT.debug.st.bake; if ((!B.busy && performance.now() - t0 > 400) || performance.now() - t0 > 6000) r(); else setTimeout(w, 100); })(); })"
        for w in wears:
            want = "base" if w == "-" else w
            for h in hours:
                for tries in range(3):  # その服で・表情なしで撮れるまで（3回まで）
                    if w != "-" or tries:
                        pg.evaluate(f"() => OT.wardrobe && OT.wardrobe.test('{want}')")
                    pg.evaluate(f"() => {{ OT.timeOverride={h}; OT.debug.daylight.apply(true); }}")
                    pg.wait_for_timeout(300); pg.evaluate(settle); pg.wait_for_timeout(200)
                    stt = pg.evaluate(STATE)
                    if stt["wear"] == want and not stt["face"]:
                        break
                    print(f"  撮りなおし {char} {want} {h:g}時：服 {stt['wear']}・表情 {stt['face']}", flush=True)
                    pg.evaluate(QUIET)
                shots[(w, h)] = grab(pg)
                if h == 12.0:
                    pg.evaluate("() => { const M = OT.debug.motion, W = OT.debug.wardrobe, el = M ? M.holder.el : OT.debug.st.holders[W.cfg.on].el; el.style.visibility = 'hidden'; const S0 = OT.debug.st.holders[W.cfg.on].still; if (S0) S0.style.visibility = 'hidden'; if (M && M.canvas) M.canvas.style.visibility = 'hidden'; }")  # 12/9 動きを止めたので motion がないときは人の入れ物
                    pg.wait_for_timeout(150)
                    rooms[w] = grab(pg)
                    pg.evaluate("() => { const M = OT.debug.motion, W = OT.debug.wardrobe, el = M ? M.holder.el : OT.debug.st.holders[W.cfg.on].el; el.style.visibility = ''; const S1 = OT.debug.st.holders[W.cfg.on].still; if (S1) S1.style.visibility = ''; if (M && M.canvas) M.canvas.style.visibility = ''; }")
                    if args.move:
                        for sgn in (1, -1):
                            r = pg.evaluate(MOVE, sgn)
                            pg.wait_for_timeout(250)
                            k = (w, "+" if sgn > 0 else "-")
                            if r and r["shown"]:
                                a = np.frombuffer(base64.b64decode(r["a"]), np.uint8).reshape(r["h"], r["w"])[::-1].astype(np.float32) / 255  # 下から読むので上下を返す
                                s2 = np.frombuffer(base64.b64decode(r["s"]), np.uint8).reshape(r["sh"], r["sw"]).astype(np.float32) / 255
                                alphas[k] = {"a": a, "anchor": r["anchor"], "deg": r["deg"], "still": s2, "rect": r["rect"]}
                                moved[k] = grab(pg)
                            else:
                                print(f"  動きが出ない {char} {want}（WebGL・地図・焼き）", flush=True)
                        pg.evaluate(UNMOVE)
                        pg.wait_for_timeout(250)
        b.close()
    srv.shutdown()
    return shots, rooms, moved, alphas


def lum(a):
    return a[..., 0] * 0.3 + a[..., 1] * 0.59 + a[..., 2] * 0.11


def cs_map(x, y, s=1.5):
    """SSIM のコントラスト×構造の項（明るさのちがいは見ない）"""
    g = lambda v: ndimage.gaussian_filter(v, s)
    mx, my = g(x), g(y)
    vx, vy, cxy = g(x * x) - mx * mx, g(y * y) - my * my, g(x * y) - mx * my
    C2 = (0.03 * 255) ** 2
    return (2 * cxy + C2) / (vx + vy + C2), np.sqrt(np.maximum(vx, 0)), np.sqrt(np.maximum(vy, 0))


def cs_shift(L1, L2, m, sh):
    """動き⇔止まり：ゲームの絵を ±sh 点ずらして、点ごとにいちばん合う形の似かた（頭が数点動くのは正しい動き）。人のまわりの四角だけ計算"""
    ys, xs = np.nonzero(m)
    y0, y1, x0, x1 = max(0, ys.min() - 12), min(L1.shape[0], ys.max() + 13), max(0, xs.min() - 12), min(L1.shape[1], xs.max() + 13)
    a, bb = L1[y0:y1, x0:x1], L2[y0:y1, x0:x1]
    best, s1o, s2o = None, None, None
    for dy in range(-sh, sh + 1):
        for dx in range(-sh, sh + 1):
            cs, s1, s2 = cs_map(a, np.roll(bb, (dy, dx), (0, 1)))
            if best is None:
                best, s1o, s2o = cs, s1, s2
            else:
                up = cs > best
                best = np.where(up, cs, best); s2o = np.where(up, s2, s2o)
    CS, S1, S2 = np.ones(L1.shape, np.float32), np.zeros(L1.shape, np.float32), np.zeros(L1.shape, np.float32)
    CS[y0:y1, x0:x1], S1[y0:y1, x0:x1], S2[y0:y1, x0:x1] = best, s1o, s2o
    return CS, S1, S2


def compare(ref, img, region, name, note, shift=0):
    L1, L2 = lum(ref), lum(img)
    m = region > 0.5
    k = (L1[m].std() + 1e-3) / (L2[m].std() + 1e-3)  # 時間で下がったコントラストをそろえる
    L2 = (L2 - L2[m].mean()) * k + L1[m].mean()
    cs, s1, s2 = cs_shift(L1, L2, m, shift) if shift else cs_map(L1, L2)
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


lines, score = [], {}
for char in args.chars.split(","):
    cfg = json.loads((REPO / f"chars/{char}/art.json").read_text(encoding="utf-8"))
    wears = args.wears.split(",")
    names = {o["id"].split("_")[-1].lower(): o for o in cfg.get("outfits", [])}
    wears = [w for w in wears if w == "-" or w in names]
    shots, rooms, moved, alphas = render(char, wears)
    kv = load(cfg["kv"])
    base = load(cfg["person"]["src"]); pm = matte(base)
    Mo = cfg.get("motion", {})
    cut_row = int(json.loads((REPO / f"chars/{char}/scene.json").read_text(encoding="utf-8")).get("motion", {}).get("cut", 1024))
    HO =(cfg["person"].get("halo") or {}).get("holes")
    holes = hair_holes(pm > 0.5, HO, Mo.get("hair_below", 450) + Mo.get("hair_tail", 0)) if HO else np.zeros(pm.shape, bool)
    hb_w = None  # hair_from_base の重み（キャラごとに1回）
    for w in wears:
        # 正解：いつもの服は完成画面（KV）＝人の層の色のもと（人の層は KV を人の絵の形で切ったもの）。
        # ほかの服は、いつもの服の人の絵と同じ所は KV・ちがう所（服・フードがなくなった所）は服の絵（緑の背景）をいまの部屋にのせたもの
        if w == "-":
            ref, pmask = kv, pm
        elif names[w].get("single"):  # 12/9 服ごとに1枚の絵：正解はその絵（緑を抜いていまの部屋にのせたもの）
            img = load(names[w]["single"]); om = matte(img)
            ref = despill(img) * om[..., None] + rooms[w] * (1 - om[..., None])
            pmask = om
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
            # 12/8 しょーくん「関門の正解の髪を原画に」：髪をいつもの服の層（原画）から取る服（art.json の hair_from_base）は、
            # make_layers と同じ所（tools/art/hair_base.py の weight）の正解を KV にする（服の絵の毛は Codex が描きなおした毛）
            if cfg.get("hair_from_base") and O.get("hair_from_base", True):
                if hb_w is None:
                    import hair_base
                    look = json.loads((REPO / f"chars/{char}/look.json").read_text(encoding="utf-8"))
                    kf_hb = next((o["keep_face"] for o in cfg.get("outfits", []) if o.get("keep_face")), look["keep"][3])
                    hb_w = hair_base.weight(cfg["hair_from_base"], kv, pm, load(cfg["room"]["src"]), look["keep"], kf_hb)[0][..., None]
                ref = ref * (1 - hb_w) + kv * hb_w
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
        where = lambda cl: "  ".join(f"({x},{y},{ww}x{hh}:{s})" for s, x, y, ww, hh in cl[:5])
        lines.append(f"{nm} 昼⇔原画 {per:5.1f}‰  " + where(cl)); score[f"{nm} 12"] = round(per, 2)
        for h in hours:
            if h == 12.0:
                continue
            per, cl = compare(day, shots[(w, h)], region, f"{nm}_{h:g}", f"昼 ⇔ {h:g}時")
            lines.append(f"{nm} {h:g}時⇔昼 {per:5.1f}‰  " + where(cl)); score[f"{nm} {h:g}"] = round(per, 2)
        n0 = len(lines)
        for sg in ("+", "-"):
            if (w, sg) not in moved:
                continue
            if args.save:
                Image.fromarray(np.clip(moved[(w, sg)], 0, 255).astype(np.uint8)).save(OUT / f"{nm}_m{sg}_game.png")
            # ①動き⇔止まり：動くのは首から上（motion の cut より上）だけ
            rg = region.copy(); rg[cut_row:] = 0
            per, cl = compare(day, moved[(w, sg)], rg, f"{nm}_m{sg}", f"止まり ⇔ 動き{sg}", shift=args.shift)
            A = alphas[(w, sg)]; a = A["a"]; hx, hy = int(round(A["anchor"][0])), int(round(A["anchor"][1]))
            full = np.zeros(pm.shape, np.float32); full[hy:hy + a.shape[0], hx:hx + a.shape[1]] = a[:max(0, 1024 - hy), :max(0, 1536 - hx)]
            inside = np.zeros(pm.shape, bool); inside[hy:hy + a.shape[0] - 2, hx:hx + a.shape[1]] = True  # WebGL の絵の中（いちばん下の 2 点は 2D の絵とかさなる）
            shape = pm > 0.5 if w == "-" else (matte(load(names[w]["single"])) > 0.5) if names[w].get("single") else (pm > 0.5) & (matte(load(names[w]["src"])) > 0.5)
            if w != "-":  # 服で変わる行より下は服の形なので見ない
                shape[max(0, names[w]["below"] - names[w].get("band", 30)):] = False
            # ②すき間：毛先のすき間が、動くと消える分（止まった絵のすけなさ − 動いた絵のすけなさ の平均・0＝消えない）
            #   12/7 16:38 の切れは「止まると原画の毛先がある・動くとすけて消える」。止まってもすけている所（服の絵の毛の形のまま＝unmix など）は数に入れない
            sx, sy = hx + int(round(A["rect"][0])), hy + int(round(A["rect"][1]))
            still = np.zeros(pm.shape, np.float32); s2 = A["still"]
            still[sy:sy + s2.shape[0], sx:sx + s2.shape[1]] = s2[:max(0, 1024 - sy), :max(0, 1536 - sx)]
            hm = holes & inside
            gap = float(np.clip(still[hm] - full[hm], 0, 1).mean()) if hm.any() else 0.0
            # ③抜け：人の中（ふちから 4 点内側）で半分よりすけた所
            core = ndimage.binary_erosion(shape, iterations=4) & inside
            hole_px = (full < 0.5) & core
            nuke = 1000.0 * hole_px.sum() / max(core.sum(), 1)
            lines.append(f"{nm} 動き{sg}⇔止まり {per:5.1f}‰  すき間の消え {gap:.2f}  抜け {nuke:.1f}‰（首 {A['deg']:+.2f}度）  " + where(cl))
            score[f"{nm} 動き{sg}"] = round(per, 2); score[f"{nm} すき間{sg}"] = round(gap, 3); score[f"{nm} 抜け{sg}"] = round(nuke, 2)
        for ln in lines[-(len(hours) + len(lines) - n0):]:
            print(ln, flush=True)
(OUT / "score.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
(OUT / "score.json").write_text(json.dumps(score, ensure_ascii=False, indent=0), encoding="utf-8")
