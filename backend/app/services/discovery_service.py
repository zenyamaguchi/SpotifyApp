import hashlib
import logging
import math
import threading

import httpx

from app import config
from app.services import artist_store, spotify_service
from app.services.summary_service import upstream_detail

logger = logging.getLogger(__name__)

CLUSTER_COLORS = [
    "#1DB954",
    "#5B8CFF",
    "#F5B942",
    "#E85D4C",
    "#9B6DFF",
    "#2EC4B6",
    "#F07848",
    "#E85A9B",
]

_lock = threading.Lock()
_memory: dict[tuple[str, str], dict] = {}
_inflight: dict[tuple[str, str], threading.Event] = {}


class DiscoveryError(Exception):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def unavailable(reason: str, detail: str | None = None) -> dict:
    return {
        "available": False,
        "reason": reason,
        "detail": detail,
        "projection": None,
        "embedding_model": None,
        "note": None,
        "clusters": [],
        "artists": [],
    }


def _token_key(access_token: str, time_range: str) -> tuple[str, str]:
    digest = hashlib.sha256(access_token.encode()).hexdigest()[:16]
    return digest, time_range


def _headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _artist_record(artist: dict, source: str) -> dict | None:
    artist_id = artist.get("id")
    name = artist.get("name")
    if not isinstance(artist_id, str) or not isinstance(name, str) or not name.strip():
        return None
    genres = [genre for genre in artist.get("genres") or [] if isinstance(genre, str) and genre.strip()]
    images = artist.get("images") or []
    image = images[0].get("url") if images and isinstance(images[0], dict) else None
    urls = artist.get("external_urls") if isinstance(artist.get("external_urls"), dict) else {}
    spotify_url = urls.get("spotify") if isinstance(urls.get("spotify"), str) else None
    popularity = artist.get("popularity")
    return {
        "id": artist_id,
        "name": name.strip(),
        "genres": genres[:4],
        "image": image if isinstance(image, str) else None,
        "popularity": popularity if isinstance(popularity, int) else 0,
        "source": source,
        "spotify_url": spotify_url or f"https://open.spotify.com/artist/{artist_id}",
    }


def _get_artists_by_ids(access_token: str, artist_ids: list[str]) -> list[dict]:
    found: list[dict] = []
    for start in range(0, len(artist_ids), 50):
        chunk = artist_ids[start : start + 50]
        response = httpx.get(
            "https://api.spotify.com/v1/artists",
            headers=_headers(access_token),
            params={"ids": ",".join(chunk)},
            timeout=15.0,
        )
        response.raise_for_status()
        for artist in response.json().get("artists") or []:
            if isinstance(artist, dict):
                found.append(artist)
    return found


def _related_artists(access_token: str, artist_id: str) -> list[dict] | None:
    """None means the endpoint is unavailable for this app."""
    response = httpx.get(
        f"https://api.spotify.com/v1/artists/{artist_id}/related-artists",
        headers=_headers(access_token),
        timeout=10.0,
    )
    if response.status_code in {400, 403, 404}:
        logger.info(
            "Spotify related-artists unavailable status=%s",
            response.status_code,
        )
        return None
    if response.status_code >= 400:
        logger.warning("Spotify related-artists %s", upstream_detail("spotify", response))
        return []
    artists = response.json().get("artists") or []
    return [artist for artist in artists if isinstance(artist, dict)]


def collect_artists(access_token: str, time_range: str) -> tuple[list[dict], str]:
    selected = spotify_service.get_top_artists(access_token, limit=50, time_range=time_range)
    records: list[dict] = []
    seen: set[str] = set()
    for artist in selected.get("items") or []:
        record = _artist_record(artist, "top")
        if record and record["id"] not in seen:
            seen.add(record["id"])
            records.append(record)

    discovery_ids: list[str] = []

    def remember_id(artist_id: str | None) -> None:
        if isinstance(artist_id, str) and artist_id not in seen and artist_id not in discovery_ids:
            discovery_ids.append(artist_id)

    for other_range in ("short_term", "medium_term", "long_term"):
        if other_range == time_range:
            continue
        payload = spotify_service.get_top_artists(access_token, limit=20, time_range=other_range)
        for artist in payload.get("items") or []:
            remember_id(artist.get("id") if isinstance(artist, dict) else None)

    tracks = spotify_service.get_top_tracks(access_token, limit=20, time_range=time_range)
    for track in tracks.get("items") or []:
        for artist in track.get("artists") or []:
            if isinstance(artist, dict):
                remember_id(artist.get("id"))

    related_ok = False
    if records:
        related = _related_artists(access_token, records[0]["id"])
        if related is None:
            related_ok = False
        else:
            related_ok = True
            for artist in related[:8]:
                record = _artist_record(artist, "discovery")
                if record and record["id"] not in seen and record["id"] not in discovery_ids:
                    discovery_ids.append(record["id"])

    extra = _get_artists_by_ids(access_token, discovery_ids[:24]) if discovery_ids else []
    for artist in extra:
        record = _artist_record(artist, "discovery")
        if record and record["id"] not in seen:
            seen.add(record["id"])
            records.append(record)

    if related_ok:
        note = (
            "Discoveries include related artists when Spotify allows them, "
            "plus artists from your other time ranges and your top songs."
        )
    else:
        note = (
            "Spotify no longer offers related artists for new apps, so discoveries "
            "are artists from your other time ranges and from your top songs."
        )
    return records[:70], note


def artist_text(artist: dict) -> str:
    genres = ", ".join(artist["genres"]) if artist["genres"] else "unknown"
    return (
        f"Artist: {artist['name']}. Genres: {genres}. "
        f"Popularity: {artist['popularity']}/100."
    )


def _embed_batch(texts: list[str], model: str, base_url: str, dimensions: int | None) -> list[list[float]]:
    payload: dict = {"model": model, "input": texts}
    if dimensions is not None:
        payload["dimensions"] = dimensions
    response = httpx.post(
        f"{base_url.rstrip('/')}/embeddings",
        headers={
            "Authorization": f"Bearer {config.LLM_API_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=30.0,
    )
    if response.status_code >= 400:
        raise DiscoveryError(upstream_detail("provider", response))
    body = response.json()
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list) or len(rows) != len(texts):
        raise DiscoveryError("provider error: embedding response did not match the artists")
    ordered = sorted(rows, key=lambda row: row.get("index", 0) if isinstance(row, dict) else 0)
    vectors: list[list[float]] = []
    for row in ordered:
        embedding = row.get("embedding") if isinstance(row, dict) else None
        if not isinstance(embedding, list) or not embedding:
            raise DiscoveryError("provider error: embedding response was empty")
        vectors.append([float(value) for value in embedding])
    return vectors


def embed_texts(texts: list[str]) -> tuple[list[list[float]], str]:
    provider = config.EMBEDDING_PROVIDER
    if provider == "fastembed":
        raise DiscoveryError(
            "Local fastembed is not installed. Unset EMBEDDING_PROVIDER to use Gemini embeddings."
        )
    if provider != "gemini":
        raise DiscoveryError("embedding provider must be gemini or fastembed")
    if not config.LLM_API_KEY.strip():
        raise DiscoveryError("missing key")

    _, base_url, _chat_model = config.llm_settings()
    model = config.EMBEDDING_MODEL or config.GEMINI_EMBEDDING_MODEL
    vectors: list[list[float]] = []
    use_dimensions: int | None = config.EMBEDDING_DIMENSIONS
    for start in range(0, len(texts), 32):
        chunk = texts[start : start + 32]
        try:
            vectors.extend(_embed_batch(chunk, model, base_url, use_dimensions))
        except DiscoveryError as exc:
            if use_dimensions is not None and "400" in exc.detail:
                logger.info("Embedding dimensions were rejected; retrying without them")
                use_dimensions = None
                vectors.extend(_embed_batch(chunk, model, base_url, None))
            else:
                raise
    return vectors, model


def _dot(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right))


def _normalize(vector: list[float]) -> list[float]:
    length = math.sqrt(_dot(vector, vector)) or 1.0
    return [value / length for value in vector]


def _power_iteration(matrix: list[list[float]]) -> tuple[list[float], float]:
    size = len(matrix)
    vector = [1.0 / math.sqrt(size)] * size
    eigenvalue = 0.0
    for _ in range(40):
        next_vector = [
            sum(matrix[row][col] * vector[col] for col in range(size))
            for row in range(size)
        ]
        eigenvalue = math.sqrt(sum(value * value for value in next_vector)) or 1.0
        vector = [value / eigenvalue for value in next_vector]
    rayleigh = sum(
        vector[row] * sum(matrix[row][col] * vector[col] for col in range(size))
        for row in range(size)
    )
    return vector, rayleigh


def _deflate(matrix: list[list[float]], vector: list[float], eigenvalue: float) -> list[list[float]]:
    size = len(matrix)
    return [
        [matrix[row][col] - eigenvalue * vector[row] * vector[col] for col in range(size)]
        for row in range(size)
    ]


def project_pca(vectors: list[list[float]]) -> list[tuple[float, float]]:
    count = len(vectors)
    if count == 0:
        return []
    if count == 1:
        return [(50.0, 50.0)]

    normalized = [_normalize(vector) for vector in vectors]
    width = len(normalized[0])
    mean = [sum(vector[col] for vector in normalized) / count for col in range(width)]
    centered = [[value - mean[col] for col, value in enumerate(vector)] for vector in normalized]
    gram = [[_dot(centered[row], centered[col]) for col in range(count)] for row in range(count)]
    first, first_value = _power_iteration(gram)
    second, second_value = _power_iteration(_deflate(gram, first, first_value))
    raw = [
        (
            first[index] * math.sqrt(max(first_value, 0.0)),
            second[index] * math.sqrt(max(second_value, 0.0)),
        )
        for index in range(count)
    ]
    return _spread(raw)


def _spread(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    span_x = max(xs) - min(xs)
    span_y = max(ys) - min(ys)
    if span_x < 1e-6 and span_y < 1e-6:
        placed = []
        for index in range(len(points)):
            angle = (2 * math.pi * index) / len(points)
            placed.append((50 + 28 * math.cos(angle), 50 + 28 * math.sin(angle)))
        return placed

    def scale(value: float, low: float, high: float) -> float:
        if high - low < 1e-6:
            return 50.0
        return 14 + 72 * (value - low) / (high - low)

    return [
        (round(scale(x, min(xs), max(xs)), 2), round(scale(y, min(ys), max(ys)), 2))
        for x, y in points
    ]


def _distance_sq(left: list[float], right: list[float]) -> float:
    return sum((a - b) * (a - b) for a, b in zip(left, right))


def cluster_kmeans(vectors: list[list[float]], k: int) -> list[int]:
    count = len(vectors)
    k = max(1, min(k, count))
    if k == 1:
        return [0] * count

    chosen = [0]
    while len(chosen) < k:
        farthest = max(
            range(count),
            key=lambda index: min(_distance_sq(vectors[index], vectors[center]) for center in chosen),
        )
        if farthest in chosen:
            break
        chosen.append(farthest)
    centers = [vectors[index][:] for index in chosen]
    labels = [0] * count

    for _ in range(20):
        changed = False
        for index, vector in enumerate(vectors):
            label = min(range(len(centers)), key=lambda center: _distance_sq(vector, centers[center]))
            if labels[index] != label:
                labels[index] = label
                changed = True
        width = len(vectors[0])
        for center_index in range(len(centers)):
            members = [vectors[index] for index, label in enumerate(labels) if label == center_index]
            if not members:
                continue
            centers[center_index] = [
                sum(member[col] for member in members) / len(members)
                for col in range(width)
            ]
        if not changed:
            break
    return labels


def _cluster_label(artists: list[dict]) -> str:
    counts: dict[str, int] = {}
    for artist in artists:
        if artist["genres"]:
            genre = artist["genres"][0]
            counts[genre] = counts.get(genre, 0) + 1
    if not counts:
        return "Unclassified"
    return max(counts, key=counts.get)


def _vectors_match_schema(vectors: list[list[float]]) -> bool:
    width = config.EMBEDDING_DIMENSIONS
    return bool(vectors) and all(len(vector) == width for vector in vectors)


def embeddings_for(artists: list[dict]) -> tuple[list[list[float]], str]:
    """Embed artist descriptions, reusing vectors already stored in Postgres.

    Artists whose stored description still matches are not sent to the provider.
    A missing DATABASE_URL or a database error falls through to a full recompute.
    Vectors whose length is not vector(N) are used for this map and not stored.
    """
    texts = [artist_text(artist) for artist in artists]
    stored = artist_store.cached_embeddings(
        [(artist["id"], texts[index]) for index, artist in enumerate(artists)]
    )
    missing = [index for index, artist in enumerate(artists) if artist["id"] not in stored]
    fallback_model = config.EMBEDDING_MODEL or config.GEMINI_EMBEDDING_MODEL
    if not missing:
        model = fallback_model
        for artist in artists:
            cached_model = stored[artist["id"]].get("model")
            if isinstance(cached_model, str) and cached_model.strip():
                model = cached_model
                break
        logger.info("Reused %s artist embeddings from Postgres", len(artists))
        return [stored[artist["id"]]["embedding"] for artist in artists], model

    fresh, fresh_model = embed_texts([texts[index] for index in missing])
    if _vectors_match_schema(fresh):
        fresh_at = {index: vector for index, vector in zip(missing, fresh)}
        artist_store.upsert_artists([
            {
                "id": artists[index]["id"],
                "name": artists[index]["name"],
                "genres": artists[index]["genres"],
                "description": texts[index],
                "embedding": fresh_at[index],
                "image": artists[index].get("image"),
                "popularity": artists[index].get("popularity") or 0,
                "spotify_url": artists[index].get("spotify_url"),
                "embedding_model": fresh_model,
            }
            for index in missing
        ])
        logger.info(
            "Stored %s artist embeddings; reused %s",
            len(missing),
            len(artists) - len(missing),
        )
        vectors = [
            fresh_at[index] if index in fresh_at else stored[artist["id"]]["embedding"]
            for index, artist in enumerate(artists)
        ]
        return vectors, fresh_model

    width = len(fresh[0]) if fresh else 0
    logger.warning(
        "Embedding length %s does not match vector(%s); leaving stored embeddings unchanged",
        width,
        config.EMBEDDING_DIMENSIONS,
    )
    if len(missing) == len(artists):
        return fresh, fresh_model
    # Cached rows are a different width than this response, so recompute everyone in memory.
    return embed_texts(texts)


def build_layout(artists: list[dict], vectors: list[list[float]]) -> tuple[list[dict], list[dict]]:
    k = 1 if len(artists) < 4 else min(6, max(2, round(len(artists) ** 0.5 / 1.6)))
    labels = cluster_kmeans([_normalize(vector) for vector in vectors], k)
    coords = project_pca(vectors)
    grouped: dict[int, list[int]] = {}
    for index, label in enumerate(labels):
        grouped.setdefault(label, []).append(index)

    clusters = []
    for position, (label, indexes) in enumerate(sorted(grouped.items())):
        members = [artists[index] for index in indexes]
        clusters.append({
            "id": label,
            "label": _cluster_label(members),
            "color": CLUSTER_COLORS[position % len(CLUSTER_COLORS)],
        })

    labeled_ids = set()
    for indexes in grouped.values():
        best = max(indexes, key=lambda index: (artists[index]["popularity"], artists[index]["name"]))
        labeled_ids.add(artists[best]["id"])

    placed = []
    for index, artist in enumerate(artists):
        placed.append({
            **artist,
            "x": coords[index][0],
            "y": coords[index][1],
            "cluster": labels[index],
            "label": artist["id"] in labeled_ids,
        })
    return clusters, placed


def build_map(access_token: str, time_range: str) -> dict:
    artists, note = collect_artists(access_token, time_range)
    if not artists:
        return unavailable("empty")

    vectors, model = embeddings_for(artists)
    clusters, placed = build_layout(artists, vectors)
    return {
        "available": True,
        "reason": None,
        "detail": None,
        "projection": "pca",
        "embedding_model": model,
        "note": note,
        "clusters": clusters,
        "artists": placed,
    }


def discovery_map(access_token: str, time_range: str) -> dict:
    key = _token_key(access_token, time_range)
    with _lock:
        cached = _memory.get(key)
        if cached is not None:
            return cached
        event = _inflight.get(key)
        owner = event is None
        if owner:
            event = threading.Event()
            _inflight[key] = event

    if not owner:
        event.wait(40)
        cached = _memory.get(key)
        if cached is not None:
            return cached
        return unavailable("failed", "map generation failed")

    try:
        payload = build_map(access_token, time_range)
        if payload.get("available"):
            with _lock:
                _memory[key] = payload
        return payload
    except DiscoveryError as exc:
        logger.warning("Discovery map failed: %s", exc.detail)
        reason = "unconfigured" if exc.detail == "missing key" else "failed"
        return unavailable(reason, exc.detail)
    except httpx.HTTPStatusError as exc:
        host = exc.request.url.host or ""
        kind = "spotify" if "spotify" in host else "provider"
        detail = upstream_detail(kind, exc.response)
        logger.warning("Discovery map failed: %s", detail)
        return unavailable("failed", detail)
    except Exception:
        logger.exception("Discovery map failed")
        return unavailable("failed", "unexpected server error")
    finally:
        with _lock:
            _inflight.pop(key, None)
        if event is not None:
            event.set()
