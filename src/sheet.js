// 右から出る板（12/7 しょーくん「設定やタスクのメニューが全然スタイリッシュじゃない」「右からすっと順番に項目が出てきたり」）
// 設定と作業の板の共通：開く＝右からすべりこみ、中の行が上から順に右から出る（1回だけ）。閉じる＝右へすっと。1つ開いたら、ほかは閉じる
// 動きを減らす端末（prefers-reduced-motion）は、うすく出るだけ（src/sheet.css）
OT.sheets = [];
OT.openSheet = (me) => OT.sheets.forEach((s) => s !== me && s.toggle(false));
OT.reduced = () => !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);

OT.Sheet = class {
  constructor(root, { cls, btn, label, title }) {
    this.root = root;
    if (!OT.scrim) OT.scrim = OT.el("div", "scrim", root); // うしろの部屋を少しだけ暗く（板に目がいくように）
    this.btn = OT.el("button", btn, root);
    this.btn.type = "button";
    this.btn.setAttribute("aria-label", label);
    this.btn.setAttribute("aria-expanded", "false");
    this.box = OT.el("section", `panel sheet ${cls}`, root);
    this.box.hidden = true;
    this.box.setAttribute("aria-label", title);
    this.head = OT.el("header", "sheet-head", this.box);
    this.head.innerHTML = `<h2 class="sheet-title"></h2><button type="button" class="sheet-x" aria-label="閉じる"></button>`;
    this.head.querySelector(".sheet-title").textContent = title;
    this.body = OT.el("div", "sheet-body", this.box);
    this.q = (s) => this.box.querySelector(s);
    this.btn.addEventListener("click", (e) => { e.stopPropagation(); this.toggle(); });
    this.head.querySelector(".sheet-x").addEventListener("click", () => this.toggle(false));
    // 外を押したら閉じる（中で書きなおした所を押しても閉じない＝composedPath）
    root.addEventListener("click", (e) => { if (this.isOpen && !e.composedPath().includes(this.box) && e.target !== this.btn) this.toggle(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && this.isOpen) this.toggle(false); });
    // 音量などのつまみ：左から つまみ までを色で（--p）
    this.box.addEventListener("input", (e) => { if (e.target.type === "range") OT.rangeFill(e.target); });
    OT.sheets.push(this);
  }
  get isOpen() { return !this.box.hidden && !this.box.classList.contains("is-closing"); }
  toggle(force) {
    const show = force == null ? !this.isOpen : !!force;
    if (show === this.isOpen) return;
    clearTimeout(this.tm);
    this.btn.classList.toggle("is-open", show);
    this.btn.setAttribute("aria-expanded", String(show));
    if (show) {
      OT.openSheet(this);
      this.box.classList.remove("is-closing");
      this.box.hidden = false;
      if (this.onOpen) this.onOpen();
      this.box.querySelectorAll('input[type="range"]').forEach(OT.rangeFill);
      this.cascade();
    } else {
      this.box.classList.add("is-closing");
      this.tm = setTimeout(() => { this.box.hidden = true; this.box.classList.remove("is-closing"); }, OT.reduced() ? 120 : 230);
    }
    OT.scrim.classList.toggle("on", OT.sheets.some((s) => s.isOpen));
  }
  // 見えている .cascade の中の行に、上から順の番号（--i）をつけて、右から順に出す。番号は 14 まで（長い一覧でも待たせない）
  cascade(within = this.box) {
    clearTimeout(this.ctm);
    const groups = [...within.querySelectorAll(".cascade")].filter((g) => g.offsetParent !== null || g === within);
    if (within.classList.contains("cascade")) groups.unshift(within);
    let i = 0;
    for (const g of new Set(groups)) {
      g.classList.remove("is-rising");
      for (const c of g.children) if (!c.hidden) c.style.setProperty("--i", Math.min(i++, 14));
    }
    void within.offsetWidth; // いちど止めてから、もう一度動かす
    for (const g of new Set(groups)) g.classList.add("is-rising");
    this.ctm = setTimeout(() => groups.forEach((g) => g.classList.remove("is-rising")), 1300); // 書きなおした行は、もう動かさない
  }
};
OT.rangeFill = (r) => {
  const lo = +r.min || 0, hi = +r.max || 100;
  r.style.setProperty("--p", `${((+r.value - lo) / (hi - lo)) * 100}%`);
};
