// タイマー（12/10 UI の刷新・1枚目のイメージ）：板の「タイマー」＝集中・休憩・長い休憩・輪の時計・リセット・スキップ・はじめる／止める・今日の作業と次の休憩・いまのキャラ
// 集中中（2枚目のイメージ・しょーくん「ポモドーロが開始したあとは画面を邪魔しないタスクの1行だけ」）：右上の時計の下に1行 → さわると大きい時計（src/ui.js が出し入れ）
const RR = 94, RLEN = 2 * Math.PI * RR; // 板の輪
const BR = 47, BLEN = 2 * Math.PI * BR; // 大きい時計の輪（viewBox 100）
const PH = { focus: ["leaf", "集中"], short: ["cup", "休憩"], long: ["sofa", "長い休憩"] };

OT.Timer = class {
  constructor(menu, pomo, tasks, clock, ui) {
    Object.assign(this, { menu, pomo, tasks, ui });
    this.pick = "focus"; // 止まっているときに選んでいる区切り
    const pane = (this.pane = menu.panes.timer);
    pane.innerHTML = `
      <div class="phases cascade" role="group" aria-label="区切り">${Object.entries(PH).map(([k, [ic, l]]) => `<button type="button" data-ph="${k}">${OT.icon(ic)}<span>${l}</span></button>`).join("")}</div>
      <div class="dial">
        <button type="button" class="side" data-reset>${OT.icon("reset")}<span>リセット</span></button>
        <div class="ring-box">
          <svg class="ring" viewBox="0 0 200 200" aria-hidden="true"><circle class="ring-bg" cx="100" cy="100" r="${RR}"/><circle class="ring-fg" cx="100" cy="100" r="${RR}" stroke-dasharray="${RLEN.toFixed(1)}" data-rf/><circle class="ring-head" r="4.6" data-rh/></svg>
          <div class="ring-text"><span class="ring-ic" data-ric></span><span class="ring-phase"><i></i><span data-rph></span><i></i></span><b class="ring-time" data-rt></b><span class="ring-len" data-rl></span><span class="ring-dots" data-dots></span></div>
          <button type="button" class="go" data-go></button>
        </div>
        <button type="button" class="side" data-skip>${OT.icon("skip")}<span>スキップ</span></button>
      </div>
      <div class="tcard">
        <div class="tc-row">
          <div class="tc-task"><span class="tc-label">${OT.icon("note")}今日の作業</span><div class="tc-now" data-tnow></div></div>
          <i class="tc-bar" aria-hidden="true"></i>
          <button type="button" class="tc-next" data-to-today aria-label="今日のことを開く"><span class="tc-label" data-nl></span><b class="tc-at" data-na></b>${OT.icon("next", "tc-go")}</button>
        </div>
        <div class="tc-who" data-who></div>
      </div>`;
    this.q = (s) => pane.querySelector(s);
    this.q(".phases").addEventListener("click", (e) => {
      const b = e.target.closest("[data-ph]");
      if (!b) return;
      if (pomo.run) { if (pomo.run.phase !== b.dataset.ph) { pomo.begin(b.dataset.ph); this.later(); } }
      else { this.pick = b.dataset.ph; this.render(); }
    });
    this.q("[data-go]").addEventListener("click", () => this.go());
    this.q("[data-reset]").addEventListener("click", () => { if (pomo.run && pomo.run.left != null) pomo.stop(); else pomo.reset(); });
    this.q("[data-skip]").addEventListener("click", () => pomo.skip());
    this.q("[data-to-today]").addEventListener("click", () => menu.open("today"));
    this.q("[data-tnow]").addEventListener("click", (e) => this.taskAct(e));
    this.ui.whoRow(this.q("[data-who]"));

    // 集中中の1行と大きい時計（右上の時計の下と、画面の右半分）
    this.line = OT.el("button", "fline ui", clock.el);
    this.line.type = "button";
    this.line.innerHTML = `<svg class="fl-ring" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8"/><circle class="fg" cx="10" cy="10" r="8" stroke-dasharray="50.27"/></svg><b class="fl-time"></b><span class="fl-task"></span>`;
    this.line.addEventListener("click", () => ui.big(true));
    this.bigEl = OT.el("div", "fbig ui", menu.root);
    this.bigEl.innerHTML = `
      <svg class="fb-ring" viewBox="0 0 100 100" aria-hidden="true"><circle class="fb-bg" cx="50" cy="50" r="${BR}"/><circle class="fb-fg" cx="50" cy="50" r="${BR}" stroke-dasharray="${BLEN.toFixed(2)}"/><circle class="fb-head" r="1.1"/></svg>
      <div class="fb-text">
        <span class="fb-ic"></span><span class="fb-phase"><i></i><span></span><i></i></span>
        <button type="button" class="fb-time" aria-label="タイマーを開く"></button>
        <span class="fb-task"><i></i>${OT.icon("note")}<span></span><i></i></span>
        <div class="fb-ctl"><span class="fb-dots" aria-hidden="true"><i></i><i></i><i></i></span><button type="button" class="fb-go"></button><span class="fb-dots" aria-hidden="true"><i></i><i></i><i></i></span></div>
        <span class="fb-next"><i></i>${OT.icon("cup")}<span></span><i></i></span>
      </div>`;
    this.b = (s) => this.bigEl.querySelector(s);
    this.b(".fb-time").addEventListener("click", () => menu.open("timer"));
    this.b(".fb-go").addEventListener("click", () => { if (pomo.run && pomo.run.left != null) pomo.resume(); else pomo.pause(); });

    pomo.hooks.push(() => this.render());
    tasks.hooks.push((how) => how === "change" && this.render());
    menu.hooks.push((how, tab) => tab === "timer" && how !== "close" && this.render());
    this.render();
  }
  // はじめる・止める・つづける。始めたら少しして板を閉じて、集中の1行に（しょーくん「開始したあとは画面を邪魔しない」）
  go() {
    const p = this.pomo;
    if (!p.run) { p.begin(this.pick); this.later(); }
    else if (p.run.left != null) { p.resume(); this.later(); }
    else p.pause();
  }
  later() { clearTimeout(this.tm); this.tm = setTimeout(() => this.pomo.run && this.menu.close(), OT.reduced() ? 300 : 900); }
  taskAct(e) {
    const t = this.tasks.current();
    if (e.target.closest("[data-add]")) return this.menu.open("today");
    if (!t || !e.target.closest("[data-check]")) return;
    const row = this.q(".tc-now");
    if (row.classList.contains("is-checking")) return;
    row.classList.add("is-checking");
    setTimeout(() => { row.classList.remove("is-checking"); this.tasks.toggle(t.id); }, OT.reduced() ? 0 : 560);
  }
  render() {
    const p = this.pomo, r = p.run, paused = !!(r && r.left != null);
    const phase = r ? r.phase : this.pick;
    const left = r ? p.left() : p.len(phase), frac = OT.clamp(left / p.len(phase), 0, 1);
    const t = this.tasks.current();
    this.ui.state(); // 集中の1行・大きい時計を出すか（src/ui.js）
    const name = paused ? "一時停止" : r ? (phase === "focus" ? "集中中" : `${PH[phase][1]}中`) : PH[phase][1];
    const nextL = phase === "focus" ? "次の休憩" : "次の集中";
    const nextA = !r ? `${p.cfg[phase]}<small>分後</small>` : paused ? "<small>止めています</small>" : `${OT.hm(new Date(r.end).getHours() * 60 + new Date(r.end).getMinutes())}<small>ごろ</small>`;
    // 集中の1行と大きい時計
    if (r) {
      this.line.classList.toggle("is-paused", paused);
      this.line.classList.toggle("is-break", phase !== "focus");
      this.line.querySelector(".fg").style.strokeDashoffset = (50.27 * (1 - frac)).toFixed(2);
      this.line.querySelector(".fl-time").textContent = p.text();
      this.line.querySelector(".fl-task").textContent = phase === "focus" ? (t ? t.name : "") : PH[phase][1];
      this.line.setAttribute("aria-label", `${name} のこり ${p.text()}${t && phase === "focus" ? `、${t.name}` : ""}。大きく見る`);
      if (this.ui.isBig) {
        this.b(".fb-ic").innerHTML = OT.icon(PH[phase][0]);
        this.b(".fb-phase span").textContent = name;
        this.b(".fb-time").textContent = p.text();
        this.b(".fb-task span").textContent = t ? t.name : "";
        this.b(".fb-task").hidden = phase !== "focus" || !t;
        this.b(".fb-go").innerHTML = OT.icon(paused ? "play" : "pause");
        this.b(".fb-go").setAttribute("aria-label", paused ? "つづける" : "一時停止");
        this.b(".fb-next span").innerHTML = `${nextL}　<b>${nextA}</b>`;
        this.b(".fb-fg").style.strokeDashoffset = (BLEN * (1 - frac)).toFixed(2);
        const ba = frac * 2 * Math.PI;
        this.b(".fb-head").setAttribute("cx", (50 + BR * Math.sin(ba)).toFixed(2));
        this.b(".fb-head").setAttribute("cy", (50 - BR * Math.cos(ba)).toFixed(2));
      }
    }
    if (this.menu.box.hidden || this.menu.cur !== "timer") return;
    // 板のタイマー
    this.pane.classList.toggle("is-break", phase !== "focus");
    this.pane.classList.toggle("is-paused", paused);
    this.pane.classList.toggle("is-idle", !r);
    this.q(".phases").querySelectorAll("[data-ph]").forEach((b) => { const on = b.dataset.ph === phase; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); });
    this.q("[data-ric]").innerHTML = OT.icon(PH[phase][0]);
    this.q("[data-rph]").textContent = name;
    this.q("[data-rt]").textContent = p.text(left);
    this.q("[data-rl]").textContent = `${p.cfg[phase]}:00`;
    this.q("[data-rf]").style.strokeDashoffset = (RLEN * (1 - frac)).toFixed(1);
    const a = frac * 2 * Math.PI;
    this.q("[data-rh]").setAttribute("cx", (100 + RR * Math.sin(a)).toFixed(2));
    this.q("[data-rh]").setAttribute("cy", (100 - RR * Math.cos(a)).toFixed(2));
    const every = p.cfg.every, done = r ? r.n % every : 0, dots = this.q("[data-dots]");
    if (dots.childElementCount !== every) dots.innerHTML = "<i></i>".repeat(every);
    [...dots.children].forEach((d, i) => { d.classList.toggle("on", i < done); d.classList.toggle("cur", i === done && phase === "focus"); });
    const go = this.q("[data-go]");
    go.innerHTML = OT.icon(r && !paused ? "pause" : "play");
    go.setAttribute("aria-label", !r ? "はじめる" : paused ? "つづける" : "一時停止");
    const reset = this.q("[data-reset]");
    reset.disabled = !r;
    reset.innerHTML = paused ? `${OT.icon("close")}<span>やめる</span>` : `${OT.icon("reset")}<span>リセット</span>`;
    this.q("[data-skip]").disabled = !r;
    // 今日の作業・次の休憩
    const now = this.q("[data-tnow]");
    const key = t ? `${t.id}:${t.name}` : "none";
    if (now.dataset.key !== key) {
      now.dataset.key = key;
      now.innerHTML = t
        ? `<button type="button" class="tc-check" data-check aria-label="終わった"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg></button><span class="tc-name"></span>`
        : `<button type="button" class="tc-add" data-add>${OT.icon("plus")}<span>やることを足す</span></button>`;
      if (t) now.querySelector(".tc-name").textContent = t.name;
    }
    this.q("[data-nl]").innerHTML = `${OT.icon(phase === "focus" ? "cup" : "leaf")}${nextL}`;
    this.q("[data-na]").innerHTML = nextA;
  }
};
