// 設定の「生活」と「話す・音」のタブ（src/panel.js から呼ぶ）
// 生活：いまのようす・関係性（仕様書 §6・あとで変えられる）・平日と休日の7つの時刻（§4）・休みの曜日
// 話す・音：自分から話す頻度（12/2 しょーくん：最初は控えめ）・音を出す・3つの音量
OT.lifePanel = (panel, lifePane, talkPane) => {
  const { presence, talk, sound } = panel.more;
  const S = OT.lifeSettings;
  const name = (presence && presence.cfg.name) || "";
  const opts = (list, cur) => list.map(([k, label]) => `<option value="${k}"${k === cur ? " selected" : ""}>${label}</option>`).join("");
  lifePane.innerHTML = `
    <p class="now"><span>いまの${name}</span><b data-now></b></p>
    <label class="row"><span>${name}との関係</span><select data-rel>${opts(OT.RELATIONS, S.rel)}</select></label>
    <div class="seg" role="tablist"><button type="button" data-day="weekday">平日</button><button type="button" data-day="holiday">休日</button></div>
    <div class="times">${OT.RHYTHM_KEYS.map(([k, label]) => `<label class="row"><span>${label}</span><input type="time" data-t="${k}"></label>`).join("")}</div>
    <p class="note" data-hnote></p>
    <div class="row col"><span>休みの曜日</span><div class="days">${"日月火水木金土".split("").map((d, i) => `<label><input type="checkbox" data-off="${i}"><span>${d}</span></label>`).join("")}</div></div>
    <p class="note">${name}は、この時刻に合わせて暮らします（毎日すこしずれます）</p>`;
  const q = (s) => lifePane.querySelector(s);
  let day = "weekday";
  const changed = () => { OT.saveLife(); if (presence) presence.update(false); showNow(); };
  const showNow = () => { if (presence) q("[data-now]").textContent = presence.describe(); };
  const showDay = () => {
    lifePane.querySelectorAll("[data-day]").forEach((b) => b.classList.toggle("on", b.dataset.day === day));
    lifePane.querySelectorAll("[data-t]").forEach((inp) => {
      const v = S[day][inp.dataset.t];
      inp.value = v ? v.padStart(5, "0") : "";
    });
    q("[data-hnote]").textContent = day === "holiday" ? "作業開始・作業終了を空にすると、その日はお休みです" : "";
  };
  q("[data-rel]").addEventListener("change", (e) => { S.rel = e.target.value; changed(); });
  lifePane.querySelectorAll("[data-day]").forEach((b) => b.addEventListener("click", () => { day = b.dataset.day; showDay(); }));
  lifePane.querySelectorAll("[data-t]").forEach((inp) => inp.addEventListener("change", () => {
    const k = inp.dataset.t, need = k === "wake" || k === "sleep";
    if (!inp.value && need) { inp.value = (S[day][k] || "").padStart(5, "0"); return; } // 起床と就寝は空にできない
    S[day][k] = inp.value ? inp.value.replace(/^0(\d):/, "$1:") : null;
    changed();
  }));
  lifePane.querySelectorAll("[data-off]").forEach((c) => {
    c.checked = S.off_days.includes(+c.dataset.off);
    c.addEventListener("change", () => {
      S.off_days = [...lifePane.querySelectorAll("[data-off]")].filter((x) => x.checked).map((x) => +x.dataset.off);
      changed();
    });
  });
  showDay();

  talkPane.innerHTML = `
    <label class="row"><span>自分から話す</span><select data-talk>${opts(OT.TALK_LEVELS, OT.settings.talk || "calm")}</select></label>
    <p class="note">作業の区切り・休憩・タスクが終わったときは、「話さない」でなければ話します。集中のあいだは話しません</p>
    <label class="row"><span>音を出す</span><input type="checkbox" data-snd></label>
    <div class="row col"><span>BGM <small>（曲はこれから）</small></span><input type="range" min="0" max="1" step="0.05" data-v="bgm"></div>
    <div class="row col"><span>環境音 <small>（部屋・鳥）</small></span><input type="range" min="0" max="1" step="0.05" data-v="amb"></div>
    <div class="row col"><span>生活音 <small>（ページ・カップ・椅子）</small></span><input type="range" min="0" max="1" step="0.05" data-v="life"></div>`;
  const t = (s) => talkPane.querySelector(s);
  t("[data-talk]").addEventListener("change", (e) => { OT.settings.talk = e.target.value; OT.saveSettings(); if (talk) talk.restart(); });
  const snd = t("[data-snd]");
  snd.checked = !!OT.settings.sound;
  snd.addEventListener("change", () => { if (sound) sound.toggle(snd.checked); if (panel.more.onSound) panel.more.onSound(); });
  panel.syncSound = () => (snd.checked = !!OT.settings.sound);
  talkPane.querySelectorAll("[data-v]").forEach((r) => {
    r.value = OT.settings.vol ? OT.settings.vol[r.dataset.v] : 0.6;
    r.addEventListener("input", () => { OT.settings.vol[r.dataset.v] = +r.value; if (sound) sound.volume(); });
    r.addEventListener("change", () => OT.saveSettings());
  });
  panel.onChange = showNow;
  showNow();
};
