// 線のアイコン（12/10 UI の刷新・コードで描く）：24 の四角・線は字の色（currentColor）。OT.icon("leaf") → <svg>
const ICONS = {
  home: '<path d="M4 11.2 12 4.5l8 6.7"/><path d="M6.2 9.6V19.5h11.6V9.6"/><path d="M10 19.5v-5h4v5"/>',
  timer: '<circle cx="12" cy="13.5" r="7"/><path d="M12 10v3.5l2.4 1.6M9.8 3.5h4.4M12 3.5v3M18.2 6.8l1.3-1.3"/>',
  today: '<rect x="4.5" y="4.5" width="15" height="15" rx="3"/><path d="m8.6 12.3 2.4 2.4 4.6-5.2"/>',
  life: '<rect x="4" y="5.5" width="16" height="14.5" rx="2.5"/><path d="M4 10h16M8.5 3.5v4M15.5 3.5v4M8 13.8h1.6M11.2 13.8h1.6M14.4 13.8h1.6M8 16.8h1.6M11.2 16.8h1.6"/>',
  set: '<path d="M4 7h9.5M18.5 7H20M4 12h2.5M11.5 12H20M4 17h11M19.5 17h.5"/><circle cx="16" cy="7" r="2.1"/><circle cx="9" cy="12" r="2.1"/><circle cx="17.6" cy="17" r="2.1"/>',
  sound: '<path d="M4 9.6h3.2l4.3-3.4v11.6l-4.3-3.4H4z"/><path d="M15 9.6a3.4 3.4 0 0 1 0 4.8M17.6 7.2a6.8 6.8 0 0 1 0 9.6"/>',
  mute: '<path d="M4 9.6h3.2l4.3-3.4v11.6l-4.3-3.4H4z"/><path d="m15.8 9.6 4.8 4.8M20.6 9.6l-4.8 4.8"/>',
  leaf: '<path d="M5.5 18.5C5.3 10.8 10 5.9 18.8 5.2 18.4 13.9 13.5 18.7 5.5 18.5Z"/><path d="M5.5 18.5 13 11"/>',
  full: '<path d="M4.5 9V4.5H9M19.5 9V4.5H15M4.5 15v4.5H9M19.5 15v4.5H15"/>',
  clock: '<circle cx="12" cy="12" r="8"/><path d="M12 7.6V12l3 2"/>',
  cup: '<path d="M5 9.5h10.5V14a4.8 4.8 0 0 1-4.8 4.8h-.9A4.8 4.8 0 0 1 5 14z"/><path d="M15.5 10.8h1.4a2.4 2.4 0 0 1 0 4.8h-1.4"/><path d="M8.6 3.8c-.9.9.9 1.8 0 3.2M11.8 3.8c-.9.9.9 1.8 0 3.2"/>',
  sofa: '<path d="M5.5 11V8.6a2.4 2.4 0 0 1 2.4-2.4h8.2a2.4 2.4 0 0 1 2.4 2.4V11"/><path d="M3.8 12.6a1.6 1.6 0 0 1 3.2 0v2.2h10v-2.2a1.6 1.6 0 0 1 3.2 0v5.2H3.8z"/><path d="M6 17.8v1.6M18 17.8v1.6"/>',
  reset: '<path d="M6.6 8.4A6.8 6.8 0 1 1 5.3 14"/><path d="M5.6 4.4v4.3h4.3"/>',
  skip: '<path d="M5.5 7v10l6.5-5zM12.5 7v10l6.5-5z"/>',
  pause: '<path d="M9.2 6.5v11M14.8 6.5v11"/>',
  play: '<path d="M8.6 6.2v11.6l9.4-5.8z"/>',
  note: '<rect x="5.5" y="5" width="13" height="15.5" rx="2"/><path d="M9.2 3.5h5.6v3H9.2zM8.6 11h6.8M8.6 14h6.8M8.6 17h4.2"/>',
  next: '<path d="m9.5 5.8 6.2 6.2-6.2 6.2"/>',
  down: '<path d="m7.2 10 4.8 4.8 4.8-4.8"/>',
  plus: '<path d="M12 6.2v11.6M6.2 12h11.6"/>',
  more: '<circle cx="6.5" cy="12" r="1" class="dot"/><circle cx="12" cy="12" r="1" class="dot"/><circle cx="17.5" cy="12" r="1" class="dot"/>',
  close: '<path d="m6.5 6.5 11 11M17.5 6.5l-11 11"/>',
  clear: '<circle cx="12" cy="12" r="3.6"/><path d="M12 3.5v2M12 18.5v2M3.5 12h2M18.5 12h2M6 6l1.4 1.4M16.6 16.6 18 18M6 18l1.4-1.4M16.6 7.4 18 6"/>',
  cloudy: '<path d="M7.4 18.5a4 4 0 0 1-.5-8 5.6 5.6 0 0 1 10.8 1.5 3.3 3.3 0 0 1-.3 6.5z"/>',
  rain: '<path d="M7.4 15a4 4 0 0 1-.5-8 5.6 5.6 0 0 1 10.8 1.5 3.3 3.3 0 0 1-.3 6.5z"/><path d="m9 17.5-1 2.5M13 17.5l-1 2.5M17 17.5l-1 2.5"/>',
  snow: '<path d="M7.4 15a4 4 0 0 1-.5-8 5.6 5.6 0 0 1 10.8 1.5 3.3 3.3 0 0 1-.3 6.5z"/><path d="M9 18.6h.01M13 19.6h.01M16.5 18.2h.01"/>',
  thunder: '<path d="M7.4 15a4 4 0 0 1-.5-8 5.6 5.6 0 0 1 10.8 1.5 3.3 3.3 0 0 1-.3 6.5z"/><path d="m12.6 15.2-2 3.3h3l-1.8 3"/>',
};
OT.icon = (k, cls = "") => `<svg class="ic${cls ? " " + cls : ""}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[k] || ""}</svg>`;
OT.reduced = () => !!(window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
// 音量などのつまみ：左から つまみ までを色で（--p）
OT.rangeFill = (r) => {
  const lo = +r.min || 0, hi = +r.max || 100;
  r.style.setProperty("--p", `${((+r.value - lo) / (hi - lo)) * 100}%`);
};
// 見えている .cascade の中の行に、上から順の番号（--i）をつけて、右から順に出す（12/7 の板と同じ。番号は 14 まで）
OT.cascade = (within) => {
  clearTimeout(within.ctm);
  const groups = new Set([...within.querySelectorAll(".cascade")].filter((g) => g.offsetParent !== null));
  if (within.classList.contains("cascade")) groups.add(within);
  let i = 0;
  for (const g of groups) {
    g.classList.remove("is-rising");
    for (const c of g.children) if (!c.hidden) c.style.setProperty("--i", Math.min(i++, 14));
  }
  void within.offsetWidth; // いちど止めてから、もう一度動かす
  for (const g of groups) g.classList.add("is-rising");
  within.ctm = setTimeout(() => groups.forEach((g) => g.classList.remove("is-rising")), 1300);
};
