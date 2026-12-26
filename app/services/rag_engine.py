"""DépannIA · the RAG engine (session 3), following the course template rag_hybrid_poc.py step by step.
What every script shares (the 13 manuals, the reading of a question, bge-m3) is in app/core/appliances.py; what Gemma does with
the conversation is in app/services/conversation.py.

question -> its model, or the conversation's -> dense search (Qdrant, bge-m3) + word search (BM25) -> RRF fusion (k = 60)
-> cross-encoder reranking (20 -> 5) -> Gemma 3 4B (Ollama) answers from the best 3, streamed. Each step is timed.
The models run in their own servers, so the backend needs no PyTorch: Ollama (bge-m3, Gemma) and TEI (the reranker).
"""

import os
import re
import time
import unicodedata
from collections import defaultdict
from collections.abc import AsyncGenerator, Sequence
from contextlib import closing

import anyio
import httpx
import ollama
from qdrant_client import QdrantClient
from rank_bm25 import BM25Okapi

from app.core.appliances import (
    APPLIANCES,
    BRANDS,
    WARM_UP,
    complete,
    describe,
    embed_texts,
    error_code,
    not_covered,
    qdrant_filter,
    spot_filter,
)
from app.services.conversation import CHAT, LLM_MODEL, OPTIONS, chat_message, in_a_manual, note, searches

# ── The engine ──────────────────────────────────────────────────────────────────────────────────────────────
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")  # not "localhost": Windows tries IPv6 first (5 s per call)
RERANKER_URL = os.getenv("RERANKER_URL", "http://127.0.0.1:8080")  # TEI serving bge-reranker-base (docker-compose.yml)
COLLECTION = os.getenv("QDRANT_COLLECTION", "depannia")
CANDIDATES, RRF_K, FINAL_K, LLM_EXCERPTS = 20, 60, 5, 3  # per search, RRF smoothing, kept by the reranker, read by Gemma
# Tried 2 excerpts: faster first word, but Faithfulness fell from 0.85 to 0.78 (Gemma filled gaps), so Gemma reads 3.
MIN_SCORE = 0.03  # best reranker score under this: refuse without Gemma (trap on one of our models 0.009, real answers 0.09+)
MIN_GENERAL = 0.1  # the same for a general question, searched in many manuals: right answers scored 0.18 to 0.98 in our tests
MIN_COVERAGE = 0.2  # share of the question its manual has, rare words weighing more: under it, ask (E1 0.18, golden 0.466+)
# 0.2, not 0.3: on 45 new wordings of the golden questions, 0.3 wrongly asked 3 times and 0.2 never (both still ask for E1).
CODE = r"e\d{2,3}"  # an E-code (the error codes of our manuals) once tokens() glued it: "E99" -> e99, "E:02" -> e02
REFUSAL = "The manuals don't allow me to conclude on this question."
CITATION = re.compile(r"(\s*)\[(\d[\d., ]*)\]")  # "[2]", "[2, 4]" or "[14.1]" in Gemma's answer, and the space before it
UNFINISHED = re.compile(r"\s*(\[[\d., ]*)?$")  # the end of a text, if a citation may be arriving there: " ", " [", " [2,"
STOPWORDS = {"a", "an", "the", "my", "i", "is", "are", "to", "of", "in", "for", "and", "or", "it", "do", "does", "how"}
STOPWORDS |= {"what", "when", "where", "can", "with", "this", "that", "you", "your", "be"}
# Our model and brand names pick the manual (the filter), so the BM25 word search leaves them out
NAMES = {model.lower() for _, model, _ in APPLIANCES.values()} | {brand.lower() for brand in BRANDS}
SYSTEM = """You are DépannIA, an assistant that helps people fix their household appliances using only excerpts from the official manuals.
Rules:
1. Use only the numbered excerpts below. Never add outside knowledge.
2. Answer in English. Start with one sentence that answers the question directly (what the code means, what to check, how often, how long...). Then, only if steps are needed, give the steps of this one procedure, at most 5, and stop as soon as the answer is complete.
3. Copy each step and each condition the way the excerpt writes it. Never add a detail, and never take a step from another procedure, another error code or another topic, even if it is in the excerpts.
4. Cite the excerpt after every fact with {cites}. No other number is an excerpt number (not pages, chapters or figures).
5. Each excerpt names its appliance (brand and model). If the excerpts come from different models, say which value belongs to which model.
6. If an excerpt gives a safety warning (DANGER, WARNING, CAUTION) for these steps, repeat it.
7. If none of the excerpts answers the question, reply with only this sentence, without a number: "{refusal}" If they answer it, even partly, give that answer and never write this sentence."""


def tokens(text):
    """BM25 words: lower case, no accents, codes glued ('E:02' = 'E-02' = 'e02'), very common words left out."""
    text = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    text = re.sub(r"(?<=[a-z0-9])[-:](?=\d)", "", text)
    return [w for w in re.findall(r"[a-z0-9]+", text) if w not in STOPWORDS]


def ms(start):
    return round((time.perf_counter() - start) * 1000)


def timed(timings, step, function, *args):
    """Run one step and write down its time in milliseconds."""
    start = time.perf_counter()
    result = function(*args)
    timings[step] = ms(start)
    return result


class RagEngine:
    def __init__(self, collection=COLLECTION):
        """Load once: every chunk (for BM25 and the citations), the BM25 index, the Qdrant and reranker clients."""
        start = time.perf_counter()
        self.collection, self.qdrant = collection, QdrantClient(url=QDRANT_URL, timeout=30)
        self.reranker = httpx.Client(base_url=RERANKER_URL, timeout=30)  # TEI answers over HTTP
        points, _ = self.qdrant.scroll(collection, limit=self.qdrant.count(collection).count or 1, with_payload=True)
        self.chunks = [{"id": str(p.id), **p.payload} for p in points]
        self.by_id = {c["id"]: c for c in self.chunks}
        self.bm25 = BM25Okapi([tokens(c["content"]) for c in self.chunks])
        self.retrieve(WARM_UP)  # loads bge-m3 in Ollama and makes each search step's slow first call now
        self.load_s = round(time.perf_counter() - start, 1)

    def retrieve(self, question, models=None):
        """The template's steps, each timed: dense_search, sparse_search, reciprocal_rank_fusion, rerank. Only in the manuals of
        these models: the ones the question names or, in a conversation, the ones an earlier question named."""
        start, timings = time.perf_counter(), {}
        found = models or spot_filter(question)
        vector = timed(timings, "embed", self.embed, question)
        dense = timed(timings, "qdrant", self.dense_search, vector, found)
        words = timed(timings, "bm25", self.sparse_search, question, found)
        fused = timed(timings, "rrf", self.reciprocal_rank_fusion, dense, words)
        final = timed(timings, "rerank", self.rerank, question, fused)
        timings["retrieval"] = ms(start)
        return {"filter": found, "dense": dense, "bm25": words, "fused": fused, "final": final, "timings": timings}

    def embed(self, question):
        return embed_texts([question])[0]  # the same model as the chunks (scripts/ingest.py)

    def dense_search(self, vector, found, limit=CANDIDATES):
        """Qdrant: the 20 chunks closest in meaning (cosine), only in the manuals of the models found."""
        hits = self.qdrant.query_points(self.collection, query=vector, query_filter=qdrant_filter(found), limit=limit).points
        return [(str(h.id), h.score) for h in hits]

    def sparse_search(self, question, found, limit=CANDIDATES):
        """BM25: the 20 chunks sharing the most (rare) words with the question, with the same filter."""
        scores = self.bm25.get_scores([w for w in tokens(question) if w not in NAMES])
        kept = [i for i, c in enumerate(self.chunks) if scores[i] > 0 and (not found or c["model"] in found)]
        return [(self.chunks[i]["id"], float(scores[i])) for i in sorted(kept, key=lambda i: scores[i], reverse=True)[:limit]]

    def reciprocal_rank_fusion(self, dense, sparse, k=RRF_K, top_n=CANDIDATES):
        """Score = 1 / (k + rank in dense) + 1 / (k + rank in BM25): only ranks count, so the two score scales
        don't matter, and a chunk found by both searches rises."""
        fused = defaultdict(float)
        for ranking in (dense, sparse):
            for rank, (chunk_id, _) in enumerate(ranking, start=1):
                fused[chunk_id] += 1 / (k + rank)
        return sorted(fused.items(), key=lambda x: x[1], reverse=True)[:top_n]

    def rerank(self, question, candidates, top_k=FINAL_K):
        """Cross-encoder (bge-reranker-base, served by TEI): reads the question and each candidate together, scores 0-1,
        keeps the best 5."""
        if not candidates:
            return []
        texts = [self.by_id[chunk_id]["content"] for chunk_id, _ in candidates]
        response = self.reranker.post("/rerank", json={"query": question, "texts": texts, "truncate": True})  # to 512 tokens
        response.raise_for_status()
        best = sorted(response.json(), key=lambda r: (-r["score"], r["index"]))[:top_k]  # equal scores keep the RRF order
        return [(candidates[r["index"]][0], r["score"]) for r in best]

    def source(self, n, chunk_id, score):
        c = self.by_id[chunk_id]
        return {
            "n": n,
            "chunk_id": c["chunk_id"],
            "appliance": f"{c['brand']} {c['model']}",
            "category": c["category"],
            "page": c["page"],
            "section": c["section"],
            "score": round(score, 3),
            "document_id": c["source"],
            "content": c["content"],
        }

    def prompt(self, question, final):
        """The excerpts numbered from [1], each with its appliance, page and section, then the question."""
        parts = []
        for n, (chunk_id, _) in enumerate(final, start=1):
            c = self.by_id[chunk_id]
            parts.append(
                f"[{n}] Notice {c['brand']} {c['model']} ({c['category']}), page {c['page']}, "
                f'section "{c["section"]}":\n{c["content"]}'
            )
        return "Excerpts:\n\n" + "\n\n".join(parts) + f"\n\nQuestion: {question}"

    def refusal(self, question, found, general):
        """The sentence that says these manuals don't cover the question; None if they do."""
        best = found["final"][0][1] if found["final"] else 0
        if general:
            return REFUSAL if best < MIN_GENERAL else None
        # Our model, but its manual may not cover the question: Gemma would then borrow a neighbouring procedure (the E02
        # "filter is blocked" steps for a leak), so we ask instead when little of the question, or its E-code, is in it.
        # "won’t" (a phone's apostrophe) counts as "won't", and one-letter pieces such as its "t" are left out.
        words = {w for w in tokens(question.replace("’", "'")) if w not in NAMES and len(w) > 1}  # minus our names
        manual = {w for c in self.chunks if c["model"] in found["filter"] for w in tokens(c["content"])}  # all its words
        idf = self.bm25.idf  # BM25's weight of each word of the manuals: the rarer, the higher (a word in none: 0)
        share = sum(idf.get(w, 0) for w in words & manual) / (sum(idf.get(w, 0) for w in words) or 1)  # E1 0.18
        codes = {w for w in words if re.fullmatch(CODE, w)}  # the E-codes asked about
        if share < MIN_COVERAGE or codes - manual:  # codes - manual: an E-code it doesn't list (E7's E99)
            chunks = [self.by_id[cid] for cid, _ in found["final"][:LLM_EXCERPTS]]
            topics = "; ".join(dict.fromkeys(f"{c['section']} (page {c['page']})" for c in chunks))
            listed = sorted(w.upper() for w in manual if re.fullmatch(CODE, w))  # the E-codes its manual lists
            if codes and listed:  # for an E-code, the closest topics are the E-codes its manual lists
                topics = "the codes " + ", ".join(listed)
            return f"{REFUSAL} Closest topics in the manual of {describe(found['filter'])}: {topics}. Is it one of these?"
        # An E-code its manual lists is answered even if the reranker scores it low: it reads French badly (E8 scored 0.020)
        return REFUSAL if best < MIN_SCORE and not codes else None

    def stream(self, question, history=()):
        """Yields ("retrieval", rankings), ("sources", the excerpts Gemma reads), ("token", text) pieces, ("done", summary).
        history: the earlier questions and answers of the conversation, oldest first. Three kinds of reply:
        - a fixed sentence, when we must ask for the model, or when the manual of the model named doesn't cover the question;
        - an answer from the manuals, with its sources;
        - a short reply by Gemma alone, for small talk and for what no manual covers."""
        start = time.perf_counter()
        named = bool(spot_filter(question))  # it names its model: searched as it is, in this manual only
        question, models = complete(question, [asked for asked, _ in reversed(history)])
        named = named or bool(models and error_code(question))  # an E-code too: only their own manual can explain it
        missing = not_covered(question, models)
        chat = not missing and not named and not in_a_manual(question)
        refusal, general = None, False
        for query, manuals in [(question, models)] if missing or named or chat else searches(question, history, models):
            found, general = self.retrieve(query, manuals), manuals != models
            refusal = self.refusal(query, found, general)
            if not refusal:
                question = query  # the one that found something
                break
        chat = chat or bool(refusal and not named and not missing)
        timings = found["timings"]
        used = [] if missing or chat else found["final"][:LLM_EXCERPTS]
        yield "retrieval", found
        yield "sources", [self.source(n, cid, s) for n, (cid, s) in enumerate(used, start=1)]
        if text := missing or (refusal if named else None):
            timings["ttft"] = timings["total"] = ms(start)
            yield "token", text
            yield "done", {"answer": text, "refused": True, "timings": timings, "retrieval": found}
            return
        numbers = [str(n) for n in range(1, len(used) + 1)]  # the excerpts Gemma reads: "1", "2", "3"
        cites = " or ".join(", ".join(f"[{n}]" for n in numbers).rsplit(", ", 1))  # "[1], [2] or [3]"
        system, message = SYSTEM.format(refusal=REFUSAL, cites=cites), self.prompt(question, used)
        if chat:
            system, message = CHAT, chat_message(question, history)
        messages = [{"role": "system", "content": system}, {"role": "user", "content": message}]

        def clean(citation):
            """Gemma sometimes cites a number that is no excerpt: "[4]" and "[14.1]" disappear, "[2, 4]" becomes "[2]"."""
            kept = ",".join(n for n in citation[2].split(",") if n.strip() in numbers).strip()
            return f"{citation[1]}[{kept}]" if kept else ""

        pieces, held, first = [], "", None  # held: the end of the text, not sent yet: it may be a citation cut in two pieces
        # closing(): if stream() is closed mid-answer (the client left), Ollama's stream is closed too, so Gemma stops
        with closing(ollama.chat(model=LLM_MODEL, messages=messages, stream=True, keep_alive="1h", options=OPTIONS)) as parts:
            for part in parts:
                held = CITATION.sub(clean, held + (part.message.content or ""))
                if ready := UNFINISHED.search(held).start():
                    first = first or ms(start)  # TTFT: question -> first word, search included
                    pieces.append(held[:ready])
                    yield "token", held[:ready]
                    held = held[ready:]
        text = "".join(pieces).strip()
        refused = chat or re.sub(r"^\W*(?:\d+\W+)?", "", text).startswith(REFUSAL.rstrip("."))  # ignore a leading "1." or "-"
        if general and not refused:
            text += note(models)
            yield "token", note(models)
        timings["ttft"], timings["total"] = first, ms(start)
        yield "done", {"answer": text, "refused": refused, "timings": timings, "retrieval": found}

    async def query_rag(self, query: str, history: Sequence[tuple[str, str]] = ()) -> AsyncGenerator:
        """The same pieces as stream(), for async code such as the FastAPI server of session 4. Each piece is made in a
        worker thread, so the slow steps (bge-m3, Qdrant, the reranker, Ollama) never block the event loop."""
        pieces, end = self.stream(query, history), object()  # end: what next() returns once stream() has nothing left
        try:
            while (piece := await anyio.to_thread.run_sync(next, pieces, end)) is not end:  # the loop serves others meanwhile
                yield piece
        finally:  # answer over, or client gone: anyio lets the running next() finish first, so stream() is free to close
            pieces.close()  # GeneratorExit inside stream(): its closing() closes Ollama's stream, so Gemma stops writing

    def answer(self, question):
        """The whole answer at once, for scripts and tests."""
        sources, summary = [], {}
        for kind, value in self.stream(question):
            if kind == "sources":
                sources = value
            elif kind == "done":
                summary = value
        return {**summary, "sources": sources}
