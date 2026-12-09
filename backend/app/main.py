import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from . import models  # noqa: F401  (registers tables on Base.metadata)
from .config import settings
from .database import Base, engine
from .routers import admin, auth, catalog, compare, orders, vendor

logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Fine for development. In production, schema changes go through Alembic migrations.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="QuickCommerce Aggregator & Marketplace API",
    version="0.2.0",
    description="Price comparison across quick-commerce platforms + a multi-vendor marketplace.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    # A DB constraint (unique, check, FK) rejected the write: client error, not a crash.
    logger.warning("Integrity error on %s: %s", request.url.path, exc.orig)
    return JSONResponse(status_code=409, content={"detail": "Request conflicts with existing data"})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    # Log the full traceback server-side; never leak internals to the client.
    logger.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(auth.router)
app.include_router(compare.router)
app.include_router(catalog.router)
app.include_router(orders.router)
app.include_router(vendor.router)
app.include_router(admin.router)


@app.get("/api/health", tags=["Health"])
def health():
    return {"status": "ok"}
