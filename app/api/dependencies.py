"""
Dependency injection for FastAPI

Provides singleton instances of services for dependency injection
throughout the API.
"""
from functools import lru_cache
from app.config import get_settings, Settings
from app.services.scraper.hybrid_scraper import HybridScraper
from app.services.parser.hybrid_parser import HybridParser
from app.services.enrichment.apollo_client import ApolloClient
from app.services.enrichment.gemini_client import GeminiClient
from app.services.enrichment.enrichment_service import EnrichmentService
from app.services.email.email_sender import EmailSender
from app.services.orchestrator import OrchestratorService
from app.utils.logger import get_logger
from typing import Optional

logger = get_logger(__name__)


@lru_cache()
def get_hybrid_scraper() -> HybridScraper:
    """
    Get or create HybridScraper instance (singleton).

    Returns:
        HybridScraper instance
    """
    settings = get_settings()
    scraper = HybridScraper(timeout=settings.SCRAPING_TIMEOUT)
    logger.info(f"[Dependencies] HybridScraper initialized with {scraper.get_scraper_count()} scrapers")
    return scraper


@lru_cache()
def get_hybrid_parser() -> HybridParser:
    """
    Get or create HybridParser instance (singleton).

    Returns:
        HybridParser instance (Gemini-only)
    """
    settings = get_settings()
    parser = HybridParser(
        gemini_api_key=settings.GEMINI_API_KEY,
        gemini_model=settings.GEMINI_MODEL,
    )
    logger.info(f"[Dependencies] HybridParser (Gemini-only) initialized")
    return parser


@lru_cache()
def get_apollo_client() -> ApolloClient:
    """
    Get or create ApolloClient instance (singleton).

    Returns:
        ApolloClient instance
    """
    settings = get_settings()
    client = ApolloClient(
        api_key=settings.APOLLO_API_KEY,
        rate_limit=settings.APOLLO_RATE_LIMIT,
        rate_period=settings.APOLLO_RATE_PERIOD,
    )
    logger.info(f"[Dependencies] ApolloClient initialized")
    return client


@lru_cache()
def get_gemini_client() -> GeminiClient:
    """
    Get or create GeminiClient instance (singleton).

    Returns:
        GeminiClient instance (always available since we have GEMINI_API_KEY)
    """
    client = GeminiClient()
    logger.info(f"[Dependencies] GeminiClient initialized")
    return client


@lru_cache()
def get_enrichment_service() -> EnrichmentService:
    """
    Get or create EnrichmentService instance (singleton).

    Returns:
        EnrichmentService instance with Apollo (primary) and Gemini AI (fallback)
    """
    apollo_client = get_apollo_client()
    gemini_client = get_gemini_client()

    service = EnrichmentService(
        apollo_client=apollo_client,
        gemini_client=gemini_client,
        max_concurrent=5
    )

    logger.info(f"[Dependencies] EnrichmentService initialized with sources: apollo, gemini")
    return service


@lru_cache()
def get_email_sender() -> EmailSender:
    """
    Get or create EmailSender instance (singleton).

    Returns:
        EmailSender instance
    """
    settings = get_settings()
    sender = EmailSender(
        gmail_user=settings.GMAIL_USER,
        gmail_password=settings.GMAIL_APP_PASSWORD,
        smtp_server=settings.SMTP_SERVER,
        smtp_port=settings.SMTP_PORT,
        timeout=settings.EMAIL_TIMEOUT,
    )
    logger.info(f"[Dependencies] EmailSender initialized for {settings.GMAIL_USER}")
    return sender


@lru_cache()
def get_orchestrator() -> OrchestratorService:
    """
    Get or create OrchestratorService instance (singleton).

    Returns:
        OrchestratorService instance
    """
    orchestrator = OrchestratorService(
        scraper=get_hybrid_scraper(),
        parser=get_hybrid_parser(),
        enrichment_service=get_enrichment_service(),
        email_sender=get_email_sender(),
    )
    logger.info(f"[Dependencies] OrchestratorService initialized")
    return orchestrator
