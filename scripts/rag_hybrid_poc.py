"""DépannIA · session 3 on app/services/rag_engine.py: the audit demo, and the evaluation on the golden set.

python scripts/rag_hybrid_poc.py              questions one by one, empty line = quit: the filter, the top 5 of each search
    (dense, BM25), the top 5 BEFORE reranking (RRF) and AFTER (cross-encoder), the time of each step, then the answer
    with its numbered sources
python scripts/rag_hybrid_poc.py --no-answer  the same, searches only (no LLM)
python scripts/rag_hybrid_poc.py --evaluate   data/benchmark_golden.json: 15 hand-checked questions, 3 traps, 8 edge cases;
    retrieval (Recall@5, MRR), Ragas scores (local judge; --no-ragas skips it) and the latency of each step against the
    course targets. Every answer is saved in data/eval_results.json. These numbers fill docs/fiche_evaluation_ia.md.
"""

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported

from app.core.appliances import WARM_UP, describe, not_covered
from app.services.rag_engine import CANDIDATES, LLM_EXCERPTS, LLM_MODEL, RagEngine

sys.stdout.reconfigure(encoding="utf-8")
parser = argparse.ArgumentParser(description="Hybrid RAG: audit demo, or evaluation on the golden set")
parser.add_argument("--no-answer", action="store_true", help="demo: show the searches only")
parser.add_argument("--evaluate", action="store_true", help="evaluate on data/benchmark_golden.json")
parser.add_argument("--no-ragas", action="store_true", help="evaluate without the Ragas judge")
args = parser.parse_args()
golden = json.loads(Path("data/benchmark_golden.json").read_text(encoding="utf-8"))
JUDGE = os.getenv("JUDGE_MODEL", "qwen2.5:7b")


def unload(*names):
    """Free the big Ollama models left by an earlier run, or the timings depend on what ran before.
    Never bge-m3: the engine uses it for every question."""
    for name in names:
        try:
            subprocess.run(["ollama", "stop", name], capture_output=True, check=False)  # "not running" is fine
        except FileNotFoundError:  # no Ollama command on this machine: nothing to free
            return


unload(JUDGE, LLM_MODEL)
print("Loading the chunks and BM25, warming up bge-m3 and the reranker...")
engine = RagEngine()
if not args.no_answer:
    engine.answer(WARM_UP)  # not counted: we time a running system. Not a golden question: Gemma would have it in its cache
    engine.retrieve(WARM_UP)  # loading Gemma pushed bge-m3 out of the GPU: load it back before the first timing
print(f"Ready: {len(engine.chunks)} chunks")


# ── The audit demo ───────────────────────────────────────────────────────────
def show(title, ranking, digits=3, before=None):
    print(f"\n{title}")
    for rank, (chunk_id, score) in enumerate(ranking[:5], start=1):
        c = engine.by_id[chunk_id]
        move = ""
        if before:  # where the reranker moved it from
            was = before.index(chunk_id) + 1
            move = "   (=)" if was == rank else f"   ({'↑' if was > rank else '↓'} from #{was})"
        print(f"  #{rank}  {score:.{digits}f}  {c['brand']} {c['model']} p.{c['page']} · {c['section'][:45]}{move}")


def demo():
    while question := input("\nQuestion (empty line = quit)\n> ").strip():
        events = [("retrieval", engine.retrieve(question))] if args.no_answer else engine.stream(question)
        sources, summary = [], {}
        for kind, value in events:
            if kind == "retrieval":
                print(f"\nFilter: {describe(value['filter'])}")
                show(f"Dense (Qdrant, cosine) · top 5 of {CANDIDATES}", value["dense"])
                show(f"BM25 (words) · top 5 of {CANDIDATES}", value["bm25"], digits=1)
                show("BEFORE reranking: RRF fusion, k = 60", value["fused"], digits=4)
                show(
                    "AFTER reranking: cross-encoder bge-reranker-base, score 0-1",
                    value["final"],
                    before=[cid for cid, _ in value["fused"]],
                )
                t = value["timings"]
                print(
                    f"\nTime (ms): vector {t['embed']} · Qdrant {t['qdrant']} · BM25 {t['bm25']} · RRF {t['rrf']} "
                    f"· reranker {t['rerank']} · retrieval total {t['retrieval']}"
                )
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


# ── The evaluation ───────────────────────────────────────────────────────────
def right(chunk_id, q):
    c = engine.by_id[chunk_id]
    return c["model"] == q["model"] and c["page"] in q["pages"]  # right model and a hand-checked page


def first_right(ranking, q):
    return next((rank for rank, (chunk_id, _) in enumerate(ranking[:5], start=1) if right(chunk_id, q)), None)


def top5(ranking, q):
    return [
        {
            "chunk_id": engine.by_id[cid]["chunk_id"],
            "page": engine.by_id[cid]["page"],
            "score": round(s, 3),
            "right": right(cid, q),
        }
        for cid, s in ranking[:5]
    ]


def p95(values):
    values = sorted(values)
    return values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]


async def judge(rows):
    """Ragas: a different model judges (no self-grading), at temperature 0."""
    import instructor
    from openai import AsyncOpenAI
    from ragas.embeddings import embedding_factory
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, ContextRecall, Faithfulness

    client = AsyncOpenAI(base_url=os.getenv("OLLAMA_V1", "http://127.0.0.1:11434/v1"), api_key="ollama")
    llm = llm_factory(JUDGE, provider="openai", client=client, mode=instructor.Mode.JSON, temperature=0)
    embeddings = embedding_factory("openai", model="bge-m3", client=client)  # for Answer Relevancy
    metrics = {
        "faithfulness": Faithfulness(llm=llm),
        "answer_relevancy": AnswerRelevancy(llm=llm, embeddings=embeddings),
        "context_recall": ContextRecall(llm=llm),
    }
    for r in rows:
        question, answer, contexts = r["question"], r["answer"], r["contexts"]
        inputs = {
            "faithfulness": {"user_input": question, "response": answer, "retrieved_contexts": contexts},
            "answer_relevancy": {"user_input": question, "response": answer},
            "context_recall": {"user_input": question, "retrieved_contexts": contexts, "reference": r["ground_truth"]},
        }
        for name, metric in metrics.items():
            try:
                result = await metric.ascore(**inputs[name])
                r[name] = round(float(getattr(result, "value", result)), 3)
            except Exception as error:  # noqa: BLE001 - one failed judgement must not stop the evaluation
                r[name] = None
                print(f"  {r['id']} {name}: judge failed ({type(error).__name__})")
        print(f"{r['id']} Ragas: " + " · ".join(f"{name} {r[name]}" for name in metrics))


def evaluate():
    rows, traps = [], []
    for q in golden["questions"]:
        out = engine.answer(q["question"])
        found = out["retrieval"]
        rows.append(
            {
                "id": q["id"],
                "question": q["question"],
                "answer": out["answer"],
                "refused": out["refused"],
                "ranks": {stage: first_right(found[stage], q) for stage in ("dense", "fused", "final")},
                "filter_ok": found["filter"] == [q["model"]],
                "best_score": found["final"][0][1] if found["final"] else 0,
                "timings": out["timings"],
                "contexts": [s["content"] for s in out["sources"]],
                "ground_truth": q["ground_truth"],
                "dense_top5": top5(found["dense"], q),
                "rerank_top5": top5(found["final"], q),
            }
        )
        print(
            f"{q['id']} ranks: dense {rows[-1]['ranks']['dense'] or '-'} · RRF {rows[-1]['ranks']['fused'] or '-'} · "
            f"reranked {rows[-1]['ranks']['final'] or '-'} · {out['timings']['total']} ms"
        )
    for t in golden["traps"]:
        out = engine.answer(t["question"])
        best = out["retrieval"]["final"][0][1] if out["retrieval"]["final"] else 0
        traps.append(
            {"id": t["id"], "question": t["question"], "answer": out["answer"], "refused": out["refused"], "best_score": best}
        )
    edges = []  # edge cases: does it answer, or ask for what is missing, as expected?
    for e in golden.get("edge_cases", []):
        out = engine.answer(e["question"])
        edges.append({**e, "answer": out["answer"], "as_expected": out["refused"] == (e["expect"] == "clarify")})
    if not args.no_ragas:
        asyncio.run(judge(rows))
        unload(JUDGE)  # so a demo right after isn't slowed by the judge
    answered = [r for r in rows if not r["refused"]]
    for r in answered:
        if r["timings"]["ttft"] is not None:
            r["timings"]["llm_ttft"] = r["timings"]["ttft"] - r["timings"]["retrieval"]  # Gemma's share of the first word
    results = {"questions": rows, "traps": traps, "edge_cases": edges}
    Path("data/eval_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

    # The numbers for the evaluation sheet
    n = len(rows)
    print(
        f"\nRetrieval on {n} questions (a right page in the top 5) · "
        f"filter on the right model {sum(r['filter_ok'] for r in rows)}/{n}"
    )
    for label, stage in (("dense only", "dense"), ("hybrid (RRF)", "fused"), ("hybrid + reranker", "final")):
        ranks = [r["ranks"][stage] for r in rows if r["ranks"][stage]]
        print(f"  {label:18} Recall@5 {len(ranks) / n:.0%} · MRR {sum(1 / k for k in ranks) / n:.2f}")
    print(
        f"  right page among the {LLM_EXCERPTS} excerpts Gemma reads: "
        f"{sum(1 for r in rows if (r['ranks']['final'] or 9) <= LLM_EXCERPTS)}/{n}"
    )

    print("\nRagas (mean, target)")
    for metric, target in (("faithfulness", 0.85), ("answer_relevancy", 0.80), ("context_recall", 0.80)):
        values = [r[metric] for r in rows if r.get(metric) is not None]
        mean = statistics.mean(values) if values else None
        print(
            f"  {metric:17} {'—' if mean is None else f'{mean:.2f}'} (≥ {target:.2f}) "
            f"{'OK' if mean and mean >= target else 'NOT MET'} · judged {len(values)}/{n}"
        )

    print(f"\nLatency in ms: mean (P95) vs course target · steps 6-7 on the {len(answered)} answered questions")
    for label, step, limit in (
        ("1 encode the question", "embed", 30),
        ("2 Qdrant dense top-20", "qdrant", 40),
        ("3 BM25 top-20", "bm25", 15),
        ("4 RRF fusion", "rrf", 5),
        ("5 cross-encoder top-5", "rerank", 150),
        ("6 LLM first word", "llm_ttft", 600),
        ("7 before display", "ttft", 1000),
    ):
        values = [v for r in (answered if step in ("llm_ttft", "ttft") else rows) if (v := r["timings"].get(step)) is not None]
        if values:
            mean = statistics.mean(values)
            print(f"  {label:22} {mean:7.0f} ({p95(values)}) < {limit:>4}  {'OK' if mean < limit else 'NOT MET'}")
    total = [r["timings"]["total"] for r in rows]
    retrieval = statistics.mean(r["timings"]["retrieval"] for r in rows)
    print(f"  full answer P95 {p95(total)} ms (target < 3500) · retrieval mean {retrieval:.0f} ms")

    scored = [t["best_score"] for t in traps if not not_covered(t["question"])]  # the others name no model: refused before
    print(
        f"\nTraps refused: {sum(t['refused'] for t in traps)}/{len(traps)} · best reranker score: weakest real question "
        f"{min(r['best_score'] for r in rows):.3f}, trap on one of our models {max(scored, default=0):.3f} (threshold 0.03)"
    )
    print(f"Edge cases as expected: {sum(e['as_expected'] for e in edges)}/{len(edges)}")
    for e in edges:
        print(f"  {e['id']} {e['expect']:7} {'OK' if e['as_expected'] else 'NOT AS EXPECTED'} · {e['question']}")
    print("Details: data/eval_results.json")


if args.evaluate:
    evaluate()
else:
    demo()
