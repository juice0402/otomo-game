// 設定（板の「設定」・12/10 UI の刷新）：話す・音・タイマーの長さ・画面・（ためし＝開発用）・いちばん下にロゴとクレジット
// 板の上のチップ（音・環境音・全画面・置き時計）もここで作る。話す・音の中身と「暮らし」は src/panel-life.js
// 12/7 しょーくん「デバッグ画面だと思ってた」：「ためし」は開発用。ロゴを5回つづけて押すと出る・もう一度5回で消える（設定の dev）
OT.Panel = class {
  constructor(menu, daylight, clock, face, more) {
    Object.assign(this, { menu, daylight, clock, more: more || {} });
    const pane = (this.pane = menu.panes.set);
    pane.innerHTML = `
      <div class="cascade" data-talk-sec></div>
      <div class="cascade">
        <h3 class="pane-head">タイマー</h3>
        ${[["focus", "集中", 5, 90, 5], ["short", "休憩", 1, 30, 1], ["long", "長い休憩", 5, 60, 5], ["every", "長い休憩は", 2, 8, 1]].map(([k, l, lo, hi, d]) =>
          `<div class="row step" data-l="${k}" data-min="${lo}" data-max="${hi}" data-d="${d}"><span>${l}</span><span class="step-ctl"><button type="button" data-d="-1" aria-label="${k === "every" ? "少なく" : "短く"}">−</button><b></b><button type="button" data-d="1" aria-label="${k === "every" ? "多く" : "長く"}">＋</button></span></div>`).join("")}
      </div>
      <div class="cascade">
        <h3 class="pane-head">画面</h3>
        <label class="row"><span>置き時計モード</span><input type="checkbox" data-k="calm"></label>
        <label class="row"><span>風のゆれ</span><input type="checkbox" data-k="light"></label>
        <label class="row"><span>画面を消さない</span><input type="checkbox" data-k="wake"></label>
        <p class="note" data-wake-note></p>
        <label class="row" data-notify-row hidden><span>タイマーとタスクの通知</span><input type="checkbox" data-k="notify"></label>
      </div>
      <div class="cascade" data-sec="test">
        <h3 class="pane-head">ためし</h3>
        <p class="note dev-note">開発用のためしです。ロゴを5回押すと、ここを消せます</p>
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
    this.q = (s) => pane.querySelector(s);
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
    // タイマーの長さ
    const pomo = OT.pomo;
    pane.querySelectorAll(".step").forEach((row) => row.addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b || !pomo) return;
      const k = row.dataset.l, v = pomo.cfg[k] + +b.dataset.d * +row.dataset.d;
      if (v < +row.dataset.min || v > +row.dataset.max) return;
      pomo.cfg[k] = v;
      // 動いている区切りの長さを短くしたときは、のこりも新しい長さまでに（12/10 総デバッグ：のこりが長さより多くなった）
      const r = pomo.run;
      if (r && r.phase === k) { const L = pomo.len(k); if (r.left != null) r.left = Math.min(r.left, L); else r.end = Math.min(r.end, Date.now() + L); }
      pomo.save();
      pomo.render();
      this.renderSteps();
    }));
    this.renderSteps();

    // 画面
    const calm = this.q('[data-k="calm"]');
    calm.checked = !!OT.settings.calm;
    const setCalm = (on) => { OT.settings.calm = on; OT.saveSettings(); calm.checked = on; this.applyCalm(); };
    calm.addEventListener("change", () => setCalm(calm.checked));
    const light = this.q('[data-k="light"]');
    light.checked = OT.lightOn();
    light.addEventListener("change", () => { OT.settings.light = light.checked; OT.saveSettings(); });
    const wake = this.q('[data-k="wake"]');
    wake.checked = !!OT.settings.wake;
    wake.addEventListener("change", () => { OT.settings.wake = wake.checked; OT.saveSettings(); this.applyWake(); });
    if (!("wakeLock" in navigator) && !OT.app.awake) { wake.disabled = true; this.q("[data-wake-note]").textContent = "この端末では使えません"; }
    this.applyWake();
    OT.visHooks.push((hidden) => !hidden && this.applyWake());
    if (OT.app.notify) { // アプリのときだけ：閉じていても、タイマーの区切りとタスクの時刻をキャラのひとことで（src/app.js）
      const nt = this.q('[data-k="notify"]');
      this.q("[data-notify-row]").hidden = false;
      nt.checked = OT.settings.notify !== false;
      nt.addEventListener("change", () => { OT.settings.notify = nt.checked; OT.saveSettings(); if (OT.appLink) OT.appLink.send(); });
    }

    // 板の上のチップ：音・環境音（小さな札）・全画面（使えるときだけ）・置き時計
    this.pops = { snd: OT.el("div", "pop-snd", null), amb: OT.el("div", "pop-amb", null) };
    this.sndChip = menu.chip("snd", "音", { pop: this.pops.snd, title: "音" });
    menu.chip("amb", "環境音", { pop: this.pops.amb, title: "環境音" }).setIcon("leaf");
    const de = document.documentElement;
    if (document.fullscreenEnabled && de.requestFullscreen && window.APP_PLATFORM !== "ios") { // アプリ（ios-kobo）はいつも全画面なので出さない（12/11） // Android は全画面のあいだ横に固定できる（アーティファクトの中や iPhone では出ない）
      const full = menu.chip("full", "全画面", { act: () => {
        if (document.fullscreenElement) { document.exitFullscreen().catch(() => {}); return; }
        de.requestFullscreen({ navigationUI: "hide" }).then(() => (screen.orientation && screen.orientation.lock ? screen.orientation.lock("landscape") : null)).catch(() => {});
      } });
      full.setIcon("full");
      const label = () => { full.classList.toggle("on", !!document.fullscreenElement); full.querySelector(".chip-label").textContent = document.fullscreenElement ? "全画面をやめる" : "全画面"; };
      document.addEventListener("fullscreenchange", label);
      label();
    }
    this.calmChip = menu.chip("calm", "置き時計", { act: () => setCalm(!OT.settings.calm), title: "置き時計モード" });
    this.calmChip.setIcon("clock");
    this.applyCalm();

    // ためし
    const hour = this.q('[data-k="hour"]');
    const moved = () => { this.showHour(); this.daylight.apply(true); this.clock.render(); if (this.more.presence) this.more.presence.update(false); if (this.onChange) this.onChange(); };
    let movedRaf = 0; // つまみを動かしているあいだは1こまに1回だけ（12/9 総点検）
    hour.addEventListener("input", () => { OT.timeOverride = +hour.value; cancelAnimationFrame(movedRaf); movedRaf = requestAnimationFrame(moved); });
    this.q("[data-now]").addEventListener("click", () => { OT.timeOverride = null; moved(); });
    this.showHour();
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
      const MOOD = { soft: "やわらかい目", shy: "照れる", laugh: "笑う" }; // 段で変わる表情（絵が届いた気分だけ）
      for (const m of face.available().filter((x) => MOOD[x])) {
        const b = OT.el("button", "", this.q("[data-moods]"));
        b.type = "button";
        b.textContent = MOOD[m];
        b.addEventListener("click", () => { this.toggle(false); face.look(5200, m); });
      }
    } else this.q("[data-face]").hidden = true;
    if (OT.lifePanel) OT.lifePanel(this, menu.panes.life, this.q("[data-talk-sec]"), this.pops);
    menu.hooks.push((how, tab) => {
      if (how === "close") return;
      if (tab === "set") { this.q('[data-k="hour"]').value = OT.nowHours().toFixed(2); this.showHour(); this.renderSteps(); }
      if (tab === "life" && this.showLife) this.showLife(); // いまの暮らしの時刻を出しなおす（src/panel-life.js）
      if (this.onChange) this.onChange();
    });
  }
  toggle(on) { this.menu.toggle(on); } // 前の板と同じ呼び方
  get isOpen() { return this.menu.isOpen; }
  renderSteps() {
    const p = OT.pomo;
    if (!p) return;
    this.pane.querySelectorAll(".step").forEach((row) => {
      const k = row.dataset.l, v = p.cfg[k];
      row.querySelector("b").textContent = k === "every" ? `${v} 回ごと` : `${v} 分`;
    });
  }
  dev() { this.q('[data-sec="test"]').hidden = !OT.settings.dev; }
  showHour() {
    const h = OT.nowHours();
    this.q("[data-hour]").textContent = `${Math.floor(h) % 24}:${String(Math.floor((h % 1) * 60)).padStart(2, "0")}${OT.timeOverride != null ? "（ためし）" : ""}`;
    const W = OT.world;
    if (!W) return;
    const NAME = { spring: "春", summer: "夏", autumn: "秋", winter: "冬" }, hm = (x) => OT.hm(x * 60);
    this.q("[data-season-now]").textContent = `${NAME[W.season]} ・ 日の出 ${hm(W.sun.rise)} ・ 日の入り ${hm(W.sun.set)}`;
    for (const what of ["season", "weather"]) this.q(`[data-${what}]`).querySelectorAll("button").forEach((b) => b.classList.toggle("on", (W.test[what] || "") === b.dataset.v));
    this.q("[data-weather-day]").textContent = W.test.weather ? "" : `今日の天気：${W.describe()}`;
  }
  applyCalm() {
    document.documentElement.classList.toggle("calm", !!OT.settings.calm);
    if (this.calmChip) this.calmChip.classList.toggle("on", !!OT.settings.calm);
  }
  async applyWake() {
    if (OT.app.awake) return OT.app.keepAwake(OT.settings.wake && !document.hidden); // アプリは包みで（src/app.js）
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
    if (this.menu.isOpen && this.menu.cur === "set" && OT.settings.dev) this.q("[data-meter]").textContent = text;
  }
};
