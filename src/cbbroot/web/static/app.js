/* cbbroot. Finds teams from the masthead, and on a team's page draws the
   parts that change with the measure picked: the bracket path, what the team
   needs from its own games, the week's slate and the charts. Live scores come
   from ESPN's scoreboard, read by the browser itself. */
"use strict";

const BOOT = window.CBB || {};
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const LABELS = {
  make_field: "Make the field", at_large: "At-large bid", win_conf_tourney: "Conference tournament",
  win_reg_season: "Regular-season title", conf_top4: "Top-4 conference seed", top4_seed: "Top-4 seed",
  one_seed: "1 seed", reach_r32: "Round of 32", reach_s16: "Sweet 16", reach_e8: "Elite Eight",
  reach_f4: "Final Four", reach_final: "Title game", win_title: "National title",
};
// Measures whose zero means never: the results have settled them.
const SETTLED = new Set(["win_reg_season", "conf_top4", "win_conf_tourney"]);

function pct(x, d = 2, zero = false) {
  if (x == null || !Number.isFinite(x)) return "-";
  const step = Math.pow(10, -d);
  if (Math.abs(100 * x) < step / 2 && !(zero && x === 0)) return `<${step.toFixed(d)}%`;
  if (100 * x > 100 - step / 2 && x < 1) return `>${(100 - step).toFixed(d)}%`;
  return `${(100 * x).toFixed(d)}%`;
}
// An event for Analytics, when a build turned it on.
const track = (name, params = {}) => { try { if (window.gtag) window.gtag("event", name, params); } catch { /* blocked */ } };
const pts = (x) => `${x >= 0 ? "+" : "−"}${Math.abs(100 * x).toFixed(2)}`;

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

let STATE = null;
let statePromise = null;
function loadState() {
  statePromise = statePromise || getJSON("/data/state.json").then((s) => {
    STATE = s;
    STATE.byIdx = new Map(s.teams.map((t) => [t.idx, t]));
    return s;
  });
  return statePromise;
}
function teamOf(idx) {
  const t = STATE.byIdx.get(idx);
  if (t) return t;
  const o = STATE.others[idx] || ["?", ""];
  return { idx, name: o[0], abbr: o[1], logo: "", d1: false };
}
// ESPN draws each logo twice, once for a dark background.
const DARK = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
function logoHTML(t, size = 22) {
  if (!t.logo) return `<span class="lg nolg" style="width:${size}px;height:${size}px"></span>`;
  const src = DARK ? t.logo.replace("/teamlogos/ncaa/500/", "/teamlogos/ncaa/500-dark/") : t.logo;
  return `<img class="lg" src="${esc(src)}" alt="" width="${size}" height="${size}" loading="lazy">`;
}
function linkHTML(t, size = 22) {
  if (!t.slug) return `<span class="tl">${logoHTML(t, size)}<span>${esc(t.name)}</span></span>`;
  return `<a class="tl" href="/team/${t.slug}/">${logoHTML(t, size)}<span>${esc(t.name)}</span></a>`;
}
function gameOf(row) {
  const [id, day, week, home, away, neutral, conf, status, hp, ap, kind, ph, start, tv, timeSet] = row;
  return { id, day, week, home, away, neutral: !!neutral, conf: !!conf, status, hp, ap, kind, ph, start, tv, timeSet: !!timeSet };
}
function dayLabel(day) {
  const d = new Date(day + "T12:00:00");
  return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
}
function tipTime(g) {
  if (!g.start || !g.timeSet) return "";
  return new Date(g.start).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

// Finding a team, from the masthead or the front page.

function setupFind(input) {
  if (!input) return;
  const menu = input.id === "find" ? $("find-menu") : (() => {
    const m = document.createElement("ul");
    m.className = "menu"; m.hidden = true; m.setAttribute("role", "listbox");
    input.parentElement.style.position = "relative";
    input.insertAdjacentElement("afterend", m);
    return m;
  })();
  let hits = [], at = -1;
  const show = () => {
    const q = input.value.trim().toLowerCase();
    if (!STATE || !q) { menu.hidden = true; input.setAttribute("aria-expanded", "false"); return; }
    hits = STATE.teams.filter((t) => t.name.toLowerCase().includes(q) || (t.full || "").toLowerCase().includes(q)
      || (t.abbr || "").toLowerCase() === q)
      .sort((a, b) => (b.name.toLowerCase().startsWith(q) - a.name.toLowerCase().startsWith(q)) || a.name.localeCompare(b.name))
      .slice(0, 9);
    at = hits.length ? 0 : -1;
    menu.innerHTML = hits.map((t, i) => `<li role="option" data-i="${i}" aria-selected="${i === at}">${logoHTML(t, 20)}${esc(t.name)}<small>${esc(t.conf)}</small></li>`).join("")
      || `<li aria-disabled="true">No team by that name</li>`;
    menu.hidden = false;
    input.setAttribute("aria-expanded", "true");
  };
  const go = (t) => {
    if (!t) return;
    try { localStorage.setItem("cbbroot.team", t.slug); } catch { /* private mode */ }
    track("pick_team", { team: t.slug });
    location.href = `/team/${t.slug}/`;
  };
  input.addEventListener("focus", () => loadState().then(show));
  input.addEventListener("input", () => loadState().then(show));
  input.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
      ev.preventDefault();
      if (!hits.length) return;
      at = (at + (ev.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length;
      menu.querySelectorAll("li").forEach((li, i) => li.setAttribute("aria-selected", i === at));
    } else if (ev.key === "Enter") {
      ev.preventDefault();
      go(hits[Math.max(at, 0)]);
    } else if (ev.key === "Escape") {
      menu.hidden = true;
    }
  });
  menu.addEventListener("mousedown", (ev) => {
    const li = ev.target.closest("li[data-i]");
    if (li) go(hits[+li.dataset.i]);
  });
  input.addEventListener("blur", () => setTimeout(() => { menu.hidden = true; }, 150));
}

// A team's page.

let TEAM = null, LEAGUE = null, METRIC = "make_field", WEEK = null, SHOW_ALL = false, NEEDS_ALL = false;
const SWING_FALLBACK = "make_field";

function metricIndex(m) { return STATE.metrics.indexOf(m); }

function pickMetric(m, quiet = false) {
  if (!quiet && m !== METRIC) track("switch_measure", { measure: m });
  METRIC = m;
  document.querySelectorAll(".step, .chip").forEach((b) => b.setAttribute("aria-pressed", b.dataset.m === m));
  try { localStorage.setItem("cbbroot.metric", m); } catch { /* private mode */ }
  renderNext();
  renderNeeds();
  renderSlate();
  renderRecords();
  renderToday();
  renderLast();
  renderHist();
}

// The next game, in the band: who and when, the chance to win it, and the
// chosen measure after each result.
function renderNext() {
  const box = $("nextup");
  if (!box) return;
  const mi = metricIndex(METRIC);
  const byId = new Map(TEAM.own.map((o) => [o.id, o]));
  const g = STATE.games.map(gameOf).filter((x) => byId.has(x.id) && x.status === 0)
    .sort((a, b) => (a.start || a.day).localeCompare(b.start || b.day))[0];
  if (!g) { box.hidden = true; return; }
  const o = byId.get(g.id);
  const home = g.home === TEAM.idx;
  const opp = teamOf(home ? g.away : g.home);
  const chance = g.ph == null ? null : (home ? g.ph : 1 - g.ph);
  const when = `${dayLabel(g.day)}${tipTime(g) ? `, ${tipTime(g)}` : ""}`;
  const plate = opp.logo ? `<span class="pl"><img src="${esc(opp.logo)}" alt="" width="26" height="26"></span>` : "";
  const z = SETTLED.has(METRIC);
  box.innerHTML = `<p class="nx-h"><span>Next</span><span>${esc(when)}</span></p>
    <div class="nx-m">${plate}<span class="nx-o"><span class="at">${home || g.neutral ? "vs" : "at"}</span> ${opp.slug ? `<a href="/team/${opp.slug}/">${esc(opp.name)}</a>` : esc(opp.name)}</span>
      ${chance == null ? "" : `<b title="Chance to win">${pct(chance, 0)}</b>`}</div>
    <p class="nx-k">${esc(LABELS[METRIC])}</p>
    <div class="nx-s"><span class="w">Win <b>${pct(o.win[mi], 2, z)}</b></span><span class="l">Loss <b>${pct(o.loss[mi], 2, z)}</b></span></div>`;
  box.hidden = false;
}

// The race a team is really in: the bracket for a team that can make it,
// its conference tournament for one that cannot otherwise.
function fitMetric() {
  const h = TEAM.headline;
  let saved = null;
  try { saved = localStorage.getItem("cbbroot.metric"); } catch { /* private mode */ }
  if (saved && h[saved] && h[saved].p > 0.003 && h[saved].p < 0.997) return saved;
  for (const m of ["make_field", "top4_seed", "one_seed", "reach_s16", "reach_f4", "win_title"]) {
    const p = h[m].p;
    if (p > 0.02 && p < 0.97) return m;
  }
  return h.make_field.p >= 0.97 ? "win_title" : "win_conf_tourney";
}

function scaleFor(vals) {
  const top = Math.max(...vals, 0.01);
  const steps = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1];
  const hi = steps.find((s) => s >= top) || 1;
  return { lo: 0, hi };
}

function renderNeeds() {
  const list = $("needs-list");
  if (!list) return;
  const mi = metricIndex(METRIC);
  const now = TEAM.headline[METRIC].p;
  const byId = new Map(TEAM.own.map((o) => [o.id, o]));
  const games = STATE.games.map(gameOf).filter((g) => byId.has(g.id)).sort((a, b) => (a.start || a.day).localeCompare(b.start || b.day));
  $("needs-key").innerHTML = `<span>${esc(LABELS[METRIC])}</span><span><i class="k-win"></i>after a win</span><span><i class="k-loss"></i>after a loss</span><span><i class="k-now"></i>now ${pct(now, 2, SETTLED.has(METRIC))}</span>`;
  if (!games.length) {
    list.innerHTML = `<p class="empty">No games left before the conference tournament.</p>`;
    return;
  }
  const vals = [now];
  games.forEach((g) => { const o = byId.get(g.id); vals.push(o.win[mi], o.loss[mi]); });
  const { lo, hi } = scaleFor(vals);
  const x = (v) => (100 * (Math.min(Math.max(v, lo), hi) - lo) / (hi - lo)).toFixed(2);
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => `<span style="left:${100 * f}%">${+(100 * (lo + (hi - lo) * f)).toFixed(1)}%</span>`).join("");
  let rows = `<div class="needs-scale" aria-hidden="true"><span>Date</span><span>Opponent</span><span class="num">Win</span><span class="ticks">${ticks}</span></div>`;
  for (const g of games) {
    const o = byId.get(g.id);
    const home = g.home === TEAM.idx;
    const opp = teamOf(home ? g.away : g.home);
    const where = home ? "vs" : (g.neutral ? "vs" : "at");
    const chance = g.ph == null ? null : (home ? g.ph : 1 - g.ph);
    const w = o.win[mi], l = o.loss[mi];
    const left = Math.min(+x(w), +x(l)), right = Math.max(+x(w), +x(l));
    rows += `<div class="needs-row" data-game="${g.id}">
      <span class="d">${esc(dayLabel(g.day))}<br><span class="tip">${esc(tipTime(g))}</span></span>
      <span class="o"><span class="at">${where}</span>${linkHTML(opp, 20)}</span>
      <span class="w">${chance == null ? "" : pct(chance, 0)}</span>
      <span class="db" title="${esc(LABELS[METRIC])}: ${pct(w)} after a win, ${pct(l)} after a loss">
        <span class="span" style="left:${left}%;width:${right - left}%"></span>
        <span class="now" style="left:${x(now)}%"></span>
        <span class="dot loss" style="left:${x(l)}%"></span><span class="dot win" style="left:${x(w)}%"></span>
      </span></div>`;
  }
  list.innerHTML = rows;
  // A season's worth of games: the next eight, and the rest a click away.
  const all = list.querySelectorAll(".needs-row");
  if (all.length > 8 && !NEEDS_ALL) {
    all.forEach((r, i) => { if (i >= 8) r.hidden = true; });
    list.insertAdjacentHTML("beforeend", `<button type="button" class="more" id="needs-more">All ${all.length} games left</button>`);
    $("needs-more").onclick = () => { NEEDS_ALL = true; renderNeeds(); };
  }
}

function swingFor(row, m) {
  const k = TEAM.slate.metrics.indexOf(m);
  const j = k >= 0 ? k : TEAM.slate.metrics.indexOf(SWING_FALLBACK);
  const h = row.h[j], a = row.a[j];
  return { h, a, d: (h ?? 0) - (a ?? 0), sig: row.s[j] === "1" };
}

function renderWeeks() {
  const seg = $("weekseg");
  if (!seg) return;
  const weeks = STATE.window.filter((w) => STATE.weeks[w]);
  seg.innerHTML = weeks.map((w) => {
    const start = new Date(STATE.weeks[w][0] + "T12:00:00");
    const label = w === STATE.current_week ? "This week" : `Week of ${start.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`;
    return `<button type="button" data-w="${w}" aria-pressed="${w === WEEK}">${esc(label)}</button>`;
  }).join("");
  seg.onclick = (ev) => {
    const b = ev.target.closest("button[data-w]");
    if (!b) return;
    WEEK = +b.dataset.w;
    SHOW_ALL = false;
    renderWeeks();
    renderSlate();
  };
}

function renderSlate() {
  const list = $("slate-list");
  if (!list) return;
  const m = TEAM.slate.metrics.includes(METRIC) ? METRIC : SWING_FALLBACK;
  $("slate-title").textContent = m === METRIC ? "Who to root for" : `Who to root for: ${LABELS[m]}`;
  const games = new Map(STATE.games.map((r) => [r[0], gameOf(r)]));
  const rows = TEAM.slate.games.map((r) => ({ r, g: games.get(r.id), s: swingFor(r, m) }))
    .filter((x) => x.g && x.g.week === WEEK && x.g.status === 0);
  rows.sort((a, b) => (b.s.sig - a.s.sig) || (Math.abs(b.s.d) - Math.abs(a.s.d)));
  if (!rows.length) {
    list.innerHTML = `<p class="empty">No game this week moves ${esc(TEAM.team)}'s ${esc(LABELS[m].toLowerCase())} odds.</p>`;
    return;
  }
  const shown = SHOW_ALL ? rows : rows.filter((x) => x.s.sig).slice(0, 30);
  // With nothing significant, the games likeliest to matter: a long shot's
  // rare result rests on a handful of simulated seasons, so it is left out,
  // and the rest go by swing times the spread of the result.
  const open = (g) => g.ph != null && g.ph > 0.03 && g.ph < 0.97;
  const weight = (x) => Math.abs(x.s.d) * Math.sqrt(x.g.ph * (1 - x.g.ph));
  const list2 = shown.length ? shown
    : rows.filter((x) => open(x.g) || x.g.home === TEAM.idx || x.g.away === TEAM.idx)
      .sort((a, b) => weight(b) - weight(a)).slice(0, 8);
  // Each game against the team's chance now: what it gains if the side to
  // root for wins, what it loses if not, on one scale for the whole list.
  const now = (TEAM.headline[m] || {}).p ?? 0;
  const sides = (s) => {
    const rootHome = s.d >= 0;
    return { gain: (rootHome ? s.h : s.a) - now, loss: (rootHome ? s.a : s.h) - now };
  };
  const ext = Math.max(...list2.map((x) => { const v = sides(x.s); return Math.max(Math.abs(v.gain), Math.abs(v.loss)); }), 1e-6);
  const w = (v) => `${(100 * Math.min(1, Math.abs(v) / ext)).toFixed(1)}%`;
  const byDay = new Map();
  for (const x of list2.sort((a, b) => a.g.day.localeCompare(b.g.day) || (Math.abs(b.s.d) - Math.abs(a.s.d)))) {
    if (!byDay.has(x.g.day)) byDay.set(x.g.day, []);
    byDay.get(x.g.day).push(x);
  }
  let out = `<div class="torkey" aria-hidden="true"><span><i class="k-loss"></i>if they lose</span><span><i class="k-gain"></i>if they win</span></div>`;
  for (const [day, xs] of byDay) {
    out += `<h3 class="day">${esc(dayLabel(day))}</h3>`;
    for (const { g, s } of xs) {
      const rootHome = s.d >= 0;
      const root = teamOf(rootHome ? g.home : g.away), other = teamOf(rootHome ? g.away : g.home);
      const own = g.home === TEAM.idx || g.away === TEAM.idx;
      const pRoot = g.ph == null ? null : (rootHome ? g.ph : 1 - g.ph);
      const at = g.neutral ? "vs" : (rootHome ? "vs" : "at");
      const v = sides(s);
      out += `<div class="game${s.sig ? "" : " weak"}${own ? " own" : ""}" data-game="${g.id}">
        <div class="gm">
          <div class="root">${linkHTML(root, 22)}${pRoot == null ? "" : `<span class="wp" title="Chance to win">${pct(pRoot, 0)}</span>`}</div>
          <div class="other"><span class="at">${at}</span>${linkHTML(other, 18)}<span class="meta2" data-live="${g.id}">${esc(tipTime(g))}${g.tv ? " " + esc(g.tv) : ""}</span></div>
        </div>
        <div class="tor" title="${esc(LABELS[m])}: ${pct(now + v.gain)} if ${esc(root.name)} wins, ${pct(now + v.loss)} if not">
          <em class="lo">${pts(v.loss)}</em><span class="tlose"><i style="width:${w(Math.min(0, v.loss))}"></i></span><span class="twin"><i style="width:${w(Math.max(0, v.gain))}"></i></span><em class="hi">${pts(v.gain)}</em>
        </div>
      </div>`;
    }
  }
  if (!SHOW_ALL && rows.length > list2.length) {
    out += `<button type="button" class="more" id="more">All ${rows.length} games</button>`;
  }
  list.innerHTML = out;
  const more = $("more");
  if (more) more.onclick = () => { SHOW_ALL = true; renderSlate(); };
  paintLive();
}

function renderSeeds() {
  const box = $("seed-chart");
  if (!box) return;
  const lines = TEAM.lines;
  const cols = [...Array(16).keys()].map((k) => ({ label: String(k + 1), p: lines[k + 1], cls: "" }));
  cols.push({ label: "OR", p: lines[17], cls: "or" }, { label: "Out", p: lines[0], cls: "out" });
  const top = Math.max(...cols.map((c) => c.p), 1e-6);
  const mode = cols.slice(0, 16).reduce((b, c, i) => (c.p > cols[b].p ? i : b), 0);
  box.innerHTML = `<div class="seedbars" role="img" aria-label="Chance of each seed line">${cols.map((c, i) =>
    `<span class="sb ${c.cls}${i === mode && c.p > 0 ? " mode" : ""}" title="${c.label === "OR" ? "Lost in the opening round" : c.label === "Out" ? "Not in the field" : "Seed " + c.label}: ${pct(c.p)}"><i style="height:${(100 * c.p / top).toFixed(1)}%"></i></span>`).join("")}</div>
    <div class="seedlabels">${cols.map((c) => `<span>${c.label}</span>`).join("")}</div>
    <p class="chart-note">Likeliest: ${lines[mode + 1] > 0 ? `a ${mode + 1} seed, ${pct(lines[mode + 1])}` : "out of the field"}. Out of the field ${pct(lines[0])}; out in the opening round ${pct(lines[17])}.</p>`;
}

function renderRecords() {
  const box = $("rec-chart");
  if (!box) return;
  const mi = metricIndex(METRIC);
  const rows = Object.entries(TEAM.wins).map(([w, v]) => ({ w: +w, f: v[0], p: v[1 + mi] }))
    .filter((r) => r.f >= 0.004).sort((a, b) => b.w - a.w);
  const games = STATE.games.map(gameOf).filter((g) => g.kind === 0 && (g.home === TEAM.idx || g.away === TEAM.idx)).length;
  const topF = Math.max(...rows.map((r) => r.f), 1e-6);
  box.innerHTML = `<div class="recrows">${rows.map((r) =>
    `<div class="recrow"><span>${r.w}-${games - r.w}</span><span class="rb" title="${pct(r.f)} of seasons end ${r.w}-${games - r.w}; ${esc(LABELS[METRIC])} then ${pct(r.p)}"><i style="width:${(100 * r.f / topF).toFixed(1)}%"></i><u style="width:${(100 * r.p * r.f / topF).toFixed(1)}%"></u></span><b>${pct(r.p, 2, SETTLED.has(METRIC))}</b></div>`).join("")}</div>
    <p class="chart-note">Bar: how often each record happens. Dark: how often with ${esc(LABELS[METRIC].toLowerCase())}.</p>`;
}

function renderRace() {
  const box = $("race-table");
  if (!box) return;
  const me = STATE.byIdx.get(TEAM.idx);
  const cols = LEAGUE.metrics;
  const iReg = cols.indexOf("win_reg_season"), iAuto = cols.indexOf("win_conf_tourney"), iField = cols.indexOf("make_field");
  const rows = LEAGUE.rows.filter((r) => (STATE.byIdx.get(r[0]) || {}).conf === me.conf)
    .sort((a, b) => b[1 + iAuto] - a[1 + iAuto]);
  box.innerHTML = `<table class="race-t"><thead><tr><th>Team</th><th class="num">Reg.</th><th class="num">Tourn.</th><th class="num">Field</th></tr></thead><tbody>${rows.map((r) => {
    const t = STATE.byIdx.get(r[0]);
    return `<tr class="${r[0] === TEAM.idx ? "me" : ""}"><td>${linkHTML(t, 18)}</td><td class="num">${pct(r[1 + iReg], 2, true)}</td><td class="num">${pct(r[1 + iAuto], 2, true)}</td><td class="num">${pct(r[1 + iField])}</td></tr>`;
  }).join("")}</tbody></table>`;
}

// The day before, as it went: each game that moved this team's odds, with
// the result and how far it moved them from that morning's odds.

const localDay = (d = new Date()) => d.toLocaleDateString("en-CA");
function dayName(iso) {
  const today = new Date(localDay() + "T12:00:00");
  const d = new Date(iso + "T12:00:00");
  const back = Math.round((today - d) / 86400000);
  return back === 1 ? "Last night" : d.toLocaleDateString(undefined, { weekday: "long" });
}

function renderLast() {
  const box = $("last");
  const L = TEAM && TEAM.last;
  if (!box || !L || !L.games || !L.games.length) { if (box) box.hidden = true; return; }
  const m = L.metrics.includes(METRIC) ? METRIC : SWING_FALLBACK;
  const k = L.metrics.indexOf(m);
  const before = L.before[m];
  const rows = [];
  for (const r of L.games) {
    const g = gameOfId(r.id);
    if (!g || g.status === 0) continue;
    const after = g.status === 1 ? r.h[k] : r.a[k];
    if (after == null || before == null) continue;
    const own = g.home === TEAM.idx || g.away === TEAM.idx;
    const ch = after - before;
    if (!own && Math.abs(ch) < 0.0005) continue;
    rows.push({ g, ch, own });
  }
  if (!rows.length) { box.hidden = true; return; }
  rows.sort((a, b) => (b.own - a.own) || (Math.abs(b.ch) - Math.abs(a.ch)));
  $("last-title").textContent = dayName(L.day);
  $("last-key").textContent = `${LABELS[m]}, ${pct(before, 2, SETTLED.has(m))} that morning`;
  $("last-list").innerHTML = rows.slice(0, 7).map(({ g, ch, own }) => {
    const homeWon = g.status === 1;
    const w = teamOf(homeWon ? g.home : g.away), l = teamOf(homeWon ? g.away : g.home);
    const ws = homeWon ? g.hp : g.ap, ls = homeWon ? g.ap : g.hp;
    return `<li class="${own ? "own" : ""}"><span class="res">${linkHTML(w, 20)}<b>${ws}-${ls}</b><span class="at">over</span>${linkHTML(l, 20)}</span>
      <span class="ch ${ch >= 0 ? "up" : "down"}">${pts(ch)}</span></li>`;
  }).join("");
  box.hidden = false;
}

// The season so far: the chosen measure, a point a day.

function renderHist() {
  const box = $("hist");
  const H = TEAM && TEAM.history;
  if (!box || !H || !H.days || !H.v) { if (box) box.hidden = true; return; }
  const m = H.metrics.includes(METRIC) ? METRIC : "make_field";
  const k = H.metrics.indexOf(m);
  const first = new Date(H.days[0] + "T12:00:00");
  const pts2 = H.v.map((row, i) => (row ? { x: Math.round((new Date(H.days[i] + "T12:00:00") - first) / 86400000), y: row[k] / 10000, day: H.days[i] } : null))
    .filter(Boolean);
  if (pts2.length < 2) { box.hidden = true; return; }
  const W = 320, Hh = 132, L = 38, R = 8, T = 10, B = 22;
  const span = Math.max(1, pts2[pts2.length - 1].x);
  // Zoomed to the stretch the line covers, on round numbers.
  const ys = pts2.map((p) => p.y);
  const hiRaw = Math.max(...ys), loRaw = Math.min(...ys);
  const step = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5].find((s) => s >= Math.max(hiRaw - loRaw, 0.01) / 2) || 0.5;
  const top = Math.min(1, Math.max(step, Math.ceil(hiRaw / step) * step));
  let lo = Math.max(0, Math.floor(loRaw / step) * step);
  if (top - lo < step) lo = Math.max(0, top - step);
  const X = (x) => L + (W - L - R) * x / span;
  const Y = (y) => T + (Hh - T - B) * (1 - (y - lo) / ((top - lo) || 1));
  const path = pts2.map((p, i) => `${i ? "L" : "M"}${X(p.x).toFixed(1)},${Y(p.y).toFixed(1)}`).join("");
  const last = pts2[pts2.length - 1];
  const fmt = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { month: "short", day: "numeric" });
  const grid = [lo, (lo + top) / 2, top].map((v) =>
    `<line x1="${L}" x2="${W - R}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" class="hg"/><text x="${L - 6}" y="${(Y(v) + 4).toFixed(1)}" text-anchor="end" class="ht">${+(100 * v).toFixed(1)}%</text>`).join("");
  $("hist-key").textContent = LABELS[m];
  $("hist-chart").innerHTML = `<svg viewBox="0 0 ${W} ${Hh}" class="histsvg" role="img" aria-label="${esc(LABELS[m])} by day this season, now ${pct(last.y)}">
    ${grid}<path d="${path}" class="hl"/><circle cx="${X(last.x).toFixed(1)}" cy="${Y(last.y).toFixed(1)}" r="3.5" class="hd"/>
    <text x="${L}" y="${Hh - 6}" class="ht">${fmt(pts2[0].day)}</text><text x="${W - R}" y="${Hh - 6}" text-anchor="end" class="ht">${fmt(last.day)}</text></svg>`;
  const svg = $("hist-chart").querySelector("svg");
  const mark = document.createElementNS("http://www.w3.org/2000/svg", "g");
  svg.appendChild(mark);
  svg.addEventListener("pointermove", (e) => {
    const r = svg.getBoundingClientRect();
    const vx = (e.clientX - r.left) * W / r.width;
    const p = pts2.reduce((a, b) => (Math.abs(X(b.x) - vx) < Math.abs(X(a.x) - vx) ? b : a));
    const x = X(p.x).toFixed(1), y = Y(p.y).toFixed(1), right = X(p.x) > W / 2;
    mark.innerHTML = `<line x1="${x}" x2="${x}" y1="${T}" y2="${Hh - B}" class="hxl"/><circle cx="${x}" cy="${y}" r="3.5" class="hd"/>
      <text x="${right ? +x - 6 : +x + 6}" y="${T + 8}" text-anchor="${right ? "end" : "start"}" class="hxt">${fmt(p.day)}: ${pct(p.y)}</text>`;
  });
  svg.addEventListener("pointerleave", () => { mark.innerHTML = ""; });
  box.hidden = false;
}

// The front page, for a reader who has picked a team before: its number,
// how it moved since the day before, and the next games to root for.

async function minePanel() {
  const box = $("mine");
  if (!box) return;
  let s = null;
  try { s = localStorage.getItem("cbbroot.team"); } catch { /* private mode */ }
  if (!s) return;
  let team;
  try {
    [, team] = await Promise.all([loadState(), getJSON(`/data/team/${s}.json`)]);
  } catch { return; }
  TEAM = team;
  const t = STATE.byIdx.get(team.idx);
  if (!t) return;
  const m = fitMetric();
  const p = team.headline[m].p;
  let change = "";
  const H = team.history;
  if (H && H.metrics.includes(m)) {
    const k = H.metrics.indexOf(m);
    const rows = H.v.filter(Boolean);
    if (rows.length >= 2) {
      const d = (rows[rows.length - 1][k] - rows[rows.length - 2][k]) / 10000;
      if (Math.abs(d) >= 0.0001) change = `${pts(d)} since the day before`;
    }
  }
  // The next day with games for it: its own, then the ones to root for.
  const today = localDay();
  const games = new Map(STATE.games.map((r) => [r[0], gameOf(r)]));
  const ahead = TEAM.slate.games.map((r) => ({ r, g: games.get(r.id) }))
    .filter((x) => x.g && x.g.status === 0 && x.g.day >= today);
  const sm = TEAM.slate.metrics.includes(m) ? m : SWING_FALLBACK;
  // The first day with a game that matters to it: its own, or one to root for.
  const worth = ahead.map((x) => ({ ...x, s: swingFor(x.r, sm) }))
    .filter((x) => x.s.sig || x.g.home === TEAM.idx || x.g.away === TEAM.idx);
  const day = worth.map((x) => x.g.day).sort()[0];
  const list = worth.filter((x) => x.g.day === day)
    .sort((a, b) => ((b.g.home === TEAM.idx || b.g.away === TEAM.idx) - (a.g.home === TEAM.idx || a.g.away === TEAM.idx)) || (Math.abs(b.s.d) - Math.abs(a.s.d)))
    .slice(0, 4);
  const when = day ? (day === today ? "Today" : new Date(day + "T12:00:00").toLocaleDateString(undefined, { weekday: "long" })) : "";
  const items = list.map(({ g, s: sw }) => {
    const rootHome = sw.d >= 0;
    const own = g.home === TEAM.idx || g.away === TEAM.idx;
    const root = teamOf(own ? TEAM.idx : (rootHome ? g.home : g.away));
    const other = teamOf(own ? (g.home === TEAM.idx ? g.away : g.home) : (rootHome ? g.away : g.home));
    return `<li><span><span class="root">${esc(root.name)}</span> <span class="at">${own ? "vs" : "over"}</span> ${esc(other.name)}${tipTime(g) ? ` <span class="at">${esc(tipTime(g))}</span>` : ""}</span><b>${pts(Math.abs(sw.d))}</b></li>`;
  }).join("");
  // The band's colours: white text on a dark colour, dark on a light one.
  const hex = (t.color || "#4e6a82").replace("#", "");
  const lin = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
  const [r, g2, b] = [0, 2, 4].map((i) => lin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const lum = 0.2126 * r + 0.7152 * g2 + 0.0722 * b;
  box.classList.add(1.05 / (lum + 0.05) >= (lum + 0.05) / 0.065 ? "on-dark" : "on-light");
  box.style.setProperty("--team", `#${hex}`);
  const crest = t.logo ? `<span class="pl"><img src="${esc(t.logo)}" alt="" width="34" height="34"></span>` : "";
  box.innerHTML = `<div class="mine-head">${crest}<h2><a href="/team/${t.slug}/">${esc(t.name)}</a></h2>
      <span class="mine-p"><b>${pct(p, 2, SETTLED.has(m))}</b><span>${esc(LABELS[m])}${change ? `, ${change}` : ""}</span></span></div>
    ${items ? `<ol aria-label="${esc(when)}'s games to root for">${items}</ol>` : ""}
    <a class="mine-more" href="/team/${t.slug}/">${esc(t.name)}'s full guide</a>`;
  box.hidden = false;
}

// Live scores, read from ESPN by the browser: every 20 seconds while a game
// on the page is on, every three minutes otherwise, paused in a hidden tab.

let LIVE = new Map(), liveTimer = null;
const SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?groups=50&limit=500";

async function pollLive() {
  clearTimeout(liveTimer);
  if (document.hidden) { liveTimer = setTimeout(pollLive, 30000); return; }
  let anyLive = false;
  try {
    const board = await fetch(SCOREBOARD, { cache: "no-store" }).then((r) => r.json());
    for (const ev of board.events || []) {
      const c = ev.competitions[0];
      const st = c.status || {};
      const home = c.competitors.find((x) => x.homeAway === "home"), away = c.competitors.find((x) => x.homeAway === "away");
      const state = st.type ? st.type.state : "pre";
      if (state === "in") anyLive = true;
      LIVE.set(String(ev.id), { state, hp: +home.score, ap: +away.score, clock: st.displayClock, period: st.period, detail: st.type ? st.type.shortDetail : "" });
    }
    paintLive();
  } catch { /* offline or blocked: the build's numbers stand */ }
  liveTimer = setTimeout(pollLive, anyLive ? 20000 : 180000);
}

function paintLive() {
  document.querySelectorAll("[data-live]").forEach((el) => {
    const l = LIVE.get(el.dataset.live);
    if (!l || l.state === "pre") return;
    const g = gameOfId(el.dataset.live);
    if (!g) return;
    const h = teamOf(g.home), a = teamOf(g.away);
    const score = `${esc(a.abbr || a.name)} ${l.ap}, ${esc(h.abbr || h.name)} ${l.hp}`;
    el.innerHTML = l.state === "in" ? `<span class="live">${score} ${esc(l.detail)}</span>` : `${score} final`;
  });
  renderToday();
}
// The chosen measure with today's results: the build's number moved by each
// game finished since, its result against its pregame chance times what it
// is worth to this team. A game still on counts once it ends. It adds the
// games' effects, and the next build's number replaces it.
function todayOdds() {
  const mi = metricIndex(METRIC), k = TEAM.slate.metrics.indexOf(METRIC);
  const own = new Map(TEAM.own.map((o) => [o.id, o]));
  const slate = new Map(TEAM.slate.games.map((r) => [r.id, r]));
  const base = TEAM.headline[METRIC].p;
  let p = base, n = 0;
  for (const [id, l] of LIVE) {
    if (l.state !== "post" || l.hp === l.ap) continue;
    const g = gameOfId(id);
    if (!g || g.status !== 0 || g.ph == null) continue;
    let ifHome, ifAway;
    const o = own.get(g.id), r = slate.get(g.id);
    if (o) {
      const home = g.home === TEAM.idx;
      [ifHome, ifAway] = home ? [o.win[mi], o.loss[mi]] : [o.loss[mi], o.win[mi]];
    } else if (r && k >= 0) {
      [ifHome, ifAway] = [r.h[k], r.a[k]];
    }
    if (ifHome == null || ifAway == null) continue;
    p += ((l.hp > l.ap ? 1 : 0) - g.ph) * (ifHome - ifAway);
    n++;
  }
  return n ? { p: Math.min(1, Math.max(0, p)), base } : null;
}

function renderToday() {
  const el = $("today");
  if (!el || !TEAM) return;
  const t = todayOdds();
  el.hidden = !t;
  if (!t) return;
  el.innerHTML = `${esc(LABELS[METRIC])} with today's results <b>${pct(t.p, 2, SETTLED.has(METRIC))}</b>`
    + `<span class="chg">${pts(t.p - t.base)}</span>`;
}

let GAME_INDEX = null;
function gameOfId(id) {
  if (!GAME_INDEX) GAME_INDEX = new Map(STATE.games.map((r) => [String(r[0]), gameOf(r)]));
  return GAME_INDEX.get(String(id));
}

async function teamPage() {
  const root = document.querySelector(".team[data-slug]");
  if (!root) return;
  try { localStorage.setItem("cbbroot.team", root.dataset.slug); } catch { /* private mode */ }
  try {
    const [, league, team] = await Promise.all([loadState(), getJSON("/data/league.json"),
      getJSON(`/data/team/${root.dataset.slug}.json`)]);
    LEAGUE = league;
    TEAM = team;
  } catch (err) {
    const box = $("slate-list");
    if (box) box.innerHTML = `<p class="empty">The numbers could not be loaded. Reload the page to try again.</p>`;
    return;
  }
  WEEK = STATE.window.includes(STATE.default_week) ? STATE.default_week : STATE.window[0];
  {
    const games = new Map(STATE.games.map((r) => [r[0], gameOf(r)]));
    const has = (w) => TEAM.slate.games.some((r) => { const g = games.get(r.id); return g && g.week === w && g.status === 0; });
    if (!has(WEEK)) WEEK = STATE.window.find(has) ?? WEEK;
  }
  // Once the bracket is out, the seed, the record and the conference race are settled.
  if (STATE.bracket) ["seeds", "records", "race"].forEach((id) => { if ($(id)) $(id).hidden = true; });
  document.querySelectorAll(".step, .chip").forEach((b) => b.addEventListener("click", () => pickMetric(b.dataset.m)));
  renderWeeks();
  renderSeeds();
  renderRace();
  pickMetric(fitMetric(), true);
  pollLive();
  document.addEventListener("visibilitychange", () => { if (!document.hidden) pollLive(); });
}

function markNav() {
  const here = location.pathname;
  document.querySelectorAll(".nav a").forEach((a) => {
    if (a.getAttribute("href") !== "/" && here.startsWith(a.getAttribute("href"))) a.setAttribute("aria-current", "page");
  });
}

function localTimes() {
  document.querySelectorAll("time[data-tip]").forEach((el) => {
    const t = el.dataset.tip && new Date(el.dataset.tip);
    if (!t || isNaN(t)) return;
    const time = t.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    el.textContent = el.textContent.trim() ? `${el.textContent}, ${time}` : time;
  });
}

// Hover. Any team link on any page opens a card with the team's season and
// its odds; anything else with a title shows it at once in the same style.
// Team links are known by their address, so no page has to mark them.

let ODDS = null, oddsPromise = null;
function loadOdds() {
  oddsPromise = oddsPromise || getJSON("/data/league.json").then((l) => {
    ODDS = new Map(l.rows.map((r) => [r[0], Object.fromEntries(l.metrics.map((m, i) => [m, r[i + 1]]))]));
    return ODDS;
  });
  return oddsPromise;
}
let BY_SLUG = null, GAMES_OF = null;
function teamIndex() {
  if (BY_SLUG) return;
  BY_SLUG = new Map(STATE.teams.map((t) => [t.slug, t]));
  GAMES_OF = new Map();
  for (const r of STATE.games) {
    const g = gameOf(r);
    for (const i of [g.home, g.away]) {
      if (!GAMES_OF.has(i)) GAMES_OF.set(i, []);
      GAMES_OF.get(i).push(g);
    }
  }
  for (const list of GAMES_OF.values()) list.sort((a, b) => (a.start || a.day).localeCompare(b.start || b.day));
}
function slugOfLink(a) {
  if (!a || !a.pathname || a.closest("#tcard")) return null;
  const m = a.pathname.match(/^\/team\/([a-z0-9-]+)\/$/);
  return m ? m[1] : null;
}

function cardHTML(t, note) {
  const games = GAMES_OF.get(t.idx) || [];
  let w = 0, l = 0, cw = 0, cl = 0;
  const played = [], ahead = [];
  for (const g of games) {
    if (g.status === 0) { ahead.push(g); continue; }
    played.push(g);
    if (g.kind !== 0) continue;
    const won = (g.home === t.idx) === (g.status === 1);
    won ? w++ : l++;
    if (g.conf) won ? cw++ : cl++;
  }
  const where = (g) => (g.neutral ? "vs" : g.home === t.idx ? "vs" : "at");
  const results = played.slice(-5).map((g) => {
    const home = g.home === t.idx;
    const us = home ? g.hp : g.ap, them = home ? g.ap : g.hp;
    const won = home === (g.status === 1);
    const o = teamOf(home ? g.away : g.home);
    return `<li><b class="tc-r ${won ? "w" : "l"}">${won ? "W" : "L"}</b><span class="tc-s">${us}-${them}</span>
      <span class="tc-at">${where(g)}</span><span class="tc-o">${logoHTML(o, 16)}${esc(o.name)}</span></li>`;
  }).join("");
  const next = ahead.slice(0, 3).map((g) => {
    const home = g.home === t.idx;
    const o = teamOf(home ? g.away : g.home);
    const p = g.ph == null ? null : home ? g.ph : 1 - g.ph;
    return `<li><span class="tc-d">${esc(dayLabel(g.day).replace(/^\w+, /, ""))}</span>
      <span class="tc-at">${where(g)}</span><span class="tc-o">${logoHTML(o, 16)}${esc(o.name)}</span>
      <span class="tc-p">${p == null ? "" : pct(p, 0)}</span></li>`;
  }).join("");
  const odds = ODDS.get(t.idx) || {};
  const keys = STATE.bracket ? [["reach_s16", "Sweet 16"], ["reach_f4", "Final Four"], ["win_title", "Title"]]
    : [["make_field", "In the field"], ["reach_s16", "Sweet 16"], ["win_title", "Title"]];
  const stats = t.eligible === false
    ? `<p class="tc-none">Not eligible for the NCAA tournament this season.</p>`
    : `<div class="tc-odds">${keys.map(([k, label]) => `<span><b>${pct(odds[k])}</b><em>${label}</em>
        <i><u style="width:${(100 * (odds[k] || 0)).toFixed(1)}%"></u></i></span>`).join("")}</div>`;
  const ap = STATE.polls && STATE.polls.ap ? STATE.polls.ap[t.idx] : null;
  return `<div class="tc-head" style="--tc:${esc(t.color || "#4e6a82")}">${logoHTML(t, 30)}
      <div><b class="tc-name">${esc(t.name)}${ap ? `<span class="tc-rk">AP ${ap}</span>` : ""}</b>
      <span class="tc-sub">${w}-${l} (${cw}-${cl} ${esc(t.conf)})${t.bpi_rank ? `, BPI ${t.bpi_rank}` : ""}</span></div></div>
    ${note ? `<p class="tc-note">${esc(note)}</p>` : ""}
    ${stats}
    ${results ? `<h4>Last ${played.slice(-5).length}</h4><ol class="tc-list">${results}</ol>` : ""}
    ${next ? `<h4>Next</h4><ol class="tc-list">${next}</ol>` : ""}`;
}

let POINTER = "mouse";
document.addEventListener("pointerdown", (e) => { POINTER = e.pointerType; }, true);
const touched = () => POINTER === "touch";

let CARD_FOR = null;
function cardBox() {
  let box = $("tcard");
  if (!box) {
    box = document.createElement("div");
    box.id = "tcard";
    box.className = "tcard";
    box.hidden = true;
    box.setAttribute("role", "tooltip");
    document.body.appendChild(box);
  }
  return box;
}
function place(box, x, y, below = 18) {
  const r = box.getBoundingClientRect();
  let left = x + 16, top = y + below;
  if (left + r.width > innerWidth - 8) left = Math.max(8, x - r.width - 16);
  if (top + r.height > innerHeight - 8) top = Math.max(8, y - r.height - 12);
  box.style.left = `${left}px`;
  box.style.top = `${top}px`;
}
async function showCard(a, slug, x, y) {
  CARD_FOR = a;
  try { await Promise.all([loadState(), loadOdds()]); } catch { return; }
  if (CARD_FOR !== a) return;
  teamIndex();
  const t = BY_SLUG.get(slug);
  if (!t) return;
  hideTip();
  const box = cardBox();
  box.innerHTML = cardHTML(t, a.dataset.note || "");
  box.hidden = false;
  if (x == null) {
    const r = a.getBoundingClientRect();
    place(box, r.left, r.bottom, 6);
  } else {
    place(box, x, y);
  }
}
function hideCard() {
  CARD_FOR = null;
  const box = $("tcard");
  if (box) box.hidden = true;
}

// A title becomes an instant tip: the browser's own waits a second and
// cannot be styled.
function tipBox() {
  let box = $("ctip");
  if (!box) {
    box = document.createElement("div");
    box.id = "ctip";
    box.className = "ctip";
    box.hidden = true;
    box.setAttribute("role", "tooltip");
    document.body.appendChild(box);
  }
  return box;
}
function adoptTitle(el) {
  if (el.hasAttribute("title")) {
    el.dataset.tt = el.getAttribute("title");
    el.removeAttribute("title");
  }
}
let TIP_FOR = null;
function showTip(el, x, y) {
  adoptTitle(el);
  if (!el.dataset.tt) return;
  TIP_FOR = el;
  const box = tipBox();
  box.textContent = el.dataset.tt;
  box.hidden = false;
  if (x == null) {
    const r = el.getBoundingClientRect();
    place(box, r.left, r.bottom, 6);
  } else {
    place(box, x, y, 14);
  }
}
function hideTip() {
  TIP_FOR = null;
  const box = $("ctip");
  if (box) box.hidden = true;
}

function hoverTarget(node) {
  if (!node || !node.closest) return null;
  const a = node.closest("a[href]");
  const slug = slugOfLink(a);
  if (slug) return { kind: "team", el: a, slug };
  const el = node.closest("[title], [data-tt]");
  if (el && !el.closest("#tcard, #ctip, .menu") && el !== document.documentElement) return { kind: "tip", el };
  return null;
}

function setupHover() {
  // A team's numbers are on hand before the first card is asked for.
  const warm = () => { loadState().catch(() => {}); loadOdds().catch(() => {}); };
  document.addEventListener("pointerover", (e) => { if (e.pointerType === "mouse" && hoverTarget(e.target)) warm(); }, { once: true });

  document.addEventListener("mouseover", (e) => {
    if (touched()) return;
    const h = hoverTarget(e.target);
    if (!h) return;
    if (h.kind === "team") {
      adoptTitle(h.el);
      if (CARD_FOR !== h.el) showCard(h.el, h.slug, e.clientX, e.clientY);
    } else if (TIP_FOR !== h.el) {
      showTip(h.el, e.clientX, e.clientY);
    }
  });
  document.addEventListener("mousemove", (e) => {
    if (touched()) return;
    // A page that drew a link under a still pointer gets no mouseover.
    if (!CARD_FOR && !TIP_FOR) {
      const h = hoverTarget(e.target);
      if (h && h.kind === "team") { adoptTitle(h.el); showCard(h.el, h.slug, e.clientX, e.clientY); return; }
    }
    if (CARD_FOR && !$("tcard").hidden && CARD_FOR.contains(e.target)) place($("tcard"), e.clientX, e.clientY);
    else if (TIP_FOR && TIP_FOR.contains(e.target)) place($("ctip"), e.clientX, e.clientY, 14);
  });
  document.addEventListener("mouseout", (e) => {
    if (touched()) return;
    const to = e.relatedTarget;
    if (CARD_FOR && !(to && CARD_FOR.contains(to))) hideCard();
    if (TIP_FOR && !(to && TIP_FOR.contains(to))) hideTip();
  });
  // A phone has no hover: a tap on a chart shows what it says, and a tap
  // anywhere else puts it away. Team links stay links.
  document.addEventListener("click", (e) => {
    if (!touched()) return;
    const h = hoverTarget(e.target);
    if (h && h.kind === "tip" && !e.target.closest("a, button")) {
      if (TIP_FOR === h.el) hideTip(); else showTip(h.el);
      return;
    }
    hideTip();
  });
  window.addEventListener("scroll", () => { hideCard(); if (!touched()) hideTip(); }, { passive: true });
  document.addEventListener("focusin", (e) => {
    const h = e.target.matches && e.target.matches(":focus-visible") ? hoverTarget(e.target) : null;
    if (h && h.kind === "team") showCard(h.el, h.slug);
  });
  document.addEventListener("focusout", () => hideCard());
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { hideCard(); hideTip(); } });
}

document.addEventListener("DOMContentLoaded", () => {
  localTimes();
  setupHover();
  setupFind($("find"));
  setupFind($("hero-find"));
  markNav();
  teamPage();
  minePanel();
});
