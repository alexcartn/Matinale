# Génération de la veille du matin

Sortie unique : une note quotidienne `app/notes/AAAA-MM-JJ.json`, lue dans la PWA et lisible à voix haute comme un podcast du matin (champ `script`). Les axes et sources sont dans `config/topics.json`. Chaque axe est un thème que la PWA affiche en onglet ; le choix des thèmes affichés viendra plus tard.

## Règles

1. Le dépôt et la PWA sont publics : aucune information interne, aucun nom de projet ou de collègue, ni dans les requêtes ni dans la note. Les "Et nous ?" restent génériques (axes de valeur sécurité, productivité, confort ; sujets publics du service) et ne révèlent aucun état d'avancement interne.
2. Fenêtre : 48 h. Une info plus ancienne n'est acceptée que si elle est importante et jamais remontée : marquer "rattrapage".
3. Au moins une recherche par axe, en anglais, français, et allemand ou japonais si utile. Priorité aux sources primaires (newsrooms OEM et fournisseurs, normes, EPO), pas d'agrégateurs ni de communiqués recyclés.
4. Ne rien répéter : lire les 4 dernières notes avant d'écrire. Une évolution notable est marquée "suite".
5. Noter chaque info : Pertinence x Impact x Urgence (1 à 5). Le meilleur score ouvre le podcast. TRL estimé quand pertinent. Distinguer fait vérifié, annonce, rumeur.
6. Jamais de lien, chiffre, date ou citation inventés. Tout reformulé.
7. Journée pauvre : raccourcir plutôt que remplir. Dire les axes où la recherche n'a rien donné.

## Flux RSS (thèmes avec une liste `rss`)

La recherche web générique ne trie pas par date. Pour ces thèmes : télécharger chaque flux, ne garder que les articles de moins de 48 h (`pubDate`), écarter les promos et soldes, noter les restants. Les extraits RSS ne suffisent pas pour affirmer un détail : ouvrir l'article avant de citer un prix ou une date de sortie, et signaler quand deux sources divergent. Thème `synth` : ton passionné, chaque info finit par "À écouter" ou "À surveiller" au lieu de "Et nous ?".

## Brevets

Outil `search_patents` (provider `epo_ops`, CQL), requêtes de `topics.json` avec `{debut}` et `{fin}` au format AAAAMMJJ, puis `get_abstract` sur les nouveautés. Les dépôts US exigent une clé USPTO, non configurée : le dire plutôt que de les ignorer en silence. Pas d'avis juridique.

## Schéma de la note

Voir `app/notes/2026-11-27.json` : `date`, `topics[]` avec `id`, `title`, `summary`, `sections[].items[]` (`kind` news ou patent, `title`, `summary`, `url`, `source`, `date`) et `script`. Ajouter la date en tête de `app/notes/index.json`.

## Format du script (podcast)

Voix orale, phrases courtes, pas de liste à puces, chiffres et sigles écrits pour être prononcés. Ouverture : date et fil conducteur. Un bloc par thème avec de l'info, chaque info finissant par son "Et nous ?". Cible 45 minutes (environ 6 500 mots) quand le volume le justifie, sinon plus court. Le script du premier thème doit contenir tout l'épisode : la PWA lit le script du thème affiché, donc le champ `script` de l'onglet "Podcast du matin" porte l'épisode complet.

## Publication

Commit direct sur `main`, uniquement dans `veille/app/notes/`. Le workflow Pages déploie `veille/app/` à chaque push sur ce dossier.
