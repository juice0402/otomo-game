// 雷（12/7 しょーくん「描きこまなくていい・一瞬ピカッとコードで外を光らせるだけで」）
// 鳴る時間は src/world.js（OT.world.storm＝雨の日の中の 30 分〜1 時間半・夏に多い・ためしの天気「雷」）。絵は足さない：
// ・ピカッ：窓の外の層の上（slot outside＝部屋の絵のガラスからだけ見える）を青白く2回光らせる＋部屋に窓のほうから、うすい光
// ・ゴロゴロ：光ってから 距離 ÷ 音の速さ 秒あとに、コードの音（src/sound-season.js の thunder・環境音のつまみ）
// ・近いと、雷が苦手なキャラ（scene の thunder.afraid＝しおり）はびくっとする（src/pose.js の startle）。ひとことは台本の when: thunder
// 光るあいだだけ表示し、ふだんは display:none（軽さ）。こまは画面のこま（main の loop）で
OT.Thunder = class {
  constructor(st, scene, { sound, talk, presence, motion }) {
    this.cfg = scene.thunder || {};
    this.sound = sound; this.talk = talk; this.presence = presence; this.motion = motion; this.bake = st.bake;
    this.halo = null; // 人のまわりのふちどりのうち、窓の外が焼きこんである所（光るときにいっしょに明るく。haloMask）
    const [W, H] = scene.base, r = (scene.world && scene.world.precip && scene.world.precip.rect) || [0, 0, W, H * 0.55];
    const cx = r[0] + r[2] / 2, cy = r[1] + r[3] * 0.45;
    this.pan = OT.clamp((cx / W) * 2 - 1, -1, 1) * 0.6; // 音は窓のほうから
    const mk = (slot, bg) => {
      const e = OT.el("div", "layer thunder", st.slots[slot]);
      Object.assign(e.style, { left: "0px", top: "0px", width: W + "px", height: H + "px", background: bg, opacity: "0", display: "none", pointerEvents: "none" });
      return e;
    };
    this.out = mk("outside", "rgb(226,232,255)");
    this.room = mk("near", `radial-gradient(ellipse ${W * 0.75}px ${H * 0.9}px at ${cx}px ${cy}px, rgba(214,224,255,.85), rgba(214,224,255,.35) 45%, rgba(214,224,255,0) 100%)`);
    this.wait = 6 + Math.random() * 10; // 鳴りはじめて最初の1回まで（秒）
    this.flash = null; // [はじまり, 強さ]
    this.t = 0;
    this.lastSay = 0;
  }
  // 1こまごと
  step(dt) {
    this.t += dt;
    const s = OT.world ? OT.world.storm || 0 : 0;
    if (s > 0 && !document.hidden) {
      this.wait -= dt * s;
      if (this.wait <= 0) {
        this.strike();
        const test = OT.world.test.weather === "thunder"; // ためしは早めに（見て確かめられるように）
        this.wait = test ? 8 + Math.random() * 14 : 25 + Math.random() * 70;
      }
    }
    if (this.flash) this.draw();
  }
  // 1回：距離（近い 0.6〜1.5km・まんなか 2〜5km・遠い 6〜12km）で光の強さと音のおくれ・大きさが変わる
  strike(near) {
    const u = Math.random(), k = near != null ? near : u < 0.18 ? 0 : u < 0.6 ? 1 : 2;
    const km = [0.6 + Math.random() * 0.9, 2 + Math.random() * 3, 6 + Math.random() * 6][k];
    const power = [1, 0.6, 0.3][k];
    this.flash = [this.t, power];
    this.haloMask();
    const delay = Math.min(12, km / 0.34); // 音は 1 秒に 0.34km
    if (this.sound && this.sound.thunder) this.sound.thunder(power, delay, this.pan);
    if (k < 2) setTimeout(() => this.react(k), delay * 1000 + 60);
    return { km, power, delay };
  }
  // 光り方：0.07 秒ぱっ → 少し暗く → 0.1 秒もう一度 → 0.5 秒で消える。夜ほど目立つ
  draw() {
    const [t0, p] = this.flash, s = this.t - t0;
    let a = s < 0.07 ? 1 : s < 0.13 ? 0.3 : s < 0.23 ? 0.85 : 0.85 * Math.exp(-(s - 0.23) / 0.16);
    if (s > 1.1) { a = 0; this.flash = null; }
    const night = OT.night || 0; // いまの夜の濃さ（src/daylight.js）
    const out = a * p * (0.45 + 0.3 * night), room = a * p * (0.07 + 0.11 * night);
    this.out.style.display = this.room.style.display = this.flash ? "" : "none";
    this.out.style.opacity = out.toFixed(3);
    this.room.style.opacity = room.toFixed(3);
    if (this.halo) { this.halo.el.style.display = this.flash ? "" : "none"; this.halo.el.style.opacity = out.toFixed(3); }
  }
  // 人の層のふちどり（make_layers の _BACK＝うしろの重み）のうち、部屋の絵のガラスの所（＝窓の外が見えていた所）だけの明るさの型。
  // 人の層は窓の外を焼きこんでいるので、窓だけ光らせると髪のまわりに暗い帯が残る（12/7）→ 同じ強さでいっしょに光らせる。
  // いま見えている服ごとに1回だけ作る（呼吸する入れ物のいちばん上・首から上の動きの上）
  haloMask() {
    const m = this.motion, R = this.bake.roomIt;
    if (!m || !m.bodies || !R || !(R.day || R.night)) return;
    const cur = m.current(), it = cur.b.item, B = it && (it.bk || it.bkn);
    if (!B) return;
    const key = cur.k + "|" + it.sig + "|" + R.sig;
    if (this.halo && this.halo.key === key) return;
    if (this.halo) this.halo.el.remove();
    const c = document.createElement("canvas"), A = R.day || R.night, P = it.day || it.night; // P＝人の層のすけ具合（すけている所はうしろの窓の光が見えるので、そのぶん引く）
    c.width = it.w; c.height = it.h;
    const g = c.getContext("2d"), img = g.createImageData(it.w, it.h), D = img.data;
    for (let k = 0; k < B.pos.length; k++) {
      const i = B.pos[k], p = i >> 2, x = p % it.w, y = (p / it.w) | 0;
      const X = Math.round(it.X0 + it.S * x) - R.X0, Y = Math.round(it.Y0 + it.S * y) - R.Y0;
      const ra = X >= 0 && Y >= 0 && X < R.w && Y < R.h ? A[(Y * R.w + X) * 4 + 3] / 255 : 1;
      const al = P ? P[i + 3] / 255 : 1; // すけている所は、うしろの光がもう少し来ているぶん強める（光の強さ 0.6 くらいで合う形）
      const w = Math.min(1, ((B.col[k * 4 + 3] / 255) * (1 - ra) * al) / (1 - 0.6 * (1 - al)));
      if (w > 0.01) { D[i] = 226; D[i + 1] = 232; D[i + 2] = 255; D[i + 3] = Math.round(w * 255); }
    }
    g.putImageData(img, 0, 0);
    c.className = "layer thunder";
    const [l, t, w, h] = cur.rect;
    Object.assign(c.style, { left: l + "px", top: t + "px", width: w + "px", height: h + "px", display: "none", pointerEvents: "none" });
    m.holder.el.appendChild(c);
    this.halo = { key, el: c };
  }
  // 鳴ったとき（音がとどいたとき）：苦手なキャラはびくっ・ときどきひとこと（10 分に1回まで・いて話せるとき）
  react(k) {
    const pr = this.presence;
    if (!pr || !pr.present || (pr.cur && pr.cur.away)) return;
    const afraid = !!this.cfg.afraid;
    if (afraid && OT.pose) OT.pose.startle();
    if (!this.talk || Date.now() - this.lastSay < 600000 || (!afraid && k > 0)) return;
    setTimeout(() => { if (this.talk.say("thunder") > 0) this.lastSay = Date.now(); }, afraid ? 700 : 400);
  }
};
