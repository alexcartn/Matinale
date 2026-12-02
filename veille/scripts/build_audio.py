#!/usr/bin/env python3
"""Fabrique les épisodes audio (voix neurales Edge TTS + ffmpeg) à partir des notes de veille.

Un épisode = un thème d'une note : intro + un chapitre par info + conclusion.
Sortie par épisode : audio/AAAA-MM-JJ/<thème>.mp3 et .json (durée, chapitres avec temps de début).
Les phrases déjà synthétisées sont réutilisées depuis le cache (clé = voix + débit + texte).
Un échec de synthèse n'arrête pas le déploiement : l'épisode est simplement absent et l'appli le dit.

Usage : python3 build_audio.py --notes app/notes --out app/audio --cache .audio-cache --keep 10
Dépendances : pip install edge-tts ; ffmpeg et ffprobe dans le PATH.
"""
import argparse, asyncio, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_VOICE = "fr-FR-VivienneMultilingualNeural"
RATE = "+4%"
FMT = ["-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "64k"]



def load_lexicon():
    """Lexique de prononciation modifiable sans toucher au code : veille/config/prononciation.json = [[motif, remplacement], ...]."""
    try:
        return [tuple(x) for x in json.loads((ROOT / "config" / "prononciation.json").read_text())]
    except Exception:
        return []


LEXICON = load_lexicon()

# Réglages du son par émission (veille/config/topics.json, clé emissions.<id>.son : voix, jingle, débit...). Valeurs par défaut :
SON_DEFAUT = {"rate": "+4%", "pitch": "+0Hz", "chunk": 1000, "ambiance": True, "chaine": True, "jingle": "warm"}
CONF = {}


def son_of(topic):
    sid = topic.get("show") or topic["id"]
    return {**SON_DEFAUT, **CONF.get(sid, {}).get("son", {}), **CONF.get(topic["id"], {}).get("son", {})}


def clean(text):
    t = text.replace("\u2019", "'").replace("\u2014", ":").replace("\u2013", "-").replace("\u00a0", " ")
    t = re.sub(r"\s*\(([^)]{1,80})\)", r", \1,", t)   # une parenthèse devient une incise : la voix lit mieux
    for pat, rep in LEXICON:
        t = re.sub(pat, rep, t)
    return re.sub(r"[ \t]+", " ", t).strip()


def chunks(text, limit=700):
    sents = re.split(r"(?<=[.!?:])\s+", text.strip())
    out, cur = [], ""
    for s in sents:
        if cur and len(cur) + len(s) + 1 > limit:
            out.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        out.append(cur)
    return out


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                       capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


STATE = {"serie": False, "hors_service": False, "fin": None}   # fin : heure limite (time.monotonic) après laquelle on ne synthétise plus
SERIE = None
PAR_PHRASE = 60   # secondes maximum pour une phrase : sans cette limite, une connexion qui ne répond pas bloquait tout le déploiement


class BudgetDepasse(Exception):
    """Le temps imparti est écoulé : on s'arrête proprement, les phrases déjà faites restent au cache pour la reprise."""
UTILISES = set()   # phrases du cache servies pendant ce passage : les autres sont supprimées à la fin


class PhraseManquante(Exception):
    """Le service vocal est hors service et la phrase n'est pas en cache : l'épisode est sauté, pas les suivants."""


async def synth(text, voice, dest, rate="+4%", pitch="+0Hz"):
    ca = os.environ.get("EDGE_TTS_CA")  # environnement derrière un proxy TLS : faire confiance à son bundle d'autorité
    if ca:
        import certifi
        certifi.where = lambda: ca
    import edge_tts
    last = None
    for attempt in range(4):
        if STATE["fin"] and time.monotonic() > STATE["fin"]:
            raise BudgetDepasse()
        try:
            tmp = dest.with_suffix(".part")
            await asyncio.wait_for(
                edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, proxy=os.environ.get("EDGE_TTS_PROXY")).save(str(tmp)),
                PAR_PHRASE)
            tmp.rename(dest)
            return
        except Exception as e:  # réseau, limite, voix indisponible, délai dépassé
            last = e
            STATE["serie"] = True   # le service refuse : les prochaines phrases passent une par une
            await asyncio.sleep(3 + 4 * attempt)
    STATE["hors_service"] = True   # plus aucune synthèse pendant ce passage : on se contente du cache
    raise RuntimeError(f"synthèse impossible : {last}")


def segments(text, topic, default_voice, limit=1000):
    """Découpe un texte en (phrase, voix). Une émission à deux voix déclare "voices": {"A": voix, "B": voix}
    et écrit ses répliques "A: ..." / "B: ..." (une par ligne)."""
    voices = topic.get("voices")
    if not voices:
        return [(c, default_voice) for c in chunks(clean(text), limit)]
    first, out = next(iter(voices)), []
    for line in text.split("\n"):
        m = re.match(r"^\s*([A-Z]):\s*(.+)$", line)
        spk, body = (m.group(1), m.group(2)) if m and m.group(1) in voices else (first, line)
        if body.strip():
            out += [(c, voices[spk]) for c in chunks(clean(body), limit)]
    return out


def silence(path, seconds):
    if not path.exists():
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds), *FMT, str(path)])
    return path


def sting(path):
    """Ancien son d'ouverture, très simple : sert de secours si le jingle ne se fabrique pas."""
    if path.exists():
        return path
    fc = ("[0]afade=t=out:st=0.05:d=0.7,volume=0.22[a];[1]afade=t=out:st=0.05:d=0.7,adelay=260|260,volume=0.22[b];"
          "[2]afade=t=out:st=0.05:d=1.1,adelay=520|520,volume=0.22[c];[a][b][c]amix=inputs=3:normalize=0")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=392:d=0.8", "-f", "lavfi", "-i", "sine=f=494:d=0.8",
         "-f", "lavfi", "-i", "sine=f=587:d=1.3", "-filter_complex", fc, "-t", "2.0", *FMT, str(path)])
    return path


def jingle(cache, kind):
    """Jingle d'ouverture de l'émission, synthétisé par ffmpeg (aucune licence) : warm = accord ambre, electro = arpège synthé, tech = pulsations, sport = grosse caisse et accord montant, livre = arpège pincé."""
    path = cache / f"jingle-{kind}-v2.mp3"
    if path.exists():
        return path
    sw = lambda f, d: f"sine=f={f}:d={d}"
    saw = lambda f, d: f"aevalsrc=0.30*(2*mod(t*{f}\\,1)-1):d={d}:s=24000"
    if kind == "electro":
        ins = [saw(220, 3.4), saw(277.18, 3.2), saw(329.63, 3.0), saw(440, 2.8), sw(55, 3.6)]
        fc = ("[0]lowpass=f=2200,afade=t=out:st=0.05:d=0.6[a];[1]lowpass=f=2200,adelay=200|200,afade=t=out:st=0.25:d=0.6[b];"
              "[2]lowpass=f=2200,adelay=400|400,afade=t=out:st=0.45:d=0.7[c];[3]lowpass=f=2600,adelay=600|600,afade=t=out:st=0.7:d=2.0[d];"
              "[4]afade=t=in:d=0.3,afade=t=out:st=1.6:d=1.8[e];[a][b][c][d][e]amix=inputs=5:normalize=0,aecho=0.7:0.5:120|240:0.35|0.2,volume=1.1")
    elif kind == "livre":   # arpège pincé, lent et doux, comme une page qu'on tourne
        pluck = lambda f, ms: f"aevalsrc=0.5*sin(2*PI*{f}*t)*exp(-3.2*t):d=3.2:s=24000"
        ins = [pluck(196, 0), pluck(293.66, 0), pluck(392, 0), pluck(493.88, 0), sw(98, 3.6)]
        fc = ("[0]afade=t=out:st=1.6:d=1.6[a];[1]adelay=380|380,afade=t=out:st=1.6:d=1.4[b];[2]adelay=760|760,afade=t=out:st=1.5:d=1.3[c];"
              "[3]adelay=1140|1140,afade=t=out:st=1.4:d=1.5[d];[4]afade=t=in:d=0.8,afade=t=out:st=1.6:d=1.8,volume=0.5[e];"
              "[a][b][c][d][e]amix=inputs=5:normalize=0,aecho=0.8:0.6:140|280:0.3|0.15,lowpass=f=3500,volume=1.0")
    elif kind == "sport":   # pulsation de grosse caisse à 120 bpm et accord qui monte : énergie, sans musique sous licence
        kick = "aevalsrc=0.9*sin(2*PI*(48+90*exp(-30*mod(t\\,0.5)))*mod(t\\,0.5))*exp(-9*mod(t\\,0.5)):d=3.4:s=24000"
        ins = [kick, sw(293.66, 3.0), sw(440, 2.8), sw(587.33, 2.6)]
        fc = ("[0]afade=t=out:st=2.2:d=1.2,volume=0.9[k];[1]adelay=500|500,afade=t=in:d=0.4,afade=t=out:st=1.4:d=1.6,volume=0.35[a];"
              "[2]adelay=1000|1000,afade=t=in:d=0.3,afade=t=out:st=1.4:d=1.4,volume=0.3[b];[3]adelay=1500|1500,afade=t=in:d=0.2,afade=t=out:st=1.2:d=1.4,volume=0.28[c];"
              "[k][a][b][c]amix=inputs=4:normalize=0,aecho=0.7:0.4:120:0.2,highpass=f=35,volume=1.6")
    elif kind == "tech":
        ins = [sw(330, 3.4), sw(495, 3.2), sw(82.41, 3.6)]
        fc = ("[0]tremolo=f=8:d=0.9,afade=t=out:st=1.2:d=2.0[a];[1]adelay=250|250,tremolo=f=8:d=0.9,afade=t=out:st=1.4:d=1.8[b];"
              "[2]afade=t=in:d=0.4,afade=t=out:st=1.8:d=1.8[c];[a][b][c]amix=inputs=3:normalize=0,aecho=0.7:0.5:90|180:0.35|0.2,highpass=f=60,volume=2.2")
    else:  # warm
        ins = [sw(220, 3.6), sw(329.63, 3.4), sw(440, 3.2), sw(554.37, 3.0), sw(110, 3.6)]
        fc = ("[0]afade=t=in:d=0.04,afade=t=out:st=0.3:d=3.2[a];[1]adelay=240|240,afade=t=out:st=0.6:d=2.8[b];"
              "[2]adelay=480|480,afade=t=out:st=0.9:d=2.4[c];[3]adelay=720|720,afade=t=out:st=1.2:d=1.8[d];"
              "[4]afade=t=in:d=0.6,afade=t=out:st=1.5:d=2.0[e];[a][b][c][d][e]amix=inputs=5:normalize=0,aecho=0.8:0.6:80|160:0.3|0.18,lowpass=f=4500,volume=1.0")
    cmd = ["ffmpeg", "-y"]
    for i in ins:
        cmd += ["-f", "lavfi", "-i", i]
    run(cmd + ["-filter_complex", fc, "-t", "3.4", *FMT, str(path)])
    return path


def transition(cache):
    """Petit souffle entre deux chapitres (bruit rose filtré et note brève), 1 seconde."""
    path = cache / "transition-v1.mp3"
    if not path.exists():
        fc = ("[0]highpass=f=500,lowpass=f=3800,afade=t=in:d=0.35,afade=t=out:st=0.45:d=0.45,volume=0.8[n];"
              "[1]afade=t=out:st=0.02:d=0.1,adelay=330|330,volume=1.5[b];[n][b]amix=inputs=2:normalize=0")
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anoisesrc=d=0.9:c=pink:a=0.5:r=24000", "-f", "lavfi", "-i", "sine=f=740:d=0.12",
             "-filter_complex", fc, "-t", "1.0", *FMT, str(path)])
    return path


def with_bed(chap, work, name):
    """Lit sonore très discret (accord grave) sous l'ouverture ou la conclusion."""
    d = duration(chap)
    pad, out = work / f"{name}-pad.mp3", work / f"{name}-bed.mp3"
    fc = (f"[0][1][2]amix=inputs=3:normalize=0,tremolo=f=0.25:d=0.4,lowpass=f=900,afade=t=in:d=1.2,afade=t=out:st={max(d - 2.5, 0.5):.2f}:d=2.4,volume=0.6")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=f=110:d={d + 1:.2f}", "-f", "lavfi", "-i", f"sine=f=164.81:d={d + 1:.2f}",
         "-f", "lavfi", "-i", f"sine=f=220:d={d + 1:.2f}", "-filter_complex", fc, *FMT, str(pad)])
    run(["ffmpeg", "-y", "-i", str(chap), "-i", str(pad), "-filter_complex",
         "[1:a]volume=0.10[b];[0:a][b]amix=inputs=2:duration=first:dropout_transition=0:normalize=0", *FMT, str(out)])
    return out


# Chaîne "voix de radio", douce : filtre grave, un peu de chaleur et de présence, compression légère, atténuation des sifflantes.
CHAINE = "highpass=f=70,equalizer=f=200:t=q:w=1:g=1.5,equalizer=f=3000:t=q:w=1:g=1.5,acompressor=threshold=0.1:ratio=2.5:attack=15:release=250:makeup=1.5,deesser=i=0.3"
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"


def _esc(t):
    return re.sub(r"([=;#\\\n])", r"\\\1", str(t))


def tag_mp3(final, topic, chapters, date, work):
    """Écrit titre, auteur et chapitres (ID3 CHAP) dans le mp3 : les applis de podcasts les affichent."""
    total = duration(final)
    lines = [";FFMETADATA1", f"title={_esc(topic.get('title', ''))} {date}", "artist=Matinale", f"album={_esc(topic.get('title', 'Matinale'))}", f"date={date[:4]}"]
    for i, c in enumerate(chapters):
        start = 0 if i == 0 else int(c["start"] * 1000)
        end = int(total * 1000) if i == len(chapters) - 1 else int(chapters[i + 1]["start"] * 1000)
        lines += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={start}", f"END={max(end, start + 1)}", f"title={_esc(c['title'])}"]
    meta = work / f"{topic['id']}-meta.txt"; meta.write_text("\n".join(lines) + "\n")
    tmp = final.with_suffix(".tagged.mp3")
    run(["ffmpeg", "-y", "-i", str(final), "-i", str(meta), "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1", "-c", "copy", "-id3v2_version", "3", "-write_id3v1", "0", str(tmp)])
    tmp.replace(final)
    # chapitres au format Podcasting 2.0 (lus par Pocket Casts, Podcast Addict, Fountain...)
    pc = {"version": "1.2.0", "title": topic.get("title", ""), "chapters": []}
    for i, c in enumerate(chapters):
        ch = {"startTime": 0 if i == 0 else round(c["start"], 1), "title": c["title"]}
        src = next((x.get("sources") for x in topic.get("chapters", []) if x.get("id") == c["id"] and x.get("sources")), None)
        if src: ch["url"] = src[0]["url"]
        pc["chapters"].append(ch)
    (final.parent / f"{topic['id']}.chapters.json").write_text(json.dumps(pc, ensure_ascii=False, indent=1))


def concat(files, dest, work):
    lst = work / (dest.stem + ".txt")
    lst.write_text("".join(f"file '{Path(f).resolve()}'\n" for f in files))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dest)])


BACKCHANNEL = re.compile(r"^(ah|oh|mm+|hum|exact|voilà|ok|oui|ouais|carrément|évidemment|clairement|bien sûr|d'accord|aïe|classique|logique|forcément|tout à fait|absolument)\b", re.I)
SILENCES = [0.10, 0.14, 0.18, 0.22, 0.26, 0.30]


def dlines(text, topic):
    """Répliques d'une émission à deux voix : [{spk, v, t}]. Une réplique = une ligne "A: ..." ou "B: ..."."""
    voices = topic["voices"]; first = next(iter(voices)); out = []
    for line in text.split("\n"):
        m = re.match(r"^\s*([A-Z]):\s*(.+)$", line)
        spk, body = (m.group(1), m.group(2)) if m and m.group(1) in voices else (first, line)
        if body.strip():
            out.append({"spk": spk, "v": voices[spk], "t": body.strip()})
    return out


def prosody(t, son):
    """Légère variation de débit et de hauteur d'une réplique à l'autre (déterministe), réactions brèves un peu plus vives."""
    h = int(hashlib.sha1(t.encode()).hexdigest()[:6], 16)
    base = int(son["rate"].replace("%", "").replace("+", "") or 0)
    r = base + (h % 7) - 3 + (4 if len(t.split()) <= 4 else 0)
    return f"{r:+d}%", f"{(h >> 3) % 5 - 2:+d}Hz"


def overlay(a, b, work, name):
    """Pose la réaction b sur la fin de la réplique a (chevauchement, comme dans une vraie conversation)."""
    da = duration(a); off = int(max(da - 0.30, da * 0.6) * 1000)
    out = work / f"{name}.mp3"
    run(["ffmpeg", "-y", "-i", str(a), "-i", str(b), "-filter_complex",
         f"[1:a]adelay={off}|{off},volume=0.9[b];[0:a][b]amix=inputs=2:duration=longest:dropout_transition=0:normalize=0", *FMT, str(out)])
    return out


def gap_after(text, cache):
    """Pause après une réplique : courte après une question ou une réponse brève, variable sinon."""
    h = int(hashlib.sha1(text.encode()).hexdigest()[:6], 16)
    if text.rstrip().endswith("?"): want = 0.14
    elif len(text.split()) <= 5: want = 0.10
    else: want = 0.19 + ((h % 5) - 2) * 0.025
    d = min(SILENCES, key=lambda x: abs(x - want))
    return silence(cache / f"gap_{int(d * 100)}.mp3", d)


async def build_episode(note, topic, out_dir, cache, work):
    son = son_of(topic)
    voice = son.get("voix") or DEFAULT_VOICE   # emissions.<id>.son.voix dans topics.json
    parts = []  # (id, titre, texte)
    if topic.get("intro"):
        parts.append(("intro", "Introduction", topic["intro"]))
    for i, ch in enumerate(topic.get("chapters", [])):
        if ch.get("script"):
            parts.append((ch.get("id") or f"c{i+1}", ch["title"], ch["script"]))
    if topic.get("outro"):
        parts.append(("outro", "Pour finir", topic["outro"]))
    if not parts:
        return None
    dialogue = bool(topic.get("voices"))
    gap_chunk, gap_chapter = silence(cache / "gap_chunk.mp3", 0.18), silence(cache / "gap_chapter.mp3", 0.9)
    gap_turn = silence(cache / "gap_turn.mp3", 0.34)
    if son["ambiance"]:
        try:
            gap_chapter = transition(cache)
        except Exception:
            pass
    files, chapters, t = [], [], 0.0
    try:
        st = jingle(cache, son["jingle"]) if son["ambiance"] else sting(cache / "sting.mp3")
    except Exception:
        st = sting(cache / "sting.mp3")
    files.append(st); t += duration(st)
    rate0, pitch0 = son["rate"], son["pitch"]
    key = lambda v, r, p, c: cache / (hashlib.sha1(f"{v}|{r}|{p}|{c}".encode()).hexdigest()[:20] + ".mp3")
    # plan : pour chaque partie, soit une liste de phrases (monologue), soit des répliques avec leurs phrases (dialogue)
    plan = []
    for pid, title, text in parts:
        if dialogue:
            lines = []
            for L in dlines(text, topic):
                r, p = prosody(L["t"], son)
                L["chunks"] = [(c, L["v"], key(L["v"], r, p, c), r, p) for c in chunks(clean(L["t"]), son["chunk"])]
                lines.append(L)
            plan.append((pid, title, "dlg", lines))
        else:
            plan.append((pid, title, "mono", [(c, v, key(v, rate0, pitch0, c), rate0, pitch0) for c, v in segments(text, topic, voice, son["chunk"])]))
    all_chunks = [x for _, _, k, d in plan for x in ([y for L in d for y in L["chunks"]] if k == "dlg" else d)]
    UTILISES.update(x[2].name for x in all_chunks)
    global SERIE
    SERIE = asyncio.Lock()
    sem = asyncio.Semaphore(int(os.environ.get("EDGE_TTS_CONCURRENCY", "1")))  # parallèle seulement si demandé ; repli automatique en série
    async def ensure(c, v, f, r, p):
        async with sem:
            if f.exists():
                return
            if STATE["hors_service"]:
                raise PhraseManquante(c[:60])
            if STATE["serie"]:
                async with SERIE:
                    if not f.exists():
                        await synth(c, v, f, r, p)
            else:
                await synth(c, v, f, r, p)
    tasks = [asyncio.ensure_future(ensure(*x)) for x in all_chunks]
    try:
        await asyncio.gather(*tasks)
    except BaseException:
        for tk in tasks:        # au premier échec définitif on arrête tout : inutile d'insister
            tk.cancel()
        raise
    for pid, title, kind, data in plan:
        chap = work / f"{topic['id']}-{pid}.mp3"
        if kind == "mono":
            seg = []
            for j, (c, v, f, r, p) in enumerate(data):
                seg.append(f)
                if j < len(data) - 1:
                    seg.append(gap_turn if data[j + 1][1] != v else gap_chunk)
            concat(seg, chap, work)
        else:
            items = []   # répliques assemblées ; une courte réaction de l'autre voix est posée sur la fin de la précédente
            for n, L in enumerate(data):
                seg = []
                for j, (c, v, f, r, p) in enumerate(L["chunks"]):
                    seg.append(f)
                    if j < len(L["chunks"]) - 1:
                        seg.append(gap_chunk)
                lf = work / f"{topic['id']}-{pid}-L{n}.mp3"
                concat(seg, lf, work)
                if items and items[-1]["spk"] != L["spk"] and BACKCHANNEL.match(L["t"]) and len(L["t"].split()) <= 4 and not L["t"].rstrip().endswith("?"):
                    items[-1]["file"] = overlay(items[-1]["file"], lf, work, f"{topic['id']}-{pid}-O{n}")
                    continue
                items.append({"file": lf, "spk": L["spk"], "t": L["t"]})
            seg = []
            for k, it in enumerate(items):
                seg.append(it["file"])
                if k < len(items) - 1:
                    seg.append(gap_after(it["t"], cache))
            concat(seg, chap, work)
        if son["ambiance"] and pid in ("intro", "outro"):
            try:
                chap = with_bed(chap, work, f"{topic['id']}-{pid}")
            except Exception:
                pass
        d = duration(chap)
        chapters.append({"id": pid, "title": title, "start": round(t, 2), "end": round(t + d, 2)})
        files += [chap, gap_chapter]; t += d + duration(gap_chapter)
    raw = work / f"{topic['id']}-raw.mp3"
    concat(files[:-1], raw, work)
    final = out_dir / f"{topic['id']}.mp3"
    try:
        run(["ffmpeg", "-y", "-i", str(raw), "-af", (CHAINE + "," if son["chaine"] else "") + LOUDNORM, *FMT, str(final)])
    except Exception:   # filtre indisponible dans cette version de ffmpeg : normalisation seule
        run(["ffmpeg", "-y", "-i", str(raw), "-af", LOUDNORM, *FMT, str(final)])
    tag_mp3(final, topic, chapters, note.get("date", ""), work)
    meta = {"file": f"{topic['id']}.mp3", "voice": voice, "duration": round(duration(final), 1), "chapters": chapters,
            "bytes": final.stat().st_size}
    (out_dir / f"{topic['id']}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    for x in all_chunks:   # l'épisode est fait et conservé : ses phrases ne servent plus, le cache ne grossit pas
        x[2].unlink(missing_ok=True)
    return meta


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--cache", required=True); ap.add_argument("--keep", type=int, default=10)
    ap.add_argument("--only", default="", help="date AAAA-MM-JJ à fabriquer seulement")
    ap.add_argument("--budget", type=int, default=0, help="secondes avant arrêt propre (0 = sans limite) ; la reprise se fait au passage suivant")
    ap.add_argument("--config", default=str(ROOT / "config" / "topics.json"))
    a = ap.parse_args()
    try:
        CONF.update(json.loads(Path(a.config).read_text()).get("emissions", {}))
    except Exception:
        pass
    notes, out, cache = Path(a.notes), Path(a.out), Path(a.cache)
    out.mkdir(parents=True, exist_ok=True); cache.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="matinale-audio-"))   # fichiers intermédiaires hors du cache : ils ne sont jamais sauvegardés
    shutil.rmtree(cache / "work", ignore_errors=True)            # ancien emplacement, gonflait le cache
    complet, deja_faits = True, False
    dates = json.loads((notes / "index.json").read_text())["dates"][: a.keep]
    if a.only:
        dates = [d for d in dates if d == a.only]
    index = {}
    if a.budget:
        STATE["fin"] = time.monotonic() + a.budget
    t0 = time.monotonic()
    def ecrire_index():   # écrit après chaque épisode, d'après les fichiers présents : un arrêt brutal ne laisse plus l'appli sans audio
        res = {}
        for d in dates:
            ids = sorted(f.stem for f in (out / d).glob("*.json") if (out / d / f"{f.stem}.mp3").exists()) if (out / d).is_dir() else []
            if ids:
                res[d] = ids
        (out / "index.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    ecrire_index()
    stop = False
    for d in dates:
        if stop:
            break
        note = json.loads((notes / f"{d}.json").read_text())
        if note.get("version", 1) < 2:
            continue
        od = out / d; od.mkdir(exist_ok=True)
        for tp in note["topics"]:
            if (od / f"{tp['id']}.json").exists() and not a.only:
                deja_faits = True   # épisode déjà là (passage local) : ses phrases ne sont pas recensées, pas de ménage
                index.setdefault(d, []).append(tp["id"]); continue
            try:
                t1 = time.monotonic()
                meta = await build_episode(note, tp, od, cache, work)
                if meta:
                    index.setdefault(d, []).append(tp["id"])
                    ecrire_index()
                    print(f"{d} {tp['id']}: {meta['duration']/60:.1f} min, {meta['bytes']/1e6:.1f} Mo, {len(meta['chapters'])} chapitres, fabriqué en {(time.monotonic()-t1)/60:.1f} min (total {(time.monotonic()-t0)/60:.1f})", flush=True)
            except BudgetDepasse:
                complet = False; stop = True
                print(f"{d} {tp['id']}: temps imparti écoulé, arrêt propre ; la suite reprend au prochain passage (phrases gardées au cache)", file=sys.stderr, flush=True)
                break
            except PhraseManquante:
                complet = False
                print(f"{d} {tp['id']}: sauté, service vocal indisponible et phrases absentes du cache", file=sys.stderr)
            except Exception as e:
                complet = False
                print(f"{d} {tp['id']}: ÉCHEC {e}", file=sys.stderr)
                if STATE["hors_service"]:   # les épisodes suivants seront fabriqués avec le cache seul, s'il suffit
                    print("Service vocal indisponible : les autres épisodes sont fabriqués depuis le cache quand c'est possible.", file=sys.stderr)
    for old in out.iterdir():
        if old.is_dir() and old.name not in dates:
            shutil.rmtree(old)
    ecrire_index()
    shutil.rmtree(work, ignore_errors=True)
    # Ménage : sans lui, le cache garde toutes les phrases depuis le début et finit par saturer.
    # Seulement après un passage complet : sinon on pourrait jeter des phrases dont un épisode raté aura besoin.
    if complet and not deja_faits and not a.only:
        phrase = re.compile(r"^[0-9a-f]{20}\.mp3$")
        vieilles = [f for f in cache.iterdir() if phrase.match(f.name) and f.name not in UTILISES]
        for f in vieilles:
            f.unlink()
        print(f"cache : {len(UTILISES)} phrases gardées, {len(vieilles)} supprimées")


if __name__ == "__main__":
    asyncio.run(main())
