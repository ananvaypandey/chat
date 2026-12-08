# Local Voka web + Qdrant setup (for a coding agent)

Run commands in **PowerShell**, from the repository root (`D:\pythonpro\voka` on
this machine). This is a single-user local app. Keep the web server and Qdrant
bound to `127.0.0.1`; do not publish them on a public interface.

## 1. Prepare Python and configuration

```powershell
cd D:\pythonpro\voka
if (!(Test-Path .venv\Scripts\python.exe)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-web.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Check `.env` for the **local** PostgreSQL connection and `QDRANT_URL`. Never
overwrite an existing `.env`, print its secrets, or commit it. PostgreSQL needs
to be running with the configured database. Ollama must be running locally with
`gemma3` installed (`ollama list`; if missing, `ollama pull gemma3`). Chat
requires PostgreSQL and Ollama; Qdrant provides semantic retrieval.

**Embedding dimensions matter:** Set `EMBEDDING_MODEL` in `.env` *before*
initializing Qdrant collections. The configured model may fall back to another
model with a different vector size. Existing collections must match the model
actually loaded. Do not delete or recreate collections to fix a mismatch
without the user's approval: that would discard indexed memories and documents.

## 2. Start Qdrant with Docker Desktop

Ensure Docker Desktop is started and `docker info` succeeds. Then run:

```powershell
docker compose -f docker-compose.qdrant.yml up -d
docker compose -f docker-compose.qdrant.yml ps
Invoke-RestMethod http://127.0.0.1:6333/healthz
```

The compose file uses Qdrant v1.20.3 (compatible with the installed client) and
keeps its data in named Docker volumes. `up -d` reuses those volumes; **do not**
run `down -v` or `delete_collections()` as part of normal setup. If port 6333
is already in use, inspect the listener/container rather than replacing it
blindly.

Create or validate the two collections (`voka_memories` and `voka_knowledge`):

```powershell
.\.venv\Scripts\python.exe -c "from voka.rag.collections import init_collections; init_collections(); print('Qdrant collections ready')"
```

This may load/download an embedding model on the first run. If it raises a
dimension error, investigate `.env`, the loaded fallback model and the existing
collection dimensions. Do **not** drop data automatically. Both retrieval
thresholds currently default to 0.4; tune them in `.env` if needed.

## 3. Start the site

Check that port 8000 is not already occupied:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m uvicorn voka_web.server:app --host 127.0.0.1 --port 8000
```

Leave the PowerShell window running and open **http://127.0.0.1:8000/**.
Stop it with **Ctrl+C** in that window. For an agent-run background process,
use a long enough command timeout to keep the server alive; the harness's
default two-minute background timeout will stop it.

## 4. Verify

```powershell
(Invoke-WebRequest http://127.0.0.1:8000/).StatusCode
(Invoke-RestMethod http://127.0.0.1:8000/api/characters).Count
Invoke-RestMethod http://127.0.0.1:8000/api/chats
Invoke-RestMethod http://127.0.0.1:8000/api/memories
```

Expect HTTP 200 and **five** characters. Open a new chat and send a short
message to test the full pipeline; this creates persistent test data, so tell
the user if you do so. Ollama may take a minute or more to reply. If Qdrant
fails, chat can still work using PostgreSQL memories, but the semantic
retrieval stage will have no hits; check Docker and collection setup separately.

Do not change the older root `app.py`, existing user conversations, `.env`,
Docker volumes, or unrelated working-tree changes while following this guide.
