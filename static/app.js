"use strict";
// Text from outside sources is only ever set with textContent, never as HTML.

const $ = (selector) => document.querySelector(selector);
let data = null;

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined && value !== false) node.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

const IST = "Asia/Kolkata";
const fmt = (options) => new Intl.DateTimeFormat("en-GB", { timeZone: IST, ...options });
const timeIST = (iso) => fmt({ day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(iso));
const dateOnly = (text) => fmt({ day: "numeric", month: "short", year: "numeric" }).format(new Date(text + "T12:00:00Z"));
function dataTime(text) {
  if (!text) return "-";
  if (text.includes("T")) return timeIST(text) + " IST";
  return /^\d{4}-\d{2}-\d{2}$/.test(text) ? dateOnly(text) : text;
}

const origins = (list) => (list || []).filter((o) => o.data_time).map((o) =>
  `${o.source} · data ${dataTime(o.data_time)} · fetched ${o.fetched_at ? timeIST(o.fetched_at) : "-"}`).join(" | ");

const tip = (text) => el("button", { type: "button", class: "tip", "data-tip": text, "aria-label": "Explain: " + text }, "ⓘ");
const tone = (effect) => (effect > 0 ? "good" : effect < 0 ? "bad" : "flat");
const arrow = (direction) => (direction > 0 ? "▲" : direction < 0 ? "▼" : "■");
const meaning = (effect) => (effect > 0 ? "helps gold" : effect < 0 ? "hurts gold" : "no clear effect on gold");
const goldMove = (direction) => (direction > 0 ? "gold is up" : direction < 0 ? "gold is down" : "gold is flat");
const badge = (text, warn) => el("span", { class: warn ? "badge warn" : "badge" }, text);

function sparkline(values) {
  if (!values || values.length < 2) return null;
  const ns = "http://www.w3.org/2000/svg";
  const low = Math.min(...values), range = Math.max(...values) - low || 1;
  const points = values.map((v, i) => `${(i / (values.length - 1)) * 100},${31 - ((v - low) / range) * 28}`);
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 100 34");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "spark");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Last ${values.length} readings, from ${values[0]} to ${values[values.length - 1]}`);
  const line = document.createElementNS(ns, "polyline");
  line.setAttribute("points", points.join(" "));
  svg.append(line);
  return svg;
}

function metricCard(m) {
  const main = m.changes[1] || m.changes[0];
  return el("article", { class: "card" + (m.stale ? " stale" : "") },
    el("h3", {}, m.label, tip(m.tip), m.stale && badge("STALE")),
    el("div", { class: m.long ? "value long" : "value" }, m.value),
    el("div", { class: "changes" }, m.changes.map((c) =>
      el("span", { class: tone(c.effect) }, `${c.label} ${c.text === "unavailable" ? "" : arrow(c.direction) + " "}${c.text}`))),
    main && main.text !== "unavailable" && el("div", { class: "meaning " + tone(main.effect) }, `${main.label}: ${m.id === "GC=F" ? goldMove(main.direction) : meaning(main.effect)}`),
    sparkline(m.spark),
    el("div", { class: "meta" }, `${m.source || "-"} · data ${dataTime(m.data_time)} · fetched ${m.fetched_at ? timeIST(m.fetched_at) : "-"}`),
    m.stale && el("div", { class: "note" }, "Stale: " + m.stale),
    m.note && el("div", { class: "note" }, m.note));
}

function section(title, explanation, ...content) {
  return el("section", {}, el("h2", {}, title, explanation && tip(explanation)), ...content);
}
const cards = (title, explanation, list) => list && section(title, explanation, el("div", { class: "grid" }, list.map(metricCard)));

function table(headings, rows) {
  return el("div", { class: "table-wrap" }, el("table", {},
    el("thead", {}, el("tr", {}, headings.map((h) => el("th", {}, h)))),
    el("tbody", {}, rows.map((cells) => el("tr", {}, cells.map((c) => el("td", {}, c)))))));
}

const score = (value) => (value === null ? "no data" : value > 0 ? "+" + value : String(value));

function verdictSection(v) {
  const head = el("div", { class: "verdict-head" },
    v.wait && el("span", { class: "wait" }, "WAIT"),
    el("span", { class: "bias " + tone(v.bias === "Buy bias" ? 1 : v.bias === "Sell bias" ? -1 : 0) + (v.wait ? " covered" : "") },
      `${v.bias === "Buy bias" ? "▲ " : v.bias === "Sell bias" ? "▼ " : "■ "}${v.bias}`),
    el("span", {}, `Score ${score(v.total)} (range -5 to +5)`),
    v.incomplete && badge("INCOMPLETE", true),
    tip("Five factors, each +1, 0 or -1 for gold. +3 or more is Buy bias, -3 or less is Sell bias, otherwise Stand aside."));
  return el("section", {}, el("h2", {}, "Verdict"), el("div", { class: "card" },
    head,
    v.wait && el("div", { class: "warning" }, `High-impact US event within 2 hours: ${v.event.title} at ${timeIST(v.event.time)} IST.`),
    v.incomplete && el("div", { class: "note" }, "Missing fresh data for: " + v.missing.join(", ") + ". Missing factors count as nothing."),
    v.calendar_problem && el("div", { class: "note" }, `Cannot check for upcoming events: ${v.calendar_problem}.`),
    table(["Factor", "Points", "Reason"], v.factors.map((f) => [f.name,
      el("span", { class: tone(f.score || 0) }, `${f.score === null ? "" : arrow(f.score) + " "}${score(f.score)}`),
      el("div", {}, f.reason, el("div", { class: "meta" }, origins(f.origins)))])),
    el("h3", {}, "What would change the verdict"),
    el("ul", { class: "plain" }, v.flips.map((line) => el("li", {}, line))),
    el("div", { class: "warning" }, "This score is an untested heuristic. It is analysis only, not advice or a trade signal.")));
}

function changedSection(c) {
  return section("What changed since yesterday", "Latest reading against the one before, only for moves bigger than usual.",
    el("div", { class: "card" }, c.note && el("p", {}, c.note),
      el("ul", { class: "plain" }, c.lines.map((l) => el("li", { class: tone(l.effect) }, `${l.effect > 0 ? "▲ " : l.effect < 0 ? "▼ " : "■ "}${l.text}`,
        l.origins && el("div", { class: "meta" }, origins(l.origins)))))));
}

function correlationSection(list) {
  return section("Correlations", "Whether gold is still moving against the dollar and real yields as it normally does.",
    el("div", { class: "grid" }, list.map((c) => el("article", { class: "card" + (c.stale ? " stale" : "") },
      el("h3", {}, c.label, tip(c.tip), c.stale && badge("STALE")),
      c.values.map((v) => el("div", { class: "value" }, v.value === null ? "unavailable" : v.value.toFixed(2),
        el("span", { class: "note" }, ` ${v.window}-day`))),
      c.flip && el("div", { class: "warning" }, "Sign flip: the short and long correlations disagree. The usual link is unreliable right now."),
      el("div", { class: "meta" }, origins(c.origins) + " · correlation uses completed days only")))));
}

function regimeSection(r) {
  const b = r.break;
  return section("Trend or range", "ADX measures how strong a trend is, not its direction. Above 25 is trending, below 20 is ranging.",
    el("div", { class: "card" + (r.stale ? " stale" : "") },
      el("div", { class: "value" }, r.state, r.stale && badge("STALE")),
      el("div", {}, `14-day ADX: ${r.adx ?? "unavailable"}`, tip("Average Directional Index on completed daily gold futures bars.")),
      b && el("div", {}, b.direction
        ? `The last daily close (${b.close.toFixed(1)}) broke ${b.direction === "up" ? "▲ above" : "▼ below"} its ${r.range_days}-day range.`
        : `No ${r.range_days}-day range break on the last close (${b.close.toFixed(1)}).`, tip("A break is a daily close beyond the highest high or lowest low of the days before it.")),
      b && el("div", {}, `Next break: a daily close above ${b.next_high.toFixed(1)} or below ${b.next_low.toFixed(1)}.`),
      r.warnings.map((w) => el("div", { class: "warning" }, w)),
      el("div", { class: "meta" }, `Yahoo gold futures · data ${dataTime(r.data_time)} · fetched ${r.fetched_at ? timeIST(r.fetched_at) : "-"}`)));
}

function spreadSection(list) {
  return section("Yield spreads", "US government bond yield minus the other country's yield.",
    el("div", { class: "grid" }, list.map((s) => el("article", { class: "card" + (s.stale ? " stale" : "") },
      el("h3", {}, s.label, tip(s.tip), s.stale && badge("STALE")),
      el("div", { class: "value" }, s.value),
      el("div", { class: "changes" }, s.changes.map((c) => el("span", { class: tone(c.effect) },
        `${c.label} ${c.text === "unavailable" ? "" : arrow(c.direction) + " "}${c.text}`))),
      el("div", { class: "meaning " + tone(s.effect) }, s.meaning),
      sparkline(s.spark),
      el("div", { class: "meta" }, `${s.source} · matched date ${dataTime(s.data_time)} · latest US ${dataTime(s.us_date)}, ` +
        `other ${dataTime(s.foreign_date)} · fetched ${s.fetched_at ? timeIST(s.fetched_at) : "-"}`)))));
}

const number = (n) => (n === null ? "unavailable" : Math.round(n).toLocaleString("en-US"));

function positioningSection(d) {
  const manualValue = (key) => d.manual.find((m) => m.key === key);
  const extra = ["gld_tonnes", "cb_gold_buying"].map(manualValue).map((m) => el("article", { class: "card" + (m.old ? " stale" : "") },
    el("h3", {}, m.label, tip(m.tip), m.old && badge("OLD")),
    el("div", { class: "value" }, m.value ?? "not entered"),
    el("div", { class: "meta" }, m.as_of ? `Typed by you · dated ${dateOnly(m.as_of)} · saved ${timeIST(m.entered_at)}` : "Use the manual inputs box.")));
  const cot = d.positioning.map((p) => el("article", { class: "card" + (p.stale ? " stale" : "") },
    el("h3", {}, p.label + " futures", tip(p.tip), p.stale && badge("STALE")),
    el("div", { class: "value" }, p.available ? "Net " + number(p.net) : "unavailable"),
    el("div", { class: "changes" },
      el("span", { class: tone(p.effect) }, p.change === null ? "week unavailable" : `week ${arrow(Math.sign(p.change))} ${p.change > 0 ? "+" : ""}${number(p.change)}`),
      el("span", {}, p.percentile === null ? "percentile unavailable" : `52-week percentile ${p.percentile}`)),
    el("div", { class: "meaning " + tone(p.effect) }, p.crowding || meaning(p.effect)),
    el("div", { class: "meta" }, `CFTC · report date ${dataTime(p.report_date)} · fetched ${p.fetched_at ? timeIST(p.fetched_at) : "-"}`)));
  return section("Positioning and flows", "Who is already betting which way. A crowded bet can reverse sharply.",
    el("div", { class: "grid" }, cot, d.flows.map(metricCard), extra));
}

function calendarSection(c) {
  const rows = c.events.map((e) => [timeIST(e.time_utc), e.country,
    el("span", { class: e.impact === "High" ? "bad" : "" }, e.impact === "High" ? "● High" : "○ Medium"),
    e.title, e.actual || "not in feed", e.forecast || "-", e.previous || "-"]);
  return section("Calendar (this week, India time)", "Scheduled releases. Surprises against the forecast move markets. The free feed has no actual results.",
    c.problem && el("div", { class: "warning" }, `The ${c.problem}. Check another calendar.`),
    rows.length ? table(["When (IST)", "Currency", "Impact", "Event", "Actual", "Forecast", "Previous"], rows)
      : el("p", {}, "No upcoming events listed."),
    el("div", { class: "meta" }, `ForexFactory export · fetched ${c.fetched_at ? timeIST(c.fetched_at) : "never"}`));
}

function headlineSection(h) {
  return section("Headlines", "From central bank and forex news feeds. Tags mark important words.",
    el("div", { class: "card" }, el("ul", { class: "plain" }, h.items.map((i) => el("li", {},
      el("a", { href: i.link, target: "_blank", rel: "noopener noreferrer" }, i.title), " ",
      i.tags.map((t) => [badge(t), " "]),
      el("div", { class: "meta" }, `${i.source} · published ${timeIST(i.published)} IST · fetched ${timeIST(i.fetched_at)}`)))),
      !h.items.length && el("p", {}, "No headlines yet.")),
    el("div", { class: "meta" }, `Last refreshed ${h.fetched_at ? timeIST(h.fetched_at) : "never"}`));
}

function manualSection(fields) {
  const inputs = fields.map((f) => {
    const control = Array.isArray(f.kind)
      ? el("select", { name: f.key }, el("option", { value: "" }, "— no change —"), f.kind.map((k) => el("option", { value: k }, k)))
      : f.key === "weekly_note" ? el("textarea", { name: f.key, rows: 3, maxlength: 2000 })
      : el("input", { name: f.key, type: f.kind === "text" ? "text" : "number", step: "any", min: 0, maxlength: 2000 });
    return el("label", { class: f.key === "weekly_note" ? "wide" : "" }, el("span", {}, f.label, " ", tip(f.tip)), control,
      el("span", { class: f.old ? "bad" : "" }, f.value === null ? "Not entered yet."
        : `Saved: ${f.value} (dated ${dateOnly(f.as_of)})${f.old ? " — OLD, please update" : ""}`));
  });
  const message = el("span", { role: "status" });
  const form = el("form", { id: "manual-form" }, inputs,
    el("label", {}, "Date these figures refer to (blank = today)", el("input", { type: "date", name: "as_of" })),
    el("div", { class: "wide" }, el("button", { type: "submit" }, "Save"), " ", message));
  form.addEventListener("input", () => { form.dataset.dirty = "1"; });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(form));
    const as_of = values.as_of || null;
    delete values.as_of;
    const response = await fetch("/api/manual", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ values, as_of }) });
    const result = await response.json();
    if (!response.ok) { message.textContent = result.detail || "Could not save."; message.className = "bad"; return; }
    delete form.dataset.dirty;
    form.reset();
    document.activeElement.blur();
    await refresh();
  });
  const old = fields.filter((f) => f.old).map((f) => f.label);
  return section("Manual inputs (update weekly)", "Figures with no reliable free source. Leave a box empty to keep the saved value.",
    old.length > 0 && el("div", { class: "warning" }, "Out of date: " + old.join(", ")),
    el("div", { class: "card" }, form));
}

function historySection(rows) {
  const explanation = "One saved score per day next to the gold futures price. The app only records days on which it ran; nothing is back-filled.";
  if (!rows.length) return section("History", explanation, el("p", {}, "No days saved yet."));
  return section("History", explanation, el("div", { class: "card" },
    el("h3", {}, "Gold futures"), el("div", { class: "chart-box" }, el("canvas", { id: "gold-chart", role: "img", "aria-label": "Gold price on each saved day" })),
    el("h3", {}, "Daily score (-5 to +5). Paler bars are incomplete days."),
    el("div", { class: "chart-box" }, el("canvas", { id: "score-chart", role: "img", "aria-label": "Score on each saved day" })),
    el("details", {}, el("summary", {}, "Show as a table"),
      table(["Day", "Score", "Verdict", "Gold"], [...rows].reverse().map((r) => [dateOnly(r.day), score(r.total),
        r.bias + (r.incomplete ? " (incomplete)" : ""), r.gold === null ? "-" : r.gold.toFixed(1)])))));
}

const charts = [];
window.afterRender = (d) => {
  charts.splice(0).forEach((chart) => chart.destroy());
  if (!d.history.length || !window.Chart) return;
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const axis = (extra = {}) => ({ grid: { color: css("--line") }, ticks: { color: css("--soft") }, ...extra });
  const labels = d.history.map((r) => dateOnly(r.day));
  const options = (y) => ({ responsive: true, maintainAspectRatio: false, animation: false,
    interaction: { mode: "index", intersect: false }, plugins: { legend: { display: false } },
    scales: { x: axis({ offset: true, ticks: { color: css("--soft"), maxTicksLimit: 8 } }), y } });
  charts.push(new Chart($("#gold-chart"), { type: "line",
    data: { labels, datasets: [{ label: "Gold", data: d.history.map((r) => r.gold), borderColor: css("--series"),
      backgroundColor: css("--series"), borderWidth: 2, pointRadius: d.history.length < 30 ? 4 : 0 }] },
    options: options(axis()) }));
  charts.push(new Chart($("#score-chart"), { type: "bar",
    data: { labels, datasets: [{ label: "Score", data: d.history.map((r) => r.total), maxBarThickness: 24, borderRadius: 4,
      backgroundColor: d.history.map((r) => (r.total > 0 ? "#0aac23" : "#dc3c3d") + (r.incomplete ? "66" : "")) }] },
    options: options(axis({ min: -5, max: 5 })) }));
};

// Screen sections, top to bottom. Each returns a node or nothing.
const SECTIONS = {
  verdict: (d) => verdictSection(d.verdict),
  changed: (d) => changedSection(d.changed),
  spreads: (d) => spreadSection(d.spreads),
  positioning: (d) => positioningSection(d),
  calendar: (d) => calendarSection(d.calendar),
  headlines: (d) => headlineSection(d.headlines),
  manual: (d) => manualSection(d.manual),
  history: (d) => historySection(d.history),
  correlations: (d) => correlationSection(d.correlations),
  regime: (d) => regimeSection(d.regime),
  drivers: (d) => cards("Core drivers", "The four things that most often move gold.", d.drivers),
  cross: (d) => cards("Gold and other markets", "What else is moving.", d.cross),
  stress: (d) => cards("Stress", "Fear gauges, each against its 20-day average.", d.stress),
  early: (d) => cards("Early signals", "Data that tends to turn first.", d.early),
  lagging: (d) => cards("Lagging confirmation", "Data that confirms what already happened.", d.lagging),
};
const ORDER = ["verdict", "changed", "drivers", "spreads", "cross", "stress", "early", "lagging",
  "positioning", "correlations", "regime", "calendar", "headlines", "manual", "history"];

function renderHealth(list) {
  const failed = list.filter((s) => !s.ok).length;
  $("#health-button").textContent = list.length ? `${list.length - failed} of ${list.length} sources OK` : "starting…";
  $("#health-button").className = failed ? "bad" : "good";
  $("#health-details").replaceChildren(...list.map((s) => el("p", { class: s.ok ? "" : "bad" },
    `${s.ok ? "✓" : "✗"} ${s.source} — last success ${s.last_success ? timeIST(s.last_success) + " IST" : "never"}${s.error ? " — " + s.error : ""}`)));
}

function tick() {
  $("#clock").textContent = fmt({ hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date()) + " IST";
  const event = data && data.status.next_event;
  if (!data) return;
  if (!event) { $("#countdown").textContent = data.status.calendar_note || "none listed"; return; }
  const seconds = Math.max(0, Math.floor((new Date(event.time) - Date.now()) / 1000));
  const d = Math.floor(seconds / 86400), h = Math.floor(seconds / 3600) % 24, m = Math.floor(seconds / 60) % 60;
  $("#countdown").textContent = `${event.country} ${event.title} in ${d ? d + "d " : ""}${h}h ${m}m`;
}

function render() {
  // Keep a half-typed manual entry from being wiped by the refresh.
  const form = document.querySelector("#manual-form");
  const typing = form && (form.contains(document.activeElement) || form.dataset.dirty);
  $("#session").textContent = data.status.session;
  renderHealth(data.status.health);
  const nodes = ORDER.map((name) => {
    if (name === "manual" && typing) return form.closest("section");
    return SECTIONS[name] ? SECTIONS[name](data) : null;
  }).filter(Boolean);
  const scroll = window.scrollY;
  $("#screen").replaceChildren(...nodes);
  window.scrollTo(0, scroll);
  if (window.afterRender) window.afterRender(data);
  tick();
}

async function refresh() {
  try {
    const response = await fetch("/api/dashboard", { cache: "no-store" });
    if (!response.ok) throw new Error(response.status);
    data = await response.json();
    $("#offline").hidden = true;
    render();
  } catch (error) {
    console.error(error);
    $("#offline").hidden = false;
  }
}

function showTip(button) {
  const box = $("#tooltip");
  box.textContent = button.dataset.tip;
  box.hidden = false;
  const r = button.getBoundingClientRect();
  box.style.left = Math.max(8, Math.min(r.left, window.innerWidth - box.offsetWidth - 8)) + window.scrollX + "px";
  box.style.top = r.bottom + window.scrollY + 6 + "px";
}
for (const type of ["mouseover", "focusin", "click"]) {
  document.addEventListener(type, (e) => {
    const button = e.target.closest(".tip");
    if (button) showTip(button);
    else if (type === "click") $("#tooltip").hidden = true;
  });
}
for (const type of ["mouseout", "focusout"]) {
  document.addEventListener(type, (e) => { if (e.target.closest(".tip")) $("#tooltip").hidden = true; });
}

function setTheme(name) {
  if (name) document.documentElement.dataset.theme = name;
}
$("#theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  const next = dark ? "light" : "dark";
  setTheme(next);
  try { localStorage.setItem("theme", next); } catch (e) { /* private window */ }
  if (data) render();
});
$("#health-button").addEventListener("click", () => { $("#health-details").hidden = !$("#health-details").hidden; });

try { setTheme(localStorage.getItem("theme")); } catch (e) { /* private window */ }
setInterval(tick, 1000);
setInterval(refresh, 60000);
addEventListener("load", refresh);
