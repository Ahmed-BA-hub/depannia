"""DépannIA · session 2 search tests: dense search only (Qdrant + bge-m3), filtered on the model the question names.

python scripts/search_test.py --query "BDIN38540 shows E02"   top 5 for one question (the course's usage)
python scripts/search_test.py                                 type questions one by one, empty line = quit
python scripts/search_test.py --benchmark                     256- vs 512-token chunks on the 10 reference questions
    (data/benchmark_questions.json; run python scripts/ingest.py 256 first). Recall@5 = share of questions with a right
    page (right model + a listed page) in the top 5; MRR = average of 1 / rank of the first right page (0 if absent).
    Writes docs/benchmark_chunking.md.
"""

import argparse
import json
import sys
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported

from qdrant_client import QdrantClient

from app.core.appliances import WARM_UP, describe, embed_texts, qdrant_filter, spot_filter

sys.stdout.reconfigure(encoding="utf-8")  # accents never crash the output
parser = argparse.ArgumentParser(description="Search tests on the manuals")
parser.add_argument("--query", help="one question")
parser.add_argument("--top-k", type=int, default=5, choices=range(1, 21), metavar="1-20", help="chunks to show (5)")
parser.add_argument("--benchmark", action="store_true", help="compare 256- and 512-token chunks")
args = parser.parse_args()
client = QdrantClient(url="http://127.0.0.1:6333")  # not "localhost": Windows tries IPv6 first (5 s per call)
embed_texts([WARM_UP])  # Ollama loads bge-m3 now, so the first question's time is a real one


def search(question):
    found = spot_filter(question)
    start = time.perf_counter()
    vector = embed_texts([question])[0]  # 1,024 numbers, like the chunks
    embed_ms = (time.perf_counter() - start) * 1000
    start = time.perf_counter()
    hits = client.query_points("depannia", query=vector, query_filter=qdrant_filter(found), limit=args.top_k).points
    search_ms = (time.perf_counter() - start) * 1000
    print(f"Top-{args.top_k} · cosine · collection depannia · filter: {describe(found)}")
    for rank, hit in enumerate(hits, start=1):
        p = hit.payload
        print(f"\n#{rank}  cosine {hit.score:.3f}  {p['brand']} {p['model']} · page {p['page']} · {p['section']}")
        print(f"    {p['chunk_id']} · {p['category']} · {p['source']} · ingested {p['date']}")
        print(f"    {textwrap.shorten(p['content'], 250, placeholder=' ...')}")
    print(f"\nTime: question → vector {embed_ms:.0f} ms · Qdrant search {search_ms:.0f} ms")


def benchmark():
    questions = json.loads(Path("data/benchmark_questions.json").read_text(encoding="utf-8"))
    vectors = embed_texts([q["question"] for q in questions])
    rows, n = [], len(questions)
    for collection, size in (("depannia_256", 256), ("depannia", 512)):
        if not client.collection_exists(collection):
            continue
        found, reciprocal, total_ms = 0, 0.0, 0.0
        for q, vector in zip(questions, vectors):
            start = time.perf_counter()
            hits = client.query_points(
                collection, query=vector, limit=5, query_filter=qdrant_filter(spot_filter(q["question"]))
            ).points
            total_ms += (time.perf_counter() - start) * 1000
            ranks = [
                r for r, h in enumerate(hits, start=1) if h.payload["model"] == q["model"] and h.payload["page"] in q["pages"]
            ]
            print(f"{size} tokens: rank {ranks[0] if ranks else '-'} | {q['question']}")
            found += bool(ranks)
            reciprocal += 1 / ranks[0] if ranks else 0
        rows.append(
            f"| {size} tokens | {client.count(collection).count} | {found}/{n} = {found / n:.0%} | {reciprocal / n:.2f} "
            f"| {total_ms / n:.0f} ms |"
        )
    table = "\n".join(["| Chunk size | Chunks | Recall@5 | MRR | Qdrant search |", "|---|---|---|---|---|", *rows])
    print(table)
    Path("docs/benchmark_chunking.md").write_text(
        f"# Benchmark du découpage\n\n{n} questions de référence (data/benchmark_questions.json), recherche top 5 dans la "
        f"notice du modèle cité.\n\n{table}\n",
        encoding="utf-8",
    )


if args.benchmark:
    benchmark()
elif args.query:
    search(args.query)
else:
    while question := input("\nAsk about the 13 appliances (empty line = quit)\n> ").strip():
        search(question)
