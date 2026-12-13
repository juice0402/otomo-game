// 共通：名前空間・小さな道具・設定・見えないときの一時停止（キャラの名前は知らない）
const OT = (window.OT = window.OT || {});

OT.lerp = (a, b, t) => a + (b - a) * t;
OT.clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
OT.el = (tag, cls, parent) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (parent) parent.appendChild(e);
  return e;
};

// 保存データの形をそろえる（12/13 Codex の報告 art-irai#830 の1・2）：JSON として読めても、型のちがう値（null・文字・配列）で起動が止まらないように
// OT.shape(v, def)：def と同じ型の値だけ残す（辞書は中も・def にないキーはそのまま）。def が空の辞書 {} なら中身は呼ぶ側で OT.pick する
OT.isObj = (v) => !!v && typeof v === "object" && !Array.isArray(v);
OT.shape = (v, def) => {
  if (Array.isArray(def)) return Array.isArray(v) ? v : def;
  if (OT.isObj(def)) {
    if (!OT.isObj(v)) return def;
    const out = { ...v };
    for (const k of Object.keys(def)) out[k] = k in v ? OT.shape(v[k], def[k]) : def[k];
    return out;
  }
  if (typeof def === "number") return Number.isFinite(v) ? v : def;
  if (typeof def === "string" || typeof def === "boolean") return typeof v === typeof def ? v : def;
  return v === undefined ? def : v;
};
OT.pick = (o, ok) => Object.fromEntries(Object.entries(OT.isObj(o) ? o : {}).filter(([, x]) => ok(x)));
OT.load = (key, def) => { try { return OT.shape(JSON.parse(localStorage.getItem(key) || "null"), def); } catch (e) { return def; } };

// 設定は端末の中だけ（同期は未決定）
const SETTINGS_KEY = "otomo.settings.v1";
OT.settings = { calm: false, wake: false };
Object.assign(OT.settings, OT.load(SETTINGS_KEY, {})); // 中の音量などは使う所で形を確かめる（12/9）
// キャラごとの保存（関係・覚えている話・最近のセリフ・好みの服）：しおり（ch01）は前のまま・ほかのキャラは後ろにキャラの記号（12/3 こはる・あおい）
OT.CHAR = "ch01";
OT.ckey = (k) => (OT.CHAR && OT.CHAR !== "ch01" ? `${k}.${OT.CHAR}` : k);
OT.saveSettings = () => {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(OT.settings)); } catch (e) { /* 何もしない */ }
};

// いまの時刻（ためしの時刻があればそちら）
OT.timeOverride = null; // 時（0〜24 の小数）
OT.nowHours = () => {
  if (OT.timeOverride != null) return OT.timeOverride;
  const d = new Date();
  return d.getHours() + d.getMinutes() / 60 + d.getSeconds() / 3600;
};

// fps を決めて回す。決めた間をあけてから次のこまを頼むので、そのあいだ画面は作られない（電池・熱）。見えないときは止める
OT.loops = [];
OT.loop = (fn, getFps) => {
  let last = 0, due = 0, raf = 0, timer = 0, running = false;
  const frame = (t) => {
    raf = 0;
    if (!running) return;
    const dt = Math.min(0.1, Math.max(0, (t - last) / 1000));
    last = t;
    fn(dt);
    // 予定の時刻を決めた間ずつ進める（画面のこまの切れ目に合わせても、ならすと決めた fps になる）。おくれても取りもどさない
    const gap = 1000 / getFps();
    due = Math.max(due + gap, t + gap * 0.5);
    timer = setTimeout(wake, Math.max(0, due - performance.now() - 6));
  };
  const wake = () => { timer = 0; if (running) raf = requestAnimationFrame(frame); };
  const l = {
    start() { if (running) return; running = true; last = due = performance.now(); wake(); },
    stop() { running = false; clearTimeout(timer); cancelAnimationFrame(raf); timer = raf = 0; },
  };
  OT.loops.push(l);
  return l;
};

OT.visHooks = [];
OT.fxFps = () => (OT.settings.calm ? 12 : 24);

// ゆっくり変える（いる・いないの消え方など）。画面のこまの loop の中で進める（CSS のアニメは使わない）。見えないときはすぐ終わりへ
OT.tweens = [];
OT.tween = (sec, fn, done) => {
  const tw = { t: 0, d: Math.max(0.001, sec), fn, done };
  tw.cancel = () => { tw.fn = () => {}; tw.done = null; }; // 止める（あとから done が走らない・12/9 総点検）
  OT.tweens.push(tw);
  if (document.hidden) OT.stepTweens(1e9);
  return tw;
};
OT.stepTweens = (dt) => {
  if (!OT.tweens.length) return;
  const list = OT.tweens;
  OT.tweens = [];
  for (const tw of list) {
    tw.t = Math.min(tw.d, tw.t + dt);
    const k = tw.t / tw.d;
    tw.fn(k * k * (3 - 2 * k));
    if (tw.t < tw.d) OT.tweens.push(tw);
    else if (tw.done) tw.done();
  }
};
OT.CHECK = /[?&]check\b/.test(location.search); // 点検（tools/check）：はじめの設定・生活・セリフ・音を止めて、いつもいる
// ストアのスクショの場面（src/shot.js・12/11）：?check&shot=…&at=… のときだけ、時計をその時刻から進める（ふだんは何もしない）
OT.SHOT = OT.CHECK && new URLSearchParams(location.search).get("shot");
if (OT.SHOT) {
  const R = Date, base = new R(new URLSearchParams(location.search).get("at") || "").getTime(), t0 = performance.now();
  if (isFinite(base)) {
    const now = () => base + (performance.now() - t0);
    window.Date = class extends R { constructor(...a) { if (a.length) super(...a); else super(now()); } static now() { return now(); } };
  }
}
// はじめて全部の絵を焼き終わったとき（12/5 軽く：舞台を出す・急がない絵〔表情・陽だまりの形・動きの地図〕はそのあとで読む）
OT.painted = new Promise((ok) => (OT.markPainted = ok));
OT.afterPaint = (f) => (OT.CHECK ? f() : OT.painted.then(f)); // 点検はすぐ（撮りくらべるため）

// 2本指で画面が大きくならないように（iOS Safari は viewport の user-scalable を見ないため・12/9 総点検）
document.addEventListener("gesturestart", (e) => e.preventDefault());
document.addEventListener("visibilitychange", () => {
  const hidden = document.hidden;
  document.documentElement.classList.toggle("is-hidden", hidden);
  if (hidden) OT.stepTweens(1e9);
  OT.loops.forEach((l) => (hidden ? l.stop() : l.start()));
  OT.visHooks.forEach((f) => { try { f(hidden); } catch (e) { console.error(e); } }); // 1つがこけても、ほかは動かす（12/9 総点検）
});
