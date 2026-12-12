// 表情：目・頬・口のまわりだけの小さな絵を、呼吸する入れ物の中で差しかえる
// look＝本から目を上げてこちらを見てほほえむ・talk＝その目で口を動かす。そのあいだ瞬きは休む
// 自分から見るのは src/gaze.js（12/2 決まった）。話すのは src/talk.js から（12/2 頻度が決まった）と、設定の「ためし」
// 12/2 関係の段で表情が変わる（しょーくん「全部おすすめで」）：気分（mood）＝look（ふつう）・soft（恋人のやわらかい目）・
// shy（照れて目をそらす）・laugh（うれしくて目を細める）。組み合わせは scene の face.moods。絵がまだない気分は look で代わる
OT.Face = class {
  constructor(st, cfg, blink) {
    const holder = st.holders[cfg.on];
    this.blink = blink;
    this.parts = {};
    for (const [key, f] of Object.entries(cfg.parts)) this.parts[key] = OT.part(st, holder, f);
    // 服ごとの目（12/10 しょーくん「表情を変えた時に、目尻が髪の毛に残る・髪の位置が少し変わる」）：その服の絵から目だけ変えた差分。
    // 着ている服にあれば、共通の目のかわりに出す（読むのは着ている服の分だけ・prepare）
    this.bake = st.bake;
    this.wear = {};
    for (const [w, ps] of Object.entries(cfg.wear || {})) {
      this.wear[w] = {};
      for (const [key, f] of Object.entries(ps)) this.wear[w][key] = f ? OT.part(st, holder, f, "face_wear") : null; // null＝服の絵の目のまま
    }
    this.moods = cfg.moods || { look: { eyes: ["lookEyes"], mouth: "lookMouth" } };
    this.timers = [];
    this.now = null; // いまの気分（表情の最中だけ）
  }
  own() { return this.wear[OT.wardrobe ? OT.wardrobe.now : "base"] || {}; }
  ownBoxes() { return Object.values(this.wear).flatMap((p) => Object.values(p)).filter(Boolean); }
  set(keys) {
    const own = this.own(), on = new Set(keys.map((k) => (k in own ? own[k] : this.parts[k])));
    for (const box of [...Object.values(this.parts), ...this.ownBoxes()]) box.style.display = on.has(box) ? "block" : "none";
  }
  // 着がえたら、その服の目を読む（ほかの服の目は捨てる）
  prepare(w) {
    if (!this.bake.started) { if (!OT.CHECK) OT.afterPaint(() => this.prepare(OT.wardrobe ? OT.wardrobe.now : w)); return; } // 開くときは舞台が出てから（点検ははじめから読む）
    for (const [k, ps] of Object.entries(this.wear)) for (const box of Object.values(ps).filter(Boolean)) {
      if (k === w) this.bake.need(box.bakeItem); else if (this.bake.started) this.bake.drop(box.bakeItem);
    }
  }
  // その気分の絵がそろっているか（目の1枚めと口があればよい。頬はあれば出す）
  has(mood) {
    const m = this.moods[mood];
    return !!(m && this.parts[m.eyes[0]] && this.parts[m.mouth]);
  }
  mood(m) { return this.has(m) ? this.moods[m] : this.moods.look; }
  keys(m, mouth) { const x = this.mood(m); return [...x.eyes, mouth || x.mouth]; }
  // 段で選ぶ：作業仲間はいつものほほえみ・友だちはときどき笑う・親友はやわらかい目と笑いがふえ、ときどき照れる（12/12 恋人の段はなくした）
  pick() {
    const st = OT.bond ? OT.bond.stage : "work", r = Math.random();
    if (st === "best") return r < 0.4 ? "soft" : r < 0.5 ? "shy" : r < 0.72 ? "laugh" : "look";
    if (st === "friend") return r < 0.88 ? "look" : "laugh";
    return "look";
  }
  available() { return Object.keys(this.moods).filter((m) => this.has(m)); }
  get busy() { return this.timers.length > 0; } // 表情の最中
  later(fn, ms) { this.timers.push(setTimeout(fn, ms)); }
  clear() { this.timers.forEach(clearTimeout); this.timers = []; }
  begin(mood) {
    this.clear();
    if (this.blink) this.blink.stop();
    this.now = this.has(mood) ? mood : "look";
  }
  look(ms = 4200, mood) {
    if (!this.parts.lookEyes || OT.SHOT) return; // ストアのスクショの場面は表情を変えない（毎回同じ顔・12/12【ios】）
    this.begin(mood || this.pick());
    const P = OT.pose; // しぐさ（src/pose.js・12/7）：見るとき少し顔を上げる・照れたら少しうつむく・笑うと肩がはずむ
    if (P) P.look();
    if (this.now === "shy") { // 照れる：まず目が合って（やわらかい目かいつもの目）、少しして目をそらす
      this.set(this.keys(this.has("soft") ? "soft" : "look"));
      this.later(() => { this.set(this.keys("shy")); if (P) P.shy(); }, Math.min(1400, ms * 0.35));
    } else this.set(this.keys(this.now));
    if (this.now === "laugh" && P) this.later(() => P.laugh(), 120);
    this.later(() => this.back(), ms);
  }
  talk(ms = 1800, mood) {
    if (OT.SHOT) return;
    if (!this.parts.talkMouth) return this.look(undefined, mood);
    this.look(ms + 1600, mood);
    const m = this.now === "shy" ? "shy" : this.now;
    let t = 500, open = false;
    while (t < 500 + ms) {
      open = !open;
      const keys = this.keys(m, open ? "talkMouth" : null);
      this.later(() => this.set(keys), t);
      t += 130 + Math.random() * 120;
    }
    this.later(() => this.set(this.keys(m)), t);
    // 話しながら小さくうなずく：話しはじめて少しして1回・長いときは終わりぎわにもう1回
    if (OT.pose) {
      this.later(() => OT.pose.nod(), 500 + Math.min(650, ms * 0.35));
      if (ms >= 1600) this.later(() => OT.pose.nod(), 500 + ms * 0.82);
    }
  }
  back() {
    this.clear();
    this.now = null;
    this.set([]);
    if (OT.pose) OT.pose.rest();
    if (this.blink && !document.hidden) this.blink.schedule();
  }
};
