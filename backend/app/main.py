from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import Base, SessionLocal, engine
from app.routers import certificates, instruments, investigations
from app.seed.synthetic_data import seed_synthetic_data

Base.metadata.create_all(bind=engine)
with SessionLocal() as _db:
    seed_synthetic_data(_db)

app = FastAPI(
    title="CalibraTrace API",
    description="Evidence-linked, resumable agentic AI calibration impact investigation system.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(instruments.router)
app.include_router(certificates.router)
app.include_router(investigations.router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "CalibraTrace"}
