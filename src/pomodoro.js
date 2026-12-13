// ポモドーロ：集中 25 分・休憩 5 分・4 回ごとに長い休憩 15 分（設定で変えられる）。画面はタイマーの板と集中の1行（src/ui-timer.js・12/10）
// 12/2 しょーくん：集中中は話さない・離れない。休憩に入ったら「そろそろ休憩にしない？」。
// 寝る時刻をすぎても、集中中なら終わるまで起きてる（区切りで生活を見なおす＝src/presence.js）
// 時刻は壁の時計で持つ（裏にいても進む・開きなおしても続く）。区切りは自動で次へ進む
const POMO_KEY = "otomo.pomo.v1";

OT.Pomodoro = class {
  constructor(clock) {
    this.cfg = { ...OT.POMO };
    this.run = null; // { phase: "focus"|"short"|"long", end, n（終えた集中の数）, left（一時停止の残り ms） }
    // 12/13 こわれた保存で NaN のタイマーが残らない（Codex の報告の2）：長さは設定の板と同じ範囲の整数・区切りは形がそろったときだけ
    const v = OT.load(POMO_KEY, {}), C = OT.isObj(v.cfg) ? v.cfg : {}, r = v.run;
    for (const [k, lo, hi] of [["focus", 5, 90], ["short", 1, 30], ["long", 5, 60], ["every", 2, 8]]) if (Number.isInteger(C[k]) && C[k] >= lo && C[k] <= hi) this.cfg[k] = C[k];
    if (OT.isObj(r) && ["focus", "short", "long"].includes(r.phase) && Number.isInteger(r.n) && r.n >= 0) {
      if (r.left == null && Number.isFinite(r.end)) this.run = { phase: r.phase, n: r.n, end: r.end };
      else if (Number.isFinite(r.left) && r.left >= 0) this.run = { phase: r.phase, n: r.n, end: Date.now() + r.left, left: r.left };
    }
    this.hooks = []; // (how) how＝"start"・"focus_end"・"break_end"・"stop"・"tick"
    this.timer = 0;
    OT.pomo = this;
    OT.visHooks.push((hidden) => (hidden ? clearInterval(this.timer) : this.wake()));
  }
  save() {
    try { localStorage.setItem(POMO_KEY, JSON.stringify({ cfg: this.cfg, run: this.run })); } catch (e) { /* 何もしない */ }
  }
  focusing() { return !!(this.run && this.run.phase === "focus" && this.run.left == null); }
  len(phase) { return this.cfg[phase] * 60000; }
  start() { this.begin("focus"); }
  // 12/10 UI の刷新：集中・休憩・長い休憩のどれからでも始める（とちゅうで切りかえたときは、終えた集中の数はそのまま）
  begin(phase = "focus") {
    this.run = { phase, end: Date.now() + this.len(phase), n: this.run ? this.run.n : 0 };
    this.save();
    this.wake();
    this.emit(phase === "focus" ? "start" : "begin");
  }
  // いまの区切りを、はじめからやりなおす（止めていたら止めたまま）
  reset() {
    const r = this.run;
    if (!r) return;
    if (r.left != null) r.left = this.len(r.phase); else r.end = Date.now() + this.len(r.phase);
    this.save();
    this.render();
    this.emit("reset");
  }
  // 次の区切りへとばす（とばした集中は、親密度・思い出には数えない＝"skip"）
  skip() {
    const r = this.run;
    if (!r) return;
    if (r.phase === "focus") { r.n++; r.phase = r.n % this.cfg.every === 0 ? "long" : "short"; } else r.phase = "focus";
    if (r.left != null) r.left = this.len(r.phase); else r.end = Date.now() + this.len(r.phase);
    this.save();
    this.render();
    this.emit("skip");
  }
  pause() {
    if (!this.run || this.run.left != null) return;
    this.run.left = Math.max(0, this.run.end - Date.now());
    this.save();
    clearInterval(this.timer); // 止めているあいだは毎秒うごかない（12/10 総デバッグ・軽く）
    this.render();
    this.emit("pause");
  }
  resume() {
    if (!this.run || this.run.left == null) return;
    this.run.end = Date.now() + this.run.left;
    delete this.run.left;
    this.save();
    this.wake();
    this.emit("resume");
  }
  stop() {
    this.run = null;
    this.save();
    clearInterval(this.timer);
    this.render();
    this.emit("stop");
  }
  // 区切りを進める。quiet＝裏にいたあいだの分（鈴とセリフなし）
  step(quiet) {
    const r = this.run;
    let how;
    if (r.phase === "focus") {
      r.n++;
      r.phase = r.n % this.cfg.every === 0 ? "long" : "short";
      how = "focus_end";
    } else {
      r.phase = "focus";
      how = "break_end";
    }
    r.end += this.len(r.phase);
    this.save();
    if (!quiet) this.emit(how);
    return how;
  }
  wake() {
    clearInterval(this.timer);
    if (!this.run) return this.render();
    if (this.run.left == null) {
      // 裏にいたあいだ・閉じていたあいだに過ぎた区切りは、だまって進める（鈴とセリフなし）
      // 裏にいたあいだに終えた集中は、はじめの1回だけ数える（親密度・思い出。鈴とセリフなし・12/9 総点検。あとは自動で進んだだけなので数えない）
      let counted = false;
      for (let i = 0; i < 500 && Date.now() >= this.run.end; i++) if (this.step(true) === "focus_end" && !counted) { counted = true; this.emit("focus_end_quiet"); }
      if (Date.now() >= this.run.end) this.run.end = Date.now() + this.len(this.run.phase); // とても長くあいたとき：毎秒鳴りつづけないように（12/9 総点検）
    }
    this.render();
    if (this.run.left == null) this.timer = setInterval(() => this.tick(), 1000); // 止めているときは動かさない
  }
  tick() {
    if (!this.run) return clearInterval(this.timer);
    if (this.run.left == null && Date.now() >= this.run.end) this.step(false);
    this.render();
  }
  left() {
    if (!this.run) return this.len("focus");
    return this.run.left != null ? this.run.left : Math.max(0, this.run.end - Date.now());
  }
  name() {
    return !this.run ? "" : this.run.phase === "focus" ? "集中" : this.run.phase === "long" ? "長い休憩" : "休憩";
  }
  text(ms = this.left()) {
    const s = Math.ceil(ms / 1000);
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }
  render() {
    this.emit("tick");
  }
  emit(how) { for (const f of this.hooks) f(how); }
};
