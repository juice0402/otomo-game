// 音：Web Audio で、コードで作った音だけ（環境音・生活音は音のファイルなし。出どころは docs/sounds.md）
// 12/2 しょーくん：最初は音なし・ボタン1つで入れる。BGM・環境音・生活音の3つの音量（声は未決定なので枠なし）
// ・生活音：ページをめくる音（仕事・読書のあいだ）・カップの音（お茶）・椅子の音（出かける・戻る）・ポモドーロの区切りの鈴
// ・環境音：部屋の空気の音（とても小さく）・昼の鳥（春がいちばん多い）・季節と天気の音（src/sound-season.js：雨音・夏の蝉と風鈴・秋の虫）
// ・BGM：src/bgm.js（自分の AudioContext）。ここの入れる・切る・音量・見える／見えないを this.bgm に伝える。
//   ここの音（環境音・生活音）は裏で止めるが、BGM は設定「裏でも BGM を鳴らす」なら止めない
OT.Sound = class {
  constructor() {
    if (OT.settings.sound == null) OT.settings.sound = false;
    const V = { bgm: 0.6, amb: 0.5, life: 0.7 }, v0 = OT.settings.vol && typeof OT.settings.vol === "object" ? OT.settings.vol : {};
    for (const k in V) { const x = +v0[k]; if (k in v0 && Number.isFinite(x)) V[k] = OT.clamp(x, 0, 1); } // こわれた値は使わない（12/9 総点検：音を入れると止まった）
    OT.settings.vol = V;
    this.ctx = null;
    this.bus = {};
    this.timers = {};
    this.act = null;
    OT.visHooks.push((hidden) => this.sync(hidden));
    // 音を入れたまま開きなおしたときは、さわったときに鳴らしはじめる（ブラウザの決まり）
    // 12/9 総点検：さわるたびに sync していた → タップのたびに鳥が鳴き、ページの音の待ちが毎回やりなおしになった。止まっているときだけ
    // 12/12 しょーくん「音を出すにした状態でキャラを変えても音が鳴らない」（キャラを変えると読みなおす）：指でさわる端末では pointerdown は
    //   「音を出してよい操作」に入らない（iPad・スマホ）→ 指をはなしたとき・クリック・キーでも。BGM の入れ物（別の AudioContext）が止まっているときも
    const kick = () => {
      if (!OT.settings.sound) return;
      const b = this.bgm && this.bgm.ctx;
      if (!this.ctx || this.ctx.state !== "running" || (b && this.bgm.want && b.state !== "running")) this.sync(false);
    };
    for (const ev of ["pointerdown", "pointerup", "touchend", "click", "keydown"]) window.addEventListener(ev, kick, { passive: true, capture: true });
  }
  get on() { return !!(OT.settings.sound && this.ctx && this.ctx.state === "running" && !document.hidden); }
  ensure() {
    if (this.ctx) return this.ctx;
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    const c = (this.ctx = new AC());
    c.onstatechange = () => {
      if (c.state !== "running") return;
      if (OT.settings.sound && !document.hidden) this.loops(); // 電話などで止まって戻ったとき（12/9 総点検）
      else c.suspend().catch(() => {}); // 12/12 音の総点検：切ったあとに、前の「入れる」の resume が間に合ってしまった（すばやく入れる・切る）→ 部屋の空気の音が鳴りつづけた。止めなおす
    };
    this.master = c.createGain();
    this.master.connect(c.destination);
    for (const k of ["bgm", "amb", "life"]) { this.bus[k] = c.createGain(); this.bus[k].connect(this.master); }
    this.volume();
    // 白い音（いろいろな音のもと）を1つだけ作っておく
    const n = c.sampleRate * 2, buf = c.createBuffer(1, n, c.sampleRate), d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    this.noise = buf;
    return c;
  }
  volume() {
    if (!this.ctx) return;
    for (const k of ["bgm", "amb", "life"]) this.bus[k].gain.setTargetAtTime(OT.settings.vol[k] * OT.settings.vol[k], this.ctx.currentTime, 0.05); // なめらかに（プチプチ音を出さない）
    if (this.bgm) this.bgm.volume();
  }
  // 入れる・切る（ボタンから。ここでだけ音の入れ物を作る）
  toggle(on) {
    OT.settings.sound = on;
    OT.saveSettings();
    if (on) this.ensure();
    this.sync(document.hidden);
  }
  sync(hidden) {
    if (this.bgm) this.bgm.sync(hidden);
    if (!this.ctx) { if (OT.settings.sound && !hidden) this.ensure(); if (!this.ctx) return; }
    const run = OT.settings.sound && !hidden;
    if (run) this.ctx.resume().catch(() => {}); // 12/12 いつも（止める途中に入れなおしたとき、止まったままにならないように）
    if (!run && this.ctx.state !== "suspended") this.ctx.suspend().catch(() => {}); // resume を待っているあいだ・iOS の interrupted でも止める
    if (run) this.loops(); else this.quiet();
  }
  // 音のくり返しを始める：もう回っているものはそのまま（12/9 総点検）。止まっていたもの（音が止まっていて途切れた）だけ
  loops() {
    if (!this.on) return;
    this.room();
    for (const k of ["birds", "pages", "weather", "ambient"]) if (!this.timers[k]) this[k]();
  }
  quiet() { Object.values(this.timers).forEach(clearTimeout); this.timers = {}; }
  later(name, ms, fn) { clearTimeout(this.timers[name]); this.timers[name] = setTimeout(() => { delete this.timers[name]; fn(); }, ms); }
  src(dur) {
    const s = this.ctx.createBufferSource();
    s.buffer = this.noise;
    s.loop = dur > 2;
    return s;
  }
  env(g, t, a, peak, rel) {
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(peak, t + a);
    g.gain.exponentialRampToValueAtTime(0.0001, t + a + rel);
  }
  // 部屋の空気：低い所だけの白い音を、とても小さく（つなぎ目なし）
  room() {
    if (this.roomNode || !this.ctx) return;
    const c = this.ctx, s = this.src(9), f = c.createBiquadFilter(), g = c.createGain();
    f.type = "lowpass"; f.frequency.value = 260;
    g.gain.value = 0.035;
    s.connect(f).connect(g).connect(this.bus.amb);
    s.start();
    this.roomNode = s;
  }
  // 鳥：朝から夕方（日の長さは季節で変わる）。ときどき短く2〜4回さえずる。春がいちばん多く・夏は朝・冬は少し・雨と雪の日はなし（src/world.js）
  birds() {
    if (!this.on) return;
    const W = OT.world, h = W ? W.sunHours(OT.nowHours()) : OT.nowHours(), s = W ? W.season : "spring";
    const rate = W && (W.v.rain > 0.3 || W.v.snow > 0.3) ? 0 : { spring: 1, summer: h < 9 ? 0.8 : 0.25, autumn: 0.5, winter: 0.3 }[s];
    if (h >= 5.5 && h < 17.5 && Math.random() < rate) {
      const c = this.ctx, t0 = c.currentTime + 0.05, base = 2600 + Math.random() * 1600, n = 2 + (Math.random() * 3) | 0;
      for (let i = 0; i < n; i++) {
        const t = t0 + i * (0.11 + Math.random() * 0.06), o = c.createOscillator(), g = c.createGain(), p = c.createStereoPanner ? c.createStereoPanner() : null;
        o.type = "sine";
        o.frequency.setValueAtTime(base * (1 + Math.random() * 0.15), t);
        o.frequency.exponentialRampToValueAtTime(base * (1.25 + Math.random() * 0.2), t + 0.05);
        o.frequency.exponentialRampToValueAtTime(base * 0.9, t + 0.09);
        this.env(g, t, 0.01, 0.05, 0.09);
        let out = o.connect(g);
        if (p) { p.pan.value = -0.6; out = out.connect(p); } // 窓は左
        out.connect(this.bus.amb);
        o.start(t); o.stop(t + 0.14);
      }
    }
    this.later("birds", (5 + Math.random() * 14) * 1000, () => this.birds());
  }
  // ページをめくる音：短いすれる音を2つ
  page() {
    if (!this.on) return;
    const c = this.ctx, t = c.currentTime + 0.02;
    for (const [dt, f0, len, peak] of [[0, 1800, 0.16, 0.16], [0.13, 3200, 0.22, 0.1]]) {
      const s = this.src(1), bp = c.createBiquadFilter(), g = c.createGain();
      bp.type = "bandpass"; bp.Q.value = 0.8;
      bp.frequency.setValueAtTime(f0, t + dt);
      bp.frequency.exponentialRampToValueAtTime(f0 * 2.2, t + dt + len);
      this.env(g, t + dt, 0.02, peak, len);
      s.connect(bp).connect(g).connect(this.bus.life);
      s.start(t + dt, Math.random()); s.stop(t + dt + len + 0.05);
    }
  }
  pages() {
    const a = this.act && this.cfg && this.cfg.pages && this.cfg.pages[this.act];
    if (!a || !this.on) { clearTimeout(this.timers.pages); delete this.timers.pages; return; } // 席をはずしたら、待っていた手元の音も鳴らさない
    this.later("pages", (a[0] + Math.random() * (a[1] - a[0])) * 1000, () => { const h = this.cfg.hand; h === "pen" ? this.pen() : h === "keys" ? this.keys() : this.page(); this.pages(); }); // 手元の音：本（ページ）・ペン・キーボード（life の hand）
  }
  // キーボードの音（12/4 あおい）：うすいノートPC のキーを打つ、やわらかい「とととっ」を短いまとまりで。たまに少し強いキー（決定）
  keys() {
    if (!this.on) return;
    const c = this.ctx, bursts = 1 + ((Math.random() * 3) | 0);
    let t = c.currentTime + 0.02;
    for (let b = 0; b < bursts; b++) {
      const n = 3 + ((Math.random() * 7) | 0);
      for (let i = 0; i < n; i++) {
        const last = i === n - 1 && Math.random() < 0.3, len = 0.025 + Math.random() * 0.015;
        const s = this.src(1), bp = c.createBiquadFilter(), g = c.createGain();
        bp.type = "bandpass"; bp.Q.value = 2.2;
        bp.frequency.value = (last ? 1500 : 2600) + Math.random() * 900;
        this.env(g, t, 0.002, (last ? 0.05 : 0.03) * (0.7 + Math.random() * 0.5), len);
        s.connect(bp).connect(g).connect(this.bus.life);
        s.start(t, Math.random()); s.stop(t + len + 0.03);
        t += 0.07 + Math.random() * 0.11;
      }
      t += 0.35 + Math.random() * 0.9;
    }
  }
  // ペンの音（12/3 こはる）：タブレットの上をペン先がすべる、かすかな「しゅっ」を2〜4回。こつっと置く音をたまに
  pen() {
    if (!this.on) return;
    const c = this.ctx, n = 2 + ((Math.random() * 3) | 0);
    let t = c.currentTime + 0.02;
    for (let i = 0; i < n; i++) {
      const len = 0.12 + Math.random() * 0.22, s = this.src(1), hp = c.createBiquadFilter(), bp = c.createBiquadFilter(), g = c.createGain();
      hp.type = "highpass"; hp.frequency.value = 2400;
      bp.type = "bandpass"; bp.Q.value = 1.2;
      const f0 = 4200 + Math.random() * 2200;
      bp.frequency.setValueAtTime(f0, t);
      bp.frequency.linearRampToValueAtTime(f0 * (0.8 + Math.random() * 0.4), t + len);
      this.env(g, t, 0.03, 0.05 + Math.random() * 0.03, len);
      s.connect(hp).connect(bp).connect(g).connect(this.bus.life);
      s.start(t, Math.random()); s.stop(t + len + 0.05);
      t += len + 0.05 + Math.random() * 0.25;
    }
    if (Math.random() < 0.2) { // ペンをこつっと
      const o = c.createOscillator(), g = c.createGain();
      o.frequency.value = 1700 + Math.random() * 300;
      this.env(g, t + 0.15, 0.002, 0.03, 0.05);
      o.connect(g).connect(this.bus.life);
      o.start(t + 0.15); o.stop(t + 0.25);
    }
  }
  // カップの音：陶器の高い音を短く
  cup() {
    if (!this.on) return;
    const c = this.ctx, t = c.currentTime + 0.02;
    for (const [f, peak, len] of [[2210, 0.05, 0.35], [3530, 0.03, 0.25], [5160, 0.015, 0.18]]) {
      const o = c.createOscillator(), g = c.createGain();
      o.frequency.value = f * (0.98 + Math.random() * 0.04);
      this.env(g, t, 0.003, peak, len);
      o.connect(g).connect(this.bus.life);
      o.start(t); o.stop(t + len + 0.05);
    }
  }
  // 椅子の音：低いこすれる音
  chair() {
    if (!this.on) return;
    const c = this.ctx, t = c.currentTime + 0.02, s = this.src(1), f = c.createBiquadFilter(), g = c.createGain();
    f.type = "bandpass"; f.Q.value = 1.4;
    f.frequency.setValueAtTime(340, t);
    f.frequency.linearRampToValueAtTime(240, t + 0.45);
    this.env(g, t, 0.06, 0.12, 0.45);
    s.connect(f).connect(g).connect(this.bus.life);
    s.start(t, Math.random()); s.stop(t + 0.6);
  }
  // ポモドーロの区切り：やわらかい鈴を2つ
  chime() {
    if (!this.on) return;
    const c = this.ctx, t = c.currentTime + 0.02;
    [[659.3, 0], [987.8, 0.18]].forEach(([f, dt]) => {
      const o = c.createOscillator(), g = c.createGain();
      o.type = "sine"; o.frequency.value = f;
      this.env(g, t + dt, 0.01, 0.09, 1.6);
      o.connect(g).connect(this.bus.life);
      o.start(t + dt); o.stop(t + dt + 1.8);
    });
  }
  // 生活とつなぐ（src/presence.js の hooks）
  follow(presence, cfg) {
    this.cfg = cfg;
    presence.hooks.push((cur, prev, how) => {
      this.act = presence.present && !cur.away ? cur.act : null;
      if (how === "gone" || how === "arrive") this.chair();
      if ((how === "act" && cur.act === "tea") || (how === "return" && prev && prev.away === "tea")) this.later("cup", 2500, () => this.cup());
      this.pages();
      return 0;
    });
  }
};
