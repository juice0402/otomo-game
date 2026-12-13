// 覚えている話（12/2 しょーくん「全部おすすめで」「大ボリュームで」）：いっしょに過ごした毎日を端末の中だけに覚えて、あとでさりげなく話す
// 行間を残す：時刻や回数をそのまま言わず、気づいていることだけ。責めない・返事はいらない（台本の決まりは docs/lines.md）
// 覚えること（日ごと・keep_days 日）：はじめて開いた時刻・最後の時刻・開いていた分・終えた集中・終えたタスク（名前は5つまで）・ぜんぶ終わった
// キャラ自身の毎日も覚えている：きのうのお出かけ（生活の予定）・いま読んでいる本の進み（出会った日からの日数）
// 話すのは：おはよう・おかえりのあと（greet_after 秒）・自分からのひとことのうち chance の割合・集中やタスクの区切りの数（そのときのひとことのかわりに）
// 数字は chars/<キャラ>/life.json の memory。台本は when＝memory・mem＝話の種（下の topics）
const MEM_KEY = "otomo.memory.v1"; // 端末の中だけ（同期は未決定）
const realMin = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); }; // ためしの時刻ではなく、ほんとうの時刻で覚える
const isoAgo = (n) => { const d = new Date(); d.setDate(d.getDate() - n); return OT.isoDay(d); };

OT.Memory = class {
  constructor(cfg, life) {
    this.cfg = cfg;
    this.life = life;
    this.s = { days: {}, total: { focus: 0, tasks: 0 }, said: {}, firsts: {} };
    Object.assign(this.s, OT.load(OT.ckey(MEM_KEY), this.s)); // 12/13 こわれた保存で止まらない（Codex の報告の1）
    const DAY0 = { first: 0, last: 0, min: 0, focus: 0, tasks: 0, all: false, done: [] };
    this.s.days = Object.fromEntries(Object.entries(OT.pick(this.s.days, OT.isObj)).map(([k, d]) => { const x = OT.shape(d, DAY0); x.done = x.done.filter((n) => typeof n === "string"); return [k, x]; }));
    this.s.said = OT.pick(this.s.said, (x) => typeof x === "string" || Number.isFinite(x));
    this.s.firsts = OT.pick(this.s.firsts, (x) => typeof x === "string");
    this.timer = 0;
    this.greetTimer = 0;
    OT.memory = this;
  }
  attach(talk, bond, tasks) {
    this.talk = talk;
    this.bond = bond;
    this.tasks = tasks;
    OT.visHooks.push((hidden) => (hidden ? this.stop() : this.start()));
    if (!document.hidden) this.start();
  }
  start() {
    clearInterval(this.timer);
    if (OT.CHECK) return;
    this.today();
    this.save();
    this.timer = setInterval(() => this.minute(), 60000);
  }
  stop() { clearInterval(this.timer); clearTimeout(this.greetTimer); }
  save() { try { localStorage.setItem(OT.ckey(MEM_KEY), JSON.stringify(this.s)); } catch (e) { /* 何もしない */ } }
  today() {
    const k = OT.isoDay();
    let d = this.s.days[k];
    if (!d) {
      d = this.s.days[k] = { first: realMin(), last: realMin(), min: 0, focus: 0, tasks: 0, all: false, done: [] };
      const keys = Object.keys(this.s.days).sort();
      while (keys.length > this.cfg.keep_days) delete this.s.days[keys.shift()];
    }
    return d;
  }
  minute() {
    if (document.hidden || OT.CHECK) return;
    const d = this.today();
    d.last = realMin();
    d.min++;
    this.save();
  }
  first(k) { if (!this.s.firsts[k]) this.s.firsts[k] = OT.isoDay(); }
  // 区切り（main.js から）
  focus() { if (OT.CHECK) return; this.today().focus++; this.s.total.focus++; this.first("focus"); this.save(); }
  task(t) {
    if (OT.CHECK) return;
    const d = this.today();
    d.tasks++;
    this.s.total.tasks++;
    if (t && t.name) { d.done.push(t.name); if (d.done.length > 5) d.done.shift(); }
    this.first("task");
    this.save();
  }
  all() { if (OT.CHECK) return; this.today().all = true; this.first("all"); this.save(); }
  // 前に来た日（今日より前で、いちばん新しい日）
  prev() {
    const t = OT.isoDay(), ks = Object.keys(this.s.days).filter((k) => k < t && this.s.days[k].min > 0).sort();
    return ks.length ? { key: ks[ks.length - 1], ...this.s.days[ks[ks.length - 1]] } : null;
  }
  recent(n) { // 今日より前の n 日ぶん（来た日だけ）
    const t = OT.isoDay();
    return Object.keys(this.s.days).filter((k) => k < t && this.s.days[k].min > 0).sort().slice(-n).map((k) => this.s.days[k]);
  }
  streak() { // 今日まで続けて来た日数
    let n = 0;
    while (this.s.days[isoAgo(n)]) n++;
    return n;
  }
  // いま話せる種。mode＝greet（おはよう・おかえりのあと）・idle（自分からのひとこと）
  topics(mode) {
    const c = this.cfg, out = [], t = OT.isoDay(), d = this.today(), p = this.prev(), h = realMin();
    const add = (mem, inst, w, vars = {}) => { if (this.s.said[mem] !== inst) out.push({ mem, inst, w, vars }); };
    const early = h < 15 * 60; // きのうの話は、昼すぎまで
    if (p && p.key === isoAgo(1) && early) {
      if (p.last >= c.late || (d.first < 240 && mode === "greet")) add("y_late", t, 3);
      if (p.focus >= c.many_focus) add("y_focus", t, 2);
      if (p.all) add("y_all", t, 2);
      else if (p.done && p.done.length) add("y_task", t, 2, { task: p.done[p.done.length - 1] });
    }
    if (p && p.key < isoAgo(2) && mode === "greet") add("gap", t, 2, { days: OT.daysSince(p.key) });
    const carried = this.tasks ? this.tasks.today().filter((x) => x.carried && !x.done) : [];
    if (carried.length && early) add("carry", t, 2, { task: carried[0].name });
    const st = this.streak();
    if (c.streak.includes(st)) add("streak", `${st}:${t}`, 3, { days: st });
    if (d.first >= 240 && d.first <= 390 && h < 600) add("early", t, 1);
    const near = this.recent(5).filter((x) => Math.abs(x.first - d.first) <= 40).length;
    if (near >= 3 && h - d.first < 120) add("habit", t, 1);
    if (mode === "idle") {
      if (this.recent(5).filter((x) => x.last >= 23 * 60).length >= 3 && h >= 21 * 60) add("night_owl", isoAgo(new Date().getDay()), 1);
      if (d.min >= 360 && h >= 17 * 60) add("long_day", t, 1);
    }
    const B = this.bond && this.bond.s, since = (B && B.since) || {};
    if (B) {
      const md = OT.daysSince(B.met);
      if (c.met_days.includes(md)) add("met", "m" + md, 2, { days: md });
      if (since.name && OT.daysSince(since.name) >= 3 && OT.daysSince(since.name) <= 10) add("name_used", "n", 1);
      if (since.best && OT.daysSince(since.best) >= 1 && OT.daysSince(since.best) <= 6) add("best_new", "l", 2);
      // いま読んでいる本（book_days 日で1冊）：はじめ・まんなか・読み終わり
      const ph = md % c.book_days, bk = Math.floor(md / c.book_days);
      const bm = ph === 0 ? "book_new" : ph === Math.floor(c.book_days / 2) ? "book_mid" : ph === c.book_days - 1 ? "book_end" : null;
      if (bm && md > 0) add(bm, "b" + bk, 1);
    }
    // きのうのお出かけ（しおりの生活の予定から）
    if (this.life && early) {
      const y = new Date(); y.setDate(y.getDate() - 1);
      const out1 = this.life.plan(y).find((x) => x.away === "shop" || x.away === "walk");
      if (out1) add("her_out", t, 1, { away: out1.away });
    }
    return out;
  }
  // 話す（台本にその段の行がない種はとばす）。言えたら字幕の ms
  tell(mode) {
    if (!this.talk || OT.CHECK || !this.talk.box.hidden) return 0; // ほかのひとことが出ているあいだは話さない
    const cands = this.topics(mode);
    while (cands.length) {
      const i = +OT.pickWeighted(Math.random, Object.fromEntries(cands.map((x, j) => [j, x.w])));
      const c = cands.splice(i, 1)[0];
      const ms = this.talk.say("memory", { mem: c.mem, ...c.vars });
      if (ms) { this.s.said[c.mem] = c.inst; this.save(); return ms; }
    }
    return 0;
  }
  // おはよう・おかえりを言えたら、少しして思い出のひとこと
  afterGreet() {
    clearTimeout(this.greetTimer);
    this.greetTimer = setTimeout(() => this.tell("greet"), this.cfg.greet_after * 1000);
  }
  // 自分からのひとことのうち、chance の割合は思い出を話す
  idle() {
    const st = this.bond ? this.bond.stage : "work";
    return Math.random() < (this.cfg.chance[st] || 0) ? this.tell("idle") : 0;
  }
  // 集中・タスクの区切りの数（10回目など）。言えたら、そのときのひとことのかわり
  milestone(kind) {
    const n = this.s.total[kind === "focus" ? "focus" : "tasks"], list = kind === "focus" ? this.cfg.focus_total : this.cfg.task_total;
    const mem = kind + "_total";
    if (!list.includes(n) || this.s.said[mem] === "n" + n) return 0;
    const ms = this.talk ? this.talk.say("memory", { mem, count: n }) : 0;
    if (ms) { this.s.said[mem] = "n" + n; this.save(); }
    return ms;
  }
  // ためし（設定の「ためし」）：いまの段の思い出の行を1つ読む（覚えているかに関係なく・例の値で）
  testSay() {
    if (!this.talk) return 0;
    const keys = [...new Set(this.talk.lines.filter((L) => L.when === "memory").flatMap((L) => L.mem))].sort(() => Math.random() - 0.5);
    const ex = { task: "資料づくり", days: 7, count: 10, away: Math.random() < 0.5 ? "shop" : "walk" };
    for (const mem of keys) {
      const ms = this.talk.say("memory", { mem, ...ex, ...(mem === "met" ? { days: 45 } : {}) }, true);
      if (ms) return ms;
    }
    return 0;
  }
  // 思い出の日（設定の「生活」に出す。数ではなく日づけだけ）
  diary() {
    const B = (this.bond && this.bond.s) || {}, S = B.since || {}, F = this.s.firsts;
    return [
      [B.met, "はじめて会った日"], [F.focus, "はじめていっしょに集中した日"], [S.friend, "友だちになった日"],
      [S.name, "呼び名を決めた日"], [S.best, "親友になった日"],
    ].filter((x) => x[0]).sort((a, b) => (a[0] < b[0] ? -1 : 1));
  }
};
