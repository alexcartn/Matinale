#!/usr/bin/env python3
"""Profil de lecteur pour Parchemin & Plasma, et contrôle « déjà dans la bibliothèque ».

Usage :
  python3 veille/scripts/profil.py                  profil, achats récents, auteurs déjà connus
  python3 veille/scripts/profil.py --jours 60       fenêtre des achats récents (90 par défaut)
  python3 veille/scripts/profil.py --deja "Titre"   dit si ce livre est déjà dans la bibliothèque (code 1 si oui)

Le profil est dans veille/config/lecture.json (clé "profil"). Il est déduit des achats : ce n'est pas un
avis. Les clés "aimes" et "pas_aimes" de lecture.json, quand Alexandre les remplit, priment sur lui.
"""
import argparse, json, re, sys, unicodedata
from difflib import SequenceMatcher
from pathlib import Path

LECTURE = Path(__file__).resolve().parent.parent / "config" / "lecture.json"
MOTS_VIDES = set("le la les un une des de du d l et en au aux the a an of to in and tome t vol volume livre integrale".split())


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def mots(s):
    return [m for m in norm(s).split() if m not in MOTS_VIDES and len(m) > 1]


def deja(titre, bibliotheque):
    """Les livres de la bibliothèque qui correspondent au titre donné (liste de titres)."""
    q = norm(titre).strip()
    qm = set(mots(titre))
    trouves = []
    for b in bibliotheque:
        t = b["t"]
        tn = norm(t).strip()
        tm = set(mots(t))
        if (q and q in tn) or (tn and len(tn) > 6 and tn in q) or (qm and len(qm) >= 2 and qm <= tm) \
                or SequenceMatcher(None, q, tn).ratio() >= 0.86:
            trouves.append(t)
    return trouves


def charger():
    return json.loads(LECTURE.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deja", default="")
    ap.add_argument("--jours", type=int, default=90)
    a = ap.parse_args()
    d = charger()
    biblio = d.get("bibliotheque", [])
    if a.deja:
        t = deja(a.deja, biblio)
        if t:
            print("DÉJÀ dans la bibliothèque : " + " | ".join(t[:5]))
            return 1
        print("Pas dans la bibliothèque.")
        return 0
    p = d.get("profil", {})
    print(p.get("note", "Pas de profil."))
    for f in p.get("fils", []):
        print(f"\n[{f['id']}] {f['titre']}")
        print("  signaux : " + "; ".join(f.get("signaux", [])))
        if f.get("cherche"):
            print("  cherche : " + f["cherche"])
        if f.get("pistes"):
            print("  pistes à vérifier par lecture : " + "; ".join(f["pistes"]))
    if p.get("a_eviter"):
        print("\nÀ éviter : " + "; ".join(p["a_eviter"]))
    if p.get("auteurs_deja"):
        print("\nAuteurs déjà en bibliothèque (préférer du neuf) : " + ", ".join(p["auteurs_deja"]))
    if d.get("aimes") or d.get("pas_aimes"):
        print("\nAIMÉS (priment) : " + "; ".join(d.get("aimes", [])))
        print("PAS AIMÉS (priment) : " + "; ".join(d.get("pas_aimes", [])))
    from datetime import date, timedelta
    limite = (date.today() - timedelta(days=a.jours)).isoformat()
    recents = [b for b in biblio if b["d"] >= limite]
    print(f"\nAchats des {a.jours} derniers jours ({len(recents)}) : ce qu'il lit ou veut lire en ce moment")
    for b in recents:
        print(f"  {b['d']}  {b['t']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
