# Lighthouse Lab

AI-powered knowledge platform for illuminating information and assisting decision-making.

**Accueil** — l'espace de travail : barre des modules, conversations sauvegardées, exemples de questions.

![Lighthouse Lab : l'écran d'accueil du module Ask en thème clair, avec la liste des conversations et quatre exemples de questions](docs/images/lighthouse-home-light.png)

**Exemple** — la question de suivi « what is its drawbacks ! » est réécrite en recherche autonome
(panneau **Context**, à droite) ; la réponse s'affiche mot à mot et cite ses sources [n].

![Lighthouse Lab : une question de suivi réécrite en recherche autonome, la réponse citée et le panneau Contexte avec la source](docs/images/lighthouse-example-light.png)

## Overview

Lighthouse is a RAG (Retrieval-Augmented Generation) system designed to:
- Organize knowledge across multiple domains
- Start with AI engineering news (Anthropic docs)
- Progressively evolve into a personal knowledge companion

## Tech Stack

| Brique | Choix | Pourquoi |
|---|---|---|
| Database | PostgreSQL 16 + pgvector (Docker) | Vecteurs + full-text + métadonnées dans un seul moteur |
| Embeddings | `BAAI/bge-m3` (local, 1024 dims) | Multilingue, 8192 ctx, excellent en retrieval dense |
| LLM | Ollama : `llama3.2` (réponses), `qwen2.5:7b` (compréhension) | 100 % local, aucune clé API ; chaque modèle choisi par la mesure |
| Chunking | `langchain-text-splitters` (Markdown-aware) | Sections sémantiques plutôt que coupes arbitraires |
| Recherche | pgvector (dense) + Postgres FTS (lexical), fusion RRF | Comprend le sens **et** les termes exacts, sans dépendance supplémentaire |
| Extraction | `trafilatura` | Supprime nav/footer/boilerplate automatiquement |
| Interface web | React, TypeScript et Vite | Chat et consultation des passages |
| API locale | FastAPI et Uvicorn | Expose le pipeline RAG à l’interface |

## Prerequisites

| Prérequis | Version / taille | Note |
|---|---|---|
| Docker Desktop | — | PostgreSQL + pgAdmin |
| Python | 3.11+ (testé en 3.13) | `python3 --version` |
| Ollama | — | génération locale |
| Espace disque | ~10 Go | `bge-m3` = 4,3 Go + PyTorch |
| RAM | 8 Go+ (testé sur 24 Go) | MPS sur Apple Silicon, CUDA, sinon CPU |

> **Premier lancement = long.** Le premier `ingest.py` télécharge `bge-m3` (~4,3 Go) depuis
> Hugging Face et le charge en ~2 min. Les suivants sont instantanés (cache local dans
> `~/.cache/huggingface/hub/models--BAAI--bge-m3`).

## Quick Start

### 1. Set Up Environment

```bash
# Copier le modèle de configuration
cp .env.example .env

# Éditer .env : identifiants PostgreSQL, pgAdmin, modèle Ollama
```

> `.env` est ignoré par git. Ne le commitez jamais — les mots de passe y sont en clair.

### 2. Start PostgreSQL

```bash
docker compose up -d
```

> `docker-compose` (avec tiret) fonctionne aussi sur les anciennes installations.

Deux conteneurs démarrent :

| Conteneur | URL | Rôle |
|---|---|---|
| `lighthouse-db` | `localhost:5432` | PostgreSQL 16 + pgvector |
| `lighthouse-pgadmin` | http://localhost:5050 | interface web (identifiants dans `.env`) |

> **Le schéma est appliqué automatiquement**, mais **uniquement au premier démarrage**
> (volume `pgdata` vide). Voir *Database management* pour réinitialiser.

### 3. Install Dependencies

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install packages
pip install -r requirements.txt
```

### 4. Install Ollama

```bash
# Install Ollama (macOS/Linux)
curl -fsSL https://ollama.com/install.sh | sh

# Start Ollama server
ollama serve

# Pull a model (in another terminal)
ollama pull llama3.2      # génération des réponses documentées
ollama pull qwen2.5:7b    # compréhension des messages + réponses de conversation
```

### 5. Scrape Anthropic Docs

```bash
python scripts/scrape_anthropic.py
```

### 6. Ingest Documents

```bash
python scripts/ingest.py
```

### 7. Query the System

```bash
python scripts/query.py
```

### 8. Lancer l’interface web

Une fois les dépendances Python installées, le corpus ingéré et PostgreSQL
et Ollama démarrés, applique les migrations puis lance FastAPI depuis la racine
du dépôt. `migrate.py` applique tous les fichiers de `core/db/migrations/`,
enregistre l’URL d’origine de chaque document et l’ajoute aux réponses déjà
sauvegardées. Il peut être rejoué sans risque.

```bash
venv/bin/python scripts/migrate.py
```

```bash
venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Dans un deuxième terminal, utilise Node.js 22.12 ou une version ultérieure
compatible avec Vite 7. Si tu utilises le Node.js installé dans le projet,
ajoute `export PATH="$PWD/.tools/node/bin:$PATH"` après `cd web`.

```bash
cd web
npm ci
npm run dev
```

`npm ci` prépare les dépendances au premier lancement et après un changement du
lockfile. Ouvre l’URL affichée par Vite, normalement
[http://127.0.0.1:5173/](http://127.0.0.1:5173/), et pose une question dans le
module **Ask**. Les citations [n] de la réponse ouvrent le panneau **Context** :
recherches lancées, articles anthropic.com numérotés et extraits lus par le modèle.
L’interface est un espace de travail à modules, détaillé dans [web/README.md](web/README.md).

Vite relaie les appels `/api/conversations` vers FastAPI. Le pipeline cherche
les passages dans PostgreSQL, puis demande à Ollama de générer la réponse.
Les conversations web, leurs messages et leurs extraits sont sauvegardés dans
PostgreSQL et s’ouvrent depuis la liste du module après un redémarrage.
Cette interface locale utilise un profil partagé par instance. La CLI conserve
sa mémoire de session en RAM.

Voir [Architecture du chat et conception de l’historique](docs/chat-architecture.md).

## Project Structure

```
lighthouse-lab/
├── api/                    # Endpoint FastAPI du chat
├── web/                    # Espace de travail React (modules, thème), proxy Vite
├── docs/                   # Architecture du chat et historique
├── core/
│   ├── config.py           # ⭐ Tous les paramètres (modèles, chunking, DB, ...)
│   ├── db/                 # Connexion, schéma, requêtes SQL
│   ├── embeddings/         # Encodage des textes (bge-m3)
│   ├── evaluation/         # Métriques (Recall@k, MRR) — fonctions pures
│   ├── ingestion/          # Chargement + chunking des documents
│   ├── retrieval/          # dense + lexical, RRF, reranker, MMR
│   ├── generation/         # Client Ollama + prompts
│   ├── memory/             # Historique de conversation (échanges récents, deux lectures)
│   ├── understanding/      # Conversation ou question ? (avant le retrieval)
│   └── rag/                # Orchestrateur du pipeline
├── eval/
│   ├── golden/             # Questions de référence (YAML, un fichier par domaine)
│   ├── understanding/      # Messages étiquetés (classification, découpage)
│   ├── compound/ followup/ small_talk/ titles/  # Jeux de chaque étape du chat
│   └── results/            # Historique des mesures (JSON, versionné)
├── data/
│   ├── raw/                # Documents scrapés (corpus actif)
│   └── backup/             # Anciens corpus (non ingérés)
├── tests/                  # Tests unitaires (pytest), sans base ni modèle
├── scripts/
│   ├── scrape_anthropic.py # Web scraper (trafilatura)
│   ├── ingest.py           # Ingestion + déduplication
│   ├── migrate.py          # Migrations SQL + liens vers les sources (rejouable)
│   ├── query.py            # CLI interactive
│   ├── eval_golden.py      # Golden set → Recall@k / MRR
│   ├── eval_retrieval.py   # A/B visuel avec et sans reranker
│   ├── eval_understanding.py # Classification et découpage des messages
│   ├── eval_compound.py    # Questions composées : une recherche ou une par sujet
│   ├── eval_followup.py    # Questions de suivi : message brut ou réécrit avec l'historique
│   ├── eval_small_talk.py  # Langue des réponses de conversation
│   └── eval_titles.py      # Titres de conversation sur dix premiers échanges
├── docker-compose.yml      # PostgreSQL + pgAdmin
├── requirements.txt        # Python dependencies
├── .env.example            # Environment template (copier en .env)
├── LICENSE
└── README.md
```

## Usage

### Interactive Query Mode

```bash
python scripts/query.py
```

Session interactive : pose une question, la réponse s'affiche avec ses sources.

| Commande | Effet |
|---|---|
| `quit` (ou `Ctrl+C`) | quitter |
| `clear` | effacer l'historique de la session |

### Programmatic Usage

```python
from core.rag.pipeline import RAGPipeline

# Initialize pipeline
pipeline = RAGPipeline()

# Ask a question
result = pipeline.ask("What is Claude's approach to AI safety?")

print(result["answer"])
print(result["sources"])
```

### Évaluer le retrieval

Deux outils, deux questions différentes :

| Script | Question | Sortie |
|---|---|---|
| `scripts/eval_golden.py` | **est-ce que ça s'améliore ?** | Recall@k, MRR, JSON versionné |
| `scripts/eval_retrieval.py` | **pourquoi ?** | comparaison visuelle côte à côte |

#### Golden set

20 questions de référence, dans `eval/golden/ai_engineering.yaml`. Chaque question
liste les documents qui **devraient** apparaître dans le top-k.

```bash
python scripts/eval_golden.py                      # pipeline complet (défaut)
python scripts/eval_golden.py --config hybrid      # sans reranker
python scripts/eval_golden.py --config dense       # cosine seule
python scripts/eval_golden.py --top-k 8
```

Le script valide le golden set avant de mesurer : chaque `expected_source` doit exister
en base et chaque `anchor` doit être présent dans le document. Un golden set cassé fait
échouer la commande — une mesure sur des données invalides ne vaut rien.

| Métrique | Question | Calcul |
|---|---|---|
| **Recall@k** | la bonne info est-elle dans le top k ? | 1 si au moins un document attendu est présent |
| **MRR** | à quel rang arrive le premier bon document ? | moyenne de `1/rang` |
| **Couverture** | quelle part des documents attendus est retrouvée ? | utile pour les sujets transverses |

Résultat par défaut sauvegardé dans `eval/results/<date>_<config>.json` — l'historique
est versionné, donc on peut comparer deux mois plus tard.

#### Mesure de référence (20 questions, 11/11/2026)

| Configuration | Recall@5 | MRR | Couverture | Temps/question |
|---|---|---|---|---|
| `dense` | 0.95 | **0.86** | 0.85 | 0.36 s |
| `hybrid` | **1.00** | 0.84 | **0.92** | 0.36 s |
| `hybrid+rerank` | 0.95 | 0.82 | 0.90 | 2.05 s |

**Ce que ça dit :**

- **Le hybrid gagne** : il retrouve un document attendu pour **20 questions sur 20**
  (contre 19 en dense), grâce au lexical sur `ASL-3`. Coût identique.
- **Le reranker ne gagne pas** : −5 % de rappel, −0.02 de MRR, pour **5,7× plus de temps**.
  Vérifié sans MMR : mêmes chiffres (0.95 / 0.82). Ce n'est donc pas MMR qui l'annule,
  c'est le cross-encoder lui-même qui reclasse mal sur ce corpus.
  → `RERANK_ENABLED = False` par défaut. Le code reste, le flag permet de le réactiver.

> ⚠️ 20 questions, c'est petit : un écart de 0.05 = **une seule question**. Ces chiffres
> servent à détecter des régressions franches, pas à départager deux variantes proches.
> Enrichir le golden set avant de trancher sur des écarts < 0.05.

#### Ajouter une question

```yaml
- id: q21                     # prochain id libre, ne jamais réutiliser
  question: "…"
  category: natural           # acronym | lexical_noise | natural | concept | product
  expected_sources:
    - news_le-document.md     # au moins un doit être dans le top-k
  anchor: "extrait de texte présent dans le document"
  notes: "pourquoi ce cas est intéressant"
```

#### Comparaison visuelle (A/B)

```bash
python scripts/eval_retrieval.py
```

Affiche, pour 4 requêtes, les résultats **avec** et **sans** reranker côte à côte,
avec la latence et le nombre de résultats communs. Utile pour comprendre *pourquoi*
un chiffre a bougé, pas pour le mesurer.

### Évaluer la compréhension

```bash
python scripts/eval_understanding.py                    # modèle de config
python scripts/eval_understanding.py --model llama3.2   # comparer un autre modèle
```

Messages étiquetés dans `eval/understanding/intents.yaml` : salutations, remerciements,
questions simples, salutation + question, questions courtes (« MCP »), questions de suivi.
L'erreur qui compte est la **question manquée** (classée conversation → aucune recherche) :
elle doit rester à 0. L'inverse ne coûte qu'une recherche inutile.

Choix du modèle, mesuré sur les 38 premiers messages du jeu :

| Modèle | Exactitude | Questions manquées | Latence médiane |
|---|---|---|---|
| `llama3.2` (3B) | 90 % | **3** (« MCP », « pourquoi ? », « ok and who wrote it? ») | 0,26 s |
| `qwen2.5:7b` | **97 %** | **0** | 0,38 s |

→ `qwen2.5:7b` par défaut. Une règle de prompt supplémentaire n'a pas aidé `llama3.2` (les erreurs
changent de place, pas de nombre) : c'est une limite du modèle, pas de la formulation. En cas
d'erreur ou de sortie invalide, le message est traité comme une question (repli sûr).

Le même jeu (48 messages) mesure le **découpage** des questions composées : chaque question porte
le nombre de recherches attendu (`searches`). Dernière mesure : 98 % de classification, 0 question
manquée, 93 % de découpage correct (27/29), 1,0 s de médiane pour les deux appels.

**Un appel ou deux ?** Classer et découper dans un seul appel a d'abord été essayé : le découpage
dégradait la classification (« ok and who wrote it? » restait sans recherche) et chaque retouche du
prompt déplaçait l'erreur au lieu de la supprimer. Deux appels séparés (classification inchangée,
puis découpage pour les seules questions) rendent 0 question manquée, pour ~0,7 s de plus par
question. Le découpage nomme d'abord les **sujets**, puis écrit une recherche par sujet ; si le
modèle nomme deux sujets mais n'écrit qu'une recherche, le code cherche chaque sujet par son nom.

### Évaluer les questions composées

```bash
python scripts/eval_compound.py                                # retrieval : 1 recherche vs 1 par sujet
python scripts/eval_compound.py --answers llama3.2,qwen2.5:7b  # + comparaison des modèles de réponse
```

Dix questions composées (`eval/compound/questions.yaml`) assemblées à partir du golden set : chaque
partie garde ses documents attendus. La mesure : pour chaque partie, un document attendu est-il
dans les passages que le LLM lit vraiment ?

| Retrieval | Parties couvertes | Questions complètes |
|---|---|---|
| Une recherche pour toute la phrase | 16/21 | 5/10 |
| Une recherche par sujet, 2 500 caractères chacune | 17/21 | — |
| Une recherche par sujet, **4 000 caractères chacune** | **20/21** | **9/10** |

| Modèle de réponse | Citations valides | Parties citées | Latence médiane | Langue |
|---|---|---|---|---|
| **`llama3.2`** | 24/24 | 18/21 | **6,6 s** | **répond en français aux questions françaises** |
| `qwen2.5:7b` | 39/39 | 19/21 | 10,5 s | répond en anglais à 3/3 questions françaises |

→ `llama3.2` reste le modèle de réponse : `qwen2.5:7b` cite un peu mieux, mais ignore la langue
de la question et est 60 % plus lent.

### Évaluer les questions de suivi

```bash
python scripts/eval_followup.py
```

20 conversations courtes (`eval/followup/conversations.yaml`) construites sur le golden set : 16 se
terminent par une question de suivi (« and its drawbacks? », « et le prix ? », « qui peut l'utiliser ? »)
et 4 par un changement de sujet, qui ne doit pas hériter de l'ancien. Pour chacune : un document
attendu est-il dans les passages que le LLM lit ?

| Recherche du dernier message | Suivis trouvés | Changements de sujet | Fuites de l'ancien sujet |
|---|---|---|---|
| Message brut (avant cette étape) | 2/16 | 4/4 | 0 |
| Réécrit, historique sans les recherches passées | 14/16 | 4/4 | 0 |
| **Réécrit, historique compact complet** | **16/16** | **4/4** | **0** |

La réécriture se fait dans l'appel de découpage existant : aucun appel en plus. La compréhension
passe de 1,0 s à 1,4 s de médiane avec un historique à lire. Garder les recherches de chaque réponse sert les **chaînes** de
suivis : quand la question d'origine est sortie de la fenêtre de 3 échanges (« who came up with
it? » → « when? » → « how was it trained? » → « and what principles does it use? »), seules les
lignes « Searched: » nomment encore le sujet. Le jeu d'intentions reste inchangé après cette étape
(98 %, 0 question manquée, 93 % de découpage, mêmes erreurs).

### Évaluer la langue des réponses de conversation

```bash
python scripts/eval_small_talk.py
```

Douze messages de conversation (`eval/small_talk/language.yaml`), dont huit changent de langue
par rapport à l'historique (« merci ! » après un échange en anglais). La langue de la réponse est
reconnue par ses mots outils, sans paquet supplémentaire.

| Variante | Bonne langue | Changements de langue |
|---|---|---|
| Prompt d'origine | 9/12 | 6/8 (réponses moitié français, moitié anglais) |
| Règle de langue renforcée dans le prompt | 9/12 | 5/8 (l'exemple en allemand déteint) |
| Langue détectée dans la classification (avec historique) | 9/12 | 5/8 (« thanks a lot! » détecté français) |
| **Langue détectée sur le message seul, puis imposée** | **12/12** | **8/8** |

Un petit appel (`detect_language`) lit le message **sans l'historique** et la réponse est écrite dans
cette langue. Il ne s'exécute que pour les messages de conversation : les questions ne paient rien.

### Évaluer les titres de conversation

```bash
python scripts/eval_titles.py
```

Dix premières questions (`eval/titles/first_questions.yaml`, en anglais et en français) :
le pipeline produit la vraie réponse, puis `qwen2.5:7b` en tire un titre de 3 à 6 mots.
Le script vérifie la longueur et les échecs ; la pertinence et la langue se lisent dans le tableau.
Dernière mesure : 10/10 titres de bonne longueur, 0 échec, 0,7 s de médiane
(« ASL-3 safety level », « Contextual retrieval expliqué », « Responsible Scaling Policy »).

## Data pipeline (ingestion)

Ce qui se passe entre « je scrape le site » et « les chunks sont en base » :

```
① scrape_anthropic.py ──► ② loader ──► ③ chunking ──► ④ embed ──► ⑤ insert
   trafilatura              *.md        sections        bge-m3      Postgres
                          (486 docs)   (6 942)         (1024 d)    (1 transaction)
```

| Étape | Fichier | Ce qu'elle fait | Volumétrie actuelle |
|---|---|---|---|
| ① Scraping | `scripts/scrape_anthropic.py` | sitemap → filtre `/news /research /engineering /announcements` → `trafilatura` → Markdown | 492 pages → **486 docs** |
| ② Chargement | `core/ingestion/loader.py` | lit `data/raw/ai_engineering/*.md` | 486 documents |
| ③ Chunking | `core/ingestion/chunking.py` | découpe par titres Markdown, filtre `< 150` chars, dédup MD5 | **6 942 chunks** |
| ④ Embeddings | `core/embeddings/embedder.py` | bge-m3, par lots de 16, normalisés | 6 942 × 1024 dims |
| ⑤ Insertion | `core/db/connection.py` | `execute_values` + `commit()` unique, URL d'origine dans `sources` | **6 942 lignes** |

**Propriétés importantes :**

- **Incrémental** — le scraper saute les fichiers déjà présents ; l'ingestion saute les `source`
  déjà en base. Relancer ne crée jamais de doublon.
- **Atomique** — tout est inséré à l'étape ⑤. Une interruption (Ctrl+C, fermeture VS Code, crash)
  laisse la base dans son état précédent : jamais de corpus à moitié écrit.
- **Rejouable** — `ingest.py` est idempotent, on peut le relancer sans risque.
- **Liens vers les sources** — le scraper écrit `Source: <url>` en tête de chaque fichier. Le loader
  le lit et l'ingestion l'enregistre dans la table `sources` (un document = une ligne), dans la même
  transaction que les chunks. La recherche ajoute cette `url` à chaque passage retourné.
- **Config du scraper dans le script** — `MAX_ARTICLES`, `REQUEST_DELAY` et `MIN_CONTENT_LENGTH`
  sont en haut de `scripts/scrape_anthropic.py` (ce sont des réglages de scraping, pas du RAG).

## Database management

```bash
# Vérifier l'état
docker exec lighthouse-db psql -U lighthouse -d lighthouse -c \
  "SELECT COUNT(*) AS chunks, COUNT(DISTINCT source) AS docs FROM documents;"

# Vider la table sans toucher au schéma (puis relancer ingest.py)
docker exec lighthouse-db psql -U lighthouse -d lighthouse -c \
  "TRUNCATE documents RESTART IDENTITY;"

# Réinitialiser complètement (schéma + données) — DESTRUCTIF
docker compose down -v && docker compose up -d
```

> `schema.sql` n'est exécuté **qu'à la création du volume**. Après un simple `down` / `up`,
> la table existe toujours. Pour la recréer il faut `down -v` (supprime le volume `pgdata`).

### Migrer une base existante (hybrid search)

Une base créée **avant** le hybrid search n'a pas la colonne `content_tsv`. Sans elle, le
full-text échoue. Migration idempotente :

```sql
ALTER TABLE documents
  ADD COLUMN IF NOT EXISTS content_tsv tsvector
  GENERATED ALWAYS AS (to_tsvector('english', content)) STORED;

CREATE INDEX IF NOT EXISTS documents_content_tsv_idx ON documents USING GIN (content_tsv);
CREATE INDEX IF NOT EXISTS documents_domain_idx      ON documents (domain);
```

```bash
docker exec -i lighthouse-db psql -U lighthouse -d lighthouse < migration.sql
```

## Retrieval pipeline (current state)

Voici exactement ce qui se passe quand tu poses une question, et **où** chaque étape s'exécute.
Ce schéma est la référence : si un chiffre ou un composant change, cette section change aussi.

```
message
   │
   │ ⓪ COMPRÉHENSION — qwen2.5:7b, JSON contraint  → core/understanding/analyzer.py
   │    a. classification : conversation (bonjour, merci…) → réponse directe, ni recherche ni sources
   │                        question                       → suite ↓
   │    b. découpage : sujets → une recherche par sujet (1 à 3)
   │       « c'est quoi le MCP et comment Anthropic fait du red teaming ? »
   │         → « C'est quoi le MCP ? » + « Comment Anthropic fait du red teaming ? »
   │    c. réécriture : une question de suivi devient autonome grâce à l'historique compact
   │       (3 derniers échanges : questions, recherches lancées, début des réponses)
   │       « and its drawbacks? » → « What are the drawbacks of contextual retrieval? »
   │
   │ ①–⑤ exécutés pour CHAQUE recherche ↓
   │
   │ ① embedding de la question          → core/embeddings/embedder.py
   │    bge-m3 · 1024 dims · normalisé · local (MPS/CPU)
   │
   ├──────────────────────────────┬──────────────────────────────────┐
   ▼                              ▼                                  │
┌──────────────────────┐   ┌──────────────────────────────────┐     │
│ ②a DENSE             │   │ ②b LEXICAL                       │     │
│ pgvector · cosine    │   │ Postgres full-text               │     │
│ ORDER BY embedding   │   │ websearch_to_tsquery('english')  │     │
│ LIMIT 40             │   │ ts_rank_cd → LIMIT 40            │     │
└──────────────────────┘   └──────────────────────────────────┘     │
   │ 40 candidats              │ 40 candidats                        │
   └────────────┬──────────────┘                                    │
                ▼                                                   │
┌──────────────────────────────────────────────────────┐            │
│ ③ FUSION RRF — Python                                │            │
│ score = 1/(60+rang_dense) + 0.5/(60+rang_lexical)    │            │
│ → 40 meilleurs candidats fusionnés                   │            │
└──────────────────────────────────────────────────────┘            │
                │                                                   │
                ▼                                                   │
┌──────────────────────────────────────────────────────┐            │
│ ④ RERANKER — cross-encoder (bge-reranker-v2-m3)      │            │
│ OPTIONNEL · RERANK_ENABLED = False par défaut        │            │
│ lit (question, chunk) ensemble → pertinence réelle   │            │
│ → 40 candidats re-triés                              │            │
└──────────────────────────────────────────────────────┘            │
                │                                                   │
                ▼                                                   │
┌──────────────────────────────────────────────────────┐            │
│ ⑤ MMR — Python / numpy                               │            │
│ pertinence = reranker ou RRF · redondance = cosine   │            │
│ score = 0.7 × pertinence − 0.3 × redondance          │            │
│ → TOP_K = 8 chunks diversifiés                       │            │
└──────────────────────────────────────────────────────┘            │
                │                                                   │
                ▼                                                   │
┌──────────────────────────────────────────────────────┐            │
│ ⑥ CONTEXTE — 4 000 caractères PAR recherche          │            │
│ une section par recherche · doublons retirés         │            │
│ documents numérotés [1], [2]… · core/rag/context.py  │            │
└──────────────────────────────────────────────────────┘            │
                │                                                   │
                ▼                                                   │
⑦ GÉNÉRATION — Ollama (llama3.2, local) ◄───────────────────────────┘
   une seule réponse, une partie par sujet, citations [n] = n-ième lien de « Sources »
```

**Points importants :**

- **Deux recherches en parallèle, une seule fusion.** Le dense comprend le *sens*, le lexical
  trouve les *mots exacts* (acronymes, noms propres, chiffres). Aucun des deux ne gagne seul.
- **RRF ne compare que des rangs, jamais des scores.** Cosine ∈ [-1, 1] et `ts_rank_cd` ∈ [0, ~1]
  n'ont ni la même échelle ni la même distribution : les additionner exigerait une normalisation
  fragile. `1/(60+rang)` est insensible à l'échelle → zéro réglage.
- **`LEXICAL_WEIGHT = 0.5`** — le lexical pèse moitié moins que le dense. `ts_rank_cd` n'est pas
  BM25 : il récompense les mots fréquents du corpus (« model », « standard »), ce qui fait remonter
  du bruit. À 1.0, un chunk hors sujet apparaissait ; à 0.5, il disparaît.
- **MMR utilise le score du reranker (ou du RRF) comme pertinence**, pas le cosine. Sinon un
  chunk trouvé *uniquement* par le lexical (cosine moyen) serait éliminé, ce qui annulerait tout
  l'intérêt du hybrid. Le cosine sert seulement à mesurer la redondance **entre** candidats.
- **Le reranker ne remplace ni RRF ni MMR** — chacun a un rôle distinct :

  | Couche | Rôle | Question |
  |---|---|---|
  | RRF | **rappel** | quels candidats entrent dans le pool ? |
  | Reranker | **précision** | lesquels répondent vraiment ? |
  | MMR | **diversité** | lesquels garder sans répéter ? |
- **Le reranker est désactivé par défaut**, sur la foi du golden set : Recall@5 0.95 contre 1.00
  sans lui, MRR 0.82 contre 0.84, pour 5,7× plus de temps. Le module et le flag restent en place.
- **Pas d'index vectoriel à ce jour.** PostgreSQL fait un scan complet (quelques ms pour ~7 000
  chunks). Un index HNSW deviendra utile au-delà de ~100 000 chunks.
- **Index GIN sur `content_tsv`** — sans lui, le full-text ferait aussi un scan complet.
- **Recherche exacte = meilleure qualité** côté dense : aucun compromis d'approximation.
- **Limite connue :** le lexical est configuré en `'english'`. Une question en français ne matchera
  pas lexicalement — mais le dense porte seul, la fusion restant correcte.

## Architecture decisions

Cette section documente **pourquoi** chaque brique du retrieval a été choisie. Elle sert de
garde-fou : avant d'ajouter une dépendance ou de changer une stratégie, on vérifie qu'on ne casse
pas un de ces choix.

### 1. Code RAG maison plutôt que LangChain complet

**Décision :** pipeline RAG écrit à la main (~1 900 lignes dans `core/`, ~3 300 avec l'API et les
scripts), LangChain utilisé uniquement via `langchain-text-splitters`.

**Pourquoi :**
- **Débogage** — à chaque étape (chunk, embedding, SQL, prompt) on peut lire et logger la donnée réelle.
  Un `Chain` opaque rend la traçabilité des erreurs de retrieval beaucoup plus difficile.
- **Schéma maison** — notre table `documents` (domain, source, chunk_index, content, embedding)
  est plus simple que les abstractions `Document`/`VectorStore` de LangChain.
- **Stabilité de l'API** — LangChain bouge vite ; le SQL et les appels `sentence-transformers` non.
- **Coût d'entrée** — on garde le splitter (le seul morceau réellement non-trivial) sans hériter
  du reste du framework.

**Quand reconsidérer :** si on ajoute des agents multi-étapes (LangGraph), ou si on a besoin de
connecteurs (PDF, Notion, web) — là l'écosystème fait gagner du temps.

### 2. pgvector plutôt qu'une base vectorielle dédiée

**Décision :** PostgreSQL + extension `pgvector`.

**Pourquoi :**
- **Un seul moteur** — vecteurs, métadonnées, full-text et conversations dans la même base : une
  seule transaction, un seul backup, un seul `docker-compose`.
- **Zéro dépendance supplémentaire** — pas de Qdrant/Weaviate/Chroma à faire tourner.
- **SQL complet** — filtres par domaine/date/source en `WHERE`, ce qu'on aurait de toute façon à
  réimplémenter ailleurs.
- **Suffisant à notre échelle** — ~7 000 chunks : un scan exact répond en quelques millisecondes.
  Aucun index vectoriel n'est installé pour l'instant (voir *Retrieval pipeline*).

**Limite assumée :** au-delà de quelques millions de vecteurs, une base dédiée serait plus rapide.
On y pensera si le corpus grossit d'un ordre de grandeur.

### 3. bge-m3 plutôt que MiniLM

**Décision :** `BAAI/bge-m3` (1024 dims) en remplacement de `all-MiniLM-L6-v2` (384 dims).

**Pourquoi :**
- **Multilingue** — questions en français, corpus en anglais : crucial pour nous.
- **Longue fenêtre** (8192 tokens) — même si nos chunks font ~1000 chars, on peut monter si besoin.
- **Pas d'instruction de requête** — contrairement à `bge-large-en`, pas de préfixe `"query: "` à gérer.
- **Trois modes natifs** (dense + sparse + ColBERT) — ouvre la porte au hybrid search et au
  reranking sans changer d'outil.
- **Qualité** — nettement au-dessus de MiniLM sur les benchmarks de retrieval.

**Coût :** 4,3 Go de poids, ~141 s au premier chargement, embeddings plus lents que MiniLM.
Acceptable, l'ingestion est ponctuelle et le retrieval reste interactif.

### 4. trafilatura plutôt que BeautifulSoup brut

**Décision :** extraction du contenu principal via `trafilatura.extract(..., output_format="markdown")`.

**Pourquoi — c'est un correctif, pas un luxe :** l'ancien scraper prenait tout le `<body>`.
Résultat mesuré sur le corpus précédent :

| Problème | Volume |
|---|---|
| Contenus présents dans >1 source (nav, « Related content », « Read more ») | 1 552 |
| Chunks < 100 chars (bruit) | 1 338 |
| Chunks au contenu exactement identique | 2 252 / 19 226 |

Conséquence concrète : sur une question, plusieurs des top-k résultats étaient **le même
boilerplate**, donc le LLM recevait du bruit répété au lieu de contenu.

`trafilatura` supprime nav/header/footer/aside et les blocs de recommandation, et sort du
Markdown avec de vrais titres — ce qui alimente directement le chunking par section.

### 5. Chunking Markdown-aware plutôt que découpe fixe

**Décision :** `MarkdownHeaderTextSplitter` (H1/H2/H3) + fallback `RecursiveCharacterTextSplitter`
pour les sections trop longues, puis filtrage et déduplication.

**Pourquoi :**
- **Cohérence sémantique** — un chunk = une idée / une sous-section. Couper tous les 500 chars
  sépare une question de sa réponse, ou mélange deux sujets.
- **Titres conservés dans le texte** (`strip_headers=False`) — le titre aide l'embedding à situer
  le passage, et le LLM à comprendre d'où vient l'extrait.
- **Filtre `MIN_CHUNK_LENGTH`** — élimine les titres orphelins et séparateurs qui polluaient le top-k.
- **Dédup à deux niveaux** — par document (dans `chunking.py`) puis globale par MD5 (dans `ingest.py`),
  pour qu'un même contenu n'occupe jamais deux places dans le contexte.

### 6. Récupération large puis MMR plutôt que top-k direct

**Décision :** récupérer `RETRIEVAL_CANDIDATES = 40` chunks, puis sélectionner `TOP_K = 8` par
**MMR** (Maximal Marginal Relevance).

**Pourquoi :**
- **Le top-k dense ne rate pas l'info, il la mal classe.** Le bon passage peut être 15ᵉ ; un
  top-5 direct le jette.
- **MMR pénalise la redondance** — sans lui, 5 résultats peuvent être 5 variantes du même paragraphe.
  `MMR_LAMBDA = 0.7` = 70 % pertinence, 30 % diversité.
- **Élargir avant de filtrer** est le principe commun à tous les RAG avancés : c'est ce pool de
  candidats qu'exploite le reranker (décision 9).

### 7. Contexte borné

**Décision :** `MAX_CONTEXT_LENGTH = 4000` caractères **par recherche**, chunks ajoutés dans
l'ordre jusqu'à la limite. Une question composée de 3 sujets envoie donc jusqu'à 12 000 caractères.

**Pourquoi :** un contexte trop long dilue l'attention du LLM et allonge la génération. On préfère
8 chunks pertinents à 30 chunks moyens. Pour les questions composées, 2 500 caractères par
recherche ont été mesurés : les documents classés 3ᵉ à 5ᵉ étaient coupés (17/21 parties
couvertes contre 20/21 avec 4 000 par recherche). Les sources affichées sous une réponse sont
exactement les passages placés dans le contexte, dans l'ordre de leurs numéros.

### 8. Hybrid search plutôt que dense seul

**Décision :** interroger en parallèle le dense (pgvector) et le lexical (Postgres full-text),
puis fusionner les deux classements par **RRF pondéré**.

**Pourquoi :**
- **Les deux méthodes échouent sur des cas complémentaires.** Le dense rate les termes rares
  (acronyme, nom de produit, chiffre) ; le lexical rate les reformulations. Mesuré sur notre
  corpus : pour la requête `interpretability`, **26 des 40 candidats lexicaux sont absents du
  top-40 dense**.
- **Postgres FTS plutôt que BM25 de LangChain** — même moteur que les vecteurs, index GIN,
  filtres `domain` en SQL, rien à resynchroniser. `rank_bm25` exige un index **en RAM reconstruit
  à chaque démarrage**.
- **RRF plutôt qu'une somme pondérée de scores** — insensible à l'échelle des scores, donc pas de
  normalisation fragile. Un seul paramètre à régler.
- **`LEXICAL_WEIGHT = 0.5`** — `ts_rank_cd` n'est pas BM25 : il survalorise les mots fréquents du
  corpus (« model », « standard »). Constaté : à `1.0`, un chunk hors sujet entrait dans le top-8 ;
  à `0.5`, il sort.

**Limites assumées :**
- `ts_rank_cd` n'a pas la saturation de fréquence de BM25. Le reranker (décision 9) corrige
  ce bruit résiduel.
- Configuration `'english'` : une question française ne matche pas lexicalement. Le dense porte
  alors seul, la fusion restant cohérente.
- Le mode **sparse natif de bge-m3** serait plus fidèle, mais impose de stocker des vecteurs creux
  et un moteur capable de les interroger. Reporté.

### 9. Reranker cross-encoder plutôt que similarité de vecteurs seule

**Décision :** après la fusion RRF, re-trier les 40 candidats avec `BAAI/bge-reranker-v2-m3`,
puis sélectionner les 8 finaux par MMR.

**Pourquoi :**
- **Un bi-encoder (bge-m3) encode la question et le chunk séparément** : il compare deux points
  dans l'espace vectoriel sans jamais lire les deux ensemble. Un **cross-encoder** lit
  `(question, chunk)` dans la même passe : il juge la pertinence réelle.
- C'est ce qui élimine le bruit lexical résiduel — par exemple un chunk qui matche les mots
  « model », « hardware », « standard » sans parler du *Model Hardware Standard*.
- **Coût O(n)** (un forward par candidat) : d'où son usage en dernière étape sur 40 candidats,
  jamais sur les 7 000 chunks du corpus.

**Pourquoi MMR reste après le reranker :** le cross-encoder va naturellement remonter plusieurs
chunks du **même** document (ils sont tous pertinents). Sans MMR, le contexte redevient redondant.
Le reranker remplace le *signal de pertinence*, pas la *diversification*.

**Sûreté :** `RERANK_ENABLED = False` restaure exactement le comportement précédent. Si le modèle
ne charge pas (mémoire, réseau), un warning est émis et les scores RRF sont conservés — la
recherche continue de fonctionner.

**Détail qui compte :** les scores du reranker sont normalisés en **min-max** avant MMR, pas
divisés par le max. Sinon tous les scores restent tassés près de 1 et la pénalité de redondance
(0,3) domine : un chunk hors sujet mais divers bat un chunk pertinent mais redondant. Constaté
sur `Model Hardware Standard` — deux chunks hors sujet entraient dans le top 5.

**Coût mesuré :** 2,3 Go de poids, **+1,1 à 1,2 s par requête** sur MPS (le premier appel paie en
plus le chargement du modèle, ~7 s). Le ratio « ×15 » affiché par le script est trompeur : il
compare à une recherche sans reranker qui prend 0,1 s.

**Verdict du golden set (11/11/2026) — le reranker n'est pas rentable ici** (tableau complet dans
*Mesure de référence*) : Recall@5 1.00 → 0.95, MRR 0.84 → 0.82, et **5,7× plus cher**.
Vérification faite **sans MMR** (prendre directement son top-5) : mêmes chiffres — ce n'est donc
pas MMR qui l'annule, c'est le cross-encoder lui-même qui reclasse mal sur ce corpus.
→ `RERANK_ENABLED = False` par défaut. Le module reste en place : c'est un flag à réactiver
quand le golden set sera plus large, ou avec un autre modèle.

### 10. Golden set et évaluation

**Décision :** mesurer chaque amélioration au lieu de la juger à l'œil.

**Ce qui existe :** `eval/golden/ai_engineering.yaml` — 20 questions couvrant 5 catégories
(acronyme, bruit lexical, question naturelle, concept transverse, produit). Chaque question
liste ses documents attendus. `scripts/eval_golden.py` calcule **Recall@5**, **MRR** et la
**couverture**, et sauvegarde un JSON dans `eval/results/`.

**Pourquoi des `source` et pas des IDs de chunks :** les IDs changent à chaque re-découpage.
Le golden set doit survivre au chunking, au re-embedding et au contextual retrieval — sinon
il faut le refaire à chaque expérience.

**Validation intégrée :** le script vérifie que chaque source existe en base et que chaque
ancre est présente dans le document. Un golden set périmé échoue bruyamment au lieu de
produire des chiffres faux.

**Limite assumée :** 20 questions, c'est petit. Un écart de 0.05 = une question. Le golden set
détecte les régressions franches, pas les gains marginaux. Il s'enrichit au fil des domaines.

**Ce que ça a déjà changé :** le reranker a été désactivé sur la base de ces chiffres
(décision 9) — alors qu'il « semblait » meilleur à l'œil sur les tests manuels.

**Pourquoi :** sans mesure, chaque changement (hybrid, reranker, contextual retrieval) est une
impression subjective. On ne peut pas améliorer ce qu'on ne mesure pas.

## Roadmap

- [x] **0. Nettoyage des données** — trafilatura, chunking Markdown, dédup, filtre de bruit
- [x] **1. Diversité** — MMR sur un pool élargi de candidats
- [x] **2. Hybrid search** — dense (pgvector) + lexical (Postgres `tsvector`/`ts_rank_cd`), fusion **RRF**
- [x] **3. Reranker** — `bge-reranker-v2-m3` implémenté, **désactivé** (mesuré sans gain)
- [ ] **4. Contextual Retrieval** — préfixer chaque chunk d'un résumé du document avant embedding
- [x] **5. Évaluation** — golden set 20 questions, Recall@5 / MRR / couverture
- [ ] **6. Variantes de chunking** — tables séparées, comparées sur le golden set
- [x] **7. Interface web et API** — chat local et passages consultables
- [x] **8. Conversations persistantes en local** — stockage PostgreSQL et réouverture des chats
- [x] **8b. Liens vers les sources** — chaque réponse cite les articles anthropic.com utilisés
- [x] **8c. Compréhension, passe 1** — salutations et remerciements répondus sans recherche
- [x] **8d. Titres de conversation** — résumé court du premier échange, généré une fois
- [x] **8e. Compréhension, passe 2** — questions composées : une recherche par sujet, citations [n]
- [x] **8f. Compréhension, passe 3** — questions de suivi réécrites avec l'historique avant la recherche
- [x] **8g. Espace de travail** — barre de modules, thème clair et sombre, panneau de contexte (recherches et sources)
- [x] **8h. Réponses en streaming** — texte affiché mot à mot, arrêt, régénération, renommer et supprimer un chat
- [ ] **9. Authentification multi-utilisateur** — accès aux conversations par compte

> **Ordre choisi :** données propres → diversité → hybrid → rerank → **mesure** → contexte.
> Un reranker ne sauve pas un corpus pollué : nettoyer d'abord est le gain le plus rentable.
> Et sans golden set, on ne sait pas si une couche aide — le reranker en est la preuve.

## Development

### Tests unitaires

```bash
venv/bin/pip install -r requirements-dev.txt   # une fois : ajoute pytest
venv/bin/python -m pytest                      # toute la suite (~2 s)
venv/bin/python -m pytest tests/test_context.py -v   # un fichier, test par test
```

Les tests ne demandent ni PostgreSQL ni Ollama : les appels au modèle et à la base sont
remplacés par des doublures (`monkeypatch`). Ils complètent les scripts d'évaluation :
un test vérifie qu'une règle du code reste vraie (ex. une recherche n'apparaît qu'une fois),
une évaluation mesure la qualité sur des données (ex. Recall@5).

| Fichier | Ce qu'il protège |
|---|---|
| `tests/test_context.py` | numérotation des documents [n], budget par recherche, passages non répétés |
| `tests/test_understanding.py` | nettoyage et plafond des recherches, règle de réparation, repli sûr si le modèle échoue |
| `tests/test_history.py` | fenêtre en échanges complets, historique compact et complet |
| `tests/test_titles.py` | nettoyage des titres, titre provisoire gardé si la génération échoue |
| `tests/test_api.py` | routes de l'API : recherches sauvegardées, titre généré une fois, requête rejouée, erreur 503 |

### Adding New Documents

1. Place markdown files in `data/raw/ai_engineering/`
2. Run ingestion: `python scripts/ingest.py`

L'ingestion est **idempotente** : les sources déjà présentes sont ignorées, et tous les inserts
se font dans une seule transaction (interrompre le script ne laisse jamais de données partielles).

### Tuning the Pipeline

**Tous les paramètres du système se trouvent dans un seul fichier : `core/config.py`**

| Paramètre | Rôle | Défaut |
|---|---|---|
| `EMBEDDING_MODEL_NAME` | Modèle d'embedding | `BAAI/bge-m3` |
| `EMBEDDING_DIMENSION` | Taille du vecteur (doit matcher le modèle **et** `schema.sql`) | `1024` |
| `EMBEDDING_BATCH_SIZE` | Taille de lot d'encodage | `16` |
| `EMBEDDING_NORMALIZE` | Normalise les vecteurs (requis pour cosine) | `True` |
| `EMBEDDING_MAX_SEQ_LENGTH` | Tokens max pris en compte par le modèle | `512` |
| `CHUNK_SIZE` | Taille max d'un chunk (caractères) | `1000` |
| `CHUNK_OVERLAP` | Chevauchement entre chunks | `150` |
| `MIN_CHUNK_LENGTH` | En dessous → chunk ignoré | `150` |
| `TOP_K` | Chunks finaux envoyés au LLM | `8` |
| `RETRIEVAL_CANDIDATES` | Candidats denses récupérés avant fusion | `40` |
| `MMR_LAMBDA` | 0 = diversité max, 1 = pertinence pure | `0.7` |
| `HYBRID_ENABLED` | Active dense + lexical (sinon dense seul) | `True` |
| `LEXICAL_CANDIDATES` | Candidats full-text récupérés | `40` |
| `RRF_K` | Constante de fusion RRF | `60` |
| `LEXICAL_WEIGHT` | Poids du lexical dans la fusion | `0.5` |
| `RERANK_ENABLED` | Active le cross-encoder (sinon scores RRF) | `False` |
| `RERANK_MODEL` | Modèle de reranking | `BAAI/bge-reranker-v2-m3` |
| `RERANK_CANDIDATES` | Candidats envoyés au cross-encoder | `40` |
| `MAX_CONTEXT_LENGTH` | Longueur max du contexte, par recherche (caractères) | `4000` |
| `LLM_MODEL` | Modèle Ollama | `llama3.2` |
| `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` | Génération | `0.7` / `1024` |
| `LLM_NUM_CTX` | Fenêtre de contexte des réponses, en tokens (Ollama : 4096 par défaut) | `8192` |
| `HISTORY_EXCHANGES` | Échanges complets (question + réponse) transmis au pipeline | `3` |
| `HISTORY_ANSWER_CHARS` | Début de chaque réponse lu par la compréhension | `300` |
| `UNDERSTANDING_ENABLED` | Classe chaque message avant la recherche (sinon tout part en recherche) | `True` |
| `UNDERSTANDING_MODEL` | Modèle de compréhension (classification, découpage), des titres et des réponses de conversation | `qwen2.5:7b` |
| `DEFAULT_DOMAIN` | Domaine par défaut | `ai_engineering` |

> **Changer de modèle d'embedding :** modifier `EMBEDDING_MODEL_NAME` **et** `EMBEDDING_DIMENSION`
> (ainsi que la colonne dans `core/db/schema.sql`), vider la table, puis relancer
> `python scripts/ingest.py`. Les embeddings de deux modèles ne sont pas comparables.

Les prompts se modifient dans `core/generation/prompts.py`.

## Troubleshooting

| Symptôme | Cause probable | Solution |
|---|---|---|
| `could not connect to server` | Postgres arrêté | `docker compose up -d` puis `docker ps` |
| `relation "documents" does not exist` | Volume créé avant `schema.sql` | `docker compose down -v && docker compose up -d` |
| `Connection refused` sur Ollama | `ollama serve` non lancé | `ollama serve` (ou ouvrir l'app Ollama) |
| Ingestion très lente au 1er batch | téléchargement + compilation MPS | attendre, c'est normal (~2–3 min) |
| `MPS backend out of memory` | lots trop gros | baisser `EMBEDDING_BATCH_SIZE` dans `core/config.py` |
| Modèle qui se re-télécharge | cache HF vidé / autre `HF_HOME` | vérifier `~/.cache/huggingface/hub/models--BAAI--bge-m3` |
| `Ctrl+C` pendant l'ingestion | — | **sans risque** : transaction unique, rien n'est écrit |
| Résultats hors sujet | bruit lexical résiduel / terme rare | ajuster `LEXICAL_WEIGHT` ou `RERANK_CANDIDATES` |

> **Astuce macOS :** l'ingestion dure ~7 min et la veille peut interrompre le process.
> Préfixez par `caffeinate -i python scripts/ingest.py`.

## License

MIT — voir [`LICENSE`](LICENSE).
