#!/usr/bin/env python3
"""Fabrique les flux podcast (RSS) à partir des épisodes audio : un flux par émission et un flux global.

À ajouter dans Apple Podcasts, Overcast, Pocket Casts... : les chapitres sont dans les mp3 (ID3) et dans un fichier
Podcasting 2.0 ; les notes d'épisode listent les chapitres et leurs sources.
Usage : python3 build_feed.py --app veille/app --base https://alexcartn.github.io/Matinale/ --config veille/config/topics.json
"""
import argparse, datetime as dt, html, json
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
x = html.escape


def fr(d):
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


def mmss(t):
    t = int(t); return f"{t // 60}:{t % 60:02d}"


def episode(app, base, date, sid, em, note, prefix=""):
    meta = json.loads((app / "audio" / date / f"{sid}.json").read_text())
    d = dt.date.fromisoformat(date)
    pub = dt.datetime(d.year, d.month, d.day, 5, 30, tzinfo=ZoneInfo("Europe/Paris"))
    topic = next((t for t in note["topics"] if t["id"] == sid), {})
    chaps = {c["id"]: c for c in topic.get("chapters", [])}
    li, plain = [], []
    for c in meta["chapters"]:
        n = chaps.get(c["id"])
        src = " · ".join(f'<a href="{x(s["url"])}">{x(s.get("label") or "Source")}</a>' for s in (n or {}).get("sources", []))
        li.append(f"<li>{mmss(c['start'])} {x(c['title'])}" + (f" : {x(n['summary'])}" if n else "") + (f"<br/>{src}" if src else "") + "</li>")
        plain.append(f"{mmss(c['start'])} {c['title']}")
    desc = f"<p>{x(topic.get('tagline', ''))}</p><ul>{''.join(li)}</ul><p>Transcript, notes et sources : <a href=\"{x(base)}\">{x(base)}</a></p>"
    title = f"{prefix}{fr(d).capitalize()}"
    url = base + f"audio/{date}/{sid}.mp3"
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
      <podcast:chapters url="{x(base)}audio/{date}/{sid}.chapters.json" type="application/json+chapters"/>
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
    per, allitems = {}, []
    for date, ids in idx.items():
        note = json.loads((app / "notes" / f"{date}.json").read_text())
        for sid in ids:
            em = ems.get(sid, {"title": sid.capitalize(), "description": f"Veille : {sid}", "category": "News"})
            per.setdefault(sid, []).append(episode(app, base, date, sid, em, note))
            allitems.append(episode(app, base, date, sid, em, note, prefix=f"{em['title'].replace('Matinale · ', '')} : "))
    listing = []
    for sid, items in per.items():
        em = ems.get(sid, {"title": sid.capitalize(), "description": f"Veille : {sid}", "category": "News"})
        (out / f"{sid}.xml").write_text(feed(base, sid, em["title"], em["description"], em["category"], sid, items))
        listing.append({"id": sid, "title": em["title"], "url": f"{base}feeds/{sid}.xml", "episodes": len(items)})
    (out / "matinale.xml").write_text(feed(base, "matinale", "Matinale", "La veille du matin : travail, synthé et tech, à écouter et à lire.", "Technology", "matinale", allitems))
    listing.insert(0, {"id": "matinale", "title": "Matinale (toutes les émissions)", "url": f"{base}feeds/matinale.xml", "episodes": len(allitems)})
    (out / "index.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1))
    print(f"{len(listing)} flux, {len(allitems)} épisodes")


if __name__ == "__main__":
    main()
