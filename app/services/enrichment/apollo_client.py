"""
Apollo.io API client for company enrichment

Provides interface to Apollo.io API for looking up company information
including websites, LinkedIn URLs, and other metadata.
"""
import httpx
import asyncio
from typing import Optional, Dict, Any
from app.models.domain import EnrichmentData
from app.utils.exceptions import (
    ApolloAPIError,
    ApolloRateLimitError,
    ApolloNotFoundError,
    ApolloAuthenticationError,
    ApolloQuotaExceededError
)
from app.utils.retry import retry
from app.utils.rate_limiter import RateLimiter
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ApolloClient:
    """
    Client for Apollo.io API.

    Apollo.io provides company and contact data enrichment.
    Free tier: 50 credits/month, 50 requests/minute

    API Docs: https://apolloio.github.io/apollo-api-docs/
    """

    BASE_URL = "https://api.apollo.io/api/v1"

    def __init__(
        self,
        api_key: str,
        rate_limit: int = 50,
        rate_period: int = 60,
        timeout: int = 30
    ):
        """
        Initialize Apollo client.

        Args:
            api_key: Apollo.io API key
            rate_limit: Requests per period (default: 50)
            rate_period: Period in seconds (default: 60)
            timeout: Request timeout in seconds
        """
        self.api_key = api_key
        self.timeout = timeout

        # Rate limiter (50 requests per minute for free tier)
        self.rate_limiter = RateLimiter(calls=rate_limit, period=rate_period)

        # HTTP client
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=timeout,
            headers={
                "Content-Type": "application/json",
                "Cache-Control": "no-cache",
                "X-Api-Key": self.api_key,  # Apollo requires API key in header
            }
        )

        logger.info(
            f"[ApolloClient] Initialized (rate limit: {rate_limit}/{rate_period}s)"
        )

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.client.aclose()

    @retry(max_attempts=2, backoff=3.0, exceptions=(ApolloRateLimitError,))
    async def search_organization(self, name: str, domain: Optional[str] = None) -> Dict[str, Any]:
        """
        Search for organization by name or domain.

        Args:
            name: Company name to search
            domain: Optional domain (if known from article hyperlinks)

        Returns:
            Organization data dict

        Raises:
            ApolloAPIError: If API request fails
            ApolloNotFoundError: If organization not found
            ApolloRateLimitError: If rate limit exceeded
        """
        logger.info(f"[ApolloClient] Searching for: {name}" + (f" (domain: {domain})" if domain else ""))

        # Apply rate limiting
        await self.rate_limiter.acquire()

        try:
            # Apollo API works best with domain, fallback to organization_name
            request_body = {}
            if domain:
                request_body["domain"] = domain
                logger.debug(f"[ApolloClient] Using domain: {domain}")
            else:
                request_body["organization_name"] = name
                logger.debug(f"[ApolloClient] Using organization_name: {name}")

            response = await self.client.post(
                "/organizations/enrich",
                json=request_body
            )

            # Handle different status codes
            if response.status_code == 200:
                data = response.json()

                # Check if organization found
                if not data or "organization" not in data:
                    raise ApolloNotFoundError(
                        f"Organization not found: {name}",
                        details={"name": name}
                    )

                org_data = data["organization"]

                logger.info(
                    f"[ApolloClient] Found: {name}",
                    extra={
                        "name": name,
                        "domain": org_data.get("primary_domain"),
                    }
                )

                return org_data

            elif response.status_code == 401:
                raise ApolloAuthenticationError(
                    "Invalid Apollo API key",
                    details={"status_code": 401}
                )

            elif response.status_code == 429:
                # Rate limit exceeded
                logger.warning(f"[ApolloClient] Rate limit exceeded")
                raise ApolloRateLimitError(
                    "Apollo API rate limit exceeded",
                    details={"status_code": 429}
                )

            elif response.status_code == 422:
                # Validation error or not found
                raise ApolloNotFoundError(
                    f"Organization not found: {name}",
                    details={"name": name, "status_code": 422}
                )

            elif response.status_code == 403:
                # Quota exceeded
                raise ApolloQuotaExceededError(
                    "Apollo API quota exceeded",
                    details={"status_code": 403}
                )

            else:
                # Other error
                raise ApolloAPIError(
                    f"Apollo API error: {response.status_code}",
                    details={
                        "status_code": response.status_code,
                        "response": response.text[:500]
                    }
                )

        except (ApolloAPIError, ApolloNotFoundError, ApolloRateLimitError):
            raise  # Re-raise our custom errors

        except httpx.TimeoutException as e:
            logger.error(f"[ApolloClient] Request timeout for {name}")
            raise ApolloAPIError(
                f"Apollo API timeout: {name}",
                details={"name": name, "timeout": self.timeout}
            ) from e

        except Exception as e:
            logger.error(f"[ApolloClient] Unexpected error: {e}", exc_info=True)
            raise ApolloAPIError(
                f"Apollo API request failed: {str(e)}",
                details={"name": name, "error": str(e)}
            ) from e

    async def get_company_details(self, name: str, domain: Optional[str] = None) -> EnrichmentData:
        """
        Get enriched company details.

        Args:
            name: Company name
            domain: Optional domain (from article hyperlinks for better accuracy)

        Returns:
            EnrichmentData object

        Raises:
            ApolloAPIError: If API request fails
        """
        try:
            # Search for organization (with domain if provided)
            org_data = await self.search_organization(name, domain)

            # Extract relevant fields
            website = org_data.get("primary_domain")
            if website and not website.startswith("http"):
                website = f"https://{website}"

            linkedin = org_data.get("linkedin_url")

            # Build field sources tracking
            field_sources = {}
            if website:
                field_sources["website"] = "apollo"
            if linkedin:
                field_sources["linkedin"] = "apollo"
            if org_data.get("industry"):
                field_sources["industry"] = "apollo"
            if org_data.get("estimated_num_employees"):
                field_sources["employee_count"] = "apollo"
            if self._format_location(org_data):
                field_sources["headquarters"] = "apollo"
            if org_data.get("short_description"):
                field_sources["description"] = "apollo"
            if org_data.get("founded_year"):
                field_sources["founded_year"] = "apollo"

            # Create EnrichmentData
            enrichment = EnrichmentData(
                name=name,
                found=True,
                enrichment_source="apollo",
                field_sources=field_sources,
                website=website,
                linkedin=linkedin,
                industry=org_data.get("industry"),
                employee_count=org_data.get("estimated_num_employees"),
                headquarters=self._format_location(org_data),
                description=org_data.get("short_description"),
                founded_year=org_data.get("founded_year"),
                metadata={
                    "apollo_id": org_data.get("id"),
                    "phone": org_data.get("phone"),
                    "raw_address": org_data.get("raw_address"),
                }
            )

            logger.info(
                f"[ApolloClient] Enriched: {name}",
                extra={
                    "name": name,
                    "has_website": bool(website),
                    "has_linkedin": bool(linkedin),
                }
            )

            return enrichment

        except ApolloNotFoundError:
            # Return enrichment with found=False
            logger.warning(f"[ApolloClient] Not found: {name}")
            return EnrichmentData(
                name=name,
                found=False
            )

        except ApolloQuotaExceededError:
            # Log warning but return partial data
            logger.warning(f"[ApolloClient] Quota exceeded, returning partial data for {name}")
            return EnrichmentData(
                name=name,
                found=False,
                metadata={"error": "quota_exceeded"}
            )

        except Exception as e:
            # Log error but don't fail completely
            logger.error(f"[ApolloClient] Failed to enrich {name}: {e}")
            return EnrichmentData(
                name=name,
                found=False,
                metadata={"error": str(e)}
            )

    def _format_location(self, org_data: Dict[str, Any]) -> Optional[str]:
        """Format location from organization data"""
        city = org_data.get("city")
        state = org_data.get("state")
        country = org_data.get("country")

        parts = []
        if city:
            parts.append(city)
        if state:
            parts.append(state)
        if country:
            parts.append(country)

        return ", ".join(parts) if parts else None

    async def close(self):
        """Close the HTTP client"""
        await self.client.aclose()
