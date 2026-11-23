# =============================================================================
# DépannIA · ingest.py (run once / à lancer une fois)
# EN: Reads the 13 manuals page by page, cuts each page into chunks, labels every chunk,
#     turns each chunk into a vector with bge-m3, and stores everything in Qdrant.
# FR: Lit les 13 notices page par page, découpe chaque page en chunks, étiquette chaque chunk,
#     transforme chaque chunk en vecteur avec bge-m3, et stocke le tout dans Qdrant.
# Run / Lancer : python scripts/ingest.py   ->   832 points stored
# =============================================================================

# ── 0 · Tools / Outils ──────────────────────────────────────────────────────
# EN: pypdf reads the PDFs, transformers gives bge-m3's tokenizer, LangChain cuts the text,
#     qdrant_client talks to Qdrant, ollama runs bge-m3.
# FR: pypdf lit les PDF, transformers fournit le tokenizer de bge-m3, LangChain découpe le texte,
#     qdrant_client dialogue avec Qdrant, ollama fait tourner bge-m3.
from pypdf import PdfReader
from transformers import AutoTokenizer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient, models
import ollama

# ── 1 · Catalogue / Catalogue ───────────────────────────────────────────────
# EN: Written by hand: for each PDF, its brand, model and category.
#     These labels are copied onto every chunk: "model" is the search filter,
#     file + page are the citations shown to the user.
# FR: Écrit à la main : pour chaque PDF, sa marque, son modèle et sa catégorie.
#     Ces étiquettes sont copiées sur chaque chunk : « model » sert de filtre de recherche,
#     fichier + page servent de citations affichées à l'utilisateur.
CATALOGUE = {
    "0e01573b-b9e3-4b3a-ac46-96a50ea24dce.pdf": ("Electrolux", "EH7L2CN", "oven"),
    "867371738_UserManual_e92c25aa-481d-40c3-9be5-24e0081a0793.pdf": ("Electrolux", "EB3GL3CN", "oven"),
    "8801643144104-341e34cd-e16c-4dcb-9195-28eec07f219f.pdf": ("Samsung", "RS50", "fridge"),
    "9000746159_A.pdf": ("Bosch", "WAY32590FF", "washing machine"),
    "9001431271_B.pdf": ("Bosch", "WAX32KH0FF", "washing machine"),
    "9001920655_D.pdf": ("Bosch", "WAN2829SFG", "washing machine"),
    "N10018831.pdf": ("LG", "F964R3WR", "washing machine"),
    "Notice_BDIS16030.pdf": ("Beko", "BDIS16030", "dishwasher"),
    "Notice_CRCSA295K31DSN.pdf": ("Beko", "CRCSA295K31DSN", "fridge"),
    "Notice_DFS26020W.pdf": ("Beko", "DFS26020W", "dishwasher"),
    "Notice_LLF08W5.pdf": ("Beko", "LLF08W5", "washing machine"),
    "Notice_LVV4729S.pdf": ("Beko", "LVV4729S", "dishwasher"),
    "Notice_WTV7744XWDOS.pdf": ("Beko", "WTV7744XWDOS", "washing machine"),
}

# ── 2 · Splitter: 512 tokens, 64 overlap / Découpeur : 512 tokens, 64 de chevauchement ──
# EN: Cuts text into chunks of at most 512 tokens; neighbours share up to 64 tokens,
#     so a sentence cut at the border is not lost. "Recursive" = it cuts at paragraphs first,
#     then lines, then words, only going smaller when a piece is still too big.
#     Tokens are counted with bge-m3's own tokenizer: the same units the model reads.
# FR: Découpe le texte en chunks de 512 tokens maximum ; deux voisins partagent jusqu'à 64 tokens,
#     pour ne pas perdre une phrase coupée à la frontière. « Récursif » = il coupe d'abord aux paragraphes,
#     puis aux lignes, puis aux mots, seulement si le morceau est encore trop grand.
#     Les tokens sont comptés avec le tokenizer de bge-m3 : les mêmes unités que lit le modèle.
tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-m3")
splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
    tokenizer, chunk_size=512, chunk_overlap=64
)

# ── 3 · Read, cut, label, embed / Lire, découper, étiqueter, vectoriser ─────
# EN: For each manual: read it page by page (numbered from 1, like the PDF viewer),
#     cut each page on its own (a chunk never mixes two pages, so it has one exact page),
#     give every chunk its labels, then bge-m3 turns all its chunks into vectors of 1,024 numbers.
#     Empty pages (scanned images, no text) are counted and printed to spot problems.
# FR: Pour chaque notice : la lire page par page (numérotées à partir de 1, comme la visionneuse PDF),
#     découper chaque page séparément (un chunk ne mélange jamais deux pages : il a une page exacte),
#     donner à chaque chunk ses étiquettes, puis bge-m3 transforme ses chunks en vecteurs de 1 024 nombres.
#     Les pages vides (images scannées, sans texte) sont comptées et affichées pour repérer les problèmes.
chunks, vectors = [], []
for source, (brand, model, category) in CATALOGUE.items():
    reader = PdfReader(f"data/raw/{source}")
    doc_chunks, empty = [], 0
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if not text.strip():
            empty += 1
        for piece in splitter.split_text(text):
            doc_chunks.append({
                "doc_id": source.removesuffix(".pdf"), "source": source,
                "page": page_number, "category": category,
                "brand": brand, "model": model, "content": piece,
            })
    if doc_chunks:
        vectors += ollama.embed(model="bge-m3", input=[c["content"] for c in doc_chunks])["embeddings"]
        chunks += doc_chunks
    print(f"{source}: {len(reader.pages)} pages, {empty} empty, {len(doc_chunks)} chunks")

# ── 4 · Create the collection / Créer la collection ─────────────────────────
# EN: Start clean: delete the old collection, so a re-run never duplicates points.
#     Then create it: 1,024 numbers per vector, cosine distance, HNSW graph
#     (m = 16 links per point, ef_construct = 100 candidates while building),
#     and a keyword index on "model" so the filter stays fast.
# FR: Repartir de zéro : supprimer l'ancienne collection, pour qu'une relance ne crée jamais de doublons.
#     Puis la créer : 1 024 nombres par vecteur, distance cosinus, graphe HNSW
#     (m = 16 liens par point, ef_construct = 100 candidats pendant la construction),
#     et un index « keyword » sur « model » pour que le filtre reste rapide.
client = QdrantClient(url="http://localhost:6333")
name = "depannia"
if client.collection_exists(name):
    client.delete_collection(name)
client.create_collection(name,
    vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
    hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100))
client.create_payload_index(name, "model", field_schema="keyword")

# ── 5 · Store and check / Stocker et vérifier ───────────────────────────────
# EN: One point per chunk: id = its position, vector = its 1,024 numbers,
#     payload = its text + labels. wait=True waits until Qdrant has saved them all.
#     The final count must match the Qdrant dashboard: 832.
# FR: Un point par chunk : id = sa position, vector = ses 1 024 nombres,
#     payload = son texte + ses étiquettes. wait=True attend que Qdrant les ait tous enregistrés.
#     Le total final doit correspondre au tableau de bord Qdrant : 832.
client.upload_points(name, [
    models.PointStruct(id=i, vector=vectors[i], payload=chunks[i])
    for i in range(len(chunks))
], wait=True)
print(client.count(name).count, "points stored")