from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import SESSION_HTTPS_ONLY
from app.routes.auth import router as auth_router
from app.routes.spotify import router as spotify_router
from app.services import artist_store
from starlette.middleware.sessions import SessionMiddleware
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from fastapi.staticfiles import StaticFiles


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Idempotent. A missing DATABASE_URL or a down database does not stop the API.
    artist_store.init_schema()
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    SessionMiddleware,
    secret_key="your-secret-key",
    same_site="lax",   # "lax" works for localhost; use "none" if frontend/backend end up on different domains in prod
    https_only=SESSION_HTTPS_ONLY,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_router)
app.include_router(spotify_router)


frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")