// 粒：桜の花びら（窓の外）と湯気（マグの上）。要る所だけの小さな canvas・24fps まで・数十粒まで
OT.FxCanvas = class {
  constructor(slotEl, rect) {
    this.rect = rect;
    this.canvas = OT.el("canvas", "fx", slotEl);
    const [x, y, w, h] = rect;
    Object.assign(this.canvas.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
    this.ctx = this.canvas.getContext("2d");
    this.k = 1;
    this.level = -1;
  }
  // 夜の色：昼の色に、データの night（夜の倍率）を夜の濃さ（OT.night）だけかける。変わったときだけ作りなおす
  tone() {
    const n = OT.night || 0;
    if (this.img && Math.abs(n - this.level) < 0.01) return;
    this.level = n;
    const m = (this.cfg.night || [1, 1, 1]).map((v) => 1 + (v - 1) * n);
    this.img = this.paint(m);
  }
  resize(stageScale) {
    const [, , w, h] = this.rect;
    this.k = stageScale * Math.min(window.devicePixelRatio || 1, 1.5);
    this.canvas.width = Math.max(1, Math.round(w * this.k));
    this.canvas.height = Math.max(1, Math.round(h * this.k));
  }
  clear() {
    this.ctx.setTransform(1, 0, 0, 1, 0, 0);
    this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.ctx.setTransform(this.k, 0, 0, this.k, 0, 0);
  }
};

const sprite = (w, h, paint) => {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  paint(c.getContext("2d"), w, h);
  return c;
};

OT.Petals = class extends OT.FxCanvas {
  constructor(slotEl, cfg) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.list = [];
    this.t = 0;
  }
  paint(m) {
    const c = (r, g, b, a) => `rgba(${(r * m[0]) | 0},${(g * m[1]) | 0},${(b * m[2]) | 0},${a})`;
    return sprite(28, 18, (g, w, h) => {
      const gr = g.createRadialGradient(w * 0.45, h * 0.5, 1, w / 2, h / 2, w / 2);
      gr.addColorStop(0, c(255, 236, 242, 1));
      gr.addColorStop(0.7, c(247, 196, 212, 0.95));
      gr.addColorStop(1, c(238, 170, 192, 0));
      g.fillStyle = gr;
      g.beginPath(); g.ellipse(w / 2, h / 2, w / 2, h / 2.3, 0, 0, Math.PI * 2); g.fill();
    });
  }
  spawn(p, anywhere) {
    const [, , w, h] = this.rect;
    p.x = anywhere ? Math.random() * w : w * (0.25 + Math.random() * 0.85);
    p.y = anywhere ? Math.random() * h : -12;
    p.vx = -(10 + Math.random() * 22);
    p.vy = 22 + Math.random() * 22;
    p.size = 5 + Math.random() * 4.5;
    p.rot = Math.random() * Math.PI * 2;
    p.vr = (Math.random() - 0.5) * 2.2;
    p.flip = Math.random() * Math.PI * 2;
    p.vf = 1.5 + Math.random() * 2.5;
    p.sway = 6 + Math.random() * 10;
    p.seed = Math.random() * 10;
    return p;
  }
  step(dt) {
    this.tone();
    const want = OT.settings.calm ? this.cfg.calm : this.cfg.count;
    while (this.list.length < want) this.list.push(this.spawn({}, true));
    if (this.list.length > want) this.list.length = want;
    this.t += dt;
    const [, , w, h] = this.rect;
    this.clear();
    const g = this.ctx;
    for (const p of this.list) {
      p.x += (p.vx + Math.sin(this.t * 1.3 + p.seed) * p.sway) * dt;
      p.y += p.vy * dt;
      p.rot += p.vr * dt;
      p.flip += p.vf * dt;
      if (p.y > h + 12 || p.x < -14) this.spawn(p, false);
      g.save();
      g.translate(p.x, p.y);
      g.rotate(p.rot);
      g.scale(1, 0.25 + 0.75 * Math.abs(Math.cos(p.flip)));
      g.drawImage(this.img, -p.size, -p.size * 0.65, p.size * 2, p.size * 1.3);
      g.restore();
    }
  }
};

OT.Steam = class extends OT.FxCanvas {
  constructor(slotEl, cfg) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.ox = cfg.origin[0] - cfg.rect[0];
    this.oy = cfg.origin[1] - cfg.rect[1];
    this.list = [];
    this.t = 0;
  }
  paint(m) {
    const [r, g, b] = m.map((v) => (255 * v) | 0);
    return sprite(64, 64, (ctx, w) => {
      const gr = ctx.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
      gr.addColorStop(0, `rgba(${r},${g},${b},1)`);
      gr.addColorStop(1, `rgba(${r},${g},${b},0)`);
      ctx.fillStyle = gr;
      ctx.fillRect(0, 0, w, w);
    });
  }
  spawn(p) {
    p.x = this.ox + (Math.random() - 0.5) * 34;
    p.y = this.oy;
    p.vy = -(12 + Math.random() * 9);
    p.life = 3 + Math.random() * 1.8;
    p.age = 0;
    p.seed = Math.random() * 10;
    return p;
  }
  step(dt) {
    this.tone();
    const want = OT.settings.calm ? this.cfg.calm : this.cfg.count;
    while (this.list.length < want) { const p = this.spawn({}); p.age = Math.random() * p.life; this.list.push(p); }
    if (this.list.length > want) this.list.length = want;
    this.t += dt;
    this.clear();
    const g = this.ctx;
    for (const p of this.list) {
      p.age += dt;
      if (p.age > p.life) this.spawn(p);
      const a = p.age / p.life;
      const y = p.y + p.vy * p.age;
      const x = p.x + Math.sin(this.t * 0.7 + p.seed + a * 3) * (4 + a * 10);
      const s = 10 + a * 30;
      g.globalAlpha = Math.sin(Math.PI * a) * 0.085;
      g.drawImage(this.img, x - s, y - s, s * 2, s * 2);
    }
    g.globalAlpha = 1;
  }
};
