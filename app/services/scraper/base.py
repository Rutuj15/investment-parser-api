"""
Base scraper interface for all scraping implementations

Defines the abstract interface that all scrapers must implement,
ensuring consistent behavior across different scraping strategies.
"""
from abc import ABC, abstractmethod
from typing import Optional
from app.models.domain import ArticleContent


class BaseScraper(ABC):
    """
    Abstract base class for all scrapers.

    All scraper implementations must inherit from this class and
    implement the required methods.
    """

    def __init__(self, timeout: int = 30):
        """
        Initialize base scraper.

        Args:
            timeout: Request timeout in seconds
        """
        self.timeout = timeout
        self.name = self.__class__.__name__

    @abstractmethod
    async def scrape(self, url: str) -> ArticleContent:
        """
        Scrape article content from URL.

        Args:
            url: URL of article to scrape

        Returns:
            ArticleContent object with scraped data

        Raises:
            ScraperError: If scraping fails
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """
        Check if scraper is available and properly configured.

        Returns:
            True if scraper can be used, False otherwise
        """
        pass

    def get_priority(self) -> int:
        """
        Get scraper priority (lower number = higher priority).

        Override this in subclasses to control scraping order.
        Default priority is 50.

        Returns:
            Priority number (0-100)
        """
        return 50

    def supports_url(self, url: str) -> bool:
        """
        Check if scraper supports the given URL.

        Override this for scrapers that only work with specific domains.

        Args:
            url: URL to check

        Returns:
            True if scraper can handle this URL
        """
        return True

    def __str__(self) -> str:
        """String representation of scraper"""
        return self.name

    def __repr__(self) -> str:
        """Developer representation of scraper"""
        return f"{self.name}(timeout={self.timeout})"
