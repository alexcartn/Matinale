# Génération de la note quotidienne

Procédure suivie chaque matin (à la main ou par tâche planifiée Claude).

1. Lire `config/topics.json`.
2. Pour chaque sujet :
   - Actualités : WebSearch sur `news_queries` et `news_sources`, ne garder que ce qui date de moins de 48 h et n'est pas déjà dans la note de la veille.
   - Brevets : outil `search_patents` (provider `epo_ops`, syntaxe CQL) sur `patent_queries` avec `pd>=` la date de la veille, puis `get_abstract` sur les nouveautés. Les US exigent une clé USPTO.
   - Concurrents : même chose sur `competitors`.
3. Écrire `app/notes/AAAA-MM-JJ.json` (schéma : voir la note existante) et ajouter la date en tête de `app/notes/index.json`.
4. Le champ `script` est le texte lu à voix haute. Cible : 45 minutes ≈ 6 500 mots quand le volume le justifie, sinon plus court. Pas de sigle prononcé de travers : écrire en toutes lettres.
5. Ne jamais inventer : si une source manque, le dire dans la note.
