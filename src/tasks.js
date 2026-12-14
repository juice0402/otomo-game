// タスク：仕様書 §7 の簡易タスク（名前・予定時刻〔任意〕・完了・お知らせ）。端末の中だけ
// 12/2 しょーくん：終わらなかったタスクは次の日へ（ペナルティなし）。お知らせは開いているあいだだけ
// （閉じているときの通知は未決定＝仕様書 §19）。時刻になったらキャラがひとこと（いないときは字幕だけ）
const TASKS_KEY = "otomo.tasks.v1";
const pad = (n) => String(n).padStart(2, "0");
OT.isoDay = (d = new Date()) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const tomorrow = () => { const d = new Date(); d.setDate(d.getDate() + 1); return OT.isoDay(d); };
// 保存のタスクを1つずつ決まった形に（12/14・型のちがう保存で起動や通知の予定が止まった）。id と名前のない物はすてる
const tidy = (t) => {
  if (!OT.isObj(t)) return null;
  const id = typeof t.id === "string" || Number.isFinite(t.id) ? String(t.id) : "";
  const name = typeof t.name === "string" ? t.name.trim().slice(0, 60) : "";
  if (!id || !name) return null;
  const out = {
    id, name,
    time: typeof t.time === "string" && /^([01]?\d|2[0-3]):[0-5]\d$/.test(t.time) ? t.time : "",
    done: t.done === true,
    day: typeof t.day === "string" && /^\d{4}-\d{2}-\d{2}$/.test(t.day) ? t.day : OT.isoDay(),
    told: t.told === true,
    notify: t.notify !== false,
    made: Number.isFinite(t.made) ? t.made : 0,
  };
  if (t.pin === true) out.pin = true;
  if (t.carried === true) out.carried = true;
  return out;
};

OT.Tasks = class {
  constructor() {
    this.list = [];
    this.list = OT.load(TASKS_KEY, []).map(tidy).filter(Boolean); // 12/14 こわれた保存で止まらない（Codex の報告 art-irai#842 の 2）
    this.hooks = []; // (how, task) how＝"soon"・"done"・"all_done"・"change"
    this.carry();
    this.timer = 0;
    OT.visHooks.push((hidden) => (hidden ? clearInterval(this.timer) : this.start()));
  }
  start() {
    clearInterval(this.timer);
    this.carry();
    this.check(true);
    this.timer = setInterval(() => this.check(false), 20000);
  }
  save() {
    try { localStorage.setItem(TASKS_KEY, JSON.stringify(this.list)); } catch (e) { /* 何もしない */ }
    this.emit("change");
  }
  // 日がかわったら：終わったものは消し、終わらなかったものは今日へ（明日へ回したものは、その日まで出さない）
  carry() {
    const today = OT.isoDay();
    let moved = false;
    this.list = this.list.filter((t) => {
      if (t.day >= today) return true;
      moved = true;
      if (t.done) return false;
      t.day = today;
      t.told = false;
      t.carried = true; // 前の日からの続き（思い出のひとことに。責めない）
      return true;
    });
    if (moved) this.save();
  }
  today() {
    const today = OT.isoDay();
    return this.list
      .filter((t) => t.day <= today)
      .sort((a, b) => (a.done - b.done) || ((a.time || "99") > (b.time || "99") ? 1 : (a.time || "99") < (b.time || "99") ? -1 : a.made - b.made));
  }
  later() { return this.list.filter((t) => t.day > OT.isoDay()); }
  add(name, time) {
    name = String(name || "").trim().slice(0, 60);
    if (!name) return null;
    const t = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 5), name, time: time || "", done: false, day: OT.isoDay(), told: false, notify: true, made: Date.now() };
    this.list.push(t);
    this.save();
    return t;
  }
  // いまやること（12/7・時計の下の「今のこと」と板の印）：「いまやる」にしたもの、なければ今日のまだ終わっていない最初のもの
  current() {
    const open = this.today().filter((t) => !t.done);
    return open.find((t) => t.pin) || open[0] || null;
  }
  setPin(id) { for (const t of this.list) t.pin = t.id === id; this.save(); }
  get(id) { return this.list.find((t) => t.id === id); }
  toggle(id) {
    const t = this.get(id);
    if (!t) return;
    t.done = !t.done;
    this.save();
    if (t.done) this.emit(this.today().every((x) => x.done) ? "all_done" : "done", t);
  }
  setTime(id, time) { const t = this.get(id); if (t) { t.time = time || ""; t.told = false; this.save(); } }
  setNotify(id, on) { const t = this.get(id); if (t) { t.notify = on; this.save(); } }
  toTomorrow(id) { const t = this.get(id); if (t) { t.day = tomorrow(); t.told = false; this.save(); } }
  remove(id) { this.list = this.list.filter((t) => t.id !== id); this.save(); }
  // 予定の時刻になったら1回だけ知らせる（開いたときに過ぎていたら、30分以内のものだけ）
  check(first) {
    if (OT.CHECK) return;
    if (this.day !== OT.isoDay()) { this.day = OT.isoDay(); this.carry(); } // 開いたまま日がかわったときも（12/9 総点検）
    const now = new Date(), m = now.getHours() * 60 + now.getMinutes(), today = OT.isoDay(now);
    let changed = false;
    for (const t of this.list) {
      if (t.done || t.told || !t.time || t.day !== today || t.notify === false) continue;
      const [h, mm] = t.time.split(":").map(Number), at = h * 60 + mm;
      if (m < at) continue;
      t.told = true;
      changed = true;
      if (m - at <= 30) this.emit("soon", t);
    }
    if (changed) this.save();
    else if (first) this.emit("change");
  }
  emit(how, t) { for (const f of this.hooks) f(how, t); }
};
