// 舞台：層を重ねて、画面いっぱいに拡大する（cover）。大事な所（safe）は切らない
// 重ねる順（仕様書 §14）：窓の外 → 外の粒（花びら）→ 部屋 → 部屋の陽だまりのゆれ（壁・本棚・ブランケット）→ 人 → 机の手前 → 机の陽だまりのゆれ → 小物 → 手前の粒（湯気・空気の粒）
// 時間の色（外の色・空の色・部屋の色・ランプ）と昼夜の切りかえは、画面で重ねず絵に焼きこむ（bake.js）
OT.SLOTS = ["window", "outside", "room", "roomsun", "char", "desk", "sun", "prop", "near"];

OT.buildStage = (root, scene) => {
  const [W, H] = scene.base;
  const stage = OT.el("div", "stage", root);
  stage.style.width = W + "px";
  stage.style.height = H + "px";
  const slots = {};
  OT.SLOTS.forEach((name) => (slots[name] = OT.el("div", "slot slot-" + name, stage)));
  const bake = new OT.Bake(scene);

  const groups = {};
  const holders = {};
  const place = (e, [x, y, w, h]) => {
    e.style.left = x + "px"; e.style.top = y + "px";
    e.style.width = w + "px"; e.style.height = h + "px";
  };

  // 夜の絵は、同じ入れ物の前の昼の層といっしょに1枚に焼く（昼と夜を重ねて出さない）
  const lastDay = new Map();
  const dayAlpha = []; // 昼のこさ（scene の layer の day_alpha）。daylight.js が夜の濃さでまぜる
  scene.layers.forEach((L) => {
    let parent = slots[L.slot];
    if (L.in) parent = holders[L.in].el; // 呼吸する入れ物の中（夜の人など）
    let group = null;
    if (L.group) {
      const g = scene.groups[L.group];
      if (!groups[L.group]) {
        const o = scene.layers.find((x) => x.id === g.origin_from).anchor;
        const ox = o[0] + o[2] / 2, oy = o[1] + o[3];
        const tx = g.bottom_center[0] - ox, ty = g.bottom_center[1] - oy;
        const gEl = OT.el("div", "group", parent);
        gEl.style.transformOrigin = `${ox}px ${oy}px`;
        gEl.style.transform = `translate(${tx}px, ${ty}px) scale(${g.scale})`;
        groups[L.group] = { el: gEl, ox, oy, tx, ty, s: g.scale };
      }
      group = groups[L.group];
      parent = group.el;
    }
    // 呼吸する層は入れ物（div）ごと動かす：瞬きなどの差分も中に入れていっしょに動く
    let box = parent;
    if (L.breath) {
      box = OT.el("div", "layer breath", parent);
      place(box, L.anchor);
      holders[L.id] = { el: box, anchor: L.anchor, breath: L.breath, phase: 0 };
    }
    if (L.phase === "night") {
      const day = lastDay.get(box);
      if (day) { day.nightSrc = day.nightSrc0 = L.src; day.nightVars = L.vars || null; } // 夜の季節の絵・雪の絵（src/world.js）
      return;
    }
    const crop = L.slot === "window" && scene.glass ? scene.glass : null; // 窓の外はガラスの所だけ見える
    const it = bake.add({ parent: box, src: L.src, rim: L.rim, anchor: L.anchor, fill: !!(L.breath || L.in), person: !!(L.breath || L.in || L.person), crop, glass: L.slot === "window", group, vars: L.vars, back: L.back, backN: L.backN, room: L.slot === "room" });
    lastDay.set(box, it);
    if (L.away) { it.el.classList.add("away-only"); it.el.style.display = "none"; } // 人がいないときだけ（src/presence.js・12/5 こはるのタブレットの上）
    if (L.with_person) it.el.classList.add("with-person"); // 人がいるときだけ（src/presence.js・12/7 原画の椅子の背もたれ）
    if (L.day_alpha != null) dayAlpha.push({ el: it.el, a: L.day_alpha }); // 昼はうすく・夜はそのまま（マグの影 12/2）
  });

  // 画面に合わせる：いっぱいに広げて、safe が入るように位置を決める
  const view = { scale: 1, x0: 0, y0: 0 };
  const fit = () => {
    const vw = root.clientWidth, vh = root.clientHeight;
    if (!vw || !vh) return; // まだ大きさがない（アプリを開いた直後など）ときは合わせない（12/9 総点検：translate(NaN)）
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
      const j = OT.pose ? OT.pose.body() : 0; // 笑うと肩が小さくはずむ（src/pose.js）
      const sx = b.line ? 1 : 1 + (b.scaleX - 1) * k + j * 0.25; // 手と持ち物の行で切るときは横にのばさない（切れ目で横にずれない）
      h.el.style.transform = `scale(${sx.toFixed(5)},${(1 + (b.scaleY - 1) * k + j).toFixed(5)})`;
    }
  };

  return { el: stage, slots, holders, groups, view, fit, place, breathe, bake, dayAlpha };
};

// 差分（瞬き・表情）の1枚：入れ物の中に、昼と夜を1枚に焼いた canvas。出す・かくすは入れ物ごと
// 12/5 軽く：表情・瞬きは舞台が出てから読む（main.js）・服は着るときに読む（src/wardrobe.js）。点検（?check）の表情ははじめから
OT.part = (st, holder, f, kind = "face") => {
  const box = OT.el("div", "layer", holder.el);
  const [x, y, w, h] = f.anchor;
  st.place(box, [x - holder.anchor[0], y - holder.anchor[1], w, h]);
  box.bakeItem = st.bake.add({ parent: box, src: f.src, night: f.night && f.night.src, rim: f.rim, anchor: f.anchor, fill: true, person: true, back: f.back, backN: f.backN,
    kind, lazy: kind === "outfit" || !OT.CHECK });
  box.style.display = "none";
  return box;
};
