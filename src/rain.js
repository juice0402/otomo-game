// 雨と雪の粒・窓ガラスの水滴（12/3 しょーくん「全部おすすめ」。src/world.js の rain・snow の強さで出す）
// 窓の外の層（部屋の層のうしろ）に描くので、ガラスの所だけ見える（花びらと同じ）。水滴もガラスの上（窓わくのうしろ）
// ・雨：細い斜めの線。3つの濃さに分けて、1こまに線のパスを3本だけ描く。風（OT.wind）で少しかたむく
// ・雪：やわらかい丸がゆらゆら落ちる
// ・水滴：ガラスについた小さな玉。ぬれ具合（wet）は雨で上がり、やんでも 15 分くらいかけてかわく。ときどき1つ流れる
// 色はどれも時間の色（bake.tone）と夜の倍率（scene の world.precip.night）。置き時計モードは数を calm 倍
OT.Precip = class extends OT.FxCanvas {
  constructor(slotEl, cfg) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.rain = [];
    this.snow = [];
    this.drops = [];
    this.t = 0;
    this.wet = 0;
  }
  paint(color) {
    const [x0, y0, w, h] = this.rect, X = x0 + w * 0.6, Y = y0 + h * 0.4;
    const c = (rgb) => color(rgb, X, Y, true).map((v) => v | 0).join(",");
    const rain = c([224, 230, 240]), snow = c([250, 251, 255]), dark = c([70, 78, 92]), light = c([236, 242, 250]);
    const sprite = (s, paint) => { const e = document.createElement("canvas"); e.width = e.height = s; paint(e.getContext("2d"), s); return e; };
    const flake = sprite(16, (g, s) => {
      const gr = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
      gr.addColorStop(0, `rgba(${snow},1)`); gr.addColorStop(0.5, `rgba(${snow},0.8)`); gr.addColorStop(1, `rgba(${snow},0)`);
      g.fillStyle = gr; g.fillRect(0, 0, s, s);
    });
    const drop = sprite(24, (g, s) => { // 水の玉：ふちは少し暗く、なかはすける・左上に小さな光
      const gr = g.createRadialGradient(s * 0.5, s * 0.55, 0, s / 2, s / 2, s / 2);
      gr.addColorStop(0, `rgba(${light},0.08)`); gr.addColorStop(0.7, `rgba(${light},0.18)`);
      gr.addColorStop(0.86, `rgba(${dark},0.5)`); gr.addColorStop(1, `rgba(${dark},0)`);
      g.fillStyle = gr; g.beginPath(); g.arc(s / 2, s / 2, s / 2, 0, Math.PI * 2); g.fill();
      g.fillStyle = `rgba(${light},0.75)`; g.beginPath(); g.arc(s * 0.38, s * 0.36, s * 0.09, 0, Math.PI * 2); g.fill();
    });
    return { rain, flake, drop };
  }
  fall(p, anywhere) {
    const [, , w, h] = this.rect;
    p.x = Math.random() * (w + 80);
    p.y = anywhere ? Math.random() * h : -40 - Math.random() * 60;
    p.len = 14 + Math.random() * 18;
    p.v = 650 + Math.random() * 350;
    p.k = (Math.random() * 3) | 0;
    return p;
  }
  flake(p, anywhere) {
    const [, , w, h] = this.rect;
    p.x = Math.random() * (w + 60);
    p.y = anywhere ? Math.random() * h : -8;
    p.r = 1.3 + Math.random() * 2.2;
    p.v = 24 + Math.random() * 30 + p.r * 6;
    p.sw = 6 + Math.random() * 12;
    p.seed = Math.random() * 10;
    return p;
  }
  bead(p) {
    const [, , w, h] = this.rect;
    p.x = Math.random() * w;
    p.y = Math.random() * h;
    p.r = 2.4 + Math.random() * 3.2;
    p.slide = 0;
    return p;
  }
  step(dt) {
    const W = OT.world, rain = W ? W.v.rain : 0, snow = W ? W.v.snow : 0;
    this.wet = OT.clamp(this.wet + (rain > this.wet ? (rain - this.wet) * dt / 90 : -dt / 900), 0, 1);
    if (W && W.test.weather) this.wet = rain; // ためしの天気は、すぐぬれた窓に
    if (rain < 0.01 && snow < 0.01 && this.wet < 0.02) {
      if (this.canvas.style.display !== "none") { this.clear(); this.canvas.style.display = "none"; }
      this.rain.length = this.snow.length = 0;
      return;
    }
    this.canvas.style.display = "";
    this.tone();
    this.t += dt;
    const k = OT.settings.calm ? this.cfg.calm || 0.5 : 1, [, , w, h] = this.rect, g = this.ctx, wv = OT.wind ? OT.wind.v : 0.25;
    const fit = (list, n, make) => { while (list.length < n) list.push(make({}, true)); if (list.length > n) list.length = n; };
    fit(this.rain, Math.round(this.cfg.rain * rain * k), (p, a) => this.fall(p, a));
    fit(this.snow, Math.round(this.cfg.snow * snow * k), (p, a) => this.flake(p, a));
    fit(this.drops, Math.round(this.cfg.drops * this.wet), (p) => this.bead(p));
    this.clear();
    // 雨：3つの濃さ
    if (this.rain.length) {
      const slant = -(0.1 + 0.22 * wv);
      g.lineWidth = 1.25;
      g.lineCap = "round";
      [0.2, 0.3, 0.42].forEach((a, j) => {
        g.strokeStyle = `rgba(${this.img.rain},${(a * Math.min(1, rain * 1.4)).toFixed(3)})`;
        g.beginPath();
        for (const p of this.rain) {
          if (p.k !== j) continue;
          p.y += p.v * dt;
          p.x += p.v * slant * dt;
          if (p.y > h + 10) this.fall(p, false);
          g.moveTo(p.x, p.y);
          g.lineTo(p.x - p.len * slant, p.y - p.len);
        }
        g.stroke();
      });
    }
    // 雪
    for (const p of this.snow) {
      p.y += p.v * dt;
      p.x += (Math.sin(this.t * 0.9 + p.seed) * p.sw * 0.6 - (6 + 40 * wv)) * dt;
      if (p.y > h + 8 || p.x < -10) this.flake(p, false);
      g.globalAlpha = Math.min(1, snow * 1.3);
      g.drawImage(this.img.flake, p.x - p.r * 2, p.y - p.r * 2, p.r * 4, p.r * 4);
    }
    // 水滴：ときどき1つ流れる
    g.globalAlpha = Math.min(1, this.wet * 1.2);
    for (const p of this.drops) {
      if (!p.slide && rain > 0.3 && Math.random() < dt * 0.03) p.slide = 18 + Math.random() * 30;
      if (p.slide) { p.y += p.slide * dt; if (p.y > h + 6) this.bead(p); }
      g.drawImage(this.img.drop, p.x - p.r, p.y - p.r * 1.1, p.r * 2, p.r * 2.2);
    }
    g.globalAlpha = 1;
  }
};
