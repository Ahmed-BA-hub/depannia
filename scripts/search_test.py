# =============================================================================
# DépannIA · search_test.py
# EN: Asks a question about ONE appliance: finds the 5 closest chunks of its manual
#     (with scores), then Gemma writes a short answer from those chunks only, citing pages.
# FR: Pose une question sur UN appareil : trouve les 5 chunks les plus proches de sa notice
#     (avec scores), puis Gemma rédige une réponse courte à partir de ces chunks seulement.
# Run / Lancer : python scripts/search_test.py "Mon lave-vaisselle affiche E:02, que faire ?" DFS26020W
# =============================================================================
import sys

import ollama
from qdrant_client import QdrantClient, models

# ── 1 · Question and appliance / Question et appareil ───────────────────────
# EN: Read the question and the model typed in the command.
#     The model is the filter: we only search inside that appliance's manual.
# FR: Lire la question et le modèle tapés dans la commande.
#     Le modèle sert de filtre : on cherche seulement dans la notice de cet appareil.
question, model = sys.argv[1], sys.argv[2]

# ── 2 · Question → vector / Question → vecteur ──────────────────────────────
# EN: bge-m3 turns the question into 1,024 numbers. Same model as in ingest.py,
#     so the question and the chunks sit on the same map of meanings.
# FR: bge-m3 transforme la question en 1 024 nombres. Même modèle que dans ingest.py,
#     donc la question et les chunks sont sur la même carte des sens.
vector = ollama.embed(model="bge-m3", input=question)["embeddings"][0]

# ── 3 · Search Qdrant / Recherche dans Qdrant ───────────────────────────────
# EN: Qdrant compares the question with this model's chunks only (filter on "model"),
#     by cosine similarity, and returns the 5 closest, best first.
#     No result = wrong model name, so we stop here instead of asking Gemma.
# FR: Qdrant compare la question aux chunks de ce modèle seulement (filtre sur « model »),
#     par similarité cosinus, et renvoie les 5 plus proches, du meilleur au moins bon.
#     Aucun résultat = mauvais nom de modèle : on s'arrête ici, sans interroger Gemma.
client = QdrantClient(url="http://localhost:6333")
hits = client.query_points(
    "depannia",
    query=vector,
    query_filter=models.Filter(must=[
        models.FieldCondition(key="model", match=models.MatchValue(value=model))
    ]),
    limit=5,
).points
if not hits:
    sys.exit("No results: check the model name / Aucun résultat : vérifie le nom du modèle")

# ── 4 · Show the 5 chunks / Afficher les 5 chunks ───────────────────────────
# EN: For each chunk: rank, cosine score (closer to 1 = closer in meaning),
#     its payload labels (brand, model, category, file, page) and the start of its text.
# FR: Pour chaque chunk : rang, score cosinus (plus proche de 1 = plus proche par le sens),
#     les étiquettes du payload (marque, modèle, catégorie, fichier, page) et le début du texte.
first = hits[0].payload
print(f"\nTop 5 · {first['brand']} {first['model']} ({first['category']})\n")
for rank, h in enumerate(hits, start=1):
    p = h.payload
    print(f"#{rank}  score {h.score:.3f}  {p['source']}  page {p['page']}")
    print("    " + " ".join(p["content"].split())[:300] + " ...\n")

# ── 5 · The prompt / Le prompt ──────────────────────────────────────────────
# EN: The rules tell Gemma to answer ONLY from these 5 chunks, in 5 steps max, citing the page,
#     and to say "the manual doesn't allow a conclusion" when the answer isn't there (no invention).
#     Each chunk is labeled with its page, so Gemma can cite it.
# FR: Les règles demandent à Gemma de répondre UNIQUEMENT à partir de ces 5 chunks, en 5 étapes max,
#     en citant la page, et de dire « la notice ne permet pas de conclure » sinon (pas d'invention).
#     Chaque chunk porte sa page, pour que Gemma puisse la citer.
rules = (
    "Tu es DépannIA, un assistant de service après-vente pour l'électroménager. "
    "Réponds en français, en 5 étapes courtes au maximum, uniquement à partir des extraits de notice fournis. "
    "Cite la page de chaque information au format [page N]. "
    "Si les extraits ne contiennent pas la réponse, réponds : « La notice ne permet pas de conclure. » "
    "et conseille de contacter le service après-vente."
)
extracts = "\n\n".join(f"[page {h.payload['page']}]\n{h.payload['content']}" for h in hits)
message = f"Appareil : {model}\n\nExtraits de la notice :\n{extracts}\n\nQuestion : {question}"

# ── 6 · Gemma writes the answer / Gemma rédige la réponse ───────────────────
# EN: Gemma 3 4B (in Ollama) reads the rules + chunks and prints its answer word by word (streaming).
#     temperature 0 = always the most likely word, so the same answer every time;
#     num_ctx 8192 = enough room to read all 5 chunks.
# FR: Gemma 3 4B (dans Ollama) lit les règles + les chunks et affiche sa réponse mot par mot (streaming).
#     temperature 0 = toujours le mot le plus probable, donc la même réponse à chaque fois ;
#     num_ctx 8192 = assez de place pour lire les 5 chunks.
print("DépannIA :")
stream = ollama.chat(
    model="gemma3:4b",
    messages=[{"role": "system", "content": rules}, {"role": "user", "content": message}],
    stream=True,
    options={"temperature": 0, "num_ctx": 8192},
)
for part in stream:
    print(part["message"]["content"], end="", flush=True)
print()