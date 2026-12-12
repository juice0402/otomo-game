// 画面のようす（12/10 UI の刷新・しょーくんの2枚のイメージ）
// ・ふだん：右上の時計と日付・左下のキャラの札（●・名前・いまのこと）だけ。部屋をさわると板（src/ui-panel.js）
//   12/10 夜 しょーくん「画面左下の顔アイコンはいらない！」→ 顔の丸い絵はなくした
// ・集中中（ポモドーロが動いている）：右上は、ふだんの時計のかわりに輪の時計（src/ui-timer.js）。ずっと出す・部屋をさわると板
//   12/12 しょーくん「集中のときの時計も一種類でいい・右下の丸の時計を右上に」→ 1行と右下の時計はなくした。isBig＝輪の時計を出しているか（ui-big）
// ・色はキャラごと（scene の ui：accent＝線と字・deep＝えらんだ所のぬり・glass＝板の地の色）
const SHORT = { work: "作業中", read: "読書中", draw: "お絵かき中", code: "開発中", tea: "ひと息中", rest: "ひと休み中" };

OT.UI = class {
  constructor(root, { scene, presence, pomo, clock, menu }) {
    Object.assign(this, { root, presence, pomo, clock, menu });
    const c = scene.ui || {}, css = document.documentElement.style;
    if (c.accent) css.setProperty("--accent", c.accent);
    if (c.deep) css.setProperty("--accent-deep", c.deep);
    if (c.glass) css.setProperty("--glass", c.glass);
    this.isBig = false;
    // 左下のキャラの札
    this.tag = OT.el("div", "ctag ui", root);
    this.tag.innerHTML = `<span class="ct-dot" aria-hidden="true"></span><span class="ct-text"><b class="ct-name"></b><span class="ct-sep" aria-hidden="true">•</span><span class="ct-now"></span></span>`;
    // 部屋をさわる：板を開く（集中中も）・板を開いているとき＝閉じる
    // 押したボタンの中身を書きかえると（一時停止 → つづけるの印）、押した所が外れて部屋をさわったことになる → 押したときの道すじ（composedPath）で見る
    const UI_SEL = "button,a,input,select,label,textarea,.menu,.pop,.setup,.say";
    root.addEventListener("click", (e) => {
      if (e.composedPath().some((n) => n.matches && n.matches(UI_SEL))) return;
      this.tap();
    });
    menu.hooks.push((how) => { if (how !== "close") this.renderStatus(); this.state(); });
    presence.hooks.push(() => { this.renderStatus(); return 0; });
    clock.hooks.push(() => { this.renderStatus(); this.renderSky(); });
    if (OT.world) OT.world.hooks.push(() => this.renderSky());
    this.renderStatus();
  }
  tap() {
    if (this.menu.isOpen) return this.menu.close();
    this.menu.open();
  }
  // ポモドーロが動いているか：動いていて板が閉じているあいだ、右上に輪の時計（ui-big）
  state() {
    const run = !!this.pomo.run, show = run && !this.menu.isOpen;
    this.root.classList.toggle("ui-run", run);
    if (show !== this.isBig) { this.isBig = show; this.root.classList.toggle("ui-big", show); if (show && this.timer) this.timer.render(); }
  }
  // いまのキャラ：札（左下）
  status() {
    const P = this.presence, s = P.cur || P.life.now(), name = P.cfg.name || "";
    const label = P.life.label(s);
    if (s.away) {
      const until = Number.isFinite(s.b) ? `${OT.hm(s.b)}ごろまで` : "";
      return { name, away: true, short: until ? `${label}・${OT.hm(s.b)}まで` : label, now: until ? `${label}（${until}）` : label, next: "" };
    }
    const n = P.life.nextAway();
    return { name, away: false, short: SHORT[s.act] || "作業中", now: label || "いっしょにいます", next: n ? `次は ${P.life.label(n)}　${OT.hm(n.a)}ごろ` : "" };
  }
  renderStatus() {
    const s = this.status();
    const set = (el, t) => { if (el.textContent !== t) el.textContent = t; };
    set(this.tag.querySelector(".ct-name"), s.name);
    set(this.tag.querySelector(".ct-now"), s.short);
    this.tag.classList.toggle("is-away", s.away);
  }
  // 板の上の天気：いまの天気と、次に変わる時刻（窓の外の天気・src/world.js）
  renderSky() {
    const W = OT.world, el = this.menu.q("[data-sky]");
    if (!W || !el || !W.kind) return;
    const name = { clear: "晴れ", cloudy: "くもり", rain: "雨", snow: "雪" };
    let text = W.storm > 0 ? "雷雨" : name[W.kind];
    if (!W.test.weather && !W.flat()) {
      const d = W.now(), h = d.getHours() + d.getMinutes() / 60;
      const nx = W.plan(d).find(([hh, k], i) => i && hh > h && k !== W.kind);
      if (nx) text += ` → ${OT.hm(nx[0] * 60)}から${name[nx[1]]}`;
    }
    const icon = W.storm > 0 ? "thunder" : W.kind;
    if (el.dataset.k !== icon + text) { el.dataset.k = icon + text; el.innerHTML = OT.icon(icon) + `<span>${text}</span>`; } // 変わったときだけ
  }
};
