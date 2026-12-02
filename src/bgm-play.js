// BGM の予約（src/bgm.js の OT.Bgm に足す）：1小節ずつの音・主旋律のカード・1音・層の音量のまぜ・作りなおし
// 先読みのしくみと場面・昼夜は src/bgm.js の頭、楽譜は src/bgm-score.js
Object.assign(OT.Bgm.prototype, {
  // 1小節を予約する（tools/bgm/try の planBar と同じ）
  plan(b, t) {
    const S = OT.BGM_SCORE, T = Date.now() + (t - this.ctx.currentTime) * 1000;
    this.rec = { b, t, srcs: [], before: { melNext: this.melNext, recent: this.recent, key: this.key, P: this.P, fudanNext: this.fudanNext } };
    this.bars.push(this.rec);
    this.stat.bars++;
    const key = S.wave(this.pomo, T) || "fudan";
    if (key !== this.key || (key === "fudan" && t >= this.fudanNext)) {
      const sec = !this.key ? 2.5 : key === this.key ? 8 : key === "kyukei" || this.key === "kyukei" ? 8 : 12; // 場面が変わるときは 8〜12 秒でまぜる
      this.P = key === "fudan" ? S.fudan() : S.PH[key];
      if (key === "fudan") this.fudanNext = t + bgmRnd(40, 80);
      if (this.P.mel) this.melNext = Math.max(this.melNext, b + 2 + (b % 2));
      for (const k of BGM_LAYERS) this.rampAt(k, this.P.g[k], t, sec);
      this.key = key;
    }
    const P = this.P, w = this.weights(T), ch = S.CH[Math.floor(b / 2) % 4];
    if (P.arp && Math.random() < P.arpP) {
      let d = P.arp;
      if (d === "m" && Math.random() < 0.2) d = "f";
      if (d === "s" && Math.random() < 0.15) d = "m";
      for (const [bt, i] of bgmPick(S.ARP[d])) this.note("arp", "note", w, ch[i], t + bt * S.BEAT + bgmRnd(-0.008, 0.008), 0.5 + bgmRnd(0, 0.15) - (bt % 1 ? 0.08 : 0), { rel: 2.4 });
    }
    if (P.mel && b >= this.melNext && b % 2 === 0) this.card(b, t, w);
    if (Math.random() < P.kira) {
      const n = 1 + Math.floor(Math.random() * 3);
      for (let k = 0; k < n; k++) this.note("kira", "kira", w, bgmPick(S.KIRA), t + Math.floor(Math.random() * 8) * S.BEAT / 2, bgmRnd(0.4, 0.65), { pan: bgmRnd(-0.5, 0.5) });
    }
  },
  // 主旋律：カードをくじで（直前の3枚は出ない）。強さ・左右・こもり具合を毎回少し変える。終わったら弾かない時間
  card(b, t, w) {
    const S = OT.BGM_SCORE, c = this.ctx;
    let i;
    do { i = Math.floor(Math.random() * S.CARDS.length); } while (this.recent.includes(i));
    this.recent = [...this.recent, i].slice(-3);
    const cd = S.CARDS[i], len = Math.max(...cd.map((n) => n[0] + n[2])), oct = Math.random() < 0.15 && Math.min(...cd.map((n) => n[1])) >= 66 ? -12 : 0, amp = bgmRnd(0.85, 1.05);
    this.melF.frequency.setTargetAtTime(bgmRnd(2200, 3800), t, 0.4);
    let dest = this.bus.mel;
    if (c.createStereoPanner) { dest = c.createStereoPanner(); dest.pan.value = bgmRnd(-0.3, 0.3); dest.connect(this.bus.mel); }
    cd.forEach(([bt, m, du], j) => this.note("mel", "note", w, m + oct, t + bt * S.BEAT + bgmRnd(-0.012, 0.012), amp * (0.62 + bgmRnd(0, 0.12) - (j === cd.length - 1 ? 0.06 : 0)), { rel: du * S.BEAT + 0.7, dest }));
    this.melNext = b + Math.ceil(len / 8) * 2 + Math.round(bgmRnd(this.P.mel[0], this.P.mel[1]));
    this.melNext += this.melNext % 2;
    this.stat.card = i + 1;
  },
  // 1音：いちばん近い高さの音をずらして鳴らす。昼と夜の楽器を重みでまぜる（読めていない方はとばす）
  note(layer, kind, w, midi, when, vel, opt) {
    const c = this.ctx;
    when = Math.max(when, c.currentTime);
    for (const p of ["day", "night"]) {
      const name = BGM_SETS[p][kind], B = this.buf[name], M = this.parts.notes[name];
      if (w[p] < 0.03 || !B) continue;
      let bi = 0, bd = 99;
      M.roots.forEach((r, i) => { const d = Math.abs(midi - r); if (d < bd) { bd = d; bi = i; } });
      const src = c.createBufferSource(), g = c.createGain(), lv = w[p] * vel ** 1.5 * 10 ** (((-21 - M.db[bi]) * 0.6) / 20);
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
      this.stat.notes++;
      this.stat[name] = (this.stat[name] || 0) + 1;
    }
  },
  // 層の音量：時刻 t から sec 秒でまっすぐ（前のまぜが終わってから）。記録して、途中の値を出せるように
  rampAt(k, to, t, sec) {
    const R = this.R[k], last = R[R.length - 1], t1 = Math.max(t, last ? last.t2 : 0), a = this.gv(k, t1), p = this.bus[k].gain;
    p.setValueAtTime(a, t1);
    p.linearRampToValueAtTime(to, t1 + sec);
    R.push({ a, b: to, t1, t2: t1 + sec, bar: this.rec.b }); // bar＝どの小節で決めたか（作りなおしで消す目印）
    while (R.length > 1 && R[1].t2 < this.ctx.currentTime) R.shift();
  },
  gv(k, t) {
    let r = null;
    for (const x of this.R[k]) if (x.t1 <= t) r = x;
    return !r ? 0 : t >= r.t2 ? r.b : r.a + ((r.b - r.a) * (t - r.t1)) / (r.t2 - r.t1);
  },
  // 次の小節から先の予約を消して、そこから作りなおす（音量のまぜも、その小節より前の分だけ残す）
  replan() {
    if (!this.ctx || this.t0 == null) return;
    const now = this.ctx.currentTime, keep = Math.floor((now - this.t0) / OT.BGM_SCORE.BAR) + 1, i = this.bars.findIndex((r) => r.b >= keep);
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
  },
});
