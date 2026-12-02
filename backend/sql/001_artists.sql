-- Artist description embeddings for the discovery map.
-- vector(768) matches EMBEDDING_DIMENSIONS in app/config.py. HNSW indexes need a fixed width.
-- HNSW with vector_cosine_ops supports ORDER BY embedding <=> query (cosine distance).
-- HNSW does not need a training pass, so the index stays valid while artists are upserted.
-- IVFFlat would have to be rebuilt as the catalog grows, which is a poor fit here.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS artists (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    genres TEXT[] NOT NULL DEFAULT '{}',
    description TEXT NOT NULL,
    embedding vector(768),
    image TEXT,
    popularity INTEGER NOT NULL DEFAULT 0,
    spotify_url TEXT,
    embedding_model TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS artists_embedding_hnsw_idx
    ON artists USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS artists_genres_gin_idx
    ON artists USING gin (genres);
