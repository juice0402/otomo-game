// しぐさ（12/7 しょーくん「動きのつづき」）：こっちを見るとき少し顔を上げる・話すとき小さくうなずく・照れたとき少しうつむく・笑うとき肩が少しはずむ
// src/face.js が表情に合わせて呼ぶ → src/motion.js が頭を上下にずらして少しかたむけ（髪と首と同じ WebGL・顔の差分も同じだけ）、
// src/stage.js の呼吸が笑いのはずみを足す。どれも「あれ、動いた？」くらい（頭は 2〜3 点＝絵の 1536×1024 の点・肩は呼吸の半分くらい）
// 頭の動き（motion）が出ていないとき（動きを減らす設定の端末・WebGL がない・点検 ?check）は live が false で、何も動かさない
// 数は scene の motion.pose で変えられる（なければ下のはじめの値）
OT.Pose = class {
  constructor(cfg) {
    this.c = Object.assign({
      lift: -2.5, // こっちを見る：頭を上へ（点・下が＋）
      shy: 2.5, shyTilt: 0.6, // 照れる：少し下へ・少しかたむける（度）
      nod: 3, nodSec: 0.6, // うなずく：下へ 3 点・0.6 秒で戻る
      laugh: 0.0032, laughSec: 0.3, laughN: 3, // 笑う：呼吸の伸び縮みに 0.3 秒ずつ3回のはずみ（だんだん小さく）
      up: 0.3, down: 0.55, // めざす所へ近づく速さ（秒）：向くときは少し速く・戻るときはゆっくり
    }, cfg || {});
    this.dy = 0; this.ang = 0; this.to = [0, 0]; this.tau = this.c.down;
    this.dyS = 0; // 毛先がおくれてついてくる頭の上下
    this.t = 0;
    this.shots = []; // うなずき・笑いのはずみ [種類, はじまりの時刻]
    this.live = false; // 頭の動きが画面に出ているか（src/motion.js の show）
  }
  look() { this.go([this.c.lift, 0], this.c.up); }
  shy() { this.go([this.c.shy, this.c.shyTilt], this.c.up * 1.6); }
  rest() { this.go([0, 0], this.c.down); }
  nod() { if (this.live) this.shots.push(["nod", this.t]); }
  laugh() { if (this.live) this.shots.push(["laugh", this.t]); }
  go(to, tau) { this.to = to; this.tau = tau; }
  // 1こまごと（src/motion.js の step から。lag＝毛先のおくれ〔秒〕）
  step(dt, lag) {
    this.t += dt;
    if (!this.live) { this.dy = this.dyS = this.ang = 0; this.shots = []; return; } // 出ていないあいだは止まった絵のまま（出たらめざす所へ近づく）
    const k = 1 - Math.exp(-dt / this.tau);
    this.dy += (this.to[0] - this.dy) * k;
    this.ang += (this.to[1] - this.ang) * k;
    const c = this.c;
    this.shots = this.shots.filter(([kind, t0]) => this.t - t0 < (kind === "nod" ? c.nodSec : c.laughSec * c.laughN));
    const h = this.head();
    this.dyS += (h.dy - this.dyS) * (1 - Math.exp(-dt / (lag || 0.7)));
  }
  // 頭：上下（点）とかたむき（度）
  head() {
    let dy = this.dy;
    for (const [kind, t0] of this.shots) if (kind === "nod") dy += (this.c.nod * (1 - Math.cos((2 * Math.PI * (this.t - t0)) / this.c.nodSec))) / 2;
    return { dy, ang: this.ang };
  }
  // 体：呼吸の伸び縮みに足す分（笑い）
  body() {
    if (!this.live) return 0;
    const c = this.c;
    let v = 0;
    for (const [kind, t0] of this.shots) {
      if (kind !== "laugh") continue;
      const s = (this.t - t0) / c.laughSec;
      v += (c.laugh * (1 - s / c.laughN) * (1 - Math.cos(2 * Math.PI * s))) / 2;
    }
    return v;
  }
  // 動いている最中か（頭を速いこまで描く）
  get busy() { return this.shots.length > 0 || Math.abs(this.to[0] - this.dy) > 0.05 || Math.abs(this.to[1] - this.ang) > 0.01; }
};
