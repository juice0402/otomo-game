// 風・陽だまりのゆれ・空気の粒（12/2 しょーくん「木漏れ日が風と連動してゆれたら最高」「ほんの少しのオーブみたいな空気」）
// 風は1つ（OT.wind）：花びら・陽だまり・空気の粒が同じ風で動く。ふだんはそよ風、ときどき（20〜40秒に1回）ふわっと強め
// 陽だまり：絵に描いてある陽だまりの形（机・うしろの壁・本棚・ブランケット＝scene の fx.suns・tools/art/make_sun_mask.py）の中だけで、光と葉の影をゆらす。昼だけ
// 壁・本棚・ブランケットは人より奥（roomsun）、机は机の手前の上（sun）。同じ風で、場所ごとに少しずれてゆれる
// 空気の粒：窓のまわりと机の上にほんの少し。しおりの顔の前は通らない。夜はさらに少なく
// 窓の外の光の玉（12/2 しょーくん「外だけもう少し強めのオーブ」）：同じしくみで、花びらと同じ窓の外の層（ガラスの向こうだけ）に、部屋より多く大きく明るく（scene の fx.outMotes）
// どちらも設定の「画面」→「風のゆれ（光・木・空気の粒）」で消せる（OT.settings.light・窓の外の木 src/trees.js も）
const rnd = (a, b) => a + Math.random() * (b - a);
const SLOW = 1 / 8; // 陽だまりと空気の粒はゆっくり動くので、1秒8こまで描けば十分（12/2 机・壁・本棚・ブランケットに広げたので 12 → 8）
const due = (o, dt) => { o.acc = (o.acc || 0) + dt; if (o.acc < SLOW - 1e-3) return 0; const d = o.acc; o.acc = 0; return d; };
OT.lightOn = () => OT.settings.light !== false;
// 外の光の強さ（夜の絵の濃さの反対）。くもり・雨の日は日ざしがないので、陽だまりのゆれと光の玉はほとんど消える（src/world.js）
// 日の光の強さ 0〜1（陽だまり・光の粒）。12/5 総デバッグ：夜の濃さだけだと、日がしずんだあと・のぼる前のたそがれにも陽だまりが残っていた
// → 窓の光（時間の表の rim。くもりで弱めたぶんは戻す）が 0.5 より弱い時刻は、それに合わせて弱く
OT.sunLevel = () => {
  const b = OT.bake;
  if (!b || !b.p) return 1;
  const p = b.p, k = p.cloud || 0;
  const rim = p.rim ? p.rim[3] / Math.max(0.15, 1 - 0.85 * k) : 1 - p.night;
  return Math.min(1 - p.night, Math.min(1, rim / 0.5)) * (1 - 0.92 * k);
};

OT.Wind = class {
  constructor() {
    this.t = 0;
    this.v = 0.25;      // 0〜1 くらい（そよ風 0.25 前後）
    this.phase = 0;     // ゆれの進み（風が強いほど速く進む）
    this.next = rnd(8, 18);
    this.gust = null;
  }
  step(dt) {
    this.t += dt;
    const wet = OT.world ? OT.world.v.rain : 0; // 雨の日は少し風がある
    const base = 0.25 + 0.06 * Math.sin(this.t * 0.11) + 0.04 * Math.sin(this.t * 0.037 + 1.3) + 0.12 * wet;
    this.next -= dt;
    if (this.next <= 0 && !this.gust) { this.gust = { age: 0, len: rnd(4, 8), amp: rnd(0.4, 0.7) }; this.next = rnd(20, 40); }
    let g = 0;
    if (this.gust) {
      const p = this.gust.age / this.gust.len;
      g = this.gust.amp * Math.sin(Math.PI * Math.min(p, 1)) ** 2;
      this.gust.age += dt;
      if (p >= 1) this.gust = null;
    }
    this.v = base + g;
    this.phase += dt * (0.5 + 1.4 * this.v);
  }
};
OT.wind = new OT.Wind();

const blobs = (w, h, n, rgb, alpha, rmin, rmax, seed) => {
  let s = seed;
  const R = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
  const g = c.getContext("2d");
  for (let i = 0; i < n; i++) {
    const x = R() * w, y = R() * h, r = rmin + R() * (rmax - rmin);
    const gr = g.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, `rgba(${rgb},${alpha})`);
    gr.addColorStop(1, `rgba(${rgb},0)`);
    g.fillStyle = gr;
    g.beginPath(); g.ellipse(x, y, r * 1.25, r * 0.8, R() * Math.PI, 0, Math.PI * 2); g.fill();
  }
  return c;
};

OT.Sun = class extends OT.FxCanvas {
  constructor(slotEl, cfg) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.mask = new Image();
    OT.afterPaint(() => (this.mask.src = cfg.mask)); // 舞台が出てから読む
    this.off = (cfg.rect[0] + cfg.rect[1]) / 500; // 場所ごとに少しずらす（風が部屋をわたる）
  }
  // 光と葉の影の模様を2枚（遠い枝・近い枝）。色は時間の色（bake）で作りなおす。机の幅より少し広く作り、ゆらしても端が出ないように
  paint(color) {
    const [x, y, w, h] = this.rect, M = 40, q = 0.5;
    const X = x + w * 0.6, Y = y + h * 0.4;
    const lt = color(this.cfg.light, X, Y, false).map((v) => v | 0).join(",");
    const sh = color(this.cfg.shade, X, Y, false).map((v) => v | 0).join(",");
    const W = (w + M * 2) * q, H = (h + M * 2) * q;
    const layer = (seed, n, r0, r1) => {
      const c = document.createElement("canvas");
      c.width = Math.round(W); c.height = Math.round(H);
      const g = c.getContext("2d");
      g.drawImage(blobs(W, H, n, sh, this.cfg.dark, r0 * q, r1 * q, seed), 0, 0);
      g.drawImage(blobs(W, H, n, lt, this.cfg.bright, r0 * q * 0.8, r1 * q * 0.8, seed + 7), 0, 0);
      return c;
    };
    return { far: layer(11, 60, 10, 26), near: layer(29, 34, 16, 38), M, q, lt: `rgb(${lt})` };
  }
  step(dt) {
    const s = OT.sunLevel();
    const on = OT.lightOn() && s > 0.02 && this.mask.complete && this.mask.naturalWidth;
    if (!on) { if (this.canvas.style.display !== "none") { this.clear(); this.canvas.style.display = "none"; } return; }
    this.canvas.style.display = "";
    if (!due(this, dt)) return;
    this.tone();
    const wd = OT.wind, ph = wd.phase, v = wd.v, P = this.img, [, , w, h] = this.rect;
    const amp = 8 + 26 * v;
    const g = this.ctx;
    this.clear();
    g.globalAlpha = s * (0.4 + 0.6 * Math.min(1, v * 1.4)) * (OT.settings.calm ? 0.7 : 1);
    const draw = (c, k, f, p0) => {
      const dx = amp * k * (Math.sin(ph * f + p0) + 0.35 * Math.sin(ph * f * 2.7 + p0 * 2));
      const dy = amp * k * 0.3 * Math.sin(ph * f * 1.6 + p0 + 1);
      g.drawImage(c, -P.M + dx, -P.M + dy, w + P.M * 2, h + P.M * 2);
    };
    draw(P.far, 0.7, 1, this.off);
    draw(P.near, 1.2, 1.35, 2.1 + this.off);
    // 風が強いときは、陽だまり全体も少し明るく（葉がゆれて日がさしこむ）
    g.globalAlpha = s * Math.max(0, v - 0.3) * 0.35;
    g.fillStyle = P.lt;
    g.fillRect(0, 0, w, h);
    g.globalAlpha = 1;
    g.globalCompositeOperation = "destination-in"; // 描いてある陽だまりの形の中だけ残す
    g.drawImage(this.mask, 0, 0, w, h);
    g.globalCompositeOperation = "source-over";
  }
};

OT.Motes = class extends OT.FxCanvas {
  constructor(slotEl, cfg) {
    super(slotEl, cfg.rect);
    this.cfg = cfg;
    this.list = [];
    this.t = 0;
    this.scale = 1;
    const tot = cfg.zones.reduce((a, z) => a + z[2] * z[3] * z[4], 0);
    this.zones = cfg.zones.map((z) => ({ z, p: (z[2] * z[3] * z[4]) / tot }));
  }
  resize(stageScale) { super.resize(stageScale); this.scale = stageScale; }
  paint(color) {
    const [X, Y] = this.cfg.at || [1150, 520]; // 色をとる所（窓の外は glass＝外の光の色）
    const [r, g, b] = color(this.cfg.rgb || [255, 246, 226], X, Y, !!this.cfg.glass).map((v) => v | 0);
    const stops = this.cfg.bokeh // 玉ボケ：中はうすく、ふちがほんのり光る（明るい空の上でも見える）
      ? [[0, 0.5], [0.6, 0.55], [0.82, 0.8], [0.92, 0.45], [1, 0]]
      : [[0, 1], [0.35, 0.55], [1, 0]];
    return sprite(48, 48, (ctx, w) => {
      const gr = ctx.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
      for (const [o, a] of stops) gr.addColorStop(o, `rgba(${r},${g},${b},${a})`);
      ctx.fillStyle = gr;
      ctx.fillRect(0, 0, w, w);
    });
  }
  // しおりの顔のまわり（だ円）の中は見えないように
  away(x, y) {
    if (!this.cfg.avoid) return 1;
    const [cx, cy, rx, ry] = this.cfg.avoid;
    const d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2;
    return OT.clamp((d - 0.7) / 0.6, 0, 1);
  }
  spawn(p, anyAge) {
    let u = Math.random(), Z = this.zones[0];
    for (const z of this.zones) { if (u < z.p) { Z = z; break; } u -= z.p; }
    const [zx, zy, zw, zh, zl] = Z.z, [rx, ry] = this.rect;
    for (let i = 0; i < 6; i++) { p.x = zx + Math.random() * zw - rx; p.y = zy + Math.random() * zh - ry; if (this.away(p.x + rx, p.y + ry) > 0.5) break; }
    const c = this.cfg, S = c.size || [2, 3.6, 10, 18], A = c.alpha || [0.6, 0.95, 0.16, 0.26]; // 小さい粒・大きい玉の大きさと濃さ
    p.big = Math.random() < (c.big || 0.15);
    p.r = p.big ? rnd(S[2], S[3]) : rnd(S[0], S[1]);
    p.a = (p.big ? rnd(A[2], A[3]) : rnd(A[0], A[1])) * zl;
    p.vx = rnd(-5, 5); p.vy = rnd(-4, 2);
    p.life = rnd(9, 20); p.age = anyAge ? Math.random() * p.life : 0;
    p.tw = rnd(0.8, 2.2); p.seed = Math.random() * 10;
    return p;
  }
  step(dt) {
    const s = OT.sunLevel();
    if (!OT.lightOn()) { if (this.canvas.style.display !== "none") { this.clear(); this.canvas.style.display = "none"; } return; }
    this.canvas.style.display = "";
    dt = due(this, dt);
    if (!dt) return;
    this.tone();
    const want = s < 0.3 ? this.cfg.dark : OT.settings.calm ? this.cfg.calm : this.cfg.count;
    while (this.list.length < want) this.list.push(this.spawn({}, true));
    if (this.list.length > want) this.list.length = want;
    this.t += dt;
    const v = OT.wind.v, g = this.ctx, [rx, ry] = this.rect, minR = 1 / Math.max(this.scale, 0.2);
    this.clear();
    for (const p of this.list) {
      p.age += dt;
      if (p.age > p.life) this.spawn(p, false);
      p.vx += (Math.random() - 0.5) * 6 * dt - v * 1.6 * dt; // ゆらゆら＋風で少し左へ（花びらと同じ向き）
      p.vy += (Math.random() - 0.5) * 6 * dt;
      p.vx *= 1 - 0.35 * dt; p.vy *= 1 - 0.35 * dt;
      p.x += p.vx * dt; p.y += p.vy * dt;
      const life = Math.sin(Math.PI * OT.clamp(p.age / p.life, 0, 1));
      const tw = 0.7 + 0.3 * Math.sin(this.t * p.tw + p.seed);
      const a = p.a * life * tw * (0.35 + 0.65 * s) * this.away(p.x + rx, p.y + ry);
      if (a < 0.004) continue;
      const r = Math.max(p.r, minR);
      g.globalAlpha = a;
      g.drawImage(this.img, p.x - r * 2, p.y - r * 2, r * 4, r * 4);
    }
    g.globalAlpha = 1;
  }
};
