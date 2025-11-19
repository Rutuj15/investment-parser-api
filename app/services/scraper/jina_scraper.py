"""
Jina Reader API scraper implementation

Uses Jina Reader API (r.jina.ai) to convert web pages to clean markdown.
This is the preferred scraping method due to its reliability and simplicity.
"""
import httpx
import asyncio
from typing import Optional
from app.services.scraper.base import BaseScraper
from app.models.domain import ArticleContent, ScrapingMethod
from app.utils.exceptions import JinaScraperError, ScraperTimeoutError
from app.utils.retry import retry
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_article_text

logger = get_logger(__name__)


class JinaScraper(BaseScraper):
    """
    Scraper that uses Jina Reader API to extract article content.

    Jina Reader converts any URL to clean, LLM-friendly markdown by:
    1. Fetching the page with headless browser
    2. Extracting main content using Mozilla's Readability
    3. Converting to markdown

    Advantages:
    - No anti-scraping issues
    - Handles JavaScript rendering
    - Returns clean markdown
    - No maintenance needed for selectors

    API: https://r.jina.ai/{url}
    """

    JINA_BASE_URL = "https://r.jina.ai/"
    PRIORITY = 20  # Second priority (fallback after Trafilatura)

    def __init__(self, timeout: int = 30):
        """
        Initialize Jina scraper.

        Args:
            timeout: Request timeout in seconds
        """
        super().__init__(timeout)
        self.client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "InvestmentParser/1.0",
                "Accept": "text/plain, text/markdown",
            },
        )

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.client.aclose()

    @retry(max_attempts=3, backoff=2.0, exceptions=(httpx.TimeoutException, httpx.HTTPError))
    async def scrape(self, url: str) -> ArticleContent:
        """
        Scrape article using Jina Reader API.

        Args:
            url: Article URL to scrape

        Returns:
            ArticleContent with scraped data

        Raises:
            JinaScraperError: If scraping fails
            ScraperTimeoutError: If request times out
        """
        logger.info(f"[JinaScraper] Scraping: {url}")

        try:
            # Construct Jina Reader URL
            jina_url = f"{self.JINA_BASE_URL}{url}"

            # Make request
            response = await self.client.get(jina_url)

            # Check response status
            if response.status_code != 200:
                raise JinaScraperError(
                    f"Jina API returned status {response.status_code}",
                    details={"url": url, "status_code": response.status_code},
                )

            # Get markdown content
            markdown_content = response.text

            # Validate content
            if not markdown_content or len(markdown_content.strip()) < 100:
                raise JinaScraperError(
                    "Jina returned insufficient content",
                    details={"url": url, "content_length": len(markdown_content)},
                )

            # Clean the article text (remove navigation, footer, ads, etc.)
            cleaned_content = clean_article_text(markdown_content)

            # Extract title (first h1 or first line)
            title = self._extract_title(cleaned_content)

            # Extract metadata from markdown
            metadata = self._extract_metadata(cleaned_content)

            # Create ArticleContent
            article = ArticleContent(
                url=url,
                title=title or "Untitled Article",
                text=cleaned_content,  # Use cleaned text
                method=ScrapingMethod.JINA,
                author=metadata.get("author"),
                published_date=metadata.get("date"),
                summary=self._extract_summary(cleaned_content),
                metadata=metadata,
            )

            logger.info(
                f"[JinaScraper] Successfully scraped {len(cleaned_content)} chars (cleaned from {len(markdown_content)})",
                extra={
                    "url": url,
                    "title": article.title,
                    "word_count": article.get_word_count(),
                    "cleaned_ratio": f"{len(cleaned_content)/len(markdown_content):.1%}" if markdown_content else "0%",
                },
            )

            return article

        except httpx.TimeoutException as e:
            logger.error(f"[JinaScraper] Timeout: {url}")
            raise ScraperTimeoutError(
                f"Jina request timed out after {self.timeout}s",
                details={"url": url, "timeout": self.timeout},
            ) from e

        except httpx.HTTPError as e:
            logger.error(f"[JinaScraper] HTTP error: {e}")
            raise JinaScraperError(
                f"Jina HTTP error: {str(e)}",
                details={"url": url, "error": str(e)},
            ) from e

        except JinaScraperError:
            raise  # Re-raise our custom errors

        except Exception as e:
            logger.error(f"[JinaScraper] Unexpected error: {e}", exc_info=True)
            raise JinaScraperError(
                f"Jina scraping failed: {str(e)}",
                details={"url": url, "error": str(e)},
            ) from e

    def is_available(self) -> bool:
        """
        Check if Jina scraper is available.

        Jina Reader API is a public service, so always available.

        Returns:
            True (always available)
        """
        return True

    def get_priority(self) -> int:
        """
        Get scraper priority.

        Returns:
            10 (highest priority)
        """
        return self.PRIORITY

    def _extract_title(self, markdown: str) -> Optional[str]:
        """
        Extract title from markdown content.

        Looks for first # heading or first non-empty line.

        Args:
            markdown: Markdown content

        Returns:
            Extracted title or None
        """
        lines = markdown.split("\n")

        for line in lines:
            line = line.strip()

            # Look for # heading
            if line.startswith("# "):
                return line[2:].strip()

            # Or any non-empty line
            if line and not line.startswith("#") and len(line) > 10:
                return line[:200]  # First 200 chars

        return None

    def _extract_summary(self, markdown: str, max_length: int = 300) -> Optional[str]:
        """
        Extract summary from markdown.

        Takes the first paragraph after the title.

        Args:
            markdown: Markdown content
            max_length: Maximum summary length

        Returns:
            Summary text or None
        """
        lines = markdown.split("\n")
        summary_lines = []

        skip_first_heading = False

        for line in lines:
            line = line.strip()

            # Skip first heading
            if line.startswith("#"):
                skip_first_heading = True
                continue

            # Collect non-empty lines after heading
            if skip_first_heading and line and not line.startswith("#"):
                summary_lines.append(line)

                # Stop if we have enough
                if len(" ".join(summary_lines)) >= max_length:
                    break

        summary = " ".join(summary_lines)

        if len(summary) > max_length:
            summary = summary[:max_length] + "..."

        return summary if summary else None

    def _extract_metadata(self, markdown: str) -> dict:
        """
        Extract metadata from markdown if available.

        Args:
            markdown: Markdown content

        Returns:
            Dictionary of metadata
        """
        metadata = {}

        # Look for common metadata patterns
        lines = markdown.split("\n")[:50]  # Check first 50 lines

        for line in lines:
            line_lower = line.lower()

            # Author
            if "by " in line_lower or "author:" in line_lower:
                # Extract author name
                if "by " in line_lower:
                    author = line.split("by ", 1)[-1].split("\n")[0].strip()
                    metadata["author"] = author[:100]

            # Date patterns
            if any(month in line_lower for month in [
                "january", "february", "march", "april", "may", "june",
                "july", "august", "september", "october", "november", "december"
            ]):
                metadata["date"] = line.strip()[:100]

        return metadata

    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()

    def __del__(self):
        """Cleanup on deletion"""
        try:
            if hasattr(self, "client"):
                # Try to close client if event loop is running
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.client.aclose())
        except Exception:
            pass  # Ignore cleanup errors
