// 入力の板（12/12 しょーくん「キーボードの向きがおかしい」・`OT.keySheet`）
// ブラウザのスマホを縦に持つと、画面は回して横で出す（style.css の横固定）。でもキーボード・時刻の輪は端末の部品なので回せず、縦のまま出る。
// そこで回しているあいだに文字や時刻の欄をさわったら、ゲームの欄にはさわらせず、回していない（キーボードと同じ向きの）板を画面の上に出す。
// 決めたら元の欄に入れて input・change を送る。キーボードの決定（Enter）のときは元のフォームも送る（タスクを足す・呼び名を決める）。回していないときは何もしない
(() => {
  const SEL = 'input[type="text"],input[type="time"],input:not([type]),textarea';
  const app = () => document.getElementById("app");
  const turned = () => { const a = app(); return !!a && getComputedStyle(a).transform !== "none"; };
  const field = (t) => { // さわった物 → 文字や時刻の欄（ラベルの字をさわったときも）
    const a = app();
    if (!a || !t || !t.closest || !a.contains(t)) return null;
    if (t.matches(SEL)) return t;
    const lb = t.closest("label");
    return lb ? lb.querySelector(SEL) : null;
  };
  const title = (inp) => {
    const lb = inp.closest("label"), sp = lb && lb.querySelector("span");
    return inp.getAttribute("aria-label") || (sp && sp.textContent) || inp.placeholder || "";
  };
  let box = null, src = null, lastTouch = 0, sx = 0, sy = 0;

  const close = () => {
    if (!box) return;
    const b = box;
    box = null; src = null;
    const k = b.querySelector(".ks-in");
    if (k) k.blur();
    b.remove();
  };

  const open = (inp) => {
    close();
    src = inp;
    box = OT.el("div", "ksheet", document.body);
    const f = OT.el("form", "", box);
    f.innerHTML = `<p class="ks-t"></p><input class="ks-in"><div class="ks-b"><button type="button" data-no>やめる</button><button type="submit" class="ks-go">決める</button></div>`;
    const k = f.querySelector(".ks-in");
    k.type = inp.type === "time" ? "time" : "text";
    if (inp.maxLength > 0) k.maxLength = inp.maxLength;
    k.placeholder = inp.placeholder || "";
    k.setAttribute("enterkeyhint", "done");
    if (inp.getAttribute("autocomplete")) k.setAttribute("autocomplete", inp.getAttribute("autocomplete"));
    k.value = inp.value;
    f.querySelector(".ks-t").textContent = title(inp);
    f.querySelector("[data-no]").addEventListener("click", close);
    box.addEventListener("pointerdown", (e) => { if (e.target === box) close(); }); // 板の外をさわると、やめる
    f.addEventListener("submit", (e) => {
      e.preventDefault();
      const to = src, v = k.value, enter = !e.submitter; // submitter がない＝キーボードの決定
      close();
      if (!to) return;
      to.value = v;
      to.dispatchEvent(new Event("input", { bubbles: true }));
      to.dispatchEvent(new Event("change", { bubbles: true }));
      const g = to.form;
      if (enter && to.type !== "time" && g) {
        if (g.requestSubmit) g.requestSubmit();
        else g.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      }
    });
    // さわった流れの中なので、そのままキーボード（時刻なら輪）を出す。出ない端末は、板の欄をさわれば出る
    k.focus();
    if (k.type === "time") { try { if (k.showPicker) k.showPicker(); } catch (e) { /* 出せない端末はそのまま */ } }
  };

  document.addEventListener("touchstart", (e) => {
    const p = e.changedTouches[0];
    if (p) { sx = p.clientX; sy = p.clientY; }
  }, { capture: true, passive: true });
  document.addEventListener("touchend", (e) => {
    lastTouch = Date.now();
    if (box || !turned()) return;
    const inp = field(e.target);
    if (!inp || inp.disabled || inp.readOnly) return;
    const p = e.changedTouches[0];
    if (p && Math.hypot(p.clientX - sx, p.clientY - sy) > 12) return; // 板を動かしただけ
    e.preventDefault(); // 元の欄にさわらせない（横むきのキーボードを出さない）
    open(inp);
  }, { capture: true, passive: false });
  document.addEventListener("focusin", (e) => { // ゲームが自分で欄に合わせたとき（足す欄が空・時刻のボタン）
    if (box && box.contains(e.target)) return;
    if (field(e.target) !== e.target || !turned()) return;
    e.target.blur();
    if (Date.now() - lastTouch < 1000) open(e.target); // さわった流れのときだけ板を出す（あとから出るカードの自動の focus では出さない）
  }, true);

  OT.keySheet = { want: (inp) => { if (!turned()) return false; open(inp); return true; } };
})();
