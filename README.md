# Spotify dashboard

A small listening dashboard: Spotify login, top artists and tracks, a genre mix, a short listening summary, and an Explore map that places artists by the embedding of a one-line description.

The frontend is React (Vite). The API is FastAPI. Artist embeddings for the map are stored in Postgres with [pgvector](https://github.com/pgvector/pgvector), and similar artists are a cosine-distance query.

## Run locally

Backend, from `backend/`:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env
uvicorn app.main:app --reload --port 8000
```

`python-dotenv` reads `.env` at the repo root and `backend/.env`. Do not commit either file.

Frontend, from `frontend/`:

```bash
npm install
VITE_API_URL= npm run dev
```

An empty `VITE_API_URL` sends the dev server through the Vite proxy to `http://127.0.0.1:8000`.

Spotify needs `CLIENT_ID`, `CLIENT_SECRET`, and `REDIRECT_URI` from the [developer dashboard](https://developer.spotify.com/dashboard). The discovery map and the listening summary also need `LLM_API_KEY` (Gemini by default).

### Tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest
```

Query tests use Postgres. `pytest` tries `TEST_DATABASE_URL`, or `postgresql://spotify:spotify@127.0.0.1:5432/spotify` if that variable is unset, and skips those tests when nothing is listening. The unit tests still run.

```bash
docker compose up -d db
```

## Database: schema and example queries

The map turns each artist into a sentence (`Artist: Radiohead. Genres: art rock. Popularity: 80/100.`) and embeds it at 768 dimensions. Those vectors used to live only in process memory, so every restart paid for the embedding call again and nothing could ask "who is near this artist?" in SQL.

`artists.id` is the Spotify artist id. It is the primary key, so saving an artist is an upsert: the same person is one row, updated in place. `description` is the exact sentence that was embedded. On the next map build the API loads rows with:

```sql
SELECT id, description, embedding_model, embedding::text AS embedding
FROM artists
WHERE id = ANY(%s)
```

A row is reused only when `description` still matches. A genre or popularity change rewrites the sentence, and only that artist is embedded again. `genres` is `text[]` so one artist can carry several tags, with a GIN index for containment (`genres @> ARRAY['art rock']`).

`embedding` is `vector(768)`. The width has to be fixed because an HNSW index is built for one dimension, and 768 is the width the app requests from Gemini (`EMBEDDING_DIMENSIONS` in `backend/app/config.py`). The index is HNSW with `vector_cosine_ops`, which is the operator class for pgvector's cosine distance operator `<=>`. HNSW does not need a training step: IVFFlat does, and its lists are a poor fit for a table that starts empty and grows a few artists at a time. Postgres may still sequential-scan a tiny table. The index is there for when the catalog is large enough for the planner to prefer it. Defaults are pgvector's (`m = 16`, `ef_construction = 64`).

The API creates this schema on startup when `DATABASE_URL` is set. The script is idempotent, so running it again (or restarting the API) does not drop data. It lives at `backend/sql/001_artists.sql`:

```sql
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
```

`GET /api/artists/{artist_id}/similar` loads that artist's vector, then runs the statement in `SIMILAR_ARTISTS_SQL` (`backend/app/services/artist_store.py`). The vector is a bound parameter cast with `::vector`, and the order is `embedding <=> %s::vector`. `<=>` is cosine distance: 0 is the same direction, 2 is opposite. Similarity shown in the UI is `1 - distance`. Writing it as a join on a named artist is the same operator and is easier to paste into a SQL editor:

```sql
SELECT
    neighbor.name,
    neighbor.genres,
    ROUND((neighbor.embedding <=> target.embedding)::numeric, 4) AS distance
FROM artists AS target
JOIN artists AS neighbor
    ON neighbor.id <> target.id
WHERE target.id = 'radiohead'
ORDER BY neighbor.embedding <=> target.embedding
LIMIT 8;
```

Nearest neighbors answer "who else has a description embedding pointing the same way?" The distance is computed in the database. The Explore page calls this when you click a dot, lists the closest artists, and outlines those neighbors on the map when they are already on it.

Genre counts are a normal aggregation over the array. `unnest` turns each tag into its own row, so an artist in two genres counts once for each:

```sql
SELECT genre, COUNT(*) AS artists, ROUND(AVG(popularity)) AS avg_popularity
FROM artists
CROSS JOIN LATERAL unnest(genres) AS genre
GROUP BY genre
ORDER BY artists DESC, genre;
```

The GIN index supports containment, which is the question "who is tagged with this genre?" rather than a nearest-neighbor question:

```sql
SELECT name, popularity
FROM artists
WHERE genres @> ARRAY['art rock']
ORDER BY popularity DESC, name;
```

If `DATABASE_URL` is unset, the map still embeds in memory the way it did before, and the similar-artists endpoint returns `available: false` with `reason: "unconfigured"`. A database that is configured but unreachable is logged and treated the same way for the map: the request does not crash. The similar-artists panel says the index is offline.

### Local Postgres

```bash
docker compose up -d db
```

Then set:

```bash
DATABASE_URL=postgresql://spotify:spotify@127.0.0.1:5432/spotify
```

The compose file uses `pgvector/pgvector:pg16` and the password `spotify` for a database that is only meant to run on your machine. The image runs `backend/sql/001_artists.sql` the first time the volume is created. The API runs the same script on startup, so an existing volume still picks up the schema.

You can also install Postgres yourself and `CREATE EXTENSION vector`. The role in `DATABASE_URL` needs to create tables. `CREATE EXTENSION` needs a superuser on a stock Postgres install; on a second boot, if the extension is already there and the role cannot create extensions, startup continues as long as the `vector` type exists.

### Supabase

1. Create a project on the free tier.
2. Enable the `vector` extension (Database → Extensions, or let the API run `CREATE EXTENSION`). Supabase allows this on the default database role.
3. Copy the URI connection string. Prefer the direct connection (port 5432) or the session pooler. If Render cannot reach an IPv6-only direct host, use the session pooler, which is IPv4. The transaction pooler (port 6543) also works: the API disables prepared statements (`prepare_threshold=None`) because transaction-mode poolers reject them.
4. Add `?sslmode=require` if the URI does not already have it.
5. Put that URI in `DATABASE_URL`. You do not have to paste the SQL yourself. Restarting the API runs the init script. You can also paste `backend/sql/001_artists.sql` into the Supabase SQL editor; running it twice is safe.

### Neon

1. Create a project on the free tier. Neon includes pgvector.
2. Copy the connection string and keep `sslmode=require`. The direct host or the pooled host both work.
3. Set `DATABASE_URL` and start the API so it can run the init script, or run `backend/sql/001_artists.sql` once in the Neon SQL editor.

### Render

The API service is already on Render. In the Render dashboard, open that service → Environment, and add `DATABASE_URL` with the Supabase or Neon URI. Do not put the URI in git.

Render's own managed Postgres does not provide pgvector, so the database should stay on Supabase or Neon. The Render service only needs the URL.

Redeploy, or let the next deploy restart the process. On startup the app runs the init script. Logs should include `Postgres artist schema is ready`. After that, open Explore, click an artist, and the sidebar lists neighbors from `GET /api/artists/{id}/similar`.

If you remove `DATABASE_URL`, the map still loads and the sidebar explains that similar artists need Postgres.
