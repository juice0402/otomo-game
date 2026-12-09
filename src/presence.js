// いる・いない：生活（src/life.js）のいまの状態を画面に出す（キャラの名前は知らない）
// 12/2 しょーくん：画面の外のあいだは、空の部屋＋時計の下に小さく「ごはん中」。ゆっくり消えて椅子の音
// ・ポモドーロの集中中は離れない（寝る時刻をすぎても、その集中が終わるまで起きてる）
// ・寝ているあいだはランプの光も弱く・湯気はいるときだけ・目線はいるときだけ
OT.Presence = class {
  constructor({ st, life, cfg, clock, daylight, steam }) {
    this.life = life;
    this.cfg = cfg;
    this.daylight = daylight;
    this.steam = steam;
    this.holder = st.holders[cfg.on];
    this.aways = [...st.el.querySelectorAll(".away-only")]; // 人がいないときだけ出す小物の所（人の層にふくまれていた所＝手の下のタブレットなど）
    this.withs = [...st.el.querySelectorAll(".with-person")]; // 人がいるときだけ出す所（12/7 原画の椅子の背もたれ・人と同じに出て消える）
    this.note = OT.el("div", "away-note", clock.el);
    this.cur = null; // いま画面に出している状態
    this.present = true;
    this.hooks = []; // (cur, prev, how) how＝"leave"（言う）→"gone"（消えはじめ）・"arrive"（出はじめ）→"return"（言う）・"act"・"set"
    this.timer = 0;
    this.pending = 0;
    OT.visHooks.push((hidden) => (hidden ? this.stop() : this.started && this.start(true))); // はじめての設定が終わるまでは始めない（12/9 総点検）
  }
  start(instant) {
    this.started = true;
    clearInterval(this.timer);
    this.update(instant);
    this.timer = setInterval(() => !document.hidden && this.update(false), 15000);
  }
  stop() { clearInterval(this.timer); }
  // 集中中は離れない（いまいるときだけ）
  held(s) {
    return this.present && s.away && OT.pomo && OT.pomo.focusing();
  }
  update(instant) {
    if (OT.CHECK) return this.show(true);
    // 設定「ためし」で時刻を動かしているあいだは、席をはずさない（12/3 しょーくん「姿の確認ができない」）。服はその時刻の服に（wardrobe が "test" で着がえる）
    if (OT.timeOverride != null) {
      const key = Math.round(OT.timeOverride * 60);
      if (this.testKey === key && this.present) return;
      this.testKey = key;
      this.cur = { ...this.life.now(), away: null, test: true };
      this.renderNote();
      this.syncLamp();
      clearTimeout(this.pending);
      this.show(true, true);
      this.emit(null, "test");
      return;
    }
    if (this.testKey != null) { this.testKey = null; this.cur = null; instant = true; } // ためしから「いまの時刻」にもどしたら、いまのようすへすぐに
    let s = this.life.now();
    if (this.held(s)) s = { ...(this.cur || s), away: null, held: true, act: (this.cur && this.cur.act) || "work", b: s.a };
    const prev = this.cur;
    const same = prev && prev.away === s.away && prev.act === s.act && prev.a === s.a;
    this.cur = s;
    this.renderNote();
    this.syncLamp();
    if (same && !instant) return;
    const was = this.present, want = !s.away;
    if (instant || !prev || was === want) {
      clearTimeout(this.pending);
      this.show(want, instant || !prev);
      this.emit(prev, was === want && prev && want ? "act" : "set");
      return;
    }
    if (!want) { // 出かける：ひとこと言ってから、ゆっくり消える
      const ms = this.emit(prev, "leave") || 0;
      clearTimeout(this.pending);
      this.pending = setTimeout(() => { this.show(false); this.emit(prev, "gone"); }, ms ? ms + 400 : 0);
    } else { // 戻る：ゆっくり出てから、ひとこと
      this.show(true);
      this.emit(prev, "arrive");
      clearTimeout(this.pending);
      this.pending = setTimeout(() => this.emit(prev, "return"), this.cfg.fade * 1000 + 1200);
    }
  }
  emit(prev, how) {
    let ms = 0;
    for (const f of this.hooks) ms = Math.max(ms, f(this.cur, prev, how) || 0);
    return ms;
  }
  // 人（入れ物ごと・瞬きと表情も中）を出す・消す。湯気とランプも
  show(on, instant) {
    if (this.present === on && !instant) return;
    this.present = on;
    this.syncLamp();
    const el = this.holder.el;
    const from = +(el.style.opacity || (el.style.display === "none" ? 0 : 1));
    const to = on ? 1 : 0;
    if (this.tw) { this.tw.cancel(); this.tw = null; } // 前の動きは止める（前の done があとから人を消さないように・12/9 総点検）
    if (on) { el.style.display = ""; for (const w of this.withs) w.style.display = ""; }
    if (!on) for (const a of this.aways) a.style.display = "";
    const apply = (k) => {
      const v = OT.lerp(from, to, k);
      el.style.opacity = String(v);
      for (const w of this.withs) w.style.opacity = String(v);
      for (const a of this.aways) a.style.opacity = String(1 - v); // 人と入れかわりに
    };
    const done = () => {
      el.style.opacity = to === 1 ? "" : "0";
      for (const w of this.withs) w.style.opacity = to === 1 ? "" : "0";
      if (!on) { el.style.display = "none"; for (const w of this.withs) w.style.display = "none"; }
      else for (const a of this.aways) a.style.display = "none";
    };
    if (instant) { apply(1); done(); } else this.tw = OT.tween(this.cfg.fade, apply, done);
    if (this.steam) { this.steam.want = on ? 1 : 0; if (instant) this.steam.fade = this.steam.want; }
  }
  // 寝ているあいだはランプを弱く（時間の色といっしょに焼きなおす）
  syncLamp() {
    const lamp = this.cur && this.cur.away === "sleep" && !this.present ? 0.2 : 1;
    if (OT.lampScale !== lamp) { OT.lampScale = lamp; this.daylight.apply(); }
  }
  renderNote() {
    const s = this.cur;
    if (!s || !s.away || OT.CHECK) { this.note.textContent = ""; return; }
    const label = this.life.label(s);
    this.note.textContent = Number.isFinite(s.b) ? `${label} ・ ${OT.hm(s.b)}ごろまで` : label;
  }
  // 設定の「いまのようす」
  describe() {
    const s = this.cur || this.life.now();
    const n = this.life.nextAway();
    const now = s.away ? this.life.label(s) : `${this.life.label(s) || "いる"}${s.held ? "（集中が終わるまで）" : ""}`;
    return n && !s.away ? `${now} ・ 次は ${this.life.label(n)} ${OT.hm(n.a)}ごろ` : now;
  }
};
