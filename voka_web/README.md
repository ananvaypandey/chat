# Voka Studio (local web interface)

A dark, local-only UI for the existing Voka modular pipeline. Select one of five
companions, create multiple persistent chats, view stored memories as a graph,
and watch the six backend stages run as you send a message. The crisis redirect
skips the model, emotion classifier, memory extraction and retrieval.

From the repository root:

1. Install the existing app dependencies (`pip install -r requirements.txt`) and
   the small web dependencies (`pip install -r requirements-web.txt`).
2. Configure `.env` and start PostgreSQL and Ollama (`ollama pull gemma3`).
   The optional Qdrant service improves retrieval; see `AGENTS.md` for setup.
   A trained `emotion_model/` is optional: unavailable classification yields
   "unknown".
3. Run `python -m uvicorn voka_web.server:app --host 127.0.0.1 --port 8000`
   and open `http://127.0.0.1:8000/`.

This interface uses the existing database and local user ID. Chat transcripts
remain available across server restarts. Memories are taken from the database,
not generated as a visual fiction. The trace displays real backend stages,
streamed as server-sent events. It does not stream Ollama's response tokens.
The web interface currently supports typed messages only; the CLI handles voice.

**Privacy:** This is a single-user local interface with no login. Keep it bound
to `127.0.0.1`; do not expose it to the internet or a shared network.
