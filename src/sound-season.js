// 季節と天気の音（12/3 しょーくん「全部おすすめ」）：どれもコードで作る音（音のファイルなし・docs/sounds.md）。音量は環境音のつまみ
// ・雨音：低めにした白い音をずっと（雨の強さで大きさ）＋窓にあたる小さな粒の音
// ・夏：遠くの蝉（昼）・風鈴（風がふわっと強いとき）／秋：虫の声（日が沈んでから夜中まで）
// 季節・時刻・天気は src/world.js（時刻は日の長さに合わせた時刻）。OT.Sound に足す
Object.assign(OT.Sound.prototype, {
  // 雨音：強さに合わせて 3 秒かけて大きさを変える（天気が変わったときと、1 分ごと）
  weather() {
    if (!this.ctx) return;
    const W = OT.world, rain = W ? W.v.rain : 0, c = this.ctx;
    if (rain > 0.01 && !this.rainNode) {
      const s = this.src(9), lp = c.createBiquadFilter(), hp = c.createBiquadFilter(), g = c.createGain();
      lp.type = "lowpass"; lp.frequency.value = 1500;
      hp.type = "highpass"; hp.frequency.value = 200;
      g.gain.value = 0.0001;
      s.connect(lp).connect(hp).connect(g).connect(this.bus.amb);
      s.start();
      this.rainNode = { s, g };
    }
    if (this.rainNode) this.rainNode.g.gain.setTargetAtTime(Math.max(0.0001, 0.09 * Math.pow(rain, 0.8)), c.currentTime, 1.2);
    if (this.on && rain > 0.05) this.later("rainTick", 120 + Math.random() * 600 / rain, () => this.rainTick());
    if (this.on) this.later("weather", 60000, () => this.on && this.weather()); // 12/12 音なし・裏のときは予約しない（予約が残ると、入れたときに雨粒の音が1分おくれた）
  },
  // 窓にあたる雨粒：短い高い音（左の窓のほう・ばらばらに）
  rainTick() {
    const W = OT.world, rain = W ? W.v.rain : 0;
    if (!this.on || rain <= 0.05) return;
    const c = this.ctx, t = c.currentTime + 0.01, s = this.src(1), f = c.createBiquadFilter(), g = c.createGain(), p = c.createStereoPanner ? c.createStereoPanner() : null;
    f.type = "bandpass"; f.Q.value = 3; f.frequency.value = 2200 + Math.random() * 3000;
    this.env(g, t, 0.002, 0.012 + Math.random() * 0.02 * rain, 0.04);
    let out = s.connect(f).connect(g);
    if (p) { p.pan.value = -0.2 - Math.random() * 0.7; out = out.connect(p); }
    out.connect(this.bus.amb);
    s.start(t, Math.random()); s.stop(t + 0.08);
    this.later("rainTick", 80 + Math.random() * 500 / rain, () => this.rainTick());
  },
  // 雷（12/7・src/thunder.js から）：delay 秒あとにゴロゴロ。power＝1 近い（バリッと割れる音つき）〜 0.3 遠い（低くこもる）
  // 白い音を低くこもらせて、ころがるように大きさをゆらす（4〜7 秒）。pan＝窓のほう
  thunder(power, delay, pan) {
    if (!this.on || !this.ctx) return;
    const c = this.ctx, t = c.currentTime + delay, len = 4 + power * 2 + Math.random() * 1.5;
    const p = c.createStereoPanner ? c.createStereoPanner() : null;
    if (p) { p.pan.value = pan || 0; p.connect(this.bus.amb); }
    const dst = p || this.bus.amb;
    // ゴロゴロ：こもった低い音。大きさは、はじめにふくらんで、ころがりながら小さく
    const s = this.src(9), lp = c.createBiquadFilter(), lp2 = c.createBiquadFilter(), g = c.createGain();
    lp.type = lp2.type = "lowpass"; lp.frequency.value = lp2.frequency.value = 90 + 160 * power;
    const n = 64, curve = new Float32Array(n), peak = 0.55 * power;
    let wob = 1;
    for (let i = 0; i < n; i++) {
      const x = i / (n - 1), env = Math.min(1, x / 0.06) * Math.pow(1 - x, 1.6);
      if (i % 6 === 0) wob = 0.55 + Math.random() * 0.45; // ころがる
      curve[i] = Math.max(0.0001, peak * env * wob);
    }
    curve[0] = 0.0001;
    g.gain.value = 0.0001; // 曲線と同じ時刻にほかの予約を入れない（重なると止まる端末がある）
    g.gain.setValueCurveAtTime(curve, t, len);
    s.connect(lp).connect(lp2).connect(g).connect(dst);
    s.start(t, Math.random()); s.stop(t + len + 0.1);
    // バリッ：近いときだけ、高めの音を短く
    if (power >= 0.9) {
      const k = this.src(1), bp = c.createBiquadFilter(), kg = c.createGain();
      bp.type = "bandpass"; bp.frequency.value = 900; bp.Q.value = 0.6;
      this.env(kg, t - 0.05, 0.005, 0.22, 0.35);
      k.connect(bp).connect(kg).connect(dst);
      k.start(t - 0.05, Math.random()); k.stop(t + 0.5);
    }
  },
  // 季節の音の見まわり（数秒ごと）
  ambient() {
    if (!this.on) return;
    const W = OT.world, s = W ? W.season : "spring", wet = W ? Math.max(W.v.rain, W.v.snow) : 0, h = W ? W.sunHours(OT.nowHours()) : OT.nowHours();
    const now = this.ctx.currentTime;
    if (s === "summer" && wet < 0.3 && h >= 8 && h < 17.5 && now > (this.cicadaEnd || 0) && Math.random() < 0.5) this.cicada();
    if (s === "summer" && wet < 0.5 && h >= 9 && h < 21 && OT.wind && OT.wind.v > 0.42 && now > (this.furinEnd || 0)) this.furin();
    if (s === "autumn" && wet < 0.3 && (h >= 17.8 || h < 4)) this.insects();
    this.later("ambient", 2500 + Math.random() * 4000, () => this.ambient());
  },
  // 遠くの蝉：高い所の白い音を速くゆらして、ふくらんでしぼむ（5〜11 秒）
  cicada() {
    const c = this.ctx, t = c.currentTime + 0.05, len = 5 + Math.random() * 6, s = this.src(9);
    const bp = c.createBiquadFilter(), am = c.createGain(), lfo = c.createOscillator(), depth = c.createGain(), g = c.createGain(), p = c.createStereoPanner ? c.createStereoPanner() : null;
    bp.type = "bandpass"; bp.Q.value = 4; bp.frequency.value = 4200 + Math.random() * 900;
    lfo.frequency.value = 38 + Math.random() * 14; depth.gain.value = 0.5; am.gain.value = 0.5;
    lfo.connect(depth).connect(am.gain);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.05, t + len * 0.3);
    g.gain.setValueAtTime(0.05, t + len * 0.7);
    g.gain.exponentialRampToValueAtTime(0.0001, t + len);
    let out = s.connect(bp).connect(am).connect(g);
    if (p) { p.pan.value = -0.3 - Math.random() * 0.5; out = out.connect(p); }
    out.connect(this.bus.amb);
    s.start(t, Math.random()); lfo.start(t); s.stop(t + len + 0.1); lfo.stop(t + len + 0.1);
    this.cicadaEnd = t + len + 3 + Math.random() * 8;
  },
  // 風鈴：ガラスの高い音（3つの倍音）を 1〜3 回
  furin() {
    const c = this.ctx, t0 = c.currentTime + 0.05, f = 2250 + Math.random() * 200, n = 1 + ((Math.random() * 3) | 0);
    const p = c.createStereoPanner ? c.createStereoPanner() : null;
    if (p) { p.pan.value = -0.55; p.connect(this.bus.amb); }
    for (let i = 0; i < n; i++) {
      const t = t0 + i * (0.22 + Math.random() * 0.4), k = 1 - i * 0.25;
      for (const [m, a, d] of [[1, 0.05, 2.2], [2.76, 0.02, 1.3], [5.4, 0.009, 0.7]]) {
        const o = c.createOscillator(), g = c.createGain();
        o.type = "sine"; o.frequency.value = f * m * (0.995 + Math.random() * 0.01);
        this.env(g, t, 0.004, a * k, d);
        o.connect(g).connect(p || this.bus.amb);
        o.start(t); o.stop(t + d + 0.1);
      }
    }
    this.furinEnd = t0 + 6 + Math.random() * 6;
  },
  // 秋の虫：リーン（高い音を速くふるわせて少しのばす）とコロコロ（短い音を3つ）。とても小さく
  insects() {
    const c = this.ctx, t0 = c.currentTime + 0.05;
    const one = (t, f, len, peak, trill, pan) => {
      const o = c.createOscillator(), am = c.createGain(), lfo = c.createOscillator(), depth = c.createGain(), g = c.createGain(), p = c.createStereoPanner ? c.createStereoPanner() : null;
      o.type = "sine"; o.frequency.value = f;
      lfo.type = "square"; lfo.frequency.value = trill; depth.gain.value = 0.5; am.gain.value = 0.5;
      lfo.connect(depth).connect(am.gain);
      this.env(g, t, 0.03, peak, len);
      let out = o.connect(am).connect(g);
      if (p) { p.pan.value = pan; out = out.connect(p); }
      out.connect(this.bus.amb);
      o.start(t); lfo.start(t); o.stop(t + len + 0.1); lfo.stop(t + len + 0.1);
    };
    if (Math.random() < 0.6) { // リーン
      const f = 4200 + Math.random() * 300, pan = -0.8 + Math.random() * 1.2, n = 1 + ((Math.random() * 3) | 0);
      for (let i = 0; i < n; i++) one(t0 + i * 0.75, f, 0.45, 0.012, 32, pan);
    } else { // コロコロ
      const f = 3500 + Math.random() * 300, pan = -0.8 + Math.random() * 1.2;
      for (let i = 0; i < 3; i++) one(t0 + i * 0.07, f, 0.05, 0.01, 60, pan);
    }
  },
});
