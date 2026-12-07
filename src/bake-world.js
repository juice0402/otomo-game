// 季節と天気の絵（12/3・src/world.js）：OT.Bake に足す
// ・world／urlsOf：季節の絵（昼・夜）・くもりの絵・雪の絵を、要るときだけ読む（読むのは bake.js の fill・読み終わるまでは前の絵のまま）
// ・sparse／bgAt／fixes：人のまわりのふちどりのうしろを、いまの部屋と窓の外に入れかえる（row の中で使う）
Object.assign(OT.Bake.prototype, {
  // 季節と天気（src/world.js）：w { season, cloud, cover }。要る絵が変わったら読みなおす（bake.js の fill）
  world(w) {
    this.w = w;
    this.fill();
    this.kick();
  },
  urlsOf(it) {
    const w = this.w || { season: "spring", cloud: 0, cover: 0 }, V = it.vars || {}, NV = it.nightVars || {}, cold = w.season === "winter";
    // くもりの絵：窓の外はくもりのときだけ。部屋と机の手前は日差しの弱い時刻（日の出の前・日の入りのあと）も（bake.js の OT.sunOf・夜のあいだは読まない）
    const p = this.want && this.want.p, cw = it.glass || !p ? w.cloud : p.night < 0.999 ? 1 - (1 - w.cloud) * OT.sunOf(p) : 0;
    return {
      day: (V.season && V.season[w.season]) || it.src0,
      night: it.nightSrc0 ? (NV.season && NV.season[w.season]) || it.nightSrc0 : null,
      cl: cw > 0.001 && V.cloudy ? V.cloudy[w.season] || V.cloudy.all || null : null, // くもりの絵（なければ晴れの絵に色だけ）
      sn: w.cover > 0.001 && cold ? V.snow || null : null,                                // つもった雪（冬だけ）
      snn: w.cover > 0.001 && cold ? NV.snow || null : null,
    };
  },

  // 人のまわりのふちどり（12/2）には、うしろの部屋と春の窓の外が焼きこんである（make_layers.py の _BACK・_BACKN＝その絵と重み）。
  // 季節の窓の外・くもりの部屋・雪のときは、その重みのぶんだけ「いまのうしろ − 春のうしろ」を足す（12/3：冬に桜の色・くもりに日だまりがふちに残っていた）
  // 重みのある所（ふちどりの帯）だけを、行ごとの並び（点の位置・うしろの色と重み）にして持つ
  sparse(it, D) {
    if (!D) return null;
    let n = 0;
    for (let i = 3; i < D.length; i += 4) if (D[i] > 2) n++;
    const pos = new Uint32Array(n), col = new Uint8Array(n * 4), row = new Uint32Array(it.h + 1);
    let k = 0;
    for (let y = 0; y < it.h; y++) {
      row[y] = k;
      for (let x = 0, i = y * it.w * 4; x < it.w; x++, i += 4) if (D[i + 3] > 2) { pos[k] = i; col[k * 4] = D[i]; col[k * 4 + 1] = D[i + 1]; col[k * 4 + 2] = D[i + 2]; col[k * 4 + 3] = D[i + 3]; k++; }
    }
    row[it.h] = k;
    return { pos, col, row };
  },
  // 舞台の点 (X, Y) の、いまのうしろの色（部屋の絵＋ガラスの所は窓の外。時間の色の前）→ out
  bgAt(X, Y, night, P, out) {
    const R = this.roomIt, Wn = this.winIt, ri = ((Y - R.Y0) * R.w + (X - R.X0)) * 4;
    const A = night ? R.night || R.day : R.day;
    let r = A[ri], g = A[ri + 1], b = A[ri + 2], a = A[ri + 3] / 255;
    if (!night && P.shade > 0.001 && R.cl) {
      const C = R.cl, k = P.shade, G = this.gainFor(R, P);
      r += (Math.min(255, C[ri] * G[0]) - r) * k; g += (Math.min(255, C[ri + 1] * G[1]) - g) * k; b += (Math.min(255, C[ri + 2] * G[2]) - b) * k; a += (C[ri + 3] / 255 - a) * k;
    }
    const wx = X - Wn.X0, wy = Y - Wn.Y0;
    if (a < 0.999 && wx >= 0 && wy >= 0 && wx < Wn.w && wy < Wn.h) {
      const wi = (wy * Wn.w + wx) * 4, B = night ? Wn.night || Wn.day : Wn.day;
      let wr = B[wi], wg = B[wi + 1], wb = B[wi + 2];
      const mix = (C, k) => { wr += (C[wi] - wr) * k; wg += (C[wi + 1] - wg) * k; wb += (C[wi + 2] - wb) * k; };
      if (!night && P.cloud > 0.001 && Wn.cl) mix(Wn.cl, P.cloud);
      if (!night && P.cover > 0.001 && Wn.sn) mix(Wn.sn, P.cover);
      if (night && P.cover > 0.001 && Wn.snn) mix(Wn.snn, P.cover);
      r = r * a + wr * (1 - a); g = g * a + wg * (1 - a); b = b * a + wb * (1 - a);
    }
    out[0] = r; out[1] = g; out[2] = b;
  },

  // ふちどりのうしろを入れかえるのは、窓の外が春の昼・春の夜でないとき・くもりの絵・雪の絵をまぜているとき（日差しの弱い時刻の部屋のくもりの絵も）
  // fixDayK・fixNightK＝入れかえの強さ 0〜1：ふちどりの帯のうち、うしろだけの所に残る「原画の細かいちがい」（晴れの春の葉など）をこの割合で消す（12/5 総デバッグ 2周目：くもり・冬に晴れの葉の帯が髪のまわりに見えた）
  fixes(p) {
    const R = this.roomIt, Wn = this.winIt;
    // 部屋と窓の外の絵がまだ読めていないあいだは入れかえない（読めたら部屋・窓の sig が変わり、人の層は keyOf で焼きなおす）
    // 12/7 iPad（Claude のアプリ）：人の絵が部屋より先に読めると、冬（窓が春でない）は bgAt が空の部屋を読んでとまり、部屋と人が出なかった
    if (!R || !Wn || !Wn.urls || !R.day || !Wn.day) return { fixDay: false, fixNight: false, fixDayK: 0, fixNightK: 0 };
    const k = p.cloud || 0, cv = p.cover || 0, sh = 1 - (1 - k) * OT.sunOf(p);
    const dayK = Math.max(Wn.urls.day !== Wn.src0 ? 1 : 0, Wn.cl ? k : 0, R.cl ? sh : 0, Wn.sn ? cv : 0);
    const nightK = Math.max(Wn.urls.night !== Wn.nightSrc0 ? 1 : 0, Wn.snn ? cv : 0);
    return { fixDay: dayK > 0.001, fixNight: nightK > 0.001, fixDayK: dayK, fixNightK: nightK };
  },
});
