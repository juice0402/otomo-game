// はじめて開いたとき：いつもの起きる・寝る時刻だけ聞く（12/2 しょーくん。ほかの時刻はあとで設定から）
// 関係は聞かない（12/2 8:10 しょーくん：使うほどに関係が育つ＝src/bond.js。最初は敬語の作業仲間）
// 部屋はうしろに見えたまま。終わったら閉じて、生活を始める
// 起きる・寝る時刻から、その日のほかの時刻を決める（12/15 しょーくん「バランスが良くなるように」）
// はじめの時刻（OT.RHYTHM）の「起きてから何分あとか」を、起きている長さに合わせてのばし縮みし、15分にそろえる。
// 朝食だけは起きて30分あと。起床 7:00・就寝 23:30 なら、はじめの時刻とまったく同じ。夜中をまたいでも順番は同じ
// （前は昼すぎに起きる人だと作業開始・昼食が寝る時刻のあと＝その日の予定から消えていた）。late＝起きるのをおそくする分
OT.rhythmFit = (base, wake, sleep, late = 0) => {
  const min = (v) => { const [h, m] = String(v).split(":").map(Number); return h * 60 + m; };
  const hm = (t) => { t = ((Math.round(t) % 1440) + 1440) % 1440; return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`; };
  const W = min(wake) + late, S0 = min(sleep), bw = min(base.wake);
  let S = S0;
  while (S <= W) S += 1440;
  const span = S - W >= 360 ? S - W : 960; // 起きている時間がおかしいときは 16 時間（src/life.js と同じ）
  let bs = min(base.sleep);
  while (bs <= bw) bs += 1440;
  const k = span / (bs - bw), out = { wake: hm(W), sleep: hm(S0) };
  let last = W + 30;
  out.breakfast = hm(last);
  for (const key of ["work_start", "lunch", "work_end", "dinner"]) {
    if (base[key] == null) { out[key] = null; continue; }
    let b = min(base[key]);
    while (b < bw) b += 1440;
    const t = Math.max(last + 15, Math.min(W + span - 60, Math.round((W + (b - bw) * k) / 15) * 15)); // 時計で 15 分ごと
    out[key] = hm(t);
    last = t;
  }
  return out;
};

OT.setup = (root, cfg, done) => {
  const S = OT.lifeSettings;
  if (S.setup || OT.CHECK) return done();
  const name = cfg.name || "";
  const box = OT.el("div", "setup ui", root);
  root.classList.add("ui-setup"); // 時計と札は、はじめの画面のあいだ隠す（カードのロゴと重ならない）
  box.innerHTML = `
    <form class="setup-card">
      <div class="setup-logo">${OT.logo("small")}</div>
      <p class="setup-lead">いつもの時刻を教えてください</p>
      <fieldset class="setup-times"><legend class="sr">いつもの時刻</legend>
        <label><span>起きる</span><input type="time" name="wake" required></label>
        <label><span>寝る</span><input type="time" name="sleep" required></label>
      </fieldset>
      <p class="note">あとで「暮らし」から変えられます</p>
      <button type="submit" class="setup-go">はじめる</button>
    </form>`;
  const f = box.querySelector("form");
  f.wake.value = S.weekday.wake.padStart(5, "0");
  f.sleep.value = S.weekday.sleep.padStart(5, "0");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    Object.assign(S.weekday, OT.rhythmFit(OT.RHYTHM.weekday, f.wake.value, f.sleep.value, 0));
    Object.assign(S.holiday, OT.rhythmFit(OT.RHYTHM.holiday, f.wake.value, f.sleep.value, 60)); // 休日は1時間ゆっくり起きる
    S.setup = true;
    OT.saveLife();
    box.remove();
    root.classList.remove("ui-setup");
    done();
  });
};
