"""DépannIA · session 2 demo: top-k search in Qdrant (dense only), filtered on the model the question names.

python scripts/search_test.py --query "BDIN38540 shows E02"   one question (the course's usage)
python scripts/search_test.py                                 type questions one by one, empty line = quit
"""
import argparse
import sys
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported

from qdrant_client import QdrantClient

from app.core.appliances import describe, qdrant_filter, spot_filter
from app.core.embedding import load_embedder

sys.stdout.reconfigure(encoding="utf-8")  # accents never crash the output
parser = argparse.ArgumentParser(description="Top-k search in the manuals")
parser.add_argument("--query", help="one question")
parser.add_argument("--top-k", type=int, default=5, choices=range(1, 21), metavar="1-20", help="chunks to show (5)")
args = parser.parse_args()
client = QdrantClient(url="http://127.0.0.1:6333")  # not "localhost": Windows tries IPv6 first (5 s per call)
embedder = load_embedder()


def search(question):
    found = spot_filter(question)
    start = time.perf_counter()
    vector = embedder.encode(question, normalize_embeddings=True).tolist()  # 1,024 numbers, like the chunks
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


if args.query:
    search(args.query)
else:
    while question := input("\nAsk about the 13 appliances (empty line = quit)\n> ").strip():
        search(question)
