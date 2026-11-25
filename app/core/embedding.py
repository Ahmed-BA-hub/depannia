"""DépannIA · bge-m3, loaded inside our program as in the course template (SentenceTransformer).
Used by ingest.py, search_test.py, benchmark.py and the RAG engine, so chunks and questions get the same model.
"""
import torch
from sentence_transformers import SentenceTransformer


def load_embedder():
    """bge-m3 (1,024 numbers per text), half precision when possible, its slow first call already done."""
    model = SentenceTransformer("BAAI/bge-m3")
    if torch.cuda.is_available():
        model.half()  # about twice as fast, same ranking
        torch.cuda.empty_cache()  # give back the memory of the full-size copy
    model.encode("warm-up")
    return model
