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
      box.style.setProperty("--period", L.breath.period + "s");
      box.style.setProperty("--sx", L.breath.scaleX);
      box.style.setProperty("--sy", L.breath.scaleY);
      holders[L.id] = { el: box, anchor: L.anchor };
    }
    const img = OT.img(box, L.src);
    if (L.breath || L.in) img.classList.add("fill");
    else place(img, L.anchor);
    if (L.phase === "night") img.classList.add("night-layer");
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

  return { el: stage, slots, holders, groups, view, fit, place };
};

OT.img = (parent, src) => {
  const img = OT.el("img", "layer", parent);
  img.alt = "";
  img.decoding = "async";
  img.draggable = false;
  img.src = src;
  return img;
};
