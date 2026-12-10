// 板（12/10 しょーくん「この並べただけの感じがまずダサいから、根本を刷新」＋2枚のイメージ）
// 右に1枚の板と、右はしの縦のメニュー（ホーム・タイマー・今日のこと・暮らし・設定）。板の上に時計・日付・天気とチップ（音・環境音・全画面・置き時計）
// 開く＝部屋をさわる（src/ui.js）・閉じる＝ホーム・板の外の部屋をさわる・Esc。キャラに板がかぶってもよい（しょーくん「設定画面とかだったらキャラ被ってもいい」）
const TABS = [["home", "ホーム"], ["timer", "タイマー"], ["today", "今日のこと"], ["life", "暮らし"], ["set", "設定"]];

OT.Menu = class {
  constructor(root, clock) {
    this.root = root;
    this.box = OT.el("section", "menu ui", root);
    this.box.hidden = true;
    this.box.setAttribute("aria-label", "メニュー");
    this.box.innerHTML = `
      <div class="menu-main">
        <header class="menu-head">
          <b class="mh-time"></b><i class="mh-bar" aria-hidden="true"></i>
          <div class="mh-side"><span class="mh-date"></span><span class="mh-sky" data-sky></span></div>
        </header>
        <div class="chips cascade" data-chips></div>
        <div class="menu-body" data-body></div>
      </div>
      <nav class="rail" aria-label="メニュー">${TABS.map(([k, l]) => `<button type="button" data-tab="${k}">${OT.icon(k)}<span>${l}</span></button>`).join("")}</nav>`;
    this.q = (s) => this.box.querySelector(s);
    clock.add(this.q(".mh-time"), this.q(".mh-date"));
    this.panes = {};
    for (const [k] of TABS.slice(1)) {
      const p = OT.el("div", `pane pane-${k}`, this.q("[data-body]"));
      p.dataset.pane = k;
      p.hidden = true;
      this.panes[k] = p;
    }
    this.cur = "timer";
    this.hooks = []; // (how, tab) how＝"open"・"close"・"tab"
    this.q(".rail").addEventListener("click", (e) => {
      const b = e.target.closest("[data-tab]");
      if (b) b.dataset.tab === "home" ? this.close() : this.open(b.dataset.tab);
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && this.isOpen) this.close(); });
    this.box.addEventListener("input", (e) => { if (e.target.type === "range") OT.rangeFill(e.target); });
    // 小さな札（チップの下）は、ほかを押したら閉じる
    document.addEventListener("click", (e) => { if (this.popEl && !e.composedPath().includes(this.popEl) && !e.composedPath().includes(this.popBtn)) this.pop(null); }, true);
  }
  get isOpen() { return !this.box.hidden && !this.box.classList.contains("is-closing"); }
  open(tab = this.cur) {
    const was = this.isOpen;
    clearTimeout(this.tm);
    this.box.classList.remove("is-closing");
    this.box.hidden = false;
    this.root.classList.add("ui-open");
    const moved = tab !== this.cur || !was;
    this.cur = tab;
    this.box.dataset.tab = tab; // タイマーは上下の端をうすくしない（ui.css）
    this.box.querySelectorAll("[data-tab]").forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("on", on);
      if (on) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    for (const [k, p] of Object.entries(this.panes)) p.hidden = k !== tab;
    this.pop(null);
    this.emit(was ? "tab" : "open", tab);
    this.box.querySelectorAll('input[type="range"]').forEach(OT.rangeFill);
    if (moved) { this.q("[data-body]").scrollTop = 0; OT.cascade(was ? this.panes[tab] : this.box); }
  }
  close() {
    if (!this.isOpen) return;
    this.pop(null);
    this.box.classList.add("is-closing");
    this.root.classList.remove("ui-open");
    this.tm = setTimeout(() => { this.box.hidden = true; this.box.classList.remove("is-closing"); }, OT.reduced() ? 120 : 280);
    this.emit("close", this.cur);
  }
  toggle(on) { if (on === false) this.close(); else if (on === true) this.open(); else if (this.isOpen) this.close(); else this.open(); } // 前の板と同じ呼び方（panel.toggle(false) など）
  emit(how, tab) { for (const f of this.hooks) f(how, tab); }
  // チップ：{ pop: 札の中身（要素）} なら押すと下に小さな札、{ act } なら押すだけ。caret＝下向きの印
  chip(key, label, { pop, act, title } = {}) {
    const b = OT.el("button", "chip", this.q("[data-chips]"));
    b.type = "button";
    b.dataset.chip = key;
    b.innerHTML = `<span class="chip-ic"></span><span class="chip-label">${label}</span>${pop ? OT.icon("down", "caret") : ""}`;
    if (title) b.setAttribute("aria-label", title);
    if (pop) {
      b.setAttribute("aria-haspopup", "true");
      b.setAttribute("aria-expanded", "false");
      pop.classList.add("pop");
      pop.hidden = true;
      this.q(".menu-main").appendChild(pop);
      b.addEventListener("click", () => this.pop(this.popEl === pop ? null : pop, b));
    } else if (act) b.addEventListener("click", () => act(b));
    b.setIcon = (k) => { b.querySelector(".chip-ic").innerHTML = OT.icon(k); };
    return b;
  }
  pop(el, btn) {
    if (this.popEl) { this.popEl.hidden = true; this.popBtn.setAttribute("aria-expanded", "false"); this.popBtn.classList.remove("on"); }
    this.popEl = el;
    this.popBtn = btn;
    if (!el) return;
    el.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    btn.classList.add("on");
    // チップの下・左はしをチップにそろえる（板の右からはみ出さない）。縦持ちで画面ごと回しているときも同じになるよう、offset で測る
    const main = this.q(".menu-main");
    el.style.left = `${OT.clamp(btn.offsetLeft, 0, Math.max(0, main.clientWidth - el.offsetWidth))}px`;
    el.style.top = `${btn.offsetTop + btn.offsetHeight + 8}px`;
    el.querySelectorAll('input[type="range"]').forEach(OT.rangeFill);
  }
};
