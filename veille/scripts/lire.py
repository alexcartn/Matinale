#!/usr/bin/env python3
"""Lire en entier des pages trouvées à la main (recherche web, lien Google News, texte du domaine public).

Usage : python3 veille/scripts/lire.py URL [URL ...] [--show litterature] [--out /tmp/harvest/lu.json]
Dépendances : pip install trafilatura googlenewsdecoder

Pour chaque adresse : titre, date de publication si la page la donne, texte complet (ou la raison de l'échec),
et deux signaux :
  deja_traite   l'adresse a déjà servi dans une note (veille/data/vu.json) : ne pas la reprendre, sauf "suite"
  site_qualite  le site est dans la liste de l'émission (topics.json, emissions.<id>.fond.sites)
Ne jamais citer une page dont le statut n'est pas "ok" : elle n'a pas été lue.
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harvest, vu


def lire(url, sites=()):
    url = harvest.resolve_google(url)
    rec = {"url": url, "domaine": harvest.domaine(url), "titre": "", "date": "", "statut": "", "texte": "",
           "deja_traite": vu.load()["urls"].get(vu.canon(url), ""),
           "site_qualite": any(harvest.domaine(url) == s or harvest.domaine(url).endswith("." + s) for s in sites)}
    try:
        import trafilatura
    except ImportError:
        rec["statut"] = "trafilatura manquant"; return rec
    r = subprocess.run(["curl", "-s", "-m", "30", "-L", "-A", harvest.UA, "--compressed", "-w", "\n%{http_code}", url], capture_output=True)
    h, _, code = r.stdout.decode("utf-8", "replace").rpartition("\n")
    if code in ("404", "410"):
        rec["statut"] = "introuvable"; return rec
    if len(h) < 1500 or code in ("401", "403", "429") or re.search(r"Performing security verification|Enable JavaScript and cookies|403 Forbidden|Just a moment", h[:3000]):
        rec["statut"] = "bloqué"; return rec
    meta = trafilatura.extract_metadata(h)
    if meta:
        rec["titre"], rec["date"] = meta.title or "", meta.date or ""
    if re.search(r"page not found|page introuvable|404", rec["titre"], re.I):
        rec["statut"] = "introuvable"; return rec
    t = trafilatura.extract(h, include_comments=False, favor_recall=True) or ""
    rec["texte"], rec["statut"] = (t[:20000], "ok") if len(t) > 400 else ("", "trop court")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--show", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    cfg = json.loads((harvest.ROOT / "config" / "topics.json").read_text())
    sites = cfg.get("emissions", {}).get(a.show, {}).get("fond", {}).get("sites", [])
    res = [lire(u, sites) for u in a.urls]
    for r in res:
        print(f"{r['statut']:12} {len(r['texte']):6} car.  {'QUALITÉ ' if r['site_qualite'] else ''}"
              f"{'DÉJÀ TRAITÉ le ' + r['deja_traite'] + ' ' if r['deja_traite'] else ''}{r['date'] or '?':10}  {r['titre'][:60] or r['url']}",
              file=sys.stderr)
    txt = json.dumps(res, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt)
    else:
        print(txt)


if __name__ == "__main__":
    main()
