// 目線：キャラが自分から本から目を上げて、こっちを見る（声なし・表情の look を使う）
// 数字はキャラごとのデータ（scene の gaze）。12/2 しょーくんが決めた：
// ・ときどき：every 分のあいだでばらつかせる（しおり 10〜20 分＝15分に1回くらい）。見るのは look 秒
// ・戻ってきたとき：away 分より長くはなれてから画面に戻る（開く）と、絵が焼けてから delay 秒して顔を上げる
// 話すのは src/talk.js。画面の外・寝ているあいだは見ない（OT.presence）。戻ってきたときにひとこと言うときは、その表情にまかせる（OT.onGreet）
const SEEN_KEY = "otomo.seen.v1"; // 最後に画面を見ていた時刻（端末の中だけ）

OT.Gaze = class {
  constructor(face, cfg, bake) {
    this.face = face;
    this.cfg = cfg;
    this.bake = bake;
    this.timer = 0;
    this.greetTimer = 0;
    this.due = 0;
    this.left = 0;
    this.hiddenAt = 0;
    OT.visHooks.push((hidden) => (hidden ? this.pause() : this.resume()));
    window.addEventListener("pagehide", () => this.mark());
    if (!document.hidden) this.resume();
  }
  pick() {
    const [a, b] = this.cfg.every;
    return (a + Math.random() * (b - a)) * 60000;
  }
  lookMs() {
    const [a, b] = this.cfg.look;
    return (a + Math.random() * (b - a)) * 1000;
  }
  arm(ms) {
    clearTimeout(this.timer);
    this.due = Date.now() + ms;
    this.timer = setTimeout(() => this.fire(), ms);
  }
  // ときどき見る。ためしの表情などの最中なら、少しあとに
  fire() {
    if (OT.presence && !OT.presence.present) return this.arm(this.pick());
    if (this.face.busy) return this.arm(30000);
    this.face.look(this.lookMs());
    this.arm(this.pick());
  }
  // 戻ってきたとき：絵がいまの色で書けてから delay 秒（読めない絵があっても 5 秒で先へ）
  greet(away) {
    const wait = new Promise((ok) => setTimeout(ok, 5000));
    Promise.race([this.bake.idle(), wait]).then(() => {
      clearTimeout(this.greetTimer);
      this.greetTimer = setTimeout(() => {
        if (document.hidden || this.face.busy) return;
        if (OT.presence && !OT.presence.present) return;
        if (!(OT.onGreet && OT.onGreet(away))) this.face.look(this.lookMs()); // ひとこと言えたら、それが目線
        this.arm(this.pick()); // 見たばかりなので、ときどきの方は数えなおす
      }, this.cfg.delay * 1000);
    });
  }
  pause() {
    clearTimeout(this.timer);
    clearTimeout(this.greetTimer);
    this.left = Math.max(0, this.due - Date.now());
    this.hiddenAt = Date.now();
    this.mark();
  }
  resume() {
    const since = this.hiddenAt || this.lastSeen(); // 開いたときは前に見ていた時刻から
    const away = since ? Date.now() - since : Infinity;
    if (away >= this.cfg.away * 60000) {
      this.arm(this.pick());
      this.greet(away);
    } else {
      this.arm(this.left || this.pick()); // 少しのあいだなら、残りの時間から続ける
    }
  }
  mark() {
    try { localStorage.setItem(SEEN_KEY, String(Date.now())); } catch (e) { /* 保存できない端末ではそのまま */ }
  }
  lastSeen() {
    try { return +localStorage.getItem(SEEN_KEY) || 0; } catch (e) { return 0; }
  }
  minutesLeft() {
    return Math.max(0, (this.due - Date.now()) / 60000);
  }
};
