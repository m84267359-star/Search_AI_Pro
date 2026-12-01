from getpass import getpass
from contextlib import contextmanager
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from services import rag_postgres as rag
password = getpass("Enter test database password: ")

engine = create_engine(
    URL.create(
        "postgresql+psycopg",
        username="search_ai_test_user",
        password=password,
        host="localhost",
        port=5432,
        database="search_ai_pro_test"
    ),
    hide_parameters=True
)

users = []


@contextmanager
def test_session(read_only=False, write_lock=False):

    with engine.begin() as conn:

        if read_only:
            conn.execute(text("SET TRANSACTION READ ONLY"))

        if write_lock:
            conn.execute(text(
                "SELECT pg_advisory_xact_lock(240727)"
            ))

        yield conn


def check(condition, label):

    assert condition, label
    print("PASS:", label)


try:

    with engine.begin() as conn:

        target = tuple(conn.execute(text(
            "SELECT current_database(), current_user"
        )).one())

        if target != (
            "search_ai_pro_test",
            "search_ai_test_user"
        ):
            raise RuntimeError("Incorrect database target")

        documents = []

        samples = [
            "Python is a programming language used for artificial intelligence and software development.",
            "Cricket is a sport played with a bat and ball between two teams."
        ]

        for sample in samples:

            uid = conn.execute(text("""
                INSERT INTO public.users
                    (email, password_hash, created_at, is_admin)
                VALUES (:email, 'test-only', '2026-12-01', 0)
                RETURNING id
            """), {
                "email": uuid4().hex + "@example.invalid"
            }).scalar_one()

            users.append(uid)

            did = conn.execute(text("""
                INSERT INTO public.documents
                    (user_id, name, stored_name,
                     extracted_text, created_at)
                VALUES
                    (:uid, :name, :stored,
                     :content, '2026-12-01')
                RETURNING id
            """), {
                "uid": uid,
                "name": "test-document.txt",
                "stored": uuid4().hex + ".txt",
                "content": sample
            }).scalar_one()

            documents.append(did)

    a, b = users
    doc_a, doc_b = documents

    with patch.object(rag, "database_session", test_session):

        count_a = rag.index_document(
            a, doc_a, "test-document.txt", samples[0]
        )

        check(count_a > 0, "User A document indexed")

        count_b = rag.index_document(
            b, doc_b, "test-document.txt", samples[1]
        )

        check(count_b > 0, "User B document indexed")

        status = rag.document_status(a, doc_a, samples[0])

        check(status["indexed"], "Index status working")

        hits = rag.search_documents(a, "Python programming")

        check(bool(hits), "Semantic search working")

        check(
            all(h["metadata"]["document_id"] == doc_a
                for h in hits),
            "User A receives only own documents"
        )

        print("Search result:", hits[0]["text"])
        print("Similarity score:", hits[0]["score"])

        check(
            rag.search_documents(a, "Cricket", doc_b) == [],
            "Cross-account document search blocked"
        )

        check(
            not rag.document_status(
                a, doc_b, samples[1]
            )["indexed"],
            "Cross-account index status blocked"
        )

        try:
            rag.index_document(
                a, doc_b, "test-document.txt", samples[1]
            )
        except ValueError:
            print("PASS: Cross-account indexing blocked")
        else:
            raise AssertionError("Unauthorized indexing allowed")

        rag.index_document(
            a, doc_a, "test-document.txt", samples[0]
        )

        check(
            rag.document_status(
                a, doc_a, samples[0]
            )["chunks"] == count_a,
            "Reindexing without duplicates"
        )

        check(
            bool(rag.search_all_documents(a, "Python")),
            "Knowledge base search working"
        )

        rag.delete_document(a, doc_b)

        check(
            rag.document_status(
                b, doc_b, samples[1]
            )["indexed"],
            "Cross-account deletion blocked"
        )

        rag.delete_document(a, doc_a)

        check(
            not rag.document_status(
                a, doc_a, samples[0]
            )["indexed"],
            "Own embeddings deleted successfully"
        )

        check(
            rag.search_documents(a, "Python") == [],
            "Deleted embeddings excluded from search"
        )

    print("SUCCESS: All PostgreSQL RAG tests passed.")

finally:

    if users:

        with engine.begin() as conn:

            for uid in users:

                conn.execute(text("""
                    DELETE FROM public.users
                    WHERE id = :uid
                """), {"uid": uid})

        print("Temporary test records removed.")

    engine.dispose()

