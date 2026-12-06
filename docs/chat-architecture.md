# Architecture du chat et conception de l’historique

## Parcours du chat web

```mermaid
flowchart LR
    Web["React dans le navigateur"] -->|"/api/conversations"| Vite["Proxy Vite · 5173"]
    Vite --> API["FastAPI · 8000"]
    API --> RAG["RAGPipeline"]
    CLI["CLI Python"] --> RAG
    RAG -->|"Recherche hybride"| DB[("PostgreSQL + pgvector")]
    RAG -->|"Compréhension et génération"| Ollama["Ollama"]
    API -->|"Conversations, messages et passages"| DB
```

1. Le [module Ask](../web/src/ask/AskModule.tsx) charge la liste des conversations
   au démarrage. Un nouveau chat (`/ask`) reçoit son identifiant dans le navigateur ;
   au premier envoi, React crée la conversation via l’API puis passe à `/ask/<id>`.
2. [FastAPI](../api/main.py) charge les trois derniers échanges complets
   (question, réponse, recherches lancées) depuis PostgreSQL et les transmet au
   [pipeline RAG](../core/rag/pipeline.py).
3. La [couche de compréhension](../core/understanding/analyzer.py) classe le
   message. Une salutation, un remerciement ou « qui es-tu ? » reçoit une réponse
   directe, sans recherche ni sources, dans la langue du message. Une question est
   découpée en sujets, avec une recherche par sujet (une seule dans la plupart des
   cas, trois au plus). Une question de suivi est réécrite avec l’historique pour
   que la recherche soit autonome (voir [Questions de suivi](#questions-de-suivi)).
   Chaque recherche a son propre contexte de 4 000 caractères et les documents
   sont numérotés : la réponse cite [1], [2]… dans l'ordre de la liste Sources.
4. À la première vraie question du chat, `qwen2.5:7b` résume la question et la
   réponse en un [titre de 3 à 6 mots](../core/generation/titles.py), dans la
   langue de la question. Tant que le chat ne contient que des salutations, le
   premier message sert de titre provisoire.
5. Après génération, l’API sauvegarde la question, la réponse, les passages
   placés dans le contexte (ceux que le modèle a lus), les recherches lancées
   et, le cas échéant, le titre. React affiche la réponse avec ses citations ;
   le panneau de contexte montre les recherches et les extraits.
6. Sélectionner un chat dans la liste du module recharge ses échanges et ses
   extraits depuis PostgreSQL, y compris après un redémarrage.

La CLI et l’endpoint historique `POST /api/ask` gardent
[leur mémoire en RAM](../core/memory/conversation.py) par session.

## Conversations persistantes

### Données conservées

| Élément | Champs principaux | Rôle |
|---|---|---|
| `conversations` | UUID, propriétaire, titre, titre généré ou non, dates de création et de modification, version | Lister les chats du propriétaire par activité récente et contrôler les écritures concurrentes |
| `conversation_messages` | Conversation, position, rôle, texte, date, identifiant de requête ; pour le rôle assistant, sources et recherches lancées | Rejouer les échanges dans l’ordre, reconnaître une soumission déjà enregistrée et donner le sujet de la conversation à la compréhension |

Chaque réponse conserve une copie des passages affichés, avec le nom du fichier,
l’URL de l’article d’origine et le texte de l’extrait. Un nouveau découpage ou une
réingestion du corpus pourra modifier les identifiants des chunks en base sans
affecter l’affichage d’une ancienne conversation.

### Liens vers les sources

| Étape | Où | Ce qui se passe |
|---|---|---|
| Collecte | `scripts/scrape_anthropic.py` | écrit `Source: <url>` en tête de chaque fichier Markdown |
| Ingestion | `core/ingestion/loader.py`, `scripts/ingest.py` | lit cette ligne et enregistre `source → url` dans la table `sources` |
| Recherche | `core/retrieval/search.py` | ajoute l’`url` du document à chaque passage retourné |
| Sauvegarde | `core/db/conversations.py` | la copie des passages enregistrée avec la réponse contient l’`url` |
| Affichage | `web/src/ask/ContextPanel.tsx` | citations [n] cliquables dans la réponse ; panneau de contexte avec les recherches, les sources numérotées et leurs extraits |

La table `sources` contient une ligne par document, et non par chunk : l’URL n’est
pas recopiée sur les quelque 14 chunks d’un article. `scripts/migrate.py` la remplit
pour un corpus déjà ingéré et ajoute les liens aux réponses sauvegardées avant
cette étape. Un document sans URL connue reste affiché avec son nom, sans lien.
Une référence PDF pourra s’ajouter à cette table quand le corpus en contiendra.

### Titres des conversations

| Situation | Titre affiché |
|---|---|
| Chat créé, aucun message | `New chat` |
| Premier message de conversation (« Bonjour ») | le message lui-même, provisoire |
| Première vraie question | titre généré à partir de la question et de la réponse |
| Messages suivants | inchangé |
| Génération en échec | le premier message reste le titre |

La colonne `title_generated` garantit qu’un titre n’est généré qu’une fois, même si
deux requêtes arrivent en même temps : la mise à jour ne remplace le titre que si la
colonne vaut encore `false`. La génération ajoute environ 0,7 s, à la première
question seulement. `scripts/eval_titles.py` l’évalue sur dix premiers échanges.

Les [migrations](../core/db/migrations/) ajoutent les tables et colonnes à la
base existante. La position est unique dans un chat et la liste utilise un
index par propriétaire et date de modification.

### API et interface

| Appel | Comportement |
|---|---|
| `GET /api/conversations` | Charger les chats du propriétaire courant pour la liste du module Ask |
| `POST /api/conversations` | Créer un chat à partir de son UUID client et retourner sa fiche |
| `GET /api/conversations/{id}` | Charger le chat, ses messages ordonnés, leurs sources et leurs recherches |
| `POST /api/conversations/{id}/messages` | Poser une question, enregistrer l’échange et retourner l’échange enregistré avec le titre du chat |
| `POST /api/conversations/{id}/messages/stream` | Même chose, réponse envoyée au fil de l’eau (NDJSON : `status`, `plan` avec les sources, `token`, puis `done` avec l’échange enregistré). Avec `regenerate`, remplace le dernier échange. Si le client arrête la lecture, rien n’est enregistré |
| `PATCH /api/conversations/{id}` | Renommer le chat ; un titre choisi n’est plus remplacé par un titre généré |
| `DELETE /api/conversations/{id}` | Supprimer le chat, ses messages et ses passages |

L’API rattache les chats au profil local défini par `LIGHTHOUSE_LOCAL_OWNER`,
avec `local` par défaut. Toute personne qui accède à cette instance partage ce
profil. Pour ouvrir l’application à plusieurs personnes, l’API devra
résoudre le propriétaire depuis une identité authentifiée et vérifier son accès
pour chaque lecture et écriture. Le client transmettra l’identifiant de la
conversation. L’identité du propriétaire viendra du serveur.

### Enregistrer un échange

1. L’API lit la conversation, sa version et ses messages récents. Le pipeline
   reçoit cet historique pour construire son prompt. Le chemin web reprend ainsi une conversation après un redémarrage.
2. Après la génération, une transaction courte vérifie la version et enregistre
   ensemble la question, la réponse, les passages et la nouvelle version. Si
   la génération échoue, l’interface laisse la question disponible pour réessayer.
3. Le client réutilise le même identifiant de requête lorsqu’il retente un envoi
   dont il ignore le résultat. Si l’échange correspondant existe déjà, l’API le
   renvoie. Si une autre requête a modifié le chat entre la lecture et l’écriture,
   l’API signale un conflit pour que le client recharge le chat avant de réessayer.
4. **Régénérer** remplace le dernier échange : la question doit être la même, et
   l’ancien échange est supprimé dans la même transaction que l’insertion du
   nouveau. Un arrêt pendant la régénération garde donc l’ancienne réponse.

La version est un compteur de modifications, pas une position : les positions des
messages suivent le dernier message enregistré, ce qui permet de remplacer un
échange sans trou ni collision.

La conservation des messages et la taille de l’historique envoyé au modèle sont
deux paramètres indépendants : tous les messages restent en base, le pipeline
n’en reçoit que les trois derniers échanges.

### Questions de suivi

« And its drawbacks? » ne nomme pas son sujet : cherché tel quel, il ramène des
passages sans rapport. L’appel de découpage lit donc l’historique et écrit une
recherche autonome : « What are the drawbacks of contextual retrieval? ».

| Lecteur | Ce qu’il reçoit de l’historique | Pourquoi |
|---|---|---|
| Compréhension (classification, découpage) | Les 3 derniers échanges : questions, lignes « Searched: » avec les recherches lancées, 300 premiers caractères des réponses | Assez pour trouver le sujet, sans le bruit ni la latence de réponses de 1 800 caractères |
| Génération | Les 3 derniers échanges, réponses entières | Poursuivre la conversation (« détaille le deuxième point ») |
| Réponse de conversation | L’historique compact et la langue détectée sur le message seul | Un « merci ! » après un échange en anglais reçoit une réponse en français |

- **La fenêtre compte des échanges, pas des messages.** L’ancienne limite de cinq
  messages pouvait commencer par une réponse dont la question était coupée.
- **La réécriture ne sert qu’à chercher.** La génération reçoit le message
  d’origine et l’historique : la réponse reste naturelle.
- **Les recherches sont enregistrées avec chaque réponse** (colonne `searches`).
  Dans une chaîne de suivis, la question d’origine finit par sortir de la
  fenêtre ; les recherches réécrites nomment encore le sujet.
- **Un nouveau sujet n’hérite pas de l’ancien.** « What is MCP? » après une
  question sur ASL-3 reste « What is MCP? ».

`scripts/eval_followup.py` le mesure sur 20 conversations : 2/16 suivis trouvés
avec le message brut, 16/16 avec la réécriture, et aucun changement de sujet
contaminé. La fenêtre de contexte des réponses passe à 8 192 tokens : trois
recherches et trois échanges atteignent ~3 500 tokens de prompt, au bord des
4 096 par défaut d’Ollama.

### Validation du premier jalon

- Poser une question et vérifier que la conversation, la réponse et les
  extraits réapparaissent après une actualisation et un redémarrage de l’API.
- Poser une question de suivi dans le chat rouvert et vérifier que le générateur
  reçoit l’historique chargé depuis PostgreSQL.
- Simuler un échec de génération, un nouvel envoi avec le même identifiant et
  deux envois concurrents pour vérifier que les écritures restent cohérentes.
