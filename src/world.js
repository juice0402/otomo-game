// 季節と天気（12/3 しょーくん：季節4つと天気を「全部」・天気は「本物っぽく」・日の長さも季節で変える）
// 季節は月で決める（春 3〜5月・夏 6〜8月・秋 9〜11月・冬 12〜2月）。天気は日付の種で決める（天気 API は使わない）：
//   開きなおしても同じ天気・1日のとちゅうで変わる日もある（晴れ → 午後から雨 など）。変わるときは 24 分かけてゆっくり
// 天気の強さ（0〜1）：cloud（くもり）・rain（雨）・snow（雪がふる）・cover（雪がつもっている＝ふりだして1時間でつもり、その日はのこる・次の日の昼にとける）
// 日の長さ：時間の表（src/data/daylight.js）は春分くらい（日の出 6:00・日の入り 18:00）で作ってある。
//   その日の日の出・日の入りに合わせて、表を引く時刻をずらす（冬は夕方が早く・夏はおそくまで明るい。前後 1 時間くらい）
// ためし：設定「ためし」の季節・天気（this.test）と、URL の ?season=winter&weather=rain（点検の道具）。
//   点検（?check）で指定がないときは、場面の季節（春）・晴れ・日の長さはそのまま（前の版と同じ絵でくらべるため）
OT.SEASON_OF_MONTH = ["winter", "winter", "spring", "spring", "spring", "summer", "summer", "summer", "autumn", "autumn", "autumn", "winter"];
OT.WEATHERS = ["clear", "cloudy", "rain", "snow", "thunder"]; // thunder＝ためしだけ（雨＋雷）。ふだんの雷は雨の日の中の時間（OT.stormDay）
// 雨の日に雷が鳴る割合（月ごと）：夏の夕立が多く、冬はほとんどない（12/7）
const STORM = [0.06, 0.06, 0.12, 0.15, 0.18, 0.25, 0.5, 0.6, 0.4, 0.18, 0.1, 0.06]; // 1年に 10〜15 日くらい（大阪の雷の日くらい）
// 月ごとの天気の出やすさ：[雨か雪の日, くもりの日, ふる日のうち雪になる割合]。大阪の平年くらいを少し晴れ寄りに（6月はつゆ）
const CLIMATE = [
  [0.16, 0.26, 0.35], [0.18, 0.26, 0.3], [0.26, 0.26, 0.04], [0.24, 0.24, 0], [0.24, 0.22, 0], [0.42, 0.3, 0],
  [0.3, 0.24, 0], [0.18, 0.2, 0], [0.28, 0.24, 0], [0.2, 0.22, 0], [0.18, 0.24, 0], [0.15, 0.26, 0.12],
];
const VEC = { clear: [0, 0, 0], cloudy: [1, 0, 0], rain: [1, 1, 0], snow: [1, 0, 1], thunder: [1, 1, 0] }; // [くもり, 雨, 雪]
const FADE = 0.4;      // 天気が変わるのにかける時間（時間）
const MORNING = 5;     // その日の天気になる時刻（それより前は前の日の夜の天気のまま）
const SAMPLE_DAY = { spring: [3, 20], summer: [6, 20], autumn: [9, 20], winter: [0, 20] }; // ためしの季節の日の長さ（月・日）

// 日付の種（同じ日はいつも同じ天気）
const seedOf = (y, m, d) => {
  let h = 2166136261 ^ (y * 372 + m * 31 + d);
  return () => { h = Math.imul(h ^ (h >>> 15), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); h ^= h >>> 16; return (h >>> 0) / 4294967296; };
};
const dayKey = (dt) => [dt.getFullYear(), dt.getMonth(), dt.getDate()];
const addDays = (dt, n) => { const x = new Date(dt); x.setDate(x.getDate() + n); return x; };

// その日の天気の流れ（時刻と天気の並び）。朝（MORNING）から。同じ天気がつづく所はまとめる
OT.weatherDay = (dt) => {
  const out = [];
  for (const s of rawDay(dt)) if (!out.length || out[out.length - 1][1] !== s[1]) out.push(s);
  return out;
};
const rawDay = (dt) => {
  const [y, m, d] = dayKey(dt), r = seedOf(y, m, d);
  r(); r();
  const [pWet, pCloud, pSnow] = CLIMATE[m];
  const u = r(), wet = r() < pSnow ? "snow" : "rain", at = (a, b) => Math.round((a + r() * (b - a)) * 4) / 4;
  const v = r();
  if (u < pWet) { // ふる日
    if (v < 0.35) return [[MORNING, wet]];                                       // 一日じゅう
    if (v < 0.7) return [[MORNING, r() < 0.5 ? "clear" : "cloudy"], [at(11, 17), "cloudy"], [0, wet]].map(fixAfter(0.75)); // 午後からふる
    return [[MORNING, wet], [at(9, 14), "cloudy"], [0, r() < 0.6 ? "clear" : "cloudy"]].map(fixAfter(2)); // 朝のうちだけ
  }
  if (u < pWet + pCloud) { // くもりの日
    if (v < 0.5) return [[MORNING, "cloudy"]];
    if (v < 0.75) return [[MORNING, "clear"], [at(11, 16), "cloudy"]];
    return [[MORNING, "cloudy"], [at(10, 14), "clear"]];
  }
  if (v < 0.8) return [[MORNING, "clear"]]; // 晴れの日（ときどき昼すぎに少しくもる）
  const a = at(12, 15);
  return [[MORNING, "clear"], [a, "cloudy"], [a + 1.5 + Math.round(r() * 6) / 4, "clear"]];
};
// 雷の鳴る時間 [はじめ, おわり]（時）か null。雨の日だけ・天気とは別の種（天気の流れは前と同じ）。
// 一日じゅう雨の日は昼すぎから夕方に・それ以外は雨が降りだして少しあと。30 分〜1 時間半
OT.stormDay = (dt) => {
  const [y, m, d] = dayKey(dt), r = seedOf(y + 5003, m, d);
  r();
  const P = OT.weatherDay(dt), i = P.findIndex((s) => s[1] === "rain");
  if (i < 0 || r() >= STORM[m]) return null;
  const a = P[i][0], b = i + 1 < P.length ? P[i + 1][0] : 24;
  const start = a <= MORNING ? 12.5 + r() * 5.5 : a + 0.25 + r() * Math.max(0, Math.min(2, b - a - 1));
  const end = Math.min(b - 0.2, start + 0.5 + r());
  return end > start + 0.25 ? [start, end] : null;
};
// [時刻, 天気] の時刻が 0 のものは、ひとつ前の時刻 + gap 時間
function fixAfter(gap) {
  return (s, i, all) => (s[0] ? s : [all[i - 1][0] + gap, s[1]]);
}

OT.World = class {
  constructor(scene) {
    this.scene = scene;
    this.test = { season: null, weather: null };
    const q = new URLSearchParams(location.search);
    if (OT.SEASON_OF_MONTH.includes(q.get("season"))) this.test.season = q.get("season");
    if (OT.WEATHERS.includes(q.get("weather"))) this.test.weather = q.get("weather");
    this.hooks = [];
    this.season = null;
    this.kind = null;
    this.v = { cloud: 0, rain: 0, snow: 0, cover: 0 };
    this.sun = { rise: 6, set: 18 };
    OT.world = this;
    this.update(true);
  }
  // いまの日時（ためしの時刻のときは、今日のその時刻）
  now() {
    const d = new Date();
    if (OT.timeOverride != null) { const h = OT.timeOverride % 24; d.setHours(Math.floor(h), Math.floor((h % 1) * 60), 0, 0); }
    return d;
  }
  flat() { return OT.CHECK && !this.test.season; } // 点検で季節の指定がない＝前の版と同じ（春・日の長さはそのまま）
  update(first) {
    const d = this.now(), h = d.getHours() + d.getMinutes() / 60;
    const season = this.test.season || (this.flat() ? this.scene.season || "spring" : OT.SEASON_OF_MONTH[d.getMonth()]);
    // 日の出・日の入り（夏至のころ 5:00・19:10 ／ 冬至のころ 7:00・16:55）
    let sd = d;
    if (this.test.season) { const [mm, dd] = SAMPLE_DAY[this.test.season]; sd = new Date(d.getFullYear(), mm, dd); }
    const doy = Math.floor((sd - new Date(sd.getFullYear(), 0, 0)) / 86400000);
    const c = this.flat() ? 0 : Math.cos((2 * Math.PI * (doy - 172)) / 365.25);
    this.sun = { rise: 6 - 1.0 * c, set: 18 + 1.1 * c };
    // 天気
    let v;
    if (this.test.weather || this.flat()) {
      const k = this.test.weather || "clear", x = VEC[k];
      v = { cloud: x[0], rain: x[1], snow: x[2], cover: k === "snow" ? 1 : 0 };
    } else v = this.at(d, h);
    const q = (x) => Math.round(x * 20) / 20; // 0.05 ずつ（焼きなおしを減らす）
    this.v = { cloud: q(v.cloud), rain: q(v.rain), snow: q(v.snow), cover: q(v.cover) };
    const kind = this.v.snow >= 0.5 ? "snow" : this.v.rain >= 0.5 ? "rain" : this.v.cloud >= 0.5 ? "cloudy" : "clear";
    // 雷（src/thunder.js が見る）：0〜1。鳴る時間のはじめと終わりの 10 分は弱く・雨が強いときだけ
    if (this.test.weather) this.storm = this.test.weather === "thunder" ? 1 : 0;
    else if (this.flat()) this.storm = 0;
    else { const w = OT.stormDay(d), e = 1 / 6; this.storm = w && kind === "rain" ? OT.clamp(Math.min(h - w[0], w[1] - h) / e, 0, 1) : 0; }
    const was = { season: this.season, kind: this.kind };
    this.season = season;
    this.kind = kind;
    if (!first) {
      if (was.season !== season) this.hooks.forEach((f) => f("season", season, was.season));
      if (was.kind !== kind) this.hooks.forEach((f) => f("weather", kind, was.kind));
    }
    return this.v;
  }
  // その日の流れ（前の日の夜の天気から、朝 MORNING に今日の天気へ）
  plan(d) {
    const prev = OT.weatherDay(addDays(d, -1));
    return [[0, prev[prev.length - 1][1]], ...OT.weatherDay(d)];
  }
  at(d, h) {
    const P = this.plan(d);
    let i = 0;
    while (i + 1 < P.length && P[i + 1][0] <= h) i++;
    const cur = VEC[P[i][1]], before = i ? VEC[P[i - 1][1]] : cur;
    const t = i ? OT.clamp((h - P[i][0]) / FADE, 0, 1) : 1, k = t * t * (3 - 2 * t);
    const [cloud, rain, snow] = cur.map((x, j) => OT.lerp(before[j], x, k));
    // つもった雪：今日ふりだしてから1時間でつもる・その日はのこる。前の日にふっていたら、今日の 10 時から 13 時にとける
    let cover = 0;
    const first = P.slice(1).find((s) => s[1] === "snow");
    if (first && h > first[0]) cover = OT.clamp((h - first[0]) / 1, 0, 1);
    if (OT.weatherDay(addDays(d, -1)).some((s) => s[1] === "snow")) cover = Math.max(cover, OT.clamp((13 - h) / 3, 0, 1));
    return { cloud, rain, snow, cover };
  }
  // 時間の表を引く時刻（日の出・日の入りに合わせてずらす。正午と真夜中はそのまま）
  sunHours(h) {
    const { rise: R, set: S } = this.sun, seg = (x, a, b, c, d) => c + ((x - a) * (d - c)) / (b - a);
    h = ((h % 24) + 24) % 24;
    if (h < R) return seg(h, 0, R, 0, 6);
    if (h < 12) return seg(h, R, 12, 6, 12);
    if (h < S) return seg(h, 12, S, 12, 18);
    return seg(h, S, 24, 18, 24);
  }
  // 天気で時間の色を変える（くもり・雨は外と部屋を少し暗く灰色に・空は灰色・窓の光のふちを弱く）。v は src/daylight.js の at() の値
  tint(v) {
    const { cloud: k, rain: r } = this.v;
    if (k <= 0.001) return v;
    const day = 1 - v.night, grey = [192, 198, 210], sky = [204, 207, 214];
    const mix = (c, amt, add, to) => [...c.slice(0, 3).map((x, j) => OT.lerp(x, to[j], amt)), c[3] + add];
    v.outside = mix(v.outside, 0.75 * k, (0.22 + 0.14 * r) * k * day, grey);
    v.room = mix(v.room, 0.6 * k, (0.14 + 0.08 * r) * k * day, grey);
    v.sky = mix(v.sky, 0.85 * k, 0, sky);
    v.sky[3] = v.sky[3] * (1 - 0.5 * k) + 0.55 * k * day;
    v.rim *= 1 - 0.85 * k;
    return v;
  }
  // ためし（設定）：季節・天気をえらぶ（null＝いまの日付のまま）
  setTest(what, val) {
    this.test[what] = val || null;
    this.update();
  }
  // その日の天気の流れを文に（設定のためしの下に小さく）
  describe() {
    const name = { clear: "晴れ", cloudy: "くもり", rain: "雨", snow: "雪" }, p = this.plan(this.now()).slice(1);
    const hm = (h) => `${Math.floor(h)}:${String(Math.round((h % 1) * 60)).padStart(2, "0")}`;
    const w = OT.stormDay(this.now());
    return p.map(([h, k], i) => (i ? `${hm(h)}から${name[k]}` : name[k])).join(" → ") + (w ? `（${hm(w[0])}〜${hm(w[1])}ごろ雷）` : "");
  }
};
