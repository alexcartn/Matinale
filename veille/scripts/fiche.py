#!/usr/bin/env python3
"""Fiche d'un livre depuis Open Library (API ouverte) : synopsis, sujets, note des lecteurs, déjà possédé ?

Usage : python3 veille/scripts/fiche.py "Titre" [--auteur "Nom"] [--out /tmp/harvest/fiche.json]

Open Library est mieux fourni en titres anglais : chercher le titre original avec l'auteur.
Sortie JSON : statut ("ok" ou la raison), titre, auteurs, annee, synopsis, sujets, note, nb_notes, veut_lire,
url, deja_en_bibliotheque, et "a_savoir" (limites de la fiche).
Le synopsis est un texte de catalogue : le relire avant de le dire (il peut dévoiler plus que le début).
Une note de lecteurs n'est citable que si nb_notes est assez grand (50 au moins) et en disant d'où elle vient.
"""
import argparse, json, re, subprocess, sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import profil

UA = "Mozilla/5.0 (compatible; Matinale/1.0)"
OL = "https://openlibrary.org"


def get(url):
    r = subprocess.run(["curl", "-s", "-m", "25", "-L", "-A", UA, url], capture_output=True)
    try:
        return json.loads(r.stdout.decode("utf-8", "replace"))
    except ValueError:
        return None


def nettoyer(desc):
    if isinstance(desc, dict):
        desc = desc.get("value", "")
    desc = (desc or "").split("----------")[0]
    desc = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", desc)
    desc = re.sub(r"\s+", " ", desc).strip()
    return desc[:1800]


def fiche(titre, auteur=""):
    out = {"statut": "", "titre": titre, "auteurs": [], "annee": None, "synopsis": "", "sujets": [], "note": None,
           "nb_notes": 0, "veut_lire": 0, "url": "", "deja_en_bibliotheque": [],
           "a_savoir": "Synopsis de catalogue : à relire avant de le dire. Note de lecteurs citable seulement si nb_notes >= 50."}
    q = f'title:"{titre}"' + (f' author:"{auteur}"' if auteur else "")
    champs = "key,title,author_name,first_publish_year,ratings_average,ratings_count,want_to_read_count,subject"
    r = get(f"{OL}/search.json?q={quote(q)}&fields={champs}&limit=5")
    if not r or not r.get("docs"):
        out["statut"] = "introuvable"; return out
    cible = profil.norm(titre).strip()
    docs = r["docs"]
    doc = next((d for d in docs if profil.norm(d.get("title", "")).strip() == cible), docs[0])
    out.update(titre=doc.get("title", titre), auteurs=doc.get("author_name", [])[:3], annee=doc.get("first_publish_year"),
               note=round(doc["ratings_average"], 2) if doc.get("ratings_average") else None,
               nb_notes=doc.get("ratings_count", 0), veut_lire=doc.get("want_to_read_count", 0),
               url=OL + doc["key"])
    vus, sujets = set(), []
    for s in doc.get("subject", []):
        k = s.lower()
        if k in vus or k.startswith("nyt:") or len(s) > 40 or not s.isascii():
            continue
        vus.add(k); sujets.append(s)
    out["sujets"] = sujets[:12]
    w = get(f"{OL}{doc['key']}.json") or {}
    out["synopsis"] = nettoyer(w.get("description"))
    out["deja_en_bibliotheque"] = profil.deja(out["titre"], profil.charger().get("bibliotheque", []))
    out["statut"] = "ok" if out["synopsis"] else "ok, sans synopsis"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("titre")
    ap.add_argument("--auteur", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    f = fiche(a.titre, a.auteur)
    print(f"{f['statut']:18} {f['titre']} ({', '.join(f['auteurs'])}, {f['annee']}) "
          f"note {f['note']} sur {f['nb_notes']} lecteurs"
          + ("  DÉJÀ EN BIBLIOTHÈQUE" if f["deja_en_bibliotheque"] else ""), file=sys.stderr)
    txt = json.dumps(f, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(txt)
    print(txt)


if __name__ == "__main__":
    main()
