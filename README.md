# Local RAG Chat

A fully local RAG (Retrieval-Augmented Generation) chatbot. Upload documents,
ask questions, get answers grounded in your files — no data leaves your machine.

- **Backend:** Python / Flask (`app.py`)
- **Frontend:** plain HTML/CSS/JS (`templates/`, `static/`)
- **AI:** [Ollama](https://ollama.com) running locally (embeddings + chat)

## 1. Install Ollama and pull models

```bash
# install Ollama from https://ollama.com, then:
ollama pull nomic-embed-text
ollama pull llama3.2
```

Keep Ollama running in the background (it starts a server on `localhost:11434`).

## 2. Install Python dependencies

```bash
cd ragbot
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## 3. Run it

```bash
python app.py
```

Open **http://localhost:5000** in your browser.

## 4. Use it

1. Drag a `.txt`, `.md`, `.pdf`, or `.docx` file onto the sidebar (or click to browse).
2. Wait for the "Indexed N chunks" confirmation.
3. Ask questions in the chat box — answers are grounded in your uploaded content,
   with source chunks + similarity scores shown under each reply.
4. Click "Clear all documents" to wipe the index and start over.

## How it works (short version)

1. Uploaded files are split into ~800-character overlapping chunks.
2. Each chunk is embedded via Ollama's `nomic-embed-text` model and stored
   (with the raw vector) in `data/store.json`.
3. On a question, the question itself is embedded, compared against stored
   chunks with cosine similarity, and the top 4 matches are pulled.
4. Those chunks + the question are sent to `llama3.2` via Ollama's chat API,
   with a system prompt instructing it to answer only from the given context.

## Customizing

Everything is in a handful of small, readable files — no hidden magic:

| Want to change...         | Edit...                          |
|----------------------------|-----------------------------------|
| Chat/embedding model       | `CHAT_MODEL` / `EMBED_MODEL` in `app.py` |
| Chunk size / overlap       | `CHUNK_SIZE` / `CHUNK_OVERLAP` in `app.py` |
| Number of retrieved chunks | `TOP_K` in `app.py`              |
| Look and feel              | `static/style.css`               |
| Frontend behavior          | `static/script.js`               |
| Supported file types       | `extract_text()` in `app.py`     |

Swap `OLLAMA_URL`/model names via environment variables if you're running
Ollama elsewhere:

```bash
OLLAMA_URL=http://localhost:11434 CHAT_MODEL=llama3.2 python app.py
```

## Notes

- The vector store is a simple JSON file (`data/store.json`) — fine for a few
  hundred to a few thousand chunks. For heavier use, swap `VectorStore` for
  a real vector DB (Chroma, Qdrant, etc.) without touching the frontend.
- No auth, no multi-user support — this is a single-user local tool by design.
