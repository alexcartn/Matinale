#!/usr/bin/env python3
"""Les émissions, d'après veille/config/topics.json (seule source : noms, moment de la journée).

Usage : python3 veille/scripts/emissions.py [--app veille/app]
Écrit veille/app/emissions.json, que l'appli lit au démarrage : { "<id>": { "nom": ..., "moment": "matin" | "soir" } }.
Le workflow le fabrique à chaque déploiement ; en local, le lancer une fois avant d'ouvrir l'appli.
"""
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def config(path=None):
    return json.loads(Path(path or ROOT / "config" / "topics.json").read_text())


def matin(cfg):
    """Émissions du matin d'après le calendrier éditorial, dans l'ordre ; toutes les autres sont du soir."""
    out = []
    for j in cfg.get("calendrier", {}).get("jours", {}).values():
        for sid in j.get("matin", []):
            if sid not in out:
                out.append(sid)
    return out


def nom(cfg, sid):
    em = cfg.get("emissions", {}).get(sid)
    return em["title"].replace("Matinale · ", "") if em else sid.capitalize()


def table(cfg):
    m = matin(cfg)
    return {sid: {"nom": nom(cfg, sid), "moment": "matin" if sid in m else "soir"} for sid in cfg.get("emissions", {})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=str(ROOT / "app"))
    ap.add_argument("--config", default=None)
    a = ap.parse_args()
    t = table(config(a.config))
    (Path(a.app) / "emissions.json").write_text(json.dumps(t, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(t)} émissions : " + ", ".join(f"{v['nom']} ({v['moment']})" for v in t.values()))


if __name__ == "__main__":
    main()
