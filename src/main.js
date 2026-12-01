// はじまり：舞台・粒・時間帯・時計・設定をつなぐ（中身はデータ OT.SCENE から）
OT.start = () => {
  const root = document.getElementById("app");
  const scene = OT.SCENE;
  const st = OT.buildStage(root, scene);
  OT.bake = st.bake;

  const fx = [];
  if (scene.fx.petals) fx.push(new OT.Petals(st.slots[scene.fx.petals.slot], scene.fx.petals));
  if (scene.fx.steam) fx.push(new OT.Steam(st.slots[scene.fx.steam.slot], scene.fx.steam));

  const blink = scene.blink ? new OT.Blink(st, scene.blink) : null;
  if (blink) OT.visHooks.push((hidden) => (hidden ? blink.stop() : blink.schedule()));

  const face = scene.face ? new OT.Face(st, scene.face, blink) : null;
  if (face) OT.visHooks.push((hidden) => hidden && face.back());

  st.bake.load(); // 絵を読む（瞬き・表情の差分も足したあと）
  const daylight = new OT.Daylight(st);
  const clock = new OT.Clock(root);
  const panel = new OT.Panel(root, daylight, clock, face);

  // ようすを見る（設定を開いているときだけ表示）
  let frames = 0, since = performance.now();
  const loop = OT.loop((dt) => {
    st.breathe(dt);
    for (const f of fx) f.step(dt);
    frames++;
    const now = performance.now();
    if (now - since > 1000) {
      const mem = performance.memory ? ` ・ メモリ ${(performance.memory.usedJSHeapSize / 1048576).toFixed(0)}MB` : "";
      panel.meter(`粒 ${OT.fxFps()}fps 目標 → ${(frames * 1000 / (now - since)).toFixed(0)}fps${mem}`);
      frames = 0; since = now;
    }
  }, OT.fxFps);

  OT.onFit = (view) => fx.forEach((f) => f.resize(view.scale));
  st.fit();
  window.addEventListener("resize", () => st.fit());
  daylight.start();
  clock.start();
  if (!document.hidden) { loop.start(); if (blink) blink.schedule(); }
  OT.debug = { st, fx, blink, face, daylight, clock, panel };
};

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", OT.start);
else OT.start();
