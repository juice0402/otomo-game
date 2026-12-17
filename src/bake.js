// 時間の色を絵に焼きこむ（CSS の mix-blend-mode は使わない）
// 12/1 iPad の Safari で multiply・screen・color の重ねが効かず、色の板がそのままのって朝と夕方が白っぽく見えた。
// App Store のアプリも同じしくみ（WebKit）なので、色は自分で計算して canvas に書く → どの端末でも同じ色
// 1枚ずつ：昼と夜の絵をまぜる（夜の濃さ）→ 窓だけ 外の色（multiply）と空の色（color）→ どの層も 部屋の色（multiply・ランプのまわりは暖かい）とランプ（screen）
// 部屋の色とランプは舞台の場所で決まるので、層ごとにかけても全部を重ねたあとにかけても同じになる
// 色が変わったときだけ作りなおす（昼のあいだ・夜のあいだは何もしない）。1こま 8ms までに分けて、全部できてから一度に出す
// 12/5 軽く（しょーくん「開くのが重くなってきた」）：読むのは「いま要る絵」だけ（fill）。着ていない服・表情は need で、夜の絵は夜の濃さが出てから。
// 窓の外の絵は小さく書き出して（tools/art/lib.py の lo）、ここで大きさを戻す
// 層ごとに持つ絵：day（昼）・rim（光のふち）・bk（ふちどりのうしろ）・cl（くもり）・sn（雪）・night（夜）・bkn（夜のふちどりのうしろ）・snn（夜の雪）
const KEYS = ["day", "rim", "bk", "cl", "sn", "night", "bkn", "snn"];
// 絵をほどくのは同時に2枚まで（12/17 App Store の審査で「起動のあと落ちた」：いっぺんにほどくとメモリが山になる）。1枚が 20 秒たっても終わらなければ、その枠をあける
const READ_MAX = 2, READ_WAIT = 20000;
// すぐ次へ（setTimeout(0) は 4ms ずつ待たされる）。裏にいるときはゆっくり
const soon = (() => {
  const ch = new MessageChannel(), q = [];
  ch.port1.onmessage = () => q.shift()();
  return (f) => (document.hidden ? setTimeout(f, 50) : (q.push(f), ch.port2.postMessage(0)));
})();
// 空らしさ 0〜1（昼の窓の絵の点の色から）：明るい青か、白い雲
const skyness = (r, g, b) => {
  const L = (r + g + b) / 3, hi = Math.max(r, g, b), lo = Math.min(r, g, b);
  const blue = OT.clamp((b - r + 5) / 35, 0, 1) * OT.clamp((L - 140) / 50, 0, 1);
  const cloud = OT.clamp((L - 215) / 25, 0, 1) * OT.clamp(1 - (hi - lo) / 40, 0, 1);
  return Math.max(blue, cloud);
};
// 日差しの強さ 0〜1（描いてある陽だまりの見え方。src/light.js の陽だまりのゆれも同じ）：窓の光のふち（時間の表の rim・くもりで弱めたぶんは戻す）が
// 0.3 で 0・0.6 で 1。表の 6時（日の出）と 18時（日の入り）で 0
// 12/5 総デバッグ 2周目：日の出の前・日の入りのあとも、昼の部屋の絵に描いてある陽だまりが夜の濃さのぶんだけ残っていた
// → 日差しが弱いあいだは、部屋と机の手前に陽だまりのない「くもりの絵」をまぜる（P.shade）
OT.sunOf = (p) => {
  const k = p.cloud || 0, r = p.rim ? p.rim[3] / Math.max(0.15, 1 - 0.85 * k) : 1 - p.night;
  return OT.clamp((r - 0.3) / 0.3, 0, 1);
};

OT.Bake = class {
  constructor(scene) {
    this.items = [];
    this.lamp = scene.lamp;
    this.glass = scene.glass || null;
    this.key = "";    // いま出している色の印（粒がこれを見て作りなおす）
    this.p = null;    // いま出している色
    this.want = null; // 次に出す色
    this.busy = false;
    this.waiters = [];
    this.reading = 0; // いまほどいている絵の数（READ_MAX まで）
    this.queue = [];  // 枠のあくのを待っている読み
  }

  // 層を1枚足す。o: { parent, src, night, anchor（舞台）, fill（入れ物いっぱい）, crop（窓はガラスの所だけ）, glass（外の色と空の色）, group（小物の動かし方）,
  //   lazy（need まで読まない）, kind（"face"＝表情・瞬き／"outfit"＝服）}
  add(o) {
    const [ax, ay, aw, ah] = o.anchor;
    const box = o.crop ? o.crop : o.anchor;
    const el = OT.el("canvas", "layer" + (o.fill ? " fill" : ""), o.parent);
    if (!o.fill) { el.style.left = box[0] + "px"; el.style.top = box[1] + "px"; el.style.width = box[2] + "px"; el.style.height = box[3] + "px"; }
    el.width = o.lazy ? 1 : box[2]; el.height = o.lazy ? 1 : box[3]; // need までは小さく（fill が大きさを戻す）
    // canvas の点 (x, y) → 舞台の点：X = X0 + S x
    let X0 = box[0], Y0 = box[1], S = 1;
    if (o.group) { const g = o.group; X0 = g.ox + g.tx + g.s * (box[0] - g.ox); Y0 = g.oy + g.ty + g.s * (box[1] - g.oy); S = g.s; }
    const it = { el, ctx: el.getContext("2d"), w: box[2], h: box[3], sx: box[0] - ax, sy: box[1] - ay, iw: aw, ih: ah,
      src: o.src, nightSrc: o.night || null, rimSrc: o.rim || null, glass: !!o.glass, person: !!o.person, X0, Y0, S, day: null, night: null, out: null, baked: "",
      src0: o.src, nightSrc0: o.night || null, vars: o.vars || null, nightVars: null, sig: 0, // vars＝季節・天気の絵（src/world.js）
      backSrc: o.back || null, backNSrc: o.backN || null, // 人のまわりのふちどりのうしろ（下の bgAt）
      lazy: !!o.lazy, kind: o.kind || "", pend: 0, urls: {}, waits: [] }; // pend＝読んでいる絵の数・waits＝need の待ち
    this.items.push(it);
    if (o.room) this.roomIt = it;
    if (o.glass) this.winIt = it;
    return it;
  }

  // 絵を読んで、点の色（Uint8ClampedArray・すけ具合はそのまま）にする。読んだら Image は捨てる
  // 同時に READ_MAX 枚まで。枠を待つあいだに要らなくなった絵（still が false）は読まずに null
  read(it, src, still) {
    return new Promise((go) => (this.reading < READ_MAX ? (this.reading++, go()) : this.queue.push(go)))
      .then(() => (still && !still() ? null : this.read1(it, src)))
      .catch(() => null)
      .then((d) => { const go = this.queue.shift(); if (go) go(); else this.reading--; return d; });
  }
  read1(it, src) {
    return new Promise((ok0) => {
      const tm = setTimeout(() => ok0(null), READ_WAIT); // ほどき終わらない絵で枠をふさがない（あとで読めても、もう null で返したあと）
      const ok = (d) => { clearTimeout(tm); ok0(d); };
      const img = new Image();
      img.decoding = "async";
      // 「絵#x,y」＝何枚かをまとめた絵の中の場所（服ごとの目の差分・12/10 tools/art/own_eyes.py）
      const hm = /#(\d+),(\d+)$/.exec(src), off = hm ? [+hm[1], +hm[2]] : [0, 0];
      const draw = () => { try { draw0(); } catch (e) { ok(null); } }; // 12/9 総点検：ここで落ちると読み終わらず、焼くのが止まったままになった
      const draw0 = () => {
        const c = this.scratch || (this.scratch = document.createElement("canvas"));
        c.width = it.iw; c.height = it.ih;
        const g = c.getContext("2d", { willReadFrequently: true });
        g.clearRect(0, 0, it.iw, it.ih);
        if (it.glass) g.drawImage(img, 0, 0, it.iw, it.ih); // 窓の外は小さく書き出してある → 大きさを戻す
        else g.drawImage(img, -off[0], -off[1]);
        try { ok(g.getImageData(it.sx, it.sy, it.w, it.h).data); } catch (e) { it.fallback = img; it.fallOff = off; ok(null); } // file:// などで読めないときは色なしで出す
      };
      const fail = () => ok(null), wait = () => { img.onload = draw; img.onerror = fail; };
      img.src = src;
      // decode() で、絵をほどくのを画面の仕事の外で（12/5 軽く）。ない・失敗したときは、いつもの読み方で
      if (img.decode) img.decode().then(draw, () => (img.complete ? (img.naturalWidth ? draw() : fail()) : wait()));
      else wait();
    });
  }
  // 絵を読みはじめる（main.js）
  load() { this.started = true; this.fill(); this.kick(); }

  // 層ごとに、いま要る絵を読む。変わった所だけ読みなおし、読み終わるまでは前の絵のまま（季節・天気の入れかえも同じ）
  // lazy の層は読まない。夜の絵（night・bkn・snn）は夜の濃さが 0 より大きいときだけ（もう読んである絵は持っておく）
  fill() {
    if (!this.started || !this.want) return;
    const night = this.want.p.night > 0.001;
    for (const it of this.items) {
      if (it.lazy) continue;
      if (it.el.width !== it.w) { it.el.width = it.w; it.el.height = it.h; } // drop で小さくした canvas を戻す
      const u = this.urlsOf(it), keep = (k, v) => (night || it.urls[k] === v ? v : null);
      const W = { day: u.day, rim: it.rimSrc, bk: it.backSrc, cl: u.cl, sn: u.sn, night: keep("night", u.night), bkn: keep("bkn", it.backNSrc), snn: keep("snn", u.snn) };
      for (const k of KEYS) {
        const url = W[k] || null;
        if ((it.urls[k] || null) === url) continue;
        it.urls[k] = url;
        if (!url) { if (it[k]) { it[k] = null; it.sig++; } continue; }
        it.pend++;
        this.read(it, url, () => it.urls[k] === url && !it.lazy).then((d) => {
          it.pend--;
          try { // 12/17 ここでこけると、pend と kick が止まったままになる → こけても下の flush と kick までは行く
            if (it.urls[k] === url) {
              it[k] = k === "bk" || k === "bkn" ? this.sparse(it, d) : d;
              if (k === "day" || k === "cl") it.clg = this.gainOf(it);
              if (k === "day" && d && !it.out) this.makeOut(it, d);
              if (k === "day" && !d && it.fallback) it.ctx.drawImage(it.fallback, -it.sx - it.fallOff[0], -it.sy - it.fallOff[1]);
              it.sig++;
            }
            if (!d && !it.fallback && it.urls[k] === url && (it.retry = (it.retry || 0) + 1) <= 3) // 読めなかった（ネットが切れた）ら、少しして読みなおす（3回まで・12/9 総点検）
              setTimeout(() => { if (it.urls[k] === url && !it[k] && !it.lazy) { it.urls[k] = null; this.fill(); } }, 20000 * it.retry);
          } catch (e) { console.error("bake", e); }
          if (!it.pend && !it.day) this.flush(it); // 読めなかった・あきらめた層は待たせない
          this.kick();
        });
      }
    }
  }
  // lazy の層を読んで焼く。焼き終わったら（または読めなかったら）すすむ
  need(it) {
    if (!it) return Promise.resolve();
    if (it.lazy) { it.lazy = false; this.fill(); this.kick(); }
    return new Promise((ok) => { it.waits.push(ok); if (this.done(it)) this.flush(it); });
  }
  // くもりの絵を「陽だまりのない昼の絵」として使うときの色の倍率（色ごと・昼の絵 ÷ くもりの絵 のまん中の値。くもりの絵は昼より暗く灰色）
  gainOf(it) {
    const D = it.day, C = it.cl;
    if (!D || !C || it.glass) return null;
    const s = [[], [], []], step = 4 * Math.max(1, Math.floor(D.length / 4 / 30000));
    for (let i = 0; i < D.length; i += step) if (D[i + 3] > 250 && C[i + 3] > 250) for (let j = 0; j < 3; j++) s[j].push((D[i + j] + 1) / (C[i + j] + 1));
    return s[0].length < 100 ? null : s.map((a) => (a.sort((x, y) => x - y), a[a.length >> 1]));
  }
  // いまの倍率：くもりのぶんは 1（くもりの絵のまま）・日差しの弱い時刻のぶんは gainOf
  gainFor(it, P) {
    const G = it.clg;
    if (!G || it.glass || P.shade <= 0.001) return [1, 1, 1];
    const t = 1 - P.cloud / P.shade;
    return G.map((g) => 1 + (g - 1) * t);
  }
  // 焼いた絵の入れ物を作る。作れない（メモリが足りない）ときは、その絵を焼くのはあきらめて、昼の絵をそのまま出して次へ
  // 12/17 App Store の審査で「起動のあと落ちた」：入れ物なし（day あり・out なし・pend 0）のまま kick → step → kick が止まらずにくり返していた
  makeOut(it, d) {
    try { it.out = it.ctx.createImageData(it.w, it.h); return; } catch (e) { console.warn("bake: give up", it.src, e); }
    for (const k of KEYS) it[k] = null; // 焼かない層の絵は持たない（urls はそのまま＝同じ絵を読みなおさない。季節・天気で絵が変わったら、もう一度ためす）
    it.out = null; it.clg = null;
    try { it.ctx.putImageData(new ImageData(d, it.w, it.h), 0, 0); } catch (e) { /* それも無理なら、この層は出さない */ }
  }
  done(it) { return !it.lazy && !it.pend && !!this.want && !!it.urls.day && (!it.day || it.baked === this.keyOf(it)); }
  flush(it) { it.waits.splice(0).forEach((f) => f()); }
  // 見えなくなった層（着がえた服）の絵を捨てる。また need すれば読みなおす
  drop(it) {
    if (!it || it.lazy) return;
    it.lazy = true; it.urls = {}; it.baked = ""; it.out = null;
    for (const k of KEYS) it[k] = null;
    it.el.width = it.el.height = 1; // canvas のメモリも返す
  }

  // 色を決める（daylight.js から）。p: { out, sky, room（[r,g,b,強さ]）, warm（[r,g,b]）, lamp（強さ）, night（0〜1）, rim, cloud・cover（天気）}
  set(p) {
    const r = (v) => (Array.isArray(v) ? v.map(r) : Math.round(v * 1000) / 1000);
    this.want = { p, key: JSON.stringify([p.out, p.sky, p.room, p.warm, p.lamp, p.night, p.rim || null, p.cloud || 0, p.cover || 0].map(r)) };
    this.fill(); // 夜になったら夜の絵を読む
    this.kick();
  }
  // 絵を読みかえたら（季節・天気）その層だけ焼きなおす。ふちどりのある人の層は、部屋と窓の外を読みかえたときも
  keyOf(it) { return this.want.key + "|" + it.sig + (it.bk || it.bkn ? "|" + (this.roomIt ? this.roomIt.sig : 0) + "," + (this.winIt ? this.winIt.sig : 0) : ""); }

  kick() {
    if (this.busy || !this.want) return;
    const todo = this.items.filter((it) => !it.lazy && it.day && it.out && !it.pend && it.baked !== this.keyOf(it)); // 読んでいるとちゅうの層は前の絵のまま・入れ物のない層は焼かない
    if (!todo.length) return this.settle();
    this.busy = true;
    const { p, key } = this.want;
    const keys = todo.map((it) => this.keyOf(it));
    const P = this.prepare(p);
    let i = 0, y = 0;
    const budget = this.painted ? 8 : 40; // はじめて出すまでは大きく区切る（まだ何も動いていない）
    const step = () => {
      if (this.want.key !== key || todo.some((it, j) => it.lazy || !it.day || !it.out || this.keyOf(it) !== keys[j])) { this.busy = false; return soon(() => this.kick()); } // とちゅうで色や絵が変わった・着がえて捨てた（drop）ら、やりなおす（12/17 その場でよびなおさない＝止まらないくり返しにしない）
      const t0 = performance.now();
      try {
        while (i < todo.length && performance.now() - t0 < budget) {
          this.row(todo[i], P, y++);
          if (y >= todo[i].h) { i++; y = 0; }
        }
      } catch (e) { console.error("bake", e); this.busy = false; setTimeout(() => this.kick(), 2000); return; } // こけても止まったままにしない（少しして焼きなおす）
      if (i < todo.length) return soon(step);
      todo.forEach((it, j) => { it.ctx.putImageData(it.out, 0, 0); it.baked = keys[j]; });
      todo.forEach((it) => this.flush(it)); // need の待ち（服は焼けてから切りかえる）
      this.key = key; this.p = p;
      this.busy = false;
      this.kick();
    };
    step();
  }

  // すべての絵が読めて、いまの色で書けたら（点検の道具が待つ）
  idle() {
    return new Promise((ok) => { this.waiters.push(ok); this.settle(); });
  }
  settle() {
    if (this.busy || !this.started || !this.want) return;
    if (this.items.some((it) => !it.lazy && (it.pend || (it.day && it.baked !== this.keyOf(it))))) return;
    this.scratch = null;
    if (!this.painted) { this.painted = true; OT.markPainted(); } // はじめて全部そろった → 舞台を出す（main.js）
    this.waiters.splice(0).forEach((f) => f());
  }

  prepare(p) {
    const { at, radius: R } = this.lamp;
    // 人（と瞬き・表情）の夜の濃さ：外が暗いうちは夜の人のまま。日が差すあいだだけ昼の人へ（OT.PERSON_NIGHT）
    const [plo, phi] = OT.PERSON_NIGHT || [0, 1], pt = OT.clamp((p.night - plo) / (phi - plo), 0, 1);
    return {
      n: p.night, pn: pt, cloud: p.cloud || 0, cover: p.cover || 0, // 天気（くもりの絵・雪の絵をまぜる割合）
      shade: 1 - (1 - (p.cloud || 0)) * OT.sunOf(p), // 部屋と机の手前にくもりの絵をまぜる割合（くもり＋日差しの弱い時刻。上の OT.sunOf）
      ...this.fixes(p), // ふちどりのうしろを入れかえるか（昼・夜）
      out: p.out.slice(0, 3).map((c) => 1 - p.out[3] * (1 - (c | 0) / 255)), // 窓の外の色（multiply）
      skyA: p.sky[3], sky: p.sky.slice(0, 3).map((c) => (c | 0) / 255),   // 空の色（color）。上（空）ほど強く、下（道・家）は OT.SKY_LOW まで弱く
      gy: this.glass ? this.glass[1] : 0, gh: this.glass ? this.glass[3] : 1, low: OT.SKY_LOW == null ? 1 : OT.SKY_LOW,
      // 空の色は、昼の窓の絵の「空らしい所」（明るい青・白い雲。窓の上のほう）だけ強く、家や木には少しだけ
      ra: p.room[3], room: p.room.slice(0, 3).map((c) => c | 0), warm: p.warm, // 部屋の色：ランプから 0.18R までは暖かい色・R で部屋の色
      lo: p.lamp, lx: at[0], ly: at[1], r18: R * 0.18, R, r30: R * 0.3, r60: R * 0.6,
      // 窓の光のふち（12/2）：昼の人の絵から、ふちの光を (1 − 強さ × 色) だけ引く。昼（強さ 1・白）は原画のまま
      rf: p.rim ? [0, 1, 2].map((j) => 1 - p.rim[3] * p.rim[j]) : null,
    };
  }

  // 1行ぶん計算する
  row(it, P, y) {
    const D = it.day, N = it.night, O = it.out.data, w = it.w;
    const RL = it.rim, rf = P.rf, rim = !!(RL && rf && (rf[0] > 0.004 || rf[1] > 0.004 || rf[2] > 0.004)); // ふちの光を時間に合わせる
    const n = N ? (it.person ? P.pn : P.n) : 0, Y = it.Y0 + it.S * y, dy = Y - P.ly, dy2 = dy * dy;
    const tint = P.ra > 0.0005, lamp = P.lo > 0.0005, glass = it.glass;
    const vert = OT.clamp((0.75 - (Y - P.gy) / P.gh) / 0.35, 0, 1); // 窓の上 4割は空・下 1/4 は道
    // 天気の絵（src/world.js）：昼の絵にくもりの絵・つもった雪の絵を、夜の絵に夜の雪の絵をまぜる
    const cw = it.glass ? P.cloud : P.shade, C = n < 0.999 && cw > 0.001 ? it.cl : null, [g0, g1, g2] = this.gainFor(it, P), SD = n < 0.999 && P.cover > 0.001 ? it.sn : null, SN = n > 0.001 && P.cover > 0.001 ? it.snn : null, sw = P.cover;
    // ふちどりのうしろ（上の bgAt）：この行の帯の所だけ
    const BK = n < 0.999 && P.fixDay ? it.bk : null, BN = n > 0.001 && P.fixNight && N ? it.bkn : null, tmp = this.tmp || (this.tmp = [0, 0, 0]);
    let bj = BK ? BK.row[y] : 0, bjE = BK ? BK.row[y + 1] : 0, nj = BN ? BN.row[y] : 0, njE = BN ? BN.row[y + 1] : 0;
    const YY = Math.round(Y), XX = Math.round(it.X0);
    for (let x = 0, i = y * w * 4; x < w; x++, i += 4) {
      // すけている所（昼も夜もくもりも雪も）は計算しない（人・服・机の手前の層は半分くらいがすけている）
      if (D[i + 3] === 0 && (!C || C[i + 3] === 0) && (!SD || SD[i + 3] === 0) && (!N || (N[i + 3] === 0 && (!SN || SN[i + 3] === 0)))) {
        O[i + 3] = 0;
        if (bj < bjE && BK.pos[bj] === i) bj++;
        if (nj < njE && BN.pos[nj] === i) nj++;
        continue;
      }
      let a, r, g, b, dr = D[i], dg = D[i + 1], db = D[i + 2], da = D[i + 3], nr, ng, nb, na;
      if (C) { dr += (Math.min(255, C[i] * g0) - dr) * cw; dg += (Math.min(255, C[i + 1] * g1) - dg) * cw; db += (Math.min(255, C[i + 2] * g2) - db) * cw; da += (C[i + 3] - da) * cw; }
      if (SD) { dr += (SD[i] - dr) * sw; dg += (SD[i + 1] - dg) * sw; db += (SD[i + 2] - db) * sw; da += (SD[i + 3] - da) * sw; }
      if (N) {
        nr = N[i]; ng = N[i + 1]; nb = N[i + 2]; na = N[i + 3];
        if (SN) { nr += (SN[i] - nr) * sw; ng += (SN[i + 1] - ng) * sw; nb += (SN[i + 2] - nb) * sw; na += (SN[i + 3] - na) * sw; }
      }
      if (bj < bjE && BK.pos[bj] === i) {
        const q = bj * 4, k = BK.col[q + 3] / 255, kt = k > 0.6 ? (k * (k - 0.6) / 0.4) * P.fixDayK : 0; // kt：うしろだけの所は原画の細かいちがいも消す（bake-world.js の fixes）
        this.bgAt(XX + x, YY, false, P, tmp);
        dr += k * (tmp[0] - BK.col[q]) - kt * (D[i] - BK.col[q]); dg += k * (tmp[1] - BK.col[q + 1]) - kt * (D[i + 1] - BK.col[q + 1]); db += k * (tmp[2] - BK.col[q + 2]) - kt * (D[i + 2] - BK.col[q + 2]);
        bj++;
      }
      if (nj < njE && BN.pos[nj] === i) {
        const q = nj * 4, k = BN.col[q + 3] / 255, kt = k > 0.6 ? (k * (k - 0.6) / 0.4) * P.fixNightK : 0;
        this.bgAt(XX + x, YY, true, P, tmp);
        nr += k * (tmp[0] - BN.col[q]) - kt * (N[i] - BN.col[q]); ng += k * (tmp[1] - BN.col[q + 1]) - kt * (N[i + 1] - BN.col[q + 1]); nb += k * (tmp[2] - BN.col[q + 2]) - kt * (N[i + 2] - BN.col[q + 2]);
        nj++;
      }
      if (rim) { dr -= RL[i] * rf[0]; dg -= RL[i + 1] * rf[1]; db -= RL[i + 2] * rf[2]; } // 昼の人の絵から、ふちの光を引く
      const gw = RL ? OT.clamp((255 - RL[i + 3]) / 127.5, 0, 1) : 0; // 人のまわりのふちどりのうち、窓の前の所（窓の外と同じ色のフィルター）
      if (n <= 0.001) { a = da; r = dr; g = dg; b = db; }
      else if (n >= 0.999) { a = na; r = nr; g = ng; b = nb; } // 夜は昼の絵を使わない（ふちから昼の色がすけない）
      else { // 昼と夜を濃さ n でまぜる（すけ具合も色も n の割合。上に重ねると、半分すけた毛先で昼の色が半分になり光って見えた＝12/2）
        const an = (n * na) / 255, ad = ((1 - n) * da) / 255, at = an + ad;
        if (at > 0) { r = (nr * an + dr * ad) / at; g = (ng * an + dg * ad) / at; b = (nb * an + db * ad) / at; }
        else { r = g = b = 0; }
        a = at * 255;
      }
      if (a <= 0) { O[i + 3] = 0; continue; }
      if (gw > 0.004 && !glass) { // ふちどりの窓の前：窓の層と同じ（外の色と空の色）をまぜる
        let gr = r * P.out[0], gg = g * P.out[1], gb = b * P.out[2];
        const sky = P.skyA > 0.0005 ? P.skyA * (P.low + (1 - P.low) * skyness(D[i], D[i + 1], D[i + 2]) * vert) : 0;
        if (sky > 0.0005) {
          const l = (0.3 * gr + 0.59 * gg + 0.11 * gb) / 255;
          let cr = P.sky[0], cg = P.sky[1], cb = P.sky[2];
          const d = l - (0.3 * cr + 0.59 * cg + 0.11 * cb);
          cr += d; cg += d; cb += d;
          const lo = Math.min(cr, cg, cb), hi = Math.max(cr, cg, cb);
          if (lo < 0) { const k = l / (l - lo); cr = l + (cr - l) * k; cg = l + (cg - l) * k; cb = l + (cb - l) * k; }
          if (hi > 1) { const k = (1 - l) / (hi - l); cr = l + (cr - l) * k; cg = l + (cg - l) * k; cb = l + (cb - l) * k; }
          gr = gr * (1 - sky) + cr * 255 * sky; gg = gg * (1 - sky) + cg * 255 * sky; gb = gb * (1 - sky) + cb * 255 * sky;
        }
        r += (gr - r) * gw; g += (gg - g) * gw; b += (gb - b) * gw;
      }
      if (glass) {
        r *= P.out[0]; g *= P.out[1]; b *= P.out[2];
        const sky = P.skyA > 0.0005 ? P.skyA * (P.low + (1 - P.low) * skyness(D[i], D[i + 1], D[i + 2]) * vert) : 0;
        if (sky > 0.0005) { // color：空の色に、いまの明るさをあわせる
          const l = (0.3 * r + 0.59 * g + 0.11 * b) / 255;
          let cr = P.sky[0], cg = P.sky[1], cb = P.sky[2];
          const d = l - (0.3 * cr + 0.59 * cg + 0.11 * cb);
          cr += d; cg += d; cb += d;
          const lo = Math.min(cr, cg, cb), hi = Math.max(cr, cg, cb);
          if (lo < 0) { const k = l / (l - lo); cr = l + (cr - l) * k; cg = l + (cg - l) * k; cb = l + (cb - l) * k; }
          if (hi > 1) { const k = (1 - l) / (hi - l); cr = l + (cr - l) * k; cg = l + (cg - l) * k; cb = l + (cb - l) * k; }
          const s = sky;
          r = r * (1 - s) + cr * 255 * s; g = g * (1 - s) + cg * 255 * s; b = b * (1 - s) + cb * 255 * s;
        }
      }
      if (tint || lamp) {
        const dx = it.X0 + it.S * x - P.lx, d = Math.sqrt(dx * dx + dy2);
        if (tint) { // 部屋の色（multiply）
          const t = d <= P.r18 ? 0 : d >= P.R ? 1 : (d - P.r18) / (P.R - P.r18);
          r *= 1 - P.ra * (1 - (P.warm[0] + (P.room[0] - P.warm[0]) * t) / 255);
          g *= 1 - P.ra * (1 - (P.warm[1] + (P.room[1] - P.warm[1]) * t) / 255);
          b *= 1 - P.ra * (1 - (P.warm[2] + (P.room[2] - P.warm[2]) * t) / 255);
        }
        if (lamp && d < P.r60) { // ランプの光（screen）。色と濃さは CSS の radial-gradient と同じ（すけ具合をかけた色でまぜる）
          let lr, lg, lb;
          if (d <= P.r30) { const t = d / P.r30; lr = 229.5 + (76.5 - 229.5) * t; lg = 171 + (51 - 171) * t; lb = 108 + (28.8 - 108) * t; }
          else { const t = (d - P.r30) / (P.r60 - P.r30); lr = 76.5 * (1 - t); lg = 51 * (1 - t); lb = 28.8 * (1 - t); }
          lr *= P.lo; lg *= P.lo; lb *= P.lo;
          r += (lr * (255 - r)) / 255; g += (lg * (255 - g)) / 255; b += (lb * (255 - b)) / 255;
        }
      }
      O[i] = r; O[i + 1] = g; O[i + 2] = b; O[i + 3] = a;
    }
  }

  // 粒の色（花びら・湯気）：その場所の部屋の色とランプ（glass＝外の色と空の色も）をかけた色
  tone(rgb, X, Y, glass) {
    const P = this.p ? this.prepare(this.p) : null;
    if (!P) return rgb;
    let [r, g, b] = rgb;
    if (glass) {
      r *= P.out[0]; g *= P.out[1]; b *= P.out[2];
      const sa = P.skyA * P.low; // 花びらは空ではないので、空の色は少しだけ
      if (sa > 0.0005) {
        const l = (0.3 * r + 0.59 * g + 0.11 * b) / 255;
        let c = P.sky.map((v) => v + l - (0.3 * P.sky[0] + 0.59 * P.sky[1] + 0.11 * P.sky[2]));
        const lo = Math.min(...c), hi = Math.max(...c);
        if (lo < 0) c = c.map((v) => l + ((v - l) * l) / (l - lo));
        if (hi > 1) c = c.map((v) => l + ((v - l) * (1 - l)) / (hi - l));
        [r, g, b] = [r, g, b].map((v, j) => v * (1 - sa) + c[j] * 255 * sa);
      }
    }
    const px = [r, g, b];
    const d = Math.hypot(X - P.lx, Y - P.ly);
    if (P.ra > 0.0005) {
      const t = d <= P.r18 ? 0 : d >= P.R ? 1 : (d - P.r18) / (P.R - P.r18);
      for (let j = 0; j < 3; j++) px[j] *= 1 - P.ra * (1 - (P.warm[j] + (P.room[j] - P.warm[j]) * t) / 255);
    }
    if (P.lo > 0.0005 && d < P.r60) {
      const L = d <= P.r30 ? [229.5, 171, 108].map((v, j) => v + ([76.5, 51, 28.8][j] - v) * (d / P.r30)) : [76.5, 51, 28.8].map((v) => v * (1 - (d - P.r30) / (P.r60 - P.r30)));
      for (let j = 0; j < 3; j++) px[j] += (L[j] * P.lo * (255 - px[j])) / 255;
    }
    return px.map((v) => Math.max(0, Math.min(255, v)));
  }
};
