// 表情：目と口のまわりだけの小さな絵を、呼吸する入れ物の中で差しかえる
// look＝本から目を上げてこちらを見てほほえむ・talk＝その目で口を動かす。そのあいだ瞬きは休む
// 自分から見るのは src/gaze.js（12/2 決まった）。話すのは src/talk.js から（12/2 頻度が決まった）と、設定の「ためし」
OT.Face = class {
  constructor(st, cfg, blink) {
    const holder = st.holders[cfg.on];
    this.blink = blink;
    this.parts = {};
    for (const [key, f] of Object.entries(cfg.parts)) this.parts[key] = OT.part(st, holder, f);
    this.timers = [];
  }
  set(keys) {
    for (const [k, img] of Object.entries(this.parts)) img.style.display = keys.includes(k) ? "block" : "none";
  }
  get busy() { return this.timers.length > 0; } // 表情の最中
  later(fn, ms) { this.timers.push(setTimeout(fn, ms)); }
  clear() { this.timers.forEach(clearTimeout); this.timers = []; }
  look(ms = 4200) {
    if (!this.parts.lookEyes) return;
    this.clear();
    if (this.blink) this.blink.stop();
    this.set(["lookEyes", "lookMouth"]);
    this.later(() => this.back(), ms);
  }
  talk(ms = 1800) {
    if (!this.parts.talkMouth) return this.look();
    this.look(ms + 1600);
    let t = 500, open = false;
    while (t < 500 + ms) {
      open = !open;
      const keys = ["lookEyes", open ? "talkMouth" : "lookMouth"];
      this.later(() => this.set(keys), t);
      t += 130 + Math.random() * 120;
    }
    this.later(() => this.set(["lookEyes", "lookMouth"]), t);
  }
  back() {
    this.clear();
    this.set([]);
    if (this.blink && !document.hidden) this.blink.schedule();
  }
};
