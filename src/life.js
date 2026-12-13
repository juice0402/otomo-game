// 生活：使う人の生活リズム（平日・休日）にそろえて、キャラのいまの状態を決める（キャラの名前は知らない）
// 日ごとの種で決めるので、開きなおしても同じ。空き時間は性格の重み（chars/<キャラ>/life.json の acts）で抽選
// 状態：away（画面の外：prep・breakfast・lunch・dinner・bath・sleep・tea・walk・shop など）か、いる（kind＝work・free・night、act＝work・read・tea・rest）
const LIFE_KEY = "otomo.life.v1"; // 端末の中だけ（同期は未決定）

OT.lifeSettings = (() => {
  const R = OT.RHYTHM;
  const s = { setup: false, weekday: { ...R.weekday }, holiday: { ...R.holiday }, off_days: [...R.off_days] };
  const v = OT.load(LIFE_KEY, {});
  const times = (def, o) => Object.fromEntries(Object.keys(def).map((k) => [k, OT.isObj(o) && typeof o[k] === "string" && /^\d{1,2}:\d{2}$/.test(o[k]) ? o[k] : def[k]]));
  Object.assign(s, v);
  s.setup = v.setup === true;
  s.weekday = times(R.weekday, v.weekday);
  s.holiday = times(R.holiday, v.holiday);
  s.off_days = Array.isArray(v.off_days) ? [...new Set(v.off_days.filter((d) => Number.isInteger(d) && d >= 0 && d <= 6))] : [...R.off_days]; // 12/13 こわれた保存で止まらない（Codex の報告の1）
  return s;
})();
OT.saveLife = () => {
  try { localStorage.setItem(LIFE_KEY, JSON.stringify(OT.lifeSettings)); } catch (e) { /* 何もしない */ }
};

const toMin = (s) => {
  if (s == null || s === "") return null;
  const [h, m] = String(s).split(":").map(Number);
  return Number.isFinite(h) ? h * 60 + (m || 0) : null;
};
OT.hm = (m) => {
  m = ((Math.round(m) % 1440) + 1440) % 1440;
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
};
OT.dayKey = (d) => `${d.getFullYear()}-${d.getMonth() + 1}-${d.getDate()}`;

// 日ごとの種（同じ日・同じキャラなら同じ並び）
OT.rng = (str) => {
  let a = 2166136261;
  for (const c of str) a = Math.imul(a ^ c.charCodeAt(0), 16777619);
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
OT.pickWeighted = (r, w) => {
  const e = Object.entries(w);
  let n = r() * e.reduce((s, [, v]) => s + v, 0);
  for (const [k, v] of e) if ((n -= v) < 0) return k;
  return e[0][0];
};
const span = (r, [a, b]) => a + r() * (b - a);

OT.Life = class {
  constructor(cfg, id) {
    this.cfg = cfg;
    this.id = id;
    this.cache = new Map();
  }
  rhythmOf(d) {
    const S = OT.lifeSettings;
    return S.off_days.includes(d.getDay()) ? S.holiday : S.weekday;
  }
  // その日の予定（その日の 0 時からの分。夜中をまたぐと 1440 より大きい）
  plan(d) {
    const key = OT.dayKey(d), ver = JSON.stringify(OT.lifeSettings);
    const hit = this.cache.get(key);
    if (hit && hit.ver === ver) return hit.segs;
    const cfg = this.cfg, A = cfg.away, R = this.rhythmOf(d);
    const r = OT.rng(`${this.id}:${key}`);
    const jit = () => Math.round((r() * 2 - 1) * cfg.jitter);
    const W = (toMin(R.wake) ?? 420) + jit();
    const after = (t) => { if (t == null) return null; while (t < W) t += 1440; return t; };
    let S = after(toMin(R.sleep)) ?? W + 960;
    if (S - W < 360) S = W + 960; // 起きている時間がおかしいときは 16 時間
    S += jit();
    const at = (k) => { const t = after(toMin(R[k])); return t == null || t >= S ? null : t + jit(); };
    const B = at("breakfast"), L = at("lunch"), D = at("dinner");
    let WS = at("work_start"), WE = at("work_end");
    if (WS == null || WE == null || WE <= WS) WS = WE = null;
    const night = S - cfg.before_sleep;

    // 画面の外のかたまり
    const away = [];
    const put = (kind, a) => { if (a != null && A[kind]) away.push({ a, b: a + span(r, A[kind].len), away: kind }); };
    put("prep", W);
    put("breakfast", B);
    put("lunch", L);
    put("dinner", D);
    if (A.bath) away.push({ a: night - span(r, A.bath.len), b: night, away: "bath" });
    const free = (a, b) => away.every((x) => b + 15 <= x.a || a >= x.b + 15);
    if (WS != null && A.tea) { // 作業のあいだ、ときどきお茶をいれに
      let n = Math.round(span(r, cfg.tea_breaks));
      for (let i = 0; i < 20 && n > 0; i++) {
        const a = WS + 30 + r() * (WE - WS - 60), b = a + span(r, A.tea.len);
        if (free(a, b)) { away.push({ a, b, away: "tea" }); n--; }
      }
    } else if (cfg.outing && r() < cfg.outing.chance) { // お休みの日の午後に出かける
      const kind = OT.pickWeighted(r, cfg.outing.kinds), len = span(r, A[kind].len);
      const lo = (L ?? W + 240) + 60, hi = (D ?? night - 120) - 30 - len;
      for (let i = 0; i < 10 && hi > lo; i++) {
        const a = lo + r() * (hi - lo);
        if (free(a, a + len)) { away.push({ a, b: a + len, away: kind }); break; }
      }
    }
    // 重なりをけずる・起きている時間の中だけ
    away.sort((x, y) => x.a - y.a);
    let end = W;
    const blocks = [];
    for (const x of away) {
      x.a = Math.max(x.a, end, W);
      x.b = Math.min(x.b, S);
      if (x.b - x.a >= 3) { blocks.push(x); end = x.b; }
    }
    // いるあいだを、性格の重みで細かく分ける（作業開始・終了・寝る前で区切る）
    const kindAt = (t) => (t >= night ? "night" : WS != null && t >= WS && t < WE ? "work" : "free");
    const cuts = [WS, WE, night].filter((t) => t != null);
    const segs = [];
    let t = W;
    const fill = (a, b) => {
      while (b - a >= 1) {
        const stop = Math.min(b, a + span(r, cfg.act_len), ...cuts.filter((c) => c > a));
        const kind = kindAt(a);
        segs.push({ a, b: stop, kind, act: OT.pickWeighted(r, cfg.acts[kind] || cfg.acts.free) });
        a = stop;
      }
    };
    for (const x of blocks) { fill(t, x.a); segs.push({ ...x, kind: kindAt(x.a) }); t = x.b; }
    fill(t, S);
    segs.push({ a: S, b: Infinity, away: "sleep", kind: "night" }); // 次の日の起きるまで（下の now で切る）
    this.cache.set(key, { ver, segs });
    if (this.cache.size > 4) this.cache.delete(this.cache.keys().next().value);
    return segs;
  }
  // いまの状態。t は今日の 0 時からの分（ためしの時刻もそのまま使う）
  now(t = OT.nowHours() * 60) {
    const today = new Date(), y = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1);
    const tom = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1);
    const wakeOf = (d, shift) => this.plan(d)[0].a + shift;
    const find = (segs, shift, until) => {
      for (const s of segs) {
        const a = s.a + shift, b = Math.min(s.b + shift, until);
        if (t >= a && t < b) return { ...s, a, b };
      }
      return null;
    };
    const todayWake = wakeOf(today, 0);
    const prev = t < todayWake && find(this.plan(y), -1440, todayWake);
    if (prev) return prev;
    return find(this.plan(today), 0, wakeOf(tom, 1440)) || { a: t, b: todayWake, away: "sleep", kind: "night" };
  }
  // 次に画面の外へ行くかたまり（設定の「いまのようす」に出す）
  nextAway(t = OT.nowHours() * 60) {
    const today = new Date();
    for (const s of this.plan(today)) if (s.away && s.a > t) return s;
    return null;
  }
  label(s) {
    if (s.away) return (this.cfg.away[s.away] || {}).label || "";
    return (this.cfg.act_label || {})[s.act] || "";
  }
};
