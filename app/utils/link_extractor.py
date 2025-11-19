"""
Link extraction utilities for extracting company domains from article HTML

Extracts hyperlinks from article content to find company websites,
which can be used for more accurate enrichment via Apollo API.
"""
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
from bs4 import BeautifulSoup


class LinkExtractor:
    """
    Extracts and maps company names to domains from article HTML.

    TechCrunch and similar sites often hyperlink company names to their websites.
    This extractor finds those links and creates a name->domain mapping.
    """

    # Domains to ignore (not company websites)
    IGNORE_DOMAINS = {
        'techcrunch.com', 'www.techcrunch.com',
        'twitter.com', 'x.com', 'www.twitter.com',
        'linkedin.com', 'www.linkedin.com',
        'facebook.com', 'www.facebook.com',
        'instagram.com', 'www.instagram.com',
        'youtube.com', 'www.youtube.com',
        'reddit.com', 'www.reddit.com',
        'github.com', 'www.github.com',
        'medium.com', 'www.medium.com',
        'crunchbase.com', 'www.crunchbase.com',
        't.co', 'bit.ly', 'ow.ly',  # URL shorteners
    }

    @classmethod
    def extract_links_from_html(cls, html: str) -> Dict[str, str]:
        """
        Extract company name -> domain mapping from HTML.

        Args:
            html: Raw HTML content

        Returns:
            Dictionary mapping company names to domains
            Example: {"Peec AI": "peec.ai", "Riverside": "riverside.fm"}
        """
        from app.utils.logger import get_logger
        logger = get_logger(__name__)

        if not html:
            logger.warning("[LinkExtractor] No HTML provided")
            return {}

        soup = BeautifulSoup(html, 'lxml')
        company_links = {}

        # Find all links in article content
        # Focus on links within article/main content
        article_content = soup.find('article') or soup.find('main') or soup

        if not article_content:
            logger.warning("[LinkExtractor] No article/main content found in HTML")
            return {}

        links = article_content.find_all('a', href=True)
        logger.info(f"[LinkExtractor] Found {len(links)} total links in HTML")

        processed_count = 0
        ignored_count = 0

        for link in links:
            href = link.get('href', '').strip()
            text = link.get_text().strip()

            if not href or not text:
                continue

            processed_count += 1

            # Extract domain from URL
            domain = cls._extract_domain(href)

            if not domain:
                continue

            # Skip ignored domains
            if domain.lower() in cls.IGNORE_DOMAINS:
                ignored_count += 1
                continue

            # Skip if link text looks like navigation/UI text
            if cls._is_navigation_text(text):
                ignored_count += 1
                continue

            # Skip very long text (likely not a company name)
            if len(text) > 50:
                ignored_count += 1
                continue

            # Store mapping (company name -> domain)
            company_links[text] = domain
            logger.debug(f"[LinkExtractor] Extracted: '{text}' -> '{domain}'")

        logger.info(
            f"[LinkExtractor] Extracted {len(company_links)} company links "
            f"(processed: {processed_count}, ignored: {ignored_count})"
        )

        if company_links:
            logger.info(f"[LinkExtractor] Company mappings: {company_links}")

        return company_links

    @classmethod
    def extract_links_from_markdown(cls, markdown: str) -> Dict[str, str]:
        """
        Extract company name -> domain mapping from Markdown.

        Args:
            markdown: Markdown content with links

        Returns:
            Dictionary mapping company names to domains
        """
        if not markdown:
            return {}

        company_links = {}

        # Regex to match markdown links: [text](url)
        link_pattern = r'\[([^\]]+)\]\(([^\)]+)\)'
        matches = re.findall(link_pattern, markdown)

        for text, url in matches:
            text = text.strip()
            url = url.strip()

            if not text or not url:
                continue

            # Extract domain
            domain = cls._extract_domain(url)

            if not domain:
                continue

            # Skip ignored domains
            if domain.lower() in cls.IGNORE_DOMAINS:
                continue

            # Skip navigation text
            if cls._is_navigation_text(text):
                continue

            # Skip very long text
            if len(text) > 50:
                continue

            company_links[text] = domain

        return company_links

    @classmethod
    def _extract_domain(cls, url: str) -> Optional[str]:
        """
        Extract clean domain from URL.

        Args:
            url: Full URL

        Returns:
            Clean domain (e.g., "peec.ai", "riverside.fm")
        """
        try:
            parsed = urlparse(url)
            domain = parsed.netloc or parsed.path

            # Remove www. prefix
            if domain.startswith('www.'):
                domain = domain[4:]

            # Remove port if present
            if ':' in domain:
                domain = domain.split(':')[0]

            return domain.lower() if domain else None

        except Exception:
            return None

    @classmethod
    def _is_navigation_text(cls, text: str) -> bool:
        """
        Check if text looks like navigation/UI text rather than company name.

        Args:
            text: Link text

        Returns:
            True if likely navigation text
        """
        nav_keywords = [
            'click here', 'read more', 'learn more', 'sign up',
            'subscribe', 'login', 'register', 'home', 'about',
            'contact', 'privacy', 'terms', 'cookie', 'here',
            'this', 'next', 'previous', 'share', 'tweet',
        ]

        text_lower = text.lower()

        return any(keyword in text_lower for keyword in nav_keywords)

    @classmethod
    def find_domain_for_company(
        cls,
        company_name: str,
        link_mapping: Dict[str, str]
    ) -> Optional[str]:
        """
        Find domain for a company name using fuzzy matching.

        Args:
            company_name: Company name to find domain for
            link_mapping: Mapping of text -> domains from article

        Returns:
            Domain if found, None otherwise
        """
        from app.utils.logger import get_logger
        logger = get_logger(__name__)

        # Exact match
        if company_name in link_mapping:
            domain = link_mapping[company_name]
            logger.info(f"[LinkExtractor] Exact match: '{company_name}' -> '{domain}'")
            return domain

        # Case-insensitive match
        for link_text, domain in link_mapping.items():
            if link_text.lower() == company_name.lower():
                logger.info(f"[LinkExtractor] Case-insensitive match: '{company_name}' -> '{domain}' (from '{link_text}')")
                return domain

        # Partial match (company name is substring of link text or vice versa)
        company_lower = company_name.lower()
        for link_text, domain in link_mapping.items():
            link_lower = link_text.lower()

            # Check if one contains the other
            if company_lower in link_lower or link_lower in company_lower:
                # Verify it's a reasonable match (not too different in length)
                len_diff = abs(len(company_lower) - len(link_lower))
                if len_diff < 10:  # Allow some difference for " Inc.", " Ltd.", etc.
                    logger.info(f"[LinkExtractor] Partial match: '{company_name}' -> '{domain}' (from '{link_text}')")
                    return domain

        logger.debug(f"[LinkExtractor] No match found for: '{company_name}'")
        return None


def extract_company_domains(html: str = None, markdown: str = None) -> Dict[str, str]:
    """
    Convenience function to extract company domains from HTML or Markdown.

    Args:
        html: HTML content (optional)
        markdown: Markdown content (optional)

    Returns:
        Dictionary mapping company names to domains
    """
    links = {}

    if html:
        links.update(LinkExtractor.extract_links_from_html(html))

    if markdown:
        links.update(LinkExtractor.extract_links_from_markdown(markdown))

    return links
