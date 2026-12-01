// 表情：目と口のまわりだけの小さな絵を、呼吸する入れ物の中で差しかえる
// look＝本から目を上げてこちらを見てほほえむ・talk＝その目で口を動かす。そのあいだ瞬きは休む
// いつ・どれくらい見るか／話すかは未決定（仕様書 §19 の会話の頻度）なので、いまは設定の「ためし」からだけ
OT.Face = class {
  constructor(st, cfg, blink) {
    const holder = st.holders[cfg.on];
    this.blink = blink;
    this.parts = {};
    for (const [key, f] of Object.entries(cfg.parts)) {
      const img = OT.img(holder.el, f.src);
      const [x, y, w, h] = f.anchor;
      st.place(img, [x - holder.anchor[0], y - holder.anchor[1], w, h]);
      img.style.display = "none";
      this.parts[key] = img;
    }
    this.timers = [];
  }
  set(keys) {
    for (const [k, img] of Object.entries(this.parts)) img.style.display = keys.includes(k) ? "block" : "none";
  }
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
