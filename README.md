# DépannIA

[![CI](https://github.com/Ahmed-BA-hub/depannia/actions/workflows/ci.yml/badge.svg)](https://github.com/Ahmed-BA-hub/depannia/actions/workflows/ci.yml)

Assistant de dépannage pour les conseillers du service après-vente d'électroménager et pour les clients : il cherche dans les notices officielles des appareils (en anglais), trouve la notice du bon appareil où qu'il soit nommé dans la question, et répond en 5 étapes maximum, en anglais, avec la page de la notice citée.

Projet Fédérateur BD-BI-3 · Axe RAG hybride · Équipe : Ahmed et Achref.

## Vision produit

- **Utilisateur :** le conseiller du service après-vente d'une enseigne d'électroménager (persona : Sami), qui répond aux appels des clients ; et le client lui-même.
- **Problème :** pour chaque appel (« my dishwasher shows E02 »), il faut trouver la notice du bon modèle parmi des centaines de PDF, puis la bonne page : environ 5 à 10 minutes par appel (estimation). Une erreur peut faire déplacer un technicien pour rien. Et chaque modèle a ses propres codes : une eau qui ne s'évacue pas s'affiche OE sur le lave-linge LG F4V309WNW, E:18 sur le Bosch WAU28460MY et E:30 / -80 sur le Bosch WGG25402GB.
- **Solution :** DépannIA repère l'appareil dans la question (n'importe où, sans champ à remplir), cherche dans sa notice (recherche hybride : par le sens et par les mots exacts), garde les 5 meilleurs passages, en fait lire les 3 premiers au modèle et rédige la solution en 5 étapes maximum, chaque étape citant sa page. Sans modèle nommé, il ne devine pas : il demande la marque et le modèle, car les codes changent d'un appareil à l'autre.
- **Langue :** tout est en anglais : les notices (version officielle disponible pour les 13 modèles), les questions et les réponses. Le reranker du cours, `bge-reranker-base`, est fait pour l'anglais et le chinois : une question en français peut être refusée, sauf si elle cite un code E de la notice (« E06 »).
- **Garde-fou :** si la notice ne contient pas la réponse, DépannIA répond « The manuals don't allow me to conclude on this question. » au lieu d'inventer ; pour une marque dont il n'a pas la notice, il le dit.
- **Objectifs :** Recall@5 ≥ 80 %, Faithfulness ≥ 0,85, Answer Relevance ≥ 0,80, premier mot affiché en moins de 0,8 s. Tous atteints sauf Faithfulness, de peu (0,82 ; 0,836 en moyenne sur 6 ordres de questions) : résultats dans `docs/fiche_evaluation_ia.md`.

## Schéma d'architecture

```mermaid
flowchart LR
  subgraph P1["1. Préparation, une seule fois"]
    A["13 notices PDF<br>data/raw"] --> B["Lecture en colonnes, nettoyage<br>chunks de 512 tokens"] --> C["Vecteurs bge-m3 (Ollama)<br>1024 dimensions"] --> D[("Qdrant")]
  end
  subgraph P2["2. À chaque question"]
    Q["Question libre<br>site Next.js"] --> F["API FastAPI"]
    F --> V["Modèle lu dans la question<br>(sinon, DépannIA le demande)"]
    V --> H["Recherche hybride<br>vecteurs + BM25, fusion RRF"]
    H --> R["Reranker bge-reranker-base (TEI)<br>20 chunks vers 5"] --> G["Gemma 3 4B (Ollama)"] --> S["Réponse en streaming SSE<br>avec les sources"]
    F --> PG[("PostgreSQL<br>historique")]
  end
  D --> H
```

## Matrice des responsabilités

| Livrable | Séance | Responsable | En appui |
| :--- | :-: | :--- | :--- |
| Fiche de cadrage et backlog MoSCoW | 1 | Ahmed | Achref |
| Notices dans `data/raw/`, `docker-compose.yml` avec Qdrant | 1 → 2 | Ahmed | Achref |
| Ingestion : lecture, découpage, vecteurs, indexation dans Qdrant | 2 | Ahmed | Achref |
| Recherche hybride, reranker, évaluation Ragas | 3 | Ahmed | Achref |
| API FastAPI, streaming SSE, historique PostgreSQL | 4 | Achref | Ahmed |
| Site Next.js : discussion, sources, bouton Stop | 5 | Ahmed et Achref | — |
| Tests Pytest et GitHub Actions | 6 | Achref | Ahmed |
| Docker de production et soutenance | 7 | Ahmed et Achref | — |

Rôles : Ahmed est Lead Data / Retrieval, Achref est Lead Backend / MLOps, et le Frontend / Infra est partagé.

## Contenu du dépôt

- `docs/fiche_cadrage_projet.md` : fiche de cadrage
- `docs/matrice_moscow_backlog.md` : backlog MoSCoW
- `docs/choix_base_vectorielle.md` : choix argumenté de la base vectorielle
- `docker-compose.yml` : pour le développement, lance Qdrant (base vectorielle), PostgreSQL (historique des conversations) et le reranker (TEI, sur le GPU)
- `docker-compose.prod.yml`, `Dockerfile.backend`, `frontend/Dockerfile.frontend`, `k8s/` : la production, voir « Production (séance 7) »
- `.env.example` : modèle des variables d'environnement, à copier en `.env`
- `requirements.txt` : bibliothèques du backend seul (image Docker, et CI, qui y ajoute les outils de test) ; `requirements-dev.txt` : celles des scripts, de l'évaluation, des tests et du linter ; `ruff.toml` : réglages du linter
- `data/raw/` : les 13 notices PDF (en anglais) ; `data/raw/README.md` : leur catalogue et leurs sources
- `scripts/ingest.py` : ingestion de tout le corpus dans Qdrant
- `scripts/search_test.py` : recherche de test (top 5 avec scores cosinus, filtrée sur le modèle nommé dans la question) ; avec `--benchmark` : Recall@5 et MRR pour 256 et 512 tokens sur `data/benchmark_questions.json` → `docs/benchmark_chunking.md`
- `scripts/rag_hybrid_poc.py` : démo de l'audit 3 (top 5 avant et après reranking, temps de chaque étape, réponse) ; avec `--evaluate` : sur `data/benchmark_golden.json` (15 questions vérifiées, 3 pièges et 8 cas limites), Recall@5 et MRR, scores Ragas et latence de chaque étape face aux objectifs du cours (détail de chaque réponse dans `data/eval_results.json`) ; ces chiffres remplissent `docs/fiche_evaluation_ia.md`
- `app/` : le backend de la séance 4 (voir « API backend (séance 4) ») ; `app/services/rag_engine.py` : le moteur RAG de la séance 3 (dense + BM25, RRF, reranker, réponse de Gemma en streaming, et `query_rag`, sa version asynchrone) ; `app/core/appliances.py` : ce que partagent le moteur et les scripts : les 13 appareils (fichier, marque, modèle, type), le modèle lu dans une question (`spot_filter`), la réponse quand il manque (`not_covered`) et les vecteurs bge-m3, demandés à Ollama (`embed_texts`)
- `frontend/` : le site Next.js de la séance 5 (voir « Site web (séance 5) ») ; `docs/captures/` : ses captures d'écran
- `tests/` et `pytest.ini` : les tests (voir « Tests et intégration continue (séance 6) ») ; `docs/rapport_tests.md` : leurs résultats ; `.github/workflows/ci.yml` : la CI ; `api_tests.http` : les requêtes de l'API, prêtes à envoyer

## Gabarits du cours → nos fichiers

Chaque livrable part du gabarit de la séance (dossier `templates/` du cours), adapté à nos notices : les 3 scripts des gabarits, le module `app/services/rag_engine.py` demandé par la consigne de la séance 3, le backend `app/` de la séance 4, le site `frontend/` de la séance 5, les tests et la CI de la séance 6, puis les conteneurs de la séance 7.

| Gabarit du cours | Notre fichier | Ce qui change, et pourquoi |
| :--- | :--- | :--- |
| S1 `fiche_cadrage_projet.md`, `matrice_moscow_backlog.md` | mêmes noms, dans `docs/` | Remplis pour DépannIA ; Kubernetes passe en Should (le syllabus l'impose), Redis en Could (modèle local, pas de coût d'appel) |
| S2 `docker-compose.yml`, `.env.example` | mêmes noms | Qdrant v1.20 (la v1.9 du gabarit est trop ancienne pour le client Python actuel) ; aucun mot de passe par défaut dans le fichier ; le reranker, servi par TEI sur le GPU |
| S2 `ingest_template.py` | `scripts/ingest.py` | Le gabarit ne lit que .txt, .md et .json : ajout de la lecture des PDF (colonnes, tableaux, en-têtes retirés) ; découpage 512/64 et payload demandés par la consigne ; bge-m3 servi par Ollama (`ollama.embed`), avec les mêmes vecteurs que `SentenceTransformer` à l'arrondi près (cosinus ≥ 0,9996 sur les 792 chunks), pour que PyTorch n'entre pas dans l'image du backend (séance 7, moins de 350 Mo) ; lots de 64 envoyés en asynchrone |
| S2 `search_test_template.py` | `scripts/search_test.py` | Top 5 avec filtre sur le modèle, champ du payload (demandé par la consigne), `query_points` (l'ancien `client.search` n'existe plus) ; `--benchmark` : le rapport 256 / 512 tokens demandé avant la séance 3 |
| S3 `rag_hybrid_poc.py` | `app/services/rag_engine.py` + `scripts/rag_hybrid_poc.py` | Mêmes étapes et mêmes méthodes (`dense_search`, `sparse_search` avec `rank_bm25`, `reciprocal_rank_fusion`, `rerank`) ; même filtre de champs pour les deux recherches ; réponse de Gemma en streaming ; même cross-encoder, mais servi par TEI au lieu d'être chargé avec `CrossEncoder` ; `--evaluate` : l'évaluation sur les 15 questions de référence ; `query_rag`, la version asynchrone, sert l'API de la séance 4 |
| S3 `fiche_evaluation_ia.md` | `docs/fiche_evaluation_ia.md` | Mêmes 5 sections, remplies avec les chiffres de `rag_hybrid_poc.py --evaluate` sur les 15 questions de référence, les 3 pièges et les 8 cas limites |
| S4 `main.py`, `schemas.py`, `database.py`, `models.py`, `requirements.txt` | `app/main.py` + `app/api/routes.py`, `app/schemas/`, `app/core/config.py` + `app/core/database.py`, `app/models/chat.py`, `requirements.txt` | Le gabarit simule la réponse (`asyncio.sleep`) : ici le vrai moteur, par `query_rag`, dont les étapes lentes tournent dans des threads, donc rien ne bloque la boucle d'événements ; `/health` vérifie vraiment PostgreSQL, Qdrant, le reranker, Ollama et le moteur (le gabarit répond `True` en dur) ; aucun mot de passe dans le code (le gabarit en écrit un par défaut) ; les tables importées avant `create_all` (le gabarit n'importe jamais `models.py`, donc ne crée aucune table) ; citation sans limite de 500 caractères (le gabarit refuse un chunk entier) |
| S5 `useChatStream.ts`, `ChatWindow.tsx`, `SourceDrawer.tsx`, `AnalyticsDashboard.tsx`, `package.json` | `frontend/hooks/useChatStream.ts`, `frontend/components/`, `frontend/package.json` | Mêmes composants, corrigés : `"use client"` ajouté ; adresse de l'API lue dans `NEXT_PUBLIC_API_URL` (le gabarit appelle le site lui-même) ; plus de `"default-session"` ni de `top_k`, que notre API refuse ; au plus un rendu par rafraîchissement d'écran, et les échanges terminés ne sont pas redessinés (`memo`) ; pastilles dans le texte ; changer d'onglet ne repose plus la question (`openWhenHidden`) ; TTFT et temps total sur la même horloge ; jauge sans vert ni rouge ; sans `react-markdown`, `recharts`, `clsx` ni `tailwind-merge`, inutiles ici |
| S6 `conftest.py`, `test_rag_pipeline.py`, `test_api_endpoints.py`, `pytest.ini`, `ci.yml` | mêmes noms, dans `tests/`, à la racine et dans `.github/workflows/` | Le gabarit teste une réponse simulée et sa propre copie de la formule RRF ; ici, la vraie API et le vrai moteur, dont seuls les serveurs sont remplacés (Qdrant, TEI, Ollama, PostgreSQL) ; `top_k` refusé (422) au lieu d'être borné, car notre API n'en a pas ; pas de route `/chat/sync`, donc pas de test ; l'ordre exact des événements SSE, pas seulement leur présence ; 80 % de couverture exigés par la CI ; un seul job, pour n'installer les bibliothèques qu'une fois |
| S7 `Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.prod.yml`, `k8s-manifests.yaml` | `Dockerfile.backend`, `frontend/Dockerfile.frontend`, `docker-compose.prod.yml`, `k8s/` | Mots de passe lus dans `.env` ou dans un Secret (le gabarit les écrit dans les fichiers) ; reranker ajouté, Ollama joint sur le PC ; seuls le site et l'API publiés, sur `127.0.0.1` ; sonde de santé du site ajoutée ; `NEXT_PUBLIC_API_URL` donnée à la compilation (le gabarit la donne au lancement, trop tard pour Next.js) ; un seul processus uvicorn : deux chargeraient deux fois le moteur, et l'API attend surtout le GPU ; ni compilateur ni `curl` dans l'image ; Kubernetes : tous les Services nommés par l'Ingress existent (il manquait celui du site) ; Qdrant et PostgreSQL ajoutés en StatefulSets, chacun avec son disque, comme le demande la fiche de la séance 7 ; `livenessProbe` sans `/health`, pour qu'une panne de PostgreSQL ne redémarre pas l'API ; le contrôleur Ingress et la mesure du processeur, qui manquent à un cluster neuf, installés par `k8s/addons/` |

Test du reranker sur une paire fixe (étape de la consigne de la séance 3), dans PowerShell, une fois le conteneur lancé (étape 4 ci-dessous) :

```powershell
curl.exe -X POST http://127.0.0.1:8080/rerank -H "Content-Type: application/json" -d '{\"query\": \"My dishwasher shows E02\", \"texts\": [\"E02: water outage error, check the water supply.\", \"How to replace the oven lamp.\"]}'
```

Résultat attendu : deux scores entre 0 et 1, le meilleur d'abord : `index` 0 (la bonne réponse), nettement au-dessus de `index` 1.

## Lancer le projet

Prérequis : Python 3.12, Docker Desktop, Ollama et une carte NVIDIA RTX 40 avec 8 Go de mémoire et un pilote récent (`nvidia-smi` affiche CUDA 12.9 ou plus ; pour une RTX 30, remplacer `89-1.10` par `86-1.10` dans `docker-compose.yml` et `docker-compose.prod.yml` : l'image du reranker est compilée pour une génération de cartes).

1. Récupérer le dépôt et installer l'environnement Python :

```bash
git clone https://github.com/Ahmed-BA-hub/depannia.git
cd depannia
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
```

2. Créer le fichier `.env` à partir du modèle, puis y choisir un mot de passe :

```bash
copy .env.example .env
```

3. Télécharger les modèles servis par Ollama : bge-m3 (les vecteurs), Gemma 3 (les réponses) et Qwen 2.5 (le juge de l'évaluation) :

```bash
ollama pull bge-m3
ollama pull gemma3:4b
ollama pull qwen2.5:7b
```

4. Lancer Qdrant, PostgreSQL et le reranker :

```bash
docker compose up -d --wait
```

`--wait` rend la main quand les trois sont prêts (`healthy`). La première fois, compter plusieurs minutes : Docker télécharge l'image du reranker (3 Go à télécharger, 8 Go sur le disque), puis le conteneur télécharge son modèle (1,1 Go).

5. Indexer les 13 notices (à relancer seulement si les notices changent ; elles se téléchargent à la main, liens dans `data/raw/README.md`) :

```bash
.venv\Scripts\python scripts\ingest.py
```

Résultat attendu : une ligne par notice (pages, pages de sommaire ou d'index écartées, chunks), le total, puis le nombre de points rangés dans la collection `depannia`. Tableau de bord : http://localhost:6333/dashboard

6. Tester la recherche, en tapant les questions librement :

```bash
.venv\Scripts\python scripts\search_test.py
> My Beko BDIN38540 shows E02, what should I do?
```

Résultat attendu : la ligne `filter: model BDIN38540`, puis les 5 passages les plus proches dans la notice du BDIN38540, du meilleur score au moins bon. Une ligne vide pour quitter.

7. Comparer 256 et 512 tokens (avant la séance 3) :

```bash
.venv\Scripts\python scripts\ingest.py 256
.venv\Scripts\python scripts\search_test.py --benchmark
```

8. Séance 3 : démo du RAG hybride (avant / après reranking), puis évaluation complète :

```bash
.venv\Scripts\python scripts\rag_hybrid_poc.py
.venv\Scripts\python scripts\rag_hybrid_poc.py --evaluate
```

9. Séance 4 : l'API FastAPI, voir « API backend (séance 4) » ci-dessous.

10. Séance 5 : le site, voir « Site web (séance 5) » ci-dessous.

11. Séance 7 : toute l'application dans des conteneurs, voir « Production (séance 7) » ci-dessous.

## Le filtre : le modèle lu dans la question

On tape la question comme on veut. `spot_filter()` (`app/core/appliances.py`) y cherche l'un de nos 13 modèles (`model`), même en minuscules ou avec des espaces (« bdin 38540 » → « bdin38540 ») : la recherche se fait alors dans sa seule notice (champ indexé dans Qdrant, filtre appliqué pendant la recherche HNSW ; BM25 garde la même notice). Codes d'erreur et étapes changent d'un modèle à l'autre : pour un code, ou pour « my dishwasher », DépannIA ne devine pas le modèle. `not_covered()` le demande comme le ferait une personne, sans appeler le LLM ni montrer de source : les modèles de la marque ou du type nommés, ou l'absence de notice pour cette marque et ce type.

| Question tapée | Ce que fait DépannIA |
| :--- | :--- |
| « My Beko BDIN38540 shows E02 » | cherche dans la notice BDIN38540 et répond |
| « bdin 38540 shows E02 » (minuscules, espace) | idem : notice BDIN38540 |
| « my Bosch washing machine won't drain » | demande le modèle et liste les 3 lave-linge Bosch qu'il connaît |
| « my Beko shows E02 » | demande le modèle et liste les 6 notices Beko |
| « my dishwasher shows E02 » | rappelle les 5 marques couvertes et ses 3 lave-vaisselle, puis demande marque et modèle |
| « what does E18 mean? » | liste ses 13 appareils et demande lequel |
| « Beko BDIN38540 » (rien d'autre) | « What is the problem with your Beko BDIN38540? » |
| « how do I clean an oven? » (question générale) | cherche dans ses 2 notices de four, répond avec ses sources, puis propose de chercher dans la bonne notice |
| « my Samsung oven won't heat » | « DépannIA has no Samsung oven manual », puis cite sa seule notice Samsung (le réfrigérateur) |
| « my Whirlpool washer shows F05 » | rappelle les 5 marques couvertes (pas Whirlpool) et ses 6 lave-linge, puis demande marque et modèle |

La lecture : sans accents ni majuscules, ponctuation ignorée ; marques et types en mots entiers (« washer » n'est pas pris dans « dishwasher »). Une référence mal tapée n'est pas reconnue : DépannIA demande alors le modèle.

## La conversation et les questions générales

Une question qui nomme son modèle est cherchée telle quelle, dans sa notice : c'est le cas des 15 questions de l'évaluation. Pour les autres, `app/services/conversation.py` se sert des 10 derniers échanges, relus dans PostgreSQL grâce au `session_id` :

1. **De quel appareil parle-t-on ?** « how do I lock it for my kids? » garde le dernier modèle nommé, jusqu'à ce qu'un autre appareil le soit. « LG F4V309WNW » tout seul reprend le problème décrit juste avant.
2. **Une notice peut-elle répondre ?** Gemma dit oui ou non, en 0,1 s. Non pour « which oven is the best? », un prix ou le sport.
3. **La recherche.** D'abord avec les mots de l'utilisateur, dans la notice de son appareil. Si elle ne trouve rien, Gemma complète la question : après une question sur le tambour, « how often should I do that? » devient « How often should I clean the tub of my LG F4V309WNW washing machine? » (0,3 s). Une question générale est cherchée dans toutes les notices, ou dans celles du type et de la marque nommés.
4. **Sinon,** Gemma répond en une ou deux phrases, sans source, avec les seuls faits écrits dans son prompt : ce que DépannIA sait faire, et la conversation. Il ne répond à aucun autre sujet.

Les essais des trois prompts sont dans `docs/fiche_evaluation_ia.md`. Recharger la page commence une nouvelle conversation.

## RAG hybride (séance 3)

- **Recherche dense :** la question devient un vecteur bge-m3, calculé par Ollama ; Qdrant renvoie les 20 chunks les plus proches (cosinus), filtrés sur le modèle nommé dans la question.
- **Recherche par mots (BM25) :** `BM25Okapi` de `rank_bm25`, comme le gabarit du cours (k1 = 1,5, b = 0,75) ; mots sans accents ; codes recollés (« E:02 » = « E-02 » = « e02 ») ; références et marques laissées au filtre ; 20 chunks, même filtre.
- **Fusion RRF :** score = 1 / (60 + rang dense) + 1 / (60 + rang BM25) : pas de biais d'échelle entre cosinus et BM25 ; top 20.
- **Reranker :** `BAAI/bge-reranker-base` (cross-encoder, lit la question et le chunk ensemble), score de 0 à 1 ; top 20 → top 5 ; servi sur le GPU, en demi-précision, par TEI (Text Embeddings Inference de Hugging Face, un conteneur de `docker-compose.yml`) : le moteur lui envoie la question et les 20 chunks par HTTP (`POST /rerank`).
- **Réponse :** Gemma 3 4B via Ollama, en streaming, en anglais ; il lit les 3 meilleurs extraits du reranker (essai à 2 extraits : premier mot plus rapide, mais fidélité Ragas tombée de 0,85 à 0,78, donc 3 retenus) ; température 0 (toujours le mot le plus probable ; quelques mots peuvent changer selon ce qu'Ollama garde en cache) ; 5 étapes au plus demandées dans le prompt (dépassées 2 fois sur 18 dans l'évaluation : G08 et E6), 300 tokens au plus, étapes et conditions recopiées comme la notice les écrit, chaque fait cité [1] à [3], consignes de sécurité reprises ; un numéro cité qui n'est pas celui d'un extrait lu est retiré de la réponse, même en streaming (« [4] » ou « [14.1] » disparaît, « [2, 4] » devient « [2] ») ; refus sans appeler le modèle si le meilleur score est sous le seuil (0,03 : à mi-chemin, sur l'échelle du reranker, entre la question piège qui nomme un de nos modèles, 0,009, et la plus faible bonne réponse, 0,093, mesurées par `rag_hybrid_poc.py --evaluate`), ou s'il faut d'abord demander le modèle (voir le filtre ci-dessus). Avant d'appeler le modèle, un contrôle de couverture vérifie que la notice du modèle contient assez des mots de la question (les mots rares, pondérés par l'IDF de BM25, comptent plus) : sous 0,2, ou pour un code E absent de la notice (« E99 »), DépannIA répond par la phrase de refus suivie des sujets les plus proches et de « Is it one of these? », au lieu de laisser le modèle emprunter une procédure voisine (une fuite d'eau recevait les étapes du code E02 « filtre bouché »). Un code E présent dans la notice va toujours au modèle, même si le score du reranker est bas (question en français). La phrase de refus n'est jamais ajoutée à une vraie réponse.
- **Évaluation :** Recall@5 et MRR en dense seul, en hybride et après reranking ; Ragas (Faithfulness, Answer Relevancy, Context Recall) avec un juge local différent du générateur (`qwen2.5:7b`) ; latence de chaque étape ; résultats dans `docs/fiche_evaluation_ia.md`.

## API backend (séance 4)

`app/` est notre dossier backend (le dossier `backend/` de la fiche de la séance 4), découpé comme le demande la consigne :

- `app/main.py` : l'application FastAPI. Son lifespan, au démarrage, crée les tables si besoin, charge Gemma dans le GPU, puis le moteur RAG une seule fois ; ses gestionnaires d'erreurs renvoient un JSON propre pour 422 et 500 (jamais de trace Python envoyée au client) ; seul le site de la séance 5 (`http://localhost:3000`) peut l'appeler depuis un navigateur (CORS, jamais `*`).
- `app/api/routes.py` : les routes `GET /health`, `POST /api/v1/chat/stream` et `POST /api/v1/feedback`.
- `app/schemas/` : les DTO Pydantic v2 (`QueryRequest`, `CitationDTO`, `StreamChunkDTO`, `FeedbackRequest`, `HealthResponse`) et leurs contraintes.
- `app/core/` : `config.py` (réglages lus dans l'environnement, que remplit `.env`), `database.py` (SQLAlchemy 2.0 async avec asyncpg, une session par requête par `Depends`) et `appliances.py` (partagé avec les scripts).
- `app/models/chat.py` : les tables `chat_sessions` (une conversation), `chat_messages` (question, réponse, chunks cités et leurs pages, premier token et latence) et `chat_feedback` (l'avis de l'utilisateur sur une réponse).
- `app/services/` : `rag_engine.py` (le moteur de la séance 3 et `query_rag`), `conversation.py` (ce que Gemma fait de la conversation) et `history.py` (enregistre chaque échange terminé et chaque avis, relit les derniers échanges).

### Les routes

| Méthode | Route | Entrée | Réponse |
| :--- | :--- | :--- | :--- |
| GET | `/health` | — | `HealthResponse` : PostgreSQL (`SELECT 1`), Qdrant (comptage de la collection), le reranker (son propre `/health`) et Ollama (qui sert bge-m3 et Gemma), vérifiés à chaque appel, et le moteur chargé au démarrage ; 200 si tout répond, 503 sinon |
| POST | `/api/v1/chat/stream` | `QueryRequest` : `prompt` (3 à 1 000 caractères) et `session_id` (UUID, facultatif : celui du premier événement `status` ou de `done`, pour ranger la question avec les précédentes de la même conversation, et la comprendre grâce à elles) | flux SSE (`text/event-stream`) d'événements `StreamChunkDTO` ; 422 si l'entrée est invalide |
| POST | `/api/v1/feedback` | `FeedbackRequest` : `message_id` (celui de l'événement `done`) et `helpful` (`true` : pouce levé, `false` : pouce baissé) | 204 ; un second avis sur la même réponse remplace le premier ; 404 si la réponse n'existe pas |
| GET | `/docs` | — | Swagger : les routes, les DTO et un exemple de flux |

`QueryRequest` n'a pas d'autre champ : le modèle est lu dans la question (`spot_filter`), qui limite les deux recherches à sa notice. Un champ inconnu (`top_k`, `filters`) ou un `session_id` qui n'est pas un UUID (le « test-123 » de la consigne, le « default-session » du gabarit de la séance 5) reçoit donc un 422 : première question sans `session_id`, puis renvoyer celui que donne l'API. Les routes `/api/v1/chat/sync` et `/api/v1/history` de la diapo 8 ne sont pas faites : la persistance se montre avec psql (ci-dessous).

### Le format des événements SSE

Chaque événement est une ligne `data:` qui contient un `StreamChunkDTO` en JSON, avec seulement les champs de son type :

| `type` | Champs | Quand |
| :--- | :--- | :--- |
| `status` | `message`, et `session_id` pour le premier | deux fois : tout de suite, avant la recherche ; puis juste après `sources`, quand la rédaction commence |
| `sources` | `citations` : pour chacun des 3 meilleurs extraits du reranker ([1], [2], [3] ; Gemma les lit quand il répond, et ils sont aussi envoyés quand DépannIA refuse ou demande de préciser ; liste vide si la question ne nomme aucun de nos 13 modèles, car DépannIA demande alors le modèle sans montrer de source), `chunk_id`, `document_id`, `appliance`, `page`, `section`, `score` (reranker, de 0 à 1) et `content` (le chunk entier) | après la recherche et le reranking |
| `token` | `content` : le morceau de réponse suivant | un par morceau, pendant la génération |
| `done` | `session_id`, `message_id` (la réponse enregistrée, pour donner son avis ; absent si l'enregistrement échoue), `ttft_ms` (premier token), `total_latency_ms` | à la fin ; l'échange vient d'être enregistré dans PostgreSQL (si l'enregistrement échoue, par exemple PostgreSQL arrêté ou tout juste redémarré, l'échec est seulement journalisé) |
| `error` | `message` | à la place de `done`, si la réponse échoue en cours de route (le code HTTP 200 est déjà parti) |

Exemple réel, raccourci, pour « My Beko DFN28R22B dishwasher shows E:02 and stops washing. What is happening? » :

```text
data: {"type":"status","message":"Searching the manuals: hybrid search, then reranking...","session_id":"50cf0a9d-64a6-471f-a9e3-3a20797c39c9"}

data: {"type":"sources","citations":[{"chunk_id":"beko_dfn28r22b_39","document_id":"beko_dfn28r22b.pdf","appliance":"Beko DFN28R22B","page":34,"section":"End of programme","score":0.992,"content":"## End of programme ..."}, ...]}

data: {"type":"status","message":"Search finished, writing the answer..."}

data: {"type":"token","content":"If"}

data: {"type":"token","content":" the"}

...

data: {"type":"done","session_id":"50cf0a9d-64a6-471f-a9e3-3a20797c39c9","message_id":72,"ttft_ms":455,"total_latency_ms":1825}
```

Si le client se déconnecte (bouton Stop, Ctrl+C dans curl), le serveur ferme le moteur dès la fin de l'étape en cours : Gemma s'arrête d'écrire et rien n'est enregistré. Une réponse coupée ne se reprend pas (les événements n'ont donc pas d'`id`) : pour réessayer, le client renvoie la question, avec le même `session_id`, et reçoit une nouvelle réponse.

### Lancer et tester l'API

Si un PostgreSQL installé sur Windows occupe déjà le port 5432, ajouter `POSTGRES_PORT=5433` dans `.env` (voir `.env.example`), puis :

```bash
docker compose up -d --wait
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Le démarrage prend une dizaine de secondes (Gemma, puis bge-m3 et le moteur) ; l'API est prête à la ligne « Application startup complete ». Ensuite, dans un autre terminal PowerShell (`curl.exe`, car `curl` y est un autre outil) :

```powershell
curl.exe -N -X POST http://127.0.0.1:8000/api/v1/chat/stream -H "Content-Type: application/json" -d '{\"prompt\": \"My Beko DFN28R22B dishwasher shows E:02 and stops washing. What is happening?\"}'
curl.exe http://127.0.0.1:8000/health
docker exec depannia-postgres sh -c 'psql -U $POSTGRES_USER -d $POSTGRES_DB -c ''SELECT id, session_id, left(prompt, 40) AS prompt, chunk_ids, pages, ttft_ms, latency_ms FROM chat_messages ORDER BY id DESC LIMIT 5;'''
```

Swagger : http://127.0.0.1:8000/docs. Les mêmes requêtes sont dans `api_tests.http`.

## Site web (séance 5)

`frontend/` : Next.js 14 (App Router), TypeScript en mode strict, TailwindCSS, et `@microsoft/fetch-event-source` pour lire le flux (l'`EventSource` du navigateur n'envoie que des GET ; notre API attend un POST).

- `hooks/useChatStream.ts` : envoie la question, lit les événements SSE, garde la conversation ; Stop et les erreurs.
- `components/ChatWindow.tsx` : la page : les échanges, le champ de saisie, le bouton Send ou Stop.
- `components/ExchangeView.tsx` : une question et sa réponse, avec le curseur clignotant et les pastilles [1] [2] [3].
- `components/SourceDrawer.tsx` : le volet d'une source : document, page, section, score du reranker, texte exact du chunk avec le passage repris surligné, boutons copier et fermer.
- `components/AnalyticsDashboard.tsx` : sous chaque réponse complète, le TTFT, le temps total et le score moyen des sources.
- `components/Feedback.tsx` : à côté des métriques, l'avis de l'utilisateur : pouce levé ou baissé.

### Lancer le site

Avec Node.js 22, dans un second terminal, l'API étant lancée (ci-dessus) :

```bash
cd frontend
npm ci
copy .env.local.example .env.local
npm run dev
```

Puis ouvrir http://localhost:3000 exactement : c'est la seule adresse que l'API accepte (règle CORS). `NEXT_PUBLIC_API_URL`, dans `.env.local`, est l'adresse de l'API vue du navigateur. `npm run lint` et `npm run build` passent sans aucun avertissement.

### Comment ça marche

- **Streaming :** chaque token arrive dans un tampon (`useRef`), qui n'affiche rien par lui-même ; la réponse est redessinée au plus une fois par rafraîchissement de l'écran (`requestAnimationFrame`). Les échanges déjà terminés ne sont pas redessinés (`memo`).
- **Messages d'état :** ceux de l'API (recherche, puis rédaction), affichés jusqu'au premier mot.
- **Stop :** `AbortController` coupe la connexion ; l'API le voit et arrête Gemma. Le texte déjà écrit reste, avec la mention « Stopped », sans message d'erreur.
- **Pastilles :** une par numéro cité ; elle ouvre le volet de sa source. Gemma écrit parfois un numéro qui n'existe pas, comme [5] : le moteur le retire avant l'envoi.
- **Surlignage :** dans le volet, ce que la réponse a repris mot pour mot de l'extrait (au moins 4 mots de suite) est en jaune : on vérifie d'un coup d'œil d'où vient la réponse. Vérifié sur les 15 questions de référence.
- **Avis :** un clic sur un pouce enregistre l'avis dans la table `chat_feedback` ; il remplace l'avis précédent sur la même réponse.
- **Métriques :** le TTFT et le temps total sont mesurés dans le navigateur, de l'envoi de la question au premier mot, puis à l'événement `done`. Le score moyen est celui des 3 sources affichées. La jauge n'a qu'une couleur, sans vert ni rouge : une seule page suffit souvent, donc une bonne réponse peut avoir une moyenne basse (35 % pour la question sur le four EOB2100COX, dont la réponse est juste : 93 %, 8 % et 5 %).
- **Erreurs :** API arrêtée, question refusée (422) ou panne en cours de réponse : un message clair, le texte déjà reçu reste, et la question n'est jamais renvoyée toute seule (`fetchEventSource` le ferait chaque seconde).
- **Conversation :** aucun `session_id` à la première question, puis celui que l'API a donné ; recharger la page commence une nouvelle conversation.

### Captures d'écran

![Une réponse en cours d'écriture, avec le curseur et le bouton Stop](docs/captures/1_streaming.png)

*1. Le streaming : la deuxième réponse s'écrit mot à mot (curseur bleu) et le bouton Stop remplace Send. Ses 3 sources sont affichées avant la fin du texte.*

![Le volet d'une source, ouvert sur la page 28 de la notice, avec les mots repris en jaune](docs/captures/2_source_drawer.png)

*2. Le volet d'une source, ouvert en cliquant sur la pastille [1] : la page 28 de la notice, le score du reranker et le texte exact du chunk. En jaune, les mots repris par la réponse ; la notice répète cette phrase pour la désactivation, où elle est donc jaune aussi.*

![Une réponse complète avec ses sources, ses métriques et les deux pouces](docs/captures/3_metrics.png)

*3. Les métriques sous la réponse : TTFT, temps total et score moyen des 3 sources, puis les deux pouces pour donner son avis. Ici, 298 ms : la question avait déjà été posée, donc Ollama avait presque tout le prompt en cache. Sur les 15 questions de référence, le premier mot arrive en 425 ms en moyenne (`docs/fiche_evaluation_ia.md`).*

### Next.js 14 et la sécurité

Next.js 14, la version des gabarits du cours, ne reçoit plus de correctifs, et `npm audit` y signale des failles, dont une critique quand le serveur tourne sur Windows (CVE-2026-75604). Deux protections : `npm run dev` ne répond qu'à ce PC (`-H localhost`), et le service d'images, dont nous ne nous servons pas, est coupé (`images.unoptimized`). Avant une mise en ligne publique, il faudrait passer à la dernière version 15.5 ou 16.

## Tests et intégration continue (séance 6)

```bash
.venv\Scripts\python -m pytest -v
.venv\Scripts\python -m pytest --cov=app --cov-report=term-missing --cov-fail-under=80
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
.venv\Scripts\python -m mypy app --ignore-missing-imports
```

Résultat : 50 tests réussis en moins d'une seconde, couverture de `app/` 97 % (sorties complètes : `docs/rapport_tests.md`). Ni Docker, ni Ollama, ni GPU, ni réseau : l'API et le moteur testés sont les vrais, seuls les serveurs qu'ils appellent sont remplacés par des doublures (*mocks*).

- `tests/conftest.py` : les doublures `mock_qdrant_client` (4 chunks inventés), `mock_cross_encoder` (l'appel à TEI) et `mock_ollama` (vecteur fixe, réponse écrite en 3 morceaux) ; `engine`, notre moteur branché dessus ; `async_client`, qui appelle l'API en mémoire (`httpx.AsyncClient` et `ASGITransport`, qui ne lance pas le lifespan : la fixture donne donc le moteur à l'API).
- `tests/test_rag_pipeline.py` : la question refusée (422 : vide, trop courte, trop longue, `top_k`), la formule RRF calculée à la main, le filtre sur le modèle nommé, et les chemins du moteur : réponse normale, numéros cités qui n'existent pas, modèle à demander, sujet absent de la notice, code inconnu, score trop bas (mais un code de la notice reçoit toujours sa réponse), arrêt en cours de réponse ; puis la conversation (modèle et sujet gardés, jamais la notice d'un autre appareil) et les questions générales.
- `tests/test_api_endpoints.py` : le flux SSE (`status`, `sources`, `status`, `token`, `done`, dans cet ordre), l'enregistrement dans PostgreSQL, l'avis de l'utilisateur (enregistré, ou 404 si la réponse n'existe pas), une panne en cours de réponse, `/health` en 200 et en 503, une erreur 500 sans détail interne.
- `.github/workflows/ci.yml` : à chaque push et à chaque Pull Request, GitHub relance ces contrôles sur une machine neuve. `main` n'accepte une fusion que s'ils passent ; ce réglage est actif sur notre dépôt : Settings → Branches → règle pour `main` → « Require status checks to pass before merging » → « Ruff, Mypy and Pytest », avec « Do not allow bypassing the above settings » coché (sinon la règle ne vaudrait pas pour le propriétaire du dépôt).

Le modèle n'est pas testé ici : sa réponse change d'une formulation à l'autre. Les tests vérifient ce qui est déterministe (le code) ; la qualité des réponses se mesure à part, sur les 15 questions de référence, avec Ragas (`docs/fiche_evaluation_ia.md`).

## Production (séance 7)

Toute l'application tourne dans des conteneurs, sauf Ollama, qui reste sur le PC avec ses modèles :

```mermaid
flowchart LR
  B["Navigateur"] -->|"localhost:3000"| F
  B -->|"localhost:8000, flux SSE"| A
  subgraph C["docker-compose.prod.yml"]
    F["frontend<br>Next.js"]
    A["backend<br>FastAPI et moteur RAG"]
    A --> Q[("qdrant<br>chunks et vecteurs")]
    A --> P[("postgres<br>conversations")]
    A --> R["reranker, GPU<br>TEI, bge-reranker-base"]
  end
  A --> O["Ollama sur le PC, GPU<br>Gemma 3 4B et bge-m3"]
```

### Lancer la production

Ollama ouvert, `.env` rempli et les notices déjà indexées (étapes 1 à 5 de « Lancer le projet ») :

```bash
docker compose -f docker-compose.prod.yml up --build -d --wait
docker compose -f docker-compose.prod.yml ps
```

Résultat attendu : 5 services `Up (healthy)`. Site : http://localhost:3000 ; Swagger : http://localhost:8000/docs. Les volumes sont ceux du développement : les notices restent indexées et les conversations restent enregistrées. Pour revenir au développement (jamais avec `-v`, qui effacerait ces volumes) :

```bash
docker compose -f docker-compose.prod.yml down
docker compose up -d --wait
```

### Les images

| Image | Taille | Contenu |
| :--- | :-: | :--- |
| `depannia-backend` (`Dockerfile.backend`) | 345 Mo | Python 3.12 slim, les bibliothèques de `requirements.txt` et `app/` |
| `depannia-frontend` (`frontend/Dockerfile.frontend`) | 269 Mo | Node 22 alpine et le site compilé (`output: "standalone"`) |

Limite du cours : 350 Mo. Tailles affichées par `docker images`, qui ajoute ici la copie compressée de l'image (Docker Desktop) ; décompressé, le backend fait 249 Mo.

- **Deux étapes (multi-stage) :** la première installe et compile, la seconde ne reçoit que le résultat. `.dockerignore` ne laisse passer que `requirements.txt` et `app/` : jamais `.env`.
- **Sans root :** les deux tournent avec l'utilisateur 10001, qui ne peut modifier ni le code ni le système du conteneur.
- **Sondes de santé :** le backend n'est `healthy` que si `/health` répond 200, donc si PostgreSQL, Qdrant, le reranker et Ollama répondent aussi. Le site attend le backend, qui attend les trois autres (`depends_on`, `service_healthy`).
- **Réseau :** seuls le site et l'API sont publiés, et seulement sur ce PC (`127.0.0.1`). PostgreSQL, Qdrant et le reranker ne sont joignables que par les conteneurs de l'application.
- **Secrets :** le mot de passe vient de `.env`, au lancement ; il n'est ni dans un fichier du dépôt, ni dans une image.
- **`NEXT_PUBLIC_API_URL` :** écrite dans le JavaScript à la compilation. C'est l'adresse vue du navigateur, donc `http://127.0.0.1:8000`, pas `http://backend:8000`.

### Si un composant tombe

Vérifié en arrêtant chaque partie pendant que l'application tournait :

| Partie arrêtée | `/health` | Ce que voit l'utilisateur |
| :--- | :-: | :--- |
| PostgreSQL | 503 | La réponse complète ; l'échange n'est pas enregistré, l'échec est dans le journal de l'API |
| Qdrant ou le reranker | 503 | « The answer could not be completed. Please try again. », après environ 4 secondes |
| Ollama | 503 | Le même message, tout de suite |
| L'API | — | « No connection to the API (…). Is it running? » |

Dès que la partie revient, tout remarche, sans relancer le backend.

**Plusieurs questions à la fois :** Ollama écrit jusqu'à 3 réponses en même temps (variable Windows `OLLAMA_NUM_PARALLEL=3` sur ce PC ; 1 par défaut), les suivantes attendent leur tour. Avec 8 questions envoyées ensemble, la dernière commence après 4,4 secondes et toutes sont finies en 5,8 secondes. La limite est le GPU, pas l'API : ajouter des backends n'accélère pas les réponses (mesuré sur Kubernetes, plus bas). Au-delà de 25 questions au même instant, le reranker refuse les suivantes (512 extraits au plus, son réglage d'usine) et le site affiche « Please try again ».

### Kubernetes (option d'excellence)

La même application, déployée et testée sur le cluster de Docker Desktop (Settings → Kubernetes, type Kubeadm ; ici, Kubernetes 1.32). Docker Compose reste la démonstration principale. Dans `k8s/` :

- `1-config.yaml` : le namespace et la ConfigMap ;
- `2-servers.yaml` : Qdrant et PostgreSQL en StatefulSets, chacun avec son disque ;
- `3-app.yaml` : le backend et le site, 2 copies chacun, l'autoscaling (HPA) et l'Ingress ;
- `addons/` : les deux outils qui manquent à un cluster neuf, en versions fixées : ingress-nginx v1.15.1, l'entrée du site (sa dernière version : il n'est plus maintenu depuis mars 2026), et metrics-server v0.8.1, qui mesure le processeur pour l'HPA.

Ollama et le reranker restent sur le PC, avec le GPU : les pods les joignent à l'adresse `host.docker.internal`.

- **Adresse :** http://depannia.localhost. Les navigateurs et `curl.exe` envoient à ce PC tout nom qui finit par `.localhost` : aucun fichier `hosts` à modifier. `/api` va au backend, le reste au site ; la mise en tampon de nginx est coupée, pour que chaque mot parte aussitôt (c'est déjà le réglage par défaut de cet Ingress).
- **Secret :** aucun mot de passe dans le dépôt : une commande crée le Secret à partir de `.env`, et les pods l'attendent pour démarrer.
- **Autoscaling (HPA) :** 2 backends au moins, pour que l'un puisse tomber ou être mis à jour sans couper le service (un backend supprimé pendant 78 questions : aucune perdue) ; jusqu'à 4 quand ils dépassent 70 % du processeur demandé (50m). Cette demande est mesurée : un backend attend surtout le GPU et ne prend que 60 à 70m quand 20 questions arrivent ensemble ; avec les 250m du gabarit, la même charge s'arrête à 28 %, loin du seuil. Pas plus de 4 : tous attendent le même GPU, la vraie limite.
- **Sondes :** si PostgreSQL tombe, Kubernetes n'envoie plus de questions aux backends au bout de 30 secondes (`readinessProbe` sur `/health` ; le site affiche alors « HTTP 503 »), mais ne les redémarre pas (`livenessProbe` sur le port) : le problème ne vient pas d'eux. Dès que PostgreSQL revient, tout repart seul.

**La première fois** (PowerShell, dans le dossier du projet ; étapes 1 à 3 de « Lancer le projet » faites, Ollama ouvert, Docker Compose arrêté) :

```powershell
kubectl config use-context docker-desktop
kubectl apply -k k8s/addons
docker compose -f docker-compose.prod.yml build backend
docker build -f frontend/Dockerfile.frontend --build-arg NEXT_PUBLIC_API_URL=http://depannia.localhost -t depannia-frontend:k8s frontend
kubectl apply -f k8s/1-config.yaml -f k8s/2-servers.yaml
kubectl -n depannia create secret generic postgres-secret --from-env-file=.env
kubectl -n depannia rollout status statefulset/qdrant
kubectl -n depannia port-forward svc/qdrant 6333
```

La dernière commande ouvre l'accès au Qdrant du cluster, encore vide, et garde le terminal. Dans un autre terminal, y indexer les 13 notices (7 à 11 minutes), puis fermer l'accès avec Ctrl+C :

```powershell
.venv\Scripts\python scripts\ingest.py
```

**Démarrer**, puis ouvrir http://depannia.localhost. Une seule version à la fois, car elles partagent le reranker : la première commande arrête Docker Compose (jamais avec `-v`).

```powershell
docker compose -f docker-compose.prod.yml down
docker compose up -d --wait reranker
kubectl apply -f k8s/
kubectl -n depannia rollout status deployment/backend
```

**Montrer** (juste après le démarrage, l'HPA peut afficher `<unknown>` : sa première mesure prend une à deux minutes) :

```powershell
kubectl -n depannia get pods,svc,ingress,hpa
```

```text
NAME                            READY   STATUS    RESTARTS   AGE
pod/backend-9c964bcd7-bcrcx     1/1     Running   0          8m12s
pod/backend-9c964bcd7-kq78w     1/1     Running   0          8m5s
pod/frontend-5c57c44766-67pmv   1/1     Running   0          15m
pod/frontend-5c57c44766-dqzcn   1/1     Running   0          15m
pod/postgres-0                  1/1     Running   0          94s
pod/qdrant-0                    1/1     Running   0          33m

NAME               TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)    AGE
service/backend    ClusterIP   10.101.191.99    <none>        8000/TCP   15m
service/frontend   ClusterIP   10.107.83.226    <none>        3000/TCP   15m
service/postgres   ClusterIP   10.108.88.246    <none>        5432/TCP   33m
service/qdrant     ClusterIP   10.106.169.224   <none>        6333/TCP   33m

NAME                                 CLASS   HOSTS                ADDRESS     PORTS   AGE
ingress.networking.k8s.io/depannia   nginx   depannia.localhost   localhost   80      15m

NAME                                          REFERENCE            TARGETS       MINPODS   MAXPODS   REPLICAS   AGE
horizontalpodautoscaler.autoscaling/backend   Deployment/backend   cpu: 6%/70%   2         4         2          15m
```

**Charger :** 500 questions, 20 à la fois (le reranker refuse au-delà de 25), pendant environ 3 minutes :

```powershell
curl.exe -s -Z --parallel-max 20 -o NUL "http://depannia.localhost/api/v1/chat/stream?n=[1-500]" --json '{\"prompt\": \"How do I activate the child lock on my Beko BFLB1010W washing machine?\"}'
```

Pendant ce temps, dans un autre terminal, la même commande `kubectl get` montre 2 backends de plus (sur Docker Desktop, l'HPA ne regarde la charge qu'une fois par minute : compter 1 à 2 minutes) :

```text
NAME                            READY   STATUS    RESTARTS   AGE
pod/backend-9c964bcd7-bcrcx     1/1     Running   0          10m
pod/backend-9c964bcd7-kq78w     1/1     Running   0          10m
pod/backend-9c964bcd7-mgxf4     1/1     Running   0          62s
pod/backend-9c964bcd7-rbkxp     1/1     Running   0          62s
pod/frontend-5c57c44766-67pmv   1/1     Running   0          17m
pod/frontend-5c57c44766-dqzcn   1/1     Running   0          17m
pod/postgres-0                  1/1     Running   0          3m35s
pod/qdrant-0                    1/1     Running   0          35m

NAME               TYPE        CLUSTER-IP       EXTERNAL-IP   PORT(S)    AGE
service/backend    ClusterIP   10.101.191.99    <none>        8000/TCP   17m
service/frontend   ClusterIP   10.107.83.226    <none>        3000/TCP   17m
service/postgres   ClusterIP   10.108.88.246    <none>        5432/TCP   35m
service/qdrant     ClusterIP   10.106.169.224   <none>        6333/TCP   35m

NAME                                 CLASS   HOSTS                ADDRESS     PORTS   AGE
ingress.networking.k8s.io/depannia   nginx   depannia.localhost   localhost   80      17m

NAME                                          REFERENCE            TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
horizontalpodautoscaler.autoscaling/backend   Deployment/backend   cpu: 64%/70%   2         4         4          17m
```

Le travail se répartit : chaque backend passe de 122 % à 64 % du processeur demandé. Les 500 questions ont toutes eu leur réponse, mais pas plus vite, 2,5 par seconde avec 2 comme avec 4 backends : la limite est le GPU. Cinq minutes après la charge, l'HPA revient seul à 2 backends.

![Le site servi par le cluster, à l'adresse depannia.localhost](docs/captures/4_kubernetes.png)

*4. Le site servi par le cluster, à l'adresse depannia.localhost : une réponse complète, ses sources et ses métriques. Ici, 235 ms : la question avait déjà été posée, donc presque tout le prompt était en cache.*

**Arrêter :** les pods s'arrêtent, les disques gardent les notices et les conversations.

```powershell
kubectl -n depannia scale deployment,statefulset --all --replicas=0
docker compose stop reranker
```

« Démarrer » relance tout, sans rien réindexer. Ne jamais lancer `kubectl delete -f k8s/` : les disques partiraient avec le namespace, comme avec `down -v`.

## Checklist de la démonstration

Avant le passage :

- [ ] PC branché, notebooks et autres applications qui se servent du GPU fermés (Gemma, bge-m3 et le reranker occupent la carte de 8 Go).
- [ ] Ollama ouvert, puis `docker compose -f docker-compose.prod.yml up -d --wait` ; `docker compose -f docker-compose.prod.yml ps` : 5 services `Up (healthy)`.
- [ ] http://localhost:3000 et http://localhost:8000/docs ouverts ; une première question posée, pour vérifier.
- [ ] Un terminal dans le dossier du projet, prêt pour `.venv\Scripts\python -m pytest -v`.
- [ ] GitHub ouvert sur la Pull Request et l'onglet Actions (workflow vert) ; les diapositives prêtes.

Pendant la démonstration :

1. « How do I activate the child lock on my Beko BFLB1010W washing machine? » : le streaming, les 3 sources, puis la pastille [1] (document, page, score, texte exact du chunk) et les métriques.
2. Une seconde question, coupée avec Stop : la réponse s'arrête net (`docker logs depannia-backend` ne montre aucune erreur, rien n'est enregistré).
3. Les garde-fous : « My dishwasher shows E02 » (DépannIA demande le modèle), « How much does a new Beko BDIN38540 dishwasher cost? » (refus sans inventer).
4. La persistance : la commande `psql` de « Lancer et tester l'API ».
5. `pytest -v`, puis la Pull Request et son workflow vert.
6. En option, à la fin, car cela arrête Docker Compose : Kubernetes, « Démarrer » puis « Montrer » (section Kubernetes).

## Ingestion : corpus et découpage

- **Corpus :** 13 notices officielles en anglais, 5 marques, 4 types d'appareils, 585 pages (catalogue : `data/raw/README.md`). Les chiffres exacts (chunks par taille) sont affichés par `ingest.py` et repris dans `docs/benchmark_chunking.md`.
- **Lecture :** PyMuPDF, page par page : blocs de texte remis dans l'ordre des colonnes ; en-têtes, pieds de page et numéros de page retirés (un texte répété au bord haut ou bas de 4 pages ou plus de la même notice : « EN / 12 », « English 63 ») ; tableaux à bordures gardés en Markdown ; titres repérés (gras ou plus grand), sauf les mentions comme NOTE ou WARNING ; pages de sommaire et d'index écartées (13 pages).
- **Nettoyage :** normalisation NFKC (ligatures « ﬁ », espaces insécables et espaces larges), puces dessinées avec des polices d'icônes remplacées par « - », caractères invisibles retirés, mots coupés en fin de ligne recollés s'ils existent ailleurs dans le corpus (2 392 sur 2 500 : « main-|tenance » → « maintenance », mais « after-sales » reste intact).
- **Découpage :** `RecursiveCharacterTextSplitter`, 512 tokens maximum et 64 tokens de chevauchement (recommandé par la consigne de la séance 2 pour les textes longs avec sous-titres), mesurés avec le tokenizer de bge-m3, en coupant d'abord avant les titres. Chaque page est découpée à part : un chunk ne dépasse jamais sa page, donc son numéro de page est exact pour la citation.
- **Métadonnées (payload, 12 champs) :** `doc_id`, `chunk_id`, `content` (le texte du chunk), `source` et `sha256` (le fichier et son empreinte), `page` et `section` (pour la citation), `title`, `brand`, `model`, `category` (l'appareil) et `date` (date d'ingestion). Le filtre se fait sur `model`, champ indexé dans Qdrant.
- **Qdrant :** vecteurs de 1024 dimensions, distance cosinus, index HNSW (m = 16, ef_construct = 100), identifiants stables (uuid5 du `chunk_id`), insertion asynchrone par lots de 64.

## Sécurité

Le fichier `.env` n'est jamais envoyé sur GitHub : il est listé dans `.gitignore`. Seul `.env.example`, avec une fausse valeur, est dans le dépôt. Les notices appartiennent à leurs fabricants : elles servent uniquement à ce projet pédagogique.
