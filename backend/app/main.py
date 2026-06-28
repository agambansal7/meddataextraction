"""Main FastAPI application entry point."""
import structlog
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.core.database import init_db
from app.api import auth, studies, patients, extractions, exports, fhir

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting MedDataExtraction", version="0.1.0")
    await init_db()
    yield
    logger.info("Shutting down MedDataExtraction")


app = FastAPI(
    title="MedDataExtraction",
    description="EMR Research Data Extraction Platform - Extract clinical data for research with accuracy and compliance",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routers
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(studies.router, prefix="/api/studies", tags=["Studies"])
app.include_router(patients.router, prefix="/api/patients", tags=["Patients"])
app.include_router(extractions.router, prefix="/api/extractions", tags=["Extractions"])
app.include_router(exports.router, prefix="/api/exports", tags=["Exports"])
app.include_router(fhir.router, prefix="/api/fhir", tags=["FHIR"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "MedDataExtraction",
        "version": "0.1.0",
        "status": "running",
        "docs": "/docs"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}
