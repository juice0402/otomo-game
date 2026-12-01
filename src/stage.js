// 舞台：層を重ねて、画面いっぱいに拡大する（cover）。大事な所（safe）は切らない
// 重ねる順（仕様書 §14）：窓の外 → 外の粒 → 外の色 → 部屋 → 人 → 机の手前 → 小物 → 手前の粒 → 部屋の色 → ランプの光
OT.SLOTS = ["window", "outside", "outsideTint", "room", "char", "desk", "prop", "near", "roomTint", "lamp"];

OT.buildStage = (root, scene) => {
  const [W, H] = scene.base;
  const stage = OT.el("div", "stage", root);
  stage.style.width = W + "px";
  stage.style.height = H + "px";
  const slots = {};
  OT.SLOTS.forEach((name) => (slots[name] = OT.el("div", "slot slot-" + name, stage)));

  const groups = {};
  const holders = {};
  const place = (e, [x, y, w, h]) => {
    e.style.left = x + "px"; e.style.top = y + "px";
    e.style.width = w + "px"; e.style.height = h + "px";
  };

  // 夜の絵の下の昼の絵（同じ入れ物の、前の昼の層）。夜が濃さ 1 のときは昼をかくす（ふちから昼の色がすけないように）
  const lastDay = new Map();
  scene.layers.forEach((L) => {
    let parent = slots[L.slot];
    if (L.in) parent = holders[L.in].el; // 呼吸する入れ物の中（夜の人など）
    if (L.group) {
      if (!groups[L.group]) {
        const g = scene.groups[L.group];
        const o = scene.layers.find((x) => x.id === g.origin_from).anchor;
        const ox = o[0] + o[2] / 2, oy = o[1] + o[3];
        const gEl = OT.el("div", "group", parent);
        gEl.style.transformOrigin = `${ox}px ${oy}px`;
        gEl.style.transform = `translate(${g.bottom_center[0] - ox}px, ${g.bottom_center[1] - oy}px) scale(${g.scale})`;
        groups[L.group] = gEl;
      }
      parent = groups[L.group];
    }
    // 呼吸する層は入れ物（div）ごと動かす：瞬きなどの差分も中に入れていっしょに動く
    let box = parent;
    if (L.breath) {
      box = OT.el("div", "layer breath", parent);
      place(box, L.anchor);
      holders[L.id] = { el: box, anchor: L.anchor, breath: L.breath, phase: 0 };
    }
    const img = OT.img(box, L.src);
    if (L.breath || L.in) img.classList.add("fill");
    else place(img, L.anchor);
    if (L.phase === "night") { img.classList.add("night-layer"); img._day = lastDay.get(box); }
    else lastDay.set(box, img);
  });

  // 画面に合わせる：いっぱいに広げて、safe が入るように位置を決める
  const view = { scale: 1, x0: 0, y0: 0 };
  const fit = () => {
    const vw = root.clientWidth, vh = root.clientHeight;
    const s = Math.max(vw / W, vh / H);
    const w = vw / s, h = vh / s;
    const [sl, st, sr, sb] = scene.safe;
    // safe が入るなら focus を真ん中に近づける。入らないときは、横は safe の真ん中・縦は safe の上（顔）を優先
    const pick = (focus, size, lo, hi, total, tooSmall) => {
      const v = size >= hi - lo ? OT.clamp(focus - size / 2, hi - size, lo) : tooSmall;
      return OT.clamp(v, 0, total - size);
    };
    view.scale = s;
    view.x0 = pick(scene.focus[0], w, sl, sr, W, (sl + sr - w) / 2);
    view.y0 = pick(scene.focus[1], h, st, sb, H, st);
    stage.style.transform = `translate(${-view.x0 * s}px, ${-view.y0 * s}px) scale(${s})`;
    if (OT.onFit) OT.onFit(view);
  };

  // 呼吸：粒と同じこまで、入れ物を下を中心に少しだけ伸び縮み（CSS のアニメは毎こま画面を作るので使わない）
  // 0 → 1 → 0 を period の2倍で。置き時計モードはゆっくり。動きを減らす設定の端末は止める
  const still = window.matchMedia ? matchMedia("(prefers-reduced-motion: reduce)") : { matches: false };
  const breathers = Object.values(holders).filter((h) => h.breath);
  const breathe = (dt) => {
    for (const h of breathers) {
      const b = h.breath;
      h.phase = (h.phase + dt / (b.period * (OT.settings.calm ? 1.35 : 1))) % 2;
      const k = still.matches ? 0 : (1 - Math.cos(Math.PI * h.phase)) / 2;
      h.el.style.transform = `scale(${(1 + (b.scaleX - 1) * k).toFixed(5)},${(1 + (b.scaleY - 1) * k).toFixed(5)})`;
    }
  };

  return { el: stage, slots, holders, groups, view, fit, place, breathe };
};

OT.img = (parent, src) => {
  const img = OT.el("img", "layer", parent);
  img.alt = "";
  img.decoding = "async";
  img.draggable = false;
  img.src = src;
  return img;
};

// 差分（瞬き・表情）の1枚：入れ物の中に昼の絵と（あれば）夜の絵を重ねる。出す・かくすは入れ物ごと
OT.part = (st, holder, f) => {
  const box = OT.el("div", "layer", holder.el);
  const [x, y, w, h] = f.anchor;
  st.place(box, [x - holder.anchor[0], y - holder.anchor[1], w, h]);
  const day = OT.img(box, f.src);
  day.classList.add("fill");
  if (f.night) {
    const night = OT.img(box, f.night.src);
    night.classList.add("fill", "night-layer");
    night._day = day;
  }
  box.style.display = "none";
  return box;
};
