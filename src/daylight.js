// 時間帯：端末の時刻から色を決めて、30秒ごとに少しずつ変える（1回の変わりは目に見えないほど小さいので、つなぎのアニメはなし）
// ためしの時刻・はじめ・もどったときだけ 0.5秒でつなぐ。見えない物（濃さ 0）は display:none（重ねの計算をしない・夜の絵を昼に読まない）
const showAt = (el, o, fast) => {
  const on = o > 0.001;
  clearTimeout(el._hide);
  if (on && el.style.display === "none") {
    el.style.display = "";
    if (fast) void el.offsetWidth; // 0 から 0.5秒でつなぐため
  }
  el.style.opacity = on ? o.toFixed(3) : "0";
  if (!on) {
    if (fast) el._hide = setTimeout(() => (el.style.display = "none"), 600);
    else el.style.display = "none";
  }
};

// 夜の絵が濃さ 1 のとき、下の昼の絵はかくす（半分すけたふちから昼の明るい色がすけないように・重ねる絵も減る）
const dayAt = (el, night, fast) => {
  clearTimeout(el._hideDay);
  if (night < 0.999) el.style.display = "";
  else if (fast) el._hideDay = setTimeout(() => (el.style.display = "none"), 600);
  else el.style.display = "none";
};

OT.Daylight = class {
  constructor(st, scene) {
    // 重ねる色は見える所だけの大きさに（重ねの計算が小さくなる・見た目は同じ）
    // 外の色はガラス（部屋の絵が透けている所の外わく）だけ・ランプの光は光がとどく円の外わくだけ
    this.outside = OT.el("div", "tint", st.slots.outsideTint);
    if (scene.glass) { this.outside.style.inset = "auto"; st.place(this.outside, scene.glass); }
    // 空の色（朝焼け・夕焼け）：color で重ねるので、明るさは窓の絵のまま色だけ変わる
    this.sky = OT.el("div", "tint sky", st.slots.outsideTint);
    if (scene.glass) { this.sky.style.inset = "auto"; st.place(this.sky, scene.glass); }
    this.room = OT.el("div", "tint", st.slots.roomTint);
    this.lamp = OT.el("div", "lamp", st.slots.lamp);
    this.lampCfg = scene.lamp;
    const { at, radius } = scene.lamp;
    const [W, H] = scene.base, reach = radius * 0.6;
    const x0 = Math.max(0, Math.floor(at[0] - reach)), y0 = Math.max(0, Math.floor(at[1] - reach));
    const x1 = Math.min(W, Math.ceil(at[0] + reach)), y1 = Math.min(H, Math.ceil(at[1] + reach));
    this.lamp.style.inset = "auto";
    st.place(this.lamp, [x0, y0, x1 - x0, y1 - y0]);
    this.lamp.style.background =
      `radial-gradient(circle at ${at[0] - x0}px ${at[1] - y0}px, rgba(255,190,120,0.9) 0, rgba(255,170,96,0.3) ${radius * 0.3}px, rgba(255,150,80,0) ${reach}px)`;
    // 夜は夜の絵（部屋・窓の外・机の手前・人・マグ・瞬きと表情の差分）に切りかえる。人とマグの夜の色は絵にのせてある
    // （前は画面で色を重ねていたが、半分すけたふちに色をぬって、輪郭が明るい線に見えたため）
    this.timer = 0;
  }
  at(hour) {
    const K = OT.DAYLIGHT;
    let i = 0;
    while (i < K.length - 2 && K[i + 1].h <= hour) i++;
    const a = K[i], b = K[i + 1];
    const t = OT.clamp((hour - a.h) / (b.h - a.h || 1), 0, 1);
    const mix = (p, q) => p.map((v, j) => OT.lerp(v, q[j], t));
    return { outside: mix(a.outside, b.outside), sky: mix(a.sky, b.sky), room: mix(a.room, b.room), lamp: OT.lerp(a.lamp, b.lamp, t), night: OT.lerp(a.night, b.night, t) };
  }
  apply(fast) {
    const v = this.at(OT.nowHours() % 24);
    OT.night = v.night; // 粒（花びら・湯気）が夜の色にするときに見る
    const set = (el, [r, g, b, o]) => {
      el.style.backgroundColor = `rgb(${r | 0},${g | 0},${b | 0})`;
      showAt(el, o, fast);
    };
    document.documentElement.classList.toggle("fast-light", !!fast);
    set(this.outside, v.outside);
    set(this.sky, v.sky);
    set(this.room, v.room);
    // ランプの近くは暗くしすぎない：部屋の色を、ランプのまわりだけ暖かく明るい色にする（multiply なので白に近いほど暗くならない）
    const { at, radius } = this.lampCfg;
    const [r, g, b] = v.room;
    const warm = [255, 222, 182].map((c, i) => OT.lerp([r, g, b][i], c, OT.clamp(v.lamp * 1.6, 0, 1)) | 0);
    this.room.style.backgroundImage =
      `radial-gradient(circle at ${at[0]}px ${at[1]}px, rgb(${warm}) 0, rgb(${warm}) ${radius * 0.18}px, rgb(${r | 0},${g | 0},${b | 0}) ${radius}px)`;
    showAt(this.lamp, v.lamp * 0.45, fast);
    document.querySelectorAll(".night-layer").forEach((el) => {
      showAt(el, v.night, fast);
      if (el._day) dayAt(el._day, v.night, fast);
    });
  }
  start() {
    this.apply(true);
    clearInterval(this.timer);
    this.timer = setInterval(() => !document.hidden && this.apply(false), 30000);
    // 長く裏にいたあとは、もどったときに 0.5秒でいまの色へ
    OT.visHooks.push((hidden) => !hidden && this.apply(true));
  }
};
