from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, auth, chat, policies, simulations
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.seed_data import seed_treatment_categories


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Idempotent — see app/core/seed_data.py for why this runs here rather
    # than relying on someone running scripts/seed_treatment_categories.py
    # by hand.
    db = SessionLocal()
    try:
        seed_treatment_categories(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(policies.router)
app.include_router(chat.router)
app.include_router(simulations.router)
app.include_router(admin.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "environment": settings.environment}
