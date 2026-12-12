// 1曲ぶんの予約（OT.BgmDeck）：層の音量・ループ・1小節ずつの音・主旋律のカード・1音・作りなおし。曲がわりのときは2つが重なって入れかわる
// どの曲を鳴らすか・部品の読みこみ・先読みのしくみは src/bgm.js、楽譜は src/bgm-score.js（集中）と src/bgm-pieces.js（朝・昼・夜）
OT.BgmDeck = class {
  constructor(bgm, id, t0, fadeIn) {
    const c = bgm.ctx;
    this.bgm = bgm;
    this.id = id;
    this.S = id === "focus" ? OT.BGM_SCORE : OT.BGM_PIECES[id];
    this.t0 = t0;
    this.out = c.createGain();
    this.out.gain.setValueAtTime(0, c.currentTime);
    this.out.gain.setValueAtTime(0, t0);
    this.vol = this.S.vol || 1; // 曲ごとの大きさ（ふだんの曲は層が多いので集中の曲にそろえる）
    this.fadeIn = fadeIn;
    this.out.gain.linearRampToValueAtTime(this.vol, t0 + fadeIn);
    this.out.connect(bgm.out);
    const lp = (hz) => { const f = c.createBiquadFilter(); f.frequency.value = hz; f.Q.value = 0.5; f.connect(this.out); return f; };
    this.arpF = lp(this.S.arpLP || 3000);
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
    for (const p of ["day", "night"]) { (this.padG[p] = c.createGain()).gain.value = id === "focus" ? 0 : 1; this.padG[p].connect(this.bus.pad); }
    this.rhyG = c.createGain();
    this.rhyG.gain.value = this.rhyOn() ? 1 : 0;
    this.rhyG.connect(this.bus.rhy);
    Object.assign(this, { key: null, P: null, melNext: 2, recent: [], fudanNext: 0, bars: [], nextBar: 0, loops: {}, endT: null });
    for (const n of Object.keys(bgm.buf)) if (bgm.parts.loops[n]) this.startLoop(n);
  }
  // リズム：集中の曲は設定「リズム」・ふだんの曲は曲の一部（いつも）
  rhyOn() { return this.id !== "focus" || !!OT.settings.bgmRhythm; }
  rhythm() { this.rhyG.gain.setTargetAtTime(this.rhyOn() ? 1 : 0, this.bgm.ctx.currentTime, 1.2); }
  // この曲のループか、どの層に入れるか
  loopDest(name) {
    if (this.id === "focus") return { pad_day: this.padG.day, pad_night: this.padG.night, rhythm: this.rhyG, break: this.bus.brk }[name];
    return name === this.S.loops.pad ? this.padG.day : name === this.S.loops.rhy ? this.rhyG : null;
  }
  // ループ：前後に 0.5 秒つきのファイルを loopStart〜loopEnd でくり返す。和音の1周にそろえて途中から入り、3 秒で出てくる
  startLoop(name) {
    const dest = this.loopDest(name);
    if (this.loops[name] || !dest || this.endT != null) return;
    const c = this.bgm.ctx, L = this.bgm.parts.loops[name], pad = this.bgm.parts.loopPad, s = c.createBufferSource(), g = c.createGain();
    const when = Math.max(c.currentTime + 0.1, this.t0);
    s.buffer = this.bgm.buf[name];
    s.loop = true;
    s.loopStart = pad;
    s.loopEnd = pad + L.cycle;
    g.gain.setValueAtTime(0, when);
    g.gain.linearRampToValueAtTime(1, when + 3);
    s.connect(g).connect(dest);
    s.start(when, pad + ((((when - this.t0) % L.cycle) + L.cycle) % L.cycle));
    this.loops[name] = s;
  }
  end() { return this.t0 + this.nextBar * this.S.BAR; } // 予約した小節の終わり
  tick(now, ahead) {
    const S = this.S;
    if (this.id === "focus") {
      const w = this.bgm.weights(Date.now());
      for (const p of ["day", "night"]) {
        if (Math.abs((this.padW[p] ?? -1) - w[p]) > 0.004) { this.padG[p].gain.setTargetAtTime(w[p], now, 4); this.padW[p] = w[p]; }
      }
    }
    const first = Math.ceil((now + 0.05 - this.t0) / S.BAR);
    if (this.nextBar < first) this.nextBar = first; // 遅れた小節はとばす（まとめて鳴らさない）
    while (this.t0 + this.nextBar * S.BAR < now + ahead) { this.plan(this.nextBar, this.t0 + this.nextBar * S.BAR); this.nextBar++; }
    while (this.bars.length && this.bars[0].t < now - 30) this.bars.shift();
  }
  // 消える：時刻 t から sec 秒で。そのあと gone で片づける
  fade(t, sec) {
    const g = this.out.gain, v = t < this.t0 + this.fadeIn ? this.vol * Math.max(0, (t - this.t0) / this.fadeIn) : this.vol; // 入ってくる途中なら、その時の大きさから（12/12 総点検：いきなり大きくなった）
    g.cancelScheduledValues(t);
    g.setValueAtTime(v, t);
    g.linearRampToValueAtTime(0, t + sec);
    this.endT = t + sec;
  }
  unfade(now) {
    const g = this.out.gain, v = g.value;
    g.cancelScheduledValues(now);
    g.setValueAtTime(v, now);
    g.setTargetAtTime(this.vol, now, 0.3);
    this.endT = null;
  }
  gone(now) {
    if (this.endT == null || now < this.endT + 2) return false;
    this.dispose();
    return true;
  }
  dispose() {
    for (const s of Object.values(this.loops)) { try { s.stop(0); } catch (e) { /* もう止まっている */ } }
    for (const r of this.bars) for (const s of r.srcs) { try { s.stop(0); } catch (e) { /* もう止まっている */ } }
    this.loops = {};
    this.bars = [];
    this.out.disconnect();
  }
  // 層の楽器：集中の曲は昼と夜を重みでまぜる・ふだんの曲は1つ
  inst(layer, T) {
    if (this.id === "focus") {
      const w = this.bgm.weights(T), k = layer === "kira" ? "kira" : "note";
      return [[BGM_SETS.day[k], w.day], [BGM_SETS.night[k], w.night]];
    }
    return [[this.S.inst[layer], 1]];
  }
  // 1小節を予約する（tools/bgm/try の planBar と同じ）
  plan(b, t) {
    const S = this.S, T = Date.now() + (t - this.bgm.ctx.currentTime) * 1000;
    this.rec = { b, t, srcs: [], before: { melNext: this.melNext, recent: this.recent, key: this.key, P: this.P, fudanNext: this.fudanNext } };
    this.bars.push(this.rec);
    this.bgm.stat.bars++;
    const key = (this.id === "focus" && S.wave(this.bgm.pomo, T)) || "fudan";
    if (key !== this.key || (key === "fudan" && t >= this.fudanNext)) {
      const sec = !this.key ? 2.5 : key === this.key ? 8 : key === "kyukei" || this.key === "kyukei" ? 8 : 12; // 場面が変わるときは 8〜12 秒でまぜる
      this.P = key === "fudan" ? S.fudan() : S.PH[key];
      if (key === "fudan") this.fudanNext = t + bgmRnd(40, 80);
      if (this.P.mel) this.melNext = Math.max(this.melNext, b + 2 + (b % 2));
      for (const k of BGM_LAYERS) this.rampAt(k, this.P.g[k], t, sec);
      this.key = key;
    }
    const P = this.P, ch = S.CH[Math.floor(b / 2) % S.CH.length], sw = (bt) => (S.swing && bt % 1 === 0.5 ? S.swing : 0);
    if (P.arp && Math.random() < P.arpP) {
      let d = P.arp;
      if (d === "m" && Math.random() < 0.2) d = "f";
      if (d === "s" && Math.random() < 0.15) d = "m";
      const list = this.inst("arp", T);
      for (const [bt, i] of bgmPick(S.ARP[d])) this.note("arp", list, ch[i], t + (bt + sw(bt)) * S.BEAT + bgmRnd(-0.008, 0.008), 0.5 + bgmRnd(0, 0.15) - (bt % 1 ? 0.08 : 0), { rel: 2.4 });
    }
    if (P.mel && b >= this.melNext && b % 2 === 0) this.card(b, t, T);
    if (S.KIRA.length && this.inst("kira", T)[0][0] && Math.random() < P.kira) {
      const n = 1 + Math.floor(Math.random() * 3), list = this.inst("kira", T);
      for (let k = 0; k < n; k++) this.note("kira", list, bgmPick(S.KIRA), t + Math.floor(Math.random() * 8) * S.BEAT / 2, bgmRnd(0.4, 0.65), { pan: bgmRnd(-0.5, 0.5) });
    }
  }
  // 主旋律：カードをくじで（直前の3枚は出ない）。強さ・左右・こもり具合を毎回少し変える。終わったら弾かない時間
  card(b, t, T) {
    const S = this.S, c = this.bgm.ctx, sw = (bt) => (S.swing && bt % 1 === 0.5 ? S.swing : 0);
    let i;
    do { i = Math.floor(Math.random() * S.CARDS.length); } while (this.recent.includes(i));
    this.recent = [...this.recent, i].slice(-3);
    const cd = S.CARDS[i], len = Math.max(...cd.map((n) => n[0] + n[2])), oct = Math.random() < S.oct && Math.min(...cd.map((n) => n[1])) >= 66 ? -12 : 0, amp = bgmRnd(0.85, 1.05);
    const lp = S.melLP || [2200, 3800], list = this.inst("mel", T);
    this.melF.frequency.setTargetAtTime(bgmRnd(lp[0], lp[1]), t, 0.4);
    let dest = this.bus.mel;
    if (c.createStereoPanner) { dest = c.createStereoPanner(); dest.pan.value = bgmRnd(-0.3, 0.3); dest.connect(this.bus.mel); }
    cd.forEach(([bt, m, du], j) => this.note("mel", list, m + oct, t + (bt + sw(bt)) * S.BEAT + bgmRnd(-0.012, 0.012), amp * (0.62 + bgmRnd(0, 0.12) - (j === cd.length - 1 ? 0.06 : 0)), { rel: du * S.BEAT + 0.7, dest }));
    this.melNext = b + Math.ceil(len / 8) * 2 + Math.round(bgmRnd(this.P.mel[0], this.P.mel[1]));
    this.melNext += this.melNext % 2;
    this.bgm.stat.card = i + 1;
  }
  // 1音：いちばん近い高さの音をずらして鳴らす。list＝[[楽器, 重み]]（読めていない楽器はとばす）
  note(layer, list, midi, when, vel, opt) {
    const c = this.bgm.ctx, st = this.bgm.stat;
    when = Math.max(when, c.currentTime);
    for (const [name, wt] of list) {
      const B = this.bgm.buf[name], M = this.bgm.parts.notes[name];
      if (!name || wt < 0.03 || !B || !M) continue;
      let bi = 0, bd = 99;
      M.roots.forEach((r, i) => { const d = Math.abs(midi - r); if (d < bd) { bd = d; bi = i; } });
      const src = c.createBufferSource(), g = c.createGain(), lv = wt * vel ** 1.5 * 10 ** (((-21 - M.db[bi]) * 0.6) / 20);
      src.buffer = B[bi];
      src.playbackRate.value = 2 ** ((midi - M.roots[bi]) / 12);
      g.gain.setValueAtTime(lv, when);
      src.connect(g);
      let out = g;
      if (opt.pan && c.createStereoPanner) { out = c.createStereoPanner(); out.pan.value = opt.pan; g.connect(out); }
      out.connect(opt.dest || this.bus[layer]);
      src.start(when);
      if (opt.rel) { g.gain.setValueAtTime(lv, when + opt.rel); g.gain.linearRampToValueAtTime(0, when + opt.rel + 0.9); src.stop(when + opt.rel + 1); }
      this.rec.srcs.push(src);
      st.notes++;
      st[name] = (st[name] || 0) + 1;
    }
  }
  // 層の音量：時刻 t から sec 秒でまっすぐ（前のまぜが終わってから）。記録して、途中の値を出せるように
  rampAt(k, to, t, sec) {
    const R = this.R[k], last = R[R.length - 1], t1 = Math.max(t, last ? last.t2 : 0), a = this.gv(k, t1), p = this.bus[k].gain;
    p.setValueAtTime(a, t1);
    p.linearRampToValueAtTime(to, t1 + sec);
    R.push({ a, b: to, t1, t2: t1 + sec, bar: this.rec.b }); // bar＝どの小節で決めたか（作りなおしで消す目印）
    while (R.length > 1 && R[1].t2 < this.bgm.ctx.currentTime) R.shift();
  }
  gv(k, t) {
    let r = null;
    for (const x of this.R[k]) if (x.t1 <= t) r = x;
    return !r ? 0 : t >= r.t2 ? r.b : r.a + ((r.b - r.a) * (t - r.t1)) / (r.t2 - r.t1);
  }
  // 次の小節から先の予約を消して、そこから作りなおす（音量のまぜも、その小節より前の分だけ残す）
  replan(now) {
    const keep = Math.max(0, Math.floor((now - this.t0) / this.S.BAR) + 1), i = this.bars.findIndex((r) => r.b >= keep);
    if (i < 0) return;
    const cut = this.bars.splice(i);
    for (const r of cut) for (const s of r.srcs) { try { s.stop(0); } catch (e) { /* もう止まっている */ } }
    Object.assign(this, cut[0].before);
    this.nextBar = cut[0].b;
    for (const k of BGM_LAYERS) {
      const p = this.bus[k].gain, v = this.gv(k, now), R = (this.R[k] = this.R[k].filter((r) => r.bar < cut[0].b));
      p.cancelScheduledValues(now);
      p.setValueAtTime(v, now);
      for (const r of R) if (r.t2 > now) { if (r.t1 > now) p.setValueAtTime(r.a, r.t1); p.linearRampToValueAtTime(r.b, r.t2); }
    }
  }
};
