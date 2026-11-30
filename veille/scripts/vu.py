#!/usr/bin/env python3
"""Mémoire du déjà traité : évite qu'une info revienne d'un jour à l'autre.

  vu.py mark  veille/app/notes/AAAA-MM-JJ.json   enregistre les sources et titres de la note
  vu.py check veille/app/notes/AAAA-MM-JJ.json   contrôle la note (forme, calendrier, répétitions, style) ; code 1 si erreur
  vu.py forme veille/app/notes/*.json            contrôle la forme seule (lancé par le workflow avant l'audio) ; code 1 si erreur
  vu.py recent [--days 14]                       liste les chapitres récents, à relire avant d'écrire

Le fichier de mémoire est veille/data/vu.json. Il garde 120 jours.
Garantie : une même adresse n'est jamais reprise, et un titre quasi identique est signalé.
Limite : le même événement raconté ailleurs avec d'autres mots n'est détecté que par la relecture de `recent`.
"""
import datetime as dt, json, re, sys, unicodedata
from pathlib import Path
from urllib.parse import urlparse, parse_qsl, urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
VU = ROOT / "data" / "vu.json"
NOTES = ROOT / "app" / "notes"
TRACK = re.compile(r"^(utm_|fbclid|gclid|mc_|ref$|amp$|output$|cmp|src$)")
STOP = set("le la les un une des de du d l et en au aux pour par sur avec dans qui que est son sa ses the a an of to in for on and is at as by with from vers chez plus nouveau nouvelle".split())
KEEP_DAYS = 120


def canon(u):
    p = urlparse((u or "").strip())
    host = p.netloc.lower().replace("www.", "")
    path = re.sub(r"/(amp|index\.html?)$", "", p.path.rstrip("/"))
    q = [(k, v) for k, v in parse_qsl(p.query) if not TRACK.match(k)]
    return host + path + ("?" + urlencode(q) if q else "")


def words(t):
    t = unicodedata.normalize("NFKD", (t or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", t) if w not in STOP and len(w) > 2}


def sim(a, b):
    A, B = words(a), words(b)
    if len(A & B) < 3:
        return 0.0
    return len(A & B) / max(1, min(len(A), len(B)))


def load():
    try:
        return json.loads(VU.read_text())
    except Exception:
        return {"urls": {}, "titres": []}


def save(d):
    VU.parent.mkdir(parents=True, exist_ok=True)
    VU.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def prune(d, today):
    lim = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    d["urls"] = {u: v for u, v in d["urls"].items() if v >= lim}
    d["titres"] = [t for t in d["titres"] if t["d"] >= lim]


def chapters(note):
    for t in note.get("topics", []):
        for c in t.get("chapters", []):
            yield t, c


def mark(path):
    note = json.loads(Path(path).read_text()); day = note["date"]; d = load()
    for t, c in chapters(note):
        for s in c.get("sources", []):
            if s.get("url", "").startswith("http") and "espacenet" not in s["url"]:
                d["urls"].setdefault(canon(s["url"]), day)   # garder la première date : une note déjà publiée doit rester valide
        d["titres"] = [x for x in d["titres"] if not (x["d"] == day and x["t"] == c["title"] and x["s"] == t["id"])]
        d["titres"].append({"d": day, "s": t["id"], "t": c["title"]})
    prune(d, dt.date.fromisoformat(day)); save(d)
    print(f"{day} : {len(d['urls'])} adresses et {len(d['titres'])} titres en mémoire")


def forme(note):
    """Erreurs de structure : ce qui casserait l'appli, l'audio ou les flux."""
    errs, day = [], note.get("date", "")
    if note.get("version") != 2: errs.append("version doit valoir 2")
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", str(day)): errs.append("date invalide")
    if not isinstance(note.get("topics"), list) or not note.get("topics"): return errs + ["aucun thème"]
    for t in note["topics"]:
        if not isinstance(t, dict) or not t.get("id"): errs.append("thème sans id"); continue
        if not t.get("intro") or not t.get("outro"): errs.append(f"{t['id']} : intro ou outro manquant")
        if not isinstance(t.get("chapters"), list) or not t["chapters"]: errs.append(f"{t['id']} : aucun chapitre"); continue
        if t.get("voices") and not isinstance(t["voices"], dict): errs.append(f"{t['id']} : voices doit être un objet")
        for c in t["chapters"]:
            ref = f"{t['id']}/{c.get('id')}"
            for k in ("id", "title", "kicker", "summary", "script"):
                if not isinstance(c.get(k), str) or not c[k].strip(): errs.append(f"{ref} : champ {k} vide")
            if not isinstance(c.get("sources", []), list): errs.append(f"{ref} : sources doit être une liste")
            for src in c.get("sources") or []:
                if not isinstance(src, dict) or not str(src.get("url", "")).startswith("http"): errs.append(f"{ref} : lien invalide {str(src)[:40]}")
    return errs


MOTS_PAR_MINUTE = 190   # mesuré sur les pilotes du 28 novembre (188 à 199 mots par minute, jingles et transitions compris) : sert à estimer la durée d'une émission


def calendrier_ok(note):
    """Le programme du jour : émissions prévues (erreur sinon) et durée estimée (avertissement)."""
    import calendrier
    errs, warns = [], []
    try:
        p = calendrier.plan(dt.date.fromisoformat(note["date"]))
    except Exception as e:
        return [f"calendrier illisible : {e}"], []
    prevues = {e["show"]: e for e in p["emissions"]}
    hors = [t for t in note.get("topics", []) if not t.get("pilote")]   # un pilote (« pilote »: true) se publie hors calendrier
    if not prevues and hors:
        return [f"{p['jour']} {p['date']} : rien n'est prévu ce jour-là (week-end), pas de note"], []
    vues = []
    for t in hors:
        sid = t.get("show") or t.get("id"); vues.append(sid)
        if sid not in prevues:
            errs.append(f"{t.get('id')} : émission non prévue le {p['jour']} (prévues : {', '.join(prevues)})"); continue
        mots = sum(len((x or "").split()) for x in [t.get("intro"), t.get("outro")] + [c.get("script") for c in t.get("chapters", [])])
        mn, cible = mots / MOTS_PAR_MINUTE, prevues[sid]["minutes"]
        if isinstance(cible, list):
            if mn < cible[0]:   # sous le plancher du calendrier : bloquant, il manque des chapitres ou de la profondeur
                manque = int(cible[0] * MOTS_PAR_MINUTE) - mots
                errs.append(f"{t.get('id')} : environ {mn:.0f} min ({mots} mots) pour {cible[0]} à {cible[1]} prévues : il manque environ {manque} mots (un chapitre de plus ou des chapitres plus fournis)")
            elif mn > cible[1]:
                warns.append(f"{t.get('id')} : environ {mn:.0f} min ({mots} mots) pour {cible[0]} à {cible[1]} prévues : raccourcir")
            elif mn < (cible[0] + cible[1]) / 2 - 2:   # dans la fourchette mais bas : on vise le milieu
                warns.append(f"{t.get('id')} : environ {mn:.0f} min ({mots} mots), plutôt court pour {cible[0]} à {cible[1]} prévues : viser {round((cible[0] + cible[1]) / 2)} min")
    moments = {s: v["moment"] for s, v in __import__("emissions").table(__import__("emissions").config()).items()}
    for t in note.get("topics", []):   # ton du moment : les magazines s'écoutent le soir, l'actu le matin
        sid = t.get("show") or t.get("id")
        if sid not in prevues and not (t.get("pilote") and sid in moments): continue
        moment = prevues[sid]["moment"] if sid in prevues else moments[sid]
        low = " ".join([t.get("intro", ""), t.get("outro", "")] + [c.get("script") or "" for c in t.get("chapters", [])]).lower()
        if moment == "soir":
            faux = [m for m in ("bonjour", "ce matin", "bonne journée", "bonne matinée") if re.search(rf"\b{m}\b", low)]
        else:
            faux = [m for m in ("bonsoir", "bonne soirée") if re.search(rf"\b{m}\b", low)]
        if faux:
            errs.append(f"{t.get('id')} : émission du {moment}, mais le texte dit « {', '.join(faux)} »")
    manquent = [s for s in prevues if s not in vues] if hors else []
    if manquent:
        warns.append(f"émission(s) prévue(s) absente(s) : {', '.join(manquent)} (le dire dans l'outro si c'est voulu)")
    ordre = [prevues[s]["moment"] for s in vues if s in prevues]
    if ordre != sorted(ordre, key=lambda m: m != "matin"):
        warns.append("les émissions du matin doivent venir en premier dans la note")
    return errs, warns


def check(path):
    note = json.loads(Path(path).read_text()); day = note.get("date", ""); d = load()
    errs, warns = forme(note), []
    if errs:
        for e in errs: print("ERREUR :", e)
        print(f"{len(errs)} erreur(s) de forme à corriger avant de publier"); sys.exit(1)
    e2, w2 = calendrier_ok(note); errs += e2; warns += w2
    for t, c in chapters(note):
        ref = f"{t['id']}/{c.get('id')}"
        n = len((c.get("script") or "").split())
        if n < 120: warns.append(f"{ref} : script court ({n} mots)")
        txt = (c.get("script") or "") + (c.get("summary") or "")
        if "—" in txt or "**" in txt: errs.append(f"{ref} : tiret cadratin ou gras interdits")
        allowed_suite = "suite" in ((c.get("kicker") or "") + (c.get("flag") or "")).lower()
        for s in c.get("sources", []):
            u = s.get("url", "")
            old = d["urls"].get(canon(u))
            if old and old != day:
                (warns if allowed_suite else errs).append(f"{ref} : adresse déjà traitée le {old} : {u[:80]}")
        for x in d["titres"]:
            if x["d"] != day and sim(c.get("title", ""), x["t"]) >= 0.7:
                (warns if allowed_suite else errs).append(f"{ref} : titre proche d'un chapitre du {x['d']} : « {x['t']} »")
    # Écriture pour l'oreille : phrases trop longues et parenthèses (avertissements, pas d'erreur)
    longues, parent = [], 0
    for t, c in chapters(note):
        for line in (c.get("script") or "").split("\n"):
            txt = re.sub(r"^\s*[A-Z]:\s*", "", line)
            parent += txt.count("(")
            for ph in re.split(r"(?<=[.!?:;])\s+", txt):
                if len(ph.split()) > 35: longues.append((len(ph.split()), f"{t['id']}/{c.get('id')}", ph[:70]))
    if longues:
        warns.append(f"{len(longues)} phrase(s) de plus de 35 mots, à couper pour la voix (la plus longue : {max(longues)[0]} mots dans {max(longues)[1]} : « {max(longues)[2]}… »)")
    if parent:
        warns.append(f"{parent} parenthèse(s) dans les scripts : mieux vaut une phrase ou une incise")
    e3, w3 = style(note); errs += e3; warns += w3
    e4, w4 = conducteur(note); errs += e4; warns += w4
    for w in warns: print("avertissement :", w)
    for e in errs: print("ERREUR :", e)
    print("note valide" if not errs else f"{len(errs)} erreur(s) à corriger avant de publier")
    sys.exit(1 if errs else 0)


# Tics d'écriture qui sonnent "texte d'IA" : à remplacer par un fait, un détail ou rien (voir GENERATE.md, ligne éditoriale).
CLICHES = ["fascinant", "passionnant", "captivant", "plongeons", "plongée dans", "dans un monde où", "véritable", "révolutionne",
           "game changer", "change la donne", "changer la donne", "incontournable", "n'est pas sans rappeler", "il est important de noter",
           "il convient de", "en somme", "en définitive", "sans plus attendre", "accrochez-vous", "attachez vos ceintures", "pépite",
           "petit bijou", "le saviez-vous", "c'est parti", "décortiquer ensemble", "rien que ça", "excellente nouvelle", "bonne nouvelle",
           "ne manquez pas", "en un mot", "spoiler", "roulement de tambour", "vous l'aurez compris", "tu l'auras compris"]
NOMBRES = r"(?:zéro|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingt|trente|quarante|cinquante|soixante|cent|cents|mille|et|virgule|-)"


def style(note):
    """Écriture : clichés et formules répétées à chaque chapitre (erreurs : ils se corrigent avant de publier),
    chiffres trop précis pour l'oreille (avertissement)."""
    errs, out = [], []
    for t in note.get("topics", []):
        texts = [t.get("intro", ""), t.get("outro", "")] + [c.get("script") or "" for c in t.get("chapters", [])]
        low = " ".join(texts).lower()
        found = sorted({c for c in CLICHES if c in low})
        if found:
            errs.append(f"{t['id']} : clichés à remplacer par un fait ou à supprimer : {', '.join(found)}")
        n = len(t.get("chapters", []))
        for f in ("ce qui est confirmé", "ce qui ne l'est pas", "à écouter :", "à surveiller :", "mon avis"):
            k = low.count(f)
            if n >= 4 and k > max(2, n // 2):
                errs.append(f"{t['id']} : « {f} » revient {k} fois sur {n} chapitres : varier, ne le dire que quand ça compte")
        longs = [m for m in re.findall(rf"\b{NOMBRES}(?:[ -]+{NOMBRES}){{5,}}\b", low)
                 if not re.match(r"\s*((mille|onze|douze|treize|quatorze|quinze|seize|dix-sept|dix-huit|dix-neuf)( [a-z]+)? cents?|deux mille)\b", m) or len(re.split(r"[ -]+", m.strip())) > 8]   # une année se dit en entier
        if longs:
            out.append(f"{t['id']} : {len(longs)} nombre(s) trop précis pour l'oreille (ex. « {max(longs, key=len).strip()[:60]} ») : arrondir")
    return errs, out


def valide(paths):
    """Forme de plusieurs notes, sans la mémoire ni le calendrier : une note publiée reste publiable."""
    bad = 0
    for p in paths:
        try:
            errs = forme(json.loads(Path(p).read_text()))
        except Exception as e:
            errs = [f"JSON illisible : {e}"]
        for e in errs: print(f"ERREUR {Path(p).name} : {e}")
        bad += bool(errs)
    print(f"{len(paths)} note(s) contrôlée(s), {bad} en erreur")
    sys.exit(1 if bad else 0)


# Conducteur : chaque chapitre déclare sa forme, son ouverture et sa chute (voir GENERATE.md, « Conducteur »).
FORMES = {"récit", "portrait", "explication", "débat", "mode d'emploi", "brèves", "analyse", "entretien"}
OUVERTURES = {"scène", "chiffre", "question", "citation", "fait", "personnage", "annonce"}
CHUTES = {"conseil", "question", "rappel", "ouverture", "image", "verdict", "transition"}
ADRESSE = re.compile(r"\b(pour toi|toi qui|ce que tu|tu peux|si tu|ce que j'en retiens|ce que ça change pour toi|à toi de|pour ta|pour ton|ta prochaine|ton prochain|tes étagères|ce que .{0,25} emprunter)\b")
ATTRIB = re.compile(r"\b(selon|d'après|rappelle|cité par|cite|raconte|explique|précise|dit-il|dit-elle|écrit-il|écrit-elle|note que|souligne|(il|elle|ils|elles) (dit|disent|écrit|écrivent|explique|expliquent|raconte|racontent|ajoute|ajoutent))\b")


def phrases(t):
    return [x for x in re.split(r"(?<=[.!?])\s+", re.sub(r"(?m)^\s*[A-Z]:\s*", "", t or "").strip()) if x]


def conducteur(note):
    """Variété de la forme d'un épisode : le moule caché (même ouverture, même chute adressée à l'auditeur,
    source citée à chaque phrase) ne se voit pas mot à mot, il se voit chapitre après chapitre."""
    errs, warns = [], []
    for t in note.get("topics", []):
        cs = t.get("chapters", [])
        manque = [c.get("id") for c in cs if not all(c.get(k) for k in ("forme", "ouverture", "chute"))]
        if manque:
            errs.append(f"{t['id']} : conducteur incomplet (forme, ouverture, chute) pour {', '.join(map(str, manque))}")
        for c in cs:
            for k, ok in (("forme", FORMES), ("ouverture", OUVERTURES), ("chute", CHUTES)):
                if c.get(k) and c[k] not in ok:
                    errs.append(f"{t['id']}/{c.get('id')} : {k} « {c[k]} » inconnue (choisir parmi : {', '.join(sorted(ok))})")
        for a, b in zip(cs, cs[1:]):
            for k in ("ouverture", "chute"):
                if a.get(k) and a.get(k) == b.get(k):
                    errs.append(f"{t['id']} : {a.get('id')} et {b.get('id')} se suivent avec la même {k} (« {a[k]} ») : varier")
        formes = {c.get("forme") for c in cs if c.get("forme")}
        if len(cs) >= 4 and len(formes) < 3:
            errs.append(f"{t['id']} : {len(cs)} chapitres mais seulement {len(formes)} forme(s) : au moins trois formes différentes")
        # chutes adressées à l'auditeur, déclarées ou repérées dans les trois dernières phrases
        adresses = [c.get("id") for c in cs if c.get("chute") == "conseil" or ADRESSE.search(" ".join(phrases(c.get("script"))[-3:]).lower())]
        if len(adresses) > 2:
            errs.append(f"{t['id']} : {len(adresses)} chapitres finissent en s'adressant à l'auditeur ({', '.join(map(str, adresses))}) : deux au plus par épisode")
        for c in cs:   # « selon », « d'après », « rappelle »... : la source se nomme une fois, puis on raconte
            txt = (c.get("script") or "").lower(); n = len(ATTRIB.findall(txt)); mots = len(txt.split())
            if n >= 4 and n > mots / 70:
                warns.append(f"{t['id']}/{c.get('id')} : {n} attributions (selon, d'après, rappelle...) pour {mots} mots : nommer la source une fois, puis raconter ; les réserves vont dans flag")
    return errs, warns


def recent(days=14):
    lim = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    for p in sorted(NOTES.glob("2*.json"), reverse=True):
        if p.stem < lim: continue
        n = json.loads(p.read_text())
        for t, c in chapters(n):
            print(f"{p.stem} [{t['id']}] {c['title']} : {(c.get('summary') or '')[:140]}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["mark"]: mark(a[1])
    elif a[:1] == ["check"]: check(a[1])
    elif a[:1] == ["forme"]: valide(a[1:])
    elif a[:1] == ["recent"]: recent(int(a[a.index("--days") + 1]) if "--days" in a else 14)
    else: print(__doc__)
