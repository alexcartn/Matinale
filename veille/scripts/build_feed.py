#!/usr/bin/env python3
"""Fabrique les flux podcast (RSS) à partir des épisodes audio : un flux par émission et un flux global.

À ajouter dans Apple Podcasts, Overcast, Pocket Casts... : les chapitres sont dans les mp3 (ID3) et dans un fichier
Podcasting 2.0 ; les notes d'épisode listent les chapitres et leurs sources.
Usage : python3 build_feed.py --app veille/app --base https://alexcartn.github.io/Matinale/ --config veille/config/topics.json
"""
import argparse, datetime as dt, html, json, re
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emissions  # noms et moments des émissions, d'après topics.json


def liste(noms):
    """« A », « A et B », « A, B et C »."""
    return " et ".join(filter(None, [", ".join(noms[:-1]), noms[-1]])) if noms else ""

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
x = html.escape


def fr(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def mmss(t):
    t = int(t); return f"{t // 60}:{t % 60:02d}"


def vtt_time(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def lines_of(text, topic):
    """Répliques (nom de l'animateur, texte) ; une émission à une voix donne une seule réplique sans nom."""
    voices, hosts = topic.get("voices"), topic.get("hosts") or {}
    if not voices:
        return [("", (text or "").strip())] if (text or "").strip() else []
    first, out = next(iter(voices)), []
    for line in (text or "").split("\n"):
        m = re.match(r"^\s*([A-Z]):\s*(.+)$", line)
        k, body = (m.group(1), m.group(2)) if m and m.group(1) in voices else (first, line)
        if body.strip():
            out.append((hosts.get(k, k), body.strip()))
    return out


def sentences(text):
    return [s.strip() for s in re.findall(r"[^.!?]+[.!?]+[\"»)]*\s*|[^.!?]+$", text) if s.strip()]


def write_vtt(path, meta, topic):
    """Transcript WebVTT (podcast:transcript) : chaque phrase est datée au prorata des caractères dans son chapitre,
    comme le transcript synchronisé de l'appli. Les animateurs sont nommés (balise <v>)."""
    chaps = {c["id"]: c for c in topic.get("chapters", [])}
    cues = ["WEBVTT", ""]
    for c in meta["chapters"]:
        text = topic.get("intro") if c["id"] == "intro" else topic.get("outro") if c["id"] == "outro" else (chaps.get(c["id"]) or {}).get("script")
        sents = [(who, s) for who, t in lines_of(text, topic) for s in sentences(t)]
        total = sum(len(s) for _, s in sents)
        if not total:
            continue
        start, span, acc = c["start"], max(c.get("end", c["start"]) - c["start"], 0.1), 0
        for who, s in sents:
            a, acc = acc, acc + len(s)
            t0, t1 = start + span * a / total, start + span * acc / total
            body = (f"<v {who}>" if who else "") + s.replace("-->", "->")
            cues += [f"{vtt_time(t0)} --> {vtt_time(max(t1, t0 + 0.2))}", body, ""]
    path.write_text("\n".join(cues), encoding="utf-8")


def episode(app, base, date, sid, em, note, prefix="", rang=0):
    meta = json.loads((app / "audio" / date / f"{sid}.json").read_text())
    d = dt.date.fromisoformat(date)
    pub = dt.datetime(d.year, d.month, d.day, 5, 30 + rang, tzinfo=ZoneInfo("Europe/Paris"))   # une minute d'écart : ordre stable dans le flux global
    topic = next((t for t in note["topics"] if t["id"] == sid), {})
    chaps = {c["id"]: c for c in topic.get("chapters", [])}
    li, plain = [], []
    for c in meta["chapters"]:
        n = chaps.get(c["id"])
        src = " · ".join(f'<a href="{x(s["url"])}">{x(s.get("label") or "Source")}</a>' for s in (n or {}).get("sources", []))
        flag = (n or {}).get("flag")
        li.append(f"<li>{mmss(c['start'])} {x(c['title'])}" + (f" : {x(n['summary'])}" if n else "") + (f"<br/>{src}" if src else "")
                  + (f"<br/><em>À vérifier : {x(flag)}</em>" if flag else "") + "</li>")
        plain.append(f"{mmss(c['start'])} {c['title']}")
    desc = f"<p>{x(topic.get('tagline', ''))}</p><ul>{''.join(li)}</ul><p>Transcript, notes et sources : <a href=\"{x(base)}\">{x(base)}</a></p>"
    title = f"{prefix}{fr(d).capitalize()}"
    url = base + f"audio/{date}/{sid}.mp3"
    vtt = app / "audio" / date / f"{sid}.vtt"
    try:
        if not vtt.exists():
            write_vtt(vtt, meta, topic)
        transcript = f'\n      <podcast:transcript url="{x(base)}audio/{date}/{sid}.vtt" type="text/vtt" language="fr"/>'
    except Exception as e:
        print(f"transcript {date} {sid} : {e}"); transcript = ""
    persons = "".join(f'\n      <podcast:person role="host">{x(h)}</podcast:person>' for h in (topic.get("hosts") or {}).values())
    return pub, f"""    <item>
      <title>{x(title)}</title>
      <description><![CDATA[{desc}]]></description>
      <content:encoded><![CDATA[{desc}]]></content:encoded>
      <itunes:summary>{x(topic.get('tagline', '') + ' ' + ' · '.join(plain))}</itunes:summary>
      <link>{x(base)}</link>
      <guid isPermaLink="false">matinale-{date}-{sid}</guid>
      <pubDate>{format_datetime(pub)}</pubDate>
      <enclosure url="{x(url)}" length="{meta['bytes']}" type="audio/mpeg"/>
      <itunes:duration>{int(meta['duration'])}</itunes:duration>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:explicit>false</itunes:explicit>
      <podcast:chapters url="{x(base)}audio/{date}/{sid}.chapters.json" type="application/json+chapters"/>{transcript}{persons}
    </item>"""


def feed(base, fid, title, desc, category, image, items):
    items.sort(key=lambda t: t[0], reverse=True)
    now = format_datetime(dt.datetime.now(dt.timezone.utc))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:podcast="https://podcastindex.org/namespace/1.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{x(title)}</title>
    <link>{x(base)}</link>
    <atom:link href="{x(base)}feeds/{fid}.xml" rel="self" type="application/rss+xml"/>
    <language>fr</language>
    <description>{x(desc)}</description>
    <lastBuildDate>{now}</lastBuildDate>
    <generator>Matinale</generator>
    <itunes:author>Matinale</itunes:author>
    <itunes:summary>{x(desc)}</itunes:summary>
    <itunes:type>episodic</itunes:type>
    <itunes:explicit>false</itunes:explicit>
    <itunes:category text="{x(category)}"/>
    <itunes:image href="{x(base)}covers/{image}.png"/>
    <image><url>{x(base)}covers/{image}.png</url><title>{x(title)}</title><link>{x(base)}</link></image>
{chr(10).join(i[1] for i in items)}
  </channel>
</rss>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True); ap.add_argument("--base", required=True); ap.add_argument("--config", required=True)
    a = ap.parse_args()
    app, base = Path(a.app), a.base.rstrip("/") + "/"
    cfg = json.loads(Path(a.config).read_text()); ems = cfg.get("emissions", {})
    try:
        idx = json.loads((app / "audio" / "index.json").read_text())
    except Exception:
        print("pas d'audio : aucun flux"); return
    out = app / "feeds"; out.mkdir(exist_ok=True)
    matin = emissions.matin(cfg)   # émissions du matin d'après le calendrier éditorial (les autres sont du soir)
    moment = lambda sid: "matin" if sid in matin else "soir"
    per, allitems, moments = {}, [], {"matin": [], "soir": []}
    for date, ids in idx.items():
        note = json.loads((app / "notes" / f"{date}.json").read_text())
        for sid in ids:
            em = ems.get(sid, {"title": sid.capitalize(), "description": f"Veille : {sid}", "category": "News"})
            rang = matin.index(sid) if sid in matin else 10 + (list(ems).index(sid) if sid in ems else len(ems))   # le matin d'abord
            nom = em["title"].replace("Matinale · ", "")
            per.setdefault(sid, []).append(episode(app, base, date, sid, em, note, rang=rang))
            allitems.append(episode(app, base, date, sid, em, note, prefix=f"{nom} : ", rang=rang))
            moments[moment(sid)].append(episode(app, base, date, sid, em, note, prefix=f"{nom} : ", rang=rang))
    listing = []
    for sid, items in per.items():
        em = ems.get(sid, {"title": sid.capitalize(), "description": f"Veille : {sid}", "category": "News"})
        (out / f"{sid}.xml").write_text(feed(base, sid, em["title"], em["description"], em["category"], sid, items))
        listing.append({"id": sid, "title": em["title"], "url": f"{base}feeds/{sid}.xml", "episodes": len(items)})
    (out / "matinale.xml").write_text(feed(base, "matinale", "Matinale", "La veille du matin : travail, musique, tech, fitness et littérature, à écouter et à lire.", "Technology", "matinale", allitems))
    desc = {"matin": f"L'actu du matin : {liste([emissions.nom(cfg, s) for s in ems if moment(s) == 'matin'])}.",
            "soir": f"Les magazines du soir : {liste([emissions.nom(cfg, s) for s in ems if moment(s) == 'soir'])}."}
    for i, (m, items) in enumerate(moments.items()):
        if items:
            (out / f"{m}.xml").write_text(feed(base, m, f"Matinale · {m.capitalize()}", desc[m], "Technology" if m == "matin" else "Arts", "matinale", items))
            listing.insert(i, {"id": m, "title": f"Matinale · {m.capitalize()} (toutes les émissions du {m})", "url": f"{base}feeds/{m}.xml", "episodes": len(items)})
    listing.insert(0, {"id": "matinale", "title": "Matinale (toutes les émissions)", "url": f"{base}feeds/matinale.xml", "episodes": len(allitems)})
    (out / "index.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1))
    print(f"{len(listing)} flux, {len(allitems)} épisodes")


if __name__ == "__main__":
    main()
