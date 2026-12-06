# Interface Lighthouse Lab

Le navigateur appelle une API HTTP Python. L’API utilise
`core.rag.pipeline.RAGPipeline`, également utilisé par la CLI.

## Lancement local

Avec PostgreSQL et Ollama démarrés, depuis la racine du dépôt :

```sh
venv/bin/python scripts/migrate.py
venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Puis, dans un second terminal :

```sh
cd web
export PATH="$PWD/.tools/node/bin:$PATH"
npm run dev
```

Ouvre l’URL affichée par Vite : elle mène au module **Ask**. Pose une question
(Entrée pour envoyer, Maj + Entrée pour aller à la ligne).

## Espace de travail

| Zone | Rôle |
|---|---|
| Barre des modules (à gauche) | Un module par outil (Ask aujourd’hui, Veille ensuite), thème clair ou sombre en bas |
| Liste du module | Pour Ask : nouveau chat, recherche dans les titres, conversations sauvegardées |
| Conversation | Réponses affichées mot à mot (bouton d’arrêt : rien n’est enregistré), mises en page comme un document, citations [n] cliquables, copier, régénérer la dernière réponse ; renommer et supprimer le chat depuis la barre du haut |
| Contexte (à droite) | Pour la réponse choisie : recherches lancées (suivi réécrit, question découpée), sources numérotées et leurs extraits |

Chaque module a son URL (`/ask`, `/ask/<id>` pour un chat sauvegardé) : un lien ou
une actualisation rouvre le même chat. Sous 1 180 px, le contexte s’ouvre par-dessus
la conversation ; sous 820 px, la liste aussi.

| Fichier | Contenu |
|---|---|
| `src/main.tsx` | Routes des modules |
| `src/modules.ts` | Modules affichés dans la barre : un module s’ajoute ici et dans les routes |
| `src/shell/Workspace.tsx` | Cadre commun : barre des modules et module actif |
| `src/theme.ts`, `index.html` | Thème clair ou sombre (choix enregistré, sinon celui du système) |
| `src/ask/` | Module Ask : liste, conversation, panneau de contexte |
| `src/styles.css` | Jetons de design (couleurs, polices) pour les deux thèmes, puis la mise en page |

Chaque chat prend un titre court généré à partir de sa première vraie question.
Une question de suivi (« and its drawbacks? ») est comprise grâce aux échanges précédents.

Pour préparer une nouvelle installation, installe les dépendances Python
depuis `requirements.txt` dans le venv du projet, puis lance `npm ci` dans
`web/` avec Node.js 22.12 ou une version ultérieure compatible avec Vite 7.
`npm run build` vérifie les types et produit les fichiers statiques.
