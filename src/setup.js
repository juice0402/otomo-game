// はじめて開いたとき：関係性と、いつもの起きる・寝る時刻だけ聞く（12/2 しょーくん。ほかの時刻はあとで設定から）
// 部屋はうしろに見えたまま。終わったら閉じて、生活を始める
OT.setup = (root, cfg, done) => {
  const S = OT.lifeSettings;
  if (S.setup || OT.CHECK) return done();
  const name = cfg.name || "";
  const box = OT.el("div", "setup", root);
  const opts = OT.RELATIONS.map(([k, label]) => `<label class="pick"><input type="radio" name="rel" value="${k}"${k === S.rel ? " checked" : ""}><span>${label}</span></label>`).join("");
  box.innerHTML = `
    <form class="setup-card">
      <p class="setup-lead">${name}と、いっしょに過ごす前に</p>
      <fieldset><legend>${name}とは、どんな関係？</legend><div class="picks">${opts}</div></fieldset>
      <fieldset class="setup-times"><legend>いつもの時刻</legend>
        <label><span>起きる</span><input type="time" name="wake" required></label>
        <label><span>寝る</span><input type="time" name="sleep" required></label>
      </fieldset>
      <p class="note">${name}は、この時刻に合わせて暮らします。ごはんや作業の時刻・休日は、あとで設定（右下）から変えられます</p>
      <button type="submit" class="setup-go">はじめる</button>
    </form>`;
  const f = box.querySelector("form");
  f.wake.value = S.weekday.wake.padStart(5, "0");
  f.sleep.value = S.weekday.sleep.padStart(5, "0");
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    const fix = (v) => v.replace(/^0(\d):/, "$1:");
    S.rel = (f.querySelector("input[name=rel]:checked") || {}).value || "friend";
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
    done();
  });
};
