"""
FastAPI main application

Entry point for the Investment Parser API.
"""
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from contextlib import asynccontextmanager
from app.api.routes import router
from app.api.middleware import error_handling_middleware, configure_cors
from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan events.

    Handles startup and shutdown logic.
    """
    # Startup
    logger.info("="* 60)
    logger.info(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    logger.info("=" * 60)
    logger.info(f"Environment: {'DEBUG' if settings.DEBUG else 'PRODUCTION'}")
    logger.info(f"Log Level: {settings.LOG_LEVEL}")
    logger.info("=" * 60)

    yield

    # Shutdown
    logger.info("=" * 60)
    logger.info(f"🛑 Shutting down {settings.APP_NAME}")
    logger.info("=" * 60)


# Create FastAPI application
app = FastAPI(
    title=settings.APP_NAME,
    description="""
    # Investment Parser API

    Extract investor-investee relationships from TechCrunch articles.

    ## Features

    - **Hybrid Scraping**: Multiple scraping strategies with intelligent fallback
    - **AI-Powered Parsing**: spaCy NER + Gemini LLM for accurate extraction
    - **Data Enrichment**: Company data from Apollo.io
    - **Email Reports**: Professional HTML email reports

    ## Workflow

    1. Scrape article content from TechCrunch URL
    2. Parse investment relationships using AI
    3. Enrich company data (websites, LinkedIn)
    4. Send email report and return JSON response

    ## Tech Stack

    - **Scraping**: Jina Reader API, Trafilatura, BeautifulSoup
    - **Parsing**: Google Gemini, spaCy NER
    - **Enrichment**: Apollo.io API
    - **Email**: Gmail SMTP

    ## Getting Started

    Use the `/api/v1/process-investment` endpoint to process articles.

    Example request:
    ```json
    {
        "techcrunch_url": "https://techcrunch.com/2024/01/15/startup-raises-10m/",
        "recipient_email": "your@email.com"
    }
    ```
    """,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

# Configure CORS
configure_cors(app)

# Add middleware
app.middleware("http")(error_handling_middleware)

# Include routes
app.include_router(router)


@app.get("/ping")
async def ping():
    """Simple ping endpoint for connectivity testing"""
    return {"message": "pong", "status": "ok"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
    )
