from app import config
from app.services import artist_store, discovery_service


def _artist(artist_id: str, name: str, popularity: int = 10, genres: list[str] | None = None) -> dict:
    return {
        "id": artist_id,
        "name": name,
        "genres": genres if genres is not None else ["jazz"],
        "popularity": popularity,
        "image": None,
        "spotify_url": f"https://open.spotify.com/artist/{artist_id}",
    }


def test_reuses_cached_embeddings_and_embeds_the_rest(monkeypatch):
    calls: list[list[str]] = []
    saved: list[dict] = []

    def fake_embed(texts):
        calls.append(list(texts))
        return [[0.1] * config.EMBEDDING_DIMENSIONS for _ in texts], "fresh-model"

    def fake_cache(pairs):
        stored = {}
        for artist_id, _description in pairs:
            if artist_id == "a":
                stored[artist_id] = {
                    "embedding": [0.2] * config.EMBEDDING_DIMENSIONS,
                    "model": "cached-model",
                }
        return stored

    monkeypatch.setattr(discovery_service, "embed_texts", fake_embed)
    monkeypatch.setattr(artist_store, "cached_embeddings", fake_cache)
    monkeypatch.setattr(artist_store, "upsert_artists", lambda rows: saved.extend(rows) or True)

    vectors, model = discovery_service.embeddings_for([
        _artist("a", "Alpha"),
        _artist("b", "Beta", genres=[]),
    ])

    assert model == "fresh-model"
    assert len(calls) == 1
    assert calls[0] == ["Artist: Beta. Genres: unknown. Popularity: 10/100."]
    assert vectors[0] == [0.2] * config.EMBEDDING_DIMENSIONS
    assert vectors[1] == [0.1] * config.EMBEDDING_DIMENSIONS
    assert saved[0]["id"] == "b"
    assert saved[0]["description"] == calls[0][0]


def test_skips_the_provider_when_every_artist_is_cached(monkeypatch):
    def fail_embed(_texts):
        raise AssertionError("cached artists should not be embedded again")

    monkeypatch.setattr(discovery_service, "embed_texts", fail_embed)
    monkeypatch.setattr(
        artist_store,
        "cached_embeddings",
        lambda pairs: {
            artist_id: {"embedding": [0.3] * config.EMBEDDING_DIMENSIONS, "model": "cached-model"}
            for artist_id, _description in pairs
        },
    )

    vectors, model = discovery_service.embeddings_for([_artist("a", "Alpha"), _artist("b", "Beta")])
    assert model == "cached-model"
    assert vectors == [[0.3] * config.EMBEDDING_DIMENSIONS, [0.3] * config.EMBEDDING_DIMENSIONS]


def test_wrong_width_is_not_stored_or_mixed(monkeypatch):
    calls: list[int] = []
    saved: list[dict] = []

    def fake_embed(texts):
        calls.append(len(texts))
        return [[0.1, 0.2, 0.3] for _ in texts], "odd-model"

    def fake_cache(pairs):
        if any(artist_id == "a" for artist_id, _description in pairs):
            return {"a": {"embedding": [0.4] * config.EMBEDDING_DIMENSIONS, "model": "cached-model"}}
        return {}

    monkeypatch.setattr(discovery_service, "embed_texts", fake_embed)
    monkeypatch.setattr(artist_store, "cached_embeddings", fake_cache)
    monkeypatch.setattr(artist_store, "upsert_artists", lambda rows: saved.extend(rows) or True)

    vectors, model = discovery_service.embeddings_for([_artist("a", "Alpha"), _artist("b", "Beta")])
    assert model == "odd-model"
    assert calls == [1, 2]
    assert saved == []
    assert len(vectors) == 2
    assert all(len(vector) == 3 for vector in vectors)


def test_embeddings_for_persists_and_then_reuses(store, monkeypatch):
    calls: list[list[str]] = []

    def fake_embed(texts):
        calls.append(list(texts))
        return [[1.0, 0.0] + [0.0] * (config.EMBEDDING_DIMENSIONS - 2) for _ in texts], "gemini-embedding-2"

    monkeypatch.setattr(discovery_service, "embed_texts", fake_embed)
    artists = [_artist("radiohead", "Radiohead", popularity=80, genres=["art rock"])]
    first, model = discovery_service.embeddings_for(artists)
    assert calls and model == "gemini-embedding-2"
    calls.clear()

    second, model = discovery_service.embeddings_for(artists)
    assert calls == []
    assert second == first
    assert model == "gemini-embedding-2"

    changed = [_artist("radiohead", "Radiohead", popularity=11, genres=["art rock"])]
    discovery_service.embeddings_for(changed)
    assert len(calls) == 1
    assert "Popularity: 11/100." in calls[0][0]
