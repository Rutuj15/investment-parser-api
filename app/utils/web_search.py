"""
Web search utilities for finding company information

Uses Gemini with Google Search grounding to find company websites.
"""
import re
from typing import Optional
from urllib.parse import urlparse
from app.utils.logger import get_logger
from app.config import settings

logger = get_logger(__name__)


async def search_company_website(company_name: str) -> Optional[str]:
    """
    Search for a company's official website using Gemini with Google Search.

    Args:
        company_name: Company name to search for

    Returns:
        Domain if found, None otherwise
    """
    try:
        import google.generativeai as genai

        logger.debug(f"[WebSearch] Searching via Gemini: {company_name}")

        # Configure Gemini
        genai.configure(api_key=settings.GEMINI_API_KEY)

        # Use Gemini (Note: Google Search grounding not available for gemini-2.5-flash)
        # Gemini can still use its knowledge cutoff to find well-known companies
        model = genai.GenerativeModel(model_name=settings.GEMINI_MODEL)

        # Ask Gemini to find the official website
        prompt = f"""What is the official website domain for the company "{company_name}"?

Please respond with ONLY the domain name (e.g., "example.com"), without http://, https://, www., or any paths.
If you cannot find the official website, respond with "NOT_FOUND".

Domain:"""

        response = model.generate_content(prompt)

        if not response or not response.text:
            logger.debug(f"[WebSearch] No response from Gemini for: {company_name}")
            return None

        # Extract domain from response
        result = response.text.strip().lower()

        # Check if not found
        if 'not_found' in result or 'not found' in result or 'cannot find' in result:
            logger.debug(f"[WebSearch] Gemini could not find domain for: {company_name}")
            return None

        # Clean up the response
        # Remove common prefixes/suffixes
        result = result.replace('http://', '').replace('https://', '')
        result = result.replace('www.', '')
        result = result.split('/')[0]  # Remove paths
        result = result.split()[0]  # Take first word if multiple
        result = result.strip('.,;:"\' ')  # Remove punctuation

        # Validate it looks like a domain
        if '.' not in result or len(result) < 4:
            logger.debug(f"[WebSearch] Invalid domain format: {result}")
            return None

        # Validate it's likely a company domain
        if not is_likely_company_domain(result, company_name):
            logger.debug(f"[WebSearch] Domain doesn't match company: {result}")
            return None

        logger.info(f"[WebSearch] Found domain via Gemini: {company_name} -> {result}")
        return result

    except Exception as e:
        logger.error(f"[WebSearch] Error searching for {company_name}: {e}")
        return None


def extract_domain_from_url(url: str) -> Optional[str]:
    """Extract clean domain from URL."""
    try:
        # Remove URL encoding
        url = url.replace('//ddg', 'https://').replace('%3A%2F%2F', '://')

        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path

        # Remove www. prefix
        if domain.startswith('www.'):
            domain = domain[4:]

        # Remove port
        if ':' in domain:
            domain = domain.split(':')[0]

        # Remove path
        if '/' in domain:
            domain = domain.split('/')[0]

        return domain.lower() if domain else None

    except Exception:
        return None


def is_likely_company_domain(domain: str, company_name: str) -> bool:
    """
    Check if domain is likely the official company website.

    Args:
        domain: Domain to check
        company_name: Company name

    Returns:
        True if likely official domain
    """
    if not domain:
        return False

    domain_lower = domain.lower()
    company_lower = company_name.lower()

    # Ignore common non-company domains
    ignore_domains = {
        'wikipedia.org', 'linkedin.com', 'twitter.com', 'x.com',
        'facebook.com', 'instagram.com', 'crunchbase.com',
        'bloomberg.com', 'forbes.com', 'techcrunch.com',
        'reuters.com', 'ft.com', 'wsj.com', 'nytimes.com',
        'github.com', 'youtube.com', 'medium.com',
    }

    if domain_lower in ignore_domains:
        return False

    # Check if company name appears in domain
    # Clean company name for matching
    company_clean = re.sub(r'[^a-z0-9]', '', company_lower)
    domain_clean = re.sub(r'[^a-z0-9]', '', domain_lower.split('.')[0])  # Just the domain name part

    # Check for similarity
    if company_clean in domain_clean or domain_clean in company_clean:
        return True

    # Special cases for common patterns
    # e.g., "20VC" might be "twentyvc.com"
    if '20' in company_lower:
        if 'twenty' in domain_lower or '20' in domain_lower:
            return True

    return False
