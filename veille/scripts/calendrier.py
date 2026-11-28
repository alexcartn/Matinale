#!/usr/bin/env python3
"""Programme du jour d'après le calendrier éditorial (veille/config/topics.json, clé "calendrier").

Usage : python3 veille/scripts/calendrier.py [AAAA-MM-JJ] [--json]
Affiche les émissions à produire (matin, soir), leur durée cible, la fenêtre de collecte et la commande harvest.
Week-end : rien à produire (code de sortie 2), la tâche s'arrête.
"""
import datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]


def plan(day):
    cfg = json.loads((ROOT / "config" / "topics.json").read_text())
    cal = cfg["calendrier"]; nom = JOURS[day.weekday()]
    j = cal["jours"].get(nom)
    if not j:
        return {"date": day.isoformat(), "jour": nom, "emissions": []}
    soir = j["soir"]
    if isinstance(soir, dict):   # alternance d'une semaine sur l'autre (numéro de semaine ISO)
        soir = soir["semaine_paire" if day.isocalendar()[1] % 2 == 0 else "semaine_impaire"]
    fen = cal["fenetre_jours"]; out = []
    for moment, shows in (("matin", j["matin"]), ("soir", soir)):
        for s in shows:
            f = fen.get(s, 2)
            if nom == "lundi":   # le lundi couvre le week-end
                f = max(f, fen.get("lundi_actu" if moment == "matin" else "lundi_magazine", 3))
            topics = [t["id"] for t in cfg["topics"] if t.get("show", "travail") == s]
            out.append({"show": s, "moment": moment, "minutes": cal["durees_minutes"].get(s), "fenetre_jours": f, "topics": topics})
    return {"date": day.isoformat(), "jour": nom, "temps_fort": cal.get("temps_forts", {}).get(nom), "emissions": out,
            "matin_total_minutes": cal["durees_minutes"].get("matin_total"), "soir_total_minutes": cal["durees_minutes"].get("soir_total")}


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    day = dt.date.fromisoformat(args[0]) if args else dt.date.today()
    p = plan(day)
    if "--json" in sys.argv:
        print(json.dumps(p, ensure_ascii=False, indent=1))
    elif not p["emissions"]:
        print(f"{p['jour']} {p['date']} : rien à produire (week-end).")
    else:
        print(f"{p['jour']} {p['date']}" + (f" · temps fort : {p['temps_fort']}" if p["temps_fort"] else ""))
        for e in p["emissions"]:
            mn = e["minutes"]; mn = f"{mn[0]} à {mn[1]} min" if isinstance(mn, list) else "?"
            print(f"  {e['moment']:5} {e['show']:12} {mn:12} fenêtre {e['fenetre_jours']} j   "
                  f"python3 veille/scripts/harvest.py --days {e['fenetre_jours']} --topics {','.join(e['topics'])} --out /tmp/harvest")
        print(f"  au total : environ {p['matin_total_minutes']} minutes le matin, {p['soir_total_minutes']} le soir")
    sys.exit(0 if p["emissions"] else 2)


if __name__ == "__main__":
    main()
