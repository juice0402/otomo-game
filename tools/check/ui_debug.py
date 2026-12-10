# UI の総デバッグ（ゲームには入らない・12/10 しょーくん「連打で進行不能・意図しない挙動・表示のズレ・時間の機能・軽さを本格的に全部」）
# 使い方：ビルドして、リポジトリのいちばん上で python3 -m http.server 8765 を動かしてから
#   python3 tools/check/ui_debug.py [mash|time|layout|perf|all]
#   mash＝ボタンをでたらめに押し・連打・部屋をさわる・Esc・時間を進める（毎回、板・集中の1行・右下の時計・ポモドーロの決まりを見る）
#   time＝時計を進めて（Playwright の clock）、はじめの画面・時計の字・タスクの声かけ・集中と休憩の順・一時停止・日付の変わり目
#   layout＝8つの画面の大きさ × 3人 × 15の状態で、はみ出し・字の切れ・ボタンの字の折れ・小さすぎる字・重なり（縦持ちは回しているので、はみ出しと折れは見ない）
#   perf＝忙しさ（CPU）とメモリ・板を開け閉めしたあとのメモリ
# 12/10 の結果：3周目で見つかった所 0（mash・time・layout）
import sys, asyncio, random, json, time
from playwright.async_api import async_playwright

BASE = "http://127.0.0.1:8765/index.html"
WHAT = sys.argv[1] if len(sys.argv) > 1 else "all"
LAUNCH = dict(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
issues = []
def bad(where, msg):
    issues.append(f"[{where}] {msg}"); print("  ✗", where, msg, flush=True)

INV = """() => {
  const M = OT.debug.menu, U = OT.debug.ui, P = OT.pomo, root = document.getElementById('app'), out = [];
  if (M.isOpen !== root.classList.contains('ui-open')) out.push('板の開き と ui-open がちがう');
  if (U.isBig && (!P.run || M.isOpen)) out.push('大きい時計なのに 動いていない/板が開いている');
  if (U.isBig !== root.classList.contains('ui-big')) out.push('isBig と ui-big がちがう');
  if (!!P.run !== root.classList.contains('ui-run')) out.push('run と ui-run がちがう');
  if (P.run) {
    const r = P.run;
    if (!['focus','short','long'].includes(r.phase)) out.push('phase ' + r.phase);
    const L = P.len(r.phase), left = P.left();
    if (!(left >= 0 && left <= L + 1500)) out.push('のこり ' + left + ' / ' + L);
    if (r.left == null && !Number.isFinite(r.end)) out.push('end がない');
  }
  if (!M.box.hidden && M.box.querySelectorAll('.pane:not([hidden])').length !== 1) out.push('見えている板のタブが ' + M.box.querySelectorAll('.pane:not([hidden])').length);
  const pops = [...M.box.querySelectorAll('.pop')].filter(p => !p.hidden);
  if (pops.length > 1) out.push('小さな札が2つ');
  if (pops.length && (M.box.hidden || !M.popEl)) out.push('札が残っている');
  return out;
}"""

# はみ出し：見えている要素が、板・札・カードの外に出ていないか／字が切れて（…なしで）あふれていないか
OVER = """() => {
  const out = [], seen = new Set(), rot = innerHeight > innerWidth; // 縦持ちは画面ごと回している：上下左右の比べ方が入れかわるので、はみ出しと折れは見ない
  const vis = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden'; };
  const boxes = [...document.querySelectorAll('.menu-main, .rail, .pop:not([hidden]), .setup-card, .fbig, .clock, .ctag')].filter(vis);
  for (const box of boxes) {
    const B = box.getBoundingClientRect();
    const scroller = box.querySelector('.menu-body');
    for (const el of box.querySelectorAll('*')) {
      if (!vis(el) || el.closest('svg') && el.tagName !== 'svg') continue;
      if (el.closest('.pop') && !box.classList.contains('pop')) continue;
      const r = el.getBoundingClientRect();
      const inScroll = scroller && scroller.contains(el);
      const name = (el.className && el.className.baseVal === undefined ? el.className : el.tagName) + ' ' + (el.textContent || '').trim().slice(0, 12);
      if (!rot && (r.left < B.left - 1.5 || r.right > B.right + 1.5) || (!rot && !inScroll && (r.top < B.top - 1.5 || r.bottom > B.bottom + 1.5))) {
        if (!(box.classList.contains('clock') || box.classList.contains('fbig') || box.classList.contains('ctag')) && !el.matches('.go,.ring-box::after')) {
          const k = 'out:' + name; if (!seen.has(k)) { seen.add(k); out.push('はみ出し ' + name + ' ' + Math.round(r.left) + '-' + Math.round(r.right) + ' / ' + Math.round(B.left) + '-' + Math.round(B.right)); }
        }
      }
      const cs = getComputedStyle(el);
      if (el.children.length === 0 && el.textContent.trim() && el.scrollWidth > el.clientWidth + 1 && cs.textOverflow !== 'ellipsis' && cs.display !== 'inline') {
        const k = 'clip:' + name; if (!seen.has(k)) { seen.add(k); out.push('字があふれる ' + name + ' ' + el.scrollWidth + '>' + el.clientWidth); }
      }
      if (!rot && el.children.length === 0 && el.textContent.trim().length > 1 && cs.whiteSpace !== 'nowrap' && el.matches('button,button *,.chip *,.rail *,.tc-label,.ring-phase *,.fb-phase *') && !el.matches('.todo-name, .todo-meta')) {
        const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.5;
        if (r.height > lh * 1.6) { const k = 'wrap:' + name; if (!seen.has(k)) { seen.add(k); out.push('ボタンの字が折れている ' + name); } }
      }
      if (el.children.length === 0 && el.textContent.trim() && parseFloat(cs.fontSize) < 9.5) { const k = 'tiny:' + name; if (!seen.has(k)) { seen.add(k); out.push('字が小さすぎ ' + name + ' ' + cs.fontSize); } }
    }
  }
  // 時計・札・右下の時計・1行が画面の外に出ていないか
  for (const el of document.querySelectorAll('.clock, .ctag, .fbig, .fline, .menu')) {
    if (!vis(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.left < -1 || r.top < -1 || r.right > innerWidth + 1 || r.bottom > innerHeight + 1) out.push('画面の外 ' + el.className + ' ' + [r.left, r.top, r.right, r.bottom].map(Math.round));
  }
  // 重なり：右下の時計と左下の札と字幕
  const R = (s) => { const e = document.querySelector(s); return e && vis(e) && getComputedStyle(e).opacity !== '0' ? e.getBoundingClientRect() : null; };
  const hit = (a, b) => a && b && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  if (hit(R('.fbig'), R('.ctag'))) out.push('右下の時計と左下の札が重なる');
  if (hit(R('.fbig'), R('.say:not([hidden]) .say-text'))) out.push('右下の時計と字幕が重なる');
  if (hit(R('.fline'), R('.ctag'))) out.push('1行と札が重なる');
  return out;
}"""

async def ready(p, check=True):
    await p.wait_for_function("window.OT && OT.debug && OT.debug.menu && OT.bake && OT.bake.idle && OT.bake.idle()", timeout=90000)
    await p.wait_for_timeout(600)

async def ctx(b, w, h, **kw):
    return await b.new_context(viewport={"width": w, "height": h}, device_scale_factor=1, has_touch=True, is_mobile=w < 1000 or h > w, locale="ja-JP", timezone_id="Asia/Tokyo", **kw)

# 1 連打：ボタンをでたらめに押し・部屋をさわり・Esc・時間を進める。毎回 決まりを見る
async def mash(b, w=915, h=412, steps=500, seed=1):
    print(f"■ 連打 {w}x{h} seed {seed}", flush=True)
    c = await ctx(b, w, h); p = await c.new_page()
    errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
    await p.clock.install(time="2026-12-10T09:50:00+09:00")
    await p.goto(BASE + "?check"); await p.clock.run_for(2000); await ready(p)
    rnd = random.Random(seed)
    for t in ["資料の修正", "メールの返信をして、ついでに請求書と見積もりの件も確認してから送る長いタスク名", "買いもの"]:
        await p.evaluate("t => OT.debug.tasks.add(t)", t)
    stats = {}
    for i in range(steps):
        r = rnd.random()
        try:
            if r < 0.55:
                btns = await p.evaluate("""() => [...document.querySelectorAll('.menu button, .fline, .fbig button, .menu input[type=checkbox], .setup button')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && getComputedStyle(e).visibility !== 'hidden' && !e.disabled && !e.closest('[data-sec=test]') && !e.matches('[data-chip=full],[data-char] button,.danger,[data-do=remove]'); }).map((e, i) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, (e.dataset.tab || e.dataset.ph || e.dataset.chip || e.dataset.do || e.className || e.tagName).toString().slice(0, 20)]; })""")
                if btns:
                    x, y, k = rnd.choice(btns); stats[k] = stats.get(k, 0) + 1
                    n = 1 if rnd.random() < 0.7 else rnd.randint(2, 6)  # ときどき連打
                    for _ in range(n): await p.mouse.click(x, y)
            elif r < 0.8:
                await p.mouse.click(rnd.uniform(20, w * 0.45), rnd.uniform(60, h - 60)); stats["部屋"] = stats.get("部屋", 0) + 1
            elif r < 0.85:
                await p.keyboard.press("Escape")
            else:
                await p.clock.run_for(rnd.choice([300, 1000, 5000, 16000]))
            await p.clock.run_for(120)
            v = await p.evaluate(INV)
            for m in v: bad(f"連打 {w}x{h} #{i}", m)
            if v: break
        except Exception as e:
            bad(f"連打 {w}x{h} #{i}", "例外 " + str(e)[:160]); break
    # 最後に、ちゃんと操作できる状態か（進行不能でないか）
    try:
        await p.keyboard.press("Escape"); await p.clock.run_for(600)
        st = await p.evaluate("() => ({ run: !!OT.pomo.run, open: OT.debug.menu.isOpen, big: OT.debug.ui.isBig })")
        if st["open"]: await p.evaluate("() => OT.debug.menu.close()"); await p.clock.run_for(500)
        await p.mouse.click(w * 0.25, h * 0.5); await p.clock.run_for(800)
        st2 = await p.evaluate("() => ({ open: OT.debug.menu.isOpen, big: OT.debug.ui.isBig, run: !!OT.pomo.run })")
        if not (st2["open"] or st2["big"]): bad(f"連打 {w}x{h}", f"最後に部屋をさわっても何も出ない {st2}")
    except Exception as e:
        bad(f"連打 {w}x{h}", "最後の確かめで例外 " + str(e)[:160])
    for e in errs: bad(f"連打 {w}x{h}", "エラー " + e[:200])
    print("  押した数", sorted(stats.items(), key=lambda x: -x[1])[:12], flush=True)
    await c.close()

# 2 時間の機能：時計を進めて、ポモドーロの区切り・タスクの時刻・日付の変わり目・時計の字
async def timefx(b):
    print("■ 時間の機能", flush=True)
    c = await ctx(b, 915, 412); p = await c.new_page()
    errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
    await p.clock.install(time="2026-12-10T09:50:00+09:00")
    await p.goto(BASE); await p.clock.run_for(3000)
    await p.wait_for_function("window.OT && OT.debug && OT.debug.menu", timeout=90000)
    # はじめの画面
    if await p.locator(".setup-card").count():
        await p.fill('input[name=wake]', "07:00"); await p.fill('input[name=sleep]', "23:30")
        await p.click(".setup-go"); await p.clock.run_for(1500)
        if await p.locator(".setup-card").count(): bad("時間", "はじめの画面が閉じない")
    else: bad("時間", "はじめの画面が出ない")
    g = lambda s: p.evaluate(s)
    clk = await g("() => document.querySelector('.clock-time').textContent")
    if clk != "9:50": bad("時間", f"時計の字 {clk}（9:50 のはず）")
    await p.clock.fast_forward("03:00"); await p.clock.run_for(1000)
    clk = await g("() => document.querySelector('.clock-time').textContent")
    if clk != "9:53": bad("時間", f"3分後の時計 {clk}（9:53 のはず）")
    # タスク：10:05 に声
    await g("() => OT.debug.tasks.add('資料の修正', '10:05')")
    said = []
    await p.expose_function("noteSay", lambda t: said.append(t))
    await g("() => { const T = OT.debug.talk; const s = T.show.bind(T); T.show = (t, ms) => { window.noteSay(t); return s(t, ms); }; }")
    await p.clock.fast_forward("13:00"); await p.clock.run_for(21000)
    told = await g("() => OT.debug.tasks.today()[0].told")
    if not told: bad("時間", "10:05 のタスクに声をかけていない（told が false）")
    print("  10:05 のひとこと", said[-2:], flush=True)
    # ポモドーロ：集中 25 → 休憩 5 → … 4回目のあとは長い休憩
    await g("() => OT.pomo.begin('focus')")
    seq = []
    for k in range(9):
        ph = await g("() => OT.pomo.run && OT.pomo.run.phase")
        L = await g("() => OT.pomo.len(OT.pomo.run.phase)")
        seq.append(ph)
        await p.clock.fast_forward(int(L) + 1500); await p.clock.run_for(1200)
    want = ["focus", "short", "focus", "short", "focus", "short", "focus", "long", "focus"]
    if seq != want: bad("時間", f"区切りの順 {seq}")
    else: print("  区切りの順 OK", flush=True)
    line = await g("() => document.querySelector('.fl-time').textContent")
    print("  1行の字", line, flush=True)
    # 一時停止：時間を進めてものこりが変わらない
    await g("() => OT.pomo.pause()")
    a = await g("() => OT.pomo.left()")
    await p.clock.fast_forward("10:00"); await p.clock.run_for(1200)
    b2 = await g("() => OT.pomo.left()")
    if abs(a - b2) > 50: bad("時間", f"一時停止中にのこりが変わった {a}→{b2}")
    await g("() => OT.pomo.resume()"); await p.clock.run_for(3000)
    b3 = await g("() => OT.pomo.left()")
    if not (b2 - 4000 < b3 < b2): bad("時間", f"つづけたあとの減り方 {b2}→{b3}")
    # スキップ・リセット・やめる
    await g("() => OT.pomo.skip()"); ph = await g("() => OT.pomo.run.phase")
    await g("() => OT.pomo.reset()"); left = await g("() => OT.pomo.left()"); L = await g("() => OT.pomo.len(OT.pomo.run.phase)")
    if abs(left - L) > 1500: bad("時間", f"リセットでのこりが元にもどらない {left}/{L}")
    await g("() => OT.pomo.stop()")
    if await g("() => !!OT.pomo.run || document.getElementById('app').classList.contains('ui-run')"): bad("時間", "やめたのに動いている")
    # 日付の変わり目：やり残したタスクは次の日へ
    await g("() => OT.debug.tasks.add('明日に持ちこす')")
    await p.clock.fast_forward("16:00:00"); await p.clock.run_for(21000)
    day = await g("() => OT.isoDay()")
    t2 = await g("() => OT.debug.tasks.today().map(t => t.name + (t.carried ? '(前の日から)' : ''))")
    print("  日付", day, "今日のこと", t2, flush=True)
    if not any("持ちこす(前の日から)" in x for x in t2): bad("時間", f"次の日に持ちこしていない {t2}")
    clk = await g("() => document.querySelector('.clock-time').textContent + ' ' + document.querySelector('.clock-date').textContent")
    print("  次の日の時計", clk, flush=True)
    # 生活：いる・いないが時間で動くか（お昼）
    st = await g("() => { const s = OT.debug.presence.cur; return s ? (s.away || 'いる:' + s.act) : '?'; }")
    print("  いまのようす", st, "札", await g("() => document.querySelector('.ctag').textContent"), flush=True)
    for e in errs: bad("時間", "エラー " + e[:200])
    await c.close()

# 3 表示：大きさ × キャラ × 状態で、はみ出し・字の切れ・重なりを自動で見る
SIZES = [(915, 412), (667, 375), (844, 390), (1180, 820), (1024, 768), (1366, 768), (768, 940), (390, 844)]
async def layout(b, sizes=SIZES, chars=("ch01", "ch02", "ch03")):
    print("■ 表示", flush=True)
    for (w, h) in sizes:
        for ch in chars:
            c = await ctx(b, w, h); p = await c.new_page()
            errs = []; p.on("pageerror", lambda e: errs.append(str(e)))
            await p.goto(f"{BASE}?check&char={ch}"); await ready(p)
            await p.evaluate("""() => { const T = OT.debug.tasks; T.add('資料の修正', '10:05'); T.add('メールの返信をして、ついでに請求書と見積もりの件も確認してから送るとても長いタスクの名前'); T.add('買いもの'); }""")
            async def chk(state):
                await p.wait_for_timeout(700)
                for m in await p.evaluate(OVER): bad(f"表示 {w}x{h} {ch} {state}", m)
            await chk("ふだん")
            for tab in ["timer", "today", "life", "set"]:
                await p.evaluate(f"() => OT.debug.menu.open('{tab}')"); await chk(tab)
                if tab == "today":
                    await p.evaluate("() => { const b = document.querySelector('.todo-more'); b && b.click(); }"); await chk("today 操作")
                if tab == "set":
                    await p.evaluate("() => { OT.settings.dev = true; OT.debug.panel.dev(); }"); await chk("set ためし")
                    await p.evaluate("() => { OT.settings.dev = false; OT.debug.panel.dev(); }")
            await p.evaluate("() => OT.debug.menu.open('timer')"); await p.wait_for_timeout(300)
            for chip in ["snd", "amb"]:
                await p.evaluate(f"() => document.querySelector('[data-chip={chip}]').click()"); await chk("札 " + chip)
                await p.evaluate("() => OT.debug.menu.pop(null)")
            await p.evaluate("() => { OT.pomo.begin('focus'); OT.debug.menu.close(); }"); await p.wait_for_timeout(600); await chk("集中の1行")
            await p.evaluate("() => { const t = document.querySelector('.say-text'); t.textContent = 'おつかれさま。少し、お茶にしませんか？'; t.parentNode.hidden = false; t.parentNode.style.opacity = '1'; OT.debug.ui.big(true); }"); await chk("右下の時計＋字幕")
            await p.evaluate("() => { OT.pomo.pause(); OT.debug.ui.big(true); }"); await chk("一時停止")
            await p.evaluate("() => { OT.pomo.skip(); OT.pomo.resume(); OT.debug.menu.open('timer'); }"); await chk("休憩の板")
            for e in errs: bad(f"表示 {w}x{h} {ch}", "エラー " + e[:200])
            await c.close()
        print(f"  {w}x{h} おわり", flush=True)

# 4 重さ：CPU の使われ方（10 秒）と開くまでの時間
async def perf(b):
    print("■ 重さ", flush=True)
    for (w, h) in [(915, 412)]:
        c = await ctx(b, w, h); p = await c.new_page()
        t0 = time.time(); await p.goto(BASE + "?check"); await ready(p); t1 = time.time()
        cdp = await c.new_cdp_session(p); await cdp.send("Performance.enable")
        async def busy(label, sec=10):
            m0 = {x["name"]: x["value"] for x in (await cdp.send("Performance.getMetrics"))["metrics"]}
            await p.wait_for_timeout(sec * 1000)
            m1 = {x["name"]: x["value"] for x in (await cdp.send("Performance.getMetrics"))["metrics"]}
            td = m1["TaskDuration"] - m0["TaskDuration"]; sd = m1.get("ScriptDuration", 0) - m0.get("ScriptDuration", 0)
            print(f"  {label}: 忙しさ {td / sec * 100:.0f}%（スクリプト {sd / sec * 100:.0f}%）・JS {m1['JSHeapUsedSize'] / 1e6:.0f}MB", flush=True)
        print(f"  開くまで {t1 - t0:.1f} 秒（ヘッドレス）", flush=True)
        await busy("ふだん")
        await p.evaluate("() => OT.debug.menu.open('timer')"); await p.wait_for_timeout(800); await busy("板（タイマー）")
        await p.evaluate("() => { OT.pomo.begin('focus'); OT.debug.menu.close(); }"); await p.wait_for_timeout(800); await busy("集中の1行")
        await p.evaluate("() => OT.debug.ui.big(true)"); await busy("右下の時計", 8)
        # 開け閉め 60 回のあとのメモリ
        for i in range(60): await p.evaluate(f"() => OT.debug.menu.open(['timer','today','life','set'][{i} % 4])"); await p.evaluate("() => OT.debug.menu.close()")
        await p.wait_for_timeout(1500)
        print("  開け閉め60回のあと JS", round((await cdp.send("Runtime.getHeapUsage"))["usedSize"] / 1e6), "MB", flush=True)
        await c.close()

async def main():
    async with async_playwright() as pw:
        b = await pw.chromium.launch(**LAUNCH)
        if WHAT in ("mash", "all"):
            await mash(b, 844, 390, 500, 21); await mash(b, 768, 940, 400, 22)
        if WHAT in ("time", "all"): await timefx(b)
        if WHAT in ("layout", "all"): await layout(b)
        if WHAT in ("perf", "all"): await perf(b)
        await b.close()
    print("\n== 見つかった所", len(issues))
    for x in issues: print(x)

asyncio.run(main())
