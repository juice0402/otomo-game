// 粒：桜の花びら（窓の外・風で速さが変わる）と湯気（マグの上）。要る所だけの小さな canvas・24fps まで・数十粒まで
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
  // 色：昼の色に、データの night（夜の倍率）を夜の濃さだけかけ、そのあと舞台のその場所の時間の色（bake.js）をかける
  // 時間の色が変わったときだけ作りなおす
  tone() {
    const b = OT.bake, key = b ? b.key : "";
    if (this.img && key === this.level) return;
    this.level = key;
    const n = b && b.p ? b.p.night : 0;
    const m = (this.cfg.night || [1, 1, 1]).map((v) => 1 + (v - 1) * n);
    const color = (rgb, X, Y, glass) => { const c = rgb.map((v, j) => v * m[j]); return b ? b.tone(c, X, Y, glass) : c; };
    this.img = this.paint(color);
  }
  resize(stageScale) {
    const [, , w, h] = this.rect;
    // 細かさ：ぼやけた粒なので、画面の点の細かさまではいらない（毎こま作る絵が小さいほど軽い）。scene の fx の res（端末の点の何倍まで）
    this.k = stageScale * Math.min(window.devicePixelRatio || 1, this.cfg.res || 1);
    const W = Math.max(1, Math.round(w * this.k)), H = Math.max(1, Math.round(h * this.k));
    // 12/17 大きさが同じなら canvas を作りなおさない（裏からもどるたびに何度も合わせなおすので・幅を入れるだけでメモリを取りなおす）。毎こま clear() で k を入れなおす
    if (this.canvas.width === W && this.canvas.height === H) return;
    this.canvas.width = W;
    this.canvas.height = H;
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
  // kinds＝季節ごとの粒（scene の world.petals：春 petal＝桜の花びら・秋 leaf＝落ち葉。ない季節は出さない＝src/world.js）
  // 12/3 前は want と fade がなく、花びらが出ていなかった（湯気と同じ「3秒かけて出す・消す」に）
  constructor(slotEl, cfg, kinds) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.kinds = kinds || { spring: "petal" };
    this.kind = "petal";
    this.list = [];
    this.t = 0;
    this.want = 0;
    this.fade = 0;
  }
  // 窓の中を 6×5 マスに分け、マスごとにその場所の色の花びらを作る（ランプや部屋の色は場所で変わるため）。落ち葉は色を3つ
  paint(color) {
    const [x0, y0, w0, h0] = this.rect, COLS = 6, ROWS = 5, leaf = this.kind === "leaf";
    const COLORS = leaf ? [[[226, 132, 62], [196, 96, 44]], [[214, 84, 52], [170, 60, 40]], [[218, 172, 76], [176, 128, 52]]] : [null];
    this.grid = { COLS, ROWS, cw: w0 / COLS, ch: h0 / ROWS, V: COLORS.length };
    const out = [];
    for (let r = 0; r < ROWS; r++) for (let q = 0; q < COLS; q++) for (const pal of COLORS) {
      const X = x0 + (q + 0.5) * this.grid.cw, Y = y0 + (r + 0.5) * this.grid.ch;
      const c = (rgb, a) => `rgba(${color(rgb, X, Y, true).map((v) => v | 0)},${a})`;
      if (!pal) {
        out.push(sprite(28, 18, (g, w, h) => {
          const gr = g.createRadialGradient(w * 0.45, h * 0.5, 1, w / 2, h / 2, w / 2);
          gr.addColorStop(0, c([255, 236, 242], 1));
          gr.addColorStop(0.7, c([247, 196, 212], 0.95));
          gr.addColorStop(1, c([238, 170, 192], 0));
          g.fillStyle = gr;
          g.beginPath(); g.ellipse(w / 2, h / 2, w / 2, h / 2.3, 0, 0, Math.PI * 2); g.fill();
        }));
        continue;
      }
      out.push(sprite(30, 20, (g, w, h) => { // 落ち葉：とがった葉の形・まんなかに少し濃い筋
        const gr = g.createLinearGradient(0, 0, w, h);
        gr.addColorStop(0, c(pal[0], 0.95));
        gr.addColorStop(1, c(pal[1], 0.95));
        g.fillStyle = gr;
        g.beginPath();
        g.moveTo(1, h / 2);
        g.quadraticCurveTo(w * 0.45, -h * 0.15, w - 1, h / 2);
        g.quadraticCurveTo(w * 0.45, h * 1.15, 1, h / 2);
        g.fill();
        g.strokeStyle = c(pal[1], 0.6); g.lineWidth = 1;
        g.beginPath(); g.moveTo(3, h / 2); g.lineTo(w - 4, h / 2); g.stroke();
      }));
    }
    return out;
  }
  at(x, y, v = 0) {
    const G = this.grid;
    return this.img[(OT.clamp(Math.floor(y / G.ch), 0, G.ROWS - 1) * G.COLS + OT.clamp(Math.floor(x / G.cw), 0, G.COLS - 1)) * G.V + (v % G.V)];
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
    p.v = (Math.random() * 3) | 0; // 落ち葉の色
    if (this.kind === "leaf") { p.vy *= 0.7; p.size += 3; p.vr *= 1.8; p.sway *= 1.6; } // 落ち葉は大きめ・ゆっくり・くるくる
    return p;
  }
  // 季節の粒（src/world.js）：その季節の粒がなければ消す。雨・雪のあいだも消す
  season() {
    const W = OT.world, kind = W ? this.kinds[W.season] : "petal";
    this.want = kind && !(W && (W.v.rain > 0.5 || W.v.snow > 0.3)) ? 1 : 0;
    if (kind && kind !== this.kind && !this.fade) { this.kind = kind; this.img = null; this.level = -1; this.list.length = 0; } // 消えているあいだに入れかえる
  }
  step(dt) {
    this.season();
    this.fade = OT.clamp(this.fade + (this.want ? dt : -dt) / 3, 0, 1);
    if (!this.fade) { if (this.canvas.style.display !== "none") { this.clear(); this.canvas.style.display = "none"; } return; }
    this.canvas.style.display = "";
    this.tone();
    const want = Math.round((OT.settings.calm ? this.cfg.calm : this.cfg.count) * (this.kind === "leaf" ? 0.7 : 1));
    while (this.list.length < want) this.list.push(this.spawn({}, true));
    if (this.list.length > want) this.list.length = want;
    this.t += dt;
    const [, , w, h] = this.rect;
    this.clear();
    const g = this.ctx;
    g.globalAlpha = this.fade;
    const wv = OT.wind ? OT.wind.v : 0.25; // 風（src/light.js）
    for (const p of this.list) {
      p.x += (p.vx * (0.55 + 1.8 * wv) + Math.sin(this.t * 1.3 + p.seed) * p.sway * (0.6 + 1.6 * wv)) * dt;
      p.y += p.vy * (0.85 + 0.6 * wv) * dt;
      p.rot += p.vr * dt;
      p.flip += p.vf * dt;
      if (p.y > h + 12 || p.x < -14) this.spawn(p, false);
      g.save();
      g.translate(p.x, p.y);
      g.rotate(p.rot);
      g.scale(1, 0.25 + 0.75 * Math.abs(Math.cos(p.flip)));
      g.drawImage(this.at(p.x, p.y, p.v), -p.size, -p.size * 0.65, p.size * 2, p.size * 1.3);
      g.restore();
    }
    g.globalAlpha = 1;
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
    this.want = 1; // いないあいだは湯気を消す（src/presence.js）。3秒かけて
    this.fade = 1;
  }
  paint(color) {
    const [r, g, b] = color([255, 255, 255], this.cfg.origin[0], this.cfg.origin[1] - 50, false).map((v) => v | 0);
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
    this.fade = OT.clamp(this.fade + (this.want ? dt : -dt) / 3, 0, 1);
    if (!this.fade) { if (this.canvas.style.display !== "none") { this.clear(); this.canvas.style.display = "none"; } return; }
    this.canvas.style.display = "";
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
      g.globalAlpha = Math.sin(Math.PI * a) * 0.085 * this.fade;
      g.drawImage(this.img, x - s, y - s, s * 2, s * 2);
    }
    g.globalAlpha = 1;
  }
};
