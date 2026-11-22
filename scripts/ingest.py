# --- Imports / Importations ---
# EN: pypdf reads the PDFs, transformers gives bge-m3's tokenizer, LangChain cuts the text,
#     qdrant_client talks to Qdrant, and ollama talks to the bge-m3 model.
# FR: pypdf lit les PDF, transformers fournit le tokenizer de bge-m3, LangChain découpe le texte,
#     qdrant_client dialogue avec Qdrant, et ollama dialogue avec le modèle bge-m3.
from pypdf import PdfReader
from transformers import AutoTokenizer
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient, models
import ollama

# --- Slide 1: the catalogue / Slide 1 : le catalogue ---
# EN: Written by hand: for each PDF file, its brand, model and category (type of appliance).
#     These labels become the filter (model) and the sources (brand, file, page). No model predicts them.
# FR: Écrit à la main : pour chaque fichier PDF, sa marque, son modèle et sa catégorie (type d'appareil).
#     Ces étiquettes servent de filtre (modèle) et de sources (marque, fichier, page). Aucun modèle ne les prédit.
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

# --- Slide 3: the splitter / Slide 3 : le découpeur ---
# EN: Cuts text into chunks of at most 512 tokens, with up to 64 tokens repeated between neighbours.
#     Sizes are measured with bge-m3's own tokenizer, so 512 means exactly 512 for bge-m3.
# FR: Découpe le texte en chunks de 512 tokens maximum, avec jusqu'à 64 tokens répétés entre voisins.
#     Les tailles sont mesurées avec le tokenizer de bge-m3 : 512 veut donc dire exactement 512 pour bge-m3.
tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-m3")
splitter = RecursiveCharacterTextSplitter.from_huggingface_tokenizer(
    tokenizer, chunk_size=512, chunk_overlap=64
)

# --- Slides 2 to 5, one PDF at a time / Slides 2 à 5, un PDF à la fois ---
# EN: chunks = the labeled pieces of text; vectors = their vectors, in the same order (vectors[i] belongs to chunks[i]).
# FR: chunks = les morceaux de texte étiquetés ; vectors = leurs vecteurs, dans le même ordre (vectors[i] va avec chunks[i]).
chunks, vectors = [], []
for source, (brand, model, category) in CATALOGUE.items():
    # EN: Slide 2: open the PDF and read it page by page (pages counted from 1, like the PDF viewer).
    # FR: Slide 2 : ouvrir le PDF et le lire page par page (pages comptées à partir de 1, comme la visionneuse PDF).
    reader = PdfReader(f"data/raw/{source}")
    doc_chunks, empty = [], 0
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        # EN: A page with no text is usually a scanned picture: we count it to spot problems.
        # FR: Une page sans texte est souvent une image scannée : on la compte pour repérer les problèmes.
        if not text.strip():
            empty += 1
        # EN: Slides 3 and 4: cut this page into chunks, and give each chunk its own copy of the labels.
        # FR: Slides 3 et 4 : découper cette page en chunks, et donner à chaque chunk sa propre copie des étiquettes.
        for piece in splitter.split_text(text):
            doc_chunks.append({
                "doc_id": source.removesuffix(".pdf"), "source": source,
                "page": page_number, "category": category,
                "brand": brand, "model": model, "content": piece,
            })
    # EN: Slide 5: bge-m3 (inside Ollama) turns each chunk's text into one vector of 1,024 numbers.
    # FR: Slide 5 : bge-m3 (dans Ollama) transforme le texte de chaque chunk en un vecteur de 1 024 nombres.
    if doc_chunks:
        vectors += ollama.embed(model="bge-m3", input=[c["content"] for c in doc_chunks])["embeddings"]
        chunks += doc_chunks
    # EN: Progress line for this PDF. These numbers are minute 1 of the demo.
    # FR: Ligne d'avancement pour ce PDF. Ces chiffres sont la minute 1 de la démo.
    print(f"{source}: {len(reader.pages)} pages, {empty} empty, {len(doc_chunks)} chunks")

# --- Slide 6: store in Qdrant / Slide 6 : stocker dans Qdrant ---
# EN: Connect to Qdrant, the database that Docker runs on port 6333.
# FR: Se connecter à Qdrant, la base que Docker fait tourner sur le port 6333.
client = QdrantClient(url="http://localhost:6333")
name = "depannia"
# EN: Delete the old collection first, so every run starts clean (no duplicates).
# FR: Supprimer d'abord l'ancienne collection, pour que chaque exécution reparte de zéro (pas de doublons).
if client.collection_exists(name):
    client.delete_collection(name)
# EN: Create the empty collection: 1,024 numbers per vector, cosine to measure closeness,
#     HNSW shortcuts (about 16 links per point, 100 candidates checked while building).
# FR: Créer la collection vide : 1 024 nombres par vecteur, le cosinus pour mesurer la proximité,
#     raccourcis HNSW (environ 16 liens par point, 100 candidats examinés pendant la construction).
client.create_collection(name,
    vectors_config=models.VectorParams(size=1024, distance=models.Distance.COSINE),
    hnsw_config=models.HnswConfigDiff(m=16, ef_construct=100))
# EN: Index on "model", so the filter "only this appliance" stays fast.
# FR: Index sur « model », pour que le filtre « seulement cet appareil » reste rapide.
client.create_payload_index(name, "model", field_schema="keyword")
# EN: One point per chunk: id = its position, vector = its 1,024 numbers, payload = its text and labels.
# FR: Un point par chunk : id = sa position, vector = ses 1 024 nombres, payload = son texte et ses étiquettes.
client.upload_points(name, [
    models.PointStruct(id=i, vector=vectors[i], payload=chunks[i])
    for i in range(len(chunks))
], wait=True)
# EN: Final check: this number must match the point count on the Qdrant dashboard.
# FR: Vérification finale : ce nombre doit correspondre au nombre de points sur le tableau de bord de Qdrant.
print(client.count(name).count, "points stored")