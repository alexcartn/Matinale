"use strict";
const $ = s => document.querySelector(s);
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch {} }
};
let dates = [], idx = 0, note = null, topic = null, chunks = [], pos = 0, playing = false;

async function j(url) { const r = await fetch(url, { cache: "no-cache" }); if (!r.ok) throw new Error(url); return r.json(); }
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const safeUrl = u => /^https?:\/\//.test(u) ? u : "#";

async function init() {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
  try { dates = (await j("notes/index.json")).dates; } catch { $("#content").innerHTML = "<p class='muted'>Aucune note disponible.</p>"; return; }
  $("#prev").onclick = () => load(idx + 1);
  $("#next").onclick = () => load(idx - 1);
  $("#play").onclick = toggle;
  $("#stop").onclick = () => { stop(); pos = 0; save(); status(); };
  $("#rate").onchange = () => { if (playing) { speechSynthesis.cancel(); speak(); } };
  load(0);
}

async function load(i) {
  if (i < 0 || i >= dates.length) return;
  stop(); idx = i;
  note = await j(`notes/${dates[i]}.json`);
  $("#date").textContent = new Date(note.date + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
  $("#prev").disabled = i >= dates.length - 1; $("#next").disabled = i <= 0;
  const keep = note.topics.find(t => t.id === store.get("topic"));
  select(keep || note.topics[0]);
}

function select(t) {
  stop(); topic = t; store.set("topic", t.id);
  $("#topics").innerHTML = note.topics.map(x => `<button data-id="${esc(x.id)}" class="${x.id === t.id ? "on" : ""}">${esc(x.title)}</button>`).join("");
  document.querySelectorAll("#topics button").forEach(b => b.onclick = () => select(note.topics.find(x => x.id === b.dataset.id)));
  $("#content").innerHTML = (t.summary ? `<p>${esc(t.summary)}</p>` : "") + t.sections.map(s =>
    `<h2>${esc(s.heading)}</h2>` + s.items.map(it =>
      `<div class="card"><div class="tag">${esc(it.kind === "patent" ? "Brevet" : "Actualité")}${it.source ? " · " + esc(it.source) : ""}${it.date ? " · " + esc(it.date) : ""}</div>
       <h3>${esc(it.title)}</h3><p>${esc(it.summary)}</p>${it.url ? `<a href="${esc(safeUrl(it.url))}" target="_blank" rel="noopener">Source</a>` : ""}</div>`).join("")).join("");
  chunks = split(t.script || "");
  pos = parseInt(store.get(`pos:${note.date}:${t.id}`) || "0", 10) || 0;
  if (pos >= chunks.length) pos = 0;
  $("#player").hidden = !chunks.length; status();
}

// Découpe en phrases courtes : Chrome coupe les longs énoncés.
function split(text) {
  return (text.match(/[^.!?\n]+[.!?]?/g) || []).map(s => s.trim()).filter(Boolean)
    .flatMap(s => s.length < 220 ? [s] : s.match(/.{1,200}(\s|$)/g).map(x => x.trim()));
}
function voice() {
  const v = speechSynthesis.getVoices().filter(x => x.lang.toLowerCase().startsWith("fr"));
  return v.find(x => /premium|enhanced|natural/i.test(x.name)) || v[0] || null;
}
function speak() {
  if (pos >= chunks.length) { stop(); pos = 0; save(); status(); return; }
  const u = new SpeechSynthesisUtterance(chunks[pos]);
  u.lang = "fr-FR"; u.rate = parseFloat($("#rate").value); const v = voice(); if (v) u.voice = v;
  u.onend = () => { if (!playing) return; pos++; save(); status(); speak(); };
  u.onerror = e => { if (e.error !== "canceled" && e.error !== "interrupted") stop(); };
  speechSynthesis.speak(u);
}
function toggle() {
  if (!("speechSynthesis" in window)) return alert("Lecture vocale non supportée sur ce navigateur.");
  if (playing) { stop(); return; }
  playing = true; $("#play").textContent = "❚❚ Pause"; keepAwake(); media(); speak();
}
function stop() { playing = false; release(); try { speechSynthesis.cancel(); } catch {} const p = $("#play"); if (p) p.textContent = pos > 0 ? "▶ Reprendre" : "▶ Écouter"; }
function save() { if (note && topic) store.set(`pos:${note.date}:${topic.id}`, String(pos)); }
function status() {
  const words = chunks.slice(pos).join(" ").split(/\s+/).length;
  $("#progress").textContent = chunks.length ? `≈ ${Math.max(1, Math.round(words / 150))} min restantes` : "";
  if (!playing) $("#play").textContent = pos > 0 ? "▶ Reprendre" : "▶ Écouter";
}
// Écran allumé et fiche média : la lecture vocale s'arrête quand le téléphone se verrouille.
let lock = null;
async function keepAwake() { try { if (navigator.wakeLock) lock = await navigator.wakeLock.request("screen"); } catch {} }
function release() { try { if (lock) lock.release(); } catch {} lock = null; }
document.addEventListener("visibilitychange", () => { if (playing && document.visibilityState === "visible") keepAwake(); });
function media() {
  try {
    if (!("mediaSession" in navigator)) return;
    navigator.mediaSession.metadata = new MediaMetadata({ title: "Veille du matin", artist: topic ? topic.title : "", album: note ? note.date : "" });
    navigator.mediaSession.setActionHandler("pause", () => stop());
    navigator.mediaSession.setActionHandler("play", () => toggle());
  } catch {}
}
init();
