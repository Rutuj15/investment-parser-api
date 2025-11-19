"""
Domain finder using web search

Finds company domains by searching the web when they're not available
from article hyperlinks.
"""
import re
import asyncio
from typing import Optional
from urllib.parse import urlparse
from app.utils.logger import get_logger

logger = get_logger(__name__)


class DomainFinder:
    """
    Finds company domains using web search.

    Used as fallback when domains aren't extracted from article links.
    """

    # Domains to ignore (not company websites)
    IGNORE_DOMAINS = {
        'wikipedia.org', 'www.wikipedia.org',
        'linkedin.com', 'www.linkedin.com',
        'twitter.com', 'x.com', 'www.twitter.com',
        'facebook.com', 'www.facebook.com',
        'instagram.com', 'www.instagram.com',
        'youtube.com', 'www.youtube.com',
        'crunchbase.com', 'www.crunchbase.com',
        'bloomberg.com', 'www.bloomberg.com',
        'forbes.com', 'www.forbes.com',
        'techcrunch.com', 'www.techcrunch.com',
        'reuters.com', 'www.reuters.com',
        'ft.com', 'www.ft.com',
    }

    @classmethod
    async def find_domain(cls, company_name: str) -> Optional[str]:
        """
        Find company domain using web search.

        Args:
            company_name: Company name to search for

        Returns:
            Domain if found, None otherwise
        """
        try:
            from app.utils.web_search import search_company_website

            logger.info(f"[DomainFinder] Searching for domain: {company_name}")

            # Search for company website
            domain = await search_company_website(company_name)

            if domain:
                logger.info(f"[DomainFinder] Found domain: {company_name} -> {domain}")
                return domain
            else:
                logger.debug(f"[DomainFinder] No domain found for: {company_name}")
                return None

        except Exception as e:
            logger.warning(f"[DomainFinder] Search failed for {company_name}: {e}")
            return None

    @classmethod
    def extract_domain(cls, url: str) -> Optional[str]:
        """
        Extract clean domain from URL.

        Args:
            url: Full URL

        Returns:
            Clean domain
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc or parsed.path

            # Remove www. prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            # Remove port
            if ':' in domain:
                domain = domain.split(':')[0]

            return domain.lower() if domain else None

        except Exception:
            return None

    @classmethod
    def is_valid_company_domain(cls, domain: str) -> bool:
        """
        Check if domain looks like a valid company website.

        Args:
            domain: Domain to check

        Returns:
            True if likely a company domain
        """
        if not domain:
            return False

        domain_lower = domain.lower()

        # Ignore known non-company domains
        if domain_lower in cls.IGNORE_DOMAINS:
            return False

        # Must have a TLD
        if '.' not in domain:
            return False

        # Ignore very short domains (likely generic)
        if len(domain) < 4:
            return False

        return True
