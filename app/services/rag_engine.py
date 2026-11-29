"""DépannIA · the RAG engine (session 3), following the course template rag_hybrid_poc.py step by step,
and what every script shares: the 13 manuals, the model filter and bge-m3.

question -> model filter -> dense search (Qdrant, bge-m3) + word search (BM25) -> RRF fusion (k = 60)
-> cross-encoder reranking (20 -> 5) -> Gemma 3 4B (Ollama) answers from the best 3, streamed. Each step is timed.
"""
import asyncio
import os
import re
import time
import unicodedata
from collections import defaultdict
from collections.abc import AsyncGenerator

import ollama
import torch
from qdrant_client import QdrantClient, models
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

# ── The 13 manuals and the model filter (also used by ingest.py and search_test.py) ──────────────────────────
# File in data/raw/ -> (brand, model, type): ingest.py writes these on every chunk
APPLIANCES = {
    "beko_bdin38540.pdf": ("Beko", "BDIN38540", "dishwasher"),
    "beko_bdis35030.pdf": ("Beko", "BDIS35030", "dishwasher"),
    "beko_dfn28r22b.pdf": ("Beko", "DFN28R22B", "dishwasher"),
    "beko_bflb1010w.pdf": ("Beko", "BFLB1010W", "washing machine"),
    "beko_b5wfst6914111w.pdf": ("Beko", "B5WFST6914111W", "washing machine"),
    "beko_cng4601dvps.pdf": ("Beko", "CNG4601DVPS", "fridge"),
    "bosch_wau28460my.pdf": ("Bosch", "WAU28460MY", "washing machine"),
    "bosch_wgg25402gb.pdf": ("Bosch", "WGG25402GB", "washing machine"),
    "bosch_wgj25400gb.pdf": ("Bosch", "WGJ25400GB", "washing machine"),
    "lg_f4v309wnw.pdf": ("LG", "F4V309WNW", "washing machine"),
    "samsung_rb36t620esa.pdf": ("Samsung", "RB36T620ESA", "fridge"),
    "electrolux_kod3h50bk.pdf": ("Electrolux", "KOD3H50BK", "oven"),
    "electrolux_eob2100cox.pdf": ("Electrolux", "EOB2100COX", "oven"),
}
BRANDS = ["Beko", "Bosch", "LG", "Samsung", "Electrolux"]
TYPES = {"dishwasher": ["dishwasher"], "washing machine": ["washing machine", "washer"],  # type -> words people use
         "fridge": ["fridge", "freezer", "refrigerator"], "oven": ["oven"]}


def plain(text):
    """'Washing-machine, E:18!' -> 'washing machine e 18 ': lower case, no accents, punctuation as spaces."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text)


def has(text, names):
    """Whole words only: 'washer' is not found inside 'dishwasher'."""
    return any(re.search(rf"\b{re.escape(name)}\b", text) for name in names)


def spot_filter(question):
    """The models of ours the question names, even written 'bdin 38540'; [] if none."""
    glued = plain(question).replace(" ", "")
    return [model for _, model, _ in APPLIANCES.values() if model.lower() in glued]


def qdrant_filter(found):
    """Qdrant search limited to the chunks of these models (None = all 13 manuals)."""
    return models.Filter(must=[models.FieldCondition(key="model", match=models.MatchAny(any=found))]) if found else None


def describe(found):
    return "model " + ", ".join(found) if found else "none, all 13 manuals"


def not_covered(question):
    """None when the question names one of our models; otherwise the reply, which never guesses a model."""
    if spot_filter(question):
        return None
    text = plain(question)
    brands = [brand for brand in BRANDS if has(text, [brand.lower()])]
    types = [kind for kind, words in TYPES.items() if has(text, words)]
    if not brands:
        reply = "DépannIA only has manuals for Beko, Bosch, LG, Samsung and Electrolux."
        if types:
            ours = [f"{b} {m}" for b, m, t in APPLIANCES.values() if t in types]
            reply += f" Its {' and '.join(types)} manuals: {', '.join(ours)}."
        return reply + " Which brand and model is your appliance?"
    named = " / ".join(brands) + (" " + " / ".join(types) if types else "")
    ours = [f"{b} {m}" + ("" if types else f" ({t})") for b, m, t in APPLIANCES.values()
            if b in brands and (not types or t in types)]
    if ours:
        return f"Which model is your {named}? DépannIA has these manuals: {', '.join(ours)}."
    theirs = [f"{b} {m} ({t})" for b, m, t in APPLIANCES.values() if b in brands]
    return f"DépannIA has no {named} manual. Its {' / '.join(brands)} manuals: {', '.join(theirs)}."


def load_embedder():
    """bge-m3 (1,024 numbers per text), half precision when possible, its slow first call already done."""
    model = SentenceTransformer("BAAI/bge-m3")
    if torch.cuda.is_available():
        model.half()  # about twice as fast, same ranking
        torch.cuda.empty_cache()  # give back the memory of the full-size copy
    model.encode("warm-up")
    return model


# ── The engine ──────────────────────────────────────────────────────────────────────────────────────────────
QDRANT_URL = os.getenv("QDRANT_URL", "http://127.0.0.1:6333")  # not "localhost": Windows tries IPv6 first (5 s per call)
COLLECTION = os.getenv("QDRANT_COLLECTION", "depannia")
LLM_MODEL = os.getenv("LLM_MODEL", "gemma3:4b")
CANDIDATES, RRF_K, FINAL_K, LLM_EXCERPTS = 20, 60, 5, 3  # per search, RRF smoothing, kept by the reranker, read by Gemma
# Tried 2 excerpts: faster first word, but Faithfulness fell from 0.85 to 0.78 (Gemma filled gaps), so Gemma reads 3.
MIN_SCORE = 0.03  # best reranker score under this: refuse without Gemma (traps scored 0.009 at most, real answers 0.091+)
MIN_COVERAGE = 0.2  # share of the question its manual has, rare words weighing more: under it, ask (E1 0.18, golden 0.466+)
# 0.2, not 0.3: on 45 new wordings of the golden questions, 0.3 wrongly asked 3 times and 0.2 never (both still ask for E1).
CODE = r"e\d{2,3}"  # an E-code (the error codes of our manuals) once tokens() glued it: "E99" -> e99, "E:02" -> e02
OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 300}  # same answer every run; context size; answer budget
REFUSAL = "The manuals don't allow me to conclude on this question."
STOPWORDS = {"a", "an", "the", "my", "i", "is", "are", "to", "of", "in", "for", "and", "or", "it", "do", "does", "how",
             "what", "when", "where", "can", "with", "this", "that", "you", "your", "be"}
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
        """Load once: every chunk (for BM25 and the citations), the BM25 index, bge-m3 and the cross-encoder."""
        start = time.perf_counter()
        self.collection, self.qdrant = collection, QdrantClient(url=QDRANT_URL, timeout=30)
        points, _ = self.qdrant.scroll(collection, limit=self.qdrant.count(collection).count or 1, with_payload=True)
        self.chunks = [{"id": str(p.id), **p.payload} for p in points]
        self.by_id = {c["id"]: c for c in self.chunks}
        self.bm25 = BM25Okapi([tokens(c["content"]) for c in self.chunks])
        self.embedder = load_embedder()
        self.reranker = CrossEncoder("BAAI/bge-reranker-base", max_length=512)
        if torch.cuda.is_available():
            getattr(self.reranker, "model", self.reranker).half()  # half precision: faster, same order
        self.reranker.predict([("warm-up", "warm-up")])  # the first prediction is slow: done here
        if torch.cuda.is_available():
            torch.cuda.empty_cache()  # give back the memory of the full-size copies
        self.load_s = round(time.perf_counter() - start, 1)

    def retrieve(self, question):
        """The template's steps, each timed: dense_search, sparse_search, reciprocal_rank_fusion, rerank."""
        start, timings = time.perf_counter(), {}
        found = spot_filter(question)
        vector = timed(timings, "embed", self.embed, question)
        dense = timed(timings, "qdrant", self.dense_search, vector, found)
        words = timed(timings, "bm25", self.sparse_search, question, found)
        fused = timed(timings, "rrf", self.reciprocal_rank_fusion, dense, words)
        final = timed(timings, "rerank", self.rerank, question, fused)
        timings["retrieval"] = ms(start)
        return {"filter": found, "dense": dense, "bm25": words, "fused": fused, "final": final, "timings": timings}

    def embed(self, question):
        return self.embedder.encode(question, normalize_embeddings=True).tolist()  # same model and settings as the chunks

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
        """Cross-encoder: reads the question and each candidate together, scores 0-1, keeps the best 5."""
        if not candidates:
            return []
        scores = self.reranker.predict([(question, self.by_id[chunk_id]["content"]) for chunk_id, _ in candidates])
        return sorted(zip([chunk_id for chunk_id, _ in candidates], map(float, scores)), key=lambda x: x[1], reverse=True)[:top_k]

    def source(self, n, chunk_id, score):
        c = self.by_id[chunk_id]
        return {"n": n, "appliance": f"{c['brand']} {c['model']}", "category": c["category"], "page": c["page"],
                "section": c["section"], "score": round(score, 3), "file": c["source"], "content": c["content"]}

    def prompt(self, question, final):
        """The excerpts numbered from [1], each with its appliance, page and section, then the question."""
        parts = []
        for n, (chunk_id, _) in enumerate(final, start=1):
            c = self.by_id[chunk_id]
            parts.append(f"[{n}] Notice {c['brand']} {c['model']} ({c['category']}), page {c['page']}, "
                         f"section \"{c['section']}\":\n{c['content']}")
        return "Excerpts:\n\n" + "\n\n".join(parts) + f"\n\nQuestion: {question}"

    def stream(self, question):
        """Yields ("retrieval", rankings), ("sources", the excerpts Gemma reads), ("token", text) pieces, ("done", summary).
        Gemma is not called when no model of ours is named, when little of the question or its E-code is in that model's
        manual (we ask instead), or when the best reranker score is under MIN_SCORE, except for an E-code its manual lists."""
        start = time.perf_counter()
        reply = not_covered(question)  # no model of ours: say what DépannIA has, never guess the model
        found = self.retrieve(question)
        timings = found["timings"]
        used = [] if reply else found["final"][:LLM_EXCERPTS]
        yield "retrieval", found
        yield "sources", [self.source(n, cid, s) for n, (cid, s) in enumerate(used, start=1)]
        # Our model, but its manual may not cover the question: Gemma would then borrow a neighbouring procedure (the E02
        # "filter is blocked" steps for a leak), so we ask instead when little of the question, or its E-code, is in it.
        # "won’t" (a phone's apostrophe) counts as "won't", and one-letter pieces such as its "t" are left out.
        words = {w for w in tokens(question.replace("’", "'")) if w not in NAMES and len(w) > 1}  # minus our names
        manual = {w for c in self.chunks if c["model"] in found["filter"] for w in tokens(c["content"])}  # all its words
        idf = self.bm25.idf  # BM25's weight of each word of the manuals: the rarer, the higher (a word in none: 0)
        share = sum(idf.get(w, 0) for w in words & manual) / (sum(idf.get(w, 0) for w in words) or 1)  # E1 0.18, E2 0
        codes = {w for w in words if re.fullmatch(CODE, w)}  # the E-codes asked about
        if not reply and (share < MIN_COVERAGE or codes - manual):  # codes - manual: an E-code it doesn't list (E7's E99)
            topics = "; ".join(dict.fromkeys(f"{self.by_id[cid]['section']} (page {self.by_id[cid]['page']})" for cid, _ in used))
            listed = sorted(w.upper() for w in manual if re.fullmatch(CODE, w))  # the E-codes its manual lists
            if codes and listed:  # for an E-code, the closest topics are the E-codes its manual lists
                topics = "the codes " + ", ".join(listed)
            reply = f"{REFUSAL} Closest topics in the manual of {describe(found['filter'])}: {topics}. Is it one of these?"
        # An E-code its manual lists is answered even if the reranker scores it low: it reads French badly (E8 scored 0.020)
        if reply or not used or (used[0][1] < MIN_SCORE and not codes):
            text = reply or REFUSAL
            timings["ttft"] = timings["total"] = ms(start)
            yield "token", text
            yield "done", {"answer": text, "refused": True, "timings": timings, "retrieval": found}
            return
        cites = " or ".join(", ".join(f"[{n}]" for n in range(1, len(used) + 1)).rsplit(", ", 1))  # "[1], [2] or [3]"
        messages = [{"role": "system", "content": SYSTEM.format(refusal=REFUSAL, cites=cites)},
                    {"role": "user", "content": self.prompt(question, used)}]
        pieces, first = [], None
        for part in ollama.chat(model=LLM_MODEL, messages=messages, stream=True, keep_alive="1h", options=OPTIONS):
            if part.message.content:
                first = first or ms(start)  # TTFT: question -> first word, search included
                pieces.append(part.message.content)
                yield "token", part.message.content
        text = "".join(pieces).strip()
        timings["ttft"], timings["total"] = first, ms(start)
        refused = re.sub(r"^\W*(?:\d+\W+)?", "", text).startswith(REFUSAL.rstrip("."))  # ignore a leading "1." or "-"
        yield "done", {"answer": text, "refused": refused, "timings": timings, "retrieval": found}

    async def query_rag(self, query: str) -> AsyncGenerator:
        """The same pieces as stream(), for async code such as the FastAPI server of session 4. Each piece is made in a
        worker thread, so the slow steps (bge-m3, Qdrant, the reranker, Ollama) never block the event loop."""
        pieces, end = self.stream(query), object()  # end: what next() returns once stream() has nothing left
        while (piece := await asyncio.to_thread(next, pieces, end)) is not end:  # the loop serves others meanwhile
            yield piece

    def answer(self, question):
        """The whole answer at once, for scripts and tests."""
        sources, summary = [], {}
        for kind, value in self.stream(question):
            if kind == "sources":
                sources = value
            elif kind == "done":
                summary = value
        return {**summary, "sources": sources}
