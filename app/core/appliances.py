"""What every DépannIA program shares: the 13 manuals, the model filter read in the question, and bge-m3 (in Ollama).
Used by app/services/rag_engine.py, scripts/ingest.py, scripts/search_test.py and scripts/rag_hybrid_poc.py.
"""

import re
import unicodedata

import ollama
from qdrant_client import models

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
TYPES = {  # type -> words people use
    "dishwasher": ["dishwasher"],
    "washing machine": ["washing machine", "washer"],
    "fridge": ["fridge", "freezer", "refrigerator"],
    "oven": ["oven"],
}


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
    ours = [
        f"{b} {m}" + ("" if types else f" ({t})") for b, m, t in APPLIANCES.values() if b in brands and (not types or t in types)
    ]
    if ours:
        return f"Which model is your {named}? DépannIA has these manuals: {', '.join(ours)}."
    theirs = [f"{b} {m} ({t})" for b, m, t in APPLIANCES.values() if b in brands]
    return f"DépannIA has no {named} manual. Its {' / '.join(brands)} manuals: {', '.join(theirs)}."


# Asked at startup, so no user waits for the slow first calls. Like a real question on purpose: it names one of our models,
# and it is as long (about 25 tokens): after 5 or 14 tokens, the first user's question took 85 ms to encode instead of 32
WARM_UP = "My Beko BDIN38540 dishwasher does not dry the dishes well. What should I check first?"


def embed_texts(texts):
    """The bge-m3 vector of each text (1,024 numbers, length 1), computed by Ollama, which keeps the model loaded 1 h."""
    return ollama.embed(model="bge-m3", input=texts, keep_alive="1h").embeddings
