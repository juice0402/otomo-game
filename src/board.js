// 作業の板：ポモドーロ（輪の時計）と「今日のこと」（タスク）。右下のタイマーのボタンから。ふだんは閉じたまま（仕様書 §7：通常画面を圧迫しない）
// 12/7 しょーくん「登録も見やすくわかりやすく」：右からすべりこむ板（src/sheet.js）・足す欄は1行（時刻は時計のボタンで）・終えたら丸に印と線が引かれてから下へ
const R = 54, RING = 2 * Math.PI * R; // 輪の長さ

OT.Board = class extends OT.Sheet {
  constructor(root, pomo, tasks) {
    super(root, { cls: "board", btn: "board-btn", label: "タイマーと今日のこと", title: "今日のこと" });
    this.pomo = pomo;
    this.tasks = tasks;
    this.body.innerHTML = `
      <section class="timer cascade" aria-label="ポモドーロ">
        <div class="ring-wrap">
          <svg class="ring" viewBox="0 0 120 120" aria-hidden="true"><circle class="ring-bg" cx="60" cy="60" r="${R}"/><circle class="ring-fg" cx="60" cy="60" r="${R}" stroke-dasharray="${RING.toFixed(1)}" data-rf/></svg>
          <div class="ring-text"><span class="ring-phase" data-ph></span><b class="ring-time" data-pt></b><span class="ring-dots" data-dots></span></div>
        </div>
        <div class="timer-btns"><button type="button" class="btn-main" data-go></button><button type="button" data-pause>一時停止</button><button type="button" data-stop>やめる</button></div>
        <p class="note" data-pn></p>
        <details class="lens"><summary>時間を変える</summary>
          <div class="step" data-l="focus" data-min="5" data-max="90" data-d="5"><span>集中</span><span class="step-ctl"><button type="button" data-d="-1" aria-label="短く">−</button><b></b><button type="button" data-d="1" aria-label="長く">＋</button></span></div>
          <div class="step" data-l="short" data-min="1" data-max="30" data-d="1"><span>休憩</span><span class="step-ctl"><button type="button" data-d="-1" aria-label="短く">−</button><b></b><button type="button" data-d="1" aria-label="長く">＋</button></span></div>
          <div class="step" data-l="long" data-min="5" data-max="60" data-d="5"><span>長い休憩</span><span class="step-ctl"><button type="button" data-d="-1" aria-label="短く">−</button><b></b><button type="button" data-d="1" aria-label="長く">＋</button></span></div>
          <div class="step" data-l="every" data-min="2" data-max="8" data-d="1"><span>長い休憩は</span><span class="step-ctl"><button type="button" data-d="-1" aria-label="少なく">−</button><b></b><button type="button" data-d="1" aria-label="多く">＋</button></span></div>
        </details>
      </section>
      <section class="todo">
        <div class="cascade">
          <div class="sec-head"><h3>やること</h3><span data-count></span></div>
          <form class="todo-add" data-add>
            <input type="text" maxlength="60" placeholder="やることを書く" enterkeyhint="done" data-name aria-label="やること">
            <span class="add-time"><input type="time" data-time aria-label="時刻（なくてもよい）"></span>
            <button type="button" class="add-clock" data-clock aria-label="時刻をつける"></button>
            <button type="submit" class="add-go" aria-label="足す"></button>
          </form>
          <p class="todo-hint" data-hint>時刻をつけると、その時間に声をかけます</p>
        </div>
        <ul class="todo-list cascade" data-list></ul>
        <p class="note" data-later></p>
      </section>`;
    this.open = null; // 操作を開いているタスク
    this.fresh = null; // いま足したタスク（右から出す）

    this.q("[data-go]").addEventListener("click", () => (pomo.run ? pomo.resume() : pomo.start()));
    this.q("[data-pause]").addEventListener("click", () => pomo.pause());
    this.q("[data-stop]").addEventListener("click", () => pomo.stop());
    this.box.querySelectorAll(".step").forEach((row) => {
      row.addEventListener("click", (e) => {
        const b = e.target.closest("button");
        if (!b) return;
        const k = row.dataset.l, v = pomo.cfg[k] + +b.dataset.d * +row.dataset.d;
        if (v < +row.dataset.min || v > +row.dataset.max) return;
        pomo.cfg[k] = v;
        pomo.save();
        pomo.render();
        this.renderSteps();
      });
    });
    pomo.hooks.push(() => this.renderPomo());

    const form = this.q("[data-add]"), name = this.q("[data-name]"), time = this.q("[data-time]");
    this.q("[data-clock]").addEventListener("click", () => {
      const on = !form.classList.contains("with-time");
      form.classList.toggle("with-time", on);
      if (on) { time.focus(); try { time.showPicker && time.showPicker(); } catch (e) { /* 出せない端末はそのまま */ } }
      else time.value = "";
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const t = tasks.add(name.value, time.value);
      if (!t) { name.focus(); form.classList.add("is-empty"); setTimeout(() => form.classList.remove("is-empty"), 400); return; }
      this.fresh = t.id;
      this.renderTasks();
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
        if (!this.waitBlur) { this.waitBlur = true; a.addEventListener("blur", () => { this.waitBlur = false; this.renderTasks(); }, { once: true }); }
        return;
      }
      this.renderTasks();
    });
  }
  onOpen() { this.renderPomo(); this.renderSteps(); this.renderTasks(); }
  renderSteps() {
    this.box.querySelectorAll(".step").forEach((row) => {
      const k = row.dataset.l, v = this.pomo.cfg[k];
      row.querySelector("b").textContent = k === "every" ? `${v} 回ごと` : `${v} 分`;
    });
  }
  renderPomo() {
    if (this.box.hidden) return;
    const p = this.pomo, r = p.run, paused = !!(r && r.left != null);
    const phase = r ? r.phase : "focus";
    this.box.classList.toggle("is-break", phase !== "focus");
    this.box.classList.toggle("is-paused", paused);
    this.q("[data-ph]").textContent = r ? p.name() : "集中";
    this.q("[data-pt]").textContent = p.text();
    const frac = r ? 1 - p.left() / p.len(phase) : 0;
    this.q("[data-rf]").style.strokeDashoffset = (RING * (1 - OT.clamp(frac, 0, 1))).toFixed(1);
    const every = p.cfg.every, done = r ? r.n % every : 0;
    const dots = this.q("[data-dots]");
    if (dots.childElementCount !== every) dots.innerHTML = "<i></i>".repeat(every);
    [...dots.children].forEach((d, i) => d.classList.toggle("on", i < done));
    // ボタンは2つまで：はじめる ／ 一時停止・やめる ／ つづける・やめる
    const go = this.q("[data-go]");
    go.textContent = paused ? "つづける" : "はじめる";
    go.hidden = !!(r && !paused);
    this.q("[data-pause]").hidden = !r || paused;
    this.q("[data-stop]").hidden = !r;
    this.q("[data-pn]").textContent = r ? `${every} 回ごとに長い休憩` : `集中 ${p.cfg.focus} 分と休憩 ${p.cfg.short} 分をくり返します。集中のあいだは話しかけません`;
  }
  renderTasks() {
    if (this.box.hidden) return;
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
      li.innerHTML = `<button type="button" class="todo-check" data-do="toggle" aria-pressed="${t.done}" aria-label="${t.done ? "終わっていないにもどす" : "終わった"}"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7"/></svg></button><button type="button" class="todo-text" data-do="more"><span class="todo-name"></span><span class="todo-meta"></span></button><button type="button" class="todo-more" data-do="more" aria-label="ほかの操作" aria-expanded="${this.open === t.id}"></button>`;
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
    if (li.classList.contains("is-checking") || li.classList.contains("is-leaving")) return; // 動きのとちゅうの連打は受けない（完了と解除がかわるがわる・親密度がふえた・12/9 総点検）
    const later = (cls, ms, f) => { li.classList.add(cls); setTimeout(f, OT.reduced() ? 0 : ms); };
    if (what === "toggle") {
      const t = T.get(id);
      if (t && !t.done) later("is-checking", 520, () => T.toggle(id)); // 丸に印・線が引かれてから下へ
      else T.toggle(id);
    } else if (what === "more") { this.open = this.open === id ? null : id; this.renderTasks(); }
    else if (what === "time") T.setTime(id, el.value);
    else if (what === "notify") T.setNotify(id, el.checked);
    else if (what === "pin") { this.open = null; T.setPin(id); }
    else if (what === "tomorrow") { this.open = null; later("is-leaving", 240, () => T.toTomorrow(id)); }
    else if (what === "remove") { this.open = null; later("is-leaving", 240, () => T.remove(id)); }
  }
};
