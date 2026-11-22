# DépannIA

Assistant de dépannage pour les conseillers du service après-vente d'électroménager : il cherche dans les notices PDF des appareils et répond en 5 étapes maximum, avec la page de la notice citée.

Projet Fédérateur BD-BI-3 · Axe RAG hybride · Équipe : Ahmed et Achref.

## Vision produit

- **Utilisateur :** le conseiller du service après-vente (persona : Sami), qui répond aux appels des clients.
- **Problème :** pour chaque appel (« mon lave-vaisselle affiche E:02 »), il doit trouver la notice du bon modèle parmi des centaines de PDF, puis la bonne page : environ 5 à 10 minutes par appel (estimation). Une erreur peut faire déplacer un technicien pour rien.
- **Solution :** DépannIA cherche dans la notice du bon modèle (recherche hybride : par le sens et par les mots exacts), garde les 5 meilleurs passages et rédige la solution en 5 étapes maximum, chaque étape citant sa page.
- **Garde-fou :** si la notice ne contient pas la réponse, DépannIA répond « la notice ne permet pas de conclure » au lieu d'inventer.
- **Objectifs mesurés :** Recall@5 ≥ 80 %, Faithfulness ≥ 0,85, Answer Relevance ≥ 0,80, premier mot affiché en moins de 0,8 s.

## Schéma d'architecture initial

```mermaid
flowchart LR
  subgraph P1["1. Préparation, une seule fois"]
    A["Notices PDF<br>data/raw"] --> B["Découpage en chunks<br>512 tokens, overlap 64"] --> C["Vecteurs bge-m3<br>1024 dimensions"] --> D[("Qdrant")]
  end
  subgraph P2["2. À chaque question"]
    Q["Question du conseiller<br>site Next.js"] --> F["API FastAPI"]
    F --> H["Recherche hybride<br>vecteurs + BM25, fusion RRF"]
    H --> R["Reranker bge-reranker-base<br>20 chunks vers 5"] --> G["Gemma 3 4B via Ollama"] --> S["Réponse en streaming SSE<br>avec les sources"]
    F --> PG[("PostgreSQL<br>historique")]
  end
  D --> H
```

## Matrice des responsabilités

| Livrable | Séance | Responsable | En appui |
| :--- | :-: | :--- | :--- |
| Fiche de cadrage et backlog MoSCoW | 1 | Ahmed | Achref |
| Notices dans `data/raw/`, `docker-compose.yml` avec Qdrant | 1 → 2 | Ahmed | Achref |
| Ingestion : découpage, vecteurs, indexation dans Qdrant | 2 | Ahmed | Achref |
| Recherche hybride, reranker, évaluation Ragas | 3 | Ahmed | Achref |
| API FastAPI, streaming SSE, historique PostgreSQL | 4 | Achref | Ahmed |
| Site Next.js : discussion, sources, bouton Stop | 5 | Ahmed et Achref | — |
| Tests Pytest et GitHub Actions | 6 | Achref | Ahmed |
| Docker de production et soutenance | 7 | Ahmed et Achref | — |

Rôles : Ahmed est Lead Data / Retrieval, Achref est Lead Backend / MLOps, et le Frontend / Infra est partagé.

## Contenu du dépôt

- `fiche_cadrage_projet.md` : fiche de cadrage
- `matrice_moscow_backlog.md` : backlog MoSCoW
- `choix_base_vectorielle.md` : choix argumenté de la base vectorielle
- `docker-compose.yml` : lance Qdrant (base vectorielle) et PostgreSQL (historique des conversations)
- `.env.example` : modèle des variables d'environnement, à copier en `.env`
- `requirements.txt` : bibliothèques Python
- `scripts/ingest.py` : ingestion de tout le corpus dans Qdrant
- `scripts/search_test.py` : recherche de test (top 5 avec scores cosinus, filtrée par modèle)
- `data/raw/` : les 13 notices PDF

## Lancer le projet

Prérequis : Python 3.12, Docker Desktop, et Ollama avec le modèle bge-m3 (`ollama pull bge-m3`).

1. Récupérer le dépôt et installer l'environnement Python :

```bash
git clone https://github.com/Ahmed-BA-hub/depannia.git
cd depannia
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

2. Créer le fichier `.env` à partir du modèle, puis y choisir un mot de passe :

```bash
copy .env.example .env
```

3. Lancer Qdrant et PostgreSQL :

```bash
docker compose up -d
docker compose ps
```

4. Indexer les notices (à relancer seulement si les notices changent) :

```bash
python scripts/ingest.py
```

Résultat attendu : une ligne par notice, puis `832 points stored`. Tableau de bord : http://localhost:6333/dashboard

5. Tester la recherche :

```bash
python scripts/search_test.py "Mon lave-vaisselle affiche E:02, que faire ?" DFS26020W
```

Résultat attendu : les 5 passages les plus proches dans la notice DFS26020W, du meilleur score au moins bon.

## Ingestion : corpus et découpage

- **Corpus :** 13 notices, 627 pages, 832 chunks (6 pages sans texte, ce sont des images).
- **Lecture :** page par page avec pypdf, pour que chaque chunk garde son numéro de page (celui du PDF, utilisé pour la citation).
- **Découpage :** `RecursiveCharacterTextSplitter`, 512 tokens maximum et 64 tokens de chevauchement, mesurés avec le tokenizer de bge-m3. Un chunk ne dépasse jamais sa page.
- **Métadonnées (payload) :** `doc_id`, `source`, `page`, `category`, `brand`, `model`, `content`. Le filtre se fait sur `model`, qui est indexé.
- **Qdrant :** vecteurs de 1024 dimensions, distance cosinus, index HNSW (m = 16, ef_construct = 100).
- **Avant la séance 3 :** comparaison 256 contre 512 tokens (Recall@5 sur 10 questions de référence).

## Sécurité

Le fichier `.env` n'est jamais envoyé sur GitHub : il est listé dans `.gitignore`. Seul `.env.example`, avec une fausse valeur, est dans le dépôt.
