"""
Local RAG Chatbot — Flask backend
Talks to a local Ollama server for both embeddings and chat completion.
No cloud calls, no external DB — everything runs on your machine.

Requires Ollama running locally (https://ollama.com) with two models pulled:
    ollama pull nomic-embed-text
    ollama pull llama3.2
"""

import os
import json
import uuid
import numpy as np
import requests
from flask import Flask, request, jsonify, render_template

# ---------------------------------------------------------------------------
# Config — change these to tune behavior
# ---------------------------------------------------------------------------
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.environ.get("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "llama3.2")
CHUNK_SIZE = 800          # characters per chunk
CHUNK_OVERLAP = 150       # overlap between chunks
TOP_K = 4                 # chunks retrieved per query
STORE_PATH = os.path.join(os.path.dirname(__file__), "data", "store.json")

app = Flask(__name__)

# ---------------------------------------------------------------------------
# In-memory vector store, persisted to disk as JSON so it survives restarts
# ---------------------------------------------------------------------------
class VectorStore:
    def __init__(self, path):
        self.path = path
        self.chunks = []  # list of {id, text, source, embedding}
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            with open(self.path, "r", encoding="utf-8") as f:
                self.chunks = json.load(f)

    def _save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.chunks, f)

    def add(self, text, source, embedding):
        self.chunks.append({
            "id": str(uuid.uuid4()),
            "text": text,
            "source": source,
            "embedding": embedding,
        })
        self._save()

    def clear(self):
        self.chunks = []
        self._save()

    def sources(self):
        seen = []
        for c in self.chunks:
            if c["source"] not in seen:
                seen.append(c["source"])
        return seen

    def search(self, query_embedding, top_k=TOP_K):
        if not self.chunks:
            return []
        vecs = np.array([c["embedding"] for c in self.chunks])
        q = np.array(query_embedding)
        # cosine similarity
        sims = vecs @ q / (np.linalg.norm(vecs, axis=1) * np.linalg.norm(q) + 1e-8)
        top_idx = np.argsort(sims)[::-1][:top_k]
        return [(self.chunks[i], float(sims[i])) for i in top_idx]


store = VectorStore(STORE_PATH)


# ---------------------------------------------------------------------------
# Ollama helpers
# ---------------------------------------------------------------------------
def embed(text):
    r = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json={"model": EMBED_MODEL, "prompt": text},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()["embedding"]


def chat(question, context_chunks):
    context = "\n\n---\n\n".join(
        f"[Source: {c['source']}]\n{c['text']}" for c in context_chunks
    )
    system_prompt = (
        "You are a helpful assistant that answers questions using ONLY the "
        "provided context. If the answer isn't in the context, say you don't "
        "know rather than guessing. Be concise and cite which source you used."
    )
    prompt = f"Context:\n{context}\n\nQuestion: {question}"

    r = requests.post(
        f"{OLLAMA_URL}/api/chat",
        json={
            "model": CHAT_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
        },
        timeout=120,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


# ---------------------------------------------------------------------------
# Text extraction + chunking
# ---------------------------------------------------------------------------
def extract_text(filename, raw_bytes):
    ext = filename.lower().rsplit(".", 1)[-1]
    if ext in ("txt", "md", "csv"):
        return raw_bytes.decode("utf-8", errors="ignore")
    if ext == "pdf":
        from PyPDF2 import PdfReader
        import io
        reader = PdfReader(io.BytesIO(raw_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if ext == "docx":
        import docx
        import io
        doc = docx.Document(io.BytesIO(raw_bytes))
        return "\n".join(p.text for p in doc.paragraphs)
    raise ValueError(f"Unsupported file type: .{ext}")


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    text = " ".join(text.split())  # normalize whitespace
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start += size - overlap
    return [c for c in chunks if c.strip()]


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html", sources=store.sources())


@app.route("/api/upload", methods=["POST"])
def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "Empty filename"}), 400

    try:
        text = extract_text(f.filename, f.read())
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    if not text.strip():
        return jsonify({"error": "No extractable text found in file"}), 400

    chunks = chunk_text(text)
    for c in chunks:
        try:
            vec = embed(c)
        except requests.exceptions.ConnectionError:
            return jsonify({"error": "Cannot reach Ollama. Is it running on localhost:11434?"}), 502
        store.add(c, f.filename, vec)

    return jsonify({"message": f"Indexed {len(chunks)} chunks from {f.filename}", "sources": store.sources()})


@app.route("/api/query", methods=["POST"])
def query():
    data = request.get_json(force=True)
    question = (data or {}).get("question", "").strip()
    if not question:
        return jsonify({"error": "No question provided"}), 400
    if not store.chunks:
        return jsonify({"error": "No documents indexed yet. Upload a file first."}), 400

    try:
        q_vec = embed(question)
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "Cannot reach Ollama. Is it running on localhost:11434?"}), 502

    results = store.search(q_vec, TOP_K)
    top_chunks = [c for c, _ in results]

    try:
        answer = chat(question, top_chunks)
    except requests.exceptions.ConnectionError:
        return jsonify({"error": "Cannot reach Ollama. Is it running on localhost:11434?"}), 502

    return jsonify({
        "answer": answer,
        "sources": [{"source": c["source"], "score": round(s, 3), "excerpt": c["text"][:180]} for c, s in results],
    })


@app.route("/api/clear", methods=["POST"])
def clear():
    store.clear()
    return jsonify({"message": "Store cleared", "sources": []})


@app.route("/api/status")
def status():
    return jsonify({"sources": store.sources(), "chunks": len(store.chunks)})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
