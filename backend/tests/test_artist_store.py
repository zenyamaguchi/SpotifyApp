import base64
import json
import re
from pathlib import Path

import itsdangerous
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.services import artist_store

REPO_ROOT = Path(__file__).resolve().parents[2]
DIMENSIONS = 768


def pad(*values: float) -> list[float]:
    vector = [float(value) for value in values]
    vector.extend([0.0] * (DIMENSIONS - len(vector)))
    assert len(vector) == DIMENSIONS
    return vector


def artist(artist_id: str, name: str, genres: list[str], popularity: int, embedding: list[float]) -> dict:
    genre_text = ", ".join(genres) if genres else "unknown"
    return {
        "id": artist_id,
        "name": name,
        "genres": genres,
        "description": f"Artist: {name}. Genres: {genre_text}. Popularity: {popularity}/100.",
        "embedding": embedding,
        "image": None,
        "popularity": popularity,
        "spotify_url": f"https://open.spotify.com/artist/{artist_id}",
        "embedding_model": "test",
    }


def seed_catalog() -> None:
    assert artist_store.upsert_artists([
        artist("radiohead", "Radiohead", ["art rock", "alternative rock"], 80, pad(1, 0, 0)),
        artist("portishead", "Portishead", ["trip hop", "art rock"], 70, pad(0.8, 0.6, 0)),
        artist("metallica", "Metallica", ["metal"], 90, pad(0, 1, 0)),
    ])


def session_cookie(data: dict) -> str:
    signer = itsdangerous.TimestampSigner("your-secret-key")
    payload = base64.b64encode(json.dumps(data).encode("utf-8"))
    return signer.sign(payload).decode("utf-8")


def test_vector_literal_round_trip():
    literal = artist_store.vector_literal([1.0, -0.25, 0.5])
    assert literal.startswith("[")
    assert artist_store.parse_vector(literal) == [1.0, -0.25, 0.5]


def test_vector_literal_rejects_non_finite():
    try:
        artist_store.vector_literal([float("nan")])
    except ValueError:
        return
    raise AssertionError("non-finite embeddings should be rejected")


def test_similar_sql_is_cosine_distance():
    sql = artist_store.SIMILAR_ARTISTS_SQL
    assert "<=>" in sql
    assert "::vector" in sql
    assert "ORDER BY embedding <=>" in sql
    assert "JOIN" not in sql.upper()


def test_schema_uses_hnsw_cosine_index():
    schema = (REPO_ROOT / "backend" / "sql" / "001_artists.sql").read_text()
    assert f"vector({config.EMBEDDING_DIMENSIONS})" in schema
    assert "USING hnsw (embedding vector_cosine_ops)" in schema
    assert "USING gin (genres)" in schema
    readme = (REPO_ROOT / "README.md").read_text()
    assert "Database: schema and example queries" in readme
    assert schema.strip() in readme


def test_disabled_database_skips_sql(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    artist_store.reset_state()
    assert artist_store.cached_embeddings([("radiohead", "desc")]) == {}
    assert artist_store.upsert_artists([{"id": "radiohead"}]) is False
    body = artist_store.similar_artists("radiohead")
    assert body == {
        "available": False,
        "reason": "unconfigured",
        "detail": None,
        "artists": [],
    }


def test_database_errors_degrade(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://spotify:spotify@127.0.0.1:1/spotify")
    artist_store.reset_state()

    def boom(*_args, **_kwargs):
        raise psycopg_error()

    monkeypatch.setattr(artist_store.psycopg, "connect", boom)
    assert artist_store.cached_embeddings([("radiohead", "desc")]) == {}
    body = artist_store.similar_artists("radiohead")
    assert body["available"] is False
    assert body["reason"] == "unavailable"
    assert body["artists"] == []


def psycopg_error():
    import psycopg
    return psycopg.OperationalError("connection refused")


def test_upsert_and_nearest_neighbors(store):
    seed_catalog()
    cached = artist_store.cached_embeddings([
        ("radiohead", "Artist: Radiohead. Genres: art rock, alternative rock. Popularity: 80/100."),
        ("radiohead", "Artist: Radiohead. Genres: art rock, alternative rock. Popularity: 1/100."),
    ])
    # The second pair overwrites the wanted description, so a changed sentence is a miss.
    assert "radiohead" not in cached

    cached = artist_store.cached_embeddings([
        ("radiohead", "Artist: Radiohead. Genres: art rock, alternative rock. Popularity: 80/100."),
    ])
    assert len(cached["radiohead"]["embedding"]) == DIMENSIONS

    body = artist_store.similar_artists("radiohead", limit=5)
    assert body["available"] is True
    assert [row["id"] for row in body["artists"]] == ["portishead", "metallica"]
    assert body["artists"][0]["distance"] < body["artists"][1]["distance"]
    assert body["artists"][0]["similarity"] > body["artists"][1]["similarity"]
    assert "art rock" in body["artists"][0]["genres"]

    closest = artist_store.similar_artists("radiohead", limit=1)
    assert [row["id"] for row in closest["artists"]] == ["portishead"]

    missing = artist_store.similar_artists("nobody")
    assert missing["available"] is False
    assert missing["reason"] == "not_found"


def test_init_is_idempotent(store):
    artist_store.reset_state()
    assert artist_store.init_schema() is True
    assert artist_store.init_schema() is True


def test_hnsw_index_can_serve_cosine_order(store):
    seed_catalog()
    with artist_store.connection() as conn:
        conn.execute("SET enable_seqscan = off")
        target = conn.execute(
            "SELECT embedding::text AS embedding FROM artists WHERE id = %s",
            ("radiohead",),
        ).fetchone()
        plan_rows = conn.execute(
            "EXPLAIN " + artist_store.SIMILAR_ARTISTS_SQL,
            (target["embedding"], "radiohead", target["embedding"], 5),
        ).fetchall()
    plan = "\n".join(row["QUERY PLAN"] for row in plan_rows)
    assert "artists_embedding_hnsw_idx" in plan, plan


def test_readme_queries_run(store):
    seed_catalog()
    readme = (REPO_ROOT / "README.md").read_text()
    blocks = re.findall(r"```sql\n(.*?)```", readme, re.DOTALL)
    assert len(blocks) >= 3
    results = []
    with artist_store.connection() as conn:
        for block in blocks:
            for statement in artist_store._statements(block):
                if "%s" in statement:
                    continue
                cursor = conn.execute(statement)
                results.append(cursor.fetchall() if cursor.description else [])

    nearest = next(rows for rows in results if rows and "distance" in rows[0] and "name" in rows[0])
    assert nearest[0]["name"] == "Portishead"
    assert nearest[0]["distance"] < nearest[1]["distance"]

    genres = next(rows for rows in results if rows and "genre" in rows[0] and "artists" in rows[0])
    art_rock = next(row for row in genres if row["genre"] == "art rock")
    assert art_rock["artists"] == 2

    contained = next(rows for rows in results if rows and "name" in rows[0] and "popularity" in rows[0] and "distance" not in rows[0])
    assert [row["name"] for row in contained] == ["Radiohead", "Portishead"]


def test_similar_route(store):
    seed_catalog()
    with TestClient(app) as client:
        anonymous = client.get("/api/artists/radiohead/similar")
        assert anonymous.status_code == 401

        client.cookies.set("session", session_cookie({"access_token": "test-token"}))
        response = client.get("/api/artists/radiohead/similar?limit=1")
        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert [row["id"] for row in body["artists"]] == ["portishead"]

        rejected = client.get("/api/artists/bad-id/similar")
        assert rejected.status_code == 400
        too_many = client.get("/api/artists/radiohead/similar?limit=0")
        assert too_many.status_code == 400


def test_similar_route_without_database(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    artist_store.reset_state()
    with TestClient(app) as client:
        client.cookies.set("session", session_cookie({"access_token": "test-token"}))
        response = client.get("/api/artists/radiohead/similar")
    assert response.status_code == 200
    assert response.json()["reason"] == "unconfigured"
    assert response.json()["artists"] == []
