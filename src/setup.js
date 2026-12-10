// はじめて開いたとき：いつもの起きる・寝る時刻だけ聞く（12/2 しょーくん。ほかの時刻はあとで設定から）
// 関係は聞かない（12/2 8:10 しょーくん：使うほどに関係が育つ＝src/bond.js。最初は敬語の作業仲間）
// 部屋はうしろに見えたまま。終わったら閉じて、生活を始める
OT.setup = (root, cfg, done) => {
  const S = OT.lifeSettings;
  if (S.setup || OT.CHECK) return done();
  const name = cfg.name || "";
  const box = OT.el("div", "setup ui", root);
  root.classList.add("ui-setup"); // 時計と札は、はじめの画面のあいだ隠す（カードのロゴと重ならない）
  box.innerHTML = `
    <form class="setup-card">
      <div class="setup-logo">${OT.logo("small")}</div>
      <p class="setup-lead">${name}と、いっしょに過ごす前に</p>
      <fieldset class="setup-times"><legend>いつもの時刻</legend>
        <label><span>起きる</span><input type="time" name="wake" required></label>
        <label><span>寝る</span><input type="time" name="sleep" required></label>
      </fieldset>
      <p class="note">${name}は、この時刻に合わせて暮らします。ごはんや作業の時刻・休日は、あとで部屋をさわって出るメニューの「暮らし」から変えられます</p>
      <button type="submit" class="setup-go">はじめる</button>
    </form>`;
  const f = box.querySelector("form");
  f.wake.value = S.weekday.wake.padStart(5, "0");
  f.sleep.value = S.weekday.sleep.padStart(5, "0");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const fix = (v) => v.replace(/^0(\d):/, "$1:");
    // 起きる・寝る時刻は平日と休日の両方に。休日はいつもより1時間ゆっくり起きる
    const [h, m] = f.wake.value.split(":").map(Number);
    S.weekday.wake = fix(f.wake.value);
    S.holiday.wake = `${Math.min(23, h + 1)}:${String(m).padStart(2, "0")}`;
    S.weekday.sleep = S.holiday.sleep = fix(f.sleep.value);
    // 朝食は起きて30分あと（起きる時刻を変えたときだけ）
    const after = (hh, mm) => { const t = hh * 60 + mm + 30; return `${Math.floor(t / 60) % 24}:${String(t % 60).padStart(2, "0")}`; };
    S.weekday.breakfast = after(h, m);
    S.holiday.breakfast = after(Math.min(23, h + 1), m);
    S.setup = true;
    OT.saveLife();
    box.remove();
    root.classList.remove("ui-setup");
    done();
  });
};
