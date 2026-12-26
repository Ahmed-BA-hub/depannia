# Backlog Technique MoSCoW — DépannIA
## Découpage Agile des User Stories & Critères d'Acceptation

---

## 1. MUST HAVE (Indispensables pour la Livraison Finale S7)

| ID | User Story Technique | Critères d'Acceptation (DoD) | Séance Cible |
| :-: | :--- | :--- | :-: |
| **US-01** | **Ingestion & Chunking des notices**<br>En tant que Data Engineer, je veux découper chaque notice PDF en chunks propres et étiquetés pour retrouver la bonne page du bon modèle. | - Script `scripts/ingest.py` : une notice illisible est sautée avec un message, sans arrêter l'ingestion ; sans aucun chunk lu, Qdrant n'est pas modifié.<br>- Lecture dans l'ordre de lecture (colonnes), nettoyage (espaces insécables, caractères invisibles, mots coupés), en-têtes et pieds de page retirés, pages de sommaire et d'index écartées, tableaux à bordures gardés en Markdown, titres de section.<br>- Recursive Character, 512 tokens, chevauchement 64, comparé à 256 (Recall@5 et MRR sur 10 questions, `docs/benchmark_chunking.md`).<br>- Payload (12 champs) : `doc_id`, `chunk_id`, `content`, `source`, `sha256`, `page`, `section`, `title`, `brand`, `model`, `category`, `date` ; chaque page découpée à part (numéro de page exact pour la citation).<br>- 100 % des notices de `data/raw/` indexées. | **S2** |
| **US-02** | **Indexation vectorielle Qdrant (HNSW) & recherche de contrôle**<br>En tant que système RAG, je veux insérer les vecteurs bge-m3 dans Qdrant pour accélérer la recherche sémantique. | - Qdrant et PostgreSQL démarrés via Docker Compose (volumes nommés, health checks).<br>- Index HNSW (m = 16, ef_construct = 100), distance Cosine, 1024 dimensions ; index de filtre sur `model`.<br>- Insertion asynchrone par lots de 64.<br>- Identifiants UUID stables (uuid5 du `chunk_id`) : relancer l'ingestion ne crée aucun doublon.<br>- `python scripts/search_test.py` : on tape les questions librement (ou `--query "…"`) ; le modèle est lu dans la question (sans modèle : les 13 notices) et le script affiche le filtre, le top 5 (score cosinus, notice, page, section) et le temps de chaque étape. | **S2** |
| **US-03** | **Recherche hybride & Reranking**<br>En tant que conseiller, je veux que la recherche comprenne le sens de ma question et trouve aussi les codes exacts (E:02). | - Filtre lu n'importe où dans la question : le `model` (référence sans tenir compte des majuscules ni des espaces) ; le même filtre pour Qdrant et BM25 ; sans modèle reconnu, aucune réponse au hasard : DépannIA rappelle les marques couvertes et les modèles de la marque ou du type nommés, puis demande le modèle. Test : 10 questions de référence → 10/10 filtres sur le bon modèle.<br>- Top 20 dense (Qdrant) + top 20 BM25, fusion RRF (k = 60).<br>- Cross-encoder `bge-reranker-base` : top 20 → top 5 en moins de 150 ms, score normalisé entre 0 et 1.<br>- Recall@5 mesuré $\ge 80\%$ ; Recall@5 et MRR avant et après reranking sur les mêmes questions, avec un exemple avant/après dans `docs/fiche_evaluation_ia.md`.<br>- Latence mesurée à chaque étape (vecteur, Qdrant, BM25, RRF, reranker), sur le PC de démo, modèles chargés.<br>- Démo `scripts/rag_hybrid_poc.py` : top 5 dense, BM25, avant (RRF) et après reranking, puis la réponse en streaming. | **S3** |
| **US-04** | **API FastAPI & Schémas Pydantic v2**<br>En tant qu'application cliente, je veux interroger l'API via des endpoints typés et validés. | - Schémas stricts : `QueryRequest` (question de 3 à 1 000 caractères, `session_id` facultatif ; le modèle est lu dans la question) et `StreamChunkDTO` (un événement du flux).<br>- Code HTTP 422 si la question est vide ou trop longue ; erreurs 422 et 500 renvoyées en JSON, sans trace Python.<br>- Aucun appel bloquant dans les routes (le moteur tourne dans des threads avec `anyio.to_thread` ; PostgreSQL a un client asynchrone) ; modèles chargés une seule fois dans le lifespan.<br>- Endpoint `/health` qui vérifie vraiment Qdrant, PostgreSQL, le reranker et Ollama ; CORS limité à `http://localhost:3000`.<br>- Documentation OpenAPI / Swagger (`/docs`) sans schéma vide. | **S4** |
| **US-05** | **Réponse en streaming SSE avec citations**<br>En tant que conseiller, je veux lire la réponse mot par mot, avec ses sources, pour ne pas attendre. | - Endpoint `/api/v1/chat/stream` (événements status, sources, token, done), démontré avec `curl -N`.<br>- Time-to-First-Token $< 800$ ms, mesuré côté client, de l'envoi de la question au premier mot (recherche et reranker compris).<br>- Réponse « The manuals don't allow me to conclude on this question. » si le meilleur score est sous le seuil. | **S4 / S5** |
| **US-06** | **Interface web Next.js**<br>En tant que conseiller, je veux poser ma question et vérifier chaque source en un clic. | - Chat en streaming (états idle, loading, error), curseur clignotant, bouton Stop qui coupe la connexion.<br>- Pastilles [1] à [3] ouvrant le volet des sources (notice, page, section, score, texte exact du chunk, bouton copier).<br>- Bandeau de mesures : TTFT, latence totale, score de confiance moyen.<br>- Zéro rechargement de page, zéro warning TypeScript. | **S5** |
| **US-07** | **Assurance Qualité & CI/CD**<br>En tant que Lead Developer, je veux que chaque commit déclenche les tests et le linter. | - Au moins 4 tests Pytest avec mocks (modèle, Qdrant, reranker), dont un test du flux SSE (httpx + ASGITransport), en moins de 3 s.<br>- Couverture de code $\ge 80\%$ (`pytest --cov`).<br>- Ruff (check et format) et mypy sans erreur.<br>- GitHub Actions vert sur chaque Pull Request ; `main` protégée : aucune fusion si la CI échoue. | **S6** |
| **US-08** | **Conteneurisation de Production**<br>En tant qu'ingénieur DevOps, je veux lancer tout le système avec un Docker Compose de production sécurisé. | - Dockerfiles multi-stage, utilisateur non-root, image backend < 350 Mo.<br>- `docker-compose.prod.yml` : tous les services `healthy` ; la démo finale tourne depuis les conteneurs.<br>- Secrets injectés uniquement par variables d'environnement. | **S7** |
| **US-09** | **Évaluation Ragas sur un jeu de référence**<br>En tant que Data Scientist, je veux mesurer la qualité des réponses avec des chiffres, après chaque changement. | - `data/benchmark_golden.json` : 15 triplets (question, contexte, réponse de référence) vérifiés à la main dans les 13 notices, plus 3 questions pièges (un prix, une question hors sujet, une marque sans notice).<br>- Faithfulness $\ge 0.85$, Answer Relevance $\ge 0.80$ et Context Recall $\ge 0.80$ : moyennes sur les 15 questions réelles, calculées par un script ; juge local via Ollama, température 0, nommé dans `docs/fiche_evaluation_ia.md`.<br>- Questions pièges comptées à part : 100 % refusées.<br>- Résultats et latence par étape dans `docs/fiche_evaluation_ia.md`. | **S3** |
| **US-10** | **Historique des conversations (PostgreSQL)**<br>En tant que responsable du SAV, je veux retrouver chaque question, sa réponse et ses sources. | - SQLAlchemy 2.0 asynchrone + asyncpg ; écriture une fois la réponse terminée : le TTFT reste < 800 ms.<br>- Tables : `chat_sessions` (une conversation) et `chat_messages` (question, réponse, identifiants et pages des chunks cités, TTFT, latence).<br>- Preuve en direct avec `psql`. | **S4** |

---

## 2. SHOULD HAVE (Forte Valeur Ajoutée)

| ID | User Story Technique | Critères d'Acceptation | Séance Cible |
| :-: | :--- | :--- | :-: |
| **US-11** | **Traçabilité de chaque question (observabilité)**<br>En tant que responsable IA, je veux tracer chaque étape pour trouver ce qui ralentit ou ce qui fait halluciner. | - Une trace par question dans PostgreSQL : latence par étape (vecteur, Qdrant, BM25, RRF, reranker, TTFT), chunks avant et après reranking avec leurs scores, prompt envoyé, tokens d'entrée et de sortie, modèle, coût (0 $ en local).<br>- Trace écrite après l'événement done : le TTFT reste < 800 ms. | **S3 / S4** |
| **US-12** | **Citations mises en évidence & avis du conseiller**<br>En tant que conseiller, je veux voir le passage exact qui justifie chaque étape et dire si la réponse m'a aidé. | - Le passage cité est surligné dans le volet des sources.<br>- Boutons 👍 / 👎 sous chaque réponse, enregistrés dans PostgreSQL. | **S5** |
| **US-13** | **Mémoire de la conversation**<br>En tant que conseiller, je ne veux pas répéter la référence de l'appareil à chaque question. | - Le filtre de la question est gardé pour la session (`session_id`, PostgreSQL) et sert aux questions suivantes, jusqu'à ce qu'un autre appareil soit nommé.<br>- Le volet des sources affiche toujours l'appareil utilisé. | **S4** |
| **US-14** | **Déploiement Kubernetes**<br>En tant qu'ingénieur DevOps, je veux que l'API suive la charge automatiquement. | - Deployment, StatefulSet, Service, Ingress Nginx et HPA (2 à 4 répliques) ; mots de passe dans un Secret, pas dans une ConfigMap.<br>- Démo : `kubectl get pods,svc,ingress,hpa`. | **S7** |

---

## 3. COULD HAVE (Options)

| ID | User Story Technique | Critères d'Acceptation |
| :-: | :--- | :--- |
| **US-15** | **Cache sémantique Redis** | Question déjà posée (similarité cosinus > 0.95) servie en moins de 50 ms. |
| **US-16** | **Lecture des tableaux en image des notices** | Extraction des tableaux de codes erreur présents sous forme d'image. |

*Écarts au gabarit du cours :* Kubernetes passe en Should, car le syllabus l'impose et la soutenance S7 le note ; le cache Redis passe en Could, car le modèle est local (aucun coût d'appel à économiser).

---

## 4. WON'T HAVE (Exclus du Périmètre)

- Entraînement ou fine-tuning d'un modèle de langage.
- Application mobile native (l'interface web responsive suffit).
- Facturation SaaS et paiement.
- Notices scannées (images) : hors périmètre du MVP.

---

## 5. État à la fin du projet

| Priorité | Fait | Pas fait |
| :--- | :--- | :--- |
| **Must** | US-01 à US-10. Un point à connaître : Faithfulness (US-09) reste juste sous son seuil de 0.85 : 0.82 dans la mesure publiée, 0.836 en moyenne sur 6 ordres de questions (`docs/fiche_evaluation_ia.md`) | — |
| **Should** | US-14 : déployé sur le cluster de Docker Desktop ; en charge, l'HPA passe de 2 à 4 backends (sorties de `kubectl` dans le `README.md`). US-11, en partie : TTFT et latence de chaque question dans PostgreSQL, temps de chaque étape dans le journal de l'API. US-12 : passage repris surligné dans le volet, avis enregistré dans PostgreSQL. US-13 : le modèle et le sujet sont gardés d'une question à l'autre | US-11 : prompt envoyé et tokens |
| **Could** | — | US-15 (cache Redis), US-16 (tableaux en image) |
