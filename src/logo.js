// 題名とロゴ（12/7 しょーくん：題名「むかいの席」・ロゴは B「すごくオシャレ」）：マグと湯気2本（コード）＋明朝の「むかいの席」＋斜体の「Across the Desk」
// 字は2つのフォント（Shippori Mincho・EB Garamond Italic・どちらも OFL）の、この字だけ（art/fonts/）
OT.LOGO_MUG = `<svg class="logo-mug" viewBox="0 0 40 38" aria-hidden="true"><path class="logo-steam" d="M15 12c-3-3 3-5 0-9"/><path class="logo-steam s2" d="M22 12c-3-3 3-5 0-9"/><path class="logo-cup" d="M9 16h20v10a7 7 0 0 1-7 7h-6a7 7 0 0 1-7-7z"/><path class="logo-handle" d="M29 19h2.5a3.5 3.5 0 0 1 0 7H29"/></svg>`;
OT.logo = (cls = "") => `<div class="logo ${cls}" role="img" aria-label="むかいの席 Across the Desk">${OT.LOGO_MUG}<div class="logo-ja">むかいの席</div><div class="logo-en">Across the Desk</div></div>`;

// はじまりのロゴ（12/7 しょーくん「それでOK」）：開いたとき、絵を読むあいだだけ出して、部屋が出たらとける
// 昼（6〜18時）はロゴのクリームの地・夜は深い茶の地（夜にまぶしくしない）。短くても 1.6 秒は見せる。点検（?check）では出さない
OT.splash = (root) => {
  if (OT.CHECK || !root) return;
  const h = new Date().getHours();
  const box = OT.el("div", "splash" + (h >= 6 && h < 18 ? "" : " is-night"), root);
  box.innerHTML = OT.logo();
  const t0 = performance.now();
  let gone = false;
  const go = () => {
    if (gone) return;
    gone = true;
    setTimeout(() => {
      box.classList.add("out");
      setTimeout(() => box.remove(), 1000);
    }, Math.max(0, 1600 - (performance.now() - t0)));
  };
  OT.painted.then(go);
  setTimeout(go, 8000); // 読めない絵があっても出す（舞台と同じ）
};
