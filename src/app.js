// アプリのつなぎ（12/11 しょーくん：App Store に出す準備）。ios-kobo の包みが用意する関数があるときだけ動く（ブラウザでは何もしない）
// ・通知（window.APP_NOTIFY_SET(list)）：しょーくん「通知する・キャラの一言つき」。タイマーの区切りとタスクの時刻を、アプリを閉じていても知らせる
//   list＝[{ id, at（ms・壁の時計）, title, body }]。呼ぶたびに前の予約を全部入れかえる・空なら全部消す。
//   はじめて空でない list を送ったときに、包みが通知の許可を聞く。アプリが前にいるあいだは包みが出さない（中の鈴とひとことがあるので）
// ・画面を消さない（window.APP_KEEP_AWAKE(on)）：設定「画面を消さない」をアプリでも効かせる（アプリの中の wakeLock は当てにしない）
// ・評価のお願い（window.APP_REVIEW()）：集中を3回終えたとき1回だけ（Apple の正式な画面・ごほうびなし・包みが版ごとに1回にしぼる）
OT.app = {
  get notify() { return typeof window.APP_NOTIFY_SET === "function"; },
  get awake() { return typeof window.APP_KEEP_AWAKE === "function"; },
  keepAwake(on) { try { window.APP_KEEP_AWAKE(!!on); } catch (e) { /* 何もしない */ } },
};

OT.APP_NOTE = { turns: 4, hours: 48, max: 24, reviewAt: 3, reviewDelay: 6000 }; // 先の区切りは4つまで・タスクは48時間先まで・ぜんぶで24まで

OT.AppLink = class {
  constructor({ pomo, tasks, talk, presence, name }) {
    Object.assign(this, { pomo, tasks, talk, presence, name: name || "むかいの席" });
    this.timer = 0;
    if (OT.CHECK) return;
    if (OT.app.notify) {
      pomo.hooks.push((how) => how !== "tick" && this.later());
      tasks.hooks.push(() => this.later());
      OT.visHooks.push((hidden) => hidden && this.send()); // 裏に行く前に、いまの形で送りなおす
      this.later();
    }
    if (typeof window.APP_REVIEW === "function") pomo.hooks.push((how) => how === "focus_end" && this.review());
  }
  // 続けて変わることが多いので、少しまとめてから送る
  later() { clearTimeout(this.timer); this.timer = setTimeout(() => this.send(), 400); }
  send() {
    clearTimeout(this.timer);
    let list = [];
    if (OT.settings.notify !== false) { try { list = this.build(Date.now()); } catch (e) { console.error(e); } }
    try { window.APP_NOTIFY_SET(list); } catch (e) { /* 何もしない */ }
  }
  // キャラのひとこと（台本の when から）。話さない設定・いないときは、ふつうの文
  line(when, extra, plain, used) {
    if (this.talk.level()[0] === "off" || !this.presence.present) return plain;
    const c = this.talk.ctx(extra);
    let text = "";
    for (let i = 0; i < 6; i++) { // 1回に送る中で、同じ文が続かないように
      const L = this.talk.choose(when, extra);
      if (!L) break;
      text = L.text.replace(/\{(\w+)\}/g, (m, k) => (c[k] != null ? c[k] : "")).trim();
      if (!used.has(text)) break;
    }
    if (!text) return plain;
    used.add(text);
    return text;
  }
  build(now) {
    const out = [], used = new Set(), N = OT.APP_NOTE, title = this.presence.present ? this.name : "むかいの席";
    const r = this.pomo.run;
    if (r && r.left == null) { // 動いているタイマーだけ（止めているときは知らせない）
      const cfg = this.pomo.cfg;
      let phase = r.phase, n = r.n, at = r.end;
      for (let i = 0; i < N.turns && at > now; i++) {
        const end = phase === "focus";
        out.push({ id: `pomo-${i}`, at, title, body: end ? this.line("focus_end", {}, "集中の時間が終わりました。ひと息つきましょう。", used) : this.line("break_end", {}, "休憩の時間が終わりました。", used) });
        if (end) { n++; phase = n % cfg.every === 0 ? "long" : "short"; } else phase = "focus";
        at += cfg[phase] * 60000;
      }
    }
    for (const t of this.tasks.list) {
      if (t.done || t.told || !t.time || t.notify === false) continue;
      const [h, m] = t.time.split(":").map(Number);
      const d = new Date(`${t.day}T00:00:00`);
      d.setHours(h, m, 0, 0);
      const at = d.getTime();
      if (!(at > now) || at - now > N.hours * 3600000) continue;
      out.push({ id: `task-${t.id}`, at, title, body: this.line("task_soon", { task: t.name }, `${t.time} ・ ${t.name}`, used) });
    }
    return out.sort((a, b) => a.at - b.at).slice(0, N.max);
  }
  // 評価のお願い：集中を3回終えたとき（鈴とひとことのあと）。1回だけ
  review() {
    const s = OT.settings;
    if (s.reviewAsked) return;
    s.focusDone = (s.focusDone || 0) + 1;
    OT.saveSettings();
    if (s.focusDone < OT.APP_NOTE.reviewAt) return;
    clearTimeout(this.rv);
    this.rv = setTimeout(() => { // 裏にいたら、次に集中を終えたときに
      if (document.hidden || s.reviewAsked) return;
      s.reviewAsked = true;
      OT.saveSettings();
      try { window.APP_REVIEW(); } catch (e) { /* 何もしない */ }
    }, OT.APP_NOTE.reviewDelay);
  }
};
