// 板の「暮らし」と、「設定」の話す・音（src/panel.js から呼ぶ・12/10 UI の刷新で板のタブに）
// 暮らし：いまのようす・関係（育つもの＝src/bond.js。段と呼び名だけ見せる・親密度の数は見せない）・平日と休日の7つの時刻（§4）・休みの曜日
// 話す・音：自分から話す頻度（12/2 しょーくん：最初は控えめ）・裏でも鳴らす。音を出す・3つの音量・BGM のリズムは板の上のチップ「音」「環境音」の札（pops）
OT.lifePanel = (panel, lifePane, talkPane, pops) => {
  const { presence, talk, sound, bond } = panel.more;
  const S = OT.lifeSettings;
  const name = (presence && presence.cfg.name) || "";
  const opts = (list, cur) => list.map(([k, label]) => `<option value="${k}"${k === cur ? " selected" : ""}>${label}</option>`).join("");
  // いっしょに過ごす人（12/3 しょーくん「設定でいつでも」）：絵がそろったキャラが2人以上のときだけ出す。関係・覚えている話はキャラごと（OT.ckey）。切りかえはページを読みなおす
  const chars = Object.entries(OT.CHARS || {});
  const who = chars.length > 1 ? `<h3 class="pane-head">いっしょに過ごす人</h3><div class="row col"><div class="seg" data-char>${chars.map(([k, c]) => `<button type="button" data-v="${k}"${k === OT.CHAR ? ' class="on"' : ""}>${c.name}</button>`).join("")}</div></div>
    <p class="note">関係や覚えている話は、それぞれの人ごとに育ちます</p>` : "";
  lifePane.innerHTML = `<div class="cascade">${who}` + `
    <h3 class="pane-head">${name}とのこと</h3>
    <p class="now"><span>いまの${name}</span><b data-now></b></p>
    <p class="now"><span>${name}との関係</span><b data-rel></b></p>
    <label class="row" data-name-row><span>呼び名</span><input type="text" maxlength="12" data-name placeholder="まだ聞かれていません" aria-label="呼び名"></label>
    <button type="button" class="tell" data-tell hidden>${name}に気持ちを伝える</button>
    <label class="row" data-wear-row hidden><span>お休みの日の服</span><select data-wear></select></label>
    <div class="row col" data-diary-row hidden><span>思い出の日</span><ul class="diary" data-diary></ul></div>
    </div><div class="cascade"><h3 class="pane-head">暮らしの時刻</h3>
    <div class="seg" role="tablist"><button type="button" data-day="weekday">平日</button><button type="button" data-day="holiday">休日</button></div>
    <div class="times">${OT.RHYTHM_KEYS.map(([k, label]) => `<label class="row"><span>${label}</span><input type="time" data-t="${k}"></label>`).join("")}</div>
    <p class="note" data-hnote></p>
    <div class="row col"><span>休みの曜日</span><div class="days">${"日月火水木金土".split("").map((d, i) => `<label><input type="checkbox" data-off="${i}"><span>${d}</span></label>`).join("")}</div></div>
    <p class="note">${name}は、この時刻に合わせて暮らします（毎日すこしずれます）</p></div>`;
  const q = (s) => lifePane.querySelector(s);
  const cs = q("[data-char]");
  if (cs) cs.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.dataset.v === OT.CHAR) return;
    OT.settings.char = b.dataset.v;
    OT.saveSettings();
    location.reload(); // 部屋も人も台本もちがうので、読みなおして作りなおす
  });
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
  // 関係：段と呼び名。呼び名は聞かれたあとなら変えられる。「このまま」を選んだあとは、ここから気持ちを伝えられる
  const showBond = () => {
    if (!bond) return;
    q("[data-rel]").textContent = bond.label();
    const nameIn = q("[data-name]");
    nameIn.disabled = !bond.s.asked;
    if (document.activeElement !== nameIn) nameIn.value = bond.name;
    q("[data-tell]").hidden = bond.s.offer !== "stay" || bond.stage === "lover";
    // 思い出の日（数ではなく日づけだけ。src/memory.js）
    const days = OT.memory ? OT.memory.diary() : [];
    q("[data-diary-row]").hidden = days.length < 2;
    q("[data-diary]").innerHTML = days.map(([d, label]) => `<li><b>${+d.slice(5, 7)}/${+d.slice(8)}</b>${label}</li>`).join("");
    // 好みの服（恋人になってから・昼の服がいつもの服のほかにあるときだけ。src/wardrobe.js）
    const W = OT.wardrobe, outs = W ? W.dayOutfits() : [];
    q("[data-wear-row]").hidden = !(outs.length && bond.stage === "lover");
    if (outs.length) q("[data-wear]").innerHTML = opts([["", "いつもの服"], ...outs.map((o) => [o.key, o.label])], W.pref.holiday || "");
  };
  q("[data-wear]").addEventListener("change", (e) => { if (OT.wardrobe) OT.wardrobe.setPref(e.target.value); });
  q("[data-name]").addEventListener("change", (e) => { const v = e.target.value.trim().slice(0, 12); if (v && bond) bond.setName(v); else showBond(); });
  q("[data-tell]").addEventListener("click", () => { panel.toggle(false); if (bond) bond.become("tell_yes"); });
  if (bond) bond.hooks.push(showBond);
  showBond();
  // ためし（設定の「ためし」）：関係を1日分ずつ進める・はじめにもどす
  const test = panel.q('[data-sec="test"]');
  if (bond && test) {
    const row = OT.el("div", "row col", test);
    row.innerHTML = `<span>関係のためし <b data-bt></b></span><div class="btns"><button type="button" data-bday>1日分ふやす</button><button type="button" data-breset>はじめにもどす</button></div>`;
    const bt = () => (row.querySelector("[data-bt]").textContent = `${bond.label()}・${bond.value}${bond.name ? "・" + bond.name : ""}`);
    row.querySelector("[data-bday]").addEventListener("click", () => { panel.toggle(false); bond.testDay(); });
    row.querySelector("[data-breset]").addEventListener("click", () => { bond.testReset(); bt(); });
    bond.hooks.push(bt);
    bt();
    // 思い出のひとこと（台本の読みあわせ）・服の切りかえ
    const mrow = OT.el("div", "row col", test);
    mrow.innerHTML = `<span>思い出と服のためし</span><div class="btns" data-mbtns><button type="button" data-mem>思い出のひとこと</button></div>`;
    mrow.querySelector("[data-mem]").addEventListener("click", () => { panel.toggle(false); if (OT.memory) OT.memory.testSay(); });
    const W = OT.wardrobe;
    if (W) for (const [k, label] of [["base", "いつもの服"], ...W.list().map((o) => [o.key, o.label])]) {
      const b = OT.el("button", "", mrow.querySelector("[data-mbtns]"));
      b.type = "button";
      b.textContent = label;
      b.addEventListener("click", () => { panel.toggle(false); W.test(k); });
    }
  }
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
    <h3 class="pane-head">話す</h3>
    <div class="seg" data-talk role="group" aria-label="自分から話す">${OT.TALK_LEVELS.map(([k, label]) => `<button type="button" data-v="${k}">${label}</button>`).join("")}</div>
    <p class="note">自分から話す回数です。作業の区切り・休憩・タスクが終わったときは、「話さない」でなければ話します。集中のあいだは話しません</p>
    <h3 class="pane-head">音</h3>
    <label class="row"><span>裏でも BGM を鳴らす</span><input type="checkbox" data-bgm="bgmBack"></label>
    <p class="note">ほかのアプリを使っているあいだも BGM だけ鳴ります（環境音と生活音は止まります）。音の大きさは、上の「音」「環境音」から</p>`;
  pops.snd.innerHTML = `
    <label class="row"><span>音を出す</span><input type="checkbox" data-snd></label>
    <div class="row col"><span>BGM <small>昼はピアノ・夜はエレピ</small></span><input type="range" min="0" max="1" step="0.05" data-v="bgm" aria-label="BGM の大きさ"></div>
    <label class="row"><span>リズム</span><input type="checkbox" data-bgm="bgmRhythm"></label>`;
  pops.amb.innerHTML = `
    <div class="row col"><span>環境音 <small>部屋・鳥・雨</small></span><input type="range" min="0" max="1" step="0.05" data-v="amb" aria-label="環境音の大きさ"></div>
    <div class="row col"><span>生活音 <small>${OT.LIFE && OT.LIFE.hand === "pen" ? "ペン" : OT.LIFE && OT.LIFE.hand === "keys" ? "キーボード" : "ページ"}・カップ・椅子</small></span><input type="range" min="0" max="1" step="0.05" data-v="life" aria-label="生活音の大きさ"></div>`; // クレジットは設定のいちばん下（src/panel.js の about・12/7）
  const all = [talkPane, pops.snd, pops.amb];
  const each = (sel, f) => all.forEach((r) => r.querySelectorAll(sel).forEach(f));
  const ts = talkPane.querySelector("[data-talk]");
  const showTalk = () => ts.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.v === (OT.settings.talk || "calm")));
  ts.addEventListener("click", (e) => { const b = e.target.closest("button"); if (!b) return; OT.settings.talk = b.dataset.v; OT.saveSettings(); showTalk(); if (talk) talk.restart(); });
  showTalk();
  const snd = pops.snd.querySelector("[data-snd]");
  const showSnd = () => { snd.checked = !!OT.settings.sound; if (panel.sndChip) panel.sndChip.setIcon(OT.settings.sound ? "sound" : "mute"); };
  snd.addEventListener("change", () => { if (sound) sound.toggle(snd.checked); showSnd(); if (panel.more.onSound) panel.more.onSound(); });
  panel.syncSound = showSnd;
  showSnd();
  // BGM のリズム（はじめはオフ）と、裏でも鳴らすか（はじめはオン）。src/bgm.js
  each("[data-bgm]", (c) => {
    c.checked = !!OT.settings[c.dataset.bgm];
    c.addEventListener("change", () => { OT.settings[c.dataset.bgm] = c.checked; OT.saveSettings(); if (sound && sound.bgm) sound.bgm.setting(); });
  });
  each("[data-v]", (r) => {
    if (r.type !== "range") return;
    r.value = OT.settings.vol ? OT.settings.vol[r.dataset.v] : 0.6;
    r.addEventListener("input", () => { OT.settings.vol[r.dataset.v] = +r.value; if (sound) sound.volume(); });
    r.addEventListener("change", () => OT.saveSettings());
  });
  panel.onChange = showNow;
  showNow();
};
