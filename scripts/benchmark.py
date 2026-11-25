"""DépannIA · session 2 benchmark: 256- vs 512-token chunks on the 10 reference questions.

Recall@5 = share of questions with a right page (right model + a page listed) in the top 5.
MRR = average of 1 / rank of the first right page (0 if absent). Writes docs/benchmark_chunking.md.
Run python scripts/ingest.py 256 first, so both collections exist.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported

from qdrant_client import QdrantClient

from app.core.appliances import qdrant_filter, spot_filter
from app.core.embedding import load_embedder

sys.stdout.reconfigure(encoding="utf-8")
questions = json.loads(Path("data/benchmark_questions.json").read_text(encoding="utf-8"))
client = QdrantClient(url="http://127.0.0.1:6333")  # not "localhost": Windows tries IPv6 first (5 s per call)
vectors = load_embedder().encode([q["question"] for q in questions], normalize_embeddings=True).tolist()
rows, n = [], len(questions)
for collection, size in (("depannia_256", 256), ("depannia", 512)):
    if not client.collection_exists(collection):
        continue
    found, reciprocal, total_ms = 0, 0.0, 0.0
    for q, vector in zip(questions, vectors):
        start = time.perf_counter()
        hits = client.query_points(collection, query=vector, limit=5, query_filter=qdrant_filter(spot_filter(q["question"]))).points
        total_ms += (time.perf_counter() - start) * 1000
        ranks = [r for r, h in enumerate(hits, start=1) if h.payload["model"] == q["model"] and h.payload["page"] in q["pages"]]
        print(f"{size} tokens: rank {ranks[0] if ranks else '-'} | {q['question']}")
        found += bool(ranks)
        reciprocal += 1 / ranks[0] if ranks else 0
    rows.append(f"| {size} tokens | {client.count(collection).count} | {found}/{n} = {found / n:.0%} | {reciprocal / n:.2f} "
                f"| {total_ms / n:.0f} ms |")

table = "\n".join(["| Chunk size | Chunks | Recall@5 | MRR | Qdrant search |", "|---|---|---|---|---|", *rows])
print(table)
Path("docs/benchmark_chunking.md").write_text(
    f"# Benchmark du découpage\n\n{n} questions de référence (data/benchmark_questions.json), recherche top 5 dans la notice "
    f"du modèle cité.\n\n{table}\n", encoding="utf-8")
