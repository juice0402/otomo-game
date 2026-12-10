// 時計：ふつうの文字。1分に1回だけ書きかえる。数字は OFL のフォント（数字だけ）
// 12/10 UI の刷新：右上の時計（ふだん・集中中）と、板の上の時計（src/ui-panel.js）の2か所に同じ時刻を書く（add）
OT.Clock = class {
  constructor(root) {
    this.el = OT.el("div", "clock ui", root);
    this.el.innerHTML = `<div class="clock-row"><b class="clock-time"></b><i class="clock-bar" aria-hidden="true"></i><span class="clock-date"></span></div>`;
    this.views = [];
    this.add(this.el.querySelector(".clock-time"), this.el.querySelector(".clock-date"));
    this.hooks = []; // 書きかえたとき（天気の行など・src/ui.js）
    this.timer = 0;
    OT.visHooks.push((hidden) => (hidden ? clearTimeout(this.timer) : this.start())); // スリープから戻ったらすぐ今の時刻に（12/9 総点検）
  }
  add(time, date) { this.views.push({ time, date }); if (this.text) this.render(); }
  render() {
    const d = new Date();
    let h = d.getHours(), m = d.getMinutes();
    if (OT.timeOverride != null) {
      h = Math.floor(OT.timeOverride) % 24;
      m = Math.floor((OT.timeOverride % 1) * 60);
    }
    const wd = "日月火水木金土"[d.getDay()];
    this.text = `${h}:${String(m).padStart(2, "0")}`;
    const date = `${d.getMonth() + 1}月${d.getDate()}日（${wd}）`;
    for (const v of this.views) {
      if (v.time.textContent !== this.text) v.time.textContent = this.text;
      if (v.date && v.date.textContent !== date) v.date.textContent = date;
    }
    for (const f of this.hooks) f();
  }
  start() {
    clearTimeout(this.timer);
    this.render();
    const d = new Date();
    const wait = (60 - d.getSeconds()) * 1000 - d.getMilliseconds() + 30;
    this.timer = setTimeout(() => this.start(), wait);
  }
};
