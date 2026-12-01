from services import rag_postgres as rag
from database.postgres_connection import get_postgres_engine
from sqlalchemy import text

engine = get_postgres_engine()

with engine.connect() as conn:

    target = tuple(conn.execute(text(
        "SELECT current_database(), current_user"
    )).one())

    if target != ("search_ai_pro", "search_ai_user"):
        raise RuntimeError("Incorrect database target")

    rows = conn.execute(text("""
        SELECT id, user_id, name, extracted_text
        FROM public.documents
        ORDER BY id
    """)).mappings().all()

print("Total documents:", len(rows))

for row in rows:

    uid = row["user_id"]
    did = row["id"]
    content = row["extracted_text"]

    print("Processing:", row["name"])

    status = rag.document_status(uid, did, content)

    if status["indexed"]:
        print("Already indexed:", status["chunks"], "chunks")
        continue

    count = rag.index_document(
        uid, did, row["name"], content
    )

    status = rag.document_status(uid, did, content)

    assert status["indexed"]
    assert status["chunks"] == count

    print("Saved chunks:", count)

print("SUCCESS: Document embeddings migrated.")
print("Existing ChromaDB data unchanged.")
