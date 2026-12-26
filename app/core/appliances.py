"""What every DépannIA program shares: the 13 manuals, the reading of a question (its model, its problem), and bge-m3 (in Ollama).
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
# Appliances we have no manual for: other brands, other types
NOT_OURS = ["whirlpool", "siemens", "miele", "aeg", "candy", "hoover", "indesit", "hotpoint", "haier", "hisense", "brandt"]
NOT_OURS += ["zanussi", "dryer", "microwave", "hob", "hood", "kettle", "toaster", "coffee machine", "vacuum cleaner", "boiler"]
TYPES = {  # type -> words people use
    "dishwasher": ["dishwasher"],
    "washing machine": ["washing machine", "washer"],
    "fridge": ["fridge", "freezer", "refrigerator"],
    "oven": ["oven"],
}
# Words that tell no problem: with only these, a message is small talk ("who are you?") or the answer to our "Which model is
# it?" ("it's the LG F4V309WNW")
SMALL_WORDS = {"a", "an", "the", "this", "that", "it", "its", "s", "i", "m", "me", "my", "you", "your", "we", "us"}
SMALL_WORDS |= {"am", "is", "are", "be", "was", "do", "does", "did", "have", "has", "had", "got", "can", "could", "need", "help"}
SMALL_WORDS |= {"who", "what", "which", "when", "where", "why", "how", "and", "or", "but", "so", "not", "no", "yes", "ok", "one"}
SMALL_WORDS |= {"about", "for", "in", "of", "on", "to", "with", "hi", "hello", "hey", "good", "please", "thank", "thanks"}
SMALL_WORDS |= {"there", "any", "available", "brand", "model", "name", "problem", "issue", "question", "conversation"}
SMALL_WORDS |= {"ask", "asked", "tell", "told", "say", "said", "first", "last", "next", "step", "before", "again", "remember"}
SMALL_WORDS |= {word for names in [BRANDS, *TYPES.values()] for word in " ".join(names).lower().split()}
# A plural asks what DépannIA covers: "which washing machines do you have?"
PLURALS = {"appliances", "brands", "machines", "manuals", "models", "dishwashers", "washers", "fridges", "freezers", "ovens"}
LISTS = "\n".join(
    f"- {kind.capitalize()}s: " + ", ".join(f"{b} {m}" for b, m, t in APPLIANCES.values() if t == kind) for kind in TYPES
)


def plain(text):
    """'Washing-machine, E:18!' -> 'washing machine e 18 ': lower case, no accents, punctuation as spaces."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text)


def has(text, names):
    """Whole words only, plural or not: 'washer' is found in 'washers', not inside 'dishwasher'."""
    return any(re.search(rf"\b{re.escape(name)}s?\b", text) for name in names)


def spot_filter(question):
    """The models of ours the question names, even written 'bdin 38540'; [] if none."""
    glued = plain(question).replace(" ", "")
    return [model for _, model, _ in APPLIANCES.values() if model.lower() in glued]


def named(question):
    """What the question names: brands, types of appliance, and models of ours."""
    text = plain(question)
    brands = [brand for brand in BRANDS if has(text, [brand.lower()])]
    return brands, [kind for kind, words in TYPES.items() if has(text, words)], spot_filter(question)


def not_ours(question):
    """It speaks of an appliance we have no manual for: "my Siemens", "my dryer", or a mistyped model ("BDIN3854")."""
    mistyped = re.search(r"\b(?=\w{6})[a-z]+\d", plain(question)) and not spot_filter(question)
    return bool(mistyped) or has(plain(question), NOT_OURS)


def error_code(question):
    """An E-code: "E02", "E:18", "f 21"."""
    return re.search(r"\b[ef][ :-]?\d{2,3}\b", question, re.IGNORECASE)


def fitting(brands, types):
    """Our appliances of these brands and types; all 13 if none is given."""
    return [a for a in APPLIANCES.values() if (not brands or a[0] in brands) and (not types or a[2] in types)]


def names(found):
    """'LG F4V309WNW' for ['F4V309WNW']."""
    return " / ".join(f"{b} {m}" for b, m, _ in APPLIANCES.values() if m in found)


def topic(question):
    """The words that tell the problem: ['leaking'] in 'my LG F4V309WNW is leaking', none in 'it's the LG F4V309WNW'."""
    words, model = plain(question).split(), "".join(spot_filter(question)).lower()
    if PLURALS & set(words) and not model:
        return []
    return [word for word in words if word not in SMALL_WORDS and word not in model]


def last_appliance(earlier):
    """The model of the last appliance the conversation speaks of (earlier: its questions, latest first), as it was understood
    then: "my LG" is still the F4V309WNW named before. [] if we don't know it."""
    for n, question in enumerate(earlier, start=1):
        if any(named(question)) or not_ours(question):
            return complete(question, earlier[n:])[1]
    return []


def complete(question, earlier):
    """A question needs a problem and a model: the one it doesn't give comes from the conversation (earlier: its questions,
    latest first). Returns what to search, and the models whose manuals to search."""
    brands, types, found = named(question)
    if found and not topic(question):  # "LG F4V309WNW": still the problem told just before, if it had no model yet
        before = next(filter(topic, earlier), question)
        question = question if spot_filter(before) else before
    elif topic(question) and not found:  # "how do I clean it?": still the last appliance named, if we know its model
        last = last_appliance(earlier)
        unsure = not_ours(question) or (types and not brands)  # "my Siemens", "my washer": we ask
        found = [model for _, model, _ in fitting(brands, types) if model in last and not unsure]
    return question, found


def qdrant_filter(found):
    """Qdrant search limited to the chunks of these models (None = all 13 manuals)."""
    return models.Filter(must=[models.FieldCondition(key="model", match=models.MatchAny(any=found))]) if found else None


def describe(found):
    return "model " + ", ".join(found) if found else "none, all 13 manuals"


def not_covered(question, found=None):
    """What to ask before searching, or None. Codes and steps change from one model to another, so DépannIA never guesses the
    model behind a code or "my dishwasher". A general question ("how do I clean an oven?") needs no model."""
    if found := found or spot_filter(question):
        return None if topic(question) else f"What is the problem with your {names(found)}?"
    brands, types, _ = named(question)
    ours = fitting(brands, types)
    mine = {"my", "our"} & set(plain(question).split())
    if not error_code(question) and not ((brands or types) and (mine or not ours or not topic(question))):
        return None
    if not brands and not types:
        return f"That depends on the model. Which of these 13 appliances is yours?\n{LISTS}"
    if not brands:
        return (
            f"DépannIA only has manuals for Beko, Bosch, LG, Samsung and Electrolux. Its {' and '.join(types)} manuals: "
            f"{', '.join(f'{b} {m}' for b, m, _ in ours)}. Which brand and model is your appliance?"
        )
    yours = " / ".join(brands) + (" " + " / ".join(types) if types else "")
    if ours:
        manuals = ", ".join(f"{b} {m}" + ("" if types else f" ({t})") for b, m, t in ours)
        return f"Which model is your {yours}? DépannIA has these manuals: {manuals}."
    theirs = ", ".join(f"{b} {m} ({t})" for b, m, t in APPLIANCES.values() if b in brands)
    return f"DépannIA has no {yours} manual. Its {' / '.join(brands)} manuals: {theirs}."


# Asked at startup, so no user waits for the slow first calls. Like a real question on purpose: it names one of our models,
# and it is as long (about 25 tokens): after 5 or 14 tokens, the first user's question took 85 ms to encode instead of 32
WARM_UP = "My Beko BDIN38540 dishwasher does not dry the dishes well. What should I check first?"


def embed_texts(texts):
    """The bge-m3 vector of each text (1,024 numbers, length 1), computed by Ollama, which keeps the model loaded 1 h."""
    return ollama.embed(model="bge-m3", input=texts, keep_alive="1h").embeddings
