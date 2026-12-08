# Voka repository guide

## What this project is

Voka is a Python command-line, text/voice companion for the Voikes initiative. Users choose one of five supportive characters (Manya, Umesh, Prabhat, Prakriti, Advit) and chat in English or Hindi/Hinglish. The application combines a rule-based crisis redirect, a locally saved emotion classifier, character prompts, conversation history, long-term memory, optional semantic retrieval, an Ollama-hosted `gemma3` response, and spoken output. It is not a web service.

## Which code to follow

- **Current modular entry point:** `python -m voka.app` (run from repository root). The main turn logic is `voka/app.py:respond`; the CLI and optional microphone/speaker loop are in `main`.
- **Older parallel entry point:** root `app.py` (`python app.py`) has its own character definitions, Ollama call, and prompt/persistence flow; it does **not** use the current safety/RAG pipeline. Root `characters.py`, `emotion_inference.py`, and `voice_preview.py` belong to this older/prototype layer. Check which entry point a change is intended for; do not assume these are interchangeable.
- `architecture.txt` is historical: its claim that there is no RAG/Qdrant implementation is out of date. `integration_test_temp.py` is an untracked, environment-specific live test script, not the canonical test suite; avoid editing/removing it as part of unrelated work.

## Current request flow (`voka/app.py`)

1. `main()` chooses a character, creates a PostgreSQL-backed session via `PersistenceService`, and gets typed text or Google speech-recognition STT (`voka/speech/stt.py`).
2. `respond(character, user_input)` detects language and checks `voka/safety/detector.py` against `voka/data/crisis_redirect.json`. A match produces a predefined English/Hindi response, records the crisis turn, and **skips emotion classification, memory extraction, retrieval, and Ollama**.
3. Otherwise the local Transformers classifier (`voka/emotion/classifier.py`, artifacts in `emotion_model/`) estimates emotion; `voka/emotion/mapper.py` normalizes labels. The user message is saved, then `voka/memory/extractor.py` looks for simple fact/preference/emotion patterns, excluding questions and crisis content.
4. `voka/rag/context.py` retrieves per-user/per-character memory vectors and shared document knowledge from Qdrant. Its prompt merge combines these with PostgreSQL memory text (fallback context), recent conversation, character persona, language/style rules, and emotion from `voka/llm/prompts.py`.
5. `voka/llm/client.py` sends that prompt to local Ollama (`gemma3` at `127.0.0.1:11434/api/generate`). The reply and any extracted memory are saved; new memories are also best-effort indexed into Qdrant.
6. The CLI prints the reply and attempts Edge TTS/pygame playback (`voka/speech/tts.py`), with an optional `pyttsx3` fallback. Speech failures do not prevent displaying the text reply.

## Where things live

- `voka/config/settings.py` loads root `.env`, paths, Ollama/PostgreSQL/Qdrant/embedding/retrieval settings. `voka/config/characters.py` builds personas using character-specific forbidden rules from `voka/data/character_rules.json`; `voices.py` maps character/language voice presets.
- `voka/data/` contains JSON rules and examples: crisis responses, character restrictions, memory patterns, and emotion/training/support material. Only specific files are loaded at runtime; the other JSON files are not automatically ingested into RAG.
- `voka/database/postgres.py` implements SQL operations; `repositories.py:PersistenceService` manages sessions and memory, using one deterministic local user ID. `schema.sql` creates users, characters, conversations, messages, memories, emotion events, and document metadata. `migrations.py` is invoked on connection. PostgreSQL is required by default; the `require_postgres=False` file/in-memory fallback is deprecated and mostly for tests.
- `voka/memory/manager.py` manages legacy text memory under root `memory/`; the primary path is PostgreSQL. `voka/rag/` handles PDF/DOCX/text extraction, overlapping chunks, sentence-transformer embeddings, Qdrant collections (`voka_memories`, `voka_knowledge`), vector search, and prompt context. `voka/rag/ingest.py:ingest_document` stores vectors in Qdrant and document metadata in PostgreSQL; ingestion is not done by the CLI automatically.
- Root `model.py` trains the DistilBERT emotion classifier from `voka/data/emotional_support.json` and writes `emotion_model/`. It runs training at import, so execute it deliberately, not as an import. `voka/training/prepare.py` is only a small dataset loader; there is no complete modular LLM training pipeline.
- `tests/test_voka_v2.py` covers chat/safety/language and mocked response behavior; `tests/test_rag.py` covers chunks, ingestion, and retrieval wiring; `tests/test_postgres.py` and `tests/test_database.py` cover SQL and live PostgreSQL behavior.

## Running and testing

1. Install dependencies from `requirements.txt` (and `requirements-dev.txt` for pytest). Some speech dependencies need a working microphone/audio device and platform packages.
2. Copy `.env.example` to `.env` and configure a running PostgreSQL instance. Do not commit `.env`, real user conversations, secrets, or model/checkpoint files. `PersistenceService` initializes schema and the five characters on connection.
3. Run Ollama locally with the `gemma3` model. For semantic retrieval, start Docker Desktop and run `docker compose -f docker-compose.qdrant.yml up -d`, then initialize collections via `voka.rag.collections.init_collections()` before indexing/searching; no startup path currently calls this automatically. The embedding model may download on first use, and fallback models have different vector dimensions. `init_collections()` fixes each collection's dimension at the active model's size and raises a `ValueError` on later mismatches, so pin `EMBEDDING_MODEL` before creating collections.
4. Start `python -m voka.app`. For tests use `python -m pytest tests/test_voka_v2.py tests/test_rag.py` for focused checks or `python -m pytest tests` for the broader suite. Several tests require a live PostgreSQL `voka_test` database; `tests/conftest.py` currently hardcodes local test connection details and its fixtures wipe rows from the test tables. Do not point those fixtures at production data. Mock external services for isolated tests.

## Important integration caveats

- Keep safety interception ahead of external calls, and avoid putting crisis content into long-term memory. Crisis *messages* are still persisted via `save_crisis_turn`; the test named `test_crisis_is_not_persisted` only checks that a **memory** was not saved.
- The modular CLI currently calls `speak(reply, character, language, None)` although `speak` expects `(text, language, character, emotion)`; check this ordering when changing voice behavior.
- Retrieval/vector operations generally catch failures and return empty results/`False`, so chat can continue with PostgreSQL memory if Qdrant is unavailable. Collection initialization and document ingestion still need deliberate setup.
- Qdrant search goes through `client.query_points` (`POST /collections/{name}/points/query`), which requires a server >= 1.10. Keep the `docker-compose.qdrant.yml` image tag in step with the installed `qdrant-client` (the compose file pins v1.20.3 to match client 1.20.x); the previous v1.8.0 image answered every search with HTTP 404 while writes still succeeded.
- Both retrieval score thresholds default to `0.4`, based on a small English smoke test with the 384-dim `all-MiniLM-L6-v2` fallback. Use `MEMORY_SCORE_THRESHOLD` and `KNOWLEDGE_SCORE_THRESHOLD` to tune them for the active model and corpus.
- `voka/app.py` saves the user message before calling Ollama and saves the assistant message/memory afterward; unlike the older root `app.py`, the normal turn is **not atomic**. The standalone `PersistenceService.save_turn()` is atomic in PostgreSQL but does not itself index its memory in Qdrant.
- `migrations.py` only applies `schema.sql` when it sees a fresh database; the SQL contains document-table version 3, but the Python migration runner only explicitly handles versions 1 and 2 on existing databases. Check existing schema/version before relying on document ingestion.
- `voice_preview.py` passes a `profile=` argument that the current `speak()` does not accept. Character age/details also differ between root `characters.py`, package `config/characters.py`, and JSON rules; use the package config for the modular app.
