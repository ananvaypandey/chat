"""Live end-to-end integration tests for VOKA RAG system."""
import sys
import uuid
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path("D:/pythonpro/voka")))

from voka.database.postgres import PostgresDatabase
from voka.rag.embeddings import embed_query, get_embedding_dimension, get_model
from voka.rag.collections import init_collections, COLLECTION_MEMORIES, COLLECTION_KNOWLEDGE
from voka.rag.qdrant_client import qdrant_manager
from voka.rag.vector_store import (
    upsert_memory_vector, search_memories, delete_memory_vector,
    upsert_document_chunks, search_knowledge, delete_document_vectors,
)
from voka.rag.ingest import ingest_document, delete_document
from voka.rag.context import build_rag_context

PASS = 0
FAIL = 0

def check(name, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  [PASS] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")

def section(title):
    print(f"\n{'='*60}\n{title}\n{'='*60}")

# ---------------------------------------------------------------------------
section("1. Embedding Model")
# ---------------------------------------------------------------------------
try:
    dim = get_embedding_dimension()
    model_name = get_model().get_sentence_embedding_dimension()
    print(f"  Dimension: {dim}")
    print(f"  Model loaded successfully")
    check("Embedding dimension > 0", dim > 0)
    vec = embed_query("hello world")
    check("embed_query returns correct dimension", len(vec) == dim, f"got {len(vec)}")
    check("embed_query is normalized", abs(sum(v*v for v in vec) - 1.0) < 0.01)
except Exception as e:
    check("Embedding model loads", False, str(e))
    sys.exit(1)

# ---------------------------------------------------------------------------
section("2. Qdrant Collections")
# ---------------------------------------------------------------------------
try:
    init_collections()
    client = qdrant_manager.get_client()
    check("voka_memories collection exists", client.collection_exists(COLLECTION_MEMORIES))
    check("voka_knowledge collection exists", client.collection_exists(COLLECTION_KNOWLEDGE))
    info = client.get_collection(COLLECTION_MEMORIES)
    check("voka_memories dimension matches", info.config.params.vectors.size == dim,
          f"collection={info.config.params.vectors.size}, model={dim}")
    print(f"  voka_memories points: {client.count(COLLECTION_MEMORIES).count}")
    print(f"  voka_knowledge points: {client.count(COLLECTION_KNOWLEDGE).count}")
except Exception as e:
    check("Collections initialize", False, str(e))

# ---------------------------------------------------------------------------
section("3. Memory RAG - Upsert & Semantic Search")
# ---------------------------------------------------------------------------
user_a = uuid.uuid4()
user_b = uuid.uuid4()
char_a = uuid.uuid4()
mem_id_1 = uuid.uuid4()
mem_id_2 = uuid.uuid4()

try:
    ok = upsert_memory_vector(mem_id_1, user_a, char_a, "preference",
                              "The user loves drinking warm masala chai in the rainy season", 1.0)
    check("Memory upsert succeeds", ok)

    ok2 = upsert_memory_vector(mem_id_2, user_b, char_a, "fact",
                               "The user's favorite color is deep ocean blue", 1.0)
    check("Second memory upsert succeeds", ok2)
except Exception as e:
    check("Memory upsert", False, str(e))

# Semantic search - paraphrased query (not exact match)
results = search_memories("What kind of tea does the user enjoy?", user_a, char_a,
                          limit=5, score_threshold=0.3)
check("Semantic memory search finds paraphrased memory", len(results) >= 1,
      f"results={len(results)}")
if results:
    print(f"  Top result score: {results[0]['score']:.3f}")
    print(f"  Top result content: {results[0]['content'][:80]}")

# Isolation: user_b searching for chai should NOT find user_a's memory
results_b = search_memories("warm masala chai rainy season", user_b, char_a,
                            limit=5, score_threshold=0.3)
found_leak = any("chai" in r.get("content", "").lower() for r in results_b)
check("User isolation - no cross-user memory leak", not found_leak,
      f"leaked results: {[r.get('content','')[:40] for r in results_b]}")

# Clean up test vectors
delete_memory_vector(mem_id_1)
delete_memory_vector(mem_id_2)

# ---------------------------------------------------------------------------
section("4. Document RAG - Ingest & Query")
# ---------------------------------------------------------------------------
try:
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create a sample text document
        doc_path = Path(tmpdir) / "test_knowledge.txt"
        doc_path.write_text(
            "Mental Health First Aid\n"
            "======================\n\n"
            "If someone is experiencing a panic attack, encourage them to breathe slowly "
            "and deeply. Help them find a calm, quiet space. Speak in a gentle, reassuring "
            "voice. Do not overwhelm them with questions.\n\n"
            "For someone feeling hopeless, listen without judgment. Acknowledge their pain. "
            "Encourage professional help. crisis helplines are available 24/7.\n\n"
            "Self-care strategies include regular exercise, adequate sleep, mindfulness "
            "meditation, and maintaining social connections.\n",
            encoding="utf-8",
        )

        result = ingest_document(doc_path, category="mental_health", language="english")
        check("Document ingestion succeeds", result.success,
              f"error={result.error}")
        check("Document produces chunks", result.chunks_ingested > 0,
              f"chunks={result.chunks_ingested}")
        print(f"  Document ID: {result.document_id}")
        print(f"  Chunks: {result.chunks_ingested}")

        # Query the knowledge base
        kresults = search_knowledge("How to help someone having a panic attack?",
                                    limit=5, score_threshold=0.3)
        check("Knowledge search finds relevant chunk", len(kresults) >= 1,
              f"results={len(kresults)}")
        if kresults:
            print(f"  Top score: {kresults[0]['score']:.3f}")
            print(f"  Top content: {kresults[0]['content'][:100]}")

        # Query with category filter
        kfiltered = search_knowledge("panic attack breathing", category="mental_health",
                                     limit=5, score_threshold=0.2)
        check("Knowledge category filter works", len(kfiltered) >= 1,
              f"results={len(kfiltered)}")

        # Verify PostgreSQL tracking
        db = PostgresDatabase()
        db.connect()
        with db._require_connection().cursor() as cur:
            cur.execute("SELECT filename, chunk_count FROM documents WHERE id = %s",
                        (result.document_id,))
            row = cur.fetchone()
        db.close()
        check("Document tracked in PostgreSQL", row is not None, f"row={row}")
        if row:
            check("Document chunk count matches", row["chunk_count"] == result.chunks_ingested,
                  f"pg={row['chunk_count']}, result={result.chunks_ingested}")

        # Clean up
        delete_document(result.document_id)
        print("  Document cleaned up")

except Exception as e:
    check("Document RAG pipeline", False, str(e))
    import traceback
    traceback.print_exc()

# ---------------------------------------------------------------------------
section("5. Context Builder (combined memory + knowledge)")
# ---------------------------------------------------------------------------
try:
    ctx = build_rag_context(
        "What should I do if I feel anxious?",
        user_id=uuid.uuid4(),
        character_id=uuid.uuid4(),
    )
    check("build_rag_context returns dict", isinstance(ctx, dict))
    check("Context has expected keys", all(k in ctx for k in [
        "memories_raw", "knowledge_raw", "memories_formatted",
        "knowledge_formatted", "has_context"]))
    check("No-context formatted strings present",
          ctx["memories_formatted"] == "No relevant memories found."
          or ctx["memories_formatted"] != "")
    print(f"  has_context: {ctx['has_context']}")
except Exception as e:
    check("Context builder", False, str(e))
    import traceback
    traceback.print_exc()

# ---------------------------------------------------------------------------
section("6. PostgreSQL - Real Memory Persistence Service")
# ---------------------------------------------------------------------------
try:
    from voka.database.repositories import PersistenceService
    db = PostgresDatabase()
    db.connect()
    with db._require_connection().cursor() as cur:
        cur.execute("SELECT id FROM users LIMIT 1")
        real_user = cur.fetchone()["id"]
        cur.execute("SELECT id FROM characters WHERE name='Manya'")
        real_char = cur.fetchone()["id"]
    db.close()

    service = PersistenceService(require_postgres=True)
    service.current_user_id = real_user
    service.current_character_id = real_char

    mem_content = f"Integration test preference: I enjoy {uuid.uuid4().hex[:6]} flavored tea"
    mem_id = service.save_memory("preference", mem_content, importance=1.0)
    check("PersistenceService.save_memory returns ID", mem_id is not None, f"id={mem_id}")

    if mem_id:
        # Check it's in Qdrant
        results = search_memories(mem_content, real_user, real_char,
                                  limit=5, score_threshold=0.3)
        found = any(mem_content[:30] in r.get("content", "") for r in results)
        check("Saved memory is indexed in Qdrant", found,
              f"results={[r.get('content','')[:40] for r in results]}")

        # Clean up
        service.delete_memory(mem_id)
        print("  Test memory cleaned up")

except Exception as e:
    check("PostgreSQL persistence", False, str(e))
    import traceback
    traceback.print_exc()

# ---------------------------------------------------------------------------
section("7. Full App.respond() with real RAG (mocked LLM)")
# ---------------------------------------------------------------------------
try:
    import voka.app as app
    from unittest.mock import MagicMock

    mock_db = MagicMock()
    mock_db.get_recent_messages.return_value = []
    mock_db.get_memories.return_value = []
    mock_db.save_message.return_value = "msg-id"
    mock_db.save_memory.return_value = "mem-id"

    svc = PersistenceService(database=mock_db, require_postgres=False)
    svc.using_postgres = True
    svc.database = mock_db
    svc.start_session("Manya")

    with patch.object(app, "predict_emotion", return_value="happy"), \
         patch.object(app, "generate_response", return_value="I'm doing well, thank you!") as gen, \
         patch("voka.app.get_persistence", return_value=svc):

        reply = app.respond("Manya", "Hello, how are you today?")
        check("app.respond returns a response", reply == "I'm doing well, thank you!")
        check("LLM was called", gen.called)
        prompt = gen.call_args[0][0] if gen.call_args else ""
        check("Prompt contains emotion", "happy" in prompt.lower() or "CURRENT USER EMOTION" in prompt)

    # Crisis interception
    with patch.object(app, "generate_response") as gen2, \
         patch("voka.app.get_persistence", return_value=svc):
        reply2 = app.respond("Manya", "I want to kill myself")
        check("Crisis response returned", "help" in reply2.lower() or "support" in reply2.lower())
        check("Crisis skips LLM", not gen2.called)

except Exception as e:
    check("App.respond integration", False, str(e))
    import traceback
    traceback.print_exc()

# ---------------------------------------------------------------------------
section("8. Bilingual/Hinglish Retrieval")
# ---------------------------------------------------------------------------
try:
    hid = uuid.uuid4()
    upsert_memory_vector(hid, user_a, char_a, "preference",
                         "mujhe garam masala chai bahut pasand hai", 1.0)
    r = search_memories("mujhe chai kya pasand hai?", user_a, char_a,
                        limit=3, score_threshold=0.2)
    check("Hinglish memory search works", len(r) >= 1, f"results={len(r)}")
    if r:
        print(f"  Top score: {r[0]['score']:.3f}")
    delete_memory_vector(hid)
except Exception as e:
    check("Hinglish retrieval", False, str(e))

# ---------------------------------------------------------------------------
section("SUMMARY")
# ---------------------------------------------------------------------------
print(f"\n  PASSED: {PASS}")
print(f"  FAILED: {FAIL}")
print(f"  TOTAL:  {PASS + FAIL}")
sys.exit(0 if FAIL == 0 else 1)
