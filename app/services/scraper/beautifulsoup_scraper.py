"""
BeautifulSoup scraper implementation with TechCrunch-specific selectors

This is a fallback scraper that uses CSS selectors specific to TechCrunch's
WordPress structure. It should only be used when other methods fail.
"""
import httpx
import asyncio
from bs4 import BeautifulSoup
from typing import Optional
from app.services.scraper.base import BaseScraper
from app.models.domain import ArticleContent, ScrapingMethod
from app.utils.exceptions import BeautifulSoupError, ScraperTimeoutError, ArticleNotFoundError
from app.utils.retry import retry
from app.utils.logger import get_logger
from app.utils.text_cleaner import clean_article_text

logger = get_logger(__name__)


class BeautifulSoupScraper(BaseScraper):
    """
    Scraper using BeautifulSoup with TechCrunch-specific selectors.

    This is a fallback scraper that uses CSS selectors specific to
    TechCrunch's current (2024) WordPress structure. It may break if
    TechCrunch redesigns their site.

    Advantages:
    - Self-hosted (no external API)
    - Fast when selectors work
    - Direct control over extraction

    Disadvantages:
    - Fragile (breaks with site redesigns)
    - TechCrunch-specific (not portable)
    - Manual selector maintenance required
    - May miss content in complex layouts
    """

    PRIORITY = 30  # Lowest priority (last resort)

    # TechCrunch 2024 WordPress selectors
    SELECTORS = {
        "title": [
            ("h1", {"class": "wp-block-post-title"}),
            ("h1", {"class": "article__title"}),
            ("h1", {}),  # Any h1 as fallback
        ],
        "author": [
            ("div", {"class": "wp-block-tc23-author-card-name"}),
            ("span", {"class": "article__byline"}),
            ("a", {"rel": "author"}),
        ],
        "date": [
            ("time", {"class": "wp-block-tc23-post-time-ago"}),
            ("time", {}),  # Any time element
        ],
        "content": [
            ("div", {"class": "wp-block-post-content"}),
            ("div", {"class": "article-content"}),
            ("article", {}),
        ],
    }

    def __init__(self, timeout: int = 30):
        """
        Initialize BeautifulSoup scraper.

        Args:
            timeout: Request timeout in seconds
        """
        super().__init__(timeout)
        self.client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "gzip, deflate, br",
                "DNT": "1",
                "Connection": "keep-alive",
                "Upgrade-Insecure-Requests": "1",
            }
        )

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.client.aclose()

    @retry(max_attempts=2, backoff=2.0, exceptions=(httpx.TimeoutException,))
    async def scrape(self, url: str) -> ArticleContent:
        """
        Scrape article using BeautifulSoup with TechCrunch selectors.

        Args:
            url: Article URL to scrape

        Returns:
            ArticleContent with scraped data

        Raises:
            BeautifulSoupError: If scraping fails
            ArticleNotFoundError: If article not found (404)
            ScraperTimeoutError: If request times out
        """
        logger.info(f"[BeautifulSoupScraper] Scraping: {url}")

        try:
            # Fetch HTML
            response = await self.client.get(url)

            # Check status
            if response.status_code == 404:
                raise ArticleNotFoundError(
                    "Article not found (404)",
                    details={"url": url}
                )

            if response.status_code != 200:
                raise BeautifulSoupError(
                    f"HTTP {response.status_code}",
                    details={"url": url, "status_code": response.status_code}
                )

            # Parse HTML
            soup = BeautifulSoup(response.content, "lxml")

            # Extract fields using selectors
            title = self._extract_with_selectors(soup, "title")
            author = self._extract_with_selectors(soup, "author")
            date = self._extract_date(soup)
            content_text = self._extract_content(soup)

            # Clean the text (remove navigation, footer, ads, etc.)
            cleaned_text = clean_article_text(content_text)

            # Validate content
            if not cleaned_text or len(cleaned_text.strip()) < 100:
                raise BeautifulSoupError(
                    "Extracted content too short or empty after cleaning",
                    details={"url": url, "content_length": len(cleaned_text) if cleaned_text else 0}
                )

            # Create ArticleContent
            article = ArticleContent(
                url=url,
                title=title or self._extract_title_from_url(url),
                author=author,
                published_date=date,
                text=cleaned_text,  # Use cleaned text
                summary=self._extract_summary(cleaned_text),
                method=ScrapingMethod.BEAUTIFULSOUP,
                raw_html=str(soup)[:5000],  # Store first 5K chars
                metadata={
                    "charset": response.encoding,
                    "content_type": response.headers.get("content-type"),
                }
            )

            logger.info(
                f"[BeautifulSoupScraper] Successfully scraped {len(content_text)} chars",
                extra={
                    "url": url,
                    "title": article.title,
                    "word_count": article.get_word_count(),
                }
            )

            return article

        except httpx.TimeoutException as e:
            logger.error(f"[BeautifulSoupScraper] Timeout: {url}")
            raise ScraperTimeoutError(
                f"Request timed out after {self.timeout}s",
                details={"url": url, "timeout": self.timeout}
            ) from e

        except (BeautifulSoupError, ArticleNotFoundError):
            raise  # Re-raise our custom errors

        except Exception as e:
            logger.error(f"[BeautifulSoupScraper] Unexpected error: {e}", exc_info=True)
            raise BeautifulSoupError(
                f"BeautifulSoup scraping failed: {str(e)}",
                details={"url": url, "error": str(e)}
            ) from e

    def is_available(self) -> bool:
        """
        Check if BeautifulSoup is available.

        Returns:
            True if BeautifulSoup and dependencies are installed
        """
        try:
            from bs4 import BeautifulSoup
            import lxml
            return True
        except ImportError:
            logger.warning("[BeautifulSoupScraper] BeautifulSoup or lxml not installed")
            return False

    def get_priority(self) -> int:
        """
        Get scraper priority.

        Returns:
            30 (lowest priority - last resort)
        """
        return self.PRIORITY

    def supports_url(self, url: str) -> bool:
        """
        Check if scraper supports the URL.

        Only works with TechCrunch URLs.

        Args:
            url: URL to check

        Returns:
            True if URL is from TechCrunch
        """
        return "techcrunch.com" in url.lower()

    def _extract_with_selectors(self, soup: BeautifulSoup, field: str) -> Optional[str]:
        """
        Extract field using multiple selector attempts.

        Args:
            soup: BeautifulSoup object
            field: Field name (title, author, date, content)

        Returns:
            Extracted text or None
        """
        selectors = self.SELECTORS.get(field, [])

        for tag, attrs in selectors:
            element = soup.find(tag, attrs)
            if element:
                text = element.get_text(strip=True)
                if text:
                    return text

        return None

    def _extract_content(self, soup: BeautifulSoup) -> str:
        """
        Extract main article content.

        Args:
            soup: BeautifulSoup object

        Returns:
            Article content text
        """
        # Try content selectors
        for tag, attrs in self.SELECTORS["content"]:
            element = soup.find(tag, attrs)
            if element:
                # Get all paragraphs within content
                paragraphs = element.find_all("p")
                if paragraphs:
                    text = "\n\n".join(p.get_text(strip=True) for p in paragraphs)
                    if len(text) > 100:
                        return text

                # Fallback to all text in content div
                text = element.get_text(separator="\n", strip=True)
                if len(text) > 100:
                    return text

        # Last resort: get all paragraphs from page
        paragraphs = soup.find_all("p")
        text = "\n\n".join(p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 50)

        return text

    def _extract_date(self, soup: BeautifulSoup) -> Optional[str]:
        """
        Extract publication date.

        Args:
            soup: BeautifulSoup object

        Returns:
            Date string or None
        """
        # Try time element with datetime attribute
        time_elem = soup.find("time")
        if time_elem:
            # Try datetime attribute first
            datetime_attr = time_elem.get("datetime")
            if datetime_attr:
                return datetime_attr

            # Fallback to text content
            return time_elem.get_text(strip=True)

        # Try selectors
        return self._extract_with_selectors(soup, "date")

    def _extract_summary(self, text: str, max_length: int = 300) -> Optional[str]:
        """
        Extract summary from content.

        Args:
            text: Article content
            max_length: Maximum summary length

        Returns:
            Summary text
        """
        if not text:
            return None

        # Get first paragraph or first max_length chars
        paragraphs = text.split("\n\n")
        first_para = paragraphs[0] if paragraphs else text

        if len(first_para) > max_length:
            return first_para[:max_length] + "..."

        return first_para

    def _extract_title_from_url(self, url: str) -> str:
        """Extract title from URL slug"""
        try:
            slug = url.rstrip("/").split("/")[-1]
            title = slug.replace("-", " ").replace("_", " ").title()
            return title if title else "Untitled Article"
        except Exception:
            return "Untitled Article"

    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()

    def __del__(self):
        """Cleanup on deletion"""
        try:
            if hasattr(self, "client"):
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.client.aclose())
        except Exception:
            pass
