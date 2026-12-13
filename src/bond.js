// 関係が育つ：いっしょに過ごした日・時間・終えた集中・終えたタスクで親密度が少しずつふえ、段が進む（キャラの名前は知らない）
// 12/2 しょーくん：はじめに関係は選ばない（敬語の作業仲間から）。友だちまで約2週間・特別な一歩まで約1〜2か月。
// 1日にふえる上限つき・下がらない。友だちになったら呼び名を聞く。特別な一歩で親友になる（キャラのひとことだけ・選ぶカードはない）。
// 12/12 しょーくん：恋愛はなくした（App Store の年齢区分「出会い系と恋愛系」に当たると 18+ になるため）。恋人の段・告白・恋人になってからの記念日はない。
// 親密度の数やゲージは画面に出さない（仕様書 §6）。数字はキャラごとのデータ（chars/<キャラ>/life.json の bond）
const BOND_KEY = "otomo.bond.v1"; // 端末の中だけ
// 12/12 呼び名の「いまはいい」のあと、もう1回だけキャラから聞くまでの日数（関係の欄を板から消したので、ここが2回目の入り口）
const BOND_AGAIN = { name: 7 };
const dayOf = (iso) => new Date(iso + "T00:00:00");
const midnight = () => { const t = new Date(); return new Date(t.getFullYear(), t.getMonth(), t.getDate()); };
OT.daysSince = (iso) => Math.round((midnight() - dayOf(iso)) / 86400000); // 何日目（同じ日は 0）
OT.monthsSince = (iso) => { // まる何か月
  const a = dayOf(iso), b = midnight();
  let m = (b.getFullYear() - a.getFullYear()) * 12 + b.getMonth() - a.getMonth();
  const last = new Date(b.getFullYear(), b.getMonth() + 1, 0).getDate();
  if (b.getDate() < Math.min(a.getDate(), last)) m--;
  return Math.max(0, m);
};
// 毎月の同じ日なら何か月目（ちがう日は 0）。31日はない月の最後の日に
OT.monthsOn = (iso) => {
  const a = dayOf(iso), b = midnight();
  const last = new Date(b.getFullYear(), b.getMonth() + 1, 0).getDate();
  return b.getDate() === Math.min(a.getDate(), last) ? OT.monthsSince(iso) : 0;
};

OT.Bond = class {
  constructor(cfg, root) {
    this.cfg = cfg;
    this.root = root;
    this.s = this.fresh();
    Object.assign(this.s, OT.load(OT.ckey(BOND_KEY), this.s)); // 12/13 こわれた保存で止まらない（Codex の報告の1）
    this.s.got = OT.pick(this.s.got, Number.isFinite);
    this.s.said = OT.pick(this.s.said, (x) => typeof x === "string");
    this.s.since = OT.pick(this.s.since, (x) => typeof x === "string");
    if (!["work", "friend", "best", "lover"].includes(this.s.stage)) this.s.stage = "work";
    // 12/12 前のセーブの恋人の段は親友に（日づけもそのまま）。「このままで」は友だちのまま＝特別な一歩の点で親友になる
    if (this.s.stage === "lover") this.s.stage = "best";
    if (this.s.since && this.s.since.lover && !this.s.since.best) this.s.since.best = this.s.since.lover;
    this.queue = [];
    this.timer = 0;
    this.card = null;
    this.hooks = []; // (how) how＝"change"
    OT.bond = this;
  }
  fresh() { return { value: 0, stage: "work", name: "", asked: false, met: OT.isoDay(), day: "", got: {}, min: 0, said: {}, since: {} }; }
  // 段が進んだ日（思い出・記念日に使う）。前のセーブにはないので、あとから足す
  mark(k) { if (!this.s.since) this.s.since = {}; if (!this.s.since[k]) this.s.since[k] = OT.isoDay(); }
  get stage() { return this.s.stage; }
  get value() { return this.s.value; }
  get name() { return this.s.name; }
  // つなぐ（セリフ・いる／いない）。見えているあいだ 1 分ごとに数える
  attach(talk, presence) {
    this.talk = talk;
    this.presence = presence;
    OT.visHooks.push((hidden) => (hidden ? clearInterval(this.timer) : this.start()));
    presence.hooks.push((cur, prev, how) => { if (how === "return" || how === "set") setTimeout(() => this.tryEvent(), 9000); return 0; });
  }
  start() {
    clearInterval(this.timer);
    if (OT.CHECK || !OT.lifeSettings.setup) return;
    this.gain("open");
    this.anniversary();
    this.check();
    this.timer = setInterval(() => this.minute(), 60000);
  }
  save() {
    try { localStorage.setItem(OT.ckey(BOND_KEY), JSON.stringify(this.s)); } catch (e) { /* 何もしない */ }
    for (const f of this.hooks) f("change");
  }
  newDay() {
    const d = OT.isoDay();
    if (this.s.day !== d) { this.s.day = d; this.s.got = {}; this.s.min = 0; }
  }
  // 親密度をふやす。kind＝open（その日はじめて）・time（いっしょにいた時間）・focus（集中を終えた）・task（タスクを終えた）
  gain(kind, force) {
    if (OT.CHECK) return;
    this.newDay();
    const g = this.cfg.gain[kind];
    if (!g) return;
    const got = this.s.got, total = Object.values(got).reduce((a, b) => a + b, 0);
    const add = force ? g[0] : Math.min(g[0], g[1] - (got[kind] || 0), this.cfg.day_cap - total);
    if (add <= 0) return;
    got[kind] = (got[kind] || 0) + add;
    this.s.value += add;
    this.save();
    this.check();
  }
  minute() {
    if (document.hidden) return;
    if (this.presence.present && !(this.presence.cur && this.presence.cur.away)) {
      this.newDay();
      this.s.min++;
      if (this.s.min % this.cfg.time_every === 0) this.gain("time"); else this.save();
    }
    this.tryEvent();
  }
  // 段の出来事をならべる（順番に1つずつ）
  check() {
    const s = this.s, T = this.cfg.at;
    const want = (e) => { if (!this.queue.includes(e)) this.queue.push(e); };
    if (s.stage === "work" && s.value >= T.friend) want("friend");
    if (s.stage !== "work" && !s.asked && s.value >= T.name) want("ask");
    if (s.stage === "friend" && s.value >= T.special) want("stage_best");
    // もう1回（1回だけ）。前のセーブで日づけがなければ、きょうから数える
    const ag = { ...BOND_AGAIN, ...(this.cfg.again || {}) };
    if (s.asked && !s.name && !s.skipAt) { s.skipAt = OT.isoDay(); this.save(); }
    if (s.stage !== "work" && s.asked && !s.name && !s.nameAgain && OT.daysSince(s.skipAt) >= ag.name) want("ask_again");
    this.tryEvent();
  }
  // 記念日（出会った日から N 日目・2年目からの毎年の同じ日・キャラの誕生日）。その日に1回
  anniversary() {
    const today = new Date(), keys = [];
    const days = OT.daysSince(this.s.met);
    if (this.cfg.anniv.includes(days)) keys.push(String(days));
    if (`${today.getMonth() + 1}-${today.getDate()}` === this.cfg.birthday) keys.push("birthday");
    const mo = OT.monthsOn(this.s.met); // 1年目は 365 日目の行（同じ日になるので Y は2年目から）
    if (mo >= 24 && mo % 12 === 0) keys.push("Y");
    for (const k of keys) if (this.s.said[k] !== OT.isoDay() && !this.queue.includes("anniv:" + k)) this.queue.push("anniv:" + k);
  }
  // いつから（日数・月数・年数）。台本の {days}・{months}・{years}
  counts() {
    const mo = OT.monthsSince(this.s.met); // 出会ってから
    return { days: OT.daysSince(this.s.met), months: mo, years: Math.floor(mo / 12) };
  }
  // いて・集中していなくて・話していないときだけ
  ready() {
    const p = this.presence, t = this.talk;
    return !document.hidden && p && p.present && !(p.cur && p.cur.away) && !(OT.pomo && OT.pomo.focusing())
      && !(t.face && t.face.busy) && t.box.hidden && !this.card && OT.lifeSettings.setup && !OT.CHECK;
  }
  tryEvent() {
    if (!this.queue.length || !this.ready()) return;
    const e = this.queue.shift();
    if (e.startsWith("anniv:")) {
      const k = e.slice(6);
      if (this.s.said[k] === OT.isoDay()) return this.tryEvent(); // もう言った
      this.s.said[k] = OT.isoDay();
      this.save();
      this.talk.say("anniv", { anniv: k, ...this.counts() }, true);
    } else this[e]();
  }
  // 友だちに（言い方がくだけた形に）
  friend() {
    this.s.stage = "friend";
    this.mark("friend");
    this.save();
    this.talk.say("stage_friend", {}, true);
  }
  // 呼び名を聞く
  ask() {
    const ms = this.talk.say("ask_name", {}, true) || 0;
    setTimeout(() => this.ask_card(), ms);
  }
  // 呼び名をもう1回聞く（「いまはいい」のあと・1回だけ）
  ask_again() {
    this.s.nameAgain = true;
    this.save();
    const ms = this.talk.say("ask_name_again", {}, true) || 0;
    setTimeout(() => this.ask_card(), ms);
  }
  ask_card() {
    const c = this.open(`<p class="setup-lead">${this.cfg.who}に、なんて呼んでもらう？</p>
      <input type="text" maxlength="12" name="name" placeholder="呼び名" aria-label="呼び名" autocomplete="nickname">
      <div class="card-btns"><button type="button" data-skip>いまはいい</button><button type="submit" class="setup-go">これで</button></div>`);
    c.querySelector("[data-skip]").addEventListener("click", () => { this.close(); this.s.asked = true; if (!this.s.skipAt) this.s.skipAt = OT.isoDay(); this.save(); this.talk.say("name_skip", {}, true); });
    c.addEventListener("submit", (e) => {
      e.preventDefault();
      const v = c.name.value.trim().slice(0, 12);
      if (!v) return;
      this.close();
      this.setName(v);
      this.talk.say("name_set", { name: v }, true);
    });
    setTimeout(() => c.name.focus(), 50);
  }
  setName(v) { this.s.name = v; this.s.asked = true; this.mark("name"); this.save(); }
  // 特別な一歩：親友に（12/12 恋愛はなくした・カードはなく、キャラのひとことだけ）
  stage_best() {
    this.s.stage = "best";
    this.mark("best");
    this.save();
    this.talk.say("stage_best", {}, true);
  }
  open(html) {
    const box = OT.el("div", "setup bond-card", this.root);
    box.innerHTML = `<form class="setup-card">${html}</form>`;
    this.card = box;
    this.root.classList.add("ui-card"); // 縦の画面ではカードのあいだ字幕を出さない（src/ui.css）
    return box.querySelector("form");
  }
  close() { if (this.card) this.card.remove(); this.card = null; this.root.classList.remove("ui-card"); setTimeout(() => this.tryEvent(), 15000); }
  // ためし（設定の「ためし」から）：1日分ふやす・はじめにもどす
  testDay() { this.s.value += this.cfg.day_cap; this.save(); this.check(); }
  testReset() { this.s = this.fresh(); this.queue = []; this.save(); }
  label() { return (OT.RELATIONS.find((r) => r[0] === this.s.stage) || [, ""])[1]; }
};
