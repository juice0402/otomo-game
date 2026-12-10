// 画面のようす（12/10 UI の刷新・しょーくんの2枚のイメージ）
// ・ふだん：右上の時計と日付・左下のキャラの札（顔・いる／いない・いまのこと）だけ。部屋をさわると板（src/ui-panel.js）
// ・集中中（ポモドーロが動いている）：右上の時計の下に1行 → さわると大きい時計（src/ui-timer.js）。大きい時計は 15 秒さわらないと1行にもどる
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
    this.tag.innerHTML = `<canvas class="avatar" width="96" height="96" aria-hidden="true"></canvas><span class="ct-dot" aria-hidden="true"></span><span class="ct-text"><b class="ct-name"></b><span class="ct-sep" aria-hidden="true">•</span><span class="ct-now"></span></span>`;
    this.avatars = [this.tag.querySelector("canvas")];
    this.rows = [];
    // 部屋をさわる：ふだん＝板・集中中＝大きい時計の出し入れ・板を開いているとき＝閉じる
    // 押したボタンの中身を書きかえると（一時停止 → つづけるの印）、押した所が外れて部屋をさわったことになる → 押したときの道すじ（composedPath）で見る
    const UI_SEL = "button,a,input,select,label,textarea,.menu,.pop,.setup,.say";
    root.addEventListener("click", (e) => {
      if (e.composedPath().some((n) => n.matches && n.matches(UI_SEL))) return;
      this.tap();
    });
    root.addEventListener("pointerdown", (e) => { if (this.isBig && e.target.closest(".fbig")) this.arm(); });
    menu.hooks.push((how) => { if (how === "open") this.big(false); if (how !== "close") { this.renderStatus(); this.drawAvatar(); } this.state(); });
    presence.hooks.push(() => { this.renderStatus(); clearTimeout(this.avTm); this.avTm = setTimeout(() => this.drawAvatar(), 1800); return 0; });
    clock.hooks.push(() => { this.renderStatus(); this.renderSky(); });
    if (OT.world) OT.world.hooks.push(() => this.renderSky());
    if (OT.wardrobe) OT.wardrobe.hooks.push(() => { clearTimeout(this.avTm); this.avTm = setTimeout(() => this.drawAvatar(), 1500); });
    OT.afterPaint(() => this.drawAvatar());
    setInterval(() => !document.hidden && this.drawAvatar(), 60000); // 時間の色・服が変わったぶん
    this.renderStatus();
  }
  tap() {
    if (this.menu.isOpen) return this.menu.close();
    if (this.pomo.run) return this.big(!this.isBig);
    this.menu.open();
  }
  big(on) {
    const want = !!on && !!this.pomo.run && !this.menu.isOpen;
    clearTimeout(this.bigTm);
    if (want !== this.isBig) { this.isBig = want; this.root.classList.toggle("ui-big", want); if (want && this.timer) this.timer.render(); }
    if (want) this.arm();
  }
  arm() { clearTimeout(this.bigTm); this.bigTm = setTimeout(() => this.big(false), 15000); }
  // ポモドーロが動いているか（集中の1行を出す）
  state() {
    const run = !!this.pomo.run;
    this.root.classList.toggle("ui-run", run);
    if (!run && this.isBig) this.big(false);
  }
  // いまのキャラ：札（左下）と、タイマーの板の下の行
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
  whoRow(el) {
    el.innerHTML = `<canvas class="avatar" width="96" height="96" aria-hidden="true"></canvas><p><span class="who-now"></span><span class="who-next"></span></p>`;
    this.avatars.push(el.querySelector("canvas"));
    this.rows.push(el);
    this.renderStatus();
  }
  renderStatus() {
    const s = this.status();
    const set = (el, t) => { if (el.textContent !== t) el.textContent = t; };
    set(this.tag.querySelector(".ct-name"), s.name);
    set(this.tag.querySelector(".ct-now"), s.short);
    this.tag.classList.toggle("is-away", s.away);
    for (const r of this.rows) {
      set(r.querySelector(".who-now"), `いまの${s.name}：${s.now}`);
      set(r.querySelector(".who-next"), s.next);
    }
  }
  // 板の上の天気：いまの天気と、次に変わる時刻（窓の外の天気・src/world.js）
  renderSky() {
    const W = OT.world, el = this.menu.q("[data-sky]");
    if (!W || !el) return;
    const name = { clear: "晴れ", cloudy: "くもり", rain: "雨", snow: "雪" };
    let text = W.storm > 0 ? "雷雨" : name[W.kind];
    if (!W.test.weather && !W.flat()) {
      const d = W.now(), h = d.getHours() + d.getMinutes() / 60;
      const nx = W.plan(d).find(([hh, k], i) => i && hh > h && k !== W.kind);
      if (nx) text += ` → ${OT.hm(nx[0] * 60)}から${name[nx[1]]}`;
    }
    const html = OT.icon(W.storm > 0 ? "thunder" : W.kind) + `<span>${text}</span>`;
    if (el.innerHTML !== html) el.innerHTML = html;
  }
  // 顔の丸い絵：いまの部屋と人の層（時間の色が焼いてある canvas）から、顔のまわりを切りだす。人がいないあいだは前の絵のまま
  drawAvatar() {
    const B = OT.bake;
    if (!B) return;
    const faces = B.items.filter((it) => it.kind === "face");
    if (!faces.length) return;
    const x0 = Math.min(...faces.map((f) => f.X0)), x1 = Math.max(...faces.map((f) => f.X0 + f.w * f.S));
    const y0 = Math.min(...faces.map((f) => f.Y0)), y1 = Math.max(...faces.map((f) => f.Y0 + f.h * f.S));
    const size = Math.max(x1 - x0, y1 - y0) * 2.1, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2 - size * 0.04;
    const shown = (it) => it.el.width > 1 && it.el.offsetParent !== null && it.X0 <= cx && cx <= it.X0 + it.w * it.S && it.Y0 <= cy && cy <= it.Y0 + it.h * it.S;
    const people = B.items.filter((it) => it.person && (it.kind === "" || it.kind === "outfit") && shown(it));
    if (!people.length) return;
    const cv = this.avatars[0], g = cv.getContext("2d"), W = cv.width;
    const put = (it) => g.drawImage(it.el, (cx - size / 2 - it.X0) / it.S, (cy - size / 2 - it.Y0) / it.S, size / it.S, size / it.S, 0, 0, W, W);
    g.clearRect(0, 0, W, W);
    try {
      if (B.roomIt && B.roomIt.el.width > 1) put(B.roomIt);
      put(people[people.length - 1]); // いちばん上に見えている人（服）
    } catch (e) { return; }
    for (const c of this.avatars.slice(1)) { const g2 = c.getContext("2d"); g2.clearRect(0, 0, c.width, c.height); g2.drawImage(cv, 0, 0, c.width, c.height); }
    this.tag.classList.add("has-face");
  }
};
