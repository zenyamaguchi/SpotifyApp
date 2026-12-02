"""Hand-written SQL for artist embeddings and nearest neighbors.

The discovery map calls this module. When DATABASE_URL is unset or Postgres
is unreachable, every function returns an empty result instead of raising,
so the in-memory map keeps working.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app import config

logger = logging.getLogger(__name__)

SCHEMA_PATH = config.BACKEND_DIR / "sql" / "001_artists.sql"
_FAILURE_COOLDOWN_SECONDS = 15.0
_CONNECT_TIMEOUT_SECONDS = 3

_lock = threading.Lock()
_ready = False
_last_failure = 0.0

FETCH_EMBEDDINGS_SQL = """
SELECT id, description, embedding_model, embedding::text AS embedding
FROM artists
WHERE id = ANY(%s)
"""

UPSERT_ARTIST_SQL = """
INSERT INTO artists (
    id,
    name,
    genres,
    description,
    embedding,
    image,
    popularity,
    spotify_url,
    embedding_model,
    updated_at
) VALUES (
    %s, %s, %s, %s, %s::vector, %s, %s, %s, %s, now()
)
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    genres = EXCLUDED.genres,
    description = EXCLUDED.description,
    embedding = EXCLUDED.embedding,
    image = EXCLUDED.image,
    popularity = EXCLUDED.popularity,
    spotify_url = EXCLUDED.spotify_url,
    embedding_model = EXCLUDED.embedding_model,
    updated_at = now()
"""

TARGET_EMBEDDING_SQL = """
SELECT embedding::text AS embedding
FROM artists
WHERE id = %s
  AND embedding IS NOT NULL
"""

# <=> is pgvector cosine distance: 0 means the same direction, 2 means opposite.
# Binding the vector (instead of joining to it) lets the HNSW index serve the ORDER BY.
SIMILAR_ARTISTS_SQL = """
SELECT
    id,
    name,
    genres,
    image,
    popularity,
    spotify_url,
    embedding <=> %s::vector AS distance
FROM artists
WHERE id <> %s
  AND embedding IS NOT NULL
ORDER BY embedding <=> %s::vector
LIMIT %s
"""


def reset_state() -> None:
    """Clear the schema-ready flag. Tests use this between cases."""
    global _ready, _last_failure
    with _lock:
        _ready = False
        _last_failure = 0.0


def database_url() -> str:
    return config.DATABASE_URL.strip()


def vector_literal(values: list[float]) -> str:
    parts: list[str] = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("embedding values must be finite")
        parts.append(format(number, ".17g"))
    return "[" + ",".join(parts) + "]"


def parse_vector(text: str | None) -> list[float]:
    if not isinstance(text, str):
        raise ValueError("embedding was empty")
    body = text.strip()
    if len(body) < 2 or not body.startswith("[") or not body.endswith("]"):
        raise ValueError("embedding was not a pgvector literal")
    if body == "[]":
        return []
    return [float(part) for part in body[1:-1].split(",")]


def init_schema() -> bool:
    """Create the extension, table, and indexes. Safe to call more than once."""
    global _ready, _last_failure
    if not database_url():
        return False
    with _lock:
        if _ready:
            return True
        now = time.monotonic()
        if now - _last_failure < _FAILURE_COOLDOWN_SECONDS:
            return False
        try:
            _apply_schema()
        except Exception as exc:
            _last_failure = time.monotonic()
            logger.warning("Postgres schema init failed: %s", exc)
            return False
        _ready = True
        _last_failure = 0.0
        logger.info("Postgres artist schema is ready")
        return True


def cached_embeddings(artists: list[tuple[str, str]]) -> dict[str, dict]:
    """Return stored vectors whose description still matches the current text.

    A description change means the embedded sentence changed, so the caller
    recomputes that artist instead of reusing a stale vector.
    """
    if not artists or not database_url():
        return {}
    if not init_schema():
        return {}
    wanted = {artist_id: description for artist_id, description in artists}
    if not wanted:
        return {}
    try:
        with connection() as conn:
            rows = conn.execute(FETCH_EMBEDDINGS_SQL, (list(wanted),)).fetchall()
    except Exception as exc:
        logger.warning("Could not read stored artist embeddings: %s", exc)
        return {}

    found: dict[str, dict] = {}
    for row in rows:
        artist_id = row["id"]
        if row["description"] != wanted.get(artist_id):
            continue
        try:
            vector = parse_vector(row["embedding"])
        except (TypeError, ValueError):
            continue
        if len(vector) != config.EMBEDDING_DIMENSIONS:
            continue
        found[artist_id] = {
            "embedding": vector,
            "model": row["embedding_model"],
        }
    return found


def upsert_artists(rows: list[dict]) -> bool:
    """Insert or update artists. Existing ids are overwritten, not duplicated."""
    if not rows or not database_url():
        return False
    if not init_schema():
        return False
    payload: list[tuple] = []
    for row in rows:
        vector = [float(value) for value in row["embedding"]]
        if len(vector) != config.EMBEDDING_DIMENSIONS:
            logger.warning(
                "Skipping artist %s: embedding length %s does not match vector(%s)",
                row.get("id"),
                len(vector),
                config.EMBEDDING_DIMENSIONS,
            )
            continue
        payload.append((
            row["id"],
            row["name"],
            list(row.get("genres") or []),
            row["description"],
            vector_literal(vector),
            row.get("image"),
            int(row.get("popularity") or 0),
            row.get("spotify_url"),
            row.get("embedding_model"),
        ))
    if not payload:
        return False
    try:
        with connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(UPSERT_ARTIST_SQL, payload)
    except Exception as exc:
        logger.warning("Could not store artist embeddings: %s", exc)
        return False
    return True


def similar_artists(artist_id: str, limit: int = 8) -> dict:
    """Nearest neighbors by cosine distance. Never raises for a missing database."""
    bounded = max(1, min(int(limit), 20))
    if not database_url():
        return _unavailable("unconfigured")
    if not init_schema():
        return _unavailable("unavailable", "database is not reachable")
    try:
        with connection() as conn:
            target = conn.execute(TARGET_EMBEDDING_SQL, (artist_id,)).fetchone()
            if target is None or not target["embedding"]:
                return _unavailable("not_found")
            embedding = target["embedding"]
            rows = conn.execute(
                SIMILAR_ARTISTS_SQL,
                (embedding, artist_id, embedding, bounded),
            ).fetchall()
    except Exception as exc:
        logger.warning("Similar-artist query failed: %s", exc)
        return _unavailable("unavailable", "similar-artist query failed")

    artists = []
    for row in rows:
        distance = float(row["distance"])
        similarity = min(1.0, max(0.0, 1.0 - distance))
        genres = row["genres"] if isinstance(row["genres"], list) else []
        artists.append({
            "id": row["id"],
            "name": row["name"],
            "genres": genres,
            "image": row["image"],
            "popularity": row["popularity"] if isinstance(row["popularity"], int) else 0,
            "spotify_url": row["spotify_url"] or f"https://open.spotify.com/artist/{row['id']}",
            "distance": round(distance, 6),
            "similarity": round(similarity, 4),
        })
    return {
        "available": True,
        "reason": None,
        "detail": None,
        "artists": artists,
    }


def _unavailable(reason: str, detail: str | None = None) -> dict:
    return {
        "available": False,
        "reason": reason,
        "detail": detail,
        "artists": [],
    }


def _apply_schema() -> None:
    script = SCHEMA_PATH.read_text()
    with connection() as conn:
        with conn.cursor() as cur:
            for statement in _statements(script):
                _execute_schema_statement(cur, statement)


def _execute_schema_statement(cur, statement: str) -> None:
    if not statement.lstrip().upper().startswith("CREATE EXTENSION"):
        cur.execute(statement)
        return
    # A failed CREATE EXTENSION aborts the transaction. Roll back to a savepoint
    # so a hosted database that already enabled pgvector can continue.
    cur.execute("SAVEPOINT create_extension")
    try:
        cur.execute(statement)
    except psycopg.errors.InsufficientPrivilege:
        cur.execute("ROLLBACK TO SAVEPOINT create_extension")
        cur.execute("SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'vector') AS present")
        present = cur.fetchone()["present"]
        if not present:
            raise
        logger.info("pgvector is already installed; continuing without CREATE EXTENSION")
    else:
        cur.execute("RELEASE SAVEPOINT create_extension")


def _statements(script: str) -> list[str]:
    lines = []
    for line in script.splitlines():
        if line.strip().startswith("--"):
            continue
        lines.append(line)
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def _normalize_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def _set_search_path(conn) -> None:
    # Supabase installs pgvector in the extensions schema. Neon uses public.
    with conn.cursor() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'extensions') AS present"
        )
        if cur.fetchone()["present"]:
            cur.execute("SET search_path TO public, extensions")


@contextmanager
def connection():
    conn = psycopg.connect(
        _normalize_url(database_url()),
        connect_timeout=_CONNECT_TIMEOUT_SECONDS,
        prepare_threshold=None,
        row_factory=dict_row,
    )
    try:
        _set_search_path(conn)
        yield conn
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            logger.warning("Postgres rollback failed", exc_info=True)
        raise
    finally:
        conn.close()
