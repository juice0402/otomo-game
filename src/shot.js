// ストアのスクショの場面（12/11 出す準備・ios-kobo の scripts/shots.py が撮る）
// 撮る道具（navigator.webdriver のときだけ）が location.hash='shot=<名前>' → 点検の形（?check）で、決まったキャラ・時刻・季節・天気で開きなおす
// → 絵が出たら、板・大きい時計・字幕・タスクを決まった形に。保存はしない（撮るたびに新しい箱）・音・通知・評価のお願いもなし
// 字幕は台本の行をそのまま写す（作った文は出さない）
OT.SHOTS = {
  desk: { char: "ch01", at: "2026-10-20T15:10:00", season: "autumn", weather: "clear", say: "そっちは順調？ むりしてない？" },
  focus: { char: "ch03", at: "2026-12-15T16:20:00", season: "winter", weather: "clear", run: [18, 24], big: true },
  timer: { char: "ch02", at: "2026-11-12T19:10:00", season: "autumn", weather: "rain", run: [12, 8], open: "timer" },
  today: { char: "ch01", at: "2026-04-08T08:40:00", season: "spring", weather: "clear", open: "today",
    tasks: [["英単語を30こ", "", true], ["資料の見なおし", "10:00"], ["メールの返信", "13:30"], ["夜ごはんの買い物", "18:00"]] },
  snow: { char: "ch02", at: "2027-01-20T13:20:00", season: "winter", weather: "snow", say: "カフェオレ、いい感じにぬるくなってきた〜。" },
  night: { char: "ch03", at: "2026-12-03T21:00:00", season: "winter", weather: "clear", say: "……一緒に仕事してると、なんだか捗るんだよね。" },
};
OT.SHOT_WAIT = 1200; // 絵が出てから形を決めるまで（読みのこりの絵・字幕の出方を待つ）

{
  const go = () => {
    if (!navigator.webdriver || OT.SHOT) return;
    const m = /shot=([\w-]+)/.exec(location.hash), S = m && OT.SHOTS[m[1]];
    if (!S) return;
    const q = new URLSearchParams({ shot: m[1], char: S.char, at: S.at, season: S.season, weather: S.weather });
    if (S.wear) q.set("wear", S.wear);
    location.replace(`${location.pathname}?check&${q}`);
  };
  window.addEventListener("hashchange", go);
  go();
}

OT.shotRun = () => {
  const S = OT.SHOTS[OT.SHOT], D = OT.debug;
  if (!S || !D) return;
  OT.painted.then(() => setTimeout(() => {
    if (S.tasks) for (const [name, time, done] of S.tasks) { const t = D.tasks.add(name, time); if (done && t) D.tasks.toggle(t.id); }
    if (S.run) { // 集中を始めて、のこりを決まった時間に
      D.pomo.begin("focus");
      D.pomo.run.end = Date.now() + (S.run[0] * 60 + S.run[1]) * 1000 + 600;
      D.pomo.render();
    }
    setTimeout(() => {
      if (S.open) D.menu.open(S.open);
      if (S.big) D.ui.big(true);
      if (S.say) D.talk.show(S.say, 60000);
    }, S.run ? 1200 : 0); // 始めたら 0.9 秒で板が閉じるので、そのあとに
  }, OT.SHOT_WAIT));
};
