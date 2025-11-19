"""
Trafilatura scraper implementation

Uses Trafilatura library for intelligent article extraction.
Trafilatura is the best open-source article extraction library with
highest accuracy in benchmarks.
"""
import trafilatura
import asyncio
from typing import Optional
import json
from app.services.scraper.base import BaseScraper
from app.models.domain import ArticleContent, ScrapingMethod
from app.utils.exceptions import TrafilaturaError, ScraperTimeoutError
from app.utils.retry import retry
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_article_text
from app.utils.link_extractor import extract_company_domains

logger = get_logger(__name__)


class TrafilaturaScraper(BaseScraper):
    """
    Scraper using Trafilatura library for article extraction.

    Trafilatura is a Python library specifically designed for extracting
    text and metadata from web pages. It has the best accuracy among
    open-source article extraction tools.

    Advantages:
    - Self-hosted (no external API dependency)
    - Highest accuracy among open-source tools (F1 score: 0.937)
    - Extracts metadata (author, date, etc.)
    - Fast and reliable
    - Works across different site structures

    Disadvantages:
    - May face rate limiting on some sites
    - Requires user-agent rotation for high volume
    """

    PRIORITY = 10  # Highest priority (best for article extraction)

    def __init__(self, timeout: int = 30):
        """
        Initialize Trafilatura scraper.

        Args:
            timeout: Request timeout in seconds
        """
        super().__init__(timeout)

    @retry(max_attempts=3, backoff=2.0, exceptions=(Exception,))
    async def scrape(self, url: str) -> ArticleContent:
        """
        Scrape article using Trafilatura.

        Args:
            url: Article URL to scrape

        Returns:
            ArticleContent with scraped data

        Raises:
            TrafilaturaError: If scraping fails
            ScraperTimeoutError: If request times out
        """
        logger.info(f"[TrafilaturaScraper] Scraping: {url}")

        try:
            # Fetch URL (run in thread pool since trafilatura is synchronous)
            downloaded = await asyncio.to_thread(
                trafilatura.fetch_url,
                url
            )

            if not downloaded:
                raise TrafilaturaError(
                    "Failed to download URL",
                    details={"url": url}
                )

            # Extract with metadata (run in thread pool)
            extracted = await asyncio.to_thread(
                trafilatura.extract,
                downloaded,
                output_format="json",
                with_metadata=True,
                include_comments=False,
                include_tables=True,
                include_links=False,
                url=url  # Passing URL improves date extraction
            )

            if not extracted:
                raise TrafilaturaError(
                    "Failed to extract content from HTML",
                    details={"url": url}
                )

            # Parse JSON result
            try:
                data = json.loads(extracted)
            except json.JSONDecodeError as e:
                # If JSON parsing fails, treat extracted as plain text
                logger.warning(f"[TrafilaturaScraper] JSON parse failed, using as text: {e}")
                data = {"text": extracted}

            # Extract fields
            text = data.get("text", "")
            title = data.get("title")
            author = data.get("author")
            date = data.get("date")
            description = data.get("description")

            # Clean the text (remove navigation, footer, ads, etc.)
            cleaned_text = clean_article_text(text)

            # Extract company domains from HTML (for Apollo enrichment)
            company_links = extract_company_domains(html=downloaded)

            if company_links:
                logger.info(
                    f"[TrafilaturaScraper] Extracted {len(company_links)} company domains",
                    extra={"company_links": company_links}
                )
            else:
                logger.warning("[TrafilaturaScraper] No company domains extracted from HTML")

            # Validate content
            if not cleaned_text or len(cleaned_text.strip()) < 100:
                raise TrafilaturaError(
                    "Extracted content too short after cleaning",
                    details={"url": url, "content_length": len(cleaned_text)}
                )

            # Create ArticleContent
            article = ArticleContent(
                url=url,
                title=title or self._extract_title_from_url(url),
                author=author,
                published_date=date,
                text=cleaned_text,  # Use cleaned text
                summary=description,
                method=ScrapingMethod.TRAFILATURA,
                raw_html=downloaded[:5000] if downloaded else None,  # Store first 5K chars
                metadata={
                    "hostname": data.get("hostname"),
                    "sitename": data.get("sitename"),
                    "categories": data.get("categories"),
                    "tags": data.get("tags"),
                    "language": data.get("language"),
                    "company_links": company_links,  # Add extracted company domains
                }
            )

            logger.info(
                f"[TrafilaturaScraper] Successfully scraped {len(cleaned_text)} chars (cleaned from {len(text)})",
                extra={
                    "url": url,
                    "title": article.title,
                    "word_count": article.get_word_count(),
                    "has_author": bool(author),
                    "has_date": bool(date),
                }
            )

            return article

        except asyncio.TimeoutError as e:
            logger.error(f"[TrafilaturaScraper] Timeout: {url}")
            raise ScraperTimeoutError(
                f"Trafilatura request timed out after {self.timeout}s",
                details={"url": url, "timeout": self.timeout}
            ) from e

        except TrafilaturaError:
            raise  # Re-raise our custom errors

        except Exception as e:
            logger.error(f"[TrafilaturaScraper] Unexpected error: {e}", exc_info=True)
            raise TrafilaturaError(
                f"Trafilatura scraping failed: {str(e)}",
                details={"url": url, "error": str(e)}
            ) from e

    def is_available(self) -> bool:
        """
        Check if Trafilatura is available.

        Returns:
            True if trafilatura is installed
        """
        try:
            import trafilatura
            return True
        except ImportError:
            logger.warning("[TrafilaturaScraper] Trafilatura not installed")
            return False

    def get_priority(self) -> int:
        """
        Get scraper priority.

        Returns:
            20 (second priority after Jina)
        """
        return self.PRIORITY

    def _extract_title_from_url(self, url: str) -> str:
        """
        Extract title from URL slug as fallback.

        Args:
            url: Article URL

        Returns:
            Title extracted from URL
        """
        try:
            # Get last part of path
            slug = url.rstrip("/").split("/")[-1]

            # Replace hyphens with spaces and title case
            title = slug.replace("-", " ").replace("_", " ").title()

            # Remove trailing numbers (like "123")
            import re
            title = re.sub(r'\d+$', '', title).strip()

            return title if title else "Untitled Article"

        except Exception:
            return "Untitled Article"
