"""
Gemini client for company enrichment

Uses Gemini AI to find company information (website, LinkedIn) when Apollo fails.
Gemini can use its knowledge base to find company information.
"""
import google.generativeai as genai
from typing import Optional
from app.models.domain import EnrichmentData
from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class GeminiClient:
    """
    Client for enriching company data using Gemini AI.

    Used as fallback when Apollo.io doesn't have the company.
    """

    def __init__(self):
        """Initialize Gemini client."""
        genai.configure(api_key=settings.GEMINI_API_KEY)
        self.model = genai.GenerativeModel(model_name=settings.GEMINI_MODEL)
        logger.info("[GeminiClient] Initialized")

    async def get_company_details(self, company_name: str) -> EnrichmentData:
        """
        Get company details using Gemini AI.

        Args:
            company_name: Company name to enrich

        Returns:
            EnrichmentData with website and LinkedIn if found
        """
        try:
            logger.debug(f"[GeminiClient] Enriching: {company_name}")

            # Ask Gemini to find company information
            prompt = f"""Find the official website and LinkedIn page for the company "{company_name}".

Respond in this exact JSON format:
{{
    "website": "company-domain.com",
    "linkedin": "https://linkedin.com/company/...",
    "found": true
}}

If you cannot find the company, respond with:
{{
    "found": false
}}

Rules:
- For website: provide ONLY the domain (e.g., "example.com"), no http://, https://, or www.
- For LinkedIn: provide the full LinkedIn company URL
- Set found=true only if you found at least the website OR LinkedIn
- If the company doesn't exist or you're not sure, set found=false

JSON:"""

            response = self.model.generate_content(prompt)

            # Check if response was blocked
            if not response or not response.candidates:
                logger.warning(f"[GeminiClient] Response blocked for: {company_name}")
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini_blocked"
                )

            candidate = response.candidates[0]

            # Check finish_reason
            if candidate.finish_reason not in [0, 1]:
                logger.warning(
                    f"[GeminiClient] Response blocked (finish_reason={candidate.finish_reason}): {company_name}"
                )
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini_blocked"
                )

            if not response.text or not response.text.strip():
                logger.warning(f"[GeminiClient] Empty response for: {company_name}")
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini"
                )

            # Parse JSON response
            import json
            import re

            response_text = response.text.strip()

            # Extract JSON from response (might have markdown code blocks)
            json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
            if json_match:
                response_text = json_match.group(1)
            elif '```' in response_text:
                # Remove any code block markers
                response_text = response_text.replace('```json', '').replace('```', '').strip()

            try:
                data = json.loads(response_text)
            except json.JSONDecodeError as e:
                logger.warning(
                    f"[GeminiClient] Failed to parse JSON for {company_name}: {e}",
                    extra={"response": response_text[:200]}
                )
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini"
                )

            # Extract fields
            found = data.get("found", False)

            if not found:
                logger.debug(f"[GeminiClient] Not found: {company_name}")
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini"
                )

            website = data.get("website")
            linkedin = data.get("linkedin")

            # Clean up website
            if website:
                website = website.replace('http://', '').replace('https://', '').replace('www.', '').strip('/')

            # Validate we have at least one field
            if not website and not linkedin:
                logger.debug(f"[GeminiClient] No data found for: {company_name}")
                return EnrichmentData(
                    name=company_name,
                    found=False,
                    enrichment_source="gemini"
                )

            logger.info(
                f"[GeminiClient] Found {company_name}",
                extra={
                    "website": website,
                    "linkedin": linkedin
                }
            )

            return EnrichmentData(
                name=company_name,
                found=True,
                enrichment_source="gemini",
                website=website,
                linkedin=linkedin,
                field_sources={
                    "website": "gemini" if website else None,
                    "linkedin": "gemini" if linkedin else None,
                }
            )

        except Exception as e:
            logger.error(f"[GeminiClient] Error enriching {company_name}: {e}")
            return EnrichmentData(
                name=company_name,
                found=False,
                enrichment_source="gemini_error"
            )

    async def close(self):
        """Close client (no-op for Gemini)."""
        pass
