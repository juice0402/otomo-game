// 設定：右下の小さなボタンから。4つのタブ：生活（関係性・生活リズム・休みの曜日）・話す・音・画面（置き時計モード・画面を消さない）・ためし
// 生活と話す・音の中身は src/panel-life.js
OT.Panel = class {
  constructor(root, daylight, clock, face, more) {
    this.daylight = daylight;
    this.clock = clock;
    this.more = more || {};
    this.btn = OT.el("button", "panel-btn", root);
    this.btn.setAttribute("aria-label", "設定");
    this.box = OT.el("div", "panel", root);
    this.box.hidden = true;
    this.box.innerHTML = `
      <div class="tabs" role="tablist"><button type="button" data-tab="life">生活</button><button type="button" data-tab="talk">話す・音</button><button type="button" data-tab="view">画面</button><button type="button" data-tab="test">ためし</button></div>
      <div class="pane" data-pane="life"></div>
      <div class="pane" data-pane="talk"></div>
      <div class="pane" data-pane="view">
        <label class="row"><span>置き時計モード</span><input type="checkbox" data-k="calm"></label>
        <p class="note">粒を減らして、動きをゆっくりにします（電池にやさしい）</p>
        <label class="row"><span>風のゆれ（光・木・空気の粒）</span><input type="checkbox" data-k="light"></label>
        <p class="note">陽だまりと窓の外の木が風でゆれ、窓のまわりに空気の粒が浮かびます</p>
        <label class="row"><span>画面を消さない</span><input type="checkbox" data-k="wake"></label>
        <p class="note" data-wake-note></p>
        <div class="btns" data-full-row hidden><button type="button" data-full>全画面にする</button></div>
        <p class="note" data-full-row hidden>Android では、全画面のあいだ横向きに固定されます。縦に持っているときは、画面ごと回して横で出します</p>
      </div>
      <div class="pane" data-pane="test">
        <div class="row col"><span>時間のためし <b data-hour></b></span>
          <input type="range" min="0" max="24" step="0.25" data-k="hour">
          <button type="button" data-now>いまの時刻にもどす</button></div>
        <p class="note">生活も、この時刻で動きます</p>
        <div class="row col"><span>季節のためし <b data-season-now></b></span>
          <div class="seg" data-season><button type="button" data-v="">いま</button><button type="button" data-v="spring">春</button><button type="button" data-v="summer">夏</button><button type="button" data-v="autumn">秋</button><button type="button" data-v="winter">冬</button></div></div>
        <div class="row col"><span>天気のためし</span>
          <div class="seg" data-weather><button type="button" data-v="">いま</button><button type="button" data-v="clear">晴れ</button><button type="button" data-v="cloudy">くもり</button><button type="button" data-v="rain">雨</button><button type="button" data-v="snow">雪</button><button type="button" data-v="thunder">雷</button></div></div>
        <p class="note" data-weather-day></p>
        <div class="row col" data-face><span>表情のためし</span>
          <div class="btns"><button type="button" data-look>こっちを見る</button><button type="button" data-talk>話す</button></div>
          <div class="btns" data-moods></div></div>
        <p class="meter" data-meter></p>
      </div>`;
    this.q = (s) => this.box.querySelector(s);
    this.btn.addEventListener("click", (e) => { e.stopPropagation(); this.toggle(); });
    root.addEventListener("click", (e) => { if (!this.box.hidden && !e.composedPath().includes(this.box) && e.target !== this.btn) this.toggle(false); });
    if (OT.sheets) OT.sheets.push(this);
    this.box.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => this.tab(b.dataset.tab)));
    this.tab("life");

    const calm = this.q('[data-k="calm"]');
    calm.checked = !!OT.settings.calm;
    calm.addEventListener("change", () => { OT.settings.calm = calm.checked; OT.saveSettings(); this.applyCalm(); });
    this.applyCalm();

    const light = this.q('[data-k="light"]');
    light.checked = OT.lightOn();
    light.addEventListener("change", () => { OT.settings.light = light.checked; OT.saveSettings(); });

    const wake = this.q('[data-k="wake"]');
    wake.checked = !!OT.settings.wake;
    wake.addEventListener("change", () => { OT.settings.wake = wake.checked; OT.saveSettings(); this.applyWake(); });
    if (!("wakeLock" in navigator)) { wake.disabled = true; this.q("[data-wake-note]").textContent = "この端末では使えません"; }
    this.applyWake();
    OT.visHooks.push((hidden) => !hidden && this.applyWake());

    // 全画面と横固定（12/3）：ブラウザが全画面を使えるときだけ出す（アーティファクトの中や iPhone では出ない）。Android は全画面のあいだ横に固定できる
    const de = document.documentElement;
    if (document.fullscreenEnabled && de.requestFullscreen) {
      this.box.querySelectorAll("[data-full-row]").forEach((e) => { e.hidden = false; });
      const full = this.q("[data-full]");
      const label = () => { full.textContent = document.fullscreenElement ? "全画面をやめる" : "全画面にする"; };
      full.addEventListener("click", () => {
        if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
        de.requestFullscreen({ navigationUI: "hide" })
          .then(() => (screen.orientation && screen.orientation.lock ? screen.orientation.lock("landscape") : null))
          .catch(() => {});
      });
      document.addEventListener("fullscreenchange", label);
      label();
    }

    const hour = this.q('[data-k="hour"]');
    const moved = () => { this.showHour(); this.daylight.apply(true); this.clock.render(); if (this.more.presence) this.more.presence.update(false); if (this.onChange) this.onChange(); };
    hour.addEventListener("input", () => { OT.timeOverride = +hour.value; moved(); });
    this.q("[data-now]").addEventListener("click", () => { OT.timeOverride = null; moved(); });
    this.showHour();
    // 季節・天気のためし（src/world.js）：「いま」は日付で決まる季節と天気
    for (const what of ["season", "weather"]) {
      this.q(`[data-${what}]`).addEventListener("click", (e) => {
        const b = e.target.closest("button");
        if (!b || !OT.world) return;
        OT.world.setTest(what, b.dataset.v);
        moved();
        if (what === "season" && OT.wardrobe) OT.wardrobe.update(); // 季節の服（ためしなので目の前で着がえる）
      });
    }

    if (face) {
      this.q("[data-look]").addEventListener("click", () => { this.toggle(false); face.look(undefined, "look"); });
      this.q("[data-talk]").addEventListener("click", () => { this.toggle(false); face.talk(); });
      // 段で変わる表情（絵が届いた気分だけ）
      const MOOD = { soft: "やわらかい目", shy: "照れる", laugh: "笑う" };
      for (const m of face.available().filter((x) => MOOD[x])) {
        const b = OT.el("button", "", this.q("[data-moods]"));
        b.type = "button";
        b.textContent = MOOD[m];
        b.addEventListener("click", () => { this.toggle(false); face.look(5200, m); });
      }
    } else this.q("[data-face]").hidden = true;
    if (OT.lifePanel) OT.lifePanel(this, this.q('[data-pane="life"]'), this.q('[data-pane="talk"]'));
  }
  tab(name) {
    this.box.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    this.box.querySelectorAll("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== name));
    if (this.onChange) this.onChange();
  }
  toggle(force) {
    const show = force == null ? this.box.hidden : !!force;
    if (show && OT.openSheet) OT.openSheet(this);
    this.box.hidden = !show;
    this.btn.classList.toggle("is-open", show);
    if (show) { this.q('[data-k="hour"]').value = OT.nowHours().toFixed(2); this.showHour(); if (this.onChange) this.onChange(); }
  }
  showHour() {
    const h = OT.nowHours();
    this.q("[data-hour]").textContent = `${Math.floor(h) % 24}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")}${OT.timeOverride != null ? "（ためし）" : ""}`;
    const W = OT.world;
    if (!W) return;
    const NAME = { spring: "春", summer: "夏", autumn: "秋", winter: "冬" }, hm = (x) => `${Math.floor(x)}:${String(Math.round((x % 1) * 60)).padStart(2, "0")}`;
    this.q("[data-season-now]").textContent = `${NAME[W.season]} ・ 日の出 ${hm(W.sun.rise)} ・ 日の入り ${hm(W.sun.set)}`;
    for (const what of ["season", "weather"]) this.q(`[data-${what}]`).querySelectorAll("button").forEach((b) => b.classList.toggle("on", (W.test[what] || "") === b.dataset.v));
    this.q("[data-weather-day]").textContent = W.test.weather ? "" : `今日の天気：${W.describe()}`;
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
