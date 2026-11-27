# Génération de la veille

Deux sorties, mêmes sources et mêmes axes (`config/topics.json`) :

- Note quotidienne : fenêtre 48 h, publiée dans `app/notes/AAAA-MM-JJ.json`, lue par la PWA et lisible à voix haute (champ `script`).
- Numéro hebdomadaire "AE News" (le vendredi) : fenêtre 7 jours, deck Marp de 12 à 13 slides + PDF, compilé à partir des notes de la semaine.

## Règles communes

1. Confidentialité : requêtes uniquement publiques et génériques. Aucun détail interne dans les requêtes ni dans les fichiers publiés.
2. Au moins une recherche par axe, en anglais, français, et allemand ou japonais si utile.
3. Ne rien répéter : lire les notes précédentes avant d'écrire. Une évolution notable est marquée "suite".
4. Noter chaque info : Pertinence x Impact x Urgence (1 à 5 chacun). Estimer le TRL quand pertinent. Distinguer fait vérifié, annonce, rumeur.
5. Jamais de lien, chiffre, date ou citation inventés. Tout reformulé, aucune reprise de texte d'article.
6. Semaine pauvre : raccourcir plutôt que remplir.
7. Chaque info se termine par un "Et nous ?" relié aux sujets du service. Ce contexte vient du prompt privé de la tâche planifiée, pas de ce dépôt.

## Brevets

Outil `search_patents` (provider `epo_ops`, CQL), requêtes de `topics.json` avec `{debut}` et `{fin}` au format AAAAMMJJ. Puis `get_abstract` sur les nouveautés. Figure : outil d'images du connecteur, crédit "Figure EP xxxxxxx, source EPO".

## Schéma de la note quotidienne

Voir `app/notes/2026-11-27.json` : `date`, `topics[]` avec `id`, `title`, `summary`, `sections[].items[]` (`kind` news ou patent, `title`, `summary`, `url`, `source`, `date`) et `script` (texte lu). Ajouter la date en tête de `app/notes/index.json`.

## Numéro hebdomadaire

Format, chemin de fer, visuels et contrôle qualité : dans le prompt privé de la tâche. Sortie : `app/issues/ae-news-{numéro}-{date}.pdf` et `.md`, listés dans `app/issues/index.json` (à brancher dans la PWA).
