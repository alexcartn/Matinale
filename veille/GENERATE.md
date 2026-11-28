# Génération de la veille de Matinale

Sortie : une note `app/notes/AAAA-MM-JJ.json` (schéma v2 ci-dessous). Au déploiement, le workflow transforme chaque thème en épisode audio (voix neurale, chapitres) et publie l'appli. Les thèmes de la note sont des "émissions" : `travail` (axes industriels) et `synth` (synthé modulaire et musique électronique).

## Règles

1. Le dépôt et l'appli sont publics : aucune information interne, aucun nom de projet ou de collègue, ni dans les requêtes ni dans la note. Les "Et nous ?" restent génériques et ne révèlent aucun état d'avancement interne.
2. Fenêtre : 48 h en régime normal, 7 jours pour un premier remplissage. Une info plus ancienne n'est acceptée que si elle est importante et jamais remontée : "rattrapage" dans le kicker.
3. Ne jamais citer ce qui n'a pas été lu. Un site bloqué (403, vérification anti-robot) donne un titre seulement : l'écrire dans le script ("je n'ai que le titre") et dans `flag`.
4. Ne rien répéter : lire les 4 dernières notes avant d'écrire. Évolution notable : "suite".
5. Chaque info : Pertinence x Impact x Urgence (1 à 5), TRL si pertinent, fait vérifié / annonce / rumeur. Le meilleur score ouvre l'émission.
6. Jamais de lien, chiffre, date ou citation inventés. Chaque lien de `sources` vient d'un fichier de collecte ou d'un numéro de brevet réel. Tout est reformulé.
7. Dire ce qui n'a rien donné (axes vides, sources bloquées) dans l'outro.

## Étapes

1. Installer : `pip install trafilatura googlenewsdecoder edge-tts`.
2. Collecter : `python3 veille/scripts/harvest.py --days 2 --out /tmp/harvest` (7 pour un remplissage). Le script lit `config/topics.json`, interroge flux RSS directs, Bing News, Google News et arXiv, filtre par vocabulaire du métier, retire les promos pour le thème synth, et extrait le texte complet quand le site l'autorise (balise `content:encoded` en RSS, `content` en Atom). Il liste les sites bloqués (`blocked`) et les flux illisibles (`flux_en_panne`) : les citer dans l'outro. Un article retenu par un thème n'est pas repris par un autre.
3. Compléter : les articles prometteurs sans texte (liens Google News, sites bloqués) se lisent avec `googlenewsdecoder` puis `curl` + `trafilatura` ; sinon le titre seul.
4. Brevets (thème travail) : outil `search_patents`, provider `epo_ops`, CQL, requêtes de `topics.json` avec `{debut}` et `{fin}` au format AAAAMMJJ. Limite EPO : 5 recherches par minute, espacer les appels (les outils de lecture, `get_abstract`, `get_claims`, `get_bibliography`, ne sont pas limités). Lire abstract et revendications des 3 à 5 plus pertinents, vérifier le déposant avec `get_bibliography`. La base européenne se remplit avec du retard : élargir à 14 jours si la fenêtre courte est vide. Les dépôts américains exigent une clé USPTO : le dire.
5. Rédiger la note, puis valider le JSON avec un parseur.
6. Publier : commit et push direct sur `main`, uniquement dans `veille/app/notes/`. Le workflow fabrique l'audio et déploie.

## Émission tech (à deux voix)

Troisième émission, `tech`, dans l'esprit de Tech Café, Underscore_, Darknet Diaries, The Vergecast et Hard Fork : deux animateurs qui discutent, avec de la complicité, de l'humour léger et des avis assumés, plus un gros sujet raconté comme une histoire.
- Forme : ouverture, 3 à 5 actualités commentées (cybersécurité et incidents, IA, régulation du numérique, puces et infrastructure, logiciel libre, vie privée), UN sujet de la semaine raconté en récit (chronologie, tension, rebondissements, ce qu'on ignore), brèves, conclusion. 15 à 30 minutes.
- Écriture : le thème déclare `"hosts": {"A": "Lia", "B": "Hugo"}` et `"voices": {"A": voix, "B": voix}` ; `intro`, `outro` et chaque `script` sont des répliques, une par ligne, préfixées `A:` ou `B:`. Répliques courtes, pas de monologue de plus de 120 mots, une idée par réplique, questions et relances.
- Honnêteté : les animateurs sont des voix de synthèse et le disent à l'ouverture. Tout fait vient d'un texte lu. Jamais de scène, de dialogue, de personnage, de chiffre ou de citation inventés pour faire plus vivant. Les opinions sont étiquetées ("mon avis", "c'est un avis") et distinguées des faits. Les incertitudes et les sources anonymes sont dites. Un article non lu en entier est signalé.
- Sources : voir `topics.json` (flux francophones et anglophones à texte complet de préférence : Next, Korben, MIT Technology Review, 404 Media, Ars Technica, Krebs ; titres seulement pour les autres).

## Non-répétition (filet automatique)

La mémoire du déjà traité est `veille/data/vu.json` (adresses canoniques et titres des chapitres, 120 jours).
1. Avant d'écrire : `python3 veille/scripts/vu.py recent --days 14` et relire la liste : ne pas raconter à nouveau un événement déjà couvert, même vu par un autre média ou avec d'autres mots.
2. `harvest.py` écarte tout article dont l'adresse a déjà été traitée et signale (`deja_vu_titre`) ceux dont le titre ressemble à un chapitre passé. Un tel article ne revient que s'il apporte des faits nouveaux et importants : le dire dans le kicker avec le mot "suite" et résumer seulement ce qui change.
3. Après avoir écrit la note : `python3 veille/scripts/vu.py check veille/app/notes/AAAA-MM-JJ.json`. Une erreur (adresse déjà traitée, titre quasi identique sans "suite", champ manquant, tiret cadratin, gras) bloque la publication : corriger, puis relancer.
4. Une fois la note valide : `python3 veille/scripts/vu.py mark veille/app/notes/AAAA-MM-JJ.json`, et pousser `veille/data/vu.json` avec la note.
Garantie : une même adresse n'est jamais reprise. Limite : le même événement raconté ailleurs avec d'autres mots ne se détecte que par la relecture de l'étape 1.

## Retours d'Alexandre (pouces dans l'appli)

Dans le lecteur, chaque chapitre a "Plus de ça" et "Moins". Les retours restent sur le téléphone jusqu'à ce qu'Alexandre touche "Envoyer mes retours" (réglages) : l'appli ouvre alors une demande GitHub (issue) intitulée "Retours AAAA-MM-JJ", étiquette `retours`, avec un bloc JSON de lignes `{d, s, c, t, k, u, v}` : date, émission, chapitre, titre, rubrique, domaines des sources, `v` = 1 (plus de ça) ou -1 (moins).

Au début de chaque passage :
1. Lister les issues ouvertes dont le titre commence par "Retours", lire le JSON, fusionner dans `veille/config/preferences.json` (clé `signaux`, dédupliquer sur d+s+c, garder les 300 derniers), puis commenter "Pris en compte" et fermer l'issue. Aucun retour : ne rien changer.
2. Réécrire `tendances` (3 à 10 phrases en langage naturel) : sujets, acteurs, formats et sources qu'il aime ou aime moins.
3. S'en servir pour choisir et doser : plus de place et de profondeur pour ce qu'il aime, moins (jamais zéro) pour ce qu'il aime moins. Ne jamais écarter une échéance réglementaire ou un point de sécurité important. Ne pas citer les retours dans l'épisode.
4. Pousser `veille/config/preferences.json` avec la note (même commit).

## Profondeur attendue

Un chapitre n'est pas un résumé de titre : il donne le contexte, les chiffres lus, les citations reformulées, ce qui est confirmé, ce qui ne l'est pas, puis "Et nous ?" (travail) ou "À écouter" / "À surveiller" (synth). Viser 350 à 500 mots parlés par chapitre important, 8 à 12 chapitres par émission, soit 25 à 45 minutes. Ne jamais remplir avec de l'info faible : raccourcir plutôt.

## Schéma de la note (v2)

```
{ "version": 2, "date": "AAAA-MM-JJ",
  "topics": [ { "id": "travail", "show": "travail", "title": "Travail", "tagline": "phrase d'accroche",
      "intro": "texte parlé", "outro": "texte parlé",   // émission tech : + "hosts" et "voices", répliques "A: ..." / "B: ..."
      "chapters": [ { "id": "cat", "title": "court", "kicker": "Axe · statut", "summary": "affiché",
         "script": "texte parlé", "flag": "ce qui est à vérifier, sinon vide",
         "sources": [ { "label": "Média", "url": "https://..." } ] } ] } ] }
```

## Texte parlé

Voix orale, phrases courtes, pas de listes, pas de tirets cadratins. Les nombres s'écrivent en toutes lettres quand ils sont courts ou ambigus. Les sigles que la voix lit mal sont corrigés dans `scripts/build_audio.py` (liste PRONOUNCE) : l'ajouter si besoin. Les "Et nous ?" ne disent rien de ce que fait le service.

## Flux podcast (RSS)

`veille/scripts/build_feed.py` (lancé par le workflow après l'audio) fabrique `feeds/<émission>.xml` et `feeds/matinale.xml` (toutes les émissions) avec, pour chaque épisode : titre daté, notes (chapitres, résumés, sources), mp3 en pièce jointe, durée, chapitres (ID3 dans le mp3 et fichier Podcasting 2.0 `audio/AAAA-MM-JJ/<émission>.chapters.json`), pochette (`covers/<émission>.png`), transcript WebVTT daté phrase par phrase avec le nom des animateurs (`audio/AAAA-MM-JJ/<émission>.vtt`, balise `podcast:transcript`), animateurs (`podcast:person`) et, dans les notes, ce qui reste à vérifier (`flag`). Les titres et descriptions des émissions sont dans `topics.json` (clé `emissions`) : y ajouter toute nouvelle émission. Les flux sont publics (adresse non secrète). Pour s'abonner : Réglages de l'appli, ou ajouter l'adresse du flux dans Apple Podcasts, Overcast, Pocket Casts (CarPlay lit les abonnements d'Apple Podcasts).

## Écrire pour l'oreille

Le texte est lu par une voix de synthèse : c'est lui, plus que le moteur, qui fait que ça sonne naturel.
- Phrases courtes : en moyenne une quinzaine de mots, jamais plus de 35 (le contrôle `vu.py check` avertit). Une idée par phrase. Une énumération longue se découpe en deux ou trois phrases.
- La ponctuation règle les pauses : le point pour une vraie pause, la virgule pour une respiration, les deux-points pour annoncer. Pas de parenthèses (elles sont transformées en incises), pas de points de suspension, pas de tirets cadratins, pas de listes à puces.
- Verbes d'action, sujet en début de phrase, chiffres un à la fois. Les nombres courts s'écrivent en lettres ; un chiffre difficile est reformulé ("environ vingt pour cent").
- Varier le rythme : une phrase courte après une longue, une question, une relance. Dans les dialogues, répliques brèves et réactions ("Ah.", "Attends.", "Exact.").
- Les sigles, noms de marques et mots anglais mal lus sont ajoutés au lexique `veille/config/prononciation.json` (liste `[motif, remplacement]`) : pas besoin de toucher au code.

## Son et ambiance

Réglages dans `veille/config/topics.json`, clé `emissions.<id>.son` : `rate` (débit, par exemple "+4%"), `pitch` ("+0Hz"), `chunk` (taille des blocs synthétisés, plus grand = intonation plus continue), `ambiance` (jingle d'ouverture propre à l'émission, souffle entre les chapitres, lit sonore très discret sous l'ouverture et la conclusion), `chaine` (traitement "voix de radio" : filtre grave, chaleur et présence légères, compression douce, atténuation des sifflantes) et `jingle` (`warm` pour Travail, `electro` pour Synthé, `tech` pour Tech). Tout est fabriqué par ffmpeg, sans musique sous licence. Mettre `ambiance` et `chaine` à `false` revient au son brut.

## Audio

`scripts/build_audio.py` fabrique `audio/AAAA-MM-JJ/<thème>.mp3` et `.json` (durée, chapitres avec temps de début). Voix : `fr-FR-RemyMultilingualNeural` (travail), `fr-FR-VivienneMultilingualNeural` (synth), débit +4 %, normalisation du volume. Les phrases déjà synthétisées sont réutilisées (cache). Les 10 derniers jours sont conservés. Un échec de synthèse n'arrête pas le déploiement.
