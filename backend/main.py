from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, clients, campaigns, leads, events, insights, redirect, conversion
from app.api.deps import get_db
from app.jobs.scheduler import start_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: start APScheduler
    scheduler = start_scheduler()
    yield
    # Shutdown: stop scheduler
    scheduler.shutdown(wait=False)


app = FastAPI(
    title="Ads Platform API",
    description="Backend for Ads Platform (Model B, Meta Marketing API, CAPI, Insights)",
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(redirect.router)
app.include_router(auth.router, prefix="/api")
app.include_router(clients.router, prefix="/api")
app.include_router(campaigns.router, prefix="/api")
app.include_router(leads.router, prefix="/api")
app.include_router(events.router, prefix="/api")
app.include_router(conversion.router, prefix="/api")
app.include_router(insights.router, prefix="/api")


@app.get("/")
def root() -> dict:
    return {"service": "Ads Platform API", "docs": "/docs"}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
