#!/usr/bin/env python3
"""Fabrique les épisodes audio (voix neurales Edge TTS + ffmpeg) à partir des notes de veille.

Un épisode = un thème d'une note : intro + un chapitre par info + conclusion.
Sortie par épisode : audio/AAAA-MM-JJ/<thème>.mp3 et .json (durée, chapitres avec temps de début).
Les phrases déjà synthétisées sont réutilisées depuis le cache (clé = voix + débit + texte).
Un échec de synthèse n'arrête pas le déploiement : l'épisode est simplement absent et l'appli le dit.

Usage : python3 build_audio.py --notes app/notes --out app/audio --cache .audio-cache --keep 5
Dépendances : pip install edge-tts ; ffmpeg et ffprobe dans le PATH.
"""
import argparse, asyncio, hashlib, json, re, shutil, subprocess, sys
from pathlib import Path

VOICES = {"travail": "fr-FR-RemyMultilingualNeural", "synth": "fr-FR-VivienneMultilingualNeural"}
DEFAULT_VOICE = "fr-FR-VivienneMultilingualNeural"
RATE = "+4%"
FMT = ["-ar", "24000", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "64k"]

# Mots que la voix lit mal : on écrit comment les prononcer.
PRONOUNCE = [
    (r"\bEH\b", "E H"), (r"\bSDV\b", "S D V"), (r"\bOTA\b", "O T A"), (r"\bHIL\b", "H I L"), (r"\bHMI\b", "H M I"),
    (r"\bCAN\b", "can"), (r"\bGNSS\b", "G N S S"), (r"\bEPO\b", "E P O"), (r"\bCPC\b", "C P C"), (r"\bUE\b", "U E"),
    (r"\bTRL\b", "T R L"), (r"\bBBD\b", "B B D"), (r"\bFM\b", "F M"), (r"\bVCF\b", "V C F"), (r"\bkW\b", "kilowatts"),
    (r"\bkN\b", "kilonewtons"), (r"\bHP\b", "H P"), (r"\bUSB\b", "U S B"), (r"\bLiDAR\b", "lidar"), (r"\bAI\b", "I A"),
    (r"\bIA\b", "I A"), (r"\bISO\b", "I S O"), (r"\bCEN\b", "sène"), (r"\bUSPTO\b", "U S P T O"), (r"\bE02F\b", "E zéro deux F"),
    (r"\bLANDCROS\b", "Landcros"), (r"\bWIXIM\b", "Wixim"), (r"\bXCMG\b", "X C M G"), (r"\bSANY\b", "Sani"), (r"\bCNH\b", "C N H"),
    (r"\bVINCI\b", "Vinci"), (r"\bbauma\b", "baouma"), (r"\bHAWE\b", "Havé"), (r"\bMPE\b", "M P E"), (r"\bADSR\b", "A D S R"),
    (r"\bLFO\b", "L F O"), (r"\bLFOs\b", "L F O"), (r"\bVCA\b", "V C A"), (r"\bVCO\b", "V C O"), (r"\bDX7\b", "D X sept"), (r"\bHD\b", "H D"),
    (r"\bCCS\b", "C C S"), (r"\bZF\b", "Z F"), (r"\bPKI\b", "P K I"), (r"\bUSB-C\b", "U S B C"), (r"\bCV\b", "C V"), (r"\bDSF\b", "D S F"),
    (r"\bAUv3\b", "A U v trois"), (r"\bVLA\b", "V L A"), (r"\bGB\b", "G B"),
    (r"\bF15B\b", "F quinze B"), (r"\bCS-80\b", "C S quatre-vingts"), (r"\bYanmar\b", "Yanmar"),
]


def clean(text):
    t = text.replace("’", "'").replace("—", ":").replace("–", "-").replace(" ", " ")
    for pat, rep in PRONOUNCE:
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


async def synth(text, voice, dest):
    import os
    ca = os.environ.get("EDGE_TTS_CA")  # environnement derrière un proxy TLS : faire confiance à son bundle d'autorité
    if ca:
        import certifi
        certifi.where = lambda: ca
    import edge_tts
    last = None
    for attempt in range(4):
        try:
            tmp = dest.with_suffix(".part")
            await edge_tts.Communicate(text, voice, rate=RATE, proxy=os.environ.get("EDGE_TTS_PROXY")).save(str(tmp))
            tmp.rename(dest)
            return
        except Exception as e:  # réseau, limite, voix indisponible
            last = e
            await asyncio.sleep(3 + 4 * attempt)
    raise RuntimeError(f"synthèse impossible : {last}")


def segments(text, topic, default_voice):
    """Découpe un texte en (phrase, voix). Une émission à deux voix déclare "voices": {"A": voix, "B": voix}
    et écrit ses répliques "A: ..." / "B: ..." (une par ligne)."""
    voices = topic.get("voices")
    if not voices:
        return [(c, default_voice) for c in chunks(clean(text))]
    first, out = next(iter(voices)), []
    for line in text.split("\n"):
        m = re.match(r"^\s*([A-Z]):\s*(.+)$", line)
        spk, body = (m.group(1), m.group(2)) if m and m.group(1) in voices else (first, line)
        if body.strip():
            out += [(c, voices[spk]) for c in chunks(clean(body))]
    return out


def silence(path, seconds):
    if not path.exists():
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds), *FMT, str(path)])
    return path


def sting(path):
    """Petit son d'ouverture : trois notes douces, créé par ffmpeg, aucune licence."""
    if path.exists():
        return path
    fc = ("[0]afade=t=out:st=0.05:d=0.7,volume=0.22[a];[1]afade=t=out:st=0.05:d=0.7,adelay=260|260,volume=0.22[b];"
          "[2]afade=t=out:st=0.05:d=1.1,adelay=520|520,volume=0.22[c];[a][b][c]amix=inputs=3:normalize=0")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=f=392:d=0.8", "-f", "lavfi", "-i", "sine=f=494:d=0.8",
         "-f", "lavfi", "-i", "sine=f=587:d=1.3", "-filter_complex", fc, "-t", "2.0", *FMT, str(path)])
    return path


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


async def build_episode(note, topic, out_dir, cache, work):
    voice = VOICES.get(topic["id"], VOICES.get(topic.get("show", ""), DEFAULT_VOICE))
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
    gap_chunk, gap_chapter = silence(cache / "gap_chunk.mp3", 0.18), silence(cache / "gap_chapter.mp3", 0.9)
    gap_turn = silence(cache / "gap_turn.mp3", 0.34)
    files, chapters, t = [], [], 0.0
    st = sting(cache / "sting.mp3")
    files.append(st); t += duration(st)
    # Les phrases de l'épisode sont synthétisées une à une (parallélisme réglable), puis assemblées dans l'ordre.
    plan = [(pid, title, [(c, v, cache / (hashlib.sha1(f"{v}|{RATE}|{c}".encode()).hexdigest()[:20] + ".mp3")) for c, v in segments(text, topic, voice)]) for pid, title, text in parts]
    import os
    sem = asyncio.Semaphore(int(os.environ.get("EDGE_TTS_CONCURRENCY", "1")))  # le service refuse souvent les requêtes en parallèle
    async def ensure(c, v, f):
        async with sem:
            if not f.exists():
                await synth(c, v, f)
    tasks = [asyncio.ensure_future(ensure(c, v, f)) for _, _, cs in plan for c, v, f in cs]
    try:
        await asyncio.gather(*tasks)
    except BaseException:
        for t in tasks:        # au premier échec définitif on arrête tout : inutile d'insister
            t.cancel()
        raise
    for pid, title, cs in plan:
        seg = []
        for j, (c, v, f) in enumerate(cs):
            seg.append(f)
            if j < len(cs) - 1:
                seg.append(gap_turn if cs[j + 1][1] != v else gap_chunk)   # pause plus longue quand l'autre voix prend la parole
        chap = work / f"{topic['id']}-{pid}.mp3"
        concat(seg, chap, work)
        d = duration(chap)
        chapters.append({"id": pid, "title": title, "start": round(t, 2), "end": round(t + d, 2)})
        files += [chap, gap_chapter]; t += d + duration(gap_chapter)
    raw = work / f"{topic['id']}-raw.mp3"
    concat(files[:-1], raw, work)
    final = out_dir / f"{topic['id']}.mp3"
    run(["ffmpeg", "-y", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", *FMT, str(final)])
    tag_mp3(final, topic, chapters, note.get("date", ""), work)
    meta = {"file": f"{topic['id']}.mp3", "voice": voice, "duration": round(duration(final), 1), "chapters": chapters,
            "bytes": final.stat().st_size}
    (out_dir / f"{topic['id']}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return meta


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--cache", required=True); ap.add_argument("--keep", type=int, default=5)
    ap.add_argument("--only", default="", help="date AAAA-MM-JJ à fabriquer seulement")
    a = ap.parse_args()
    notes, out, cache = Path(a.notes), Path(a.out), Path(a.cache)
    out.mkdir(parents=True, exist_ok=True); cache.mkdir(parents=True, exist_ok=True)
    work = cache / "work"; work.mkdir(exist_ok=True)
    dates = json.loads((notes / "index.json").read_text())["dates"][: a.keep]
    if a.only:
        dates = [d for d in dates if d == a.only]
    index = {}
    for d in dates:
        note = json.loads((notes / f"{d}.json").read_text())
        if note.get("version", 1) < 2:
            continue
        od = out / d; od.mkdir(exist_ok=True)
        for tp in note["topics"]:
            if (od / f"{tp['id']}.json").exists() and not a.only:
                index.setdefault(d, []).append(tp["id"]); continue
            try:
                meta = await build_episode(note, tp, od, cache, work)
                if meta:
                    index.setdefault(d, []).append(tp["id"])
                    print(f"{d} {tp['id']}: {meta['duration']/60:.1f} min, {meta['bytes']/1e6:.1f} Mo, {len(meta['chapters'])} chapitres")
            except Exception as e:
                print(f"{d} {tp['id']}: ÉCHEC {e}", file=sys.stderr)
                if "synthèse impossible" in str(e):   # le service vocal refuse : pas la peine d'essayer les autres émissions
                    print("Service vocal indisponible : épisodes non fabriqués, le site sera publié sans audio.", file=sys.stderr)
                    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
                    return
    for old in out.iterdir():
        if old.is_dir() and old.name not in dates:
            shutil.rmtree(old)
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
