// 時計：ふつうの文字。1分に1回だけ書きかえる。数字は OFL のフォント（数字だけ）
OT.Clock = class {
  constructor(root) {
    this.el = OT.el("div", "clock", root);
    this.time = OT.el("div", "clock-time", this.el);
    this.date = OT.el("div", "clock-date", this.el);
    this.timer = 0;
    OT.visHooks.push((hidden) => (hidden ? clearTimeout(this.timer) : this.start())); // スリープから戻ったらすぐ今の時刻に（12/9 総点検）
  }
  render() {
    const d = new Date();
    let h = d.getHours(), m = d.getMinutes();
    if (OT.timeOverride != null) {
      h = Math.floor(OT.timeOverride) % 24;
      m = Math.floor((OT.timeOverride % 1) * 60);
    }
    this.time.textContent = `${h}:${String(m).padStart(2, "0")}`;
    const wd = "日月火水木金土"[d.getDay()];
    this.date.textContent = `${d.getMonth() + 1}月${d.getDate()}日（${wd}）`;
  }
  start() {
    clearTimeout(this.timer);
    this.render();
    const d = new Date();
    const wait = (60 - d.getSeconds()) * 1000 - d.getMilliseconds() + 30;
    this.timer = setTimeout(() => this.start(), wait);
  }
};
