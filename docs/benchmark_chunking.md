# Benchmark du découpage

10 questions de référence (data/benchmark_questions.json), recherche top 5 dans la notice du modèle cité.

| Chunk size | Chunks | Recall@5 | MRR | Qdrant search |
|---|---|---|---|---|
| 256 tokens | 1445 | 8/10 = 80% | 0.58 | 23 ms |
| 512 tokens | 792 | 9/10 = 90% | 0.65 | 21 ms |
