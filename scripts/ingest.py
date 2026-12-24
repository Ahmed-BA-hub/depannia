"""DépannIA · session 2 ingestion: the 13 PDFs -> clean text -> chunks -> bge-m3 vectors -> Qdrant.

Run from the repo folder:  python scripts/ingest.py       512 tokens, collection "depannia"
                           python scripts/ingest.py 256   256 tokens, collection "depannia_256" (benchmark)
"""

import asyncio
import hashlib
import os
import re
import sys
import time
import unicodedata
import uuid
from collections import Counter
from datetime import UTC, datetime
from itertools import takewhile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "app" can be imported
os.environ["PYMUPDF_SUGGEST_LAYOUT_ANALYZER"] = "0"  # hide PyMuPDF's advert for its add-on

import pymupdf
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import AsyncQdrantClient, models
from transformers import AutoTokenizer

from app.core.appliances import APPLIANCES, embed_texts

CHUNK_SIZE = int(sys.argv[1]) if len(sys.argv) > 1 else 512
COLLECTION = "depannia" if CHUNK_SIZE == 512 else f"depannia_{CHUNK_SIZE}"
INGESTED_AT = datetime.now(UTC).isoformat(timespec="seconds")
ICON_FONTS = ("symb", "warn", "ding")  # fonts whose letters are drawn icons (Beko "ZIWARNUN", Bosch "BSHSymbPW3")
NOT_TITLES = {
    "note",
    "notes",
    "notice",
    "warning",
    "caution",
    "danger",
    "important",
    "tip",
    "tips",
    "information",
    "info",
    "note/tip",
    "english",
}  # bold labels and language tabs, not section titles
LABEL = re.compile(r"(note|notes|notice|warning|caution|danger|tip)\s*[!:]", re.IGNORECASE)  # "Caution! Damage..."
LEADER = re.compile(r"\.{4,}|(\. ){3,}")  # contents line: "Troubleshooting ........ 43"
PAGE_REF = re.compile(r"….{0,12}$|,\s?\d{1,3}(,\s?\d{1,3})*$|\b(p\.|page)\s?\d+$", re.IGNORECASE)  # index: "Maintenance, 33"
ODD = str.maketrans({"\uf06e": "-", "\uf06c": "-", "\uf077": "-", "\uf0b7": "-"})  # bullets drawn with icon fonts
VOCAB = set()  # every word of the 13 manuals, filled in main()


# ── Tidy the text ───────────────────────────────────────────────────────────
def corpus_words():
    words = set()
    for source in APPLIANCES:
        try:
            for page in pymupdf.open(f"data/raw/{source}"):
                words.update(re.findall(r"\w+", page.get_text().lower()))
        except (OSError, RuntimeError):
            pass  # an unreadable manual is reported by read_manual()
    return words


def clean(text):
    """Plain characters ('ﬁ' -> 'fi', odd spaces), no invisible ones, and a word cut at a line end glued back
    only if the whole word exists in the manuals ('main-|tenance' -> 'maintenance', 'after-sales' stays)."""
    text = unicodedata.normalize("NFKC", text.translate(ODD))
    text = re.sub("[\u2060\u200b\xad\ue000-\uf8ff\ufffd]", "", text)
    text = re.sub(
        r"(\w+)[-\u2010][ \t]*\n[ \t]*(\w+)", lambda m: m[1] + m[2] if (m[1] + m[2]).lower() in VOCAB else f"{m[1]}-{m[2]}", text
    )
    return re.sub(r"[ \t]+", " ", text).strip()


def is_navigation(text):
    """Contents or index page (8+ lines, 40% of them page references): it names every topic, explains none."""
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("## ")]
    refs = sum(bool(LEADER.search(line) or PAGE_REF.search(line)) for line in lines)
    return len(lines) >= 8 and refs >= 0.4 * len(lines)


# ── Read a page like a person ───────────────────────────────────────────────
def edge_key(block, height):
    """Text of a box in the top or bottom 10% of the page, digits as '#' ('EN / 3' = 'EN / 5'); None elsewhere."""
    if block["bbox"][3] > 0.1 * height and block["bbox"][1] < 0.9 * height:
        return None
    text = " ".join(s["text"] for line in block["lines"] for s in line["spans"])
    return re.sub(r"\d+", "#", " ".join(text.split())) or None


def running_lines(doc):
    """Headers and footers: the same edge text on 4+ pages of a manual."""
    seen = Counter(edge_key(b, page.rect.height) for page in doc for b in page.get_text("dict")["blocks"] if b["type"] == 0)
    return {key for key, pages in seen.items() if key and pages >= 4}


def read_page(page, running):
    """Tables as Markdown, short bold or big lines as '## Title', then left column top to bottom, then right."""
    try:
        tables = [t for t in page.find_tables().tables if t.row_count >= 2 and t.col_count >= 2]
    except Exception:  # noqa: BLE001 - a page whose tables can't be detected is still read as text
        tables = []
    blocks = [b for b in page.get_text("dict")["blocks"] if b["type"] == 0 and edge_key(b, page.rect.height) not in running]
    sizes = Counter(round(s["size"]) for b in blocks for line in b["lines"] for s in line["spans"] if s["text"].strip())
    body = sizes.most_common(1)[0][0] if sizes else 0  # the body text size
    items = [(t.bbox, t.to_markdown().strip()) for t in tables]
    for b in blocks:
        x, y = (b["bbox"][0] + b["bbox"][2]) / 2, (b["bbox"][1] + b["bbox"][3]) / 2
        if any(t.bbox[0] <= x <= t.bbox[2] and t.bbox[1] <= y <= t.bbox[3] for t in tables):
            continue  # its text is already in the table
        lines = [[s for s in line["spans"] if not any(f in s["font"].lower() for f in ICON_FONTS)] for line in b["lines"]]
        spans = [s for line in lines for s in line if s["text"].strip()]
        text = "\n".join("".join(s["text"] for s in line) for line in lines).strip()
        if not spans or not text:
            continue
        flat = " ".join(text.split())
        bold_or_big = all(s["flags"] & 16 or "bold" in s["font"].lower() or s["size"] >= body + 1.5 for s in spans)
        if (
            bold_or_big
            and len(flat) <= 80
            and sum(c.isalpha() for c in flat) >= 4
            and flat.lower().strip(" :!") not in NOT_TITLES
            and not LABEL.match(flat)
            and not flat.startswith("www")
        ):
            text = "## " + " ".join(clean(text).split())
        items.append((b["bbox"], text))
    items.sort(key=lambda item: (item[0][0] > page.rect.width / 2, item[0][1]))
    return "\n\n".join(text for _, text in items)


def read_manual(source):
    """One PDF -> its SHA-256 fingerprint and the text of each page (None, [] if it can't be opened)."""
    path = f"data/raw/{source}"
    try:
        doc = pymupdf.open(path)
        running = running_lines(doc)
        return hashlib.sha256(Path(path).read_bytes()).hexdigest(), [read_page(page, running) for page in doc]
    except (OSError, RuntimeError) as error:
        print(f"{source}: skipped, cannot read it ({error})")
        return None, []


# ── Cut into labelled chunks ────────────────────────────────────────────────
def chunk_manual(source, sha256, pages, splitter):
    """Page by page, so each chunk has one exact page to cite; a chunk's section is the title it starts under."""
    brand, model, category = APPLIANCES[source]
    doc_id, chunks, skipped, section = source.removesuffix(".pdf"), [], 0, ""
    for page_number, raw in enumerate(pages, start=1):
        text = clean(raw)
        if text and is_navigation(text):
            skipped += 1
            continue
        for piece in splitter.split_text(text):
            lead = [
                line[3:]
                for line in takewhile(lambda line: line.startswith("## "), (line for line in piece.splitlines() if line.strip()))
            ]
            chunks.append(
                {
                    "doc_id": doc_id,
                    "chunk_id": f"{doc_id}_{len(chunks)}",
                    "title": f"Notice {brand} {model}",
                    "source": source,
                    "sha256": sha256,
                    "page": page_number,
                    "section": lead[-1] if lead else section,
                    "category": category,
                    "brand": brand,
                    "model": model,
                    "date": INGESTED_AT,
                    "content": piece,
                }
            )
            titles = re.findall(r"^## (.+)$", piece, flags=re.MULTILINE)
            section = titles[-1] if titles else section
    return chunks, skipped


# ── Store in Qdrant ─────────────────────────────────────────────────────────
async def store(chunks, vectors):
    """New collection (cosine, HNSW m = 16, ef_construct = 100, texts on disk), then batches of 64 sent together.
    Point id = uuid5 of the chunk id: the same chunk always gets the same id."""
    client = AsyncQdrantClient(url="http://127.0.0.1:6333", timeout=60)  # not "localhost": Windows tries IPv6 first
    if await client.collection_exists(COLLECTION):
        await client.delete_collection(COLLECTION)
    await client.create_collection(
        COLLECTION,
        vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
        hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100),
        on_disk_payload=True,
    )
    await client.create_payload_index(COLLECTION, "model", field_schema="keyword")  # the search filters on it
    points = [
        models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["chunk_id"])), vector=v, payload=c)
        for c, v in zip(chunks, vectors)
    ]
    await asyncio.gather(*(client.upsert(COLLECTION, points[i : i + 64]) for i in range(0, len(points), 64)))
    print((await client.count(COLLECTION)).count, "points stored in", COLLECTION)
    await client.close()


def main():
    start = time.perf_counter()
    VOCAB.update(corpus_words())
    splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(  # sizes counted with bge-m3's own tokenizer
        AutoTokenizer.from_pretrained("BAAI/bge-m3"),
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_SIZE // 8,
        separators=["\n## ", "\n\n", "\n", " ", ""],
    )
    chunks, vectors, pages_read, skipped_total = [], [], 0, 0
    for source in APPLIANCES:
        sha256, pages = read_manual(source)
        if sha256 is None:
            continue
        doc_chunks, skipped = chunk_manual(source, sha256, pages, splitter)
        texts = [c["content"] for c in doc_chunks]
        for i in range(0, len(texts), 64):  # embeddings by batches of 64
            vectors += embed_texts(texts[i : i + 64])
        chunks, pages_read, skipped_total = chunks + doc_chunks, pages_read + len(pages), skipped_total + skipped
        print(f"{source}: {len(pages)} pages, {skipped} contents/index skipped, {len(doc_chunks)} chunks", flush=True)
    if not chunks:  # wrong folder or no readable PDF: stop before touching Qdrant
        sys.exit("No chunk read: run it from the repo folder, next to data/raw/. Qdrant was not changed.")
    print(f"Total: {pages_read} pages ({skipped_total} skipped), {len(chunks)} chunks · {time.perf_counter() - start:.0f} s")
    asyncio.run(store(chunks, vectors))


if __name__ == "__main__":
    main()
