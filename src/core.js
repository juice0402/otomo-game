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

// 設定は端末の中だけ（同期は未決定）
const SETTINGS_KEY = "otomo.settings.v1";
OT.settings = { calm: false, wake: false };
try {
  Object.assign(OT.settings, JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}"));
} catch (e) { /* 保存できない端末ではそのまま */ }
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

document.addEventListener("visibilitychange", () => {
  const hidden = document.hidden;
  document.documentElement.classList.toggle("is-hidden", hidden);
  OT.loops.forEach((l) => (hidden ? l.stop() : l.start()));
  OT.visHooks.forEach((f) => f(hidden));
});
