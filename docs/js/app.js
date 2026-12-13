"use strict";

// ---------- settings ----------
const LOCAL = ["localhost", "127.0.0.1"].includes(location.hostname);
const API = ((LOCAL && "http://127.0.0.1:8000") || (window.FROSTVALE_CONFIG && window.FROSTVALE_CONFIG.apiUrl) || "").replace(/\/$/, "");
const KEYS = {
  token: "frostvale-token", drafts: "frostvale-drafts", current: "frostvale-current",
  lang: "frostvale-lang", season: "frostvale-season", kind: "frostvale-board",
  visited: "frostvale-visited", side: "frostvale-side",
  history: "frostvale-history", warmup: "frostvale-warmup", offline: "frostvale-season-copy", still: "frostvale-still",
};
const LANGS = ["en", "es"];
const LOCALES = { en: "en-US", es: "es-CO" };

const store = {
  get(k, fallback) { try { const v = localStorage.getItem(k); return v === null ? fallback : JSON.parse(v); } catch (e) { return fallback; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  del(k) { try { localStorage.removeItem(k); } catch (e) {} },
};

const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------- address and language ----------
// Addresses work like erickdonado.com's: English at the root, Spanish under /es/, one folder per view, each a real
// page (tools/pages/make_pages.py writes them): /, /challenges/7/, /leaderboard/, /groups/, and /es/… for each.
// Older links still open: #challenges/7, #leaderboard and ?lang=es are read on arrival and rewritten.
const TABS = ["challenges", "leaderboard", "groups"];
function readAddress() {
  const parts = location.pathname.replace(/index\.html$/, "").split("/").filter(Boolean);
  const es = parts[0] === "es", rest = es ? parts.slice(1) : parts;
  let tab = TABS.includes(rest[0]) ? rest[0] : null;
  let challenge = tab === "challenges" && /^\d+$/.test(rest[1] || "") ? +rest[1] - 1 : null;
  const old = /^#(challenges)\/(\d+)$|^#(leaderboard|groups)$/.exec(location.hash);
  if (old) { tab = old[1] || old[3]; challenge = old[2] ? +old[2] - 1 : null; }
  if (tab === "challenges" && challenge === null) tab = null; // /challenges/ on its own is the home view
  const asked = new URLSearchParams(location.search).get("lang");
  return { lang: es ? "es" : LANGS.includes(asked) ? asked : null, tab, challenge };
}
const arrival = readAddress();
// On arrival a visitor goes to their language (syncView moves the address): the one picked last time, else the
// browser's first of Spanish and English, else English. Crawlers keep the address: Google renders with an English browser.
const savedLang = store.get(KEYS.lang, "");
let lang = LANGS.includes(savedLang) ? savedLang
  : /bot|crawl|spider|slurp|google|bing|yandex|baidu|lighthouse|facebookexternalhit/i.test(navigator.userAgent) ? arrival.lang || "en"
  : (navigator.languages?.length ? navigator.languages : [navigator.language || ""]).map(c => c.slice(0, 2).toLowerCase()).find(c => c === "es" || c === "en") || "en";

function t(key, params = {}) {
  const table = window.I18N[lang] || window.I18N.en;
  const s = key in table ? table[key] : window.I18N.en[key];
  return String(s).replace(/\{(\w+)\}/g, (_, k) => (k in params ? params[k] : `{${k}}`));
}
const L = obj => (obj && (obj[lang] || obj.en)) || "";
const num = n => Number(n).toLocaleString(LOCALES[lang]);

// ---------- state ----------
let seasons = [], sid = null, season = null, clockOffset = 0, lastStateSeen = null;
let levels = [], challenges = [], stats = { challenges: {}, totals: {} };
let token = store.get(KEYS.token, null);
let me = null, solved = new Set(), hintsUsed = new Set();
let drafts = store.get(KEYS.drafts, {});
let current = 0;
let runner = null; // sql.js in a background worker, for Try
let boardKind = store.get(KEYS.kind, "players") === "teams" ? "teams" : "players";
const boards = { players: null, teams: null };
const boardPrev = { players: null, teams: null };
let boardTime = null;
const hint2Cache = {}, reviewCache = {};
let openClassId = null, classData = null;
let editor = null;
let verdictSticky = false; // true while a Try/Submit result is on screen
let tryReady = false;      // the in-browser engine loaded
let offline = false;        // running from the copy of the season saved on the last visit
let sent = store.get(KEYS.history, {}); // past submissions per challenge, newest first

// ---------- API ----------
async function api(path, { method = "GET", body } = {}) {
  const headers = { "Content-Type": "application/json", "Accept-Language": lang };
  if (token) headers.Authorization = "Bearer " + token;
  let res;
  try {
    res = await fetch(API + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
  } catch (e) {
    throw Object.assign(new Error(t("offline")), { status: 0 });
  }
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (!res.ok) {
    let msg = data && data.detail;
    if (Array.isArray(msg)) msg = t("checkData", { msg: msg.map(d => d.msg).join("; ") });
    throw Object.assign(new Error(msg || t("httpError", { status: res.status })), { status: res.status, code: data && data.code });
  }
  return data;
}
const sApi = (path, opts) => api(`/api/seasons/${encodeURIComponent(sid)}${path}`, opts);

// ---------- static text ----------
function applyStatic() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-html]").forEach(el => { el.innerHTML = t(el.dataset.i18nHtml); });
  document.querySelectorAll("[data-i18n-placeholder]").forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  document.querySelectorAll("[data-i18n-aria]").forEach(el => { el.setAttribute("aria-label", t(el.dataset.i18nAria)); });
  document.querySelectorAll(".lang-switch button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
  $("motionBtn").title = t($("motionBtn").dataset.i18nAria);
  document.querySelector('meta[name="description"]').content = t("metaDescription");
  $("aboutLink").href = lang === "es" ? "/es/about/" : "/about/";
}

function setLang(next) {
  if (!LANGS.includes(next) || next === lang) return;
  lang = next;
  store.set(KEYS.lang, lang);
  applyStatic();
  renderSeasonPicker();
  renderPlayer();
  if (challenges.length) { editor.setSchema(L(season.schema).tables); loadChallenge(current); }
  renderSchema();
  renderBoard();
  renderGroups();
  renderWarmup();
  tick();
  syncView(); // the title, and the address moves to or from /es/
}
document.querySelectorAll(".lang-switch button").forEach(b => { b.onclick = () => setLang(b.dataset.lang); });

// ---------- season and clock ----------
function serverNow() { return Date.now() + clockOffset; }
function seasonState() {
  if (!season) return null;
  const now = serverNow();
  if (now < Date.parse(season.season.start)) return "upcoming";
  if (now > Date.parse(season.season.end)) return "closed";
  return "active";
}
function fmtSpan(ms) {
  const s = Math.max(0, Math.floor(ms / 1000));
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60), sec = s % 60;
  const pad = n => String(n).padStart(2, "0");
  return d > 0 ? `${d} ${t("days")} ${pad(h)} ${t("hours")} ${pad(m)} ${t("minutes")}` : `${pad(h)}:${pad(m)}:${pad(sec)}`;
}
function fmtDate(iso) {
  return new Date(iso).toLocaleString(LOCALES[lang], { timeZone: "America/Bogota", day: "numeric", month: "long", hour: "numeric", minute: "2-digit" });
}
function tick() {
  const st = seasonState();
  if (!st) return;
  const pill = $("seasonPill");
  pill.hidden = false;
  pill.className = "pill " + st;
  pill.textContent = t({ active: "stateActive", upcoming: "stateUpcoming", closed: "stateClosed" }[st]);
  const s = season.season;
  const when = (key, iso) => `<span>${t(key, { span: fmtSpan(Date.parse(iso) - serverNow()) })}</span><span class="when">${t("seasonWhen", { date: fmtDate(iso) })}</span>`;
  if (st === "active") $("countdown").innerHTML = when("endsIn", s.end);
  else if (st === "upcoming") $("countdown").innerHTML = when("startsIn", s.start);
  else $("countdown").textContent = t("ended");
  if (lastStateSeen && lastStateSeen !== st) loadSeason(sid).catch(() => {});
  lastStateSeen = st;
}

function renderSeasonPicker() {
  if (!season) return;
  $("seasonName").textContent = t("season", { name: L(season.season.name) });
  const sel = $("seasonSelect");
  sel.hidden = seasons.length < 2;
  sel.innerHTML = seasons.map(s =>
    `<option value="${esc(s.id)}"${s.id === sid ? " selected" : ""}>${esc(L(s.name))} · ${esc(t({ active: "stateActive", upcoming: "stateUpcoming", closed: "statePractice" }[s.state]))}</option>`
  ).join("");
}
$("seasonSelect").onchange = e => { store.set(KEYS.season, e.target.value); loadSeason(e.target.value); };

let firstSeasonLoad = true;
async function loadSeason(id, copy = null) {
  const data = copy || await api(`/api/seasons/${encodeURIComponent(id)}`);
  if (!copy) { try { store.set(KEYS.offline, { id, data }); } catch (e) { /* storage full: no offline copy */ } }
  sid = id;
  season = data;
  levels = data.levels;
  challenges = data.challenges;
  stats = data.stats;
  clockOffset = copy ? 0 : Date.parse(data.season.now) - Date.now();
  lastStateSeen = seasonState();
  const linked = firstSeasonLoad && arrival.tab === "challenges" ? arrival.challenge : null; // a link to one, on arrival only
  firstSeasonLoad = false;
  current = Math.max(0, Math.min(linked !== null ? linked : (store.get(KEYS.current, {})[sid] || 0), challenges.length - 1));
  boards.players = boards.teams = null;
  boardPrev.players = boardPrev.teams = null;
  renderSeasonPicker();
  editor.setSchema(L(season.schema).tables);
  renderSchema();
  loadChallenge(current);
  tick();
  if (offline) { renderPlayer(); renderLevels(); renderWarmup(); return; }
  await refreshMe();
  loadBoard();
  if (openClassId) loadClass(openClassId);
}

// ---------- player ----------
// The full title and intro are for a first visit; after that the header is one slim row.
const returning = store.get(KEYS.visited, false);
store.set(KEYS.visited, true);
function setCompact() { document.body.classList.toggle("compact", returning || !!token); }

function renderPlayer() {
  setCompact();
  $("joinView").hidden = !!me || (offline && !!token);
  $("meView").hidden = !me;
  if (!me) return;
  $("meAlias").textContent = me.alias;
  const bits = [];
  if (me.school) bits.push(`<span class="school">${esc(me.school)}</span>`);
  bits.push(`<b>${num(me.points)}</b> ${t("pts")}`);
  bits.push(t("ofChallenges", { n: me.solved.length, total: challenges.length }));
  bits.push(me.position ? t("rank", { n: me.position }) : t("noRank"));
  me.badges = (me.badges || []).filter(b => b.id === "level" || ("badge_" + b.id) in I18N_KEYS);
  $("meBadges").innerHTML = (me.badges || []).map(b => `<li class="badge badge-${esc(b.id)}">${esc(badgeText(b))}</li>`).join("");
  $("meBadges").hidden = !(me.badges || []).length;
  renderRecap();
  $("meStats").innerHTML = bits.map(b => b.startsWith("<span") ? b : `<span>${b}</span>`).join("");
  $("meLevels").innerHTML = me.by_level.map(lv => {
    const level = levels.find(x => x.id === lv.level);
    const pct = lv.total ? Math.round(lv.solved / lv.total * 100) : 0;
    return `<div class="lv"><span class="lv-name">${esc(L(level ? level.name : { en: lv.level }))}</span>` +
      `<span class="lv-bar"><i style="width:${pct}%"></i></span><span class="lv-n">${lv.solved}/${lv.total}</span></div>`;
  }).join("");
  $("meTeam").innerHTML = me.team
    ? t("onTeam", { name: `<b>${esc(me.team.name)}</b>` })
    : `${t("noTeam")} <button type="button" class="linkish" data-goto="groups">${t("findTeam")}</button>`;
  if (!$("tokenBox").hidden) {
    const kind = $("tokenBox").dataset.kind || "tokenShow";
    $("tokenIntro").textContent = t(kind);
    $("hideTokenBtn").textContent = t(kind === "tokenNew" ? "savedIt" : "hideCode");
  }
}

const I18N_KEYS = window.I18N.en; // badges the site doesn't know yet (newer server) are left out
function badgeText(b) {
  if (b.id === "level") { const lv = levels.find(x => x.id === b.level); return t("badgeLevel", { level: L(lv ? lv.name : { en: b.level }) }); }
  return t("badge_" + b.id, { n: b.n || 0, total: challenges.length });
}
// The solved challenge the fewest players managed, by solve rate.
function hardestSolved() {
  let best = null;
  for (const id of me.solved) {
    const s = stats.challenges[String(id)];
    if (!s || !s.attempters) continue;
    const rate = s.solvers / s.attempters;
    if (!best || rate < best.rate) best = { id, rate };
  }
  if (!best) return null;
  const c = challenges.find(x => x.id === best.id);
  return c ? { n: challenges.indexOf(c) + 1, title: L(c.title), pct: Math.round(best.rate * 100) } : null;
}
// After the season closes: a short look back, above the share button.
function renderRecap() {
  const closed = seasonState() === "closed" && me && me.solved.length;
  $("meRecap").hidden = !closed;
  $("shareBtn").textContent = t(closed ? "shareSeason" : "shareBtn");
  if (!closed) return;
  const facts = [];
  const players = season.summary && season.summary.totals ? season.summary.totals.players : null;
  if (me.position) facts.push(players ? t("recapPlace", { n: me.position, total: num(players) }) : t("rank", { n: me.position }));
  facts.push(t("recapSolved", { n: me.solved.length, total: challenges.length, points: num(me.points) }));
  const h = hardestSolved();
  if (h) facts.push(t("recapHardest", { title: `<b>#${h.n} ${esc(h.title)}</b>`, pct: h.pct }));
  $("recapFacts").innerHTML = facts.map(f => `<li>${f}</li>`).join("");
}

async function refreshMe() {
  if (!token || !sid) { me = null; solved = new Set(); hintsUsed = new Set(); renderPlayer(); renderLevels(); renderGroups(); return; }
  const forSeason = sid;
  try {
    const fresh = await sApi("/me");
    if (sid !== forSeason) return; // the player switched season meanwhile
    me = fresh;
    solved = new Set(me.solved);
    hintsUsed = new Set(me.hints);
  } catch (e) {
    if (e.status === 401 || e.status === 403) {
      token = null; store.del(KEYS.token); me = null; solved = new Set(); hintsUsed = new Set();
      $("joinMsg").textContent = e.message;
    }
  }
  renderPlayer();
  renderLevels();
  renderGroups();
  updateChallengeState();
  renderWarmup();
}

function showToken(kind) {
  $("tokenBox").dataset.kind = kind;
  $("tokenIntro").textContent = t(kind);
  $("tokenValue").textContent = token;
  $("hideTokenBtn").textContent = t(kind === "tokenNew" ? "savedIt" : "hideCode");
  $("tokenBox").hidden = false;
  $("showTokenBtn").hidden = true;
}

$("joinForm").addEventListener("submit", async e => {
  e.preventDefault();
  const alias = $("aliasInput").value.trim();
  $("joinMsg").textContent = "";
  if (alias.length < 3) { $("joinMsg").textContent = t("aliasShort"); $("aliasInput").focus(); return; }
  $("joinBtn").disabled = true;
  try {
    const r = await api("/api/players", { method: "POST", body: { alias, school: $("schoolInput").value.trim() } });
    token = r.token; store.set(KEYS.token, token);
    await refreshMe();
    showToken("tokenNew");
  } catch (err) {
    $("joinMsg").textContent = err.message;
  } finally { $("joinBtn").disabled = false; }
});

$("codeForm").addEventListener("submit", async e => {
  e.preventDefault();
  const code = $("codeInput").value.trim();
  if (!code) return;
  const previous = token;
  token = code;
  try {
    me = await sApi("/me");
    store.set(KEYS.token, token);
    $("codeMsg").textContent = "";
    await refreshMe();
  } catch (err) {
    token = previous;
    $("codeMsg").textContent = err.message;
  }
});
$("haveCodeBtn").onclick = () => { $("joinForm").hidden = true; $("codeForm").hidden = false; $("codeInput").focus(); };
$("backToJoinBtn").onclick = () => { $("codeForm").hidden = true; $("joinForm").hidden = false; $("aliasInput").focus(); };
$("showTokenBtn").onclick = () => showToken("tokenShow");

// ---------- share card: the player's result as a 1200×630 image, drawn in the page ----------
const SITE_URL = "https://frostvale.erickdonado.com";
function shareText() {
  return t("shareText", { n: me.solved.length, total: challenges.length, points: num(me.points), url: SITE_URL });
}
async function drawShareCard() {
  const W = 1200, H = 630, cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  const g = cv.getContext("2d");
  await Promise.all(['400 120px "IM Fell English"', 'italic 400 40px "IM Fell English"', '400 30px "Atkinson Hyperlegible"', '700 30px "Atkinson Hyperlegible"']
    .map(f => document.fonts.load(f).catch(() => {})));
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  g.fillStyle = css("--night"); g.fillRect(0, 0, W, H);
  // the same light snow as the header, fading out halfway down
  for (const [step, r, a] of [[157, 2, .55], [103, 1.5, .4], [229, 2.4, .3]]) {
    for (let y = (step * .22) % step; y < H * .55; y += step) for (let x = (step * .18) % step; x < W; x += step) {
      g.globalAlpha = a * (1 - y / (H * .55)); g.fillStyle = css("--snow");
      g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
    }
  }
  g.globalAlpha = 1;
  const icon = new Image(); icon.src = "/favicon.svg";
  try { await icon.decode(); g.drawImage(icon, W - 88 - 120, 72, 120, 120); } catch (e) {}
  g.textBaseline = "alphabetic";
  g.fillStyle = css("--gold"); g.font = 'italic 400 38px "IM Fell English"';
  g.fillText(`Frostvale SQL, ${$("seasonName").textContent}${seasonState() === "closed" ? " · " + t("cardFinal") : ""}`, 88, 118);
  g.fillStyle = css("--snow"); g.font = '400 112px "IM Fell English"';
  let alias = me.alias;
  while (g.measureText(alias).width > W - 88 * 2 - 140 && alias.length > 4) alias = alias.slice(0, -2) + "…";
  g.fillText(alias, 88, 240);
  // three figures
  const stats = [[`${me.solved.length}/${challenges.length}`, t("cardSolved")], [num(me.points), t("cardPoints")]];
  if (me.position) stats.push([`#${me.position}`, t("cardRank")]);
  let x = 88;
  for (const [big, small] of stats) {
    g.fillStyle = css("--gold"); g.font = '700 64px "Atkinson Hyperlegible"'; g.fillText(big, x, 360);
    const w = g.measureText(big).width;
    g.fillStyle = css("--frost"); g.font = '400 28px "Atkinson Hyperlegible"'; g.fillText(small, x, 400);
    x += Math.max(w, g.measureText(small).width) + 72;
  }
  const closed = seasonState() === "closed";
  if (closed) {
    // after the season: the hardest one solved and the badges, in place of the level bars
    let y = 470;
    const h = closed ? hardestSolved() : null;
    if (h) {
      g.fillStyle = css("--frost"); g.font = '400 26px "Atkinson Hyperlegible"';
      let line = t("cardHardest", { title: `#${h.n} ${h.title}`, pct: h.pct });
      while (g.measureText(line).width > W - 88 * 2 && line.length > 10) line = line.slice(0, -2);
      g.fillText(line, 88, y); y += 46;
    }
    let bx = 88;
    g.font = '700 22px "Atkinson Hyperlegible"';
    for (const b of me.badges || []) {
      const label = badgeText(b), w = g.measureText(label).width + 32;
      if (bx + w > W - 88) break;
      g.strokeStyle = css("--gold"); g.lineWidth = 2;
      g.beginPath(); g.roundRect(bx, y - 30, w, 42, 21); g.stroke();
      g.fillStyle = css("--gold"); g.fillText(label, bx + 16, y - 1);
      bx += w + 12;
    }
    {
      g.fillStyle = css("--gold"); g.font = '400 26px "Atkinson Hyperlegible"';
      g.fillText(SITE_URL.replace("https://", ""), 88, H - 56);
      return new Promise(res => cv.toBlob(res, "image/png"));
    }
  }
  // progress by level
  const bw = (W - 88 * 2 - 24 * (me.by_level.length - 1)) / me.by_level.length;
  me.by_level.forEach((lv, i) => {
    const level = levels.find(l => l.id === lv.level), bx = 88 + i * (bw + 24);
    g.fillStyle = css("--frost"); g.font = '400 24px "Atkinson Hyperlegible"';
    g.fillText(`${L(level ? level.name : { en: lv.level })}  ${lv.solved}/${lv.total}`, bx, 478);
    g.fillStyle = css("--line"); g.fillRect(bx, 494, bw, 10);
    g.fillStyle = css("--leaf"); g.fillRect(bx, 494, lv.total ? bw * lv.solved / lv.total : 0, 10);
  });
  g.fillStyle = css("--gold"); g.font = '400 26px "Atkinson Hyperlegible"';
  g.fillText(SITE_URL.replace("https://", ""), 88, H - 56);
  return new Promise(res => cv.toBlob(res, "image/png"));
}
let shareUrl = null;
$("shareBtn").onclick = async () => {
  if (!me) return;
  $("shareBtn").setAttribute("aria-busy", "true");
  try {
    const blob = await drawShareCard();
    if (shareUrl) URL.revokeObjectURL(shareUrl);
    shareUrl = URL.createObjectURL(blob);
    $("shareImg").src = shareUrl;
    $("shareImg").alt = shareText();
    $("shareDownload").href = shareUrl;
    const file = new File([blob], "frostvale-result.png", { type: "image/png" });
    $("shareNativeBtn").hidden = !(navigator.canShare && navigator.canShare({ files: [file] }));
    $("shareNativeBtn").onclick = () => navigator.share({ files: [file], text: shareText() }).catch(() => {});
    $("shareBox").hidden = false;
    $("shareBtn").hidden = true;
    $("shareDownload").focus();
  } finally { $("shareBtn").removeAttribute("aria-busy"); }
};
$("shareCopyBtn").onclick = () => copyText(shareText(), $("shareCopyBtn"), null, "shareCopy");
$("shareCloseBtn").onclick = () => { $("shareBox").hidden = true; $("shareBtn").hidden = false; $("shareBtn").focus(); };
$("hideTokenBtn").onclick = () => { $("tokenBox").hidden = true; $("showTokenBtn").hidden = false; $("showTokenBtn").focus(); };
$("copyTokenBtn").onclick = () => copyText(token, $("copyTokenBtn"), $("tokenValue"), "copyCode");
$("logoutBtn").onclick = () => confirmTwice($("logoutBtn"), "logout", "logoutConfirm", () => {
  token = null; store.del(KEYS.token); me = null; solved = new Set(); hintsUsed = new Set();
  openClassId = null; classData = null;
  $("tokenBox").hidden = true; $("showTokenBtn").hidden = false;
  $("shareBox").hidden = true; $("shareBtn").hidden = false;
  renderPlayer(); renderLevels(); renderGroups(); updateChallengeState(); renderBoard();
});

// Small shared helpers for copy buttons and two-step confirmations.
async function copyText(text, btn, selectable, labelKey) {
  try { await navigator.clipboard.writeText(text); btn.textContent = t("copied"); }
  catch (e) {
    if (selectable) { const r = document.createRange(); r.selectNodeContents(selectable); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }
    btn.textContent = t("selectToCopy");
  }
  setTimeout(() => { btn.textContent = t(labelKey); }, 2000);
}
function confirmTwice(btn, labelKey, confirmKey, action) {
  if (btn.dataset.confirm !== "1") {
    btn.dataset.confirm = "1";
    btn.textContent = t(confirmKey);
    setTimeout(() => { btn.dataset.confirm = ""; btn.textContent = t(labelKey); }, 5000);
    return;
  }
  btn.dataset.confirm = "";
  btn.textContent = t(labelKey);
  action();
}

// ---------- challenges ----------
const levelById = id => levels.find(lv => lv.id === id) || { name: { en: id }, points: 0 };
const draftKey = c => `${sid}:${lang}:${c.id}`;
const cur = () => challenges[current];

function renderLevels() {
  $("levels").innerHTML = levels.map(lv => {
    const items = challenges.map((c, i) => [c, i]).filter(([c]) => c.level === lv.id);
    if (!items.length) return "";
    const n = items.filter(([c]) => solved.has(c.id)).length;
    return `<div class="level"><h3><span class="lv-name">${esc(L(lv.name))}</span><span class="lv-pts">${lv.points} ${t("pts")}</span><span class="lv-count">${t("levelCount", { n, total: items.length })}</span></h3><div class="chips">${items.map(([c, i]) => {
      const done = solved.has(c.id);
      // "started" is local: a draft saved on this device for this challenge
      const hinted = !done && hintsUsed.has(c.id);
      const started = !done && !hinted && !season.locked && !!(drafts[draftKey(c)] || "").trim();
      const state = done ? " done" : hinted ? " hinted" : started ? " started" : "";
      const label = season.locked ? t("lockedChallenge", { n: i + 1 })
        : t("challengeAria", { n: i + 1, title: L(c.title) }) + (done ? t("solvedAria") : hinted ? t("hintedAria") : started ? t("startedAria") : "");
      return `<button type="button" class="chip${state}${i === current ? " active" : ""}" data-i="${i}" aria-label="${esc(label)}"${i === current ? ' aria-current="true"' : ""}>${i + 1}</button>`;
    }).join("")}</div></div>`;
  }).join("");
  $("pickerKey").hidden = !!season.locked;
  const n = challenges.filter(c => solved.has(c.id)).length;
  $("progText").textContent = t("progress", { n, total: challenges.length });
  $("progBar").style.width = (challenges.length ? n / challenges.length * 100 : 0) + "%";
}

// ---------- snow and lights ----------
// The header snow and the lights over the editor move until the player pauses them, and the choice is kept.
// With "reduce motion" on in the system nothing moves and the CSS hides the button.
let still = store.get(KEYS.still, false) === true;
function paintMotion() {
  document.documentElement.classList.toggle("still", still);
  const b = $("motionBtn"), k = still ? "motionPlay" : "motionPause";
  b.dataset.i18nAria = k;
  b.setAttribute("aria-label", t(k));
  b.title = t(k);
}
paintMotion();
$("motionBtn").onclick = () => { still = !still; store.set(KEYS.still, still); paintMotion(); };

// The string of lights over the editor: one bulb per --n, and a quick chase on a correct answer.
$("lights").innerHTML = Array.from({ length: 22 }, (_, i) => `<i style="--n:${i}"><b></b></i>`).join("");
function cheer() {
  const l = $("lights");
  l.classList.remove("cheer");
  void l.offsetWidth; // restart the animation on back-to-back solves
  l.classList.add("cheer");
  setTimeout(() => l.classList.remove("cheer"), 3600); // 5 × 0.5 s, plus up to 21 × 45 ms of stagger
}

function setVerdict(kind, html, sticky = true) {
  verdictSticky = sticky;
  const v = $("verdict");
  v.className = "verdict " + kind + (!sticky && kind === "info" ? " quiet" : "");
  v.querySelector(".mark").textContent = kind === "ok" ? "✓" : kind === "bad" ? "✗" : "…";
  v.querySelector("div").innerHTML = `<p>${html}</p>`;
}

function defaultVerdict() {
  const c = cur();
  const st = seasonState();
  if (solved.has(c.id)) return setVerdict("ok", t(st === "closed" ? "vSolvedPractice" : "vAlreadySolved"), false);
  if (st === "upcoming") return setVerdict("info", t("vUpcoming"), false);
  if (st === "closed") return setVerdict("info", t("vPractice"), false);
  setVerdict("info", t(token ? "vDefault" : "vGuest"), false);
}

function renderStatsLine(c) {
  if (season.locked) return;
  const s = stats.challenges[String(c.id)] || { solvers: 0, attempters: 0, first_blood: null };
  const closed = seasonState() === "closed";
  let text;
  if (!s.attempters) text = t(closed ? "statsNobodyClosed" : "statsNobody");
  else text = t(closed ? "statsSolvedClosed" : "statsSolved", { s: s.solvers, a: s.attempters, pct: Math.round(s.solvers / s.attempters * 100) });
  if (s.first_blood) text += ` · <span class="fb-badge">${t("firstBloodBy", { alias: esc(s.first_blood) })}</span>`;
  $("caseStats").innerHTML = text;
}

function updateChallengeState() {
  if (!challenges.length) return;
  const c = cur();
  const st = seasonState();
  const cost = c.points - c.discounted;
  const free = st === "closed" || solved.has(c.id) || hintsUsed.has(c.id);
  $("hint2Btn").textContent = free ? t("hint2") : t("hint2Cost", { n: cost });
  $("reviewBtn").hidden = !(st === "closed" || solved.has(c.id));
  $("submitBtn").disabled = st === "upcoming";
  $("caseWorth").textContent = hintsUsed.has(c.id) && !solved.has(c.id) && st !== "closed"
    ? t("worthNow", { n: c.discounted }) : "";
  if (!verdictSticky) defaultVerdict();
  renderStatsLine(c);
}

function loadChallenge(i) {
  if (!challenges.length) return;
  current = Math.max(0, Math.min(i, challenges.length - 1));
  const saved = store.get(KEYS.current, {}); saved[sid] = current; store.set(KEYS.current, saved);
  const c = cur();
  $("case").hidden = false;
  $("caseMeta").innerHTML = `<span>${t("caseMeta", { n: current + 1, total: challenges.length })}</span>` +
    `<span class="lvl">${esc(L(levelById(c.level).name))}</span><span>${c.points} ${t("pts")}</span>`;
  // Before the season starts the server sends no statements: show when they open instead.
  $("case").classList.toggle("locked", !!season.locked);
  if (season.locked) {
    $("caseTitle").textContent = t("lockedTitle", { date: fmtDate(season.season.start) });
    $("caseConcepts").innerHTML = "";
    $("casePrompt").innerHTML = t("lockedPrompt");
    $("caseCols").textContent = $("caseOrder").textContent = "";
  } else {
    $("caseTitle").textContent = L(c.title);
    $("caseConcepts").innerHTML = (c.concepts[lang] || c.concepts.en || []).map(x => `<span class="concept">${esc(x)}</span>`).join("");
    $("casePrompt").innerHTML = L(c.prompt); // trusted content served by our own API
    $("caseCols").textContent = L(c.columns);
    $("caseOrder").textContent = t(c.ordered ? "orderMatters" : "orderFree");
  }
  editor.setValue(drafts[draftKey(c)] || "");
  ["hint", "hint2", "hint2Confirm", "review", "results"].forEach(id => { $(id).hidden = true; });
  $("hintText").innerHTML = season.locked ? "" : L(c.hint);
  verdictSticky = false;
  updateChallengeState();
  renderLevels();
  renderHistory();
  if (!panel("challenges").hidden) syncView();
}

function renderTable(target, columns, rows, total) {
  const head = `<tr>${columns.map(c => `<th>${esc(c)}</th>`).join("")}</tr>`;
  const body = rows.map(row => `<tr>${row.map(v => v === null ? `<td class="null">NULL</td>` : `<td>${esc(v)}</td>`).join("")}</tr>`).join("");
  $(target + "Table").innerHTML = `<thead>${head}</thead><tbody>${body}</tbody>`;
  $(target + "Head").textContent = (total === 1 ? t("resultHeadOne") : t("resultHead", { n: num(total) })) + (total > rows.length ? t("resultShown", { n: rows.length }) : "");
  $(target).hidden = !columns.length;
}

async function tryLocal() {
  if (!runner || $("tryBtn").disabled) return;
  const sql = editor.getValue().trim();
  if (!sql) { setVerdict("info", t("vEmpty")); return; }
  const cid = cur().id;
  $("tryBtn").disabled = true;
  try {
    const r = await runner.run(L(season.schema).sql, sql, { limit: 200, timeout: 3000 });
    if (cur().id !== cid) return;
    warmTry(r);
    if (!r.ok) {
      $("results").hidden = true;
      setVerdict("bad", `<strong>${t("sqlError")}</strong> ${esc(r.error)}`);
      return;
    }
    renderTable("results", r.columns, r.values, r.total);
    setVerdict("info", r.columns.length ? t("vPreview") : t("vNoRowsLocal"));
  } catch (e) {
    $("results").hidden = true;
    if (e.timeout) setVerdict("bad", `<strong>${t("sqlError")}</strong> ${t("tryTimeout")}`);
    else tryUnavailable();
  } finally {
    $("tryBtn").disabled = !!$("tryNote").dataset.i18n;
  }
}

function setTryNote(key) {
  // data-i18n keeps the note translated if the language changes later
  const note = $("tryNote");
  if (key) { note.dataset.i18n = key; note.textContent = t(key); }
  else { delete note.dataset.i18n; note.textContent = ""; }
}

function tryUnavailable() {
  tryReady = false;
  setTryNote("tryUnavailable");
  $("tryBtn").disabled = true;
}

async function submit() {
  const c = cur();
  const sql = editor.getValue().trim();
  if (!sql) { setVerdict("info", t("vEmpty")); return; }
  if (offline) { setVerdict("info", t("offlineSubmit")); return; }
  if (!token) { setVerdict("info", t("vNeedJoin")); $("aliasInput").focus(); return; }
  $("submitBtn").disabled = true;
  $("submitBtn").setAttribute("aria-busy", "true");
  try {
    const r = await sApi("/submit", { method: "POST", body: { challenge_id: c.id, sql, lang } });
    remember(c, sql, r);
    if (r.error) { $("results").hidden = true; setVerdict("bad", `<strong>${t("sqlError")}</strong> ${esc(r.message)}`); return; }
    renderTable("results", r.columns, r.rows, r.total_rows);
    if (!r.correct) {
      const mark = markResult(c, r);
      setVerdict("bad", `<strong>${t(r.code === "hidden_mismatch" ? "hiddenCheck" : "notYet")}</strong> ${esc(r.message)}` +
        (mark ? ` <span class="mark-note">${mark}</span>` : ""));
      return;
    }
    solved.add(c.id);
    if (r.review) { (reviewCache[c.id] = reviewCache[c.id] || {})[lang] = r.review; }
    const from = challenges.indexOf(c); // the submitted challenge, even if another was opened meanwhile
    const order = challenges.map((x, i) => (from + 1 + i) % challenges.length);
    const next = order.find(i => !solved.has(challenges[i].id));
    let html = `<strong>${esc(r.message)}</strong>`;
    if (r.new_solve) html += " " + t("plusPoints", { n: r.points });
    if (r.first_blood) html += ` <span class="fb-badge">${t("firstBloodYou")}</span>`;
    html += next !== undefined ? ` <button type="button" class="primary" id="nextBtn">${t("nextChallenge")}</button>` : " " + t("allDone");
    setVerdict("ok", html);
    cheer();
    const nb = $("nextBtn"); if (nb) nb.onclick = () => loadChallenge(next);
    renderLevels();
    showReview();
    refreshStats();
    refreshMe();
    loadBoard();
  } catch (e) {
    setVerdict("bad", esc(e.message));
  } finally { $("submitBtn").disabled = seasonState() === "upcoming"; $("submitBtn").removeAttribute("aria-busy"); }
}

// ---------- your submissions to this challenge, kept in this browser ----------
const HISTORY_MAX = 10;
function remember(c, sql, r) {
  const k = draftKey(c);
  const list = (sent[k] || []).filter(h => h.sql !== sql); // the same query again moves to the top
  list.unshift({ sql, ok: !!r.correct, err: !!r.error, at: Date.now() });
  sent[k] = list.slice(0, HISTORY_MAX);
  try { store.set(KEYS.history, sent); } catch (e) {}
  if (cur() === c) renderHistory();
}
function renderHistory() {
  const list = challenges.length ? sent[draftKey(cur())] || [] : [];
  const box = $("history");
  box.hidden = !list.length;
  if (!list.length) { box.open = false; return; }
  $("historySummary").textContent = t("historyTitle", { n: list.length });
  const time = ms => new Date(ms).toLocaleString(LOCALES[lang], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  $("historyList").innerHTML = list.map((h, i) => {
    const mark = h.ok ? "ok" : "bad";
    const label = t(h.ok ? "historyOk" : h.err ? "historyErr" : "historyBad");
    return `<li class="${mark}"><span class="h-mark" aria-hidden="true">${h.ok ? "✓" : "✗"}</span>` +
      `<span class="h-meta"><span class="sr">${label}, </span>${time(h.at)}</span>` +
      `<code translate="no">${esc(h.sql.replace(/\s+/g, " ").slice(0, 120))}${h.sql.length > 120 ? "…" : ""}</code>` +
      `<button type="button" class="linkish" data-use="${i}">${t("historyUse")}</button></li>`;
  }).join("");
}
$("historyList").addEventListener("click", e => {
  const b = e.target.closest("[data-use]");
  if (!b) return;
  const h = (sent[draftKey(cur())] || [])[+b.dataset.use];
  if (!h) return;
  replaceQuery(h.sql);
  $("sql").focus();
});

// Replaces the whole query in a way the browser's Undo can take back.
function replaceQuery(text) {
  const ta = $("sql");
  ta.focus();
  ta.select();
  if (!document.execCommand || !document.execCommand("insertText", false, text)) {
    editor.setValue(text);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
  }
}

// ---------- Format ----------
function formatQuery() {
  const sql = editor.getValue();
  if (!sql.trim()) return;
  const out = window.SVFormat.format(sql);
  if (out !== sql) replaceQuery(out);
}
$("formatBtn").onclick = formatQuery;
$("sql").addEventListener("keydown", e => {
  if (e.shiftKey && e.altKey && !e.ctrlKey && !e.metaKey && e.code === "KeyF") { e.preventDefault(); formatQuery(); }
});

// ---------- warm-up: three steps with Try before the first real challenge, no points ----------
let warmCount = null;
function warmState() { return store.get(KEYS.warmup, { step: 0, done: false }); }
function warmTable() {
  const tables = season ? L(season.schema).tables || [] : [];
  return tables.length ? tables[0].name : null;
}
function renderWarmup() {
  const w = warmState(), table = warmTable();
  const show = !w.done && !!table && tryReady && solved.size === 0 && !offline;
  $("warmup").hidden = !show;
  if (!show) return;
  const code = s => `<code translate="no">${esc(s)}</code>`;
  const steps = [
    t("warm1", { q: code(`SELECT * FROM ${table}`) }),
    t("warm2", { bad: code("SELEC") }),
    t("warm3", { table: code(table), fn: code("COUNT(*)") }),
  ];
  $("warmupSteps").innerHTML = steps.map((s, i) =>
    `<li class="${i < w.step ? "done" : i === w.step ? "now" : ""}"${i === w.step ? ' aria-current="step"' : ""}>` +
    `<span class="w-mark" aria-hidden="true">${i < w.step ? "✓" : i + 1}</span><span>${s}` +
    (i === 0 && w.step === 0 ? ` <button type="button" class="linkish" id="warmType">${t("warmType")}</button>` : "") +
    `</span></li>`).join("") +
    (w.step >= 3 ? `<li class="now finish"><span class="w-mark" aria-hidden="true">★</span><span>${t("warmDone")} ` +
      `<button type="button" class="primary" id="warmStart">${t("warmStart")}</button></span></li>` : "");
  const typeBtn = $("warmType");
  if (typeBtn) typeBtn.onclick = () => { replaceQuery(`SELECT * FROM ${table}`); };
  const startBtn = $("warmStart");
  if (startBtn) startBtn.onclick = () => { store.set(KEYS.warmup, { step: 3, done: true }); renderWarmup(); loadChallenge(0); $("sql").focus(); };
}
async function warmTry(r) {
  const w = warmState();
  if (w.done || $("warmup").hidden) return;
  let step = w.step;
  if (step === 0 && r.ok && r.columns.length) step = 1;
  else if (step === 1 && !r.ok) step = 2;
  else if (step === 2 && r.ok && r.columns.length === 1 && r.values.length === 1) {
    if (warmCount === null) {
      const c = await runner.run(L(season.schema).sql, `SELECT COUNT(*) FROM "${warmTable().replace(/"/g, '""')}"`).catch(() => null);
      warmCount = c && c.ok ? c.values[0][0] : null; // null: try again next time
    }
    if (warmCount !== null && r.values[0][0] === warmCount) step = 3;
  }
  if (step !== w.step) { store.set(KEYS.warmup, { step, done: false }); renderWarmup(); }
}
$("warmupSkip").onclick = () => { store.set(KEYS.warmup, { ...warmState(), done: true }); renderWarmup(); $("case").focus(); };

// Hints: the first is free; during the season the second lowers this challenge's points.
function hintsMenu(open) {
  $("hintsMenu").hidden = !open;
  $("hintsBtn").setAttribute("aria-expanded", String(open));
}
$("hintsBtn").onclick = () => hintsMenu($("hintsMenu").hidden);
document.addEventListener("click", e => { if (!e.target.closest(".hints")) hintsMenu(false); });
document.querySelector(".hints").addEventListener("keydown", e => {
  if (e.key === "Escape" && !$("hintsMenu").hidden) { hintsMenu(false); $("hintsBtn").focus(); }
});
$("hintBtn").onclick = () => { hintsMenu(false); $("hint").hidden = !$("hint").hidden; };
$("hint2Btn").onclick = async () => {
  hintsMenu(false);
  const c = cur();
  if (!$("hint2").hidden) { $("hint2").hidden = true; return; }
  if (c.hint2) return showHint2(L(c.hint2), "");
  if (!token) return showHint2("", t("hint2NeedJoin"));
  if (solved.has(c.id) || hintsUsed.has(c.id)) return unlockHint2();
  $("hint2ConfirmText").innerHTML = t("hint2Confirm", { cost: c.points - c.discounted, worth: c.discounted, points: c.points });
  $("hint2Confirm").hidden = false;
};
$("hint2Yes").onclick = () => { $("hint2Confirm").hidden = true; unlockHint2(); };
$("hint2No").onclick = () => { $("hint2Confirm").hidden = true; };

function showHint2(text, note) {
  $("hint2Text").innerHTML = text;
  $("hint2Note").textContent = note;
  $("hint2").hidden = false;
}

async function unlockHint2() {
  const c = cur();
  const cached = hint2Cache[c.id] && hint2Cache[c.id][lang];
  if (cached) return showHint2(cached.hint, cached.note);
  try {
    const r = await sApi("/hints", { method: "POST", body: { challenge_id: c.id, lang } });
    const note = r.cost ? t("hint2Paid", { n: c.discounted }) : "";
    (hint2Cache[c.id] = hint2Cache[c.id] || {})[lang] = { hint: r.hint, note };
    if (r.cost) hintsUsed.add(c.id);
    showHint2(r.hint, note);
    updateChallengeState();
    $("hint2").hidden = false;
  } catch (e) {
    showHint2("", e.message);
  }
}

// Explanation and reference solution, after solving or once the season ends.
$("reviewBtn").onclick = () => { if (!$("review").hidden) { $("review").hidden = true; return; } showReview(); };
async function showReview() {
  const c = cur();
  let data = c.explanation ? { explanation: L(c.explanation), solution: L(c.solution) } : reviewCache[c.id] && reviewCache[c.id][lang];
  if (!data) {
    try {
      data = await sApi(`/challenges/${c.id}/review?lang=${lang}`);
      (reviewCache[c.id] = reviewCache[c.id] || {})[lang] = data;
    } catch (e) { return; }
  }
  if (cur().id !== c.id) return;
  $("reviewText").innerHTML = data.explanation;
  $("reviewSql").textContent = data.solution;
  $("review").hidden = false;
}
$("useSol").onclick = () => {
  editor.setValue($("reviewSql").textContent);
  drafts[draftKey(cur())] = editor.getValue(); store.set(KEYS.drafts, drafts);
  editor.focus();
};

// Alt+↓ / Alt+↑ (⌥ on a Mac): next / previous challenge, from anywhere on the Challenges tab,
// the editor included. Alt+←/→ stay the browser's Back and Forward.
document.addEventListener("keydown", e => {
  if (!e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
  if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
  const el = e.target;  // other fields keep Alt+arrows (dropdowns, caret moves on a Mac)
  if (el !== $("sql") && (el.isContentEditable || ["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName))) return;
  if (panel("challenges").hidden || !challenges.length) return;
  const to = current + (e.key === "ArrowDown" ? 1 : -1);
  if (to < 0 || to >= challenges.length) return;
  e.preventDefault();
  loadChallenge(to);
});

$("levels").addEventListener("click", e => { const b = e.target.closest(".chip"); if (b) loadChallenge(+b.dataset.i); });
$("submitBtn").onclick = submit;
$("tryBtn").onclick = tryLocal;

async function refreshStats() {
  try { stats = await sApi("/stats"); if (challenges.length) renderStatsLine(cur()); } catch (e) {}
}

// The sidebar's Tables pane: every table and column; a click adds the name to the query.
// After a wrong answer, point at the part of the player's own result that's off. Only facts
// about their rows and the public column list: never which rows the answer has.
function markResult(c, r) {
  const d = r.details || {};
  const body = $("resultsTable").tBodies[0];
  if (!body) return "";
  const rows = [...body.rows];
  if (r.code === "duplicate_rows") {
    const seen = new Map();
    r.rows.forEach((row, i) => { const k = JSON.stringify(row); seen.set(k, [...(seen.get(k) || []), i]); });
    let n = 0;
    for (const idx of seen.values()) if (idx.length > 1) idx.forEach(i => { if (rows[i]) { rows[i].classList.add("off"); n++; } });
    return n ? t("markDup") : "";
  }
  if (r.code === "order" && Number.isInteger(d.first_off)) {
    const row = rows[d.first_off];
    if (!row) return t("markOrderFar", { n: d.first_off + 1 });  // past the preview
    row.classList.add("off");
    const box = row.closest(".table-scroll");
    box.scrollTop = Math.max(0, row.offsetTop - box.clientHeight / 2);
    return t("markOrder", { n: d.first_off + 1 });
  }
  // Too many columns, and exactly the extra ones have names outside the list: mark those.
  // Anything else (too few, or other aliases) is left to the message.
  if (r.code === "column_count" && d.got > d.expected) {
    const want = L(c.columns).split(",").map(s => s.trim().toLowerCase());
    const extra = [...$("resultsTable").tHead.rows[0].cells].filter(th => !want.includes(th.textContent.trim().toLowerCase()));
    if (extra.length !== d.got - d.expected) return "";
    extra.forEach(th => th.classList.add("off"));
    return t("markCols");
  }
  return "";
}

function renderTablesRef() {
  if (!season) return;
  $("tablesList").innerHTML = L(season.schema).tables.map(tb => {
    const cols = tb.columns.map(c => {
      const cls = c.pk ? " pk" : c.ref ? " fk" : "";
      const title = c.ref ? t("refTitle", { table: c.ref.table, column: c.ref.column }) : c.pk ? t("pkTitle") : c.type || "";
      return `<button type="button" class="ref-col${cls}" data-insert="${esc(c.name)}" title="${esc(title)}" aria-label="${esc(t("insertAria", { name: c.name }))}">${esc(c.name)}</button>`;
    }).join("");
    return `<div class="ref-table"><div class="ref-head"><button type="button" class="ref-name" data-insert="${esc(tb.name)}" aria-label="${esc(t("insertAria", { name: tb.name }))}">${esc(tb.name)}</button>` +
      `<span class="ref-rows">${t("rowsCount", { n: tb.rows })}</span></div><div class="ref-cols">${cols}</div></div>`;
  }).join("");
}
$("tablesList").addEventListener("click", e => {
  const b = e.target.closest("[data-insert]");
  if (b && editor) editor.insertAtCaret(b.dataset.insert);
});

// SQL quick reference: generic examples in the order the challenges need them.
const GUIDE = [
  ["gBasics", [
    ["SELECT name, age FROM t WHERE age > 30 AND name LIKE 'A%'", "gFilter"],
    ["ORDER BY age DESC, name LIMIT 5", "gOrder"],
    ["SELECT DISTINCT role FROM t", "gDistinct"],
    ["WHERE x IS NULL", "gNull"],
    ["COALESCE(x, 0)", "gCoalesce"],
  ]],
  ["gJoins", [
    ["FROM a JOIN b ON b.a_id = a.id", "gJoin"],
    ["FROM a LEFT JOIN b ON b.a_id = a.id", "gLeft"],
    ["FROM t AS c JOIN t AS p ON p.id = c.parent_id", "gSelf"],
  ]],
  ["gGroups", [
    ["SELECT g, COUNT(*), AVG(x) FROM t GROUP BY g", "gGroup"],
    ["HAVING COUNT(*) > 2", "gHaving"],
  ]],
  ["gSub", [
    ["WHERE x > (SELECT AVG(x) FROM t)", "gScalar"],
    ["WHERE id IN (SELECT a_id FROM b)", "gIn"],
    ["WITH big AS (SELECT * FROM t WHERE x > 10)\nSELECT COUNT(*) FROM big", "gCte"],
    ["WITH RECURSIVE n(x) AS (\n  SELECT 1\n  UNION ALL\n  SELECT x + 1 FROM n WHERE x < 10\n)\nSELECT x FROM n", "gRecursive"],
  ]],
  ["gWindow", [
    ["ROW_NUMBER() OVER (PARTITION BY g ORDER BY x DESC)", "gRowNumber"],
    ["RANK() OVER (ORDER BY x DESC)", "gRank"],
    ["SUM(x) OVER (ORDER BY day)", "gRunning"],
  ]],
  ["gMore", [
    ["CASE WHEN x >= 10 THEN 'high' ELSE 'low' END", "gCase"],
    ["first || ' ' || last", "gConcat"],
    ["ROUND(AVG(x), 2)", "gRound"],
    ["strftime('%Y', day)", "gDate"],
  ]],
];
function renderGuide() {
  const html = `<p class="guide-order">${t("gRunOrder")}</p>` + GUIDE.map(([title, items]) =>
    `<section><h3>${t(title)}</h3>${items.map(([sql, note]) =>
      `<button type="button" class="guide-item" data-insert="${esc(sql)}"><code translate="no">${esc(sql)}</code><span>${t(note)}</span></button>`).join("")}</section>`
  ).join("");
  $("guideSide").innerHTML = html;
  $("guideMain").innerHTML = html;
}
["guideSide", "guideMain"].forEach(id => $(id).addEventListener("click", e => {
  const b = e.target.closest("[data-insert]");
  if (b && editor) editor.insertAtCaret(b.dataset.insert);
}));

function showSide(name) {
  if (!["tables", "guide"].includes(name)) name = "levels";
  store.set(KEYS.side, name);
  $("sideLevels").hidden = name !== "levels";
  $("sideTables").hidden = name !== "tables";
  $("sideGuide").hidden = name !== "guide";
  document.querySelectorAll("#sideTabs button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.side === name)));
}
document.querySelectorAll("#sideTabs button").forEach(b => { b.onclick = () => showSide(b.dataset.side); });
showSide(store.get(KEYS.side, "levels"));

function renderSchema() {
  if (!season) return;
  renderTablesRef();
  renderGuide();
  const tables = L(season.schema).tables;
  window.SVDiagram.render($("schemaDiagram"), tables, {
    rows: n => t("rowsCount", { n }),
    title: n => t("diagramTitle", { n }),
  });
  $("schemaNote").innerHTML = t("schemaNote");
}

// ---------- leaderboard ----------
function renderSummary() {
  const box = $("summary");
  const s = season && season.summary;
  box.hidden = !s;
  if (!s) return;
  const title = id => { const c = challenges.find(x => x.id === id); return c ? `#${challenges.indexOf(c) + 1} ${esc(L(c.title))}` : ""; };
  const podium = s.players.map((p, i) =>
    `<li class="podium-${i + 1}"><span class="place">${i + 1}</span><span class="who">${esc(p.alias)}</span><span class="pts">${num(p.points)} ${t("pts")}</span></li>`
  ).join("");
  const facts = [];
  facts.push(t("summaryTotals", { players: num(s.totals.players), submissions: num(s.totals.submissions), solves: num(s.totals.solves) }));
  if (s.teams.length) facts.push(t("summaryTeam", { name: `<b>${esc(s.teams[0].name)}</b>`, n: num(s.teams[0].points) }));
  if (s.most_solved) facts.push(t("summaryMost", { title: title(s.most_solved.id), n: s.most_solved.solvers }));
  if (s.hardest) facts.push(t("summaryHardest", { title: title(s.hardest.id), s: s.hardest.solvers, a: s.hardest.attempters }));
  box.innerHTML = (podium ? `<ol class="podium">${podium}</ol>` : `<p>${t("boardEmpty")}</p>`) +
    `<ul class="facts">${facts.map(f => `<li>${f}</li>`).join("")}</ul>`;
}

function renderBoard() {
  const closed = seasonState() === "closed";
  $("boardTitle").textContent = t(closed ? "finalStandings" : "tabLeaderboard");
  document.querySelectorAll("#boardKind button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.kind === boardKind)));
  renderSummary();
  const rows = boards[boardKind];
  const head = boardKind === "players"
    ? `<tr><th>#</th><th>${t("colAlias")}</th><th>${t("colSchool")}</th><th class="num">${t("colSolved")}</th><th class="num">${t("colPoints")}</th></tr>`
    : `<tr><th>#</th><th>${t("colTeam")}</th><th class="num">${t("colMembers")}</th><th class="num">${t("colSolved")}</th><th class="num">${t("colPoints")}</th></tr>`;
  $("boardHead").innerHTML = head;
  $("boardHead").parentElement.dataset.kind = boardKind;
  if (rows === null) { $("boardBody").innerHTML = `<tr><td colspan="5" class="empty">${t("loading")}</td></tr>`; return; }
  if (!rows.length) {
    $("boardBody").innerHTML = `<tr><td colspan="5" class="empty">${t(boardKind === "players" ? "boardEmpty" : "teamsEmpty")}</td></tr>`;
    return;
  }
  const was = boardPrev[boardKind];
  const moved = r => { const k = r.alias || r.name, p = was && was.get(k); return p ? { up: p.position - r.position, gained: r.points > p.points } : null; };
  const arrow = r => { const m = moved(r); return m && m.up > 0 ? ` <span class="moved" title="${esc(t("movedUp", { n: m.up }))}"><span aria-hidden="true">▲${m.up}</span><span class="sr">${t("movedUp", { n: m.up })}</span></span>` : ""; };
  const flash = r => { const m = moved(r); return m && m.gained ? "gained" : ""; };
  $("boardBody").innerHTML = rows.map(r => {
    const podium = (r.position <= 3 ? "podium-" + r.position : "") + " " + flash(r);
    if (boardKind === "teams") {
      const mine = me && me.team && me.team.name === r.name ? "mine" : "";
      return `<tr class="${podium} ${mine}"><td class="pos">${r.position}${arrow(r)}</td><td class="alias">${esc(r.name)}</td><td class="num">${r.members}</td><td class="num">${r.solved}</td><td class="pts">${num(r.points)}</td></tr>`;
    }
    const mine = me && r.alias === me.alias ? "mine" : "";
    const badges = (r.first_bloods ? ` <span class="fb-badge" title="${esc(t("firstBloods", { n: r.first_bloods }))}">${t("fbShort", { n: r.first_bloods })}</span>` : "") +
      (r.team ? `<span class="team-tag">${esc(r.team)}</span>` : "");
    return `<tr class="${podium} ${mine}"><td class="pos">${r.position}${arrow(r)}</td><td class="alias">${esc(r.alias)}${badges}${r.school ? `<span class="sub">${esc(r.school)}</span>` : ""}</td><td class="uni">${esc(r.school || "—")}</td><td class="num">${r.solved}</td><td class="pts">${num(r.points)}</td></tr>`;
  }).join("");
  if (boardTime) $("boardUpdated").textContent = t("updated", { time: boardTime.toLocaleTimeString(LOCALES[lang], { hour: "numeric", minute: "2-digit" }) }) +
    (closed ? "" : " · " + t("liveNote"));
}

async function loadBoard() {
  if (!sid) return;
  try {
    const kind = boardKind, forSeason = sid;
    const data = await sApi(`/leaderboard?kind=${kind}`);
    if (sid !== forSeason) return;
    // keep the last rows the player saw, to mark who moved up since
    if (boards[kind]) boardPrev[kind] = new Map(boards[kind].map(r => [r.alias || r.name, r]));
    boards[kind] = data.rows; boardTime = new Date();
    if (kind === boardKind) renderBoard();
  } catch (e) {
    $("boardUpdated").textContent = t("boardFail", { msg: e.message });
  }
}
document.querySelectorAll("#boardKind button").forEach(b => {
  b.onclick = () => { boardKind = b.dataset.kind; store.set(KEYS.kind, boardKind); renderBoard(); loadBoard(); };
});

// ---------- teams and classes ----------
function renderGroups() {
  const guest = !me;
  $("groupsGuest").hidden = !guest;
  $("teamCard").hidden = guest;
  $("classCard").hidden = guest;
  if (guest) return;

  const team = me.team;
  $("teamView").hidden = !team;
  $("teamForms").hidden = !!team;
  if (team) {
    $("teamName").textContent = team.name;
    $("teamCode").textContent = team.code;
    $("teamMembers").innerHTML = team.members.map(m => `<li>${esc(m)}</li>`).join("") +
      Array.from({ length: Math.max(0, team.max - team.members.length) }, () => `<li class="open">${t("openSeat")}</li>`).join("");
    $("teamCount").textContent = t("teamCount", { n: team.members.length, max: team.max });
  }

  const classes = me.classes || [];
  $("classList").innerHTML = classes.length
    ? classes.map(c => `<button type="button" class="class-pill${c.id === openClassId ? " on" : ""}" data-class="${c.id}">${esc(c.name)}<small>${t(c.role === "owner" ? "roleOwner" : "roleMember")}</small></button>`).join("")
    : `<p class="muted">${t("noClasses")}</p>`;
  if (openClassId && !classes.some(c => c.id === openClassId)) { openClassId = null; classData = null; }
  renderClass();
}

function groupError(target, e) { $(target).textContent = e.message; }

$("teamCreate").addEventListener("submit", async e => {
  e.preventDefault();
  $("teamMsg").textContent = "";
  try { await api("/api/teams", { method: "POST", body: { name: $("teamNameInput").value } }); $("teamNameInput").value = ""; await refreshMe(); loadBoard(); }
  catch (err) { groupError("teamMsg", err); }
});
$("teamJoin").addEventListener("submit", async e => {
  e.preventDefault();
  $("teamMsg").textContent = "";
  try { await api("/api/teams/join", { method: "POST", body: { code: $("teamCodeInput").value } }); $("teamCodeInput").value = ""; await refreshMe(); loadBoard(); }
  catch (err) { groupError("teamMsg", err); }
});
$("teamLeave").onclick = () => confirmTwice($("teamLeave"), "leaveTeam", "leaveTeamConfirm", async () => {
  try { await api("/api/teams/leave", { method: "POST" }); await refreshMe(); loadBoard(); } catch (err) { groupError("teamMsg", err); }
});
$("teamCopy").onclick = () => copyText(me.team.code, $("teamCopy"), $("teamCode"), "copy");

$("classCreate").addEventListener("submit", async e => {
  e.preventDefault();
  $("classMsg").textContent = "";
  try {
    const r = await api("/api/classes", { method: "POST", body: { name: $("classNameInput").value } });
    $("classNameInput").value = ""; openClassId = r.class.id; await refreshMe(); loadClass(openClassId);
  } catch (err) { groupError("classMsg", err); }
});
$("classJoin").addEventListener("submit", async e => {
  e.preventDefault();
  $("classMsg").textContent = "";
  try {
    const r = await api("/api/classes/join", { method: "POST", body: { code: $("classCodeInput").value } });
    $("classCodeInput").value = ""; openClassId = r.class.id; await refreshMe(); loadClass(openClassId);
  } catch (err) { groupError("classMsg", err); }
});
$("classList").addEventListener("click", e => {
  const b = e.target.closest("[data-class]");
  if (!b) return;
  openClassId = +b.dataset.class;
  renderGroups();
  loadClass(openClassId);
});

async function loadClass(id) {
  try { classData = await sApi(`/classes/${id}`); }
  catch (e) { classData = null; $("classMsg").textContent = e.message; }
  renderClass();
}

function renderClass() {
  const box = $("classView");
  if (!classData || classData.class.id !== openClassId) { box.hidden = true; return; }
  box.hidden = false;
  const c = classData.class;
  $("classTitle").textContent = c.name;
  $("classCode").textContent = c.code;
  $("classRole").textContent = t(c.role === "owner" ? "classOwnerNote" : "classMemberNote");
  $("classLeave").hidden = c.role === "owner";
  const rows = classData.leaderboard;
  $("classBoard").innerHTML = rows.length
    ? rows.map(r => `<tr><td class="pos">${r.position}</td><td class="alias">${esc(r.alias)}</td><td class="num">${r.solved}</td><td class="pts">${num(r.points)}</td><td class="num">${r.attempts}</td></tr>`).join("")
    : `<tr><td colspan="5" class="empty">${t("classEmpty", { code: esc(c.code) })}</td></tr>`;

  const prog = classData.progress;
  $("classProgress").hidden = !prog;
  if (!prog) return;
  const ids = prog.challenges;
  const head = `<tr><th>${t("colStudent")}</th>${ids.map((id, i) => `<th class="num" title="${esc(L((challenges.find(x => x.id === id) || {}).title || {}))}">${i + 1}</th>`).join("")}</tr>`;
  const stuckRow = `<tr class="stuck-row"><th>${t("stuckRow")}</th>${ids.map(id => {
    const n = prog.stuck[String(id)];
    return `<td class="num${n ? " hot" : ""}">${n || ""}</td>`;
  }).join("")}</tr>`;
  const body = prog.rows.map(r => `<tr><th>${esc(r.alias)}</th>${ids.map(id => {
    const cell = r.cells[String(id)];
    const label = t("cell_" + cell.status, { n: cell.attempts }) + (cell.hint ? " · " + t("cellHint") : "");
    const text = cell.status === "stuck" ? cell.attempts : cell.status === "solved" ? "✓" : "";
    return `<td class="cell ${cell.status}${cell.hint ? " hinted" : ""}" title="${esc(label)}"><span class="sr">${esc(label)}</span><span aria-hidden="true">${text}</span></td>`;
  }).join("")}</tr>`).join("");
  $("progressTable").innerHTML = `<thead>${head}</thead><tbody>${stuckRow}${body}</tbody>`;
}
$("classCopy").onclick = () => copyText(classData.class.code, $("classCopy"), $("classCode"), "copy");
$("classLeave").onclick = () => confirmTwice($("classLeave"), "leaveClass", "leaveClassConfirm", async () => {
  try { await api(`/api/classes/${openClassId}/leave`, { method: "POST" }); openClassId = null; classData = null; await refreshMe(); }
  catch (err) { groupError("classMsg", err); }
});

// ---------- tabs and the address ----------
const panel = name => $("panel-" + name); // ids differ from the tab names, so an old #link never jumps the page
function addressOf(name) {
  const base = lang === "es" ? "/es/" : "/";
  if (name === "challenges") return challenges.length ? `${base}challenges/${current + 1}/` : null;
  return name ? `${base}${name}/` : base;
}
// The view a visitor lands on keeps the site's own address and title, which is also what search engines index.
// Once they move to another challenge or tab, or if they came by a link to one, both name what's on screen.
let landing = arrival.tab ? "" : null, moved = false;
let opened = location.href; // the address the page shows: openAddress() skips events for it
function syncView() {
  const name = TABS.find(id => !panel(id).hidden);
  const c = challenges.length ? cur() : null;
  const view = name === "challenges" ? (c ? `challenges/${sid}/${current}` : null) : name;
  // Without a link to a view a visit lands on a challenge, so another tab, even before the season loads, is a move.
  if (view !== null && view !== landing) {
    if (landing === null && name === "challenges") landing = view;
    else moved = true;
  }
  const named = moved || landing === "";
  const page = !named ? "" : name === "challenges" ? (c && !season.locked ? L(c.title) : "") : t(name === "leaderboard" ? "tabLeaderboard" : "tabGroups");
  document.title = page ? `${page} – Frostvale SQL` : t("pageTitle");
  const address = addressOf(named ? name : ""); // null for a challenge before the season loads: leave it
  if (!address) return;
  if (location.pathname + location.search + location.hash !== address) history.replaceState(null, "", address);
  opened = location.href;
  document.querySelector('link[rel="canonical"]').href = SITE_URL + address;
}
function showTab(name) {
  name = String(name || "").split("/")[0];
  if (!TABS.includes(name)) name = "challenges";
  TABS.forEach(id => {
    const on = id === name;
    panel(id).hidden = !on;
    $("tab-" + id).setAttribute("aria-selected", String(on));
    $("tab-" + id).tabIndex = on ? 0 : -1; // one tab stop; arrows move between tabs
  });
  if (name === "leaderboard") loadBoard();
  if (name === "challenges" && editor) editor.refresh();
  syncView();
}
TABS.forEach(id => { $("tab-" + id).onclick = () => showTab(id); });
document.querySelector(".tabs").addEventListener("keydown", e => {
  const i = TABS.findIndex(id => $("tab-" + id) === document.activeElement);
  if (i < 0) return;
  const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
  if (next === undefined) return;
  e.preventDefault();
  const id = TABS[(next + TABS.length) % TABS.length];
  showTab(id);
  $("tab-" + id).focus();
});
// Back and Forward within the page, and an old #link typed into the address bar (browsers fire both events
// for that one, hence the check): open what the address names, which then becomes the new kind.
function openAddress() {
  if (location.href === opened) return;
  const to = readAddress();
  moved = true;
  if (to.challenge !== null && challenges.length) current = Math.max(0, Math.min(to.challenge, challenges.length - 1));
  showTab(to.tab || "challenges");
  if (to.challenge !== null && challenges.length) loadChallenge(current);
  opened = location.href;
}
window.addEventListener("popstate", openAddress);
window.addEventListener("hashchange", openAddress);
// "Skip to the challenge" and "Join the season" buttons
document.querySelector(".skip").addEventListener("click", e => {
  e.preventDefault();
  showTab("challenges");
  $("case").focus();
});
document.addEventListener("click", e => {
  if (!e.target.closest("[data-join]")) return;
  $("codeForm").hidden = true; $("joinForm").hidden = false;
  $("aliasInput").scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  $("aliasInput").focus({ preventScroll: true });
});
document.addEventListener("click", e => { const g = e.target.closest("[data-goto]"); if (g) showTab(g.dataset.goto); });

// ---------- boot ----------
function fatal(html) {
  const f = $("fatal"); f.innerHTML = html; f.hidden = false;
  $("countdown").textContent = ""; $("seasonPill").hidden = true;
}

async function boot() {
  editor = window.SVEditor.create($("sql"), {
    onChange: v => {
      if (!challenges.length) return;
      const k = draftKey(cur()), was = !!(drafts[k] || "").trim();
      drafts[k] = v; store.set(KEYS.drafts, drafts);
      if (was !== !!v.trim()) renderLevels(); // the chip's "started" mark
    },
    onRun: tryLocal,
    labels: () => ({ table: t("acTable"), column: t("acColumn"), keyword: t("acKeyword"), function: t("acFunction") }),
  });
  applyStatic();
  setCompact();
  showTab(arrival.tab || "challenges");
  if (!API) { fatal(t("noApi")); return; }
  const waking = setTimeout(() => { $("countdown").textContent = t("waking"); }, 4000);
  try {
    const list = await api("/api/seasons");
    clearTimeout(waking); // the server is up; loadSeason sets the countdown from here
    seasons = list.seasons;
    const saved = store.get(KEYS.season, null);
    const pick = seasons.some(s => s.id === saved) ? saved : list.current;
    await loadSeason(pick);
  } catch (e) {
    const copy = store.get(KEYS.offline, null);
    // only an unreachable server (status 0) falls back to the saved season, never a bug or an HTTP error
    if (e.status !== 0 || !copy || !copy.data) { fatal(t("noServer", { msg: esc(e.message) })); return; }
    // No server: the season from the last visit still lets Try run (submitting needs the server)
    offline = true;
    seasons = [{ id: copy.id, name: copy.data.season.name }];
    const f = $("fatal"); f.textContent = t("offlineMode"); f.hidden = false;
    await loadSeason(copy.id, copy.data);
  } finally {
    clearTimeout(waking);
  }
  if (offline) {
    startRunner();
    // when the server answers again, start over with the live season
    const retry = async () => {
      if (document.hidden) return;
      try { await api("/api/seasons"); location.reload(); } catch (e) {}
    };
    addEventListener("online", retry);
    setInterval(retry, 30000);
    return;
  }
  setInterval(tick, 1000);
  // The leaderboard refreshes itself while it's on screen: every 15 s in the season (30 s otherwise),
  // and at once when the player comes back to the tab.
  let lastLive = Date.now();
  const live = () => {
    if (document.hidden || offline) return;
    lastLive = Date.now();
    if (!panel("leaderboard").hidden) { loadBoard(); if (token) refreshMe(); }
    if (!panel("challenges").hidden) refreshStats();
  };
  setInterval(() => {
    const every = seasonState() === "active" && !panel("leaderboard").hidden ? 15000 : 30000;
    if (Date.now() - lastLive >= every - 500) live();
  }, 5000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - lastLive > 5000) live(); });

  startRunner();
}

function startRunner() {
  try {
    setTryNote("tryLoading");
    runner = window.SVSqlRunner.create();
    runner.ready.then(() => { tryReady = true; setTryNote(null); $("tryBtn").disabled = false; renderWarmup(); }, () => { tryUnavailable(); renderWarmup(); });
  } catch (e) {
    tryUnavailable();
  }
}

boot();
