// 設定：右下の小さなボタンから。置き時計モード・画面を消さない・時間のためし（試しの版だけ）
OT.Panel = class {
  constructor(root, daylight, clock, face) {
    this.daylight = daylight;
    this.clock = clock;
    this.btn = OT.el("button", "panel-btn", root);
    this.btn.setAttribute("aria-label", "設定");
    this.box = OT.el("div", "panel", root);
    this.box.hidden = true;
    this.box.innerHTML = `
      <label class="row"><span>置き時計モード</span><input type="checkbox" data-k="calm"></label>
      <p class="note">粒を減らして、動きをゆっくりにします（電池にやさしい）</p>
      <label class="row"><span>画面を消さない</span><input type="checkbox" data-k="wake"></label>
      <p class="note" data-wake-note></p>
      <div class="row col"><span>時間のためし <b data-hour></b></span>
        <input type="range" min="0" max="24" step="0.25" data-k="hour">
        <button type="button" data-now>いまの時刻にもどす</button></div>
      <div class="row col" data-face><span>表情のためし</span>
        <div class="btns"><button type="button" data-look>こっちを見る</button><button type="button" data-talk>話す</button></div></div>
      <p class="meter" data-meter></p>`;
    this.q = (s) => this.box.querySelector(s);
    this.btn.addEventListener("click", (e) => { e.stopPropagation(); this.toggle(); });
    root.addEventListener("click", (e) => { if (!this.box.hidden && !this.box.contains(e.target)) this.toggle(false); });

    const calm = this.q('[data-k="calm"]');
    calm.checked = !!OT.settings.calm;
    calm.addEventListener("change", () => { OT.settings.calm = calm.checked; OT.saveSettings(); this.applyCalm(); });
    this.applyCalm();

    const wake = this.q('[data-k="wake"]');
    wake.checked = !!OT.settings.wake;
    wake.addEventListener("change", () => { OT.settings.wake = wake.checked; OT.saveSettings(); this.applyWake(); });
    if (!("wakeLock" in navigator)) { wake.disabled = true; this.q("[data-wake-note]").textContent = "この端末では使えません"; }
    this.applyWake();
    OT.visHooks.push((hidden) => !hidden && this.applyWake());

    const hour = this.q('[data-k="hour"]');
    hour.addEventListener("input", () => { OT.timeOverride = +hour.value; this.showHour(); this.daylight.apply(true); this.clock.render(); });
    this.q("[data-now]").addEventListener("click", () => { OT.timeOverride = null; this.showHour(); this.daylight.apply(true); this.clock.render(); });
    this.showHour();

    if (face) {
      this.q("[data-look]").addEventListener("click", () => { this.toggle(false); face.look(); });
      this.q("[data-talk]").addEventListener("click", () => { this.toggle(false); face.talk(); });
    } else this.q("[data-face]").hidden = true;
  }
  toggle(force) {
    this.box.hidden = force == null ? !this.box.hidden : !force;
    if (!this.box.hidden) { this.q('[data-k="hour"]').value = OT.nowHours().toFixed(2); this.showHour(); }
  }
  showHour() {
    const h = OT.nowHours();
    this.q("[data-hour]").textContent = `${Math.floor(h) % 24}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")}${OT.timeOverride != null ? "（ためし）" : ""}`;
  }
  applyCalm() {
    document.documentElement.classList.toggle("calm", !!OT.settings.calm);
  }
  async applyWake() {
    if (!("wakeLock" in navigator)) return;
    try {
      if (OT.settings.wake && !document.hidden && !this.lock) {
        this.lock = await navigator.wakeLock.request("screen");
        this.lock.addEventListener("release", () => (this.lock = null));
      } else if (!OT.settings.wake && this.lock) {
        await this.lock.release();
        this.lock = null;
      }
    } catch (e) {
      this.q("[data-wake-note]").textContent = "いまは使えませんでした";
    }
  }
  meter(text) {
    if (!this.box.hidden) this.q("[data-meter]").textContent = text;
  }
};
