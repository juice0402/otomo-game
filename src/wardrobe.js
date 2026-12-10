// 服（12/2 しょーくん「全部おすすめで」：恋人になってからの毎日・季節の服や夜の服）
// 席をはずしているあいだに着がえる（目の前では切りかえない）：戻ってくるとき（arrive＝まだ見えない）か、はじめに置くとき（set）だけ
// 服の絵は、人の層と同じ呼吸する入れ物に重ねる1枚（昼と夜を1枚に焼く＝OT.part）。表情・瞬きの差分は顔だけなので、どの服にも重なる
// when：after_bath＝お風呂のあとから朝の身じたくまで（夜の部屋着・12/9 からお風呂上がりの髪型）。holiday＝お休みの日の昼（12/9 休みの日の服と髪型）。season＝その季節の昼の服（12/3〜 OT.world の季節。春はいつもの服）
// 好みの服：恋人になったら、お休みの日の昼に着てほしい服をえらべる（昼の服が2つ以上あるときだけ設定に出す・localStorage `otomo.wear.v1`）
// 服のデータは scene の outfits（絵がまだない服はビルドがとばす）
// 12/5 軽く：読むのは着ている服だけ（はじめは prepare で決めた服・あとは着がえる前に need）。着がえたら前の服の絵は捨てる
const WEAR_KEY = "otomo.wear.v1";

OT.Wardrobe = class {
  constructor(st, cfg) { // 絵を読む（bake.load）より前に作る
    this.cfg = cfg;
    const holder = st.holders[cfg.on];
    this.base = holder.el.firstElementChild; // いつもの服（人の層）
    this.items = {};
    for (const [k, o] of Object.entries(cfg.list)) {
      const box = OT.part(st, holder, o, "outfit");
      holder.el.insertBefore(box, this.base.nextSibling); // 顔・瞬きの差分より下に
      this.items[k] = box;
    }
    // 12/9 しょーくん「呼吸のときにペンタブとかも胎動してしまうくない？」：手と持ち物の行（breath.line より下）は呼吸しない入れ物に。
    //   呼吸する入れ物は line の行を中心にのびちぢみし、line より下は切って出さない（どの服にも _LOW があるときだけ）
    const line = holder.breath && holder.breath.line;
    this.lowBase = null;
    if (line && cfg.low && Object.keys(this.items).every((k) => cfg.list[k].low)) {
      const [, ay, , ah] = holder.anchor;
      const still = OT.el("div", "layer with-person", holder.el.parentNode);
      holder.el.parentNode.insertBefore(still, holder.el.nextSibling);
      st.place(still, holder.anchor);
      const sh = { el: still, anchor: holder.anchor };
      const fy = ((line - ay) / ah) * 100;
      holder.el.style.transformOrigin = `50% ${fy.toFixed(3)}%`;
      holder.el.style.clipPath = holder.el.style.webkitClipPath = `inset(0 0 ${(100 - fy).toFixed(3)}% 0)`;
      holder.still = still;
      this.lowBase = OT.part(st, sh, cfg.low, "outfit");
      for (const [k, o] of Object.entries(cfg.list)) this.items[k].low = OT.part(st, sh, o.low, "outfit");
    }
    this.now = "base";
    this.hooks = []; // 着がえたとき（服ごとの目を読む・src/face.js と blink.js）
    this.bake = st.bake;
    this.baseIt = st.bake.items.find((it) => it.el === this.base);
    try { this.pref = JSON.parse(localStorage.getItem(OT.ckey(WEAR_KEY)) || "{}"); } catch (e) { this.pref = {}; }
    OT.wardrobe = this;
  }
  // 絵を読む前に、はじめに着る服を決める（その服だけ読む。いつもの服を着ないなら、いつもの服も読まない）
  prepare(life) {
    this.life = life;
    const sw = OT.SHOT && new URLSearchParams(location.search).get("wear"); // スクショの場面は服を決められる（src/shot.js）
    const k = OT.CHECK ? (sw && this.items[sw] ? sw : "base") : this.want(); // 点検は、いつもの服のまま（前と同じ）
    if (k !== "base") { this.bake.drop(this.baseIt); if (this.lowBase) this.bake.drop(this.lowBase.bakeItem); } // いつもの服は読まない
    this.wear(k);
    const pref = this.pref.holiday; // 恋人のお休みの日の好みの服（関係はまだ読んでいないので、お休みの日なら先に読んでおく）
    if (pref && this.items[pref] && OT.lifeSettings.off_days.includes(new Date().getDay())) this.bake.need(this.itemOf(pref));
  }
  follow(life, presence) {
    this.life = life;
    this.started = true;
    presence.hooks.push((cur, prev, how) => {
      if (how === "arrive" || how === "set" || how === "test") this.update(); // test＝設定「ためし」で時刻を動かしたとき
      else if (how === "leave" || how === "gone") this.prefetch(cur); // 席をはずしたら、戻るときの服を先に読む（お風呂 → 部屋着など）
      return 0;
    });
  }
  itemOf(k) { return k === "base" ? this.baseIt : this.items[k].bakeItem; }
  lowOf(k) { return (k === "base" ? this.lowBase : this.items[k] && this.items[k].low) || null; } // 手と持ち物の行（呼吸しない層）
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
    // 12/9 しょーくん「休みの日だけの服を1着足す」：お休みの日の昼は、休みの日の服と髪型（when: holiday）
    const off = holiday && this.list().find((o) => o.when === "holiday" && has(o.key));
    if (off) return off.key;
    const season = OT.world ? OT.world.season : "spring"; // 季節（src/world.js・月で決まる）
    return this.list().find((o) => o.season && o.season === season && has(o.key))?.key || "base";
  }
  update() { if (this.life) this.wear(this.want()); }
  // 戻るとき（いまの「いない」が終わる時刻）の服（お風呂へ行くときは、まだいまの服＝戻るときに部屋着）
  prefetch(cur) {
    if (!this.life) return;
    const k = this.want(cur && Number.isFinite(cur.b) ? cur.b + 1 : undefined);
    if (k !== this.now) { this.bake.need(this.itemOf(k)); const lb = this.lowOf(k); if (lb) this.bake.need(lb.bakeItem); }
  }
  // 着がえる：その服を焼き終わってから切りかえる（はじめ〔prepare〕はすぐ＝舞台が出るのは全部焼けてから）
  wear(k) {
    if (!this.items[k]) k = "base";
    this.now = k;
    this.hooks.forEach((f) => f(k));
    const show = () => {
      if (this.now !== k) return;
      this.base.style.display = k === "base" ? "" : "none";
      for (const [key, box] of Object.entries(this.items)) box.style.display = key === k ? "block" : "none";
      for (const key of ["base", ...Object.keys(this.items)]) { const lb = this.lowOf(key); if (lb) lb.style.display = key === k ? "block" : "none"; }
      if (this.started) for (const key of ["base", ...Object.keys(this.items)]) if (key !== k) { this.bake.drop(this.itemOf(key)); const lb = this.lowOf(key); if (lb) this.bake.drop(lb.bakeItem); } // 着ていない服の絵を捨てる
    };
    const it = this.itemOf(k), low = this.lowOf(k), ready = !it.lazy && !!it.baked && (!low || !!low.bakeItem.baked); // 先に読んで焼いてある（席をはずしたときに読んだ服）なら、すぐ切りかえる（色は次の焼きなおしで合う）
    const done = low ? Promise.all([this.bake.need(it), this.bake.need(low.bakeItem)]) : this.bake.need(it);
    if (this.started && !ready) done.then(show);
    else show();
  }
  setPref(k) {
    this.pref.holiday = k || "";
    try { localStorage.setItem(OT.ckey(WEAR_KEY), JSON.stringify(this.pref)); } catch (e) { /* 何もしない */ }
  }
  // ためし（設定の「ためし」）：いま見えている服を切りかえる
  test(k) { this.wear(k); }
};
