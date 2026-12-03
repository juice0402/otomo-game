// 服（12/2 しょーくん「全部おすすめで」：恋人になってからの毎日・季節の服や夜の服）
// 席をはずしているあいだに着がえる（目の前では切りかえない）：戻ってくるとき（arrive＝まだ見えない）か、はじめに置くとき（set）だけ
// 服の絵は、人の層と同じ呼吸する入れ物に重ねる1枚（昼と夜を1枚に焼く＝OT.part）。表情・瞬きの差分は顔だけなので、どの服にも重なる
// when：after_bath＝お風呂のあとから朝の身じたくまで（夜の部屋着）。season＝その季節の昼の服（12/3〜 OT.world の季節。春はいつもの服）
// 好みの服：恋人になったら、お休みの日の昼に着てほしい服をえらべる（昼の服が2つ以上あるときだけ設定に出す・localStorage `otomo.wear.v1`）
// 服のデータは scene の outfits（絵がまだない服はビルドがとばす）
const WEAR_KEY = "otomo.wear.v1";

OT.Wardrobe = class {
  constructor(st, cfg) { // 絵を読む（bake.load）より前に作る
    this.cfg = cfg;
    const holder = st.holders[cfg.on];
    this.base = holder.el.firstElementChild; // いつもの服（人の層）
    this.items = {};
    for (const [k, o] of Object.entries(cfg.list)) {
      const box = OT.part(st, holder, o);
      holder.el.insertBefore(box, this.base.nextSibling); // 顔・瞬きの差分より下に
      this.items[k] = box;
    }
    this.now = "base";
    try { this.pref = JSON.parse(localStorage.getItem(OT.ckey(WEAR_KEY)) || "{}"); } catch (e) { this.pref = {}; }
    OT.wardrobe = this;
  }
  follow(life, presence) {
    this.life = life;
    presence.hooks.push((cur, prev, how) => { if (how === "arrive" || how === "set" || how === "test") this.update(); return 0; }); // test＝設定「ためし」で時刻を動かしたとき
  }
  list() { return Object.entries(this.cfg.list).map(([k, o]) => ({ key: k, ...o })); }
  // 昼の服（季節の服など・夜の部屋着でないもの）
  dayOutfits() { return this.list().filter((o) => o.when !== "after_bath"); }
  // いま着ていたい服
  want(t = OT.nowHours() * 60) {
    const segs = this.life.plan(new Date());
    const bath = segs.find((s) => s.away === "bath"), prep = segs.find((s) => s.away === "prep");
    const night = (bath && t >= bath.b) || (prep && t < prep.b);
    const has = (k) => k && this.items[k];
    if (night) return this.list().find((o) => o.when === "after_bath" && has(o.key))?.key || "base";
    const holiday = OT.lifeSettings.off_days.includes(new Date().getDay());
    const lover = OT.bond && OT.bond.stage === "lover";
    if (holiday && lover && has(this.pref.holiday)) return this.pref.holiday; // 好みの服（恋人になってから）
    const season = OT.world ? OT.world.season : "spring"; // 季節（src/world.js・月で決まる）
    return this.list().find((o) => o.season && o.season === season && has(o.key))?.key || "base";
  }
  update() { if (this.life) this.wear(this.want()); }
  wear(k) {
    if (!this.items[k]) k = "base";
    this.now = k;
    this.base.style.display = k === "base" ? "" : "none";
    for (const [key, box] of Object.entries(this.items)) box.style.display = key === k ? "block" : "none";
  }
  setPref(k) {
    this.pref.holiday = k || "";
    try { localStorage.setItem(OT.ckey(WEAR_KEY), JSON.stringify(this.pref)); } catch (e) { /* 何もしない */ }
  }
  // ためし（設定の「ためし」）：いま見えている服を切りかえる
  test(k) { this.wear(k); }
};
