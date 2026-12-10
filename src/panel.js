// 設定：右下の小さなボタンから。右からすべりこむ板（src/sheet.js・12/7）。タブ：生活・話す・音・画面（・ためし＝開発用）
// 生活と話す・音の中身は src/panel-life.js。いちばん下に小さなロゴとクレジット（このアプリについて）
// 12/7 しょーくん「デバッグ画面だと思ってた」：「ためし」は開発用。ロゴを5回つづけて押すと出る・もう一度5回で消える（設定の dev）
OT.Panel = class extends OT.Sheet {
  constructor(root, daylight, clock, face, more) {
    super(root, { cls: "settings", btn: "panel-btn", label: "設定", title: "設定" });
    this.daylight = daylight;
    this.clock = clock;
    this.more = more || {};
    const tabs = OT.el("nav", "tabs", null);
    this.box.insertBefore(tabs, this.body);
    tabs.setAttribute("role", "tablist");
    tabs.innerHTML = `<span class="tab-ink" aria-hidden="true"></span><button type="button" role="tab" data-tab="life">生活</button><button type="button" role="tab" data-tab="talk">話す・音</button><button type="button" role="tab" data-tab="view">画面</button><button type="button" role="tab" data-tab="test">ためし</button>`;
    this.body.innerHTML = `
      <div class="pane cascade" data-pane="life"></div>
      <div class="pane cascade" data-pane="talk"></div>
      <div class="pane cascade" data-pane="view">
        <h3 class="pane-head">画面</h3>
        <label class="row"><span>置き時計モード</span><input type="checkbox" data-k="calm"></label>
        <p class="note">粒を減らして、動きをゆっくりにします（電池にやさしい）</p>
        <label class="row"><span>風のゆれ</span><input type="checkbox" data-k="light"></label>
        <p class="note">陽だまりと窓の外の木が風でゆれ、窓のまわりに空気の粒が浮かびます</p>
        <label class="row"><span>画面を消さない</span><input type="checkbox" data-k="wake"></label>
        <p class="note" data-wake-note></p>
        <div class="btns" data-full-row hidden><button type="button" data-full>全画面にする</button></div>
        <p class="note" data-full-row hidden>Android では、全画面のあいだ横向きに固定されます。縦に持っているときは、画面ごと回して横で出します</p>
      </div>
      <div class="pane cascade" data-pane="test">
        <p class="note dev-note">開発用のためしです。ロゴを5回押すと、このタブを消せます</p>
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
      </div>
      <footer class="about cascade">
        <button type="button" class="about-logo" data-logo aria-label="むかいの席">${OT.logo("small")}</button>
        <p class="credit">ピアノの音：Salamander Grand Piano（Alexander Holm・CC BY 3.0）<br>楽器の音：FluidR3_GM（Frank Wen・MIT ライセンス）<br>曲：コードで作った曲<br>字：Shippori Mincho・EB Garamond（SIL Open Font License）</p>
        <p class="note" data-dev-note></p>
      </footer>`;
    this.box.querySelectorAll("[data-tab]").forEach((b) => b.addEventListener("click", () => this.tab(b.dataset.tab, true)));
    this.tab("life");
    this.dev();
    // ロゴを5回つづけて押す（3秒のうちに）→ 開発用の「ためし」を出す・消す
    let taps = [];
    this.q("[data-logo]").addEventListener("click", () => {
      const now = Date.now();
      taps = taps.filter((t) => now - t < 3000).concat(now);
      if (taps.length < 5) return;
      taps = [];
      OT.settings.dev = !OT.settings.dev;
      OT.saveSettings();
      this.dev();
      this.q("[data-dev-note]").textContent = OT.settings.dev ? "開発用の「ためし」を出しました" : "開発用の「ためし」をしまいました";
    });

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
    let movedRaf = 0; // つまみを動かしているあいだは1こまに1回だけ（12/9 総点検）
    hour.addEventListener("input", () => { OT.timeOverride = +hour.value; cancelAnimationFrame(movedRaf); movedRaf = requestAnimationFrame(moved); });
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
  tab(name, moved) {
    this.cur = name;
    this.box.querySelectorAll("[data-tab]").forEach((b) => { const on = b.dataset.tab === name; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); });
    this.box.querySelectorAll("[data-pane]").forEach((p) => (p.hidden = p.dataset.pane !== name));
    this.ink();
    if (moved) { this.body.scrollTop = 0; this.cascade(this.q(`[data-pane="${name}"]`)); }
    if (this.onChange) this.onChange();
  }
  // タブの下の色の札を、選んだタブへすべらせる
  ink() {
    const b = this.q(`[data-tab="${this.cur}"]`), ink = this.q(".tab-ink");
    if (!b || this.box.hidden) return;
    ink.style.width = `${b.offsetWidth}px`;
    ink.style.transform = `translateX(${b.offsetLeft}px)`;
  }
  dev() {
    const on = !!OT.settings.dev;
    this.q('[data-tab="test"]').hidden = !on;
    if (!on && this.cur === "test") this.tab("life");
    this.ink();
  }
  onOpen() {
    this.q('[data-k="hour"]').value = OT.nowHours().toFixed(2);
    this.showHour();
    if (this.onChange) this.onChange();
    requestAnimationFrame(() => this.ink());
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
      if (OT.settings.wake && !document.hidden && !this.lock && !this.locking) {
        this.locking = true; // たのんでいるあいだに2回目をたのまない（12/9 総点検：2つ取ると切っても画面が消えなくなった）
        try {
          const l = await navigator.wakeLock.request("screen");
          l.addEventListener("release", () => { if (this.lock === l) this.lock = null; });
          if (!OT.settings.wake || document.hidden) await l.release(); else this.lock = l; // たのんでいるあいだに切った・裏にした
        } finally { this.locking = false; }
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
