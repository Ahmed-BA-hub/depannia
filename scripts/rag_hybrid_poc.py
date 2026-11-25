"""DépannIA · session 3 audit demo: for each question, the filter, the top 5 of each search (dense, BM25), the top 5
BEFORE reranking (RRF) and AFTER (cross-encoder), the time of each step, then the answer with its numbered sources.

python scripts/rag_hybrid_poc.py              questions one by one, empty line = quit
python scripts/rag_hybrid_poc.py --no-answer  searches only, no LLM
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported

from app.core.appliances import describe
from app.services.rag_engine import CANDIDATES, RagEngine

sys.stdout.reconfigure(encoding="utf-8")
parser = argparse.ArgumentParser(description="Hybrid RAG demo")
parser.add_argument("--no-answer", action="store_true", help="show the searches only")
args = parser.parse_args()
print("Loading the chunks, BM25 and the reranker...")
engine = RagEngine()
print(f"Ready in {engine.load_s} s · {len(engine.chunks)} chunks")


def show(title, ranking, digits=3, before=None):
    print(f"\n{title}")
    for rank, (chunk_id, score) in enumerate(ranking[:5], start=1):
        c = engine.by_id[chunk_id]
        move = ""
        if before:  # where the reranker moved it from
            was = before.index(chunk_id) + 1
            move = "   (=)" if was == rank else f"   ({'↑' if was > rank else '↓'} from #{was})"
        print(f"  #{rank}  {score:.{digits}f}  {c['brand']} {c['model']} p.{c['page']} · {c['section'][:45]}{move}")


while question := input("\nQuestion (empty line = quit)\n> ").strip():
    events = [("retrieval", engine.retrieve(question))] if args.no_answer else engine.stream(question)
    sources, summary = [], {}
    for kind, value in events:
        if kind == "retrieval":
            print(f"\nFilter: {describe(value['filter'])}")
            show(f"Dense (Qdrant, cosine) · top 5 of {CANDIDATES}", value["dense"])
            show(f"BM25 (words) · top 5 of {CANDIDATES}", value["bm25"], digits=1)
            show("BEFORE reranking: RRF fusion, k = 60", value["fused"], digits=4)
            show("AFTER reranking: cross-encoder bge-reranker-base, score 0-1", value["final"],
                 before=[cid for cid, _ in value["fused"]])
            t = value["timings"]
            print(f"\nTime (ms): vector {t['embed']} · Qdrant {t['qdrant']} · BM25 {t['bm25']} · RRF {t['rrf']} "
                  f"· reranker {t['rerank']} · retrieval total {t['retrieval']}")
        elif kind == "sources":
            sources = value
            print("\nAnswer:")
        elif kind == "token":
            print(value, end="", flush=True)
        elif kind == "done":
            summary = value
    if summary:
        print("\n(refused)" if summary["refused"] else "")
        for s in sources:
            print(f"  [{s['n']}] {s['appliance']}, page {s['page']} · {s['section'][:50]} · score {s['score']}")
        print(f"TTFT {summary['timings']['ttft']} ms · total {summary['timings']['total']} ms")
