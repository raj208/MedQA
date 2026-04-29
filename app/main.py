"""MedQA application entrypoint."""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.api.retrieve import router as retrieve_router
from app.retrieval.vectorstore import _get_model, collection_stats
from app.api.clarify import router as clarify_router
from app.api.answer import router as answer_router
from app.core.logging_config import setup_logging
setup_logging()

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Warm up models at startup so first queries aren't slow."""
    print("Warming up embedding model...")
    _get_model()

    print("Warming up NLI model...")
    from app.guardrail.nli import warmup as nli_warmup
    nli_warmup()

    stats = collection_stats()
    print(f"Ready. Collection '{stats['name']}' has {stats['count']} chunks.")
    yield

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Evidence-based medical Q&A for clinicians.",
    lifespan=lifespan,
)

# CORS — permissive for the prototype. Lock down before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Register routers
app.include_router(retrieve_router)
app.include_router(answer_router)
app.include_router(clarify_router)



@app.get("/")
def root():
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "status": "ok",
    }


@app.get("/health")
def health():
    return {"status": "healthy"}




# Serve the frontend at the root. Put this LAST so it doesn't shadow /api routes.
app.mount("/ui", StaticFiles(directory="frontend", html=True), name="frontend")