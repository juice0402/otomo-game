// 作業の板：ポモドーロと「今日のこと」（タスク）。右下の小さなボタンから。ふだんは閉じたまま（仕様書 §7：通常画面を圧迫しない）
OT.sheets = []; // 右下から開く板（設定・作業の板）。1つ開いたら、ほかは閉じる
OT.openSheet = (me) => OT.sheets.forEach((s) => s !== me && s.toggle(false));

OT.Board = class {
  constructor(root, pomo, tasks) {
    this.pomo = pomo;
    this.tasks = tasks;
    this.btn = OT.el("button", "board-btn", root);
    this.btn.setAttribute("aria-label", "ポモドーロと今日のこと");
    this.box = OT.el("div", "panel board", root);
    this.box.hidden = true;
    this.box.innerHTML = `
      <section class="pomo">
        <div class="row"><span data-ph>ポモドーロ</span><b class="pomo-time" data-pt></b></div>
        <div class="btns"><button type="button" data-go>はじめる</button><button type="button" data-pause>とめる</button><button type="button" data-stop>やめる</button></div>
        <p class="note" data-pn></p>
        <details class="lens"><summary>長さを変える</summary>
          <label class="row"><span>集中</span><span><input type="number" min="5" max="90" step="5" data-l="focus"> 分</span></label>
          <label class="row"><span>休憩</span><span><input type="number" min="1" max="30" data-l="short"> 分</span></label>
          <label class="row"><span>長い休憩</span><span><input type="number" min="5" max="60" step="5" data-l="long"> 分</span></label>
          <label class="row"><span>長い休憩は</span><span><input type="number" min="2" max="8" data-l="every"> 回ごと</span></label>
        </details>
      </section>
      <section class="todo">
        <div class="row"><span>今日のこと</span><b data-count></b></div>
        <form class="todo-add" data-add><input type="text" maxlength="60" placeholder="やることを書く" data-name aria-label="やること"><input type="time" data-time aria-label="時刻（なくてもよい）"><button type="submit">足す</button></form>
        <ul class="todo-list" data-list></ul>
        <p class="note" data-later></p>
      </section>`;
    this.q = (s) => this.box.querySelector(s);
    this.open = null; // 操作を開いているタスク
    this.btn.addEventListener("click", (e) => { e.stopPropagation(); this.toggle(); });
    root.addEventListener("click", (e) => { if (!this.box.hidden && !e.composedPath().includes(this.box) && e.target !== this.btn) this.toggle(false); }); // 中で書きなおした所を押しても閉じない
    OT.sheets.push(this);

    this.q("[data-go]").addEventListener("click", () => (pomo.run ? pomo.resume() : pomo.start()));
    this.q("[data-pause]").addEventListener("click", () => pomo.pause());
    this.q("[data-stop]").addEventListener("click", () => pomo.stop());
    this.box.querySelectorAll("[data-l]").forEach((inp) => {
      inp.value = pomo.cfg[inp.dataset.l];
      inp.addEventListener("change", () => {
        const v = Math.round(+inp.value);
        if (v >= +inp.min && v <= +inp.max) { pomo.cfg[inp.dataset.l] = v; pomo.save(); pomo.render(); } else inp.value = pomo.cfg[inp.dataset.l];
      });
    });
    pomo.hooks.push(() => this.renderPomo());

    this.q("[data-add]").addEventListener("submit", (e) => {
      e.preventDefault();
      tasks.add(this.q("[data-name]").value, this.q("[data-time]").value);
      this.q("[data-name]").value = "";
      this.q("[data-time]").value = "";
    });
    this.q("[data-list]").addEventListener("click", (e) => this.act(e));
    this.q("[data-list]").addEventListener("change", (e) => this.act(e));
    tasks.hooks.push((how) => how === "change" && this.renderTasks());
    this.renderPomo();
    this.renderTasks();
  }
  toggle(force) {
    const show = force == null ? this.box.hidden : !!force;
    if (show) OT.openSheet(this);
    this.box.hidden = !show;
    this.btn.classList.toggle("is-open", show);
    if (show) { this.renderPomo(); this.renderTasks(); }
  }
  renderPomo() {
    if (this.box.hidden) return;
    const p = this.pomo, r = p.run;
    this.q("[data-ph]").textContent = r ? `ポモドーロ ・ ${p.name()}` : "ポモドーロ";
    this.q("[data-pt]").textContent = p.text();
    const paused = r && r.left != null;
    this.q("[data-go]").textContent = !r ? "はじめる" : paused ? "つづける" : "はじめる";
    this.q("[data-go]").disabled = !!(r && !paused);
    this.q("[data-pause]").disabled = !r || paused;
    this.q("[data-stop]").disabled = !r;
    this.q("[data-pn]").textContent = r ? `終えた集中 ${r.n} 回（${p.cfg.every} 回ごとに長い休憩）` : `集中 ${p.cfg.focus} 分 → 休憩 ${p.cfg.short} 分。集中のあいだは、話しかけません`;
  }
  renderTasks() {
    if (this.box.hidden) return;
    const list = this.tasks.today(), ul = this.q("[data-list]");
    const left = list.filter((t) => !t.done).length;
    this.q("[data-count]").textContent = list.length ? `のこり ${left}` : "";
    ul.textContent = "";
    if (!list.length) { const li = OT.el("li", "todo-empty", ul); li.textContent = "まだありません。時刻を入れると、その時間にお知らせします"; }
    for (const t of list) {
      const li = OT.el("li", "todo-item" + (t.done ? " is-done" : ""), ul);
      li.dataset.id = t.id;
      li.innerHTML = `<label class="todo-main"><input type="checkbox" data-do="toggle"${t.done ? " checked" : ""}><span class="todo-name"></span></label><span class="todo-time"></span><button type="button" class="todo-more" data-do="more" aria-label="ほかの操作">…</button>`;
      li.querySelector(".todo-name").textContent = t.name;
      li.querySelector(".todo-time").textContent = t.time ? `${t.time}${t.notify === false ? "" : " ♪"}` : "";
      if (this.open === t.id) {
        const a = OT.el("div", "todo-acts", li);
        a.innerHTML = `<input type="time" data-do="time" aria-label="時刻"><label><input type="checkbox" data-do="notify"${t.notify === false ? "" : " checked"}> お知らせ</label><button type="button" data-do="tomorrow">明日へ</button><button type="button" data-do="remove">消す</button>`;
        a.querySelector('[data-do="time"]').value = t.time || "";
      }
    }
    const later = this.tasks.later().length;
    this.q("[data-later]").textContent = later ? `明日からのこと ${later} こ` : "";
  }
  act(e) {
    const el = e.target.closest("[data-do]"), li = e.target.closest("[data-id]");
    if (!el || !li) return;
    const id = li.dataset.id, what = el.dataset.do, T = this.tasks;
    if (e.type === "click" && (what === "time" || what === "notify" || what === "toggle")) return; // 変えたときに（change）
    if (what === "toggle") T.toggle(id);
    else if (what === "more") { this.open = this.open === id ? null : id; this.renderTasks(); }
    else if (what === "time") T.setTime(id, el.value);
    else if (what === "notify") T.setNotify(id, el.checked);
    else if (what === "tomorrow") { this.open = null; T.toTomorrow(id); }
    else if (what === "remove") { this.open = null; T.remove(id); }
  }
};
