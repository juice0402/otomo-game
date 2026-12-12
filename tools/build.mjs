// ビルド：src/ と chars/ と art/web/ と audio/bgm/ → index.html ＋ assets/（名前に中身の印）。Node の標準だけ
// 使い方: node tools/build.mjs
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, mkdirSync, readdirSync, unlinkSync, existsSync } from "node:fs";
import { join, dirname, extname, basename } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const P = (...a) => join(ROOT, ...a);
const ASSETS = P("assets");

// 読む順（core が最初・main が最後）
const JS = [
  "src/core.js", "src/data/daylight.js", "src/data/rhythm.js", "src/world.js", "src/bake.js", "src/bake-world.js", "src/stage.js", "src/fx.js", "src/rain.js", "src/thunder.js", "src/light.js", "src/trees.js", "src/blink.js", "src/face.js", "src/gaze.js",
  "src/daylight.js", "src/clock.js", "src/life.js", "src/presence.js", "src/talk.js", "src/memory.js", "src/wardrobe.js", "src/pose.js", "src/motion.js", "src/sound.js", "src/sound-season.js", "src/bgm-score.js", "src/bgm-pieces.js", "src/bgm.js", "src/bgm-play.js", "src/pomodoro.js", "src/tasks.js", "src/bond.js", "src/app.js",
  "src/logo.js", "src/icons.js", "src/ui-panel.js", "src/ui.js", "src/ui-timer.js", "src/board.js", "src/panel-life.js", "src/panel.js", "src/setup.js", "src/shot.js",
];
// キャラ（12/3 こはる・あおい）：chars/<キャラ>/ の scene.json（場面）・life.json（生活）・lines.json（台本・形は docs/lines.md）。
// 人の層（scene の breath の層）が layers.json にあって、生活と台本があるキャラだけ入れる（絵がそろうまでは出さない）
const CHARS = ["ch01", "ch02", "ch03"];
const BGM = "audio/bgm"; // BGM の部品（tools/bgm/make_parts.py --out audio/bgm）。mp3 は assets/ へ写して、場所を OT.BGM_PARTS に

mkdirSync(ASSETS, { recursive: true });
const used = new Set();
// buf を assets/<名前>.<hash><拡張子> に置く（中身が同じなら名前も同じ）
const put = (stem, ext, buf) => {
  const hash = createHash("sha256").update(buf).digest("hex").slice(0, 10);
  const name = `${stem}.${hash}${ext}`;
  if (!existsSync(join(ASSETS, name))) writeFileSync(join(ASSETS, name), buf);
  used.add(name);
  return `assets/${name}`; // 相対パス（頭に / をつけない）
};
const asset = (file) => put(basename(file, extname(file)), extname(file), readFileSync(P(file)));

const meta = JSON.parse(readFileSync(P("art/layers/layers.json"), "utf8"));
const layers = meta.layers;
const ready = (c) => {
  const f = `chars/${c}/scene.json`, need = [f, `chars/${c}/life.json`, `chars/${c}/lines.json`];
  if (!need.every((x) => existsSync(P(x)))) return false;
  const s = JSON.parse(readFileSync(P(f), "utf8")), person = s.layers.find((L) => L.breath);
  return !!(person && layers[person.id]);
};
const SCENES = CHARS.filter(ready).map((c) => `chars/${c}/scene.json`);
const scenes = SCENES.map((f) => {
  const s = JSON.parse(readFileSync(P(f), "utf8"));
  // 人のまわりのふちどりのうしろ（昼 _BACK・夜 _BACKN）：絵とその重み。いまの季節の窓の外・天気の部屋に入れかえるのに使う（src/bake.js）
  const back = (id) => Object.fromEntries([["back", "_BACK"], ["backN", "_BACKN"]].filter(([, s]) => layers[id + s]).map(([k, s]) => [k, asset(`art/web/${id}${s}.webp`)]));
  const resolve = (L) => {
    const meta = layers[L.id];
    if (!meta) {
      if (L.optional) return null; // まだ届いていない絵（夜・瞬き）はとばす
      throw new Error(`layers.json に ${L.id} がない（tools/art/make_layers.py を先に）`);
    }
    // 服ごとの目の差分は服ごとに1枚にまとめてある（tools/art/own_eyes.py の pack_sheets）：その絵の中の場所を # のあとに（src/bake.js が切りだす）
    const src = meta.sheet ? asset(`art/web/${meta.sheet[0]}.webp`) + `#${meta.sheet[1]},${meta.sheet[2]}` : asset(`art/web/${L.id}.webp`);
    const r = { ...L, anchor: meta.anchor, src };
    if (layers[`${L.id}_RIM`] && L.phase !== "night") r.rim = asset(`art/web/${L.id}_RIM.webp`); // 窓の光のふちだけの層（時間で強さと色を変える・src/bake.js）
    if (L.phase !== "night") Object.assign(r, back(L.id)); // ふちどりのうしろ（季節・天気で入れかえる・src/bake.js）
    return r;
  };
  s.layers = s.layers.map(resolve).filter(Boolean);
  // 季節・天気の絵（src/world.js・bake.js の vars）：scene の world.layers の ID を場所に。まだない絵はとばす
  if (s.world && s.world.layers) {
    const url = (id) => (layers[id] ? asset(`art/web/${id}.webp`) : null);
    for (const L of s.layers) {
      const V = s.world.layers[L.id], vars = {};
      for (const [k, v] of Object.entries(V || {})) {
        if (typeof v === "string") { if (url(v)) vars[k] = url(v); continue; }
        const o = Object.fromEntries(Object.entries(v).map(([kk, id]) => [kk, url(id)]).filter(([, u]) => u));
        if (Object.keys(o).length) vars[k] = o;
      }
      if (Object.keys(vars).length) L.vars = vars;
    }
    delete s.world.layers;
  }
  for (const sun of (s.fx && s.fx.suns) || []) sun.mask = asset(sun.mask); // 陽だまりの形（tools/art/make_sun_mask.py）
  if (s.fx && s.fx.trees) s.fx.trees.flex = asset(s.fx.trees.flex); // 窓の外の木のゆれ方（tools/art/make_tree_flex.py）
  if (s.motion) s.motion.flex = asset(s.motion.flex); // 顔・髪・首の動きの地図（tools/art/make_person_flex.py）
  const sm = (meta.scenes && meta.scenes[f.split("/")[1]]) || meta; // 場面ごとの値（make_layers.py の scenes.<キャラ>・しおりは上の段と同じ）
  if (!s.glass && sm.glass) s.glass = sm.glass; // 窓のガラスの外わく（make_layers.py が測る）
  // 差分（瞬き・表情）：<ID>_NIGHT があれば夜の版も（夜の人と同じ色をのせた絵）
  const part = (id) => {
    const r = resolve({ id, optional: true });
    const n = r && resolve({ id: `${id}_NIGHT`, optional: true });
    if (n) r.night = { src: n.src, anchor: n.anchor };
    if (r && layers[`${id}_RIM`]) r.rim = asset(`art/web/${id}_RIM.webp`);
    if (r) Object.assign(r, back(id));
    return r;
  };
  if (s.blink) {
    s.blink.frames = s.blink.frames.map(part).filter(Boolean);
    if (!s.blink.frames.length) delete s.blink;
  }
  if (s.face) {
    for (const [k, id] of Object.entries(s.face.parts)) {
      const r = part(id);
      if (r) s.face.parts[k] = r;
      else delete s.face.parts[k];
    }
    if (!Object.keys(s.face.parts).length) delete s.face;
  }
  // 服ごとの目（12/10・tools/art/own_eyes.py の <服>_EYE_<気分>）：その服を着ているときは、共通の目の差分のかわりにこれを出す（src/face.js・blink.js）
  if (s.face && s.outfits) {
    const MOOD = { look: "lookEyes", soft: "softEyes", shy: "shyEyes", laugh: "laughEyes" };
    for (const [k, o] of Object.entries(s.outfits.list)) {
      const own = {};
      for (const [m, key] of Object.entries(MOOD)) own[key] = part(`${o.id}_EYE_${m.toUpperCase()}`); // ない気分は null＝服の絵の目のまま（こはるの「こっちを見る」は服の絵がもうこっちを見ている）
      const shut = part(`${o.id}_EYE_CLOSED`);
      if (!Object.values(own).some(Boolean) && !shut) continue;
      (s.face.wear = s.face.wear || {})[k] = own;
      if (shut && s.blink) (s.blink.wear = s.blink.wear || {})[k] = [shut];
    }
  }
  // 服（src/wardrobe.js）：絵がまだない服はとばす
  if (s.outfits) {
    for (const [k, o] of Object.entries(s.outfits.list)) {
      const r = part(o.id);
      if (r) s.outfits.list[k] = { ...o, ...r };
      else delete s.outfits.list[k];
      const low = r && part(`${o.id}_LOW`); // 手と持ち物の行（呼吸しない層・make_layers の breath_line）
      if (low) s.outfits.list[k].low = low;
    }
    const baseLow = part(`${s.outfits.on}_LOW`);
    if (baseLow) s.outfits.low = baseLow;
  }
  return s;
});

// 台本の点検（台本を書きかえたときに、こわれた行で止まらないように）
function checkLines(doc) {
  const WHEN = ["greet", "greet_long", "idle", "leave", "return", "focus_start", "focus_end", "break_end", "task_soon", "task_done", "all_done",
    "stage_friend", "ask_name", "ask_name_again", "name_set", "name_skip", "confess", "confess_again", "confess_yes", "confess_stay", "tell_yes", "anniv", "memory", "weather", "thunder"];
  const FACE = ["look", "soft", "shy", "laugh"];
  const ids = new Set();
  for (const L of doc.lines) {
    if (!L.id || !L.text || !WHEN.includes(L.when)) throw new Error(`台本の行がおかしい：${JSON.stringify(L)}`);
    if (L.when === "memory" && !(Array.isArray(L.mem) && L.mem.length)) throw new Error(`思い出の行に mem がない：${L.id}`);
    if (L.face && !FACE.includes(L.face)) throw new Error(`台本の face がおかしい：${L.id}`);
    if (ids.has(L.id)) throw new Error(`台本の id がかさなっている：${L.id}`);
    ids.add(L.id);
  }
  return { recent_hours: doc.recent_hours, lines: doc.lines };
}

// BGM の部品：1音ずつの音（{r} を高さに）とループ。ゲームは音を入れたときに fetch で読む（base64 にしない）
function bgmParts() {
  if (!existsSync(P(BGM, "bgm.json"))) return null;
  const m = JSON.parse(readFileSync(P(BGM, "bgm.json"), "utf8"));
  const notes = {}, loops = {};
  for (const [k, n] of Object.entries(m.notes)) notes[k] = { roots: n.roots, db: n.db, files: n.roots.map((r) => asset(`${BGM}/${n.path.replace("{r}", r)}`)) };
  for (const [k, l] of Object.entries(m.loops)) loops[k] = { file: asset(`${BGM}/${l.path}`), cycle: l.cycle };
  return { bpm: m.bpm, loopPad: m.loopPad, notes, loops };
}

const font = asset("art/fonts/shippori-mincho-500-digits.woff2");
// 見た目：style.css（舞台）＋ ui.css（時計・キャラの札・板・タイマー・集中の1行と大きい時計・はじまりのロゴ＝12/10 UI の刷新）。ロゴの字は2つのフォントの「むかいの席」「Across the Desk」だけ（OFL）
const css = ["src/style.css", "src/ui.css"].map((f) => readFileSync(P(f), "utf8")).join("\n")
  .replace("{{FONT}}", font)
  .replace("{{LOGO_JA}}", asset("art/fonts/shippori-mincho-500-logo.woff2"))
  .replace("{{LOGO_EN}}", asset("art/fonts/eb-garamond-italic-logo.woff2"));
// 1行まるごとのコメントは index.html に入れない（12/9 総点検：JS の 2 割＝約 58KB。テンプレート文字列の中の行は残す）
const slim = (src) => {
  let tpl = false;
  return src.split("\n").filter((line) => {
    const t = line.trim();
    if (!tpl && t.startsWith("//")) return false;
    if ((line.replace(/\\`/g, "").split("`").length - 1) % 2) tpl = !tpl;
    return true;
  }).join("\n");
};
const js = [
  ...JS.map((f) => `// ---- ${f}\n` + slim(readFileSync(P(f), "utf8"))),
  // キャラのデータ（場面・生活・台本＝1人 約85KB）は assets/char-<キャラ>.<hash>.js に分けて、選んだキャラだけ読む（12/5 軽く・src/main.js）
  `// ---- chars（キャラの一覧。データは assets/ の char-*.js）\nOT.CHARS = {${SCENES.map((f, i) => {
    const c = f.split("/")[1], j = (n) => JSON.parse(readFileSync(P(`chars/${c}/${n}.json`), "utf8"));
    const life = j("life");
    const src = put(`char-${c}`, ".js", Buffer.from(`OT.CHARS[${JSON.stringify(c)}].data = { scene: ${JSON.stringify(scenes[i])}, life: ${JSON.stringify(life)}, lines: ${JSON.stringify(checkLines(j("lines")))} };\n`));
    return `\n${JSON.stringify(c)}: { name: ${JSON.stringify(life.name || c)}, src: ${JSON.stringify(src)} }`;
  }).join(",")}\n};`,
  `OT.BGM_PARTS = ${JSON.stringify(bgmParts())};`,
  `// ---- src/main.js\n` + readFileSync(P("src/main.js"), "utf8"),
].join("\n");

const html = readFileSync(P("src/index.html"), "utf8")
  .replace("{{NOTE}}", "自動で作るファイル・手で直さない（node tools/build.mjs）")
  .replace("{{CSS}}", () => css.trim())
  .replace("{{JS}}", () => `{\n${js}\n}`);
writeFileSync(P("index.html"), html);

// assets/ には、いま使うファイルだけを残す
for (const f of readdirSync(ASSETS)) if (!used.has(f)) unlinkSync(join(ASSETS, f));
const size = [...used].reduce((n, f) => n + readFileSync(join(ASSETS, f)).length, 0);
console.log(`index.html ${(html.length / 1024).toFixed(0)}KB ・ assets ${used.size} ファイル ${(size / 1024).toFixed(0)}KB`);
