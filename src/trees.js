// 窓の外の木のゆれ（12/2 しょーくん「外の背景の木とかも動かないかな」）
// 窓の外の絵（時間の色を焼いた 2D の canvas）を WebGL で、木の所だけほんの少したわませる。切りぬいて動かすと、うしろの元の木がにじむため
// ゆれ方の地図 FX_TREE_FLEX（tools/art/make_tree_flex.py）：R＝大きさ（幹のつけねから遠いほど大きい）・G＝場所ごとのずれ。家・電柱・塀・道は 0
// 風は OT.wind（花びら・陽だまりと同じ）。「あれ、揺れてる？」くらい（12/2 しょーくん）：そよ風で 1 点もないくらい・強い風で 2 点くらい・少し左へ。木の中はいっしょに、ゆっくり
// 2D の canvas は下にそのまま残し、上に重ねる（WebGL が使えない端末・設定で切ったとき・点検の compare は 2D の止まった絵）
OT.Trees = class {
  constructor(slotEl, cfg, bake) {
    this.cfg = cfg;
    this.ok = false;
    this.texKey = "";
    this.acc = 0;
    this.win = bake.items.find((it) => it.glass);
    if (!this.win) return;
    const c = (this.canvas = OT.el("canvas", "fx", slotEl));
    const s = this.win.el.style;
    Object.assign(c.style, { left: s.left, top: s.top, width: s.width, height: s.height, display: "none" });
    const res = cfg.res || 1; // 外の景色は遠いので、少し粗くてもよい（軽さ）
    c.width = Math.round(this.win.w * res);
    c.height = Math.round(this.win.h * res);
    this.flex = new Image();
    this.flex.onload = () => this.upFlex();
    OT.afterPaint(() => (this.flex.src = cfg.flex)); // 舞台が出てから読む
    // WebGL がなくなったら（iOS で裏から戻ったときなど）2D の絵だけ。もどったら作りなおす（12/9 総点検：ずっと止まったままだった）
    c.addEventListener("webglcontextlost", (e) => { e.preventDefault(); this.ok = false; c.style.display = "none"; });
    c.addEventListener("webglcontextrestored", () => this.setup());
    this.setup();
  }
  // WebGL の用意（はじめと、なくなって戻ったとき）
  setup() {
    const c = this.canvas;
    this.ok = false; this.texKey = ""; this.flexReady = false;
    let gl = null;
    try { gl = c.getContext("webgl", { alpha: false, antialias: false, depth: false, stencil: false }); } catch (e) { gl = null; }
    if (!gl || gl.isContextLost()) return false;
    gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE); // ゆれ方の地図は数字なので、色の変換をしない
    const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, "attribute vec2 a;varying vec2 v;void main(){v=vec2(a.x*.5+.5,.5-a.y*.5);gl_Position=vec4(a,0.,1.);}"));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, [
      "#ifdef GL_FRAGMENT_PRECISION_HIGH\nprecision highp float;\n#else\nprecision mediump float;\n#endif\nvarying vec2 v;uniform sampler2D img,flex;uniform float t,amp,lean;uniform vec2 px;",
      "void main(){vec4 f=texture2D(flex,v);float k=f.r,ph=f.g*6.2832;",
      "float dx=amp*k*(sin(t*.7+ph)+.15*sin(t*1.9+ph*1.3))+lean*k;float dy=amp*k*.25*sin(t*.9+ph+1.);",
      "gl_FragColor=texture2D(img,v+vec2(dx,dy)*px);}",
    ].join("")));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return false;
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const a = gl.getAttribLocation(p, "a");
    gl.enableVertexAttribArray(a);
    gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    const tex = (unit) => {
      const t = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, t);
      for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
      return t;
    };
    this.imgTex = tex(0);
    this.flexTex = tex(1);
    gl.uniform1i(gl.getUniformLocation(p, "img"), 0);
    gl.uniform1i(gl.getUniformLocation(p, "flex"), 1);
    this.u = Object.fromEntries(["t", "amp", "lean", "px"].map((n) => [n, gl.getUniformLocation(p, n)]));
    gl.uniform2f(this.u.px, 1 / this.win.w, 1 / this.win.h); // ゆれの大きさは舞台の点で
    gl.viewport(0, 0, c.width, c.height);
    this.gl = gl;
    this.upFlex();
    this.ok = true;
    return true;
  }
  upFlex() {
    const gl = this.gl;
    if (!gl || !this.flex.complete || !this.flex.naturalWidth) return;
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.flexTex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.flex); this.flexReady = true;
  }
  resize() { /* 大きさは 2D の窓の絵と同じ（舞台の点）。画面に合わせるのは CSS */ }
  step(dt) {
    if (!this.ok) return;
    const c = this.canvas, gl = this.gl;
    if (!OT.lightOn() || !this.flexReady || !this.win.baked) { if (c.style.display !== "none") c.style.display = "none"; return; }
    let now = false;
    if (this.win.baked !== this.texKey) { // 時間の色を焼きなおしたら、絵を送りなおす
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.imgTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.win.el);
      this.texKey = this.win.baked;
      now = true;
    }
    this.acc += dt;
    if (!now && this.acc < 1 / (this.cfg.fps || 8) - 1e-3) return; // ゆっくりなので 1秒8こま（scene の fps）
    this.acc = 0;
    const v = OT.wind.v, k = OT.settings.calm ? this.cfg.calm : 1;
    gl.uniform1f(this.u.t, OT.wind.phase % (20 * Math.PI)); // 20π で1まわり（.7・.9・1.9 倍の波がそろう）。大きい数をそのまま渡すと、何時間かで精度がなくなって木がこわれる（12/9 総点検）
    gl.uniform1f(this.u.amp, (this.cfg.amp[0] + this.cfg.amp[1] * v) * k);
    gl.uniform1f(this.u.lean, this.cfg.lean * Math.max(0, v - 0.25) * k);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (c.style.display === "none") c.style.display = "";
  }
};
