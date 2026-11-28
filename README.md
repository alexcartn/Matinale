# Matinale

Une veille personnelle qui se lit et s'écoute. Chaque matin, une tâche automatique collecte l'actualité de mes sujets (engins compacts, électro-hydraulique, logiciel embarqué, sécurité, brevets, création musicale, tech, fitness), rédige cinq émissions (Pression Pilote pour le travail, Ctrl+Café pour la tech à deux voix, Patch Bay pour la musique, WOD Lab pour le fitness, Parchemin & Plasma pour la littérature), l'actu le matin et un magazine le soir avec leurs sources, et une application web installable les lit avec une voix neurale, comme un podcast.

Application : https://alexcartn.github.io/Matinale/

## Ce que fait l'application

- Accueil en deux temps : le matin (Pression Pilote et Ctrl+Café) et le soir (deux magazines), chacun avec son bouton « Tout écouter ». Les émissions s'enchaînent dans un même moment, et le bouton principal propose le matin avant 14 h, le soir ensuite.
- Lecteur complet : chapitres, saut de chapitre, retour de 15 secondes, avance de 30 secondes, vitesse, minuteur de sommeil, reprise de la lecture.
- Transcript synchronisé avec la lecture (toucher une phrase pour y sauter), notes et onglet Sources : chaque chapitre a son résumé, ses liens et, quand il y en a, ce qu'il reste à vérifier.
- Flux podcast (RSS) : un flux par émission, un flux Matin, un flux Soir et un flux global, accessibles depuis l'accueil (Apple Podcasts, Overcast, Pocket Casts en un geste), avec chapitres et sources, à ajouter dans Apple Podcasts, Overcast ou Pocket Casts pour l'écouter aussi en voiture avec CarPlay.
- Retours : pouces "Plus de ça" et "Moins" par chapitre, envoyés en un geste au dépôt pour orienter le choix des sujets.
- Mode voiture : très gros boutons, écran maintenu allumé.
- Hors ligne : les épisodes téléchargés se lisent sans réseau.
- Commandes sur l'écran verrouillé et dans la voiture, grâce à un vrai fichier audio.
- Mises à jour : une bannière "Recharger" apparaît quand une nouvelle version de l'appli ou de nouveaux épisodes sont disponibles (la recharge n'a lieu que quand tu la demandes, pour ne pas couper une écoute).
- Thème clair et sombre selon le système.

## Comment ça marche

```
tâche planifiée (chaque matin)
  1. veille/scripts/harvest.py   collecte flux RSS, Bing News, Google News, arXiv, PubMed, texte complet
  2. brevets (EPO)               recherche et lecture des abrégés et revendications
  3. rédaction                   veille/app/notes/AAAA-MM-JJ.json
  4. commit sur main             uniquement dans veille/app/notes/

GitHub Actions (à chaque push dans veille/)
  5. veille/scripts/vu.py forme      contrôle des notes (une note cassée arrête le déploiement)
     veille/scripts/build_audio.py   voix neurales + ffmpeg : un mp3 par émission, avec chapitres
  6. GitHub Pages                    déploie veille/app/
```

La procédure détaillée, le schéma des notes et les règles éditoriales sont dans [veille/GENERATE.md](veille/GENERATE.md). Les thèmes, requêtes, acteurs et flux sont dans [veille/config/topics.json](veille/config/topics.json).

## Structure

| Chemin | Rôle |
| --- | --- |
| `veille/app/` | l'application (HTML, CSS, JS, service worker, icônes) |
| `veille/app/notes/` | une note JSON par jour, et `index.json` |
| `veille/config/topics.json` | thèmes, requêtes, flux, acteurs, vocabulaire, émissions (noms, voix, son), calendrier |
| `veille/scripts/harvest.py` | collecte et extraction du texte complet |
| `veille/scripts/lire.py` | lecture complète de pages trouvées à la main (sources de fond des magazines) |
| `veille/scripts/build_audio.py` | fabrication des épisodes audio (voix, jingles, chaîne radio, chapitres) |
| `veille/config/prononciation.json` | lexique de prononciation modifiable |
| `veille/config/lecture.json` | profil de lecteur et bibliothèque (émission Littérature) |
| `veille/scripts/build_feed.py` | fabrication des flux podcast RSS |
| `veille/app/covers/` | pochettes des émissions (PNG 1600 px) |
| `veille/scripts/calendrier.py` | programme du jour (calendrier éditorial) |
| `veille/scripts/emissions.py` | noms et moments des émissions pour l'appli (`emissions.json`, fabriqué au déploiement) |
| `veille/scripts/vu.py` | contrôle de la note (forme, calendrier, style) et mémoire du déjà traité (pas de répétition) |
| `veille/data/vu.json` | adresses et titres déjà traités |
| `veille/GENERATE.md` | procédure de rédaction de la note |
| `.github/workflows/veille-pages.yml` | fabrication de l'audio et déploiement |
| `.impeccable.md` | contexte de conception de l'interface |

## Essayer en local

```bash
python3 veille/scripts/emissions.py                    # noms des émissions pour l'appli
python3 -m http.server 8777 --directory veille/app   # ouvrir http://localhost:8777
```

Pour fabriquer l'audio en local : `pip install edge-tts`, installer ffmpeg, puis

```bash
python3 veille/scripts/build_audio.py --notes veille/app/notes --out veille/app/audio --cache veille/.audio-cache --keep 10
```

La synthèse se fait phrase par phrase (le service refuse souvent les requêtes en parallèle) : prévoir quelques minutes par émission.

## Limites connues

- Le dépôt et l'application sont publics. Rien d'interne n'est écrit dans les notes ni dans le dépôt, et les requêtes de recherche restent génériques.
- Plusieurs sites de presse spécialisée bloquent la lecture automatique. Leurs flux RSS donnent parfois le texte complet (Equipment World, OEM Off-Highway, ForConstructionPros, International Mining), parfois seulement un extrait. Quand seul le titre est lisible, la note le dit.
- Brevets : EPO uniquement, avec 5 recherches par minute. Les brevets américains exigent une clé USPTO qui n'est pas configurée.
- La voix est une voix neurale en ligne, plus naturelle que celle du téléphone mais reconnaissable comme une voix de synthèse.
- L'interface a été testée sur un écran de téléphone émulé, pas encore en voiture ni avec CarPlay.

## Licence

MIT, voir [LICENSE](LICENSE). Le dépôt est issu d'un fork d'un agrégateur d'actualités dont il ne reste plus de code.
