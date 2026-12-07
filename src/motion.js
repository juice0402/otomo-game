// 顔・髪・首の動き（12/2 しょーくん「パーツも動く前提で」：首がほんの少しかたむき、横の髪の毛先がおくれてついてくる）
// 人の層（いつもの服・ほかの服のうち見えている1枚。時間の色を焼いた 2D の canvas）を WebGL で少しだけたわませる。窓の外の木（src/trees.js）と同じやり方：
//   切りぬいて動かすと、かくれていた所（首・肩）にすき間ができるため。地図 FX_PERSON_FLEX（tools/art/make_person_flex.py）：R＝髪のゆれやすさ・G＝人の形・B＝首のかたむきについてくる所
//   動かすのは人の形の所だけ：まわりのふちどり（部屋の色を焼いた所）はそのまま・人がよけた所はすけて下の部屋の層が見える
// 顔の差分（瞬き・表情）は、頭といっしょに CSS で同じ角度だけ回す（差分の所は髪のゆれ 0 なので、ずれない）
// 「あれ、動いた？」くらい：首は 0.5 度くらいを 10〜20 秒でゆっくり・毛先は 1 点くらい。動きを減らす設定の端末・WebGL がない端末は 2D の止まった絵のまま
OT.Motion = class {
  constructor(st, cfg, wardrobe) {
    this.cfg = cfg;
    this.ok = false;
    this.t = Math.random() * 100;
    this.acc = 0;
    this.texKey = "";
    const holder = (this.holder = st.holders[cfg.on]);
    if (!holder) return;
    const [hx, hy, hw, hh] = holder.anchor;
    this.size = [hw, hh];
    const ch = (this.ch = Math.min(hh, Math.round(cfg.cut - hy))); // たわませるのは首から上だけ（cut より下は動かない＝2D の絵のまま。軽さ）
    this.wardrobe = wardrobe;
    const base = holder.el.firstElementChild;
    this.bodies = { base: { el: base, item: st.bake.items.find((it) => it.el === base), box: null } };
    if (wardrobe) for (const [k, box] of Object.entries(wardrobe.items)) this.bodies[k] = { el: box, item: st.bake.items.find((it) => it.el === box.firstElementChild), box };
    const bodyEls = new Set(Object.values(this.bodies).map((b) => b.el));
    const parts = [...holder.el.children].filter((e) => !bodyEls.has(e));
    const last = Object.values(this.bodies).map((b) => b.el).reduce((a, e) => (a.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING ? e : a));
    // WebGL の canvas（服の上・顔の差分の下）と、顔の差分を入れる「頭」の入れ物
    const c = (this.canvas = document.createElement("canvas"));
    c.className = "layer";
    Object.assign(c.style, { left: "0px", top: "0px", width: hw + "px", height: ch + "px", display: "none" });
    c.width = hw; c.height = ch;
    last.after(c);
    const head = (this.head = document.createElement("div"));
    head.className = "layer";
    Object.assign(head.style, { left: "0px", top: "0px", width: hw + "px", height: hh + "px", transformOrigin: `${cfg.pivot[0] - hx}px ${cfg.pivot[1] - hy}px` });
    c.after(head);
    for (const p of parts) head.appendChild(p);
    this.pivot = [cfg.pivot[0] - hx, cfg.pivot[1] - hy];
    this.still = window.matchMedia ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
    let gl = null;
    try { gl = c.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false }); } catch (e) { gl = null; }
    if (!gl) return;
    const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, "attribute vec2 a;varying vec2 v;void main(){v=vec2(a.x*.5+.5,.5-a.y*.5);gl_Position=vec4(a,0.,1.);}"));
    gl.attachShader(p, sh(gl.FRAGMENT_SHADER, [
      "precision mediump float;varying vec2 v;uniform sampler2D img,flex;uniform vec2 size,csize,pivot;uniform float ang,lag,t,sway,dy,dl,tall;uniform vec4 box;",
      "vec2 rot(vec2 q,float a){float c=cos(a),s=sin(a);return vec2(c*q.x-s*q.y,s*q.x+c*q.y);}",
      "vec4 at(vec2 q){vec2 s=(q-box.xy)/box.zw;if(s.x<0.||s.y<0.||s.x>1.||s.y>1.)return vec4(0.);return texture2D(img,s);}",
      "void main(){vec2 p=v*csize;vec2 u=p/size;vec4 f=texture2D(flex,u);",
      "float tt=clamp((pivot.y-p.y)/tall,0.,1.);float kk=sin(3.14159*pow(tt,.756));", // しぐさの上下は顔のまん中（目のあたり）がいちばん動き、首の根もとと頭のてっぺんは動かない（12/7 しょーくん「首が伸び縮みしてるだけで気持ち悪い」）
      "vec2 q=rot(p-vec2(0.,(dy*f.b+dl*f.r)*kk)-pivot,-ang*f.b);", // 頭：顔を上下にずらして（しぐさ＝src/pose.js・毛先は少しおくれる）、首を中心に逆に回した所の色をとる
      "q=rot(q,-lag*f.r)+pivot;", // 毛先：首のかたむきにおくれてついてくる
      "q.x-=f.r*sway*sin(t+p.x*.045+p.y*.013);", // 毛先：ごく小さなゆれ（毛の束ごとに少しずれる）
      "float pq=texture2D(flex,q/size).g;", // 動いた先の人の形
      "float m=clamp(length(q-p)*1.5,0.,1.);float gm=f.g;", // 動いた大きさ（止まっているときは元の絵のまま）
      "if(m>0.){vec2 d=2./size;gm=max(gm,max(max(texture2D(flex,u+vec2(d.x,0.)).g,texture2D(flex,u-vec2(d.x,0.)).g),max(texture2D(flex,u+vec2(0.,d.y)).g,texture2D(flex,u-vec2(0.,d.y)).g)));}",
      "gl_FragColor=at(q)*pq+at(p)*(1.-pq)*mix(1.,1.-gm,m);}", // 人は動かす・まわりのふちどりはそのまま・人がよけた所（元のふちもふくむ）はすけて下の部屋が見える
    ].join("")));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) return;
    gl.useProgram(p);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(p, "a");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const tex = (unit) => {
      const t = gl.createTexture();
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      return t;
    };
    this.imgTex = tex(0);
    this.flexTex = tex(1);
    gl.uniform1i(gl.getUniformLocation(p, "img"), 0);
    gl.uniform1i(gl.getUniformLocation(p, "flex"), 1);
    this.u = {};
    for (const k of ["size", "csize", "pivot", "ang", "lag", "t", "sway", "box", "dy", "dl", "tall"]) this.u[k] = gl.getUniformLocation(p, k);
    gl.uniform2f(this.u.size, hw, hh);
    gl.uniform2f(this.u.csize, hw, ch);
    gl.uniform2f(this.u.pivot, this.pivot[0], this.pivot[1]);
    // しぐさの上下の重み（12/7）：首の根もと（pivot）から頭のてっぺん（人の層の上から headTop 点）までを 0〜1 にして、0.4 の所（目のあたり）がいちばん動く山の形
    // 実物のうなずきは、顔の前の面が下がり、頭のてっぺんはほとんど動かず、あごは首にかくれる。前は頭ごと上下にずらしていたので、首が伸び縮みして見えた
    this.tall = Math.max(120, this.pivot[1] - (cfg.headTop != null ? cfg.headTop : 16));
    gl.uniform1f(this.u.tall, this.tall);
    gl.viewport(0, 0, hw, ch);
    gl.clearColor(0, 0, 0, 0);
    this.gl = gl;
    this.flex = new Image();
    this.flex.onload = () => {
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.flexTex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE); // 地図は数字なので、色の変換をしない
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.flex);
      this.flexReady = true;
    };
    OT.afterPaint(() => (this.flex.src = cfg.flex)); // 舞台が出てから読む
    this.ok = true;
  }
  // 首の角度（ラジアン）：2つのゆっくりした波をまぜる（同じ動きのくり返しに見えない）
  angle(t) {
    const c = this.cfg, k = (c.tilt * Math.PI) / 180;
    return k * (0.62 * Math.sin((2 * Math.PI * t) / c.period[0]) + 0.38 * Math.sin((2 * Math.PI * t) / c.period[1] + 1.3));
  }
  current() { // いま見えている服の canvas と、その四角（人の層の入れ物の中の点）
    const k = this.wardrobe && this.bodies[this.wardrobe.now] ? this.wardrobe.now : "base";
    const b = this.bodies[k];
    const [hx, hy] = this.holder.anchor;
    const left = b.box ? parseFloat(b.box.style.left) || 0 : 0, top = b.box ? parseFloat(b.box.style.top) || 0 : 0;
    const w = b.box ? parseFloat(b.box.style.width) : this.size[0], h = b.box ? parseFloat(b.box.style.height) : this.size[1];
    return { k, b, rect: [left, top, w, h] };
  }
  show(on) { // 動くときは、2D の絵の首から上をかくして WebGL の絵を出す
    this.canvas.style.display = on ? "" : "none";
    for (const b of Object.values(this.bodies)) {
      const top = b.box ? parseFloat(b.box.style.top) || 0 : 0;
      // 2D の絵は WebGL の絵のいちばん下より 2 点上から出す（12/7 iPad：拡大すると、つなぎ目に横に細い線が見えた＝両方のふちが半分すけていた）
      b.el.style.clipPath = on ? `inset(${Math.max(0, this.ch - top - 2)}px 0 0 0)` : "";
    }
    if (!on) this.head.style.transform = "";
    if (OT.pose) OT.pose.live = on;
    this.last = null;
  }
  step(dt) {
    if (!this.ok) return;
    const gl = this.gl, P = OT.pose;
    if (P) P.step(dt, this.cfg.lag[0]);
    const cur = this.current();
    if (this.still.matches || !this.flexReady || !cur.b.item || !cur.b.item.baked || OT.motionOff) { if (this.canvas.style.display !== "none") this.show(false); return; }
    this.t += dt * (OT.settings.calm ? 0.75 : 1);
    this.acc += dt;
    const key = cur.k + "|" + cur.b.item.baked;
    let now = false;
    if (key !== this.texKey) { // 時間の色を焼きなおしたとき・服を着がえたとき、絵を送りなおす
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.imgTex);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); // すけたふちが黒くならないように
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.BROWSER_DEFAULT_WEBGL);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, cur.b.item.el);
      gl.uniform4f(this.u.box, ...cur.rect);
      this.texKey = key;
      now = true;
    }
    const fast = P && P.live && P.busy; // しぐさの最中は画面のこまと同じ速さで描く（ふだんは 1秒8こま）
    if (!now && this.acc < 1 / ((fast ? this.cfg.poseFps || 24 : this.cfg.fps || 8) * (OT.settings.calm ? 0.5 : 1)) - 1e-3) return; // 置き時計モードは半分
    this.acc = 0;
    const c = this.cfg, g = P && P.live ? P.head() : { dy: 0, ang: 0 };
    const a = this.angle(this.t) + (g.ang * Math.PI) / 180;
    const lag = (this.angle(this.t - c.lag[0]) - this.angle(this.t)) * c.lag[1]; // 毛先は首より少しおくれる
    const dl = P && P.live ? (P.dyS - g.dy) * c.lag[1] * 0.5 : 0; // 頭の上下も毛先は少しおくれる
    // ほとんど変わらないときは描かない（頭のてっぺんで 0.08 点より小さい・軽さ）
    const r = c.reach || 300, sw = c.sway[0] * Math.sin((2 * Math.PI * this.t) / c.sway[1]);
    if (!now && this.last && Math.abs(a - this.last[0]) * r < 0.08 && Math.abs(lag - this.last[1]) * r < 0.08 && Math.abs(sw - this.last[2]) < 0.08 && Math.abs(g.dy - this.last[3]) < 0.08 && Math.abs(dl - this.last[4]) < 0.08) return;
    this.last = [a, lag, sw, g.dy, dl];
    gl.uniform1f(this.u.ang, a);
    gl.uniform1f(this.u.lag, lag);
    gl.uniform1f(this.u.dy, g.dy);
    gl.uniform1f(this.u.dl, dl);
    gl.uniform1f(this.u.t, (2 * Math.PI * this.t) / c.sway[1]);
    gl.uniform1f(this.u.sway, c.sway[0]);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    // 顔の差分（目と口）も同じだけ：目のあたり（0.4）と口のあたり（0.2）の動きを直線でつないだ形（ずらす＋縦に少し縮める）
    const H = this.tall, kM = Math.sin(Math.PI * Math.pow(0.2, 0.756)), beta = (g.dy * (kM - 1)) / (0.2 * H), alpha = g.dy + beta * 0.4 * H;
    this.head.style.transform = `rotate(${((a * 180) / Math.PI).toFixed(4)}deg) translate(0px,${alpha.toFixed(3)}px) scale(1,${(1 + beta).toFixed(5)})`;
    if (this.canvas.style.display === "none") this.show(true);
  }
};
