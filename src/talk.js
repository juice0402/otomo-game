// セリフ：前もって作った台本（chars/<キャラ>/lines.json）から、いまの状況に合うものを抽選して字幕で出す（声はなし・仕様書 §19）
// 12/2 しょーくん：自分から話す頻度は設定で選べる（たくさん・ふつう・控えめ・話さない）・最初は控えめ
// ・きっかけ（作業の区切り・休憩・タスク完了・出かける・戻る・おかえり）では、話さない以外は話す
// ・集中中（ポモドーロ）は話さない。同じセリフはしばらく出さない。返事はいらない
// ・話すときだけ口の絵を少し動かす（src/face.js の talk）
// ・関係（段）と呼び名と親密度は src/bond.js。段の出来事・記念日のセリフは、話さないの設定でも言う（force）
// 台本の形は docs/lines.md（12/2〜 Claude が書く）。思い出の話（when＝memory）は src/memory.js・行の face で表情を選ぶ
const LINES_KEY = "otomo.lines.v1"; // 最近出したセリフ（端末の中だけ）
const FOCUS_OK = ["focus_start"]; // 集中中でも言うもの（始めた直後のひとことだけ）

OT.timeBand = (h = OT.nowHours()) => (h >= 5 && h < 10 ? "morning" : h >= 10 && h < 17 ? "day" : h >= 17 && h < 20 ? "evening" : "night");

OT.Talk = class {
  constructor(face, data, presence, scene) {
    this.face = face;
    this.lines = (data && data.lines) || [];
    this.recentHours = (data && data.recent_hours) || 6;
    this.presence = presence;
    this.scene = scene;
    this.box = OT.el("div", "say", document.getElementById("app"));
    this.text = OT.el("p", "say-text", this.box);
    this.box.hidden = true;
    this.timer = 0;
    this.hideTimer = 0;
    this.due = 0;
    this.left = 0;
    this.seen = OT.pick(OT.load(OT.ckey(LINES_KEY), {}), Number.isFinite); // 12/14 こわれた保存で止まらない（Codex の報告 art-irai#842 の 1）：時刻の数だけ残す
    presence.hooks.push((cur, prev, how) => {
      if (how === "leave") return this.say("leave", { away: cur.away });
      if (how === "return") return this.say("return", { away: prev && prev.away });
      return 0;
    });
    // 1時間より長くはなれて戻ったとき。1日半より長いと「久しぶり」（喜んで迎えるだけ・責めない＝12/2 しょーくん）
    OT.onGreet = (away) => away >= 60 * 60000 && (away >= 36 * 3600000 && this.say("greet_long") > 0 || this.say("greet") > 0);
    OT.visHooks.push((hidden) => (hidden ? this.pause() : this.resume()));
    if (!document.hidden) this.resume();
  }
  level() { return OT.TALK_LEVELS.find((x) => x[0] === OT.settings.talk) || OT.TALK_LEVELS.find((x) => x[0] === "calm"); }
  ctx(extra) {
    const s = this.presence.cur || {};
    return {
      rel: OT.bond ? OT.bond.stage : "work", // 関係の段（work＝作業仲間・friend＝友だち・best＝親友）
      name: OT.bond ? OT.bond.name : "",
      time: OT.timeBand(),
      season: OT.world ? OT.world.season : this.scene.season, // 季節・天気（src/world.js）
      weather: OT.world ? OT.world.kind : "clear", // clear・cloudy・rain・snow
      kind: s.kind, act: s.act,
      bond: OT.bond ? OT.bond.value : 0,
      wear: OT.wardrobe ? OT.wardrobe.now : "base", // いま着ている服（src/wardrobe.js）
      ...extra,
    };
  }
  match(L, when, c) {
    if (L.when !== when) return false;
    if (!c.name && L.text.includes("{name}")) return false; // 呼び名を聞くまでは、名前を呼ぶ行は出さない
    for (const k of ["rel", "time", "season", "weather", "was", "kind", "act", "away", "anniv", "mem", "wear"]) {
      if (Array.isArray(L[k]) && L[k].length && !L[k].includes(c[k])) return false;
    }
    if (Array.isArray(L.bond) && (c.bond < L.bond[0] || c.bond > L.bond[1])) return false;
    return true;
  }
  choose(when, extra) {
    const c = this.ctx(extra);
    const all = this.lines.filter((L) => this.match(L, when, c));
    if (!all.length) return null;
    const cut = Date.now() - this.recentHours * 3600000;
    const fresh = all.filter((L) => !(this.seen[L.id] > cut));
    if (!fresh.length) return all.reduce((a, b) => ((this.seen[a.id] || 0) <= (this.seen[b.id] || 0) ? a : b)); // みんな最近なら、いちばん前に出したもの
    const r = Math.random;
    return fresh[+OT.pickWeighted(r, Object.fromEntries(fresh.map((L, i) => [i, L.weight || 1])))];
  }
  // 言う。言えたら字幕を出しておく ms を返す（言わなかったら 0）
  say(when, extra = {}, force) {
    if (OT.CHECK || document.hidden || !OT.lifeSettings.setup) return 0; // はじめの設定が終わるまでは話さない
    if (!force && this.level()[0] === "off") return 0;
    if (!this.presence.present) return 0;
    if (OT.pomo && OT.pomo.focusing() && !FOCUS_OK.includes(when)) return 0;
    const L = this.choose(when, extra);
    if (!L) return 0;
    const c = this.ctx(extra);
    const text = L.text.replace(/\{(\w+)\}/g, (m, k) => (c[k] != null ? c[k] : ""));
    this.seen[L.id] = Date.now();
    const cut = Date.now() - 7 * 86400000;
    for (const k of Object.keys(this.seen)) if (this.seen[k] < cut) delete this.seen[k];
    try { localStorage.setItem(OT.ckey(LINES_KEY), JSON.stringify(this.seen)); } catch (e) { /* 何もしない */ }
    const ms = OT.clamp(2400 + text.length * 110, 3500, 8000);
    this.show(text, ms);
    if (this.face) this.face.talk(OT.clamp(text.length * 90, 900, 2400), L.face); // 行に表情があればその表情（なければ段で選ぶ）
    if ((when === "greet" || when === "greet_long") && OT.memory) OT.memory.afterGreet(); // 少しして思い出のひとこと
    if (when !== "idle") this.arm(this.pick()); // 話したばかりなので、ひとことの方は数えなおす
    return ms;
  }
  // キャラがいないときのお知らせ（字幕だけ・口は動かない）
  notice(text) {
    if (OT.CHECK || document.hidden) return 0;
    this.show(text, 7000);
    return 7000;
  }
  show(text, ms) {
    clearTimeout(this.hideTimer);
    this.text.textContent = text;
    this.box.hidden = false;
    this.box.style.opacity = "0";
    if (this.tw) this.tw.cancel(); // 前の字幕の消え方が、新しい字幕を消さないように（12/9 総点検）
    this.tw = OT.tween(0.5, (k) => (this.box.style.opacity = String(k)));
    this.hideTimer = setTimeout(() => {
      if (this.tw) this.tw.cancel();
      this.tw = OT.tween(0.8, (k) => (this.box.style.opacity = String(1 - k)), () => (this.box.hidden = true));
    }, ms);
  }
  // 自分からのひとこと（頻度は設定）
  pick() {
    const r = this.level()[2];
    return r ? (r[0] + Math.random() * (r[1] - r[0])) * 60000 : 0;
  }
  arm(ms) {
    clearTimeout(this.timer);
    if (!ms) { this.due = 0; return; }
    this.due = Date.now() + ms;
    this.timer = setTimeout(() => this.fire(), ms);
  }
  fire() {
    if (this.face && this.face.busy) return this.arm(30000); // 目線の最中なら少しあとに
    if ((OT.pomo && OT.pomo.focusing()) || !this.presence.present) return this.arm(this.pick());
    if (!(OT.memory && OT.memory.idle())) this.say("idle"); // ときどき思い出の話（src/memory.js）
    this.arm(this.pick());
  }
  pause() {
    clearTimeout(this.timer);
    this.left = this.due ? Math.max(0, this.due - Date.now()) : 0;
  }
  resume() { this.arm(this.left || this.pick()); }
  restart() { this.left = 0; this.arm(this.pick()); } // 頻度を変えたとき
  minutesLeft() { return this.due ? Math.max(0, (this.due - Date.now()) / 60000) : null; }
};
