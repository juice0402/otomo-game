// BGM：層を重ねるコードの曲を鳴らす（楽譜と波は src/bgm-score.js・1小節ずつの予約は src/bgm-play.js・部品は audio/bgm/・出どころは docs/sounds.md）
// 層：土台の和音（ループ）・ゆれる伴奏・主旋律（カード）・きらめき・リズム（ループ・設定「リズム」・はじめはオフ）・休憩の音（ループ）
// ・Web Audio で先に予約する：見えるときは 4 秒先まで（1 秒ごと）・裏では 80 秒先まで（裏のタイマーは1分に1回まで遅れるため）。requestAnimationFrame は使わない
// ・自分の AudioContext（latencyHint: playback）。src/sound.js の環境音・生活音は裏で止めるが、BGM は設定「裏でも BGM を鳴らす」（はじめはオン）なら止めない
// ・場面（ポモドーロの波・休憩・ふだんの波）は小節ごとに、その小節の時刻で決める（先読みしても区切りがずれない）。変わるときはゆっくり
// ・昼＝ピアノとチェレスタ・夜＝エレピとビブラフォン。夜の濃さ（src/daylight.js の at().night）でまぜる
// ・部品は音のボタンで入れたときにはじめて読む（fetch → decodeAudioData。いる物から順に）
const BGM_LAYERS = ["pad", "arp", "mel", "kira", "rhy", "brk"];
const BGM_SETS = { day: { note: "piano", kira: "celesta", pad: "pad_day" }, night: { note: "ep", kira: "vibes", pad: "pad_night" } };
const BGM_GAIN = 2.5; // 音量のつまみの2乗 × これ（つまみ 0.6 で、ためしのページのはじめより 4dB ほど小さい）
const bgmRnd = (a, b) => a + Math.random() * (b - a);
const bgmPick = (a) => a[Math.floor(Math.random() * a.length)];

OT.Bgm = class {
  constructor(sound, daylight, pomo) {
    if (OT.settings.bgmRhythm == null) OT.settings.bgmRhythm = false;
    if (OT.settings.bgmBack == null) OT.settings.bgmBack = true;
    this.parts = OT.BGM_PARTS || null; // ビルドが入れる（部品の場所と長さ）
    this.daylight = daylight;
    this.pomo = pomo;
    this.ctx = null;
    this.buf = {};
    this.loading = {};
    this.loops = {};
    this.hidden = document.hidden;
    this.timer = 0;
    this.every = 0;
    this.stat = { notes: 0, bars: 0, ahead: 0, card: 0 }; // 点検用（OT.debug.bgm.stat）
    sound.bgm = this; // 音のボタン・音量・見える／見えないは src/sound.js から来る
  }
  get want() { return !!(this.parts && OT.settings.sound && (!this.hidden || OT.settings.bgmBack)); }
  sync(hidden) {
    const back = (this.hidden && !hidden) || (this.ctx && this.ctx.state !== "running");
    this.hidden = hidden;
    if (!this.want) return this.pause();
    if (!this.ctx && !this.boot()) return;
    clearTimeout(this.sus);
    if (this.ctx.state !== "running") this.ctx.resume().catch(() => {});
    this.volume();
    if (back) this.replan(); // 裏で先まで予約した分は、次の小節から作りなおす（もどってから変えた事がすぐ効く）
    this.need();
    this.run();
  }
  setting() {
    if (this.ctx) this.rhyG.gain.setTargetAtTime(OT.settings.bgmRhythm ? 1 : 0, this.ctx.currentTime, 1.2);
    this.sync(document.hidden);
  }
  boot() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return false;
    let c;
    try { c = new AC({ latencyHint: "playback" }); } catch (e) { c = new AC(); }
    this.ctx = c;
    const comp = c.createDynamicsCompressor();
    comp.threshold.value = -16; comp.ratio.value = 3; comp.attack.value = 0.02; comp.release.value = 0.3;
    this.out = c.createGain();
    this.out.gain.value = 0;
    this.out.connect(comp);
    comp.connect(c.destination);
    const lp = (hz) => { const f = c.createBiquadFilter(); f.frequency.value = hz; f.Q.value = 0.5; f.connect(this.out); return f; };
    this.arpF = lp(3000);
    this.melF = lp(3000); // 主旋律のこもり具合（カードごとに変える）
    this.bus = {};
    this.R = {};
    for (const k of BGM_LAYERS) {
      const g = (this.bus[k] = c.createGain());
      g.gain.value = 0;
      g.connect(k === "arp" ? this.arpF : k === "mel" ? this.melF : this.out);
      this.R[k] = [];
    }
    this.padG = {};
    this.padW = {};
    for (const p of ["day", "night"]) { (this.padG[p] = c.createGain()).gain.value = 0; this.padG[p].connect(this.bus.pad); }
    this.rhyG = c.createGain();
    this.rhyG.gain.value = OT.settings.bgmRhythm ? 1 : 0;
    this.rhyG.connect(this.bus.rhy);
    Object.assign(this, { t0: null, key: null, P: null, melNext: 2, recent: [], fudanNext: 0, bars: [], nextBar: 0 });
    return true;
  }
  volume() {
    if (!this.ctx) return;
    const v = OT.settings.vol.bgm;
    this.out.gain.setTargetAtTime(this.want ? v * v * BGM_GAIN : 0, this.ctx.currentTime, 0.15);
  }
  pause() {
    clearInterval(this.timer);
    this.timer = this.every = 0;
    const c = this.ctx;
    if (!c || c.state !== "running") return;
    this.out.gain.setTargetAtTime(0, c.currentTime, 0.1);
    clearTimeout(this.sus);
    this.sus = setTimeout(() => { if (!this.want) c.suspend().catch(() => {}); }, 600);
  }
  // 夜の濃さ → 昼と夜の楽器の重み（足して同じ大きさ）。T＝壁の時計の時刻（ms）
  weights(T) {
    const h = OT.nowHours() + (T - Date.now()) / 3.6e6, n = this.daylight.at(((h % 24) + 24) % 24).night;
    return { day: Math.cos((n * Math.PI) / 2), night: Math.sin((n * Math.PI) / 2) };
  }
  // いる部品を読む（いまの時間の楽器 → 休憩の音 → リズム）。読めなかったら1分あけて読みなおす
  need() {
    if (!this.ctx || Date.now() - (this.failAt || 0) < 60000) return;
    const w = this.weights(Date.now()), list = [];
    for (const p of ["day", "night"]) if (w[p] > 0.03) list.push(BGM_SETS[p].note, BGM_SETS[p].pad, BGM_SETS[p].kira);
    list.push("break");
    if (OT.settings.bgmRhythm) list.push("rhythm");
    for (const n of list) {
      if (this.loading[n]) continue;
      this.loading[n] = true;
      this.chain = (this.chain || Promise.resolve()).then(() => this.load(n));
    }
  }
  async load(name) {
    const P = this.parts, c = this.ctx;
    const get = async (url) => { const r = await fetch(url); if (!r.ok) throw new Error(url); return c.decodeAudioData(await r.arrayBuffer()); };
    try {
      this.buf[name] = P.notes[name] ? await Promise.all(P.notes[name].files.map(get)) : await get(P.loops[name].file);
    } catch (e) {
      this.loading[name] = false;
      this.failAt = Date.now();
      console.warn("BGM の部品を読めませんでした", name);
      return;
    }
    if (P.loops[name] && this.t0 != null) this.startLoop(name);
    if (this.t0 == null && (name === "piano" || name === "ep")) this.start(); // 1音ずつの音がそろったら始める（ループは読めしだい入る）
  }
  start() {
    this.t0 = this.ctx.currentTime + 0.3;
    this.nextBar = 0;
    for (const n of Object.keys(this.buf)) if (this.parts.loops[n]) this.startLoop(n);
    this.run();
  }
  // ループ：前後に 0.5 秒つきのファイルを loopStart〜loopEnd でくり返す。和音の1周にそろえて途中から入り、3 秒で出てくる
  startLoop(name) {
    if (this.loops[name]) return;
    const c = this.ctx, L = this.parts.loops[name], pad = this.parts.loopPad, s = c.createBufferSource(), g = c.createGain();
    const when = Math.max(c.currentTime + 0.1, this.t0);
    s.buffer = this.buf[name];
    s.loop = true;
    s.loopStart = pad;
    s.loopEnd = pad + L.cycle;
    g.gain.setValueAtTime(0, when);
    g.gain.linearRampToValueAtTime(1, when + 3);
    s.connect(g).connect(name === "pad_day" ? this.padG.day : name === "pad_night" ? this.padG.night : name === "rhythm" ? this.rhyG : this.bus.brk);
    s.start(when, pad + ((((when - this.t0) % L.cycle) + L.cycle) % L.cycle));
    this.loops[name] = s;
  }
  run() {
    if (this.t0 == null || !this.want) return;
    const every = this.hidden ? 5000 : 1000;
    if (this.every !== every) {
      clearInterval(this.timer);
      this.every = every;
      this.timer = setInterval(() => this.tick(), every);
    }
    this.tick();
  }
  tick() {
    const c = this.ctx;
    if (!c || c.state !== "running" || this.t0 == null) return;
    const S = OT.BGM_SCORE, now = c.currentTime, ahead = this.hidden ? 80 : 4, w = this.weights(Date.now());
    for (const p of ["day", "night"]) {
      if (Math.abs((this.padW[p] ?? -1) - w[p]) > 0.004) { this.padG[p].gain.setTargetAtTime(w[p], now, 4); this.padW[p] = w[p]; }
    }
    this.need();
    const first = Math.ceil((now + 0.05 - this.t0) / S.BAR);
    if (this.nextBar < first) this.nextBar = first; // 遅れた小節はとばす（まとめて鳴らさない）
    while (this.t0 + this.nextBar * S.BAR < now + ahead) { this.plan(this.nextBar, this.t0 + this.nextBar * S.BAR); this.nextBar++; }
    while (this.bars.length && this.bars[0].t < now - 30) this.bars.shift();
    this.stat.ahead = this.t0 + this.nextBar * S.BAR - now;
  }
};
