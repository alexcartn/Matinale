"use strict";
(() => {
const $ = (s, r = document) => r.querySelector(s);
const app = $("#app"), audio = $("#audio");
const store = {
  get(k, d = null) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} }
};
const RATES = [0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];
// Noms des émissions et moment de la journée : emissions.json, fabriqué depuis veille/config/topics.json (scripts/emissions.py).
let EMS = {};
const showName = (id, fallback) => (EMS[id] && EMS[id].nom) || fallback || id;
const momentOf = id => (EMS[id] && EMS[id].moment) || "soir";
const MOMENTS = { matin: "Le matin", soir: "Le soir" };
const MONTHS = ["JAN", "FÉV", "MAR", "AVR", "MAI", "JUN", "JUL", "AOÛ", "SEP", "OCT", "NOV", "DÉC"];

const I = {
  play: '<path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/>',
  pause: '<rect x="6" y="4.5" width="4.5" height="15" rx="1.2"/><rect x="13.5" y="4.5" width="4.5" height="15" rx="1.2"/>',
  back: '<path d="M3.5 12a8.5 8.5 0 1 0 2.8-6.3"/><path d="M3.5 4v4.5H8"/>',
  fwd: '<path d="M20.5 12a8.5 8.5 0 1 1-2.8-6.3"/><path d="M20.5 4v4.5H16"/>',
  prev: '<path d="M6 5v14"/><path d="M19 6v12l-9-6z"/>',
  next: '<path d="M18 5v14"/><path d="M5 6v12l9-6z"/>',
  down: '<path d="M6 9l6 6 6-6"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>',
  dl: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  car: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.2"/><path d="M3.5 10.5l6.3.9M20.5 10.5l-6.3.9M12 14.2V21"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  jump: '<path d="M7 5.5v13l11-6.5z"/>',
  up: '<path d="M7 11v9H4v-9z"/><path d="M7 11l4-7a2 2 0 0 1 3 1.7L13.5 9H19a2 2 0 0 1 2 2.3l-1.2 6.5A2 2 0 0 1 17.8 19H7"/>',
  send: '<path d="M4 12l16-8-6 16-3-7z"/>',
  pod: '<circle cx="12" cy="10.5" r="2"/><path d="M12 12.5V21"/><path d="M8.6 14a4.8 4.8 0 1 1 6.8 0"/><path d="M6 16.6a8.3 8.3 0 1 1 12 0"/>'
};
const ico = (n, cls = "") => `<svg class="ico ${cls}" viewBox="0 0 24 24" aria-hidden="true">${I[n]}</svg>`;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = t => { t = Math.max(0, Math.floor(t || 0)); const h = Math.floor(t / 3600), m = Math.floor(t % 3600 / 60), s = t % 60; return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0"); };
const mins = t => Math.max(1, Math.round(t / 60)) + " min";
const safeUrl = u => /^https?:\/\//.test(u || "") ? u : "#";
async function j(u) { const r = await fetch(u, { cache: "no-cache" }); if (!r.ok) throw new Error(u); return r.json(); }

const S = { dates: [], notes: {}, audioIdx: {}, eps: [], cur: null, rate: parseFloat(store.get("rate", "1")) || 1,
  tab: "chap", sheet: false, car: false, sleepAt: 0, sleepEnd: false, sleepT: 0, dl: new Set(), wake: null, speaking: false, installEvt: null };

/* ---------- Pochette générée (date, thème) ---------- */
function seeded(str) { let h = 2166136261; for (const c of str) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 1000) / 1000; }; }
function cover(date, show) {
  const d = new Date(date + "T12:00:00"), r = seeded(date + show);
  let bg = `var(--${show}-bg)`, fg = `var(--${show}-ink)`;
  if (!getComputedStyle(document.documentElement).getPropertyValue(`--${show}-bg`).trim()) { const h = Math.floor(r() * 360); bg = `oklch(0.52 0.1 ${h})`; fg = `oklch(0.97 0.01 ${h})`; }   // émission ajoutée plus tard : couleur dérivée
  let ticks = ""; for (let i = 0; i < 31; i++) { const h = 6 + Math.floor(r() * 16); ticks += `<rect x="${14 + i * 5.6}" y="${186 - h}" width="2.2" height="${h}" rx="1" style="fill:${fg};opacity:${i % 5 === 0 ? 1 : .55}"/>`; }
  const nx = 14 + Math.floor(r() * 30) * 5.6 + 1.1;
  return `<svg viewBox="0 0 200 200" width="100%" height="100%" role="img" aria-label="${esc(showName(show))} du ${date}"><rect width="200" height="200" style="fill:${bg}"/>
    <text x="14" y="26" style="fill:${fg};font:700 10px var(--f-body);letter-spacing:.2em">${esc(showName(show).toUpperCase())}</text>
    <text x="10" y="138" style="fill:${fg};font:900 128px/1 var(--f-display)">${d.getDate()}</text>
    <text x="14" y="160" style="fill:${fg};font:800 20px var(--f-display);letter-spacing:.12em">${MONTHS[d.getMonth()]}</text>
    ${ticks}<rect x="${nx}" y="150" width="2.6" height="42" rx="1.3" style="fill:${fg}"/></svg>`;
}

/* ---------- Données ---------- */
function norm(n) {
  if (n.version >= 2) return n;
  n.topics.forEach(t => { t.chapters = (t.sections || []).flatMap(s => s.items.map((it, i) => ({ id: "c" + i, title: it.title, kicker: s.heading, summary: it.summary, sources: it.url ? [{ label: it.source || "Source", url: it.url }] : [] }))); });
  return n;
}
async function load() {
  try { EMS = await j("emissions.json"); } catch { EMS = {}; }
  try { S.dates = (await j("notes/index.json")).dates || []; } catch { S.dates = []; }
  try { S.audioIdx = await j("audio/index.json"); } catch { S.audioIdx = {}; }
  try { S.feeds = await j("feeds/index.json"); } catch { S.feeds = []; }
  const take = S.dates.slice(0, 7);
  await Promise.all(take.map(async d => { try { S.notes[d] = norm(await j(`notes/${d}.json`)); } catch {} }));
  S.eps = [];
  for (const d of take) {
    const n = S.notes[d]; if (!n) continue;
    for (const t of n.topics) {
      const ep = { key: `${d}/${t.id}`, date: d, id: t.id, topic: t, name: showName(t.id, t.title), moment: momentOf(t.id), audio: null, dur: 0 };
      if ((S.audioIdx[d] || []).includes(t.id)) { try { ep.audio = await j(`audio/${d}/${t.id}.json`); ep.dur = ep.audio.duration; } catch {} }
      S.eps.push(ep);
    }
  }
  try { const c = await caches.open("audio-v1"); (await c.keys()).forEach(r => S.dl.add(new URL(r.url).pathname)); } catch {}
}
/* ---------- Retours (pouces) : mémorisés ici, envoyés au dépôt en un geste ---------- */
const FBQ = "fbq";
const fbAll = () => { try { return JSON.parse(store.get(FBQ, "[]")) || []; } catch { return []; } };
const fbSave = a => store.set(FBQ, JSON.stringify(a.slice(-300)));
const fbId = (ep, id) => `${ep.key}/${id}`;
const fbRec = (ep, id) => fbAll().find(x => x.id === fbId(ep, id));
const fbGet = (ep, id) => { const r = fbRec(ep, id); return r ? r.v || 0 : 0; };
const fbTon = (ep, id) => { const r = fbRec(ep, id); return r ? r.o || "" : ""; };
const TONS = [["bien", "Bien dit"], ["long", "Trop long"], ["scolaire", "Trop scolaire"]];   // retour sur la manière, pas sur le sujet
const fbPending = () => fbAll().filter(x => !x.sent);
function fbSet(ep, id, v, o) {
  const c = (ep.topic.chapters || []).find(x => x.id === id); if (!c) return;
  const nv = v == null ? fbGet(ep, id) : (fbGet(ep, id) === v ? 0 : v);
  const no = o == null ? fbTon(ep, id) : (fbTon(ep, id) === o ? "" : o);
  const a = fbAll().filter(x => x.id !== fbId(ep, id));
  if (nv || no) a.push({ id: fbId(ep, id), d: ep.date, s: ep.id, c: id, t: c.title, k: c.kicker || "", u: [...new Set((c.sources || []).map(x => domain(x.url)).filter(Boolean))].slice(0, 4), v: nv, o: no, ts: Date.now(), sent: false });
  fbSave(a);
  if (v != null && nv) toast(nv > 0 ? "Noté : plus de ça" : "Noté : moins de ça");
  if (o != null && no) toast("Noté : " + TONS.find(x => x[0] === no)[1].toLowerCase());
  if (!S.sheet && !S.car) home();
}
const fbBtns = (ep, id, big) => `<div class="fbp ${big ? "big" : ""}" data-fbwrap="${esc(id)}"><button class="fbb" data-fb="1" data-fbch="${esc(id)}" aria-pressed="${fbGet(ep, id) > 0}" aria-label="Plus de ça">${ico("up")}<span>Plus de ça</span></button><button class="fbb down" data-fb="-1" data-fbch="${esc(id)}" aria-pressed="${fbGet(ep, id) < 0}" aria-label="Moins de ça">${ico("up")}<span>Moins</span></button></div>
  <div class="fbt" data-tonwrap="${esc(id)}" role="group" aria-label="La manière">${TONS.map(([k, l]) => `<button class="fbo" data-ton="${k}" data-fbch="${esc(id)}" aria-pressed="${fbTon(ep, id) === k}">${l}</button>`).join("")}</div>`;
function refreshFb() {
  const ep = S.cur; if (!ep) return;
  document.querySelectorAll("[data-fbwrap]").forEach(w => { const id = w.dataset.fbwrap; const v = fbGet(ep, id); w.querySelectorAll(".fbb").forEach(b => b.setAttribute("aria-pressed", String(+b.dataset.fb === v))); });
  document.querySelectorAll("[data-tonwrap]").forEach(w => { const o = fbTon(ep, w.dataset.tonwrap); w.querySelectorAll(".fbo").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.ton === o))); });
  const cf = $("#carfb"); if (cf && S._carChapId) cf.setAttribute("aria-pressed", String(fbGet(ep, S._carChapId) > 0));
  const n = fbPending().length, el = $("#fbcount"); if (el) el.textContent = n ? `${n} retour${n > 1 ? "s" : ""} à envoyer` : "Aucun retour en attente";
}
function sendFb() {
  const q = fbPending().slice(0, 20); if (!q.length) return toast("Rien à envoyer");
  const repo = location.pathname.split("/")[1] || "Matinale", owner = location.hostname.split(".")[0];
  const body = "Retours de lecture, envoyés depuis l'appli. Ne pas modifier : la tâche du matin les lit puis ferme cette demande.\n\n```json\n" + JSON.stringify(q.map(({ d, s, c, t, k, u, v, o }) => ({ d, s, c, t, k, u, v, o }))) + "\n```\n";
  const url = `https://github.com/${owner}/${repo}/issues/new?labels=retours&title=${encodeURIComponent("Retours " + new Date().toISOString().slice(0, 10))}&body=${encodeURIComponent(body)}`;
  const ids = new Set(q.map(x => x.id)); fbSave(fbAll().map(x => ids.has(x.id) ? { ...x, sent: true } : x));
  window.open(url, "_blank", "noopener"); refreshFb(); if (!S.sheet) home(); toast("Valide la demande sur GitHub pour envoyer");
}
const today = () => S.dates[0];
const todayEps = () => S.eps.filter(e => e.date === today()).sort((a, b) => (a.moment === b.moment ? 0 : a.moment === "matin" ? -1 : 1));
const momentEps = m => todayEps().filter(e => e.moment === m);
// Moment à proposer : le matin jusqu'à 14 h s'il reste à écouter, sinon le soir (s'il existe).
function nowMoment() {
  const left = m => momentEps(m).some(e => e.audio && posOf(e) < e.dur - 5);
  const has = m => momentEps(m).some(e => e.audio);
  const pref = new Date().getHours() < 14 ? ["matin", "soir"] : ["soir", "matin"];
  return pref.find(m => has(m) && left(m)) || pref.find(has) || "matin";
}
const epByKey = k => S.eps.find(e => e.key === k);
const audioUrl = ep => ep.audio ? `audio/${ep.date}/${ep.audio.file}` : "";
const posOf = ep => parseFloat(store.get("pos:" + ep.key, "0")) || 0;
const isDone = ep => store.get("done:" + ep.key) === "1" || (ep.dur && posOf(ep) > ep.dur - 5);   // écouté jusqu'au bout
const inProgress = ep => ep.audio && !isDone(ep) && posOf(ep) > 5;
const isDl = ep => ep.audio && [...S.dl].some(p => p.endsWith(audioUrl(ep)));
const chapters = ep => {
  if (!ep.audio) return [];
  return ep.audio.chapters.map(c => ({ ...c, note: (ep.topic.chapters || []).find(x => x.id === c.id) }));
};
function chapAt(ep, t) { const cs = chapters(ep); let k = 0; cs.forEach((c, i) => { if (t >= c.start - 0.05) k = i; }); return k; }

/* ---------- Accueil ---------- */
const dayTxt = (d, o = { weekday: "long", day: "numeric", month: "long" }) => new Date(d + "T12:00:00").toLocaleDateString("fr-FR", o);
const tagline = e => (e.topic.tagline || "").replace(/^Pilote\s*:\s*/i, "");   // l'étiquette « Pilote » le dit déjà
const pilotTag = e => e.topic.pilote ? '<span class="tag pil">Pilote</span>' : "";
function home() {
  const eps = todayEps(), withAudio = eps.filter(e => e.audio);
  const d = S.dates[0] ? new Date(S.dates[0] + "T12:00:00") : new Date();
  const isToday = S.dates[0] === new Date().toLocaleDateString("sv-SE");
  const dateTxt = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }) + (S.dates[0] && !isToday ? " · dernière édition" : "");
  const older = S.eps.filter(e => e.date !== today());
  const standalone = matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const row = e => {
    const p = e.dur ? Math.min(1, posOf(e) / e.dur) : 0, done = isDone(e);
    return `<button class="row ${done ? "done" : ""}" data-open="${esc(e.key)}"><div class="cv">${cover(e.date, e.id)}</div>
      <div><h3>${esc(e.name)}${pilotTag(e)}</h3><div class="meta">${tagline(e) ? `<span class="tl">${esc(tagline(e))}</span>` : ""}${e.audio ? (done ? "Écouté · " : "") + mins(e.dur) + " · " + chapters(e).filter(c => c.note).length + " sujets" : '<span class="tag">Audio en préparation</span>'}${isDl(e) ? " · hors ligne" : ""}</div>
      ${e.audio && !done && p > 0 ? `<div class="prog"><i style="width:${(p * 100).toFixed(1)}%"></i></div>` : ""}</div>
      <span class="play" data-play="${esc(e.key)}" aria-label="${done ? "Réécouter" : "Écouter"}">${ico(done ? "check" : "play", done ? "" : "fill")}</span></button>`;
  };
  const m = nowMoment(), mq = momentEps(m).filter(e => e.audio), resume = mq.some(inProgress);
  const block = k => {
    const L = momentEps(k); if (!L.length) return "";
    const A = L.filter(e => e.audio), tot = A.reduce((a, e) => a + e.dur, 0), allDl = A.length && A.every(isDl);
    // le gros bouton du haut lance déjà ce moment : ici, on propose de le télécharger
    const btn = !A.length ? "" : k === m && withAudio.length
      ? `<button class="mplay" data-act="dlm" data-m="${k}" aria-label="Télécharger ${MOMENTS[k].toLowerCase()}">${ico(allDl ? "check" : "dl")}<span>${allDl ? "Hors ligne" : "Télécharger"}</span></button>`
      : `<button class="mplay" data-act="moment" data-m="${k}" aria-label="Écouter ${MOMENTS[k].toLowerCase()}">${ico("play", "fill")}<span>Tout écouter</span></button>`;
    return `<section class="moment"><div class="moment-h"><div class="section-h">${MOMENTS[k]}${A.length ? " · " + mins(tot) : ""}</div>${btn}</div>
      <div class="list">${L.map(row).join("")}</div></section>`;
  };
  // Reprise : le dernier épisode entamé, quel que soit le jour
  const last = epByKey(store.get("last") || ""), rs = last && inProgress(last) ? last : null;
  const resumeCard = rs ? `<button class="resume" data-play="${esc(rs.key)}"><div class="cv">${cover(rs.date, rs.id)}</div><div><small>Reprendre</small><b>${esc(rs.name)}</b><span>${mins(rs.dur - posOf(rs))} restantes · ${esc((chapters(rs)[chapAt(rs, posOf(rs))] || {}).title || "")}</span></div><span class="play">${ico("play", "fill")}</span><i style="width:${(posOf(rs) / rs.dur * 100).toFixed(1)}%"></i></button>` : "";
  const nfb = fbPending().length;
  const summary = ["matin", "soir"].map(k => { const A = momentEps(k).filter(e => e.audio); return A.length ? `${MOMENTS[k].toLowerCase().replace("le ", "")} ${mins(A.reduce((a, e) => a + e.dur, 0))}` : ""; }).filter(Boolean).join(", ");
  // Avant : regroupé par jour, replié
  const days = [...new Set(older.map(e => e.date))];
  const dayBlock = dd => {
    const L = older.filter(e => e.date === dd), parts = ["matin", "soir"].map(k => { const A = L.filter(e => e.moment === k && e.audio); return A.length ? `${k} ${mins(A.reduce((a, e) => a + e.dur, 0))}` : ""; }).filter(Boolean).join(" · ");
    const nd = L.filter(isDone).length;
    return `<details class="day"><summary><span><b>${esc(dayTxt(dd).replace(/^./, c => c.toUpperCase()))}</b><small>${esc(parts || "notes seulement")}${nd ? ` · ${nd}/${L.length} écouté${nd > 1 ? "s" : ""}` : ""}</small></span>${ico("down")}</summary><div class="list">${L.map(row).join("")}</div></details>`;
  };
  const showInstall = !standalone && (ios || S.installEvt) && store.get("installok") !== "1";
  app.innerHTML = `<main class="home">
    <div class="top"><span class="kicker">${esc(dateTxt)}</span><button class="iconbtn" data-act="settings" aria-label="Réglages">${ico("sliders")}</button></div>
    <header><h1 class="title"><span>Matinale</span></h1>
      <p class="lede">${withAudio.length ? `${eps.length} émission${eps.length > 1 ? "s" : ""} : ${summary}.` : eps.length ? "Les notes sont là, l'audio est en préparation." : "Aucune note pour le moment."}</p>
      ${resumeCard}
      ${withAudio.length ? `<div class="cta"><button class="btn primary" data-act="moment" data-m="${m}">${ico("play", "fill")}${resume ? "Reprendre " + MOMENTS[m].toLowerCase() : "Écouter " + MOMENTS[m].toLowerCase()}</button>
      <button class="btn ghost" data-act="dlall" aria-label="Télécharger pour la route">${ico(withAudio.every(isDl) ? "check" : "dl")}${withAudio.every(isDl) ? "Hors ligne" : "Pour la route"}</button></div>` : ""}
      ${nfb ? `<button class="fbpill" data-act="sendfb">${ico("send")}<span>${nfb} retour${nfb > 1 ? "s" : ""} à envoyer</span><b>Envoyer</b></button>` : ""}</header>
    ${showInstall ? `<div class="install">${S.installEvt ? '<button class="btn ghost" data-act="install">Installer l\'application</button>' : "<span>Pour l'avoir sur l'écran d'accueil : bouton Partager, puis « Sur l'écran d'accueil ».</span>"}<button class="iok" data-act="installok">J'ai compris</button></div>` : ""}
    ${block("matin")}${block("soir")}${eps.length ? "" : '<section><p class="empty">Rien à afficher.</p></section>'}
    ${(S.feeds || []).length ? `<section><button class="podlink" data-act="podcasts">${ico("pod")}<span>Écouter dans une appli de podcasts<small>Apple Podcasts, Overcast, Pocket Casts, CarPlay</small></span></button></section>` : ""}
    ${days.length ? `<section><div class="section-h">Avant</div>${days.map(dayBlock).join("")}</section>` : ""}
  </main>
  <div class="mini" id="mini"></div><section class="sheet" id="sheet" aria-label="Lecteur"></section><section class="car" id="car" aria-label="Mode voiture"></section><div class="set" id="set"></div><div class="upd" id="upd" role="status"></div><div class="toast" id="toast" role="status"></div>`;
  miniUpdate(); renderUpd();
}

/* ---------- Lecture ---------- */
function setSrc(ep, from) {
  const u = audioUrl(ep);
  if (!u) return false;
  if (S.cur !== ep || !audio.src || !audio.src.endsWith(u)) {
    S.cur = ep; audio.src = u; audio.playbackRate = S.rate;
    const start = from ?? posOf(ep);
    audio.addEventListener("loadedmetadata", () => { audio.currentTime = start > ep.dur - 3 ? 0 : start; }, { once: true });
  } else if (from != null) audio.currentTime = from;
  setupMedia(ep);
  return true;
}
function playEp(ep, from) {
  stopSpeech(); if (ep && isDone(ep) && from == null) { from = 0; store.set("done:" + ep.key, "0"); }   // réécouter depuis le début
  if (!ep.audio) { openSheet(ep, "notes"); return; }
  setSrc(ep, from);
  audio.playbackRate = S.rate;
  audio.play().catch(() => toast("Appuie sur lecture pour démarrer"));
  keepAwake(); miniUpdate();
}
const toggle = () => { if (!S.cur) return; if (audio.paused) { audio.play().catch(() => {}); keepAwake(); } else audio.pause(); };
const skip = d => { if (S.cur) audio.currentTime = Math.min(Math.max(0, audio.currentTime + d), S.cur.dur || audio.duration || 1e9); };
function gotoChap(delta) {
  const ep = S.cur; if (!ep) return; const cs = chapters(ep), k = chapAt(ep, audio.currentTime);
  if (delta < 0 && audio.currentTime - cs[k].start > 4) { audio.currentTime = cs[k].start; return; }
  const n = Math.min(cs.length - 1, Math.max(0, k + delta)); audio.currentTime = cs[n].start + .01;
}
function setRate(r) { S.rate = r; store.set("rate", String(r)); audio.playbackRate = r; sheetTick(); }
function cycleRate() { const i = RATES.indexOf(S.rate); setRate(RATES[(i + 1) % RATES.length]); }

audio.addEventListener("timeupdate", () => { sheetTick(); miniTick(); savePos(); sleepCheck(); });
audio.addEventListener("play", () => { sheetTick(); miniUpdate(); mediaState(); carTick(); });
audio.addEventListener("pause", () => { sheetTick(); miniUpdate(); mediaState(); carTick(); savePos(true); releaseWake(); });
audio.addEventListener("ended", () => {
  const ep = S.cur; store.set("pos:" + ep.key, "0"); store.set("done:" + ep.key, "1");
  const q = todayEps().filter(e => e.audio && e.moment === ep.moment), i = q.indexOf(ep);   // on enchaîne dans le même moment, pas du matin au soir
  if (i >= 0 && i < q.length - 1) { playEp(q[i + 1], 0); toast("Suite : " + q[i + 1].name); }
  else { releaseWake(); miniUpdate(); if (i >= 0) toast(ep.moment === "matin" ? "Fin du matin. À ce soir." : "Fin du soir. Bonne soirée."); }
});
let lastSave = 0;
function savePos(force) { const n = Date.now(); if (S.cur && (force || n - lastSave > 2500) && audio.currentTime) { lastSave = n; store.set("pos:" + S.cur.key, audio.currentTime.toFixed(1)); } }

/* ---------- Voix du téléphone, secours si l'audio manque ---------- */
function stopSpeech() { try { speechSynthesis.cancel(); } catch {} S.speaking = false; }
function speakEp(ep) {
  if (!("speechSynthesis" in window)) return toast("Lecture vocale non disponible");
  audio.pause(); stopSpeech(); S.speaking = true;
  const parts = [ep.topic.intro, ...(ep.topic.chapters || []).map(c => c.script), ep.topic.outro].filter(Boolean).map(plain).join(" ").match(/[^.!?]+[.!?]?/g) || [];
  const v = speechSynthesis.getVoices().find(x => /^fr/i.test(x.lang));
  let i = 0; const next = () => { if (!S.speaking || i >= parts.length) { S.speaking = false; return; } const u = new SpeechSynthesisUtterance(parts[i++].trim()); u.lang = "fr-FR"; u.rate = S.rate; if (v) u.voice = v; u.onend = next; speechSynthesis.speak(u); };
  next();
}

/* ---------- Mini lecteur ---------- */
function miniUpdate() {
  const m = $("#mini"); if (!m) return;
  const ep = S.cur; m.classList.toggle("on", !!ep && !S.sheet && !S.car);
  if (!ep) { m.innerHTML = ""; return; }
  const c = chapters(ep)[chapAt(ep, audio.currentTime || posOf(ep))];
  m.innerHTML = `<div class="mini-in" data-act="open-cur" role="button" tabindex="0" aria-label="Ouvrir le lecteur"><div class="cv">${cover(ep.date, ep.id)}</div>
    <div class="txt"><b>${esc(ep.name)}</b><small>${esc(c ? c.title : "")}</small></div>
    <button class="pp" data-act="toggle" aria-label="${audio.paused ? "Lecture" : "Pause"}">${ico(audio.paused ? "play" : "pause", "fill")}</button>
    <button class="iconbtn" data-act="skipf" aria-label="Avancer de 30 secondes">${ico("fwd")}</button><div class="bar" id="minibar"></div></div>`;
  miniTick();
}
function miniTick() { const b = $("#minibar"); if (b && S.cur && S.cur.dur) b.style.width = (audio.currentTime / S.cur.dur * 100) + "%"; }

/* ---------- Lecteur plein écran ---------- */
function openSheet(ep, tab) {
  if (ep && S.cur !== ep) { if (ep.audio) setSrc(ep); else S.cur = ep; }
  S.tab = tab || S.tab || "chap"; S.sheet = true; renderSheet(); $("#sheet").classList.add("on"); miniUpdate();
}
function closeSheet() { S.sheet = false; $("#sheet").classList.remove("on"); miniUpdate(); }
function renderSheet() {
  const ep = S.cur, sh = $("#sheet"); if (!ep) return;
  const cs = chapters(ep), has = !!ep.audio, dur = ep.dur || 0;
  const list = has ? cs.map((c, i) => `<button class="chap" data-chap="${i}" id="ch${i}"><span class="n">${fmt(c.start)}</span><span class="t">${esc(c.title)}</span><span class="d">${fmt(c.end - c.start)}</span></button>`).join("") : '<p class="empty">Pas de chapitres : l\'audio est en préparation.</p>';
  const notes = (ep.topic.chapters || []).map((c, i) => {
    const ac = cs.findIndex(x => x.id === c.id);
    return `<article id="nt${i}" data-nid="${esc(c.id)}"><div class="k">${esc(c.kicker || "")}</div><h3>${esc(c.title)}</h3><p>${esc(c.summary || "")}</p>
      ${c.flag ? `<div class="flag"><span class="fl">À vérifier</span>${esc(c.flag)}</div>` : ""}
      ${(c.sources || []).length ? `<div class="src">${c.sources.map(s => `<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.label || "Source")}</a>`).join("")}</div>` : ""}
      ${ac >= 0 ? `<button class="jump" data-chap="${ac}">${ico("jump", "fill")}Écouter ce passage</button>` : ""}${fbBtns(ep, c.id)}</article>`;
  }).join("");
  sh.innerHTML = `<div class="sheet-in"><div class="sheet-bar"><button class="iconbtn" data-act="close" aria-label="Réduire">${ico("down")}</button><span class="lbl">${esc(new Date(ep.date + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" }))}</span><button class="iconbtn" data-act="settings" aria-label="Réglages">${ico("sliders")}</button></div>
  <div class="scroll" id="scroll"><div class="art ${audio.paused ? "paused" : ""}" id="art">${cover(ep.date, ep.id)}</div>
  <h2 class="np-title">${esc(ep.name)}${pilotTag(ep)}</h2><p class="np-chap" id="npchap"></p><p class="np-sum" id="npsum"></p><div class="np-src" id="npsrc"></div>
  ${has ? `<div class="scrub"><div class="track"><div class="rail"></div><div class="fill" id="fill"></div>${cs.slice(1).map(c => `<i class="tick" style="left:${(c.start / dur * 100).toFixed(2)}%"></i>`).join("")}<div class="knob" id="knob"></div><input type="range" id="seek" min="0" max="1000" value="0" aria-label="Position"></div>
  <div class="times"><span id="tcur">0:00</span><span id="trem">-${fmt(dur)}</span></div></div>
  <div class="ctl"><button data-act="prevc" aria-label="Chapitre précédent">${ico("prev")}</button><button class="skip" data-act="skipb" aria-label="Reculer de 15 secondes">${ico("back")}<span>15</span></button>
  <button class="big" data-act="toggle" id="bigpp" aria-label="Lecture">${ico("play", "fill")}</button>
  <button class="skip" data-act="skipf" aria-label="Avancer de 30 secondes">${ico("fwd")}<span>30</span></button><button data-act="nextc" aria-label="Chapitre suivant">${ico("next")}</button></div>
  <div class="chips"><button class="chip" data-act="rate" id="chrate"></button><button class="chip" data-act="sleep" id="chsleep">${ico("moon")}<span>Minuteur</span></button>
  <button class="chip" data-act="car">${ico("car")}Voiture</button><button class="chip" data-act="dl" id="chdl" aria-label="Télécharger pour écouter hors ligne"></button></div><div id="fb"></div>`
  : `<div class="noaudio">L'audio de cette émission n'est pas encore prêt. Tu peux lire les notes, ou écouter avec la voix du téléphone.</div><button class="btn ghost" data-act="speak">${ico("play", "fill")}Voix du téléphone</button>`}
  <div class="tabs" role="tablist">${[["chap", "Chapitres"], ["trans", "Transcript"], ["notes", "Notes"], ["src", "Sources"]].map(([k, l]) => `<button class="tab" role="tab" data-tab="${k}" aria-selected="${S.tab === k}">${l}</button>`).join("")}</div>
  <div id="panel" class="${S.tab === "notes" ? "notes" : S.tab === "trans" ? "trans" : S.tab === "src" ? "srcs" : ""}">${S.tab === "notes" ? notes || '<p class="empty">Pas de notes.</p>' : S.tab === "trans" ? transcript(ep, cs) : S.tab === "src" ? sources(ep) : list}</div></div></div>`;
  const sc = $("#scroll"); if (sc) sc.addEventListener("scroll", () => { if (!S.prog) S.lastScroll = Date.now(); }, { passive: true });
  const seek = $("#seek");
  if (seek) { seek.addEventListener("input", () => { audio.currentTime = seek.value / 1000 * dur; sheetTick(); }); }
  sheetTick(true);
}
const domain = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
// Émission à deux voix : lignes "A: ..." / "B: ..." ; les noms viennent de topic.hosts.
function dlines(text, topic) {
  if (!topic.voices) return [{ who: "", t: text }];
  const first = Object.keys(topic.voices)[0];
  return (text || "").split("\n").filter(x => x.trim()).map(line => { const m = line.match(/^\s*([A-Z]):\s*(.+)$/); const k = m && topic.voices[m[1]] ? m[1] : first; return { who: (topic.hosts || {})[k] || k, t: m ? m[2] : line }; });
}
function plain(text) { return (text || "").replace(/^\s*[A-Z]:\s*/gm, ""); }
function sentences(text) { return (text || "").match(/[^.!?]+[.!?]+["»)]*\s*|[^.!?]+$/g) || []; }
// Transcript : chaque chapitre est découpé en phrases ; la phrase en cours est estimée au prorata des caractères.
function transcript(ep, cs) {
  const parts = ep.audio ? cs.map((c, i) => ({ i, title: c.title, start: c.start, end: c.end, text: c.id === "intro" ? ep.topic.intro : c.id === "outro" ? ep.topic.outro : (c.note && c.note.script) || "", srcs: c.note ? c.note.sources || [] : [] }))
    : [{ i: 0, title: "Introduction", text: ep.topic.intro, srcs: [] }, ...(ep.topic.chapters || []).map((c, i) => ({ i: i + 1, title: c.title, text: c.script, srcs: c.sources || [] })), { i: 99, title: "Pour finir", text: ep.topic.outro, srcs: [] }];
  return parts.filter(p => p.text).map(p => {
    const L = dlines(p.text, ep.topic), total = L.reduce((a, l) => a + sentences(l.t).reduce((b, x) => b + x.length, 0), 0); let acc = 0;
    const body = L.map(l => `<p class="${l.who ? "tl" : ""}">${l.who ? `<b class="spk">${esc(l.who)}</b>` : ""}${sentences(l.t).map(x => { const a = acc; acc += x.length; return `<span class="sn" data-ch="${p.i}" data-f="${total ? (a / total).toFixed(4) : 0}">${esc(x)}</span>`; }).join("")}</p>`).join("");
    return `<section class="tc" id="tc${p.i}"><h3>${p.start != null ? `<button class="tcj" data-chap="${p.i}"><span>${fmt(p.start)}</span>${esc(p.title)}</button>` : esc(p.title)}</h3>${body}
      ${p.srcs.length ? `<div class="src">${p.srcs.map(s => `<a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.label || domain(s.url))}</a>`).join("")}</div>` : ""}</section>`;
  }).join("") || '<p class="empty">Pas de transcript.</p>';
}
function sources(ep) {
  const rows = (ep.topic.chapters || []).filter(c => (c.sources || []).length).map(c => `<div class="sg"><h3>${esc(c.title)}</h3>${c.flag ? `<p class="sgflag">${esc(c.flag)}</p>` : ""}<ul>${c.sources.map(s => `<li><a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.label || domain(s.url))}</a><small>${esc(domain(s.url))}</small></li>`).join("")}</ul></div>`).join("");
  return rows || '<p class="empty">Pas de sources.</p>';
}
function sheetTick(force) {
  const ep = S.cur; if (!ep || !$("#sheet")) return;
  const rate = $("#chrate"); if (rate) rate.textContent = (S.rate + "×").replace(".", ",");
  const dl = $("#chdl"); if (dl) { dl.innerHTML = ico(isDl(ep) ? "check" : "dl"); dl.classList.toggle("on", isDl(ep)); }
  const sl = $("#chsleep"); if (sl) { sl.classList.toggle("on", !!S.sleepAt || S.sleepEnd); sl.querySelector("span").textContent = S.sleepEnd ? "Fin du chapitre" : S.sleepAt ? Math.max(1, Math.ceil((S.sleepAt - Date.now()) / 60000)) + " min" : "Minuteur"; }
  const pp = $("#bigpp"); if (pp) { pp.innerHTML = ico(audio.paused ? "play" : "pause", "fill"); pp.setAttribute("aria-label", audio.paused ? "Lecture" : "Pause"); }
  const art = $("#art"); if (art) art.classList.toggle("paused", audio.paused);
  if (!ep.audio) return;
  const t = audio.currentTime || 0, dur = ep.dur, k = chapAt(ep, t), cs = chapters(ep);
  const f = $("#fill"), kn = $("#knob"), seek = $("#seek");
  if (f) f.style.width = (t / dur * 100) + "%"; if (kn) kn.style.left = (t / dur * 100) + "%";
  if (seek && document.activeElement !== seek) seek.value = t / dur * 1000;
  const tc = $("#tcur"), tr = $("#trem"); if (tc) tc.textContent = fmt(t); if (tr) tr.textContent = "-" + fmt((dur - t) / S.rate);
  const nc = $("#npchap"); if (nc) nc.textContent = cs[k] ? cs[k].title : "";
  const nsum = $("#npsum"); if (nsum && (force || S._sumChap !== k)) { S._sumChap = k; nsum.textContent = cs[k] && cs[k].note ? cs[k].note.summary || "" : tagline(ep); }
  const fbx = $("#fb"); if (fbx && (force || S._fbChap !== k)) { S._fbChap = k; const cid = cs[k] && cs[k].note ? cs[k].id : ""; fbx.innerHTML = cid ? fbBtns(ep, cid) : ""; }
  S._carChapId = cs[k] && cs[k].note ? cs[k].id : "";
  const ns = $("#npsrc"); if (ns && (force || S._srcChap !== k)) { S._srcChap = k; const L = cs[k] && cs[k].note ? (cs[k].note.sources || []).slice(0, 3) : []; ns.innerHTML = L.map(x => `<a href="${esc(safeUrl(x.url))}" target="_blank" rel="noopener">${esc(x.label || domain(x.url))}</a>`).join(""); }
  if (S.tab === "trans") {
    const c = cs[k]; if (c) {
      const f = Math.min(1, Math.max(0, (t - c.start) / Math.max(1, c.end - c.start)));
      const spans = [...document.querySelectorAll(`.sn[data-ch="${k}"]`)]; let cur = null;
      spans.forEach(sp => { if (+sp.dataset.f <= f) cur = sp; });
      if (S._cur !== cur) { document.querySelectorAll(".sn.now").forEach(e => e.classList.remove("now")); if (cur) { cur.classList.add("now"); if (Date.now() - (S.lastScroll || 0) > 5000) { S.prog = true; cur.scrollIntoView({ block: "center", behavior: "smooth" }); setTimeout(() => S.prog = false, 700); } } S._cur = cur; }
    }
  }
  if (force || S._lastChap !== k) {
    S._lastChap = k;
    document.querySelectorAll(".chap").forEach((e, i) => e.classList.toggle("now", i === k));
    document.querySelectorAll(".notes article").forEach(e => e.classList.toggle("now", cs[k] && e.dataset.nid === cs[k].id));
    mediaMeta(ep); carTick();
  }
  mediaPos();
}

/* ---------- Mode voiture ---------- */
function openCar() {
  if (!S.cur || !S.cur.audio) return;
  S.car = true; const c = $("#car");
  c.innerHTML = `<div class="head"><span>Mode voiture</span><button class="iconbtn" data-act="carclose" aria-label="Quitter">${ico("x")}</button></div>
    <div class="now"><small id="carep"></small><h2 id="carchap"></h2></div><div class="bar"><i id="carbar"></i></div>
    <div class="grid"><button data-act="prevc" aria-label="Chapitre précédent">${ico("prev")}</button><button class="mid" data-act="toggle" id="carpp" aria-label="Lecture">${ico("play", "fill")}</button><button data-act="nextc" aria-label="Chapitre suivant">${ico("next")}</button></div>
    <div class="sub"><button data-act="skipb">${ico("back")}15 s</button><button id="carfb" data-fb="1" data-fbcar="1" aria-label="Plus de ça" aria-pressed="false">${ico("up")}</button><button data-act="skipf">${ico("fwd")}30 s</button></div>`;
  c.classList.add("on"); miniUpdate(); carTick(); keepAwake();
}
function carTick() {
  if (!S.car || !S.cur) return; const ep = S.cur, cs = chapters(ep), k = chapAt(ep, audio.currentTime || 0);
  const a = $("#carep"), b = $("#carchap"), p = $("#carpp"), bar = $("#carbar");
  if (a) a.textContent = ep.name + " · " + (k + 1) + "/" + cs.length; if (b) b.textContent = cs[k] ? cs[k].title : "";
  if (p) p.innerHTML = ico(audio.paused ? "play" : "pause", "fill"); if (bar) bar.style.width = (audio.currentTime / ep.dur * 100) + "%";
}
function closeCar() { S.car = false; $("#car").classList.remove("on"); miniUpdate(); renderUpd(); }

/* ---------- Minuteur, écran, hors ligne ---------- */
function sleepCheck() {
  if (S.sleepAt && Date.now() >= S.sleepAt) { fadeStop(); }
  if (S.sleepEnd && S.cur) { const cs = chapters(S.cur), k = chapAt(S.cur, audio.currentTime); if (cs[k] && audio.currentTime >= cs[k].end - .4) fadeStop(); }
}
function fadeStop() { S.sleepAt = 0; S.sleepEnd = false; let v = 1; const id = setInterval(() => { v -= .1; audio.volume = Math.max(0, v); if (v <= 0) { clearInterval(id); audio.pause(); audio.volume = 1; } }, 120); }
async function keepAwake() { try { if (navigator.wakeLock && !S.wake) { S.wake = await navigator.wakeLock.request("screen"); S.wake.addEventListener("release", () => S.wake = null); } } catch {} }
function releaseWake() { if (S.car) return; try { S.wake && S.wake.release(); } catch {} S.wake = null; }
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && !audio.paused) keepAwake(); });

async function download(ep, silent) {
  if (!ep.audio) return;
  const u = audioUrl(ep); if (isDl(ep)) return;
  try {
    const c = await caches.open("audio-v1"), r = await fetch(u); if (!r.ok) throw 0;
    const total = +r.headers.get("content-length") || ep.audio.bytes || 0, rd = r.body.getReader(), parts = []; let got = 0;
    for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); got += value.length; if (!silent && total) { const ch = $("#chdl"); if (ch) ch.textContent = Math.round(got / total * 100) + " %"; } }
    await c.put(new Request(new URL(u, location.href).href), new Response(new Blob(parts), { status: 200, headers: { "Content-Type": "audio/mpeg", "Content-Length": String(got) } }));
    S.dl.add(new URL(u, location.href).pathname); if (!silent) toast("Disponible hors ligne");
  } catch { toast("Téléchargement impossible, réessaie avec du réseau"); }
}

// Téléchargement automatique de la matinée à l'ouverture, hors données mobiles : prête même sans réseau en voiture.
async function autoDownload() {
  try {
    if (store.get("autodl", "1") !== "1" || !navigator.onLine) return;
    const c = navigator.connection; if (c && (c.type === "cellular" || c.saveData)) return;
    const q = todayEps().filter(e => e.audio && !isDl(e)); if (!q.length) return;
    for (const e of q) await download(e, true);
    if (!S.sheet && !S.car) home();   // le bouton « Pour la route » passe à « Hors ligne » : pas besoin de message
  } catch {}
}

/* ---------- Média système (écran verrouillé, voiture) ---------- */
function mediaMeta(ep) {
  if (!("mediaSession" in navigator)) return;
  const c = chapters(ep)[chapAt(ep, audio.currentTime || 0)];
  try { navigator.mediaSession.metadata = new MediaMetadata({ title: c ? c.title : ep.name, artist: ep.name, album: "Matinale · " + MOMENTS[ep.moment].toLowerCase(),
    artwork: [{ src: `covers/${ep.id}.png`, sizes: "1600x1600", type: "image/png" }, { src: "icons/icon-512.png", sizes: "512x512", type: "image/png" }] }); } catch {}   // pochette de l'émission sur l'écran verrouillé et dans la voiture
}
function mediaPos() { try { if (S.cur && S.cur.dur && isFinite(audio.duration)) navigator.mediaSession.setPositionState({ duration: audio.duration, playbackRate: audio.playbackRate, position: Math.min(audio.currentTime, audio.duration) }); } catch {} }
function mediaState() { try { navigator.mediaSession.playbackState = audio.paused ? "paused" : "playing"; } catch {} }
function setupMedia(ep) {
  if (!("mediaSession" in navigator)) return; mediaMeta(ep);
  const h = (a, f) => { try { navigator.mediaSession.setActionHandler(a, f); } catch {} };
  h("play", () => { audio.play(); }); h("pause", () => audio.pause());
  h("seekbackward", d => skip(-(d && d.seekOffset || 15))); h("seekforward", d => skip(d && d.seekOffset || 30));
  h("previoustrack", () => gotoChap(-1)); h("nexttrack", () => gotoChap(1));
  h("seekto", d => { audio.currentTime = d.seekTime; });
}

/* ---------- Réglages ---------- */
function openSettings() {
  const th = store.get("theme", "auto");
  $("#set").innerHTML = `<div class="veil" data-act="setclose"></div><div class="pane" role="dialog" aria-label="Réglages"><h2>Réglages</h2>
    <div class="lab">Vitesse de lecture</div><div class="opts">${RATES.map(r => `<button class="opt" data-rate="${r}" aria-pressed="${r === S.rate}">${String(r).replace(".", ",")}×</button>`).join("")}</div>
    <div class="lab">Minuteur de sommeil</div><div class="opts"><button class="opt" data-sleep="0" aria-pressed="${!S.sleepAt && !S.sleepEnd}">Non</button>${[15, 30, 45, 60].map(m => `<button class="opt" data-sleep="${m}">${m} min</button>`).join("")}<button class="opt" data-sleep="end" aria-pressed="${S.sleepEnd}">Fin du chapitre</button></div>
    <div class="lab">Téléchargement automatique (hors données mobiles)</div><div class="opts"><button class="opt" data-autodl="1" aria-pressed="${store.get("autodl", "1") === "1"}">Oui</button><button class="opt" data-autodl="0" aria-pressed="${store.get("autodl", "1") === "0"}">Non</button></div>
    ${(S.feeds || []).length ? `<div class="lab" id="podlab">Écouter dans une appli de podcasts (Apple Podcasts, Overcast, Pocket Casts, CarPlay)</div><p class="small" style="margin-bottom:var(--s3)">Chaque flux se met à jour tout seul. « Matin » et « Soir » regroupent les émissions de chaque moment ; Apple Podcasts alimente aussi CarPlay.</p><div class="feeds" id="feeds">${S.feeds.map(f => { const bare = esc(f.url.replace(/^https?:\/\//, "")), u = esc(f.url);
      return `<div class="feed"><span>${esc(f.title)}</span><a class="opt" href="podcast://${bare}">Apple Podcasts</a><a class="opt" href="overcast://x-callback-url/add?url=${encodeURIComponent(f.url)}">Overcast</a><a class="opt" href="pktc://subscribe/${bare}">Pocket Casts</a><button class="opt" data-copy="${u}">Copier le lien</button></div>`; }).join("")}</div>` : ""}
    <div class="lab">Retours de lecture</div><p class="small" id="fbcount" style="margin-bottom:var(--s2)"></p><div class="opts"><button class="opt" data-act="sendfb">Envoyer mes retours</button></div>
    <div class="lab">Thème</div><div class="opts">${[["auto", "Auto"], ["light", "Clair"], ["dark", "Sombre"]].map(([v, l]) => `<button class="opt" data-theme="${v}" aria-pressed="${th === v}">${l}</button>`).join("")}</div></div>`;
  $("#set").classList.add("on"); refreshFb();
}
function applyTheme() { const t = store.get("theme", "auto"); if (t === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", t); }
function toast(msg) { const t = $("#toast"); if (!t) return; t.textContent = msg; t.classList.add("on"); clearTimeout(toast.id); toast.id = setTimeout(() => t.classList.remove("on"), 2600); }

/* ---------- Événements ---------- */
document.addEventListener("click", async e => {
  const sn = e.target.closest(".sn");
  if (sn && S.cur && S.cur.audio) { const c = chapters(S.cur)[+sn.dataset.ch]; if (c) { const tt = c.start + parseFloat(sn.dataset.f) * (c.end - c.start); if (audio.paused) playEp(S.cur, tt); else audio.currentTime = tt; } return; }
  const fbb = e.target.closest("[data-fb]");
  if (fbb && S.cur) { const id = fbb.dataset.fbcar ? S._carChapId : fbb.dataset.fbch; if (id) { fbSet(S.cur, id, +fbb.dataset.fb); refreshFb(); } return; }
  const fbo = e.target.closest("[data-ton]");
  if (fbo && S.cur) { fbSet(S.cur, fbo.dataset.fbch, null, fbo.dataset.ton); refreshFb(); return; }
  const t = e.target.closest("[data-act],[data-open],[data-play],[data-chap],[data-tab],[data-rate],[data-sleep],[data-theme],[data-autodl],[data-copy]"); if (!t) return;
  const d = t.dataset;
  if (d.play) { e.stopPropagation(); return playEp(epByKey(d.play)); }
  if (d.open) { const ep = epByKey(d.open); if (ep.audio) { if (S.cur !== ep) setSrc(ep); openSheet(ep, "chap"); } else openSheet(ep, "notes"); return; }
  if (d.chap != null) { const i = +d.chap, c = chapters(S.cur)[i]; if (!c) return; if (audio.paused) playEp(S.cur, c.start + .01); else audio.currentTime = c.start + .01; return; }
  if (d.tab) { S.tab = d.tab; renderSheet(); const sc = $("#scroll"), tb = $(".tabs"); sc.scrollTo({ top: Math.max(sc.scrollTop, tb.offsetTop - 8) }); return; }
  if (d.rate) { setRate(parseFloat(d.rate)); openSettings(); return; }
  if (d.sleep != null) { clearTimeout(S.sleepT); S.sleepAt = 0; S.sleepEnd = false; if (d.sleep === "end") S.sleepEnd = true; else if (+d.sleep) S.sleepAt = Date.now() + d.sleep * 60000; openSettings(); sheetTick(); toast(d.sleep === "0" ? "Minuteur désactivé" : "Minuteur réglé"); return; }
  if (d.copy) { try { await navigator.clipboard.writeText(d.copy); toast("Lien copié : à coller dans ton appli de podcasts"); } catch { toast(d.copy); } return; }
  if (d.autodl) { store.set("autodl", d.autodl); openSettings(); if (d.autodl === "1") autoDownload(); return; }
  if (d.theme) { store.set("theme", d.theme); applyTheme(); openSettings(); return; }
  switch (d.act) {
    case "moment": { const q = momentEps(d.m).filter(x => x.audio); const first = q.find(x => posOf(x) < x.dur - 5) || q[0]; if (first) playEp(first); break; }
    case "toggle": e.stopPropagation(); toggle(); break;
    case "open-cur": if (!e.target.closest("button")) openSheet(S.cur); break;
    case "close": closeSheet(); break;
    case "skipf": e.stopPropagation(); skip(30); break; case "skipb": skip(-15); break;
    case "prevc": gotoChap(-1); break; case "nextc": gotoChap(1); break;
    case "rate": cycleRate(); break;
    case "sleep": openSettings(); break;
    case "car": openCar(); break; case "carclose": closeCar(); break;
    case "settings": openSettings(); break;
    case "podcasts": openSettings(); setTimeout(() => { const f = $("#podlab"); if (f) f.scrollIntoView({ block: "start", behavior: "smooth" }); }, 50); break; case "setclose": $("#set").classList.remove("on"); break;
    case "dl": await download(S.cur); sheetTick(); break;
    case "dlm": toast("Téléchargement…"); for (const x of momentEps(d.m)) await download(x, true); home(); toast("Disponible hors ligne"); break;
    case "installok": store.set("installok", "1"); home(); break;
    case "dlall": toast("Téléchargement…"); for (const x of todayEps()) await download(x, true); home(); toast("Disponible hors ligne"); break;
    case "speak": speakEp(S.cur); break;
    case "sendfb": sendFb(); break;
    case "doupdate": if (S.upd) S.upd.fn(); break;
    case "updclose": S.updDismissed = S.upd && S.upd.msg; S.upd = null; renderUpd(); break;
    case "install": if (S.installEvt) { S.installEvt.prompt(); S.installEvt = null; } break;
  }
});
document.addEventListener("keydown", e => {
  if (e.target.matches("input,textarea")) return;
  if (e.code === "Space" && S.cur) { e.preventDefault(); toggle(); }
  else if (e.key === "ArrowLeft") skip(-15); else if (e.key === "ArrowRight") skip(30);
  else if (e.key === "Escape") { if (S.car) closeCar(); else if ($("#set") && $("#set").classList.contains("on")) $("#set").classList.remove("on"); else if (S.sheet) closeSheet(); }
});
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); S.installEvt = e; if (!S.sheet) home(); });
window.addEventListener("pagehide", () => savePos(true));

/* ---------- Mises à jour : nouvelle version de l'appli ou nouveaux épisodes ---------- */
const signature = () => JSON.stringify([S.dates[0], S.audioIdx]);
function showUpdate(msg, fn) { if (S.updDismissed === msg) return; S.upd = { msg, fn }; renderUpd(); }
function renderUpd() {
  const u = $("#upd"); if (!u) return;
  if (!S.upd || S.car) { u.classList.remove("on"); return; }
  u.innerHTML = `<span>${esc(S.upd.msg)}</span><button class="go" data-act="doupdate">Recharger</button><button class="x" data-act="updclose" aria-label="Plus tard">${ico("x")}</button>`;
  u.classList.add("on");
}
async function contentCheck() {
  try {
    const d = (await j("notes/index.json")).dates || []; let a = {}; try { a = await j("audio/index.json"); } catch {}
    if (JSON.stringify([d[0], a]) !== S.sig) showUpdate("Nouveaux épisodes disponibles", () => location.reload());
  } catch {}
}
function watchUpdates() {
  if (!("serviceWorker" in navigator)) return;
  const had = !!navigator.serviceWorker.controller; let reloading = false;
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (had && !reloading) { reloading = true; location.reload(); } });
  const apply = reg => () => { if (reg.waiting) reg.waiting.postMessage({ type: "SKIP_WAITING" }); else location.reload(); };
  navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).then(reg => {
    const msg = "Nouvelle version de Matinale disponible";
    if (reg.waiting && navigator.serviceWorker.controller) showUpdate(msg, apply(reg));
    reg.addEventListener("updatefound", () => { const w = reg.installing; if (w) w.addEventListener("statechange", () => { if (w.state === "installed" && navigator.serviceWorker.controller) showUpdate(msg, apply(reg)); }); });
    const check = () => { try { reg.update(); } catch {} contentCheck(); };
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") check(); });
    setInterval(check, 30 * 60 * 1000);
  }).catch(() => {});
}

/* ---------- Démarrage ---------- */
(async function init() {
  applyTheme();
  await load(); S.sig = signature(); home();
  watchUpdates();
  autoDownload();
  // reprise : la carte « Reprendre » de l'accueil propose le dernier épisode entamé
  audio.addEventListener("play", () => store.set("last", S.cur.key));
})();
})();
