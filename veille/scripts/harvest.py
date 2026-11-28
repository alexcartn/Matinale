#!/usr/bin/env python3
"""Collecte de la veille : flux RSS directs, Bing News, Google News et arXiv, puis texte complet.

Usage : python3 harvest.py --days 7 --out /chemin/harvest [--topics eh,soft,synth] [--max-fulltext 14]
Dépendances : pip install trafilatura googlenewsdecoder
Sortie : un fichier JSON par thème, trié par pertinence, avec le texte complet quand le site l'autorise.
Les sites qui bloquent les robots (Cloudflare) sont listés dans "blocked" : ne jamais citer leur contenu sans l'avoir lu.
"""
import argparse, concurrent.futures as cf, datetime as dt, email.utils, html, json, re, subprocess, sys, time
import urllib.parse as up
import xml.etree.ElementTree as ET
from pathlib import Path

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
PROMO = re.compile(r"black friday|cyber monday|\bsale\b|\bdeals?\b|save \d|% off|\bfree:|bundle|gift|coupon|\bbest .{0,40}\b(of|for|in) 20\d\d|drops? to \$|\$\d+ (off|at)|lowest price|buyer's guide|guide d'achat|bons? plans?", re.I)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vu  # mémoire du déjà traité


def curl(url, timeout=25):
    r = subprocess.run(["curl", "-s", "-m", str(timeout), "-L", "-A", UA, "--compressed", url], capture_output=True)
    return r.stdout.decode("utf-8", "replace")


def strip(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def parse_date(s):
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)
    except Exception:
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        except Exception:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc)


def parse_feed(xml_text, source):
    """Renvoie la liste des articles, ou lève ValueError si le flux est illisible (vide, bloqué, XML cassé)."""
    out = []
    if not xml_text.strip():
        raise ValueError("réponse vide")
    try:
        root = ET.fromstring(xml_text.encode("utf-8"))
    except Exception:
        head = xml_text[:3000]
        if re.search(r"Just a moment|Performing security verification|Enable JavaScript and cookies|403 Forbidden|Access Denied", head):
            raise ValueError("bloqué")
        raise ValueError("XML illisible")
    if root.tag.split("}")[-1].lower() not in ("rss", "feed", "rdf"):
        raise ValueError(f"pas un flux ({root.tag})")   # page HTML bien formée, souvent une page anti-robot
    ns = "{http://www.w3.org/2005/Atom}"
    for it in root.iter("item"):
        link = (it.findtext("link") or "").strip()
        q = up.parse_qs(up.urlparse(link).query).get("url")  # Bing met l'URL réelle dans ?url=
        if q:
            link = q[0]
        enc = it.find("{http://purl.org/rss/1.0/modules/content/}encoded")
        full = strip(enc.text) if enc is not None and enc.text else ""   # beaucoup de flux donnent l'article entier
        out.append({"title": strip(it.findtext("title")), "url": link, "source": source,
                    "published": parse_date(it.findtext("pubDate")), "excerpt": strip(it.findtext("description"))[:500],
                    "feed_text": full[:9000] if len(full) > 600 else ""})
    for e in root.iter(ns + "entry"):
        links = e.findall(ns + "link")
        l = next((x for x in links if x.get("rel", "alternate") == "alternate"), links[0] if links else None)
        full = strip(e.findtext(ns + "content"))   # Atom : l'article entier est souvent dans <content> (The Verge...)
        out.append({"title": strip(e.findtext(ns + "title")), "url": (l.get("href") if l is not None else ""), "source": source,
                    "published": parse_date(e.findtext(ns + "published") or e.findtext(ns + "updated")),
                    "excerpt": strip(e.findtext(ns + "summary") or full)[:500],
                    "feed_text": full[:9000] if len(full) > 600 else ""})
    return out


def sources_for(topic, days):
    jobs = []
    for u in topic.get("rss", []):
        jobs.append((u, urlsource(u)))
    for q in (topic.get("queries", []) if (topic.get("web", True) or not topic.get("rss")) else []):
        qq = up.quote_plus(q)
        jobs.append((f"https://www.bing.com/news/search?q={qq}&format=rss&setlang=en&qft=interval%3d%22{7 if days >= 7 else 4}%22", "Bing News"))
        jobs.append((f"https://news.google.com/rss/search?q={qq}+when:{days}d&hl=en-US&gl=US&ceid=US:en", "Google News"))
    for q in topic.get("pubmed", []):
        jobs.append((f"pubmed:{q}", "PubMed"))
    if topic.get("arxiv"):
        for q in topic["arxiv"]:
            jobs.append((f"http://export.arxiv.org/api/query?search_query=all:{up.quote_plus(q)}&sortBy=submittedDate&max_results=8", "arXiv"))
    return jobs


def urlsource(u):
    return up.urlparse(u).netloc.replace("www.", "")


PUBMED_LOCK = __import__("threading").Lock()


def pubmed(query, days):
    """Études récentes de PubMed (API E-utilities) : titre, revue, date, résumé. Le résumé n'est pas l'article :
    la note doit le dire ("je n'ai lu que le résumé")."""
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    def get(u):
        with PUBMED_LOCK:            # 3 requêtes par seconde au plus sans clé
            time.sleep(0.4)
            return curl(u, 30)
    since = (dt.date.today() - dt.timedelta(days=days)).strftime("%Y/%m/%d")
    term = f'({query}) AND ("{since}"[edat] : "3000"[edat])'   # fenêtre par date d'entrée dans PubMed (reldays est ignoré avec sort)
    ids = json.loads(get(f"{base}esearch.fcgi?db=pubmed&retmode=json&retmax=15&sort=relevance&term={up.quote_plus(term)}") or "{}")
    ids = ids.get("esearchresult", {}).get("idlist", [])
    if not ids:
        return []
    root = ET.fromstring(get(f"{base}efetch.fcgi?db=pubmed&retmode=xml&id={','.join(ids)}").encode("utf-8"))
    out = []
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext(".//PMID")
        title = strip("".join(art.find(".//ArticleTitle").itertext())) if art.find(".//ArticleTitle") is not None else ""
        abstract = " ".join(strip("".join(a.itertext())) for a in art.iter("AbstractText"))
        journal = art.findtext(".//Journal/Title") or "PubMed"
        types = [strip(x.text) for x in art.iter("PublicationType")]
        y, m, d = (art.findtext(f".//PubMedPubDate[@PubStatus='entrez']/{k}") for k in ("Year", "Month", "Day"))
        pub = dt.datetime(int(y), int(m), int(d), tzinfo=dt.timezone.utc) if y and m and d else None
        out.append({"title": title, "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/", "source": journal, "published": pub,
                    "excerpt": abstract[:500], "abstract": abstract[:6000], "types": types})
    return out


def fetch_job(job):
    """(articles, erreur) : un flux en panne est signalé, jamais ignoré en silence."""
    url, source = job
    try:
        if url.startswith("pubmed:"):
            return pubmed(url[7:], DAYS[0]), None
        return parse_feed(curl(url), source), None
    except (ValueError, ET.ParseError, json.JSONDecodeError) as e:
        return [], f"{url} : {e}"


DAYS = [7]


def resolve_google(url):
    if "news.google.com/rss/articles" not in url:
        return url
    try:
        from googlenewsdecoder import gnewsdecoder
        r = gnewsdecoder(url, interval=1)
        ok = r.get("success", r.get("status"))   # la bibliothèque répond "success" (anciennes versions : "status")
        return (r.get("decoded_url") or url) if ok else url
    except Exception:
        return url


def fulltext(url):
    try:
        import trafilatura
    except ImportError:
        return "", "trafilatura manquant"
    h = curl(url)
    if len(h) < 1500 or re.search(r"Performing security verification|Enable JavaScript and cookies|403 Forbidden|Just a moment", h[:3000]):
        return "", "bloqué"
    t = trafilatura.extract(h, include_comments=False, favor_recall=True) or ""
    return (t[:9000], "ok") if len(t) > 400 else ("", "trop court")


MUST = {
    "travail": r"excavator|mini-pelle|loader|construction (equipment|machine)|compact equipment|off-highway|off-road|hydraulic|machine control|grade control|autonom|teleop|collision|software-defined|machinery regulation|cyber resilience|iso 1|iso 2|yanmar|kubota|takeuchi|bobcat|develon|jcb|volvo ce|komatsu|hitachi|kobelco|wacker|liebherr|mecalac|sany|xcmg|liugong|zoomlion|caterpillar|john deere|danfoss|rexroth|parker|walvoil|trimble|topcon|leica|bauma|conexpo|intermat|telematics|battery.electric|electric (excavator|machine)",
    "synth": r"synth|modular|eurorack|drum machine|oscillator|sequencer|analog|analogue|moog|korg|roland|elektron|arturia|behringer|make noise|intellijel|erica|dreadbox|superbooth|namm|sampler|wavetable|patch|ableton|max for live|push 3|bitwig|vcv rack|norns|monome|generative|génératif|générative|ambient|eno|guitar|guitare|amp model|neural amp|\bnam\b|tone3000|tonex|quad cortex|pedal|pédale|riff|songwriting|composition|producer|producteur|production|mixing|mixage|sound design|field recording|album|interview|studio|loop|looper|musique électronique|electronic music|techno|house",
    "litterature": r"fantasy|science.fiction|\bsf\b|sci-fi|novel|roman|livre|book|author|auteur|écrivain|writer|poem|poème|poésie|medieval|médiév|middle ages|moyen âge|saga|epic|épopée|myth|mytho|legend|légende|tolkien|pratchett|philosoph|stoï|stoic|biograph|histor|literature|littérature",
    "fitness": r"crossfit|hyrox|functional fitness|\bwod\b|powerlifting|weightlifting|haltéro|squat|deadlift|snatch|clean and jerk|hypertroph|strength training|resistance training|musculation|force athlétique|vo2|lactate|zone 2|interval training|\bhiit\b|marathon|ultra-?trail|ultramarathon|utmb|trail running|running economy|endurance (training|performance|athlete)|concurrent training|creatine|créatine|enduraw|mestrallet|exercise|sports? (science|medicine|performance)|training load|athletes",
}


def score(item, kw):
    text = (item["title"] + " " + item["excerpt"]).lower()
    # mot entier : "ai" ne doit pas compter dans "said" ou "main"
    s = sum(2 for k in kw if re.search(r"(?<!\w)" + re.escape(k.lower()) + r"(?!\w)", text))
    if item["published"]:
        age = (dt.datetime.now(dt.timezone.utc) - item["published"]).total_seconds() / 86400
        s += max(0, 3 - age / 2)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", required=True)
    ap.add_argument("--topics", default="")
    ap.add_argument("--max-fulltext", type=int, default=14)
    a = ap.parse_args()
    DAYS[0] = max(a.days, 3)   # PubMed indexe avec retard : jamais moins de 3 jours
    cfg = json.load(open(ROOT / "config" / "topics.json"))
    want = set(filter(None, a.topics.split(",")))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc)
    pris_ailleurs = set()   # adresses déjà retenues par un thème précédent : pas de doublon entre thèmes
    for t in cfg["topics"]:
        if want and t["id"] not in want:
            continue
        if not (t.get("rss") or t.get("queries") or t.get("arxiv")):
            continue
        jobs = sources_for(t, a.days)
        with cf.ThreadPoolExecutor(8) as ex:
            res = list(ex.map(fetch_job, jobs))
        batches = [b for b, _ in res]
        flux_en_panne = [err for _, err in res if err]
        items, seen = [], set()
        for b in batches:
            for it in b:
                k = re.sub(r"\W+", "", it["title"].lower())[:70]
                cu = vu.canon(it["url"]) if it["url"] else ""
                if not it["title"] or k in seen or not it["published"] or (cu and cu in pris_ailleurs):   # déjà retenu par un autre thème
                    continue
                if (now - it["published"]).days > a.days:
                    continue
                if t.get("filtre") and PROMO.search(it["title"]):
                    continue
                must = MUST.get(t.get("show", "travail"))
                if must and not re.search(must, (it["title"] + " " + it["excerpt"]).lower()):
                    continue
                seen.add(k); items.append(it)
        kw = t.get("queries", []) + t.get("actors", []) + t.get("mots", [])
        seen = vu.load()
        for it in items:   # un titre proche d'un chapitre déjà traité est signalé (ne reprendre que s'il y a du nouveau : "suite")
            for x in seen["titres"]:
                if vu.sim(it["title"], x["t"]) >= 0.7:
                    it["deja_vu_titre"] = f'{x["d"]} : {x["t"]}'
                    break
        items.sort(key=lambda i: score(i, kw), reverse=True)
        # adresses déjà traitées écartées AVANT de couper : sinon elles prennent la place des nouveautés
        n_before = len(items)
        items = [i for i in items if vu.canon(i["url"]) not in seen["urls"]]
        top = items[: a.max_fulltext * 3]
        for it in top:
            it["url"] = resolve_google(it["url"]) if "news.google.com" in it["url"] else it["url"]
        top = [i for i in top if vu.canon(i["url"]) not in seen["urls"]]   # liens Google News, une fois décodés
        ecartes = n_before - len(items) + (min(len(items), a.max_fulltext * 3) - len(top))
        top = top[: a.max_fulltext * 2]
        blocked, n_ok = [], 0
        def get_text(i):
            if i.get("abstract"):
                return i["abstract"], "résumé seul"   # étude : seul le résumé est lisible, le dire dans la note
            if i.get("feed_text"):
                return i["feed_text"], "ok"          # déjà dans le flux : pas besoin d'ouvrir le site
            return fulltext(i["url"]) if i["url"] else ("", "sans url")
        with cf.ThreadPoolExecutor(6) as ex:
            res = list(ex.map(get_text, top))
        for it, (txt, st) in zip(top, res):
            it["text"], it["fulltext_status"] = txt, st
            if st in ("ok", "résumé seul"):
                n_ok += 1
            elif st == "bloqué":
                blocked.append(urlsource(it["url"]))
        keep = [i for i in top if i["text"]][: a.max_fulltext] + [i for i in top if not i["text"]][:20]
        for i in keep:
            i.pop("feed_text", None); i.pop("abstract", None)
            i["published"] = i["published"].strftime("%Y-%m-%d %H:%M")
        for i in keep:
            if i["url"]:
                pris_ailleurs.add(vu.canon(i["url"]))
        rec = {"topic": t["id"], "window_days": a.days, "collected": len(items), "fulltext_ok": n_ok,
               "blocked": sorted(set(blocked)), "flux_en_panne": flux_en_panne, "ecartes_deja_traites": ecartes, "items": keep}
        (out / f"{t['id']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        print(f"{t['id']:8} collectés {len(items):3}  texte complet {n_ok:2}  déjà traités écartés {ecartes}  bloqués {sorted(set(blocked))}"
              + (f"  flux en panne {len(flux_en_panne)}" if flux_en_panne else ""), file=sys.stderr)
        for err in flux_en_panne:
            print(f"   flux en panne : {err}", file=sys.stderr)


if __name__ == "__main__":
    main()
