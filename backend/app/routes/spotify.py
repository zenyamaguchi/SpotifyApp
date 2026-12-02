import re

from fastapi import APIRouter, HTTPException, Request

from app.services import artist_store, discovery_service, spotify_service, summary_service

router = APIRouter()

ARTIST_ID = re.compile(r"^[A-Za-z0-9]{1,64}$")

VALID_TIME_RANGES = {"short_term", "medium_term", "long_term"}


def require_token(request: Request) -> str:
    access_token = request.session.get("access_token")
    if not access_token:
        raise HTTPException(status_code=401, detail="Please log in with Spotify")
    return access_token


def time_range_param(request: Request) -> str:
    value = request.query_params.get("time_range", "medium_term")
    if value not in VALID_TIME_RANGES:
        raise HTTPException(
            status_code=400,
            detail="time_range must be short_term, medium_term, or long_term",
        )
    return value


def limit_param(request: Request, default: int) -> int:
    raw = request.query_params.get("limit")
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise HTTPException(status_code=400, detail="limit must be an integer") from None
    if value < 1 or value > 50:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 50")
    return value


@router.get("/profile")
def profile(request: Request):
    access_token = require_token(request)
    return spotify_service.get_current_user(access_token)


@router.get("/top-artists")
def top_artists(request: Request):
    access_token = require_token(request)
    artists = spotify_service.get_top_artists(
        access_token,
        limit=limit_param(request, default=20),
        time_range=time_range_param(request),
    )
    return spotify_service.simplify_artists(artists)


@router.get("/top-tracks")
def get_top_tracks(request: Request):
    access_token = require_token(request)
    return spotify_service.get_top_tracks(
        access_token,
        limit=limit_param(request, default=20),
        time_range=time_range_param(request),
    )


@router.get("/genre-breakdown")
def get_genre_breakdown(request: Request):
    access_token = require_token(request)
    return spotify_service.get_genre_breakdown(
        access_token,
        time_range=time_range_param(request),
    )


@router.get("/api/discovery-map")
def discovery_map(request: Request):
    access_token = require_token(request)
    time_range = time_range_param(request)
    return discovery_service.discovery_map(access_token, time_range)


@router.get("/api/artists/{artist_id}/similar")
def similar_artists(artist_id: str, request: Request):
    require_token(request)
    if not ARTIST_ID.fullmatch(artist_id):
        raise HTTPException(status_code=400, detail="invalid artist id")
    raw_limit = request.query_params.get("limit")
    if raw_limit is None:
        limit = 8
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            raise HTTPException(status_code=400, detail="limit must be an integer") from None
        if limit < 1 or limit > 20:
            raise HTTPException(status_code=400, detail="limit must be between 1 and 20")
    return artist_store.similar_artists(artist_id, limit)


@router.get("/listening-summary")
def listening_summary(request: Request):
    access_token = require_token(request)
    time_range = time_range_param(request)
    refresh = request.query_params.get("refresh", "").lower() in {"1", "true", "yes"}
    return summary_service.summarize(request, access_token, time_range, refresh)
