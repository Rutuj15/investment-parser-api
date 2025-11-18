"""
Enrichment service for orchestrating company data enrichment

Manages parallel enrichment of multiple companies using Apollo.io,
with caching and error handling.
"""
import asyncio
from typing import List, Dict, Set
from app.services.enrichment.apollo_client import ApolloClient
from app.models.domain import EnrichmentData, Investment
from app.models.response import InvestmentDetail
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EnrichmentService:
    """
    Service for enriching company data.

    Coordinates parallel enrichment of multiple companies with:
    - Parallel processing (max concurrent requests)
    - Deduplication (don't enrich same company twice)
    - Error handling (continue on individual failures)
    """

    def __init__(
        self,
        apollo_client: ApolloClient,
        max_concurrent: int = 5
    ):
        """
        Initialize enrichment service.

        Args:
            apollo_client: Apollo.io API client
            max_concurrent: Maximum concurrent enrichment requests
        """
        self.apollo_client = apollo_client
        self.max_concurrent = max_concurrent

        logger.info(
            f"[EnrichmentService] Initialized (max concurrent: {max_concurrent})"
        )

    async def enrich_multiple(
        self,
        company_names: List[str]
    ) -> Dict[str, EnrichmentData]:
        """
        Enrich multiple companies in parallel.

        Args:
            company_names: List of company names to enrich

        Returns:
            Dictionary mapping company names to EnrichmentData
        """
        if not company_names:
            return {}

        # Deduplicate names (case-insensitive)
        unique_names = list({name.strip().lower(): name for name in company_names}.values())

        logger.info(
            f"[EnrichmentService] Enriching {len(unique_names)} unique companies",
            extra={
                "total": len(company_names),
                "unique": len(unique_names)
            }
        )

        # Create semaphore for concurrency control
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async def enrich_with_limit(name: str) -> tuple[str, EnrichmentData]:
            """Enrich single company with concurrency limit"""
            async with semaphore:
                try:
                    enrichment = await self.apollo_client.get_company_details(name)
                    return (name, enrichment)
                except Exception as e:
                    logger.error(f"[EnrichmentService] Failed to enrich {name}: {e}")
                    # Return partial enrichment on error
                    return (name, EnrichmentData(name=name, found=False))

        # Process all companies in parallel (with limit)
        tasks = [enrich_with_limit(name) for name in unique_names]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        # Convert to dictionary
        enrichments = {name: enrichment for name, enrichment in results}

        # Log success rate
        found_count = sum(1 for e in enrichments.values() if e.found)
        success_rate = found_count / len(enrichments) if enrichments else 0

        logger.info(
            f"[EnrichmentService] Enriched {found_count}/{len(enrichments)} companies "
            f"({success_rate:.0%} success rate)",
            extra={
                "total": len(enrichments),
                "found": found_count,
                "success_rate": success_rate,
            }
        )

        return enrichments

    async def enrich_investments(
        self,
        investments: List[Investment]
    ) -> List[InvestmentDetail]:
        """
        Enrich investments with company data.

        Args:
            investments: List of Investment objects

        Returns:
            List of InvestmentDetail objects with enriched data
        """
        if not investments:
            return []

        logger.info(f"[EnrichmentService] Enriching {len(investments)} investments")

        # Collect all unique company names
        company_names: Set[str] = set()
        for inv in investments:
            company_names.add(inv.investor)
            company_names.add(inv.investee)

        # Enrich all companies
        enrichments = await self.enrich_multiple(list(company_names))

        # Create InvestmentDetail objects with enrichment data
        enriched_investments = []

        for inv in investments:
            # Get enrichment data for investor and investee
            investor_data = enrichments.get(inv.investor)
            investee_data = enrichments.get(inv.investee)

            # Create InvestmentDetail
            detail = InvestmentDetail(
                investor=inv.investor,
                investor_website=investor_data.website if investor_data else None,
                investor_linkedin=investor_data.linkedin if investor_data else None,
                investee=inv.investee,
                investee_website=investee_data.website if investee_data else None,
                investee_linkedin=investee_data.linkedin if investee_data else None,
                funding_amount=inv.funding_amount,
                round_type=inv.round_type,
                confidence_score=inv.confidence_score,
                additional_investors=inv.additional_investors,
                date_announced=inv.date_announced,
            )

            enriched_investments.append(detail)

        logger.info(
            f"[EnrichmentService] Created {len(enriched_investments)} enriched investment details"
        )

        return enriched_investments

    async def enrich_single(self, company_name: str) -> EnrichmentData:
        """
        Enrich a single company.

        Args:
            company_name: Company name to enrich

        Returns:
            EnrichmentData
        """
        return await self.apollo_client.get_company_details(company_name)

    def get_enrichment_stats(
        self,
        enrichments: Dict[str, EnrichmentData]
    ) -> Dict[str, any]:
        """
        Get statistics about enrichment results.

        Args:
            enrichments: Enrichment results

        Returns:
            Statistics dictionary
        """
        if not enrichments:
            return {
                "total": 0,
                "found": 0,
                "not_found": 0,
                "success_rate": 0.0,
                "has_website": 0,
                "has_linkedin": 0,
            }

        found = sum(1 for e in enrichments.values() if e.found)
        not_found = len(enrichments) - found

        has_website = sum(
            1 for e in enrichments.values()
            if e.found and e.website
        )

        has_linkedin = sum(
            1 for e in enrichments.values()
            if e.found and e.linkedin
        )

        return {
            "total": len(enrichments),
            "found": found,
            "not_found": not_found,
            "success_rate": found / len(enrichments) if enrichments else 0.0,
            "has_website": has_website,
            "has_linkedin": has_linkedin,
            "avg_completeness": sum(
                e.completeness_score() for e in enrichments.values()
            ) / len(enrichments) if enrichments else 0.0,
        }
