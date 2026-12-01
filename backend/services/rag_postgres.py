import os
import hashlib

import numpy as np

from pathlib import Path
from functools import lru_cache
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

from database.database_backend import (
    database_session,
    execute,
    fetch_all
)

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

MODEL_NAME = os.getenv(
    "RAG_EMBEDDING_MODEL", "all-MiniLM-L6-v2"
)

CHUNK_SIZE = int(os.getenv("RAG_CHUNK_SIZE", "200"))
OVERLAP = int(os.getenv("RAG_CHUNK_OVERLAP", "40"))
TOP_K = int(os.getenv("RAG_TOP_K", "5"))


@lru_cache(maxsize=1)
def get_model():
    return SentenceTransformer(MODEL_NAME)


def document_fingerprint(text):

    value = f"{MODEL_NAME}:{CHUNK_SIZE}:{OVERLAP}:{text}"

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def chunk_text(text):

    if not 0 <= OVERLAP < CHUNK_SIZE <= 254:
        raise ValueError("Invalid chunk configuration")

    tokenizer = get_model().tokenizer

    tokens = tokenizer.encode(
        text,
        add_special_tokens=False,
        truncation=False,
        verbose=False
    )

    chunks = []
    step = CHUNK_SIZE - OVERLAP

    for start in range(0, len(tokens), step):

        part = tokens[start:start + CHUNK_SIZE]

        chunk = tokenizer.decode(
            part, skip_special_tokens=True
        ).strip()

        if chunk:
            chunks.append(chunk)

        if start + CHUNK_SIZE >= len(tokens):
            break

    return chunks


def index_document(user_id, document_id, name, text):

    uid = int(user_id)
    did = int(document_id)

    chunks = chunk_text(text)

    if not chunks:
        raise ValueError("Document has no readable text")

    embeddings = np.asarray(
        get_model().encode(
            chunks,
            normalize_embeddings=True
        ),
        dtype=np.float64
    )

    if (
        embeddings.ndim != 2
        or len(embeddings) != len(chunks)
        or not np.isfinite(embeddings).all()
        or np.any(np.linalg.norm(embeddings, axis=1) == 0)
    ):
        raise ValueError("Invalid embeddings")

    fingerprint = document_fingerprint(text)

    with database_session(write_lock=True) as conn:

        owned = execute(conn, """
            SELECT extracted_text
            FROM public.documents
            WHERE id = :did AND user_id = :uid
            FOR UPDATE
        """, {"did": did, "uid": uid}).fetchone()

        if owned is None:
            raise ValueError("Document not found")

        if owned[0] != text:
            raise ValueError("Document content changed")

        execute(conn, """
            DELETE FROM public.document_embeddings
            WHERE document_id = :did
        """, {"did": did})

        for i, chunk in enumerate(chunks):

            vector = embeddings[i].tolist()

            execute(conn, """
                INSERT INTO public.document_embeddings (
                    document_id,
                    chunk_number,
                    chunk_text,
                    embedding,
                    embedding_dimension,
                    model_name,
                    fingerprint
                )
                VALUES (
                    :did,
                    :number,
                    :chunk,
                    CAST(:embedding AS DOUBLE PRECISION[]),
                    :dimension,
                    :model,
                    :fingerprint
                )
            """, {
                "did": did,
                "number": i + 1,
                "chunk": chunk,
                "embedding": vector,
                "dimension": len(vector),
                "model": MODEL_NAME,
                "fingerprint": fingerprint
            })

    return len(chunks)


def document_status(user_id, document_id, text):

    with database_session(read_only=True) as conn:

        rows = fetch_all(conn, """
            SELECT e.fingerprint, e.model_name
            FROM public.document_embeddings e
            JOIN public.documents d
                ON d.id = e.document_id
            WHERE d.user_id = :uid
            AND d.id = :did
        """, {
            "uid": int(user_id),
            "did": int(document_id)
        })

    fingerprint = document_fingerprint(text)

    ready = bool(rows) and all(
        row["fingerprint"] == fingerprint
        and row["model_name"] == MODEL_NAME
        for row in rows
    )

    return {
        "indexed": ready,
        "chunks": len(rows) if ready else 0
    }


def search_documents(user_id, query, document_id=None):

    params = {
        "uid": int(user_id),
        "model": MODEL_NAME
    }

    sql = """
        SELECT e.document_id,
               e.chunk_number,
               e.chunk_text,
               e.embedding,
               e.embedding_dimension,
               e.fingerprint,
               d.name,
               d.extracted_text
        FROM public.document_embeddings e
        JOIN public.documents d
            ON d.id = e.document_id
        WHERE d.user_id = :uid
        AND e.model_name = :model
    """

    if document_id is not None:

        sql += " AND d.id = :did"
        params["did"] = int(document_id)

    sql += " ORDER BY e.document_id, e.chunk_number"

    with database_session(read_only=True) as conn:
        rows = fetch_all(conn, sql, params)

    if not rows:
        return []

    query_vector = np.asarray(
        get_model().encode(
            query,
            normalize_embeddings=True
        ),
        dtype=np.float64
    )

    query_norm = np.linalg.norm(query_vector)

    if (
        query_vector.ndim != 1
        or not np.isfinite(query_vector).all()
        or query_norm == 0
    ):
        raise ValueError("Invalid query embedding")

    results = []

    for row in rows:

        if row["fingerprint"] != document_fingerprint(
            row["extracted_text"]
        ):
            continue

        vector = np.asarray(
            row["embedding"],
            dtype=np.float64
        )

        if vector.shape != query_vector.shape:
            continue

        norm = np.linalg.norm(vector)

        if norm == 0 or not np.isfinite(vector).all():
            continue

        score = float(
            np.dot(vector, query_vector)
            / (norm * query_norm)
        )

        score = max(-1.0, min(1.0, score))

        results.append({
            "text": row["chunk_text"],
            "metadata": {
                "document_id": row["document_id"],
                "name": row["name"],
                "chunk": row["chunk_number"]
            },
            "score": score,
            "distance": 1.0 - score
        })

    results.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return results[:max(1, TOP_K)]


def search_all_documents(user_id, query):

    return search_documents(user_id, query)


def delete_document(user_id, document_id):

    with database_session(write_lock=True) as conn:

        execute(conn, """
            DELETE FROM public.document_embeddings
            WHERE document_id IN (
                SELECT id
                FROM public.documents
                WHERE id = :did
                AND user_id = :uid
            )
        """, {
            "uid": int(user_id),
            "did": int(document_id)
        })

