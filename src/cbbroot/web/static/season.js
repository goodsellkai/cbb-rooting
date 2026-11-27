/* Sim a season: one of the simulated seasons, whole. Every conference's
   champion, the committee's field and the bracket, played to a champion. */
"use strict";

(function () {
  const ORDER = [1, 16, 8, 9, 5, 12, 4, 13, 6, 11, 3, 14, 7, 10, 2, 15];
  const ROUND = ["Opening round", "Round of 64", "Round of 32", "Sweet 16", "Elite Eight", "Final Four", "Title game"];
  let N = 0, S = null, MINE = null;

  const team = (i) => teamOf(i);
  const short = (t) => esc(t.abbr || t.name);

  function key(a, b) { return a < b ? `${a}-${b}` : `${b}-${a}`; }

  function regionHTML(rg, slots, games) {
    // Each round's teams down a column, the winner of each pair going on.
    let cols = [slots];
    for (let r = 1; r <= 4; r++) {
      const prev = cols[cols.length - 1], next = [];
      for (let k = 0; k < prev.length; k += 2) {
        const a = prev[k], b = prev[k + 1];
        const g = a != null && b != null ? games.get(key(a, b)) : null;
        next.push(g ? g.w : (a ?? b));
      }
      cols.push(next);
    }
    const seedOf = new Map(S.field.map((f) => [f[0], f[2]]));
    const cell = (t, won) => t == null ? `<li class="bt empty"></li>`
      : `<li class="bt${won ? " won" : ""}${t === MINE ? " mine" : ""}"><span class="bs">${seedOf.get(t) || ""}</span>${logoHTML(team(t), 16)}<span class="bnm">${short(team(t))}</span></li>`;
    const name = (S.regions && S.regions[rg]) || `Region ${rg + 1}`;
    let html = `<div class="sregion"><h3>${esc(name)}</h3><div class="rounds">`;
    for (let c = 0; c < cols.length; c++) {
      const col = cols[c];
      html += `<ol class="rcol r${c}">` + col.map((t, i) => {
        const nxt = cols[c + 1];
        const won = nxt ? nxt[Math.floor(i / 2)] === t : true;
        return cell(t, won && c < 4);
      }).join("") + "</ol>";
    }
    return html + "</div></div>";
  }

  function render() {
    const box = document.getElementById("sim");
    const games = new Map();
    for (const [r, w, l, m] of S.ncaa) games.set(key(w, l), { r, w, l, m });
    // The 64, by region and seed line.
    const slots = [0, 1, 2, 3].map(() => Array(16).fill(null));
    for (const [t, , line, rg] of S.field) {
      if (line > 0 && rg >= 0) slots[rg][ORDER.indexOf(line)] = t;
    }
    const final = S.ncaa.find((g) => g[0] === 6);
    const semis = S.ncaa.filter((g) => g[0] === 5);
    const champ = final ? team(final[1]) : null;
    const opening = S.ncaa.filter((g) => g[0] === 0);
    let mine = "";
    if (MINE != null && S.records[MINE]) {
      const t = team(MINE), rec = S.records[MINE];
      const conf = S.conferences.find((c) => c.standings.some((s) => s[0] === MINE));
      const place = conf.standings.findIndex((s) => s[0] === MINE) + 1;
      const f = S.field.find((x) => x[0] === MINE);
      const last = S.ncaa.filter((g) => g[1] === MINE || g[2] === MINE).pop();
      let fate = "missed the NCAA tournament";
      if (f) {
        fate = f[2] ? `went in as a ${f[2]} seed` : "went in through the opening round";
        if (last && last[2] === MINE) fate += `, and lost in the ${ROUND[last[0]].toLowerCase()}`;
        else if (last && last[0] === 6) fate += ", and won the national title";
      }
      mine = `<p class="simme">${logoHTML(t, 22)}<span><b>${esc(t.name)}</b> went ${rec[0]}-${rec[1]}, finished ${ordinal(place)} in the ${esc(conf.name)}${conf.champ === MINE ? " and won its tournament" : ""}, and ${fate}.</span></p>`;
    }
    const ff = semis.map((g) => `<li>${linkHTML(team(g[1]), 18)} beat ${linkHTML(team(g[2]), 18)} by ${g[3]}</li>`).join("");
    const confRows = S.conferences.slice().sort((a, b) => a.name.localeCompare(b.name)).map((c) => {
      const reg = c.reg.map((t) => esc(team(t).name)).join(", ");
      const won = c.champ >= 0 ? `${linkHTML(team(c.champ), 18)}${c.runner >= 0 ? ` <span class="dim">over ${esc(team(c.runner).name)}</span>` : ""}` : "";
      return `<tr><td>${esc(c.name)}</td><td>${reg}</td><td>${won}</td></tr>`;
    }).join("");
    box.innerHTML = `
      <div class="simhead">
        <p class="simchamp">${champ ? `${logoHTML(champ, 40)}<span><b>${esc(champ.name)}</b> wins the national title, beating ${esc(team(final[2]).name)} by ${final[3]}.</span>` : ""}</p>
        <button type="button" class="more" id="sim-new">Another season</button>
      </div>
      ${mine}
      <section class="block"><div class="bh"><h2>The bracket</h2><span class="key">Season ${N + 1} of ${CBB_SAMPLES}</span></div>
        <div class="sbracket">${[0, 1, 2, 3].map((rg) => regionHTML(rg, slots[rg], games)).join("")}</div>
        <div class="ffour"><h3>Final Four</h3><ul>${ff}</ul></div></section>
      <section class="block"><div class="bh"><h2>Opening round</h2></div>
        <ul class="ogames">${opening.map((g) => `<li>${linkHTML(team(g[1]), 18)} beat ${linkHTML(team(g[2]), 18)} by ${g[3]}</li>`).join("")}</ul>
        ${S.first_out.length ? `<p class="note">Just left out: ${S.first_out.map((t) => esc(team(t).name)).join(", ")}.</p>` : ""}</section>
      <section class="block"><div class="bh"><h2>The conferences</h2></div>
        <div class="tw"><table class="odds"><thead><tr><th>Conference</th><th>Regular season</th><th>Tournament</th></tr></thead><tbody>${confRows}</tbody></table></div></section>`;
    document.getElementById("sim-new").onclick = () => (window.gtag && window.gtag("event", "new_season"), load((N + 1 + Math.floor(Math.random() * (CBB_SAMPLES - 1))) % CBB_SAMPLES));
  }

  function ordinal(n) {
    const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
    return n + s;
  }

  async function load(n) {
    N = n;
    S = await getJSON(`/data/season/${n}.json`);
    render();
  }

  document.addEventListener("DOMContentLoaded", async () => {
    if (!document.getElementById("sim")) return;
    await loadState();
    try { const slug = localStorage.getItem("cbbroot.team"); const t = STATE.teams.find((x) => x.slug === slug); MINE = t ? t.idx : null; } catch { /* private mode */ }
    load(Math.floor(Math.random() * CBB_SAMPLES));
  });
})();
