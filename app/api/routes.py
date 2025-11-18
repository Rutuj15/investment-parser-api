"""
API route definitions

Defines all API endpoints for the Investment Parser API.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
import os
from app.models.request import ProcessInvestmentRequest
from app.models.response import ProcessInvestmentResponse, HealthCheckResponse
from app.services.orchestrator import OrchestratorService
from app.api.dependencies import get_orchestrator
from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
async def home():
    """
    Serve the simple frontend HTML page.

    Returns:
        HTML page
    """
    html_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "templates",
        "index.html"
    )

    if os.path.exists(html_path):
        return FileResponse(html_path)
    else:
        # Return inline HTML if file doesn't exist yet
        return HTMLResponse(content="""
        <html>
        <head>
            <title>Investment Parser API</title>
        </head>
        <body style="font-family: Arial; text-align: center; padding: 50px;">
            <h1>Investment Parser API</h1>
            <p>Welcome to the Investment Parser API!</p>
            <p><a href="/docs">View API Documentation</a></p>
        </body>
        </html>
        """)


@router.post(
    "/api/v1/process-investment",
    response_model=ProcessInvestmentResponse,
    summary="Process TechCrunch Investment Article",
    description="Scrape, parse, and enrich investment data from a TechCrunch article",
    tags=["Investment Processing"]
)
async def process_investment(
    request: ProcessInvestmentRequest,
    orchestrator: OrchestratorService = Depends(get_orchestrator)
):
    """
    Process a TechCrunch investment article.

    This endpoint:
    1. Scrapes the article content
    2. Extracts investor-investee relationships
    3. Enriches company data with Apollo.io
    4. Sends email report
    5. Returns structured data

    Args:
        request: Processing request with URL and recipient email
        orchestrator: Orchestrator service (injected)

    Returns:
        ProcessInvestmentResponse with results

    Example:
        ```json
        {
            "techcrunch_url": "https://techcrunch.com/2024/01/15/startup-raises-10m/",
            "recipient_email": "user@example.com",
            "skip_enrichment": false,
            "skip_email": false
        }
        ```
    """
    logger.info(
        f"[API] Processing investment article: {request.techcrunch_url}",
        extra={
            "url": str(request.techcrunch_url),
            "recipient": request.recipient_email,
        }
    )

    try:
        response = await orchestrator.process_investment_article(request)
        return response

    except Exception as e:
        logger.error(f"[API] Failed to process investment: {e}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process investment article: {str(e)}"
        )


@router.get(
    "/health",
    response_model=HealthCheckResponse,
    summary="Health Check",
    description="Check API health and service availability",
    tags=["System"]
)
async def health_check():
    """
    Health check endpoint.

    Returns:
        HealthCheckResponse with service status
    """
    logger.debug("[API] Health check requested")

    return HealthCheckResponse(
        status="healthy",
        version=settings.APP_VERSION,
        services={
            "api": "available",
            "scraper": "available",
            "parser": "available",
        }
    )


@router.get(
    "/api/v1/info",
    summary="API Information",
    description="Get API information and capabilities",
    tags=["System"]
)
async def api_info(orchestrator: OrchestratorService = Depends(get_orchestrator)):
    """
    Get API information.

    Returns:
        API capabilities and configuration
    """
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "capabilities": {
            "scraping": {
                "methods": orchestrator.scraper.get_available_scrapers(),
                "count": orchestrator.scraper.get_scraper_count(),
            },
            "parsing": {
                "methods": orchestrator.parser.get_available_methods(),
            },
            "enrichment": {
                "provider": "Apollo.io",
                "enabled": True,
            },
            "email": {
                "provider": "Gmail SMTP",
                "enabled": True,
            }
        },
        "limits": {
            "max_concurrent_requests": 10,
            "timeout_seconds": settings.SCRAPING_TIMEOUT,
        }
    }
