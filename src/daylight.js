// 時間帯：端末の時刻から色を決めて、30秒ごとに少しずつ変える（色は bake.js が絵に焼きこむ。変わらないあいだは何もしない）
OT.Daylight = class {
  constructor(st) {
    this.bake = st.bake;
    this.dayAlpha = st.dayAlpha || [];
    this.timer = 0;
  }
  at(hour) {
    const K = OT.DAYLIGHT;
    let i = 0;
    while (i < K.length - 2 && K[i + 1].h <= hour) i++;
    const a = K[i], b = K[i + 1];
    const t = OT.clamp((hour - a.h) / (b.h - a.h || 1), 0, 1);
    const mix = (p, q) => p.map((v, j) => OT.lerp(v, q[j], t));
    return { outside: mix(a.outside, b.outside), sky: mix(a.sky, b.sky), room: mix(a.room, b.room), lamp: OT.lerp(a.lamp, b.lamp, t), night: OT.lerp(a.night, b.night, t),
      rim: OT.lerp(a.rim == null ? 1 - a.night : a.rim, b.rim == null ? 1 - b.night : b.rim, t) };
  }
  apply() {
    const v = this.at(OT.nowHours() % 24);
    OT.night = v.night; // 粒（花びら・湯気）が夜の色にするときに見る
    // ランプの近くは暗くしすぎない：部屋の色を、ランプのまわりだけ暖かく明るい色にする（multiply なので白に近いほど暗くならない）
    // 寝ているあいだはランプを弱く（src/presence.js の OT.lampScale）
    const k = OT.lampScale == null ? 1 : OT.lampScale;
    const warm = [255, 222, 182].map((c, i) => OT.lerp(v.room[i], c, OT.clamp(v.lamp * 1.6 * k, 0, 1)) | 0);
    // 窓の光のふち：外の光の色（multiply の色を明るさ 1 にそろえて、少し濃く）× 強さ
    const oc = v.outside.slice(0, 3).map((c) => 1 - v.outside[3] * (1 - c / 255)), om = Math.max(...oc);
    const rim = [...oc.map((c) => Math.pow(c / om, 3)), v.rim];
    this.bake.set({ out: v.outside, sky: v.sky, room: v.room, warm, lamp: v.lamp * 0.45 * k, night: v.night, rim });
    // 昼はうすくする層（マグの影：日差しの中ではほかの影よりやわらかく。夜はランプの影として、そのまま）
    for (const d of this.dayAlpha) d.el.style.opacity = OT.lerp(d.a, 1, v.night).toFixed(3);
  }
  start() {
    this.apply();
    clearInterval(this.timer);
    this.timer = setInterval(() => !document.hidden && this.apply(), 30000);
    OT.visHooks.push((hidden) => !hidden && this.apply()); // 長く裏にいたあとは、もどったときにいまの色へ
  }
};
