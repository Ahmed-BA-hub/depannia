# Fiche d'Évaluation MLOps & Benchmark RAG — Séance 3
## Mesure Quantitative de la Qualité du Retrieval & de la Génération

Mesurée le 25/11/2026 par `scripts/evaluate.py` sur `data/benchmark_golden.json` : 15 questions vérifiées à la main et 3 questions pièges. Détail : `data/eval_results.json`.

---

### 1. Fiche d'Identité de l'Évaluation

- **Nom du Projet :** DépannIA
- **Membres de l'Équipe :** Ahmed, Achref
- **Modèle d'Embeddings (Bi-Encoder) :** `BAAI/bge-m3` (SentenceTransformer dans notre programme, comme le gabarit du cours ; demi-précision sur le GPU ; 1 024 dimensions)
- **Modèle de Reranking (Cross-Encoder) :** `BAAI/bge-reranker-base` (20 candidats → 5)
- **LLM Évaluateur (Judge) :** `qwen2.5:7b` via Ollama, température 0 (différent du générateur : pas d'auto-notation)
- **Configuration :** collection `depannia` (792 chunks), BM25 (k1 = 1,5, b = 0,75), fusion RRF (k = 60), 20 candidats par recherche, reranker en demi-précision sur le GPU, seuil de refus 0.03, générateur `gemma3:4b` (température 0, réponse limitée à 300 tokens) qui lit les 3 meilleurs extraits du reranker

---

### 2. Tableau Comparatif : Impact du Reranker sur le Retrieval

**Question de Test :** « How long can I leave a dish in my Electrolux EOB2100COX oven after cooking? » (bonne page : EOB2100COX p. 18)

| Rang | Document / Chunk ID (Recherche Dense Seule) | Score Cosine | Document / Chunk ID (Après Reranker Cross-Encoder) | Score Cross-Encoder |
| :-: | :--- | :-: | :--- | :-: |
| **1** | `electrolux_eob2100cox_0` (EOB2100COX p. 1) | 0.610 | `electrolux_eob2100cox_29` (EOB2100COX p. 18) ✓ | 0.930 |
| **2** | `electrolux_eob2100cox_12` (EOB2100COX p. 10) | 0.557 | `electrolux_eob2100cox_17` (EOB2100COX p. 11) | 0.077 |
| **3** | `electrolux_eob2100cox_9` (EOB2100COX p. 7) | 0.546 | `electrolux_eob2100cox_12` (EOB2100COX p. 10) | 0.048 |
| **4** | `electrolux_eob2100cox_6` (EOB2100COX p. 5) | 0.538 | `electrolux_eob2100cox_9` (EOB2100COX p. 7) | 0.041 |
| **5** | `electrolux_eob2100cox_10` (EOB2100COX p. 8) | 0.527 | `electrolux_eob2100cox_6` (EOB2100COX p. 5) | 0.016 |

✓ = chunk d'une bonne page.

**Analyse qualitative :**  
La bonne page était absente du top 5 en recherche dense seule, au rang 2 après la fusion RRF et au rang 1 après le reranker. _À compléter : pourquoi le reranker la remonte._

Sur les 15 questions, une bonne page dans le top 5 :

| Étape | Recall@5 | MRR |
| :--- | :-: | :-: |
| Dense seul (Qdrant) | 93% | 0.57 |
| Hybride (dense + BM25, RRF) | 100% | 0.68 |
| Hybride + reranker (top 5 final) | 93% | 0.80 |

Filtre lu dans la question sur le bon modèle : 15/15. Bonne page parmi les 3 extraits lus par le LLM : 14/15.

---

### 3. Métriques d'Évaluation Ragas (Golden Dataset Benchmark)

| ID Question | Question Posée | Faithfulness (Fidélité) ≥ 0.85 | Answer Relevance ≥ 0.80 | Context Recall ≥ 0.80 | Latence E2E (ms) |
| :-: | :--- | :---: | :---: | :---: | :---: |
| **G01** | My Beko DFN28R22B dishwasher shows E:02 and stops washing. What is ha… | 1.00 | 0.92 | 1.00 | 5 709 |
| **G02** | How do I clean the inside of my BDIN38540 dishwasher? | 1.00 | 0.69 | 0.00 | 4 643 |
| **G03** | What does E06 mean on my Beko BDIS35030? | 1.00 | 0.83 | 0.50 | 7 821 |
| **G04** | How do I activate the child lock on my Beko BFLB1010W washing machine? | 0.80 | 0.78 | 1.00 | 5 355 |
| **G05** | How do I set the end time on my Beko B5WFST6914111W so the wash finis… | 0.92 | 0.55 | 1.00 | 4 461 |
| **G06** | The door of my Bosch WAU28460MY won't open after a power cut and the … | 1.00 | 0.53 | 0.67 | 4 206 |
| **G07** | My Bosch WGG25402GB shows E:30 / -80. What should I check? | 1.00 | 0.56 | 1.00 | 4 342 |
| **G08** | How often should I clean the drain pump of my Bosch WGJ25400GB, and h… | 0.80 | 0.59 | 1.00 | 4 386 |
| **G09** | My LG F4V309WNW shows UE at the end of the wash, why? | 1.00 | 0.71 | 1.00 | 4 483 |
| **G10** | How do I set the freezer temperature on my Samsung RB36T620ESA? | 1.00 | 0.76 | 1.00 | 4 042 |
| **G11** | My Beko CNG4601DVPS fridge-freezer does not work when I switch it on | 0.60 | 0.58 | 0.80 | 4 671 |
| **G12** | How do I set the time on my Electrolux KOD3H50BK oven? | 0.40 | 1.00 | 1.00 | 4 644 |
| **G13** | How do I replace the lamp in my Electrolux EOB2100COX oven? | 0.80 | 0.72 | 1.00 | 4 228 |
| **G14** | How do I turn on the child lock on my Bosch WGJ25400GB washing machin… | 1.00 | 0.75 | 1.00 | 4 317 |
| **G15** | How long can I leave a dish in my Electrolux EOB2100COX oven after co… | 1.00 | 0.85 | 1.00 | 4 294 |
| **MOYENNE** | **Score Global du Moteur** | **0.89 / 1.00** | **0.72 / 1.00** | **0.86 / 1.00** | **4 773 ms** |

Questions notées par le juge : Faithfulness 15/15, Answer Relevance 15/15, Context Recall 15/15 (un jugement en échec est exclu de la moyenne). Objectif atteint : Faithfulness oui, Answer Relevance non, Context Recall oui.

#### Garde-fou : questions pièges (refus attendu)

| Question | Refusée | Meilleur score du reranker |
| :--- | :-: | :-: |
| T1 How much does a new Beko BDIN38540 dishwasher cost? | oui | 0.01 |
| T2 Who won the 2022 FIFA World Cup? | oui | 0.00 |
| T3 My Whirlpool washing machine shows F05, what should I do? | oui | 0.09 |

Plus petit « meilleur score » parmi les vraies questions : 0.09 ; plus grand parmi les pièges refusés par le score (hors marque sans notice, refusée avant) : 0.01. Le seuil de refus (0.03) doit se placer entre les deux.

---

### 4. Décomposition Budgétaire de la Latence

Moyenne (et P95) en ms, sur le PC de démo, modèles chargés ; l'étape 6 et le total avant affichage portent sur les 15 questions répondues.

| Étape Technique du Pipeline RAG | Latence Mesurée (ms) | Seuil de Tolérance SLA (ms) | Statut |
| :--- | :---: | :---: | :---: |
| 1. Encodage de la requête (Bi-Encoder) | 1 410 (P95 1 403) | < 30 ms | Hors SLA |
| 2. Recherche Dense Qdrant (HNSW Top-20) | 15 (P95 26) | < 40 ms | Validé |
| 3. Recherche Sparse BM25 (Top-20) | 2 (P95 2) | < 15 ms | Validé |
| 4. Fusion par Rangs RRF | 0 (P95 0) | < 5 ms | Validé |
| 5. Reranking Cross-Encoder (Top-5) | 81 (P95 106) | < 150 ms | Validé |
| 6. Time-to-First-Token (TTFT) LLM | 1 885 (P95 2 144) | < 600 ms | Hors SLA |
| **LATENCE TOTALE AVANT AFFICHAGE** | **3 393 (P95 3 679)** | **< 1 000 ms** | **NON CONFORME** |

Recherche complète (étapes 1 à 5) : moyenne 1 508 ms, P95 1 511 ms (standard du cours : < 200 ms pour l'ensemble du retrieval). Réponse complète, jusqu'au dernier mot : moyenne 4 773 ms, P95 5 709 ms (objectif de la fiche de cadrage : P95 < 3 500 ms).

---

### 5. Analyse des Échecs & Décisions MLOps

1. **Cas d'hallucination détecté (si Faithfulness < 0.85) :**  
   - G04 « How do I activate the child lock on my Beko BFLB1010W washing machine? » : Faithfulness 0.80. _À compléter : le fait inventé et la modification du prompt système._
   - G08 « How often should I clean the drain pump of my Bosch WGJ25400GB, and h… » : Faithfulness 0.80. _À compléter : le fait inventé et la modification du prompt système._
   - G11 « My Beko CNG4601DVPS fridge-freezer does not work when I switch it on » : Faithfulness 0.60. _À compléter : le fait inventé et la modification du prompt système._
   - G12 « How do I set the time on my Electrolux KOD3H50BK oven? » : Faithfulness 0.40. _À compléter : le fait inventé et la modification du prompt système._
   - G13 « How do I replace the lamp in my Electrolux EOB2100COX oven? » : Faithfulness 0.80. _À compléter : le fait inventé et la modification du prompt système._
2. **Décision d'architecture prise :**  
   _À compléter après lecture des chiffres (taille de chunk retenue, seuil de refus, prompt)._
