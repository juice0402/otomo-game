// 今日のこと（板の「今日のこと」・12/10 UI の刷新で板の中のタブに。タイマーは src/ui-timer.js）
// 12/7 しょーくん「登録も見やすくわかりやすく」：足す欄は1行（時刻は時計のボタンで）・終えたら丸に印と線が引かれてから下へ
OT.Board = class {
  constructor(menu, tasks) {
    this.menu = menu;
    this.tasks = tasks;
    const pane = (this.pane = menu.panes.today);
    pane.innerHTML = `
      <div class="cascade">
        <div class="sec-head"><h3>今日のこと</h3><span data-count></span></div>
        <form class="todo-add" data-add>
          <input type="text" maxlength="60" placeholder="やることを書く" enterkeyhint="done" data-name aria-label="やること">
          <span class="add-time"><input type="time" data-time aria-label="時刻（なくてもよい）"></span>
          <button type="button" class="add-clock" data-clock aria-label="時刻をつける">${OT.icon("clock")}</button>
          <button type="submit" class="add-go" aria-label="足す">${OT.icon("plus")}</button>
        </form>
        <p class="todo-hint" data-hint>時刻をつけると、その時間に声をかけます</p>
      </div>
      <ul class="todo-list cascade" data-list></ul>
      <p class="note" data-later></p>`;
    this.q = (s) => pane.querySelector(s);
    this.open = null; // 操作を開いているタスク
    this.fresh = null; // いま足したタスク（右から出す）
    const form = this.q("[data-add]"), name = this.q("[data-name]"), time = this.q("[data-time]");
    this.q("[data-clock]").addEventListener("click", () => {
      const on = !form.classList.contains("with-time");
      form.classList.toggle("with-time", on);
      if (on && OT.keySheet && OT.keySheet.want(time)) return; // 回しているスマホは入力の板で（src/keysheet.js）
      if (on) { time.focus(); try { time.showPicker && time.showPicker(); } catch (e) { /* 出せない端末はそのまま */ } }
      else time.value = "";
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const t = tasks.add(name.value, time.value);
      if (!t) { name.focus(); form.classList.add("is-empty"); setTimeout(() => form.classList.remove("is-empty"), 400); return; }
      this.fresh = t.id;
      this.render();
      name.value = "";
      time.value = "";
      form.classList.remove("with-time");
    });
    this.q("[data-list]").addEventListener("click", (e) => this.act(e));
    this.q("[data-list]").addEventListener("change", (e) => this.act(e));
    tasks.hooks.push((how) => {
      if (how !== "change") return;
      // 一覧の中で時刻を入れているとちゅうは作りなおさない（お知らせの印で作りなおして、入れていた所が消えた・12/9 総点検）。はなれたら
      const a = document.activeElement, list = this.q("[data-list]");
      if (a && list && list.contains(a) && a.matches("input")) {
        if (!this.waitBlur) { this.waitBlur = true; a.addEventListener("blur", () => { this.waitBlur = false; this.render(); }, { once: true }); }
        return;
      }
      this.render();
    });
    menu.hooks.push((how, tab) => tab === "today" && how !== "close" && this.render());
  }
  render() {
    if (this.pane.hidden) return;
    const T = this.tasks, list = T.today(), ul = this.q("[data-list]"), cur = T.current();
    const left = list.filter((t) => !t.done).length;
    this.q("[data-count]").textContent = list.length ? (left ? `のこり ${left}` : "ぜんぶ終わりました") : "";
    this.q("[data-hint]").hidden = list.length > 2;
    ul.textContent = "";
    if (!list.length) {
      const li = OT.el("li", "todo-empty", ul);
      li.textContent = "まだありません。今日やることを、ひとつ書いてみましょう";
    }
    for (const t of list) {
      const now = cur && cur.id === t.id;
      const li = OT.el("li", "todo-item" + (t.done ? " is-done" : "") + (now ? " is-now" : "") + (this.fresh === t.id ? " is-new" : ""), ul);
      li.dataset.id = t.id;
      li.innerHTML = `<button type="button" class="todo-check" data-do="toggle" aria-pressed="${t.done}" aria-label="${t.done ? "終わっていないにもどす" : "終わった"}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg></button><button type="button" class="todo-text" data-do="more"><span class="todo-name"></span><span class="todo-meta"></span></button><button type="button" class="todo-more" data-do="more" aria-label="ほかの操作" aria-expanded="${this.open === t.id}">${OT.icon("more")}</button>`;
      li.querySelector(".todo-name").textContent = t.name;
      const meta = [now && !t.done ? "いまやること" : "", t.time ? `${t.time}${t.notify === false ? "" : " に声をかけます"}` : "", t.carried && !t.done ? "前の日から" : ""].filter(Boolean);
      li.querySelector(".todo-meta").textContent = meta.join("　");
      if (this.open === t.id) {
        li.classList.add("is-open");
        const a = OT.el("div", "todo-acts", li);
        a.innerHTML = `<input type="time" data-do="time" aria-label="時刻"><label class="todo-bell"><input type="checkbox" data-do="notify"${t.notify === false ? "" : " checked"}><span>声をかける</span></label>${t.done || now ? "" : '<button type="button" data-do="pin">いまやる</button>'}<button type="button" data-do="tomorrow">明日へ</button><button type="button" class="danger" data-do="remove">消す</button>`;
        a.querySelector('[data-do="time"]').value = t.time || "";
      }
    }
    this.fresh = null;
    const later = T.later().length;
    this.q("[data-later]").textContent = later ? `明日からのこと ${later} こ` : "";
  }
  act(e) {
    const el = e.target.closest("[data-do]"), li = e.target.closest("[data-id]");
    if (!el || !li) return;
    const id = li.dataset.id, what = el.dataset.do, T = this.tasks;
    if (e.type === "click" && (what === "time" || what === "notify")) return; // 変えたときに（change）
    if (e.type === "change" && what !== "time" && what !== "notify") return;
    if (li.classList.contains("is-checking") || li.classList.contains("is-leaving")) return; // 動きのとちゅうの連打は受けない（12/9 総点検）
    const later = (cls, ms, f) => { li.classList.add(cls); setTimeout(f, OT.reduced() ? 0 : ms); };
    if (what === "toggle") {
      const t = T.get(id);
      if (t && !t.done) later("is-checking", 520, () => T.toggle(id)); // 丸に印・線が引かれてから下へ
      else T.toggle(id);
    } else if (what === "more") { this.open = this.open === id ? null : id; this.render(); }
    else if (what === "time") T.setTime(id, el.value);
    else if (what === "notify") T.setNotify(id, el.checked);
    else if (what === "pin") { this.open = null; T.setPin(id); }
    else if (what === "tomorrow") { this.open = null; later("is-leaving", 240, () => T.toTomorrow(id)); }
    else if (what === "remove") { this.open = null; later("is-leaving", 240, () => T.remove(id)); }
  }
};
