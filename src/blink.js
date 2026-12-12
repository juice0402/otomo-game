// 瞬き：目のまわりだけの小さな絵（半・閉）を、呼吸する入れ物の中で差しかえる
// 開 → 半 → 閉 → 半 → 開。2〜6秒ごと、ときどき2回。見えないときは止める
OT.Blink = class {
  constructor(st, cfg) {
    const holder = st.holders[cfg.on];
    this.frames = cfg.frames.map((f) => OT.part(st, holder, f));
    // 服ごとの閉じた目（12/10・src/face.js と同じ）：半分の目はない（閉じた目をうすく重ねると二重に見えた）→ 半の間も閉じた目
    this.wear = {};
    for (const [w, fs] of Object.entries(cfg.wear || {})) this.wear[w] = fs.map((f) => OT.part(st, holder, f, "face_wear"));
    this.timer = 0;
  }
  get boxes() { return [...this.frames, ...Object.values(this.wear).flat()]; }
  prepare(w, bake) {
    if (!bake.started) { if (!OT.CHECK) OT.afterPaint(() => this.prepare(OT.wardrobe ? OT.wardrobe.now : w, bake)); return; }
    for (const [k, fs] of Object.entries(this.wear)) for (const f of fs) { if (k === w) bake.need(f.bakeItem); else if (bake.started) bake.drop(f.bakeItem); }
  }
  // i：-1＝開・0＝半・frames.length−1＝閉
  show(i) {
    const own = this.wear[OT.wardrobe ? OT.wardrobe.now : "base"];
    const pick = i < 0 ? null : own ? own[0] : this.frames[i];
    for (const f of this.boxes) {
      f.style.display = f === pick ? "block" : "none";
    }
  }
  once(done) {
    const [half, shut] = [0, this.frames.length - 1];
    const steps = [[half, 55], [shut, 85], [half, 55], [-1, 0]];
    let k = 0;
    const next = () => {
      const [i, ms] = steps[k++];
      this.show(i);
      if (i >= 0) this.timer = setTimeout(next, ms);
      else done();
    };
    next();
  }
  schedule() {
    clearTimeout(this.timer);
    if (document.hidden || OT.SHOT) return; // ストアのスクショの場面は瞬きしない（12/12【ios】：目を閉じて写った）
    const wait = 2000 + Math.random() * 4000;
    this.timer = setTimeout(() => {
      this.once(() => {
        if (Math.random() < 0.18) this.timer = setTimeout(() => this.once(() => this.schedule()), 160);
        else this.schedule();
      });
    }, wait);
  }
  stop() {
    clearTimeout(this.timer);
    this.show(-1);
  }
};
