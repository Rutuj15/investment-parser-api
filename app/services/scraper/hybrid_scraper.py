"""
Hybrid scraper orchestrator

Coordinates multiple scraping strategies with intelligent fallback logic.
Tries scrapers in priority order until one succeeds.
"""
from typing import List, Optional
from app.services.scraper.base import BaseScraper
from app.services.scraper.jina_scraper import JinaScraper
from app.services.scraper.trafilatura_scraper import TrafilaturaScraper
from app.services.scraper.beautifulsoup_scraper import BeautifulSoupScraper
from app.models.domain import ArticleContent
from app.utils.exceptions import ScraperError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class HybridScraper:
    """
    Hybrid scraper that tries multiple scraping strategies.

    Strategy:
    1. Try Jina Reader API (fastest, most reliable, handles anti-scraping)
    2. Try Trafilatura (self-hosted, accurate, no external dependency)
    3. Try BeautifulSoup (last resort, TechCrunch-specific selectors)

    Each scraper is tried in priority order. If one fails, the next is attempted.
    This provides maximum reliability while optimizing for speed and accuracy.
    """

    def __init__(self, timeout: int = 30):
        """
        Initialize hybrid scraper with all available strategies.

        Args:
            timeout: Request timeout in seconds for all scrapers
        """
        self.timeout = timeout

        # Initialize all scrapers
        self.scrapers: List[BaseScraper] = []

        # Add scrapers in priority order
        scrapers_to_init = [
            JinaScraper,
            TrafilaturaScraper,
            BeautifulSoupScraper,
        ]

        for scraper_class in scrapers_to_init:
            try:
                scraper = scraper_class(timeout=timeout)

                # Only add if available
                if scraper.is_available():
                    self.scrapers.append(scraper)
                    logger.info(
                        f"[HybridScraper] {scraper.name} initialized (priority: {scraper.get_priority()})"
                    )
                else:
                    logger.warning(
                        f"[HybridScraper] {scraper.name} not available, skipping"
                    )

            except Exception as e:
                logger.error(
                    f"[HybridScraper] Failed to initialize {scraper_class.__name__}: {e}"
                )

        # Sort by priority (lower number = higher priority)
        self.scrapers.sort(key=lambda s: s.get_priority())

        if not self.scrapers:
            raise RuntimeError("No scrapers available! Check dependencies.")

        logger.info(
            f"[HybridScraper] Initialized with {len(self.scrapers)} scraper(s): "
            + ", ".join(s.name for s in self.scrapers)
        )

    async def scrape(self, url: str) -> ArticleContent:
        """
        Scrape article using hybrid strategy.

        Tries each scraper in priority order until one succeeds.

        Args:
            url: Article URL to scrape

        Returns:
            ArticleContent from first successful scraper

        Raises:
            ScraperError: If all scrapers fail
        """
        logger.info(
            f"[HybridScraper] Starting hybrid scrape: {url}",
            extra={"url": url, "scraper_count": len(self.scrapers)},
        )

        errors = []
        last_exception = None

        for scraper in self.scrapers:
            # Check if scraper supports this URL
            if not scraper.supports_url(url):
                logger.debug(
                    f"[HybridScraper] {scraper.name} doesn't support URL, skipping"
                )
                continue

            try:
                logger.info(
                    f"[HybridScraper] Attempting {scraper.name}...",
                    extra={"url": url, "scraper": scraper.name},
                )

                # Try scraping
                article = await scraper.scrape(url)

                # Validate result
                if not article or not article.text:
                    raise ScraperError(f"{scraper.name} returned empty content")

                if len(article.text.strip()) < 100:
                    raise ScraperError(
                        f"{scraper.name} returned insufficient content "
                        f"({len(article.text)} chars)"
                    )

                # Success!
                logger.info(
                    f"[HybridScraper] ✅ Success with {scraper.name}",
                    extra={
                        "url": url,
                        "scraper": scraper.name,
                        "method": article.method,
                        "word_count": article.get_word_count(),
                        "title": article.title,
                    },
                )

                return article

            except Exception as e:
                error_msg = f"{scraper.name}: {str(e)}"
                errors.append(error_msg)
                last_exception = e

                logger.warning(
                    f"[HybridScraper] ❌ {scraper.name} failed: {e}",
                    extra={"url": url, "scraper": scraper.name, "error": str(e)},
                )

                # Continue to next scraper
                continue

        # All scrapers failed
        logger.error(
            f"[HybridScraper] All {len(self.scrapers)} scraper(s) failed for {url}",
            extra={
                "url": url,
                "errors": errors,
                "scraper_count": len(self.scrapers),
            },
        )

        raise ScraperError(
            f"All scraping strategies failed for {url}. Errors: {'; '.join(errors)}",
            details={
                "url": url,
                "errors": errors,
                "scrapers_tried": [s.name for s in self.scrapers],
            },
        ) from last_exception

    def get_available_scrapers(self) -> List[str]:
        """
        Get list of available scraper names.

        Returns:
            List of scraper names in priority order
        """
        return [scraper.name for scraper in self.scrapers]

    def get_scraper_count(self) -> int:
        """
        Get number of available scrapers.

        Returns:
            Number of scrapers
        """
        return len(self.scrapers)

    async def test_scraper(self, scraper_name: str, url: str) -> ArticleContent:
        """
        Test a specific scraper directly.

        Useful for debugging and testing individual scrapers.

        Args:
            scraper_name: Name of scraper to test
            url: URL to scrape

        Returns:
            ArticleContent from specified scraper

        Raises:
            ValueError: If scraper not found
            ScraperError: If scraping fails
        """
        for scraper in self.scrapers:
            if scraper.name.lower() == scraper_name.lower():
                logger.info(f"[HybridScraper] Testing {scraper.name} on {url}")
                return await scraper.scrape(url)

        raise ValueError(
            f"Scraper '{scraper_name}' not found. Available: {self.get_available_scrapers()}"
        )

    async def scrape_with_preference(
        self, url: str, preferred_scraper: Optional[str] = None
    ) -> ArticleContent:
        """
        Scrape with a preferred scraper, falling back to others if it fails.

        Args:
            url: URL to scrape
            preferred_scraper: Name of preferred scraper (tries this first)

        Returns:
            ArticleContent

        Raises:
            ScraperError: If all scrapers fail
        """
        if not preferred_scraper:
            return await self.scrape(url)

        # Try preferred scraper first
        for scraper in self.scrapers:
            if scraper.name.lower() == preferred_scraper.lower():
                try:
                    logger.info(
                        f"[HybridScraper] Trying preferred scraper: {scraper.name}"
                    )
                    return await scraper.scrape(url)
                except Exception as e:
                    logger.warning(
                        f"[HybridScraper] Preferred scraper {scraper.name} failed: {e}"
                    )
                    # Fall through to normal hybrid scraping
                    break

        # Preferred scraper failed or not found, use normal hybrid strategy
        logger.info("[HybridScraper] Falling back to normal hybrid scraping")
        return await self.scrape(url)

    def __repr__(self) -> str:
        """Developer representation"""
        scrapers_str = ", ".join(f"{s.name}({s.get_priority()})" for s in self.scrapers)
        return f"HybridScraper(scrapers=[{scrapers_str}])"
