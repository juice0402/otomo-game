// セリフ：前もって作った台本（chars/<キャラ>/lines.json）から、いまの状況に合うものを抽選して字幕で出す（声はなし・仕様書 §19）
// 12/2 しょーくん：自分から話す頻度は設定で選べる（たくさん・ふつう・控えめ・話さない）・最初は控えめ
// ・きっかけ（作業の区切り・休憩・タスク完了・出かける・戻る・おかえり）では、話さない以外は話す
// ・集中中（ポモドーロ）は話さない。同じセリフはしばらく出さない。返事はいらない
// ・話すときだけ口の絵を少し動かす（src/face.js の talk）
// 台本の形は docs/lines.md（ChatGPT が書く）
const LINES_KEY = "otomo.lines.v1"; // 最近出したセリフ（端末の中だけ）
const BOND_KEY = "otomo.bond.v1"; // 親密度の入れ物（増え方は未決定＝仕様書 §19。いまは 0 のまま）
const FOCUS_OK = ["focus_start"]; // 集中中でも言うもの（始めた直後のひとことだけ）

OT.bond = (() => {
  try { return Object.assign({ value: 0 }, JSON.parse(localStorage.getItem(BOND_KEY) || "{}")); } catch (e) { return { value: 0 }; }
})();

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
    try { this.seen = JSON.parse(localStorage.getItem(LINES_KEY) || "{}"); } catch (e) { this.seen = {}; }
    presence.hooks.push((cur, prev, how) => {
      if (how === "leave") return this.say("leave", { away: cur.away });
      if (how === "return") return this.say("return", { away: prev && prev.away });
      return 0;
    });
    OT.onGreet = (away) => away >= 60 * 60000 && this.say("greet") > 0; // 1時間より長くはなれて戻ったとき
    OT.visHooks.push((hidden) => (hidden ? this.pause() : this.resume()));
    if (!document.hidden) this.resume();
  }
  level() { return OT.TALK_LEVELS.find((x) => x[0] === OT.settings.talk) || OT.TALK_LEVELS.find((x) => x[0] === "calm"); }
  ctx(extra) {
    const s = this.presence.cur || {};
    return {
      rel: OT.lifeSettings.rel,
      time: OT.timeBand(),
      season: this.scene.season, // 季節の絵ができるまでは、場面の季節（いまは春）
      weather: "clear", // 天気はまだない
      kind: s.kind, act: s.act,
      bond: OT.bond.value,
      ...extra,
    };
  }
  match(L, when, c) {
    if (L.when !== when) return false;
    for (const k of ["rel", "time", "season", "weather", "kind", "act", "away"]) {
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
  say(when, extra = {}) {
    if (OT.CHECK || document.hidden || this.level()[0] === "off" || !OT.lifeSettings.setup) return 0; // はじめの設定が終わるまでは話さない
    if (!this.presence.present) return 0;
    if (OT.pomo && OT.pomo.focusing() && !FOCUS_OK.includes(when)) return 0;
    const L = this.choose(when, extra);
    if (!L) return 0;
    const text = L.text.replace(/\{(\w+)\}/g, (m, k) => (extra[k] != null ? extra[k] : ""));
    this.seen[L.id] = Date.now();
    const cut = Date.now() - 7 * 86400000;
    for (const k of Object.keys(this.seen)) if (this.seen[k] < cut) delete this.seen[k];
    try { localStorage.setItem(LINES_KEY, JSON.stringify(this.seen)); } catch (e) { /* 何もしない */ }
    const ms = OT.clamp(2400 + text.length * 110, 3500, 8000);
    this.show(text, ms);
    if (this.face) this.face.talk(OT.clamp(text.length * 90, 900, 2400));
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
    OT.tween(0.5, (k) => (this.box.style.opacity = String(k)));
    this.hideTimer = setTimeout(() => {
      OT.tween(0.8, (k) => (this.box.style.opacity = String(1 - k)), () => (this.box.hidden = true));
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
    this.say("idle");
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
