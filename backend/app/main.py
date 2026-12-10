from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, ensure_schema_columns, engine
from app.routers import ai_router, auth_router, clinical_router, patients_router, records_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema_columns(engine)
    yield


is_prod = settings.ENVIRONMENT.lower() == "production"

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="MediTrace — Multimodal AI-Powered Medical Record Intelligence and Clinical Decision Support System",
    lifespan=lifespan,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc",
    openapi_url=None if is_prod else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router.router)
app.include_router(patients_router.router)
app.include_router(records_router.router)
app.include_router(ai_router.router)
app.include_router(clinical_router.router)


@app.get("/api/health")
def health_check():
    storage_mode = (
        "postgres"
        if not settings.DATABASE_URL.startswith("sqlite")
        else ("ephemeral-sqlite" if settings.ENVIRONMENT.lower() == "production" else "sqlite")
    )
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "llm_provider": settings.LLM_PROVIDER or "unconfigured",
        "storage_mode": storage_mode,
        "blob_configured": bool((settings.BLOB_READ_WRITE_TOKEN or "").strip()),
    }
