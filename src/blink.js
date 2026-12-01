// 瞬き：目のまわりだけの小さな絵（半・閉）を、呼吸する入れ物の中で差しかえる
// 開 → 半 → 閉 → 半 → 開。2〜6秒ごと、ときどき2回。見えないときは止める
OT.Blink = class {
  constructor(st, cfg) {
    const holder = st.holders[cfg.on];
    this.frames = cfg.frames.map((f) => {
      const img = OT.img(holder.el, f.src);
      const [x, y, w, h] = f.anchor;
      st.place(img, [x - holder.anchor[0], y - holder.anchor[1], w, h]);
      img.style.display = "none";
      return img;
    });
    this.timer = 0;
  }
  show(i) {
    this.frames.forEach((f, j) => (f.style.display = j === i ? "block" : "none"));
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
    if (document.hidden) return;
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
