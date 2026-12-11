"""絵を足した・直したあとの点検（ブラウザで本物の画面を撮ってくらべる。ゲームには入らない道具）。

使い方:  python3 tools/check/check_art.py [faces|rim|perf|compare|light|away|all] [--ref main] [--out /tmp/otomo-check]
  faces    いつもの顔と、瞬き・表情ごとの顔の線を重ねる（ピンク＝いつもだけ・緑＝表情だけ）。昼と夜。
           目と口の形の外で線が変わっていたら「輪郭・髪・眉が動いた」として数を出す（0 が合格）
  rim      夜のふち（art.json の check.rim の所）を昼と夜で並べる。髪や服のふちが光っていないかを目で見る
  perf     スマホの横画面で、昼・夕方・夜 × ふつう・置き時計モードの、画面のこま/秒と CPU（Linux のみ）
  compare  --ref（git の枝やコミット）の版と、いまの版を、昼・夕方・夜でピクセルくらべ（変えていない所が同じか）
  light    明け方・夕方の明るさ：部屋・人・机が外（窓から見える所）の明るさにそろって変わるか（夜 0・昼 1 で外との差 ±0.08 まで）
  away     席をはずしたとき（12/5 あおいのノートPC・こはるのタブレットが半分消えた）：小物の絵の形が、人がいないときも全部見えるか（小物の層と
           props.away の層でおおえている割合・98% より下は「人の層にふくまれていて、いないと欠ける」）＋いる・いないを --hours の時刻で並べた絵
  all      faces・rim・perf・light・away（--ref があれば compare も）
いるもの:  Python の playwright・numpy・scipy・Pillow と Chrome（CHROME で場所を指定できる）。くわしくは docs/art-pipeline.md
"""
import argparse
import functools
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "art"))
from lib import lid_shape  # noqa: E402

SETUP = """async (h) => {
  const d = OT.debug;
  OT.loops.forEach((l) => l.stop());
  if (d.blink) d.blink.stop();
  if (d.face) { d.face.clear(); d.face.set([]); }
  Object.values(d.st.holders).forEach((x) => (x.el.style.transform = "none"));
  OT.timeOverride = h; d.daylight.apply(true);
  if (OT.bake && OT.bake.idle) await OT.bake.idle(); // 時間の色を焼き終わるまで待つ
}"""
HIDE = ".ui,.clock,.panel-btn,.panel,.board-btn,.sound-btn,.say,.setup,.scrim,.splash{display:none!important}"  # .ui＝12/10 の UI（時計・札・板・集中の1行と大きい時計）


def serve(folder):
    """フォルダを http で配る（file:// だと開けない物があるため）。返り値は URL"""
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    h = functools.partial(Quiet, directory=str(folder))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/index.html?check"  # ?check＝はじめの設定・生活・セリフ・音を止めて、いつもいる（src/core.js の OT.CHECK）


def browser(p):
    exe = os.environ.get("CHROME") or next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser") if shutil.which(n)), None)
    return p.chromium.launch(executable_path=exe, args=["--headless=new"]) if exe else p.chromium.launch()


def open_page(b, url, hour, dsf=2, size=(1536, 1024), particles=False):
    ctx = b.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=dsf)
    pg = ctx.new_page()
    pg.goto(url)
    pg.wait_for_function("() => window.OT && OT.debug")
    pg.add_style_tag(content=HIDE + ("" if particles else "canvas.fx{display:none!important}"))
    pg.evaluate(SETUP, hour)
    pg.wait_for_timeout(1300)
    return ctx, pg


def shot(pg, box, path):
    x0, y0, x1, y1 = box
    pg.screenshot(path=str(path), clip={"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
    return np.asarray(Image.open(path).convert("RGB")).astype(float)


def lines(a):
    g = a.mean(2)
    return g < nd.gaussian_filter(g, 6) - 14


def overlay(a, b):
    la, lb = lines(a), lines(b)
    da, db = nd.binary_dilation(la, iterations=3), nd.binary_dilation(lb, iterations=3)
    o = a * 0.35 + 255 * 0.65
    o[(la & db) | (lb & da)] = [70, 70, 70]
    o[la & ~db] = [230, 30, 120]
    o[lb & ~da] = [0, 170, 90]
    return o.astype(np.uint8), (la & ~db) | (lb & ~da)


def font(size):
    try:
        return ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", size)
    except OSError:
        return ImageFont.load_default()


def sheet(rows, path, width=360):
    """rows: [(見出し, [(名前, 画像), ...]), ...] を1枚に（行ごとの高さ）"""
    F = font(22)
    cells = [[(n, Image.fromarray(im) if isinstance(im, np.ndarray) else im) for n, im in r] for _, r in rows]
    hs = [max(int(im.size[1] * width / im.size[0]) for _, im in r) for r in cells]
    cols = max(len(r) for r in cells)
    out = Image.new("RGB", (cols * (width + 8), sum(h + 64 for h in hs)), "white")
    d, y = ImageDraw.Draw(out), 0
    for (title, _), r, h in zip(rows, cells, hs):
        d.text((4, y + 2), title, font=F, fill=(60, 40, 30))
        for j, (n, im) in enumerate(r):
            d.text((j * (width + 8) + 4, y + 30), n, font=F, fill=(60, 40, 30))
            out.paste(im.resize((width, int(im.size[1] * width / im.size[0])), Image.LANCZOS), (j * (width + 8), y + 58))
        y += h + 64
    out.save(path)
    return path


def faces(b, url, art, out, hours):
    F = art["face"]
    if not F.get("parts"):  # 表情の差分がまだないキャラ（12/5 あおい）
        print("  表情の差分はまだない（faces はとばす）")
        return
    pts = F["eyes"]["left"] + F["eyes"]["right"] + F["mouth"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    box = (int(min(xs) - 50), int(min(ys) - 60), int(max(xs) + 50), int(max(ys) + 55))
    # 目と口の形（差分が使う所）＝線が変わってよい所
    shape = (1024, 1536)
    allowed = np.zeros(shape, bool)
    for name, s in F["shapes"].items():
        if s["on"] == "mouth":
            allowed |= lid_shape(shape, F["mouth"], s["pad"], s["up"], s["down"]) > 0.001
        else:
            for i, c in enumerate([F["eyes"]["left"], F["eyes"]["right"]]):
                g = lambda v: v[i] if isinstance(v, list) else v
                allowed |= lid_shape(shape, c, g(s["pad"]), g(s["up"]), g(s["down"])) > 0.001
    allowed = nd.binary_dilation(allowed, iterations=3)[box[1]:box[3], box[0]:box[2]]
    allowed = np.kron(allowed, np.ones((4, 4), bool))
    rows, bad = [], 0
    print("表情ごとに、目と口の形の外で変わった線（0 が合格）")
    for h in hours:
        ctx, pg = open_page(b, url, h, dsf=4)
        states = pg.evaluate("""() => { const d = OT.debug, s = [];
          if (d.blink) d.blink.frames.forEach((_, i) => s.push(['まばたき' + (i + 1), i, []]));
          if (d.face) { const k = Object.keys(d.face.parts), eyes = k.filter((x) => /Eyes$/.test(x));
            k.filter((x) => /Mouth$/.test(x)).forEach((m) => s.push([m.replace('Mouth', ''), -1, [...eyes, m]])); }
          return s; }""")
        base = shot(pg, box, out / f"face_{h}_base.png")
        cells = []
        for name, frame, keys in states:
            pg.evaluate("([f, k]) => { const d = OT.debug; if (d.blink) d.blink.show(f); if (d.face) d.face.set(k); }", [frame, keys])
            pg.wait_for_timeout(120)
            img, changed = overlay(base, shot(pg, box, out / f"face_{h}_{name}.png"))
            n = int((changed & ~allowed).sum() / 16)
            bad += n
            print(f"  {h:g}時 {name:<10} {n}")
            cells.append((f"{name}（{n}）", img))
        rows.append((f"{h:g}時", cells))
        ctx.close()
    print("→", sheet(rows, out / "faces.png"), "（数が 0 でない表情は、art.json の形・位置を見なおす）")
    return bad


def rim(b, url, art, out):
    spots = art.get("check", {}).get("rim", [])
    if not spots:
        print("art.json の check.rim がないので rim はとばす")
        return
    imgs = {}
    for h in (14, 21):
        ctx, pg = open_page(b, url, h, dsf=2)
        imgs[h] = shot(pg, (0, 0, 1536, 1024), out / f"rim_{h}.png")
        ctx.close()
    rows = [(f"{x0},{y0}", [("昼", imgs[14][y0 * 2:y1 * 2, x0 * 2:x1 * 2].astype(np.uint8)), ("夜", imgs[21][y0 * 2:y1 * 2, x0 * 2:x1 * 2].astype(np.uint8))]) for x0, y0, x1, y1 in spots]
    print("夜のふち →", sheet(rows, out / "rim.png", width=300), "（夜の髪・服のふちに白っぽい線がないか）")


def cpu_now():
    t = 0
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            st = open(f"/proc/{pid}/stat").read()
            if "chrom" not in st[st.index("(") + 1:st.rindex(")")].lower():
                continue
            f = st[st.rindex(")") + 2:].split()
            t += int(f[11]) + int(f[12])
        except (OSError, ValueError):
            pass
    return t / os.sysconf("SC_CLK_TCK")


def perf(b, url, sec=8):
    print("重さ（スマホ横 915×412・DPR 2.625・8秒）  モード  時刻  こま/秒  CPU%")
    for calm in (False, True):
        for name, h in (("昼", 14), ("夕方", 17.33), ("夜", 21)):
            ctx = b.new_context(viewport={"width": 915, "height": 412}, device_scale_factor=2.625, is_mobile=True, has_touch=True)
            ctx.add_init_script(f"localStorage.setItem('otomo.settings.v1', JSON.stringify({{calm: {str(calm).lower()}}}))")
            pg = ctx.new_page()
            pg.goto(url)
            pg.wait_for_function("() => window.OT && OT.debug")
            pg.evaluate("(h) => { OT.timeOverride = h; OT.debug.daylight.apply(true); }", h)
            pg.wait_for_timeout(2500)
            b.start_tracing(page=pg, categories=["devtools.timeline", "disabled-by-default-devtools.timeline.frame", "cc", "viz"])
            c0 = cpu_now()
            pg.wait_for_timeout(sec * 1000)
            c1 = cpu_now()
            ev = json.loads(b.stop_tracing())["traceEvents"]
            frames = sum(1 for e in ev if e.get("name") == "DrawFrame")
            print(f"  {'置き時計' if calm else 'ふつう':<6} {name:<4} {frames / sec:6.1f} {100 * (c1 - c0) / sec:6.0f}")
            ctx.close()
    print("  目安：ふつう 24・置き時計 12 こま/秒（docs/MAP.md の「軽さ」とくらべる）")


def compare(b, url, ref, out, hours=(14, 17.33, 21)):
    tmp = Path(tempfile.mkdtemp(prefix="otomo-ref-"))
    subprocess.run(["git", "-C", str(ROOT), "worktree", "add", "-q", "--detach", str(tmp / "w"), ref], check=True)
    try:
        old = serve(tmp / "w")
        if "&char=" in url:  # 12/4：前の版も同じキャラで（前は ch02 のときも前の版がしおりのままだった）
            old += url[url.index("&char="):]
        rows = []
        print(f"{ref} とくらべる（粒・時計はかくす）  時刻  いちばん大きい差  ちがう点の数")
        for h in hours:
            got = {}
            for tag, u in (("前", old), ("いま", url)):
                ctx, pg = open_page(b, u, h, dsf=1)
                got[tag] = shot(pg, (0, 0, 1536, 1024), out / f"cmp_{h}_{tag}.png")
                ctx.close()
            d = np.abs(got["前"] - got["いま"]).max(2)
            print(f"  {h:>5}  {int(d.max()):>4}  {int((d > 2).sum()):>8}")
            heat = (got["いま"] * 0.4).astype(np.uint8)
            heat[d > 2] = [255, 40, 40]
            rows.append((f"{h}時", [("前", got["前"].astype(np.uint8)), ("いま", got["いま"].astype(np.uint8)), ("ちがう所", heat)]))
        print("→", sheet(rows, out / "compare.png", width=420))
    finally:
        subprocess.run(["git", "-C", str(ROOT), "worktree", "remove", "--force", str(tmp / "w")], check=False)
        shutil.rmtree(tmp, ignore_errors=True)


LIGHT = """() => {
  const it = OT.bake.items, slot = (n) => it.find((x) => x.el.closest('.slot-' + n));
  const win = it.find((x) => x.glass), room = slot('room'), desk = slot('desk'), per = it.find((x) => x.person);
  const A = (o, X, Y) => { const x = Math.round(X - o.X0), y = Math.round(Y - o.Y0); return x < 0 || y < 0 || x >= o.w || y >= o.h ? 0 : o.out.data[(y * o.w + x) * 4 + 3] / 255; };
  const mean = (o, k) => { let s = 0, w = 0; const d = o.out.data;
    for (let y = 0; y < o.h; y += 3) for (let x = 0; x < o.w; x += 3) { const i = (y * o.w + x) * 4, a = d[i + 3] / 255 * k(o.X0 + x, o.Y0 + y); if (a <= 0) continue;
      s += (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) * a; w += a; } return w ? s / w : 0; };
  return { 外: mean(win, (X, Y) => (1 - A(room, X, Y)) * (1 - A(per, X, Y))), 部屋: mean(room, (X, Y) => 1 - A(per, X, Y)), 人: mean(per, () => 1), 机: mean(desk, () => 1) };
}"""


def light(b, url, hours):
    """時間ごとの明るさ：外（ガラスから見える所）・部屋・人・机を、夜（22時）＝0・昼（12時）＝1 にして、外との差を出す"""
    ctx, pg = open_page(b, url, 12, dsf=0.5)
    R = {}
    for h in [12, 22] + hours:
        pg.evaluate(SETUP, h)
        R[h] = pg.evaluate(LIGHT)
    ctx.close()
    keys = list(R[12])
    rel = lambda h, k: (R[h][k] - R[22][k]) / ((R[12][k] - R[22][k]) or 1)
    print("明るさ（夜 0・昼 1）  時刻  " + "  ".join(keys) + "  （外との差）")
    bad = 0
    for h in hours:
        v = [rel(h, k) for k in keys]
        d = [x - v[0] for x in v[1:]]
        flag = ""
        if min(v) < -0.03: flag += " ←夜より暗い"
        if max(abs(x) for x in d) > 0.08: flag += " ←外とずれ"
        bad += bool(flag)
        print(f"  {h:>5}  " + " ".join(f"{x:5.2f}" for x in v) + "  （" + " ".join(f"{x:+.2f}" for x in d) + "）" + flag)
    print("  合格の目安：外との差 ±0.08 まで・夜より暗い所なし（印のついた行が", bad, "）")


def away(b, url, art, out, hours):
    """席をはずしたときに欠ける小物がないか（小物の絵の形 ↔ 小物の層）と、いる・いないの絵"""
    sys.path.insert(0, str(ROOT / "tools" / "art"))
    from lib import load, matte  # noqa: E402
    meta = json.loads((ROOT / "art" / "layers" / "layers.json").read_text(encoding="utf-8"))["layers"]

    def alpha_of(id_, shape):
        m = meta.get(id_)
        if not m:
            return np.zeros(shape, np.float32)
        x, y, w, h = m["anchor"]
        a = np.asarray(Image.open(ROOT / "art" / "layers" / m["file"]).convert("RGBA"))[..., 3] / 255.0
        o = np.zeros(shape, np.float32)
        o[y:y + h, x:x + w] = a[:h, :w]
        return o

    bad = 0
    for p in art.get("props", []):
        raw = matte(load(p["src"])) > 0.5
        box = p.get("box")
        if box:  # 1枚の絵に小物が2つ：その四角にかかる形（つながった所）だけ
            lab, _ = nd.label(raw)
            ids = np.unique(lab[box[1]:box[3], box[0]:box[2]])
            raw = np.isin(lab, ids[ids > 0])
        cov = alpha_of(p["id"], raw.shape)
        if p.get("away"):
            cov = np.maximum(cov, alpha_of(p["away"]["id"], raw.shape))
        r = float((cov[raw] > 0.5).mean()) if raw.any() else 1.0
        mark = "  ← 席をはずすと欠ける（props の box を広げるか、手が前にあるなら away）" if r < 0.98 else ""
        bad += r < 0.98
        print(f"  {p['id']:28s} 小物の形のうち、いないときも見える所 {r * 100:5.1f}%{mark}")
    rows = []
    for h in hours:
        cells = []
        for gone in (False, True):
            ctx, pg = open_page(b, url, h, dsf=1)
            if gone:
                pg.evaluate("() => OT.debug.presence.show(false, true)")
                pg.wait_for_timeout(400)
            path = out / f"away_{h}_{int(gone)}.png"
            pg.screenshot(path=str(path))
            ctx.close()
            cells.append(("いない" if gone else "いる", Image.open(path).convert("RGB")))
        rows.append((f"{h}時", cells))
    sheet(rows, out / "away.png", width=640)
    print(f"→ {out / 'away.png'} （いない＝机の上の物が全部残っているか・人の形の跡がないか）・欠ける小物 {bad}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", default="all", choices=["faces", "rim", "perf", "compare", "light", "away", "all"])
    ap.add_argument("--light-hours", default="4.75,5,5.25,5.5,5.75,6,6.25,6.5,6.75,7,16.5,17,17.25,17.5,17.75,18,18.2,18.4,18.6,18.8,19,19.5",
                    help="light で測る時刻（カンマ区切り）")
    ap.add_argument("--ref", help="くらべる前の版（git の枝・コミット）")
    ap.add_argument("--art", default=str(ROOT / "chars" / "ch01" / "art.json"))
    ap.add_argument("--hours", default="14,21", help="faces を撮る時刻（カンマ区切り）")
    ap.add_argument("--compare-hours", default="14,17.33,21", help="compare でくらべる時刻（カンマ区切り）")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "otomo-check"))
    a = ap.parse_args()
    from playwright.sync_api import sync_playwright

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    art = json.loads(Path(a.art).read_text(encoding="utf-8"))
    url = serve(ROOT)
    char = Path(a.art).parent.name
    if char != "ch01":
        url += f"&char={char}"  # ほかのキャラ（12/3 こはる）
    with sync_playwright() as p:
        b = browser(p)
        if a.what in ("faces", "all"):
            faces(b, url, art, out, [float(x) for x in a.hours.split(",")])
        if a.what in ("rim", "all"):
            rim(b, url, art, out)
        if a.what in ("perf", "all"):
            perf(b, url)
        if a.what in ("light", "all"):
            light(b, url, [float(x) for x in a.light_hours.split(",")])
        if a.what in ("away", "all"):
            away(b, url, art, out, [float(x) for x in a.hours.split(",")])
        if a.what == "compare" or (a.what == "all" and a.ref):
            if not a.ref:
                sys.exit("compare には --ref がいる（例：--ref main）")
            compare(b, url, a.ref, out, [float(x) for x in a.compare_hours.split(",")])
        b.close()
    print("できた画像:", out)


if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"（{time.time() - t0:.0f}秒）")
