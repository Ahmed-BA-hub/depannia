# --- Imports / Importations ---
# EN: sys reads what you type after the script name, ollama talks to bge-m3, qdrant_client talks to Qdrant.
# FR: sys lit ce que tu tapes après le nom du script, ollama dialogue avec bge-m3, qdrant_client dialogue avec Qdrant.
import sys
import ollama
from qdrant_client import QdrantClient, models

# EN: Read the question and the appliance model typed in the command. Example:
#     python scripts/search_test.py "Mon lave-vaisselle affiche E:02, que faire ?" DFS26020W
# FR: Lire la question et le modèle d'appareil tapés dans la commande. Exemple :
#     python scripts/search_test.py "Mon lave-vaisselle affiche E:02, que faire ?" DFS26020W
question, model = sys.argv[1], sys.argv[2]

# EN: Phase 2, step 2: turn the question into a vector with the SAME bge-m3 as the chunks,
#     so it lands on the same map of meanings. [0] = the vector of our single text.
# FR: Phase 2, étape 2 : transformer la question en vecteur avec le MÊME bge-m3 que les chunks,
#     pour qu'elle tombe sur la même carte des sens. [0] = le vecteur de notre unique texte.
vector = ollama.embed(model="bge-m3", input=question)["embeddings"][0]

# EN: Phase 2, step 3: ask Qdrant for the 5 points closest to the question (cosine),
#     but only among the points whose "model" label matches (the filter).
# FR: Phase 2, étape 3 : demander à Qdrant les 5 points les plus proches de la question (cosinus),
#     mais seulement parmi les points dont l'étiquette « model » correspond (le filtre).
client = QdrantClient(url="http://localhost:6333")
hits = client.query_points(
    "depannia",
    query=vector,
    query_filter=models.Filter(must=[
        models.FieldCondition(key="model", match=models.MatchValue(value=model))
    ]),
    limit=5,
).points

# EN: Print each result: cosine score (higher = closer in meaning), source, page, and the first 80 characters.
# FR: Afficher chaque résultat : score cosinus (plus haut = plus proche par le sens), source, page et les 80 premiers caractères.
if not hits:
    print("No results: check the model name / Aucun résultat : vérifie le nom du modèle")
for h in hits:
    p = h.payload
    start = p["content"][:80].replace("\n", " ")
    print(f"{h.score:.3f}  {p['source']}  page {p['page']}  {start}")