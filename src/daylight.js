// 時間帯：端末の時刻から色を決めて、ゆっくり切りかえる（30秒ごと。動きは CSS の transition）
OT.Daylight = class {
  constructor(st, scene) {
    this.outside = OT.el("div", "tint", st.slots.outsideTint);
    this.room = OT.el("div", "tint", st.slots.roomTint);
    this.lamp = OT.el("div", "lamp", st.slots.lamp);
    this.lampCfg = scene.lamp;
    const { at, radius } = scene.lamp;
    this.lamp.style.background =
      `radial-gradient(circle at ${at[0]}px ${at[1]}px, rgba(255,190,120,0.9) 0, rgba(255,170,96,0.3) ${radius * 0.3}px, rgba(255,150,80,0) ${radius * 0.6}px)`;
    // 夜は部屋と窓の外を夜の絵にする。昼の光で描かれた人と小物は、形のとおりに色を重ねて夜になじませる
    this.tints = (scene.night_tint || []).map((t) => {
      const L = scene.layers.find((x) => x.id === t.layer);
      const parent = L.breath ? st.holders[L.id].el : L.group ? st.groups[L.group] : st.slots[L.slot];
      const el = OT.el("div", "mask-tint", parent);
      if (L.breath) el.classList.add("fill");
      else st.place(el, L.anchor);
      el.style.background = t.background;
      el.style.webkitMaskImage = el.style.maskImage = `url("${L.src}")`;
      return { el, strength: t.strength };
    });
    this.timer = 0;
  }
  at(hour) {
    const K = OT.DAYLIGHT;
    let i = 0;
    while (i < K.length - 2 && K[i + 1].h <= hour) i++;
    const a = K[i], b = K[i + 1];
    const t = OT.clamp((hour - a.h) / (b.h - a.h || 1), 0, 1);
    const mix = (p, q) => p.map((v, j) => OT.lerp(v, q[j], t));
    return { outside: mix(a.outside, b.outside), room: mix(a.room, b.room), lamp: OT.lerp(a.lamp, b.lamp, t), night: OT.lerp(a.night, b.night, t) };
  }
  apply(fast) {
    const v = this.at(OT.nowHours() % 24);
    const set = (el, [r, g, b, o]) => {
      el.style.backgroundColor = `rgb(${r | 0},${g | 0},${b | 0})`;
      el.style.opacity = o.toFixed(3);
    };
    document.documentElement.classList.toggle("fast-light", !!fast);
    set(this.outside, v.outside);
    set(this.room, v.room);
    // ランプの近くは暗くしすぎない：部屋の色を、ランプのまわりだけ暖かく明るい色にする（multiply なので白に近いほど暗くならない）
    const { at, radius } = this.lampCfg;
    const [r, g, b] = v.room;
    const warm = [255, 222, 182].map((c, i) => OT.lerp([r, g, b][i], c, OT.clamp(v.lamp * 1.6, 0, 1)) | 0);
    this.room.style.backgroundImage =
      `radial-gradient(circle at ${at[0]}px ${at[1]}px, rgb(${warm}) 0, rgb(${warm}) ${radius * 0.18}px, rgb(${r | 0},${g | 0},${b | 0}) ${radius}px)`;
    this.lamp.style.opacity = (v.lamp * 0.45).toFixed(3);
    document.querySelectorAll(".night-layer").forEach((el) => (el.style.opacity = v.night.toFixed(3)));
    this.tints.forEach((t) => (t.el.style.opacity = (v.night * t.strength).toFixed(3)));
  }
  start() {
    this.apply(true);
    clearInterval(this.timer);
    this.timer = setInterval(() => !document.hidden && this.apply(false), 30000);
  }
};
