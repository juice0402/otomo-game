// BGM：層を重ねるコードの曲を鳴らす（集中の楽譜と波は src/bgm-score.js・ふだんの3曲は src/bgm-pieces.js・1曲ぶんの予約は src/bgm-play.js の OT.BgmDeck・部品は audio/bgm/・出どころは docs/sounds.md）
// 曲（12/12）：ポモドーロ中（休憩もふくむ）＝集中の曲／それ以外＝ふだんの曲（朝・昼・夜）。どれを鳴らすかは pieceAt
// ・曲が変わるときは、いまの曲の予約の終わり（見えるときは4秒先まで・裏では80秒先まで）から 6 秒でまぜる（2つの OT.BgmDeck）
// ・Web Audio で先に予約する：見えるときは 4 秒先まで（1 秒ごと）・裏では 80 秒先まで（裏のタイマーは1分に1回まで遅れるため）。requestAnimationFrame は使わない
// ・自分の AudioContext（latencyHint: playback）。src/sound.js の環境音・生活音は裏で止めるが、BGM は設定「裏でも BGM を鳴らす」（はじめはオン）なら止めない
// ・集中の曲：昼＝ピアノとチェレスタ・夜＝エレピとビブラフォン。夜の濃さ（src/daylight.js の at().night）でまぜる。リズムは設定「リズム」（はじめはオフ）
// ・部品は音のボタンで入れたときにはじめて読む（fetch → decodeAudioData。いまの曲の物から順に）。使わない曲の部品は手ばなす（メモリ）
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
    this.deck = null; // いま鳴らしている曲（OT.BgmDeck）
    this.fading = []; // 消えていく曲
    this.hidden = document.hidden;
    this.timer = 0;
    this.every = 0;
    this.stat = { notes: 0, bars: 0, ahead: 0, card: 0, piece: "" }; // 点検用（OT.debug.bgm.stat）
    this.force = null; // 点検用：曲を決める（OT.debug.bgm.force = "yoru" など・null で時刻どおり）
    sound.bgm = this; // 音のボタン・音量・見える／見えないは src/sound.js から来る
  }
  get want() { return !!(this.parts && OT.settings.sound && (!this.hidden || OT.settings.bgmBack)); }
  sync(hidden) {
    const back = (this.hidden && !hidden) || (this.ctx && this.ctx.state !== "running");
    this.hidden = hidden;
    if (!this.want) return this.pause();
    if (!this.ctx && !this.boot()) return;
    clearTimeout(this.sus);
    this.ctx.resume().catch(() => {}); // 12/12 いつも（切ったすぐあとに入れると、止める途中で resume しないまま止まった）
    this.volume();
    if (back) this.replan(); // 裏で先まで予約した分は、次の小節から作りなおす（もどってから変えた事がすぐ効く）
    this.run();
  }
  setting() {
    if (this.deck) this.deck.rhythm();
    this.sync(document.hidden);
  }
  boot() {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return false;
    let c;
    try { c = new AC({ latencyHint: "playback" }); } catch (e) { c = new AC(); }
    this.ctx = c;
    c.onstatechange = () => { if (c.state === "running" && !this.want) c.suspend().catch(() => {}); }; // 12/12 切ったあとに前の resume が間に合ったとき（sound.js と同じ）
    const comp = c.createDynamicsCompressor();
    comp.threshold.value = -16; comp.ratio.value = 3; comp.attack.value = 0.02; comp.release.value = 0.3;
    this.out = c.createGain();
    this.out.gain.value = 0;
    this.out.connect(comp);
    comp.connect(c.destination);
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
    if (!c) return;
    this.out.gain.setTargetAtTime(0, c.currentTime, 0.1); // 12/12 止まっていても（resume を待っているあいだ・iOS の interrupted）音量は 0 に
    clearTimeout(this.sus);
    if (c.state !== "running") { c.suspend().catch(() => {}); return; }
    this.sus = setTimeout(() => { if (!this.want) c.suspend().catch(() => {}); }, 600);
  }
  // 夜の濃さ → 昼と夜の楽器の重み（足して同じ大きさ）。T＝壁の時計の時刻（ms）
  weights(T) {
    const h = OT.nowHours() + (T - Date.now()) / 3.6e6, n = this.daylight.sunAt(h).night;
    return { day: Math.cos((n * Math.PI) / 2), night: Math.sin((n * Math.PI) / 2) };
  }
  // 時刻 T（ms）に鳴らす曲：ポモドーロ中（休憩・一時停止もふくむ）＝集中／夜の濃さ 0.5 から＝夜／10:30 まで＝朝／ほか＝昼
  pieceAt(T) {
    if (this.force) return this.force;
    if (this.pomo && this.pomo.run) return "focus";
    const h = OT.nowHours() + (T - Date.now()) / 3.6e6, hh = ((h % 24) + 24) % 24;
    return this.daylight.sunAt(h).night >= 0.5 ? "yoru" : hh < 10.5 ? "asa" : "hiru";
  }
  // その曲の部品（読む順）
  partsOf(id) {
    if (id === "focus") {
      const w = this.weights(Date.now()), l = [];
      for (const p of ["day", "night"]) if (w[p] > 0.03) l.push(BGM_SETS[p].note, BGM_SETS[p].pad, BGM_SETS[p].kira);
      l.push("break");
      if (OT.settings.bgmRhythm) l.push("rhythm");
      return l;
    }
    const S = OT.BGM_PIECES[id];
    return [S.inst.arp, S.inst.mel, S.loops.pad, S.inst.kira, S.loops.rhy].filter(Boolean);
  }
  // 1音ずつの音がそろったか（そろうまでは前の曲のまま）
  ready(id) {
    if (id === "focus") return !!(this.buf.piano || this.buf.ep);
    const S = OT.BGM_PIECES[id];
    return !!(this.buf[S.inst.arp] && this.buf[S.inst.mel]);
  }
  // いる部品を読む（つぎの曲 → いまの曲）。使わない曲の部品は手ばなす。読めなかったら1分あけて読みなおす
  need(want) {
    const ids = [want, ...(this.deck ? [this.deck.id] : []), ...this.fading.map((d) => d.id)];
    const keep = new Set(ids.flatMap((id) => this.partsOf(id)));
    for (const n of Object.keys(this.buf)) if (!keep.has(n)) { delete this.buf[n]; this.loading[n] = false; }
    if (Date.now() - (this.failAt || 0) < 60000) return;
    for (const n of keep) {
      if (this.loading[n]) continue;
      this.loading[n] = true;
      this.chain = (this.chain || Promise.resolve()).then(() => this.load(n));
    }
  }
  async load(name) {
    const P = this.parts, c = this.ctx;
    const get = async (url) => { const r = await fetch(url); if (!r.ok) throw new Error(url); return c.decodeAudioData(await r.arrayBuffer()); };
    if (!this.loading[name]) return; // 待っているあいだに、いらなくなった
    let b;
    try {
      b = P.notes[name] ? await Promise.all(P.notes[name].files.map(get)) : await get(P.loops[name].file);
    } catch (e) {
      this.loading[name] = false;
      this.failAt = Date.now();
      console.warn("BGM の部品を読めませんでした", name);
      return;
    }
    if (!this.loading[name]) return;
    this.buf[name] = b;
    if (P.loops[name] && this.deck) this.deck.startLoop(name);
    this.tick();
  }
  run() {
    if (!this.want) return;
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
    if (!c || c.state !== "running" || !this.want) return; // 部品を読み終えたときにも来る（音を切ったあとなら何もしない）
    const now = c.currentTime, ahead = this.hidden ? 80 : 4, want = this.pieceAt(Date.now());
    this.need(want);
    if (!this.deck) {
      if (!this.ready(want)) return;
      this.deck = new OT.BgmDeck(this, want, now + 0.3, 2.5);
    } else if (want !== this.deck.id && this.ready(want)) this.swap(want);
    this.deck.tick(now, ahead);
    this.fading = this.fading.filter((d) => !d.gone(now));
    this.stat.ahead = this.deck.end() - now;
    this.stat.piece = this.deck.id;
  }
  // 曲を変える：いまの曲は予約の終わりから 6 秒で消し、つぎの曲をそこから入れる
  swap(id) {
    const now = this.ctx.currentTime, d = this.deck, p = this.prev;
    // 12/12 音の総点検：まだ鳴りはじめていない曲（ポモドーロを始めてすぐやめた など）は、すぐ捨てる。前の曲にもどるなら、消すのをやめて続ける
    if (d.t0 > now) {
      d.dispose();
      if (p && p.id === id && this.fading.includes(p)) {
        this.fading = this.fading.filter((x) => x !== p);
        this.deck = p;
        this.prev = null;
        p.unfade(now);
        p.replan(now);
      } else this.deck = new OT.BgmDeck(this, id, d.t0, 6);
      return;
    }
    const t = Math.max(d.end(), now + 0.1);
    d.fade(t, 6);
    this.fading.push(d);
    this.prev = d;
    this.deck = new OT.BgmDeck(this, id, t, 6);
  }
  // 次の小節から先の予約を消して作りなおす。まだ始まっていない曲がわりは取りやめる（次の tick でまた決める）
  replan() {
    if (!this.ctx || !this.deck) return;
    const now = this.ctx.currentTime, p = this.prev;
    if (this.deck.t0 > now && p && this.fading.includes(p)) {
      this.deck.dispose();
      this.fading = this.fading.filter((d) => d !== p);
      this.deck = p;
      p.unfade(now);
    }
    this.prev = null;
    this.deck.replan(now);
  }
};
