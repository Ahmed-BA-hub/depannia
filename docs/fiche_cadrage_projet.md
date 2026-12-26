# Fiche de Cadrage d'Ingénierie — Projet Fédérateur AI-BD_BI
## Spécification du Moteur RAG : DépannIA

---

### 1. Fiche d'Identité du Projet

- **Nom du Projet :** `DépannIA` — l'assistant qui a lu les notices de tous les appareils.
- **Axe :** RAG hybride (recherche dense + BM25, reranking cross-encoder)
- **Membres de l'Équipe :**
  1. *Ahmed — Rôle : Lead Data / Retrieval (données, Qdrant, recherche hybride, évaluation Ragas)*
  2. *Achref — Rôle : Lead Backend / MLOps (API FastAPI, streaming, tests, CI)*
  - *Frontend / Infra : partagé entre les deux membres*
- **Lien du Dépôt GitHub :** `https://github.com/Ahmed-BA-hub/depannia`
- **Branche de travail principale :** `main`, protégée : aucune fusion si la CI échoue (réglage : README, séance 6) ; depuis la séance 4, chaque évolution passe par une branche, des Conventional Commits (`feat(ingest): …`, `docs(cadrage): …`) et une Pull Request.

---

### 2. Cadrage du Problème Métier ("Problem-First")

#### 2.1 Persona Cible & Contexte Opérationnel
- **Utilisateur visé :** conseiller du service après-vente d'une enseigne d'électroménager (persona : Sami), qui répond aux appels des clients. Utilisateur secondaire : le client lui-même, depuis son téléphone.
- **Point de douleur majeur (*Pain point*) :** pour chaque appel (« my dishwasher shows E02 »), le conseiller doit retrouver la notice du bon modèle parmi des centaines de PDF, puis la bonne page : environ 5 à 10 minutes par appel (estimation). Pendant ce temps, le client attend, et une mauvaise réponse peut entraîner le déplacement inutile d'un technicien.
- **Limite des approches classiques (Pourquoi l'IA générative ?) :**
  - la recherche par mots-clés (Ctrl+F, Elasticsearch) échoue quand le client et la notice n'emploient pas les mêmes mots (« I want the wash to be done by 7 am » / « End Time », Beko B5WFST6914111W, p. 32) ;
  - la recherche par le sens seule confond les codes proches (E01 / E02, Beko BDIN38540, p. 42 : l'un demande d'appeler le service après-vente, l'autre de vérifier l'arrivée d'eau) ;
  - chaque modèle a ses propres codes : une eau qui ne s'évacue pas s'affiche OE sur le lave-linge LG F4V309WNW (p. 42), E:18 sur le Bosch WAU28460MY (p. 41) et E:30 / -80 sur le Bosch WGG25402GB (p. 40) ; la notice Beko BDIN38540 prévient elle-même : « The error codes can change depend the model » (p. 42). La recherche doit donc rester dans la notice du bon modèle.

#### 2.2 Proposition de Valeur
Une interface de discussion en streaming qui donne, en quelques secondes, la solution tirée de la notice du bon modèle, en 5 étapes maximum, chaque étape citant sa page, en anglais. Le modèle est reconnu où qu'il soit dans la question, sans champ à remplir (même tapé en minuscules ou avec des espaces). Sans modèle reconnu, DépannIA ne devine pas, car les codes changent d'un modèle à l'autre : il rappelle les marques couvertes et les modèles de la marque ou du type nommés, puis demande le modèle. Elle indique si la notice propose une solution que le client peut appliquer lui-même ou si elle renvoie vers un technicien, et elle répond « The manuals don't allow me to conclude on this question. » quand l'information n'y est pas.

---

### 3. Données & Volumétrie

- **Format des données sources :** `[x] PDF multi-colonnes` `[ ] JSON/CSV` `[ ] Tables relationnelles SQL` `[ ] Markdown` `[ ] Images/Scans`
  - notices d'utilisation officielles des fabricants, en anglais (la version disponible pour les 13 modèles), au format PDF texte (pas de scans), souvent en deux colonnes, avec des tableaux de codes erreur et de dépannage ; catalogue et sources dans `data/raw/README.md`.
- **Volumétrie initiale (PoC S1-S3) :** `13 notices / 585 pages` — 4 types d'appareils (lave-linge, lave-vaisselle, réfrigérateur, four), 5 marques (Beko, Bosch, Electrolux, LG, Samsung) ; le nombre exact de chunks par taille est dans `docs/benchmark_chunking.md`.
- **Volumétrie cible en production :** `environ 2 000 notices / environ 150 000 chunks (projection pour une enseigne)`
- **Fréquence de mise à jour des données :** `[ ] Batch quotidien` `[ ] Temps réel / Streaming` `[x] Statique` (ajout par lot quand une nouvelle notice arrive)
- **Métadonnées de chaque chunk (12 champs) :** `doc_id`, `chunk_id`, `content` (texte du chunk), `source` (fichier), `sha256` (empreinte du fichier), `page`, `section`, `title`, `brand`, `model`, `category` (type d'appareil), `date` (date d'ingestion).

---

### 4. Architecture Technique & Composants RAG

- **Stratégie de Chunking :** `[x] Recursive Character` `[ ] Semantic Chunking` `[ ] Parent-Document / Hierarchical`
  - *Taille de chunk visée :* `512 tokens` | *Overlap :* `64 tokens`
  - lecture dans l'ordre des colonnes, en-têtes, pieds de page et numéros de page retirés (textes répétés au bord de 4 pages ou plus), pages de sommaire et d'index écartées (13 pages : elles contiennent les mots-clés mais pas les réponses), tableaux gardés en Markdown ; découpage récursif qui coupe d'abord avant les titres, chaque page à part (un chunk ne dépasse jamais sa page : numéro de page exact pour la citation) ; Recursive 512/64 est la stratégie recommandée par la consigne de la séance 2 pour les textes longs avec sous-titres (Parent-Document y est conseillé pour les corpus réglementaires) ; 512 comparé à 256 sur 10 questions (Recall@5 et MRR, `docs/benchmark_chunking.md`).
- **Modèle d'Embeddings :** `BAAI/bge-m3` (Dimension: `1024`) — très bon en recherche, accepte de longs passages (jusqu'à 8 192 tokens) ; gratuit, exécuté en local et servi par Ollama, comme Gemma : l'image du backend n'embarque donc pas PyTorch.
- **Base Vectorielle retenue :** `[x] Qdrant` `[ ] Milvus` `[ ] pgvector`
  - *Justification du choix :* `Qdrant filtre par métadonnées (modèle, marque, type d'appareil) pendant la recherche HNSW, tient dans un seul conteneur Docker et offre un tableau de bord intégré. pgvector filtre par défaut après la recherche (moins de résultats possibles) ; Milvus demande plusieurs conteneurs.`
- **Recherche hybride :** vecteurs denses (top 20) + BM25 (top 20), fusion RRF (k = 60) → top 20.
- **Choix de la notice (filtre) :** `spot_filter()` (`app/core/appliances.py`) cherche dans la question l'un des 13 modèles (`model`, sans tenir compte des majuscules ni des espaces) ; ce champ filtre Qdrant (champ indexé, filtre pendant la recherche HNSW) et BM25. Pour un code ou « my dishwasher » sans modèle reconnu, `not_covered()` demande le modèle sans appeler le LLM, comme le ferait une personne : les 5 marques couvertes, les modèles de la marque ou du type nommés, ou l'absence de notice (ex. un four Samsung, une marque comme Whirlpool). Aucun champ à remplir : le modèle et le sujet sont gardés d'une question à l'autre (US-13 du backlog), et une question générale est cherchée dans toutes les notices.
- **Reranker (Cross-Encoder) :** `BAAI/bge-reranker-base` (servi sur le GPU par TEI, Text Embeddings Inference de Hugging Face, dans son propre conteneur, pour garder l'image backend sous 350 Mo) — top 20 → top 5, score normalisé entre 0 et 1.
- **LLM de Génération :** `Gemma 3 4B via Ollama, en local` — gratuit, les données restent locales ; appelé avec la bibliothèque `ollama` ; en développement, `LLM_MODEL` suffit pour essayer un autre modèle d'Ollama.
- **Application :** API FastAPI asynchrone + Pydantic v2, streaming SSE, interface Next.js avec citations cliquables, historique et traces de chaque question dans PostgreSQL 16.

---

### 5. Métriques Quantitatives & SLAs

| Métrique | Définition / Outil | Objectif Cible (KPI) |
| :--- | :--- | :---: |
| **Recall@5 (Retrieval)** | Une bonne page est parmi les 5 meilleurs chunks du reranker | $\ge 80\%$ |
| **Faithfulness (Ragas)** | Part des affirmations de la réponse appuyées par les chunks | $\ge 0.85$ / 1.00 |
| **Answer Relevance (Ragas)** | Adéquation directe à la question posée | $\ge 0.80$ / 1.00 |
| **Context Recall (Ragas)** | Le contexte transmis contient la réponse attendue | $\ge 0.80$ / 1.00 |
| **Latence First-Token (TTFT)** | De l'envoi de la question au premier mot affiché (recherche et reranker compris) | $< 800$ ms |
| **Latence E2E P95** | Temps total de complétion, pour 95 % des questions | $< 3.5$ s |

- *Pourquoi Recall@5 :* le reranker garde 5 chunks, et le modèle lit les 3 premiers (le rapport d'évaluation vérifie aussi que la bonne page y est). On compte une bonne **page**, car c'est elle qu'on cite, et c'est la seule mesure qui compare 256 et 512 tokens (les chunks changent avec la taille) ; le MRR dit à quel rang arrive la première bonne page.
- *Mesure :* Recall@5 et MRR sur 10 questions de référence (séance 2, `data/benchmark_questions.json`, pages vérifiées dans les PDF) ; Ragas et chronométrage sur un jeu de référence de 15 questions écrites et vérifiées à la main, une par notice au moins (`data/benchmark_golden.json`, séance 3), plus 3 questions pièges comptées à part (un prix, une question hors sujet, une marque sans notice) : le système doit refuser d'y répondre.

---

### 6. Gestion des Risques & Garde-fous

- **Prévention des Hallucinations :** Injection systématique de la directive : *"Si l'information n'est pas présente dans les extraits ci-dessus, répondez explicitement que le corpus ne permet pas de conclure."* De plus, si le meilleur score du reranker est sous un seuil, le système répond « The manuals don't allow me to conclude on this question. » sans appeler le modèle. Le modèle écrit lui-même les citations [1] à [3] ; le moteur retire celles dont le numéro n'est pas celui d'un extrait lu.
- **Sécurité des conseils :** la réponse reprend les consignes de sécurité (DANGER, WARNING, CAUTION) de la page citée (eau jusqu'à 90 °C avant de nettoyer le filtre de la pompe, Beko BFLB1010W, p. 32 ; appareil à débrancher avant une intervention) et renvoie vers le service après-vente quand la notice le demande.
- **Détection des hallucinations :** Faithfulness (Ragas) sur le jeu de référence, et taux de refus sur les questions pièges.
- **Filtrage PII :** les notices sont publiques et tout reste en local (modèles et base). Téléphones et e-mails tapés dans une question ne sont pas masqués avant l'enregistrement dans PostgreSQL : à ajouter avant une vraie mise en service.
- **Gestion des accès :** aucun document sensible dans le corpus ; seul l'historique PostgreSQL est sensible : mot de passe dans `.env`, base non exposée hors du réseau Docker en production (S7).
- **Protection des Secrets :** Utilisation exclusive de variables d'environnement via `.env`, ignoré par Git (`.gitignore` créé avant le premier commit) ; seul `.env.example` est versionné.
- **Isolation Réseau :** Qdrant, PostgreSQL et le reranker (TEI) sur le réseau Docker du projet ; en développement, 6333, 5432 et 8080 sont publiés pour l'API, nos scripts et le tableau de bord ; en production (S7), seules l'interface et l'API sont exposées.
- **Qualité des données :** PDF texte en anglais ; lecture vérifiée sur les 13 notices (585 pages) : ligatures, espaces insécables et caractères invisibles normalisés (NFKC), puces dessinées avec des polices d'icônes remplacées par « - », mots coupés en fin de ligne recollés, en-têtes et pieds de page retirés (« EN / 12 »), pages de sommaire et d'index écartées, mentions comme NOTE ou WARNING non prises pour des titres de section.
- **Droits :** notices propriété des fabricants, téléchargées depuis leurs sites officiels (copies d'un revendeur pour LG et Samsung) ; usage pédagogique uniquement.
- **Latence :** modèle local léger (4 milliards de paramètres), 3 extraits lus au lieu de 5, modèles gardés chargés dans le GPU.
