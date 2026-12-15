// はじまり：舞台・粒・時間帯・時計・生活・セリフ・音・ポモドーロ・タスク・設定をつなぐ（中身はデータ OT.SCENE・OT.LIFE・OT.LINES から）
// キャラ（12/3 しょーくん「設定でいつでも」）：OT.CHARS（絵がそろったキャラだけ・build.mjs）から、設定の char のキャラ。切りかえは設定から（ページを読みなおす）
// 12/5 軽く：キャラのデータ（場面・生活・台本）は assets/char-<キャラ>.js に分けてあり、選んだキャラのぶんだけ読む（OT.boot）
{
  const ids = Object.keys(OT.CHARS);
  const qc = new URLSearchParams(location.search).get("char"); // 点検の道具は ?char=ch02（設定は変えない）
  OT.CHAR = OT.CHARS[qc] ? qc : OT.CHARS[OT.settings.char] ? OT.settings.char : ids[0];
}
OT.start = () => {
  const root = document.getElementById("app");
  const scene = OT.SCENE;
  const st = OT.buildStage(root, scene);
  OT.bake = st.bake;

  // 季節と天気（src/world.js）：絵を読む前に決める（はじめから季節の絵を読む）
  const world = new OT.World(scene);
  st.bake.world({ season: world.season, cloud: world.v.cloud, cover: world.v.cover });
  const W = scene.world || {};

  const fx = [];
  if (scene.fx.petals) fx.push(new OT.Petals(st.slots[scene.fx.petals.slot], scene.fx.petals, W.petals)); // 春は花びら・秋は落ち葉
  if (W.precip) fx.push(new OT.Precip(st.slots[W.precip.slot], W.precip)); // 雨・雪・ガラスの水滴（src/rain.js）
  if (scene.fx.steam) fx.push(new OT.Steam(st.slots[scene.fx.steam.slot], scene.fx.steam));
  for (const sun of scene.fx.suns || []) fx.push(new OT.Sun(st.slots[sun.slot], sun)); // 陽だまりのゆれ（机・壁・本棚・ブランケット。src/light.js）
  if (scene.fx.motes) fx.push(new OT.Motes(st.slots[scene.fx.motes.slot], scene.fx.motes)); // 空気の粒
  if (scene.fx.outMotes) fx.push(new OT.Motes(st.slots[scene.fx.outMotes.slot], scene.fx.outMotes)); // 窓の外の光の玉（部屋より強め）
  if (scene.fx.trees) fx.push(new OT.Trees(st.slots[scene.fx.trees.slot], scene.fx.trees, st.bake)); // 窓の外の木のゆれ（src/trees.js）

  const blink = scene.blink ? new OT.Blink(st, scene.blink) : null;
  if (blink) OT.visHooks.push((hidden) => (hidden ? blink.stop() : blink.schedule()));

  const face = scene.face ? new OT.Face(st, scene.face, blink) : null;
  if (face) OT.visHooks.push((hidden) => hidden && face.back());
  let gaze = null; // 自分からこっちを見る（下で、色を決めてから作る）
  // 服（夜の部屋着・季節の服・好みの服。src/wardrobe.js）。絵を読む前に重ねる
  const wardrobe = scene.outfits && Object.keys(scene.outfits.list).length ? new OT.Wardrobe(st, scene.outfits) : null;
  if (wardrobe && face) wardrobe.hooks.push((k) => face.prepare(k));
  if (wardrobe && blink) wardrobe.hooks.push((k) => blink.prepare(k, st.bake));
  // 顔・髪・首の動き（src/motion.js）：服・顔の差分を重ねたあとに作る。点検（?check）では止める（同じ所で撮りくらべるため・OT.motionOff）
  // 12/9 しょーくん「髪の毛や輪郭は動かすのをあきらめて服別に1枚絵にしよ」：首のかたむき・髪のゆれ・しぐさ（頭の上下）は止める。
  // 動くのは目と口（まばたき・目線・表情）と呼吸だけ。もどすときは HEAD_MOTION を true に
  const HEAD_MOTION = false;
  if (scene.motion && HEAD_MOTION) OT.pose = new OT.Pose(scene.motion.pose); // しぐさ（src/pose.js）：頭の動きが出ているときだけ
  const motion = scene.motion && HEAD_MOTION ? new OT.Motion(st, scene.motion, wardrobe) : null;
  if (OT.CHECK) OT.motionOff = true;

  // 生活のしん：生活リズム → いる・いない → セリフ・音・ポモドーロ・タスク（中身はデータ OT.LIFE と OT.LINES）
  const lifeCfg = OT.LIFE;
  const life = new OT.Life(lifeCfg, scene.character || scene.id);
  if (wardrobe) wardrobe.prepare(life); // はじめに着る服を決める（その服だけ読む）

  // 12/5 軽く：舞台は全部の絵を焼き終わってから出す（1枚ずつ出てこない）。表情・瞬きの差分はそのあとで読む
  if (!OT.CHECK) {
    st.el.classList.add("wait");
    const show = () => st.el.classList.remove("wait");
    OT.painted.then(show);
    setTimeout(show, 8000); // 読めない絵があっても出す
  }
  OT.afterPaint(() => st.bake.items.filter((it) => it.kind === "face").forEach((it) => st.bake.need(it)));
  st.bake.load(); // 絵を読む（いま要る絵だけ。src/bake.js の fill）
  const daylight = new OT.Daylight(st);
  const clock = new OT.Clock(root);
  const pomo = new OT.Pomodoro(clock); // presence より先（裏からもどったとき、区切りを先に進める）
  const steam = fx.find((f) => f instanceof OT.Steam);
  const presence = (OT.presence = new OT.Presence({ st, life, cfg: lifeCfg, clock, daylight, steam }));
  const bond = new OT.Bond({ ...lifeCfg.bond, who: lifeCfg.name }, root); // 関係が育つ（段・呼び名・記念日）
  const talk = new OT.Talk(face, OT.LINES, presence, scene);
  bond.attach(talk, presence);
  if (wardrobe) wardrobe.follow(life, presence); // 席をはずしたあいだに着がえる（季節の服は OT.world の季節）
  const sound = (OT.sound = new OT.Sound());
  sound.follow(presence, lifeCfg);
  // 天気が変わったとき：ひとこと（降りだした・やんだ）と音
  world.hooks.push((what, now, was) => {
    if (what === "weather" && presence.present && !(presence.cur && presence.cur.away) && !pomo.focusing()) talk.say("weather", { weather: now, was });
    sound.weather();
  });
  const thunder = new OT.Thunder(st, scene, { sound, talk, presence, motion }); // 雷（src/thunder.js・12/7）：雨の日のときどき・窓の外がピカッ
  const bgm = new OT.Bgm(sound, daylight, pomo); // BGM（ポモドーロの波・昼夜でまぜる。src/bgm.js）
  if (OT.settings.sound) sound.sync(document.hidden); // 音を入れたまま開きなおしたとき（キャラを変えたときも）：鳴らせる所（アプリなど）ならすぐ・だめなら、さわったとき（src/sound.js の kick）
  const tasks = new OT.Tasks();
  const memory = new OT.Memory(lifeCfg.memory, life); // 覚えている話（src/memory.js）
  memory.attach(talk, bond, tasks);
  // 12/10 UI の刷新：板（右の1枚と縦のメニュー・src/ui-panel.js）・タイマーと集中の1行（src/ui-timer.js）・今日のこと（src/board.js）・暮らしと設定（src/panel.js）・画面のようす（src/ui.js）
  const menu = new OT.Menu(root, clock);
  const ui = new OT.UI(root, { scene, presence, pomo, clock, menu });
  const board = new OT.Board(menu, tasks);
  const panel = new OT.Panel(menu, daylight, clock, face, { presence, talk, sound, bond });
  ui.timer = new OT.Timer(menu, pomo, tasks, clock, ui);
  ui.renderSky();
  // ポモドーロ：区切りで鈴・ひとこと。集中が終わったら生活を見なおす（寝る時刻をすぎていたら、ここで寝る）
  pomo.hooks.push((how) => {
    if (how === "tick") return;
    if (how === "focus_end" || how === "break_end") sound.chime();
    if (how === "focus_end" || how === "focus_end_quiet") { bond.gain("focus"); memory.focus(); }
    presence.update(false);
    if (how === "start") talk.say("focus_start");
    if ((how === "focus_end" || how === "break_end") && presence.present && !(presence.cur && presence.cur.away)) { // 出かけるときは、そのひとことだけ
      if (!(how === "focus_end" && memory.milestone("focus"))) talk.say(how); // 10回目などは、思い出のひとことで
    }
  });
  tasks.hooks.push((how, t) => {
    if (how === "soon" && !talk.say("task_soon", { task: t.name })) talk.notice(`${t.time} ・ ${t.name}`);
    if (how === "done" || how === "all_done") {
      memory.task(t);
      if (how === "all_done") memory.all();
      if (how === "all_done" || !memory.milestone("task")) talk.say(how);
      bond.gain("task");
    }
  });

  OT.appLink = new OT.AppLink({ pomo, tasks, talk, presence, name: lifeCfg.name }); // アプリのつなぎ：通知・評価のお願い（src/app.js・包みの関数があるときだけ）

  // ようすを見る（設定を開いているときだけ表示）
  let frames = 0, since = performance.now();
  const loop = OT.loop((dt) => {
    if (presence.present) { st.breathe(dt); if (motion) motion.step(dt); } // いないあいだは呼吸も動きも止める
    OT.stepTweens(dt);
    OT.wind.step(dt); // 花びら・陽だまり・空気の粒が同じ風で動く
    thunder.step(dt);
    for (const f of fx) f.step(dt);
    frames++;
    const now = performance.now();
    if (now - since > 1000) {
      const mem = performance.memory ? ` ・ メモリ ${(performance.memory.usedJSHeapSize / 1048576).toFixed(0)}MB` : "";
      const next = gaze ? ` ・ 次にこっちを見るまで 約${Math.ceil(gaze.minutesLeft())}分` : "";
      const say = talk.minutesLeft() != null ? ` ・ 次のひとことまで 約${Math.ceil(talk.minutesLeft())}分` : "";
      panel.meter(`粒 ${OT.fxFps()}fps 目標 → ${(frames * 1000 / (now - since)).toFixed(0)}fps${mem}${next}${say}`);
      frames = 0; since = now;
    }
  }, OT.fxFps);

  OT.onFit = (view) => fx.forEach((f) => f.resize(view.scale));
  st.fit();
  // 大きさが変わったら1こまにまとめて合わせる。回したあとは iOS の大きさが遅れて変わるので、少しあとにもう一度（12/9 総点検）
  let fitRaf = 0;
  const refit = () => { cancelAnimationFrame(fitRaf); fitRaf = requestAnimationFrame(() => st.fit()); };
  window.addEventListener("resize", refit);
  window.addEventListener("orientationchange", () => { refit(); setTimeout(refit, 250); });
  // 裏からもどったときも合わせなおす（12/15：裏にいるあいだに向きや窓の大きさが変わり、WebKit がもどったあとで大きさを伝えることがある）
  const back = () => { refit(); setTimeout(refit, 300); };
  OT.visHooks.push((hidden) => { if (!hidden) back(); });
  window.addEventListener("pageshow", back);
  daylight.start();
  clock.start();
  pomo.wake();
  tasks.start();
  OT.setup(root, lifeCfg, () => { presence.start(true); bond.start(); }); // はじめて開いたときは、関係性と起きる・寝る時刻を聞いてから
  if (!document.hidden) { loop.start(); if (blink) blink.schedule(); }
  if (face && scene.gaze) gaze = new OT.Gaze(face, scene.gaze, st.bake); // 戻ってきたときは焼き終わりを待つ
  OT.debug = { world, st, fx, blink, face, gaze, daylight, clock, menu, ui, panel, life, presence, talk, bond, sound, bgm, pomo, tasks, board, memory, wardrobe, motion, thunder };
  if (OT.SHOT) OT.shotRun(); // ストアのスクショの場面（src/shot.js）
};

OT.boot = () => {
  if (!OT.booted) { OT.booted = true; OT.splash(document.getElementById("app")); } // はじまりのロゴ（src/logo.js・絵を読むあいだ）
  const C = OT.CHARS[OT.CHAR];
  const go = () => {
    OT.SCENE = C.data.scene; OT.LIFE = C.data.life; OT.LINES = C.data.lines;
    OT.start();
  };
  if (C.data) return go();
  const s = document.createElement("script");
  s.src = C.src;
  s.onload = go;
  s.onerror = () => { s.remove(); setTimeout(OT.boot, 2000); }; // 読めなかったら、少しして読みなおす
  document.head.appendChild(s);
};
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", OT.boot);
else OT.boot();
