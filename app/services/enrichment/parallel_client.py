"""
Parallel AI Task API client for company enrichment

Provides interface to Parallel AI Task API for looking up company information
including websites and LinkedIn URLs when Apollo.io doesn't have data.
"""
import httpx
import asyncio
from typing import Optional, Dict, Any
from app.models.domain import EnrichmentData
from app.utils.exceptions import (
    EnrichmentError
)
from app.utils.retry import retry
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ParallelClient:
    """
    Client for Parallel AI Task API.

    Parallel AI provides AI-powered company research and enrichment.
    Free tier: 20,000 requests/month

    API Docs: https://docs.parallel.ai/
    """

    BASE_URL = "https://api.parallel.ai/v1"

    def __init__(
        self,
        api_key: str,
        timeout: int = 45  # Parallel AI tasks may take longer
    ):
        """
        Initialize Parallel AI client.

        Args:
            api_key: Parallel AI API key
            timeout: Request timeout in seconds (default: 45)
        """
        self.api_key = api_key
        self.timeout = timeout

        # HTTP client
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            timeout=timeout,
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,  # Parallel AI uses x-api-key header
            }
        )

        logger.info(
            f"[ParallelClient] Initialized (timeout: {timeout}s)"
        )

    async def __aenter__(self):
        """Async context manager entry"""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit"""
        await self.client.aclose()

    @retry(max_attempts=2, backoff=3.0, exceptions=(httpx.TimeoutException,))
    async def search_organization(self, name: str) -> Dict[str, Any]:
        """
        Search for organization using Parallel AI Task API.

        Args:
            name: Company name to search

        Returns:
            Organization data dict with website and LinkedIn URL

        Raises:
            EnrichmentError: If API request fails
        """
        logger.info(f"[ParallelClient] Searching for: {name}")

        try:
            # Create task with structured output schema
            task_request = {
                "task": f"Find the official website URL and LinkedIn company page URL for the company '{name}'. Return only verified, official URLs.",
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "company_name": {
                            "type": "string",
                            "description": "Official company name"
                        },
                        "website": {
                            "type": "string",
                            "description": "Official website URL (must be valid URL or empty string)"
                        },
                        "linkedin": {
                            "type": "string",
                            "description": "LinkedIn company page URL (must be valid URL or empty string)"
                        },
                        "found": {
                            "type": "boolean",
                            "description": "Whether company information was found"
                        },
                        "confidence": {
                            "type": "number",
                            "description": "Confidence score (0.0 to 1.0)"
                        }
                    },
                    "required": ["company_name", "website", "linkedin", "found", "confidence"]
                }
            }

            response = await self.client.post(
                "/tasks/runs",
                json=task_request
            )

            # Handle different status codes
            if response.status_code == 200:
                data = response.json()

                # Extract result from response
                result = data.get("result", {})

                # Validate result
                if not result.get("found", False):
                    logger.warning(f"[ParallelClient] Not found: {name}")
                    raise EnrichmentError(
                        f"Organization not found: {name}",
                        details={"name": name, "source": "parallel_ai"}
                    )

                # Validate confidence
                confidence = result.get("confidence", 0.0)
                if confidence < 0.6:
                    logger.warning(
                        f"[ParallelClient] Low confidence ({confidence:.2f}): {name}"
                    )
                    raise EnrichmentError(
                        f"Low confidence result for: {name}",
                        details={"name": name, "confidence": confidence}
                    )

                logger.info(
                    f"[ParallelClient] Found: {name}",
                    extra={
                        "name": name,
                        "confidence": confidence,
                        "has_website": bool(result.get("website")),
                        "has_linkedin": bool(result.get("linkedin")),
                    }
                )

                return result

            elif response.status_code == 401:
                raise EnrichmentError(
                    "Invalid Parallel AI API key",
                    details={"status_code": 401, "source": "parallel_ai"}
                )

            elif response.status_code == 429:
                logger.warning(f"[ParallelClient] Rate limit exceeded")
                raise EnrichmentError(
                    "Parallel AI rate limit exceeded",
                    details={"status_code": 429, "source": "parallel_ai"}
                )

            elif response.status_code == 402:
                # Payment required (quota exceeded)
                raise EnrichmentError(
                    "Parallel AI quota exceeded",
                    details={"status_code": 402, "source": "parallel_ai"}
                )

            else:
                # Other error
                raise EnrichmentError(
                    f"Parallel AI API error: {response.status_code}",
                    details={
                        "status_code": response.status_code,
                        "response": response.text[:500],
                        "source": "parallel_ai"
                    }
                )

        except EnrichmentError:
            raise  # Re-raise our custom errors

        except httpx.TimeoutException as e:
            logger.error(f"[ParallelClient] Request timeout for {name}")
            raise EnrichmentError(
                f"Parallel AI timeout: {name}",
                details={"name": name, "timeout": self.timeout, "source": "parallel_ai"}
            ) from e

        except Exception as e:
            logger.error(f"[ParallelClient] Unexpected error: {e}", exc_info=True)
            raise EnrichmentError(
                f"Parallel AI request failed: {str(e)}",
                details={"name": name, "error": str(e), "source": "parallel_ai"}
            ) from e

    async def get_company_details(self, name: str) -> EnrichmentData:
        """
        Get enriched company details.

        Args:
            name: Company name

        Returns:
            EnrichmentData object

        Raises:
            EnrichmentError: If API request fails
        """
        try:
            # Search for organization
            result = await self.search_organization(name)

            # Extract and validate URLs
            website = result.get("website", "").strip()
            if website and not website.startswith("http"):
                website = f"https://{website}"

            linkedin = result.get("linkedin", "").strip()

            # Only accept if we have at least one valid URL
            if not website and not linkedin:
                logger.warning(f"[ParallelClient] No valid URLs for: {name}")
                return EnrichmentData(
                    name=name,
                    found=False,
                    enrichment_source="not_found"
                )

            # Build field sources tracking
            field_sources = {}
            if website:
                field_sources["website"] = "parallel_ai"
            if linkedin:
                field_sources["linkedin"] = "parallel_ai"

            # Create EnrichmentData
            enrichment = EnrichmentData(
                name=name,
                found=True,
                enrichment_source="parallel_ai",
                field_sources=field_sources,
                website=website if website else None,
                linkedin=linkedin if linkedin else None,
                metadata={
                    "confidence": result.get("confidence", 0.0),
                    "official_name": result.get("company_name", name),
                }
            )

            logger.info(
                f"[ParallelClient] Enriched: {name}",
                extra={
                    "name": name,
                    "has_website": bool(website),
                    "has_linkedin": bool(linkedin),
                    "confidence": result.get("confidence", 0.0),
                }
            )

            return enrichment

        except EnrichmentError as e:
            # Return enrichment with found=False for expected errors
            logger.warning(f"[ParallelClient] Not found: {name} - {str(e)}")
            return EnrichmentData(
                name=name,
                found=False,
                enrichment_source="not_found"
            )

        except Exception as e:
            # Log error but don't fail completely
            logger.error(f"[ParallelClient] Failed to enrich {name}: {e}")
            return EnrichmentData(
                name=name,
                found=False,
                enrichment_source="not_found",
                metadata={"error": str(e)}
            )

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
