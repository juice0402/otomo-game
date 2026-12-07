// 今のこと（12/7 しょーくん「実行中のタスクとかもどこかに小さく表示されたり」）：時計の下に小さな札を1つ
// ポモドーロの残り（小さな輪）と、いまやること（src/tasks.js の current）。押すと作業の板が開く。どちらもないときは出さない
const CR = 8, CRING = 2 * Math.PI * CR;

OT.NowChip = class {
  constructor(clock, pomo, tasks, board) {
    this.pomo = pomo;
    this.tasks = tasks;
    this.el = OT.el("button", "now-chip", clock.el);
    this.el.type = "button";
    this.el.innerHTML = `<svg class="chip-ring" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="${CR}"/><circle class="fg" cx="10" cy="10" r="${CR}" stroke-dasharray="${CRING.toFixed(2)}"/></svg><span class="chip-pomo"></span><span class="chip-task"></span>`;
    this.ring = this.el.querySelector(".fg");
    this.pt = this.el.querySelector(".chip-pomo");
    this.tt = this.el.querySelector(".chip-task");
    this.el.addEventListener("click", (e) => { e.stopPropagation(); board.toggle(true); });
    pomo.hooks.push(() => this.render());
    tasks.hooks.push((how) => how === "change" && this.render());
    this.render();
  }
  render() {
    const p = this.pomo, r = p.run, t = this.tasks.current();
    const paused = !!(r && r.left != null);
    this.el.classList.toggle("is-shown", !!(r || t));
    this.el.classList.toggle("no-pomo", !r);
    this.el.classList.toggle("is-break", !!(r && r.phase !== "focus"));
    this.el.classList.toggle("is-paused", paused);
    const pomoText = r ? `${p.name()} ${p.text()}` : "";
    if (this.pt.textContent !== pomoText) this.pt.textContent = pomoText;
    const name = t ? t.name : "";
    if (this.tt.textContent !== name) this.tt.textContent = name;
    const frac = r ? OT.clamp(1 - p.left() / p.len(r.phase), 0, 1) : 0;
    this.ring.style.strokeDashoffset = (CRING * (1 - frac)).toFixed(2);
    this.el.setAttribute("aria-label", [r ? `${p.name()} のこり ${p.text()}${paused ? "（一時停止）" : ""}` : "", t ? `いまやること ${t.name}` : ""].filter(Boolean).join("、") + "。タイマーと今日のことを開く");
  }
};
