"""
Enrichment service for orchestrating company data enrichment

Manages parallel enrichment of multiple companies using Apollo.io and Parallel AI,
with waterfall fallback and error handling.
"""
import asyncio
from typing import List, Dict, Set, Optional
from app.services.enrichment.apollo_client import ApolloClient
from app.services.enrichment.gemini_client import GeminiClient
from app.models.domain import EnrichmentData, Investment
from app.models.response import InvestmentDetail
from app.utils.logger import get_logger

logger = get_logger(__name__)


class EnrichmentService:
    """
    Service for enriching company data with multi-source fallback.

    Coordinates parallel enrichment of multiple companies with:
    - Waterfall pattern: Apollo.io → Gemini AI → not_found
    - Parallel processing (max concurrent requests)
    - Deduplication (don't enrich same company twice)
    - Error handling (continue on individual failures)
    - Source tracking (know which service provided data)
    """

    def __init__(
        self,
        apollo_client: ApolloClient,
        gemini_client: Optional[GeminiClient] = None,
        max_concurrent: int = 5
    ):
        """
        Initialize enrichment service.

        Args:
            apollo_client: Apollo.io API client (primary source)
            gemini_client: Gemini AI client (fallback source)
            max_concurrent: Maximum concurrent enrichment requests
        """
        self.apollo_client = apollo_client
        self.gemini_client = gemini_client
        self.max_concurrent = max_concurrent

        sources = ["apollo"]
        if gemini_client:
            sources.append("gemini")

        logger.info(
            f"[EnrichmentService] Initialized with sources: {', '.join(sources)} "
            f"(max concurrent: {max_concurrent})"
        )

    def _merge_field(
        self,
        field_name: str,
        apollo_value: any,
        gemini_value: any,
        apollo_source: str = "apollo",
        gemini_source: str = "gemini"
    ) -> tuple[any, Optional[str]]:
        """
        Merge a single field from multiple sources, preferring apollo.

        Args:
            field_name: Name of the field being merged
            apollo_value: Value from Apollo (can be None)
            gemini_value: Value from Gemini AI (can be None)
            apollo_source: Source name for Apollo data
            gemini_source: Source name for Gemini AI data

        Returns:
            Tuple of (final_value, source_name)
            - final_value: The merged value (apollo if available, else gemini)
            - source_name: Which source provided the value (None if both are None)
        """
        final_value = apollo_value or gemini_value
        if not final_value:
            return (None, None)

        source = apollo_source if apollo_value else gemini_source
        return (final_value, source)

    def _merge_enrichments(
        self,
        apollo_data: Optional[EnrichmentData],
        gemini_data: Optional[EnrichmentData]
    ) -> EnrichmentData:
        """
        Merge enrichment data from multiple sources.

        Strategy:
        - Prefer Apollo data when available (primary source)
        - Fill gaps with Gemini AI data (fallback source)
        - Track which sources contributed to final result

        Args:
            apollo_data: Data from Apollo.io (can be None or not found)
            gemini_data: Data from Gemini AI (can be None or not found)

        Returns:
            Merged EnrichmentData with best data from all sources
        """
        # If neither found anything, return not_found
        if (not apollo_data or not apollo_data.found) and (not gemini_data or not gemini_data.found):
            name = apollo_data.name if apollo_data else (gemini_data.name if gemini_data else "Unknown")
            return EnrichmentData(name=name, found=False, enrichment_source="not_found")

        # If only one source found data, return it directly
        if apollo_data and apollo_data.found and (not gemini_data or not gemini_data.found):
            return apollo_data
        if gemini_data and gemini_data.found and (not apollo_data or not apollo_data.found):
            return gemini_data

        # Both sources found data - merge intelligently
        apollo = apollo_data
        gemini = gemini_data

        # Define fields to merge with their priorities
        # Format: (field_name, apollo_value, gemini_value)
        mergeable_fields = [
            ("website", apollo.website, gemini.website),
            ("linkedin", apollo.linkedin, gemini.linkedin),
            ("industry", apollo.industry, None),  # Apollo-only field
            ("employee_count", apollo.employee_count, None),  # Apollo-only field
            ("headquarters", apollo.headquarters, None),  # Apollo-only field
            ("description", apollo.description, None),  # Apollo-only field
            ("founded_year", apollo.founded_year, None),  # Apollo-only field
        ]

        # Merge all fields and track sources
        merged_values = {}
        field_sources = {}

        for field_name, apollo_val, gemini_val in mergeable_fields:
            final_value, source = self._merge_field(field_name, apollo_val, gemini_val)
            if final_value is not None:
                merged_values[field_name] = final_value
                field_sources[field_name] = source

        # Determine which sources contributed
        sources_used = set(field_sources.values())

        return EnrichmentData(
            name=apollo.name,
            found=True,
            enrichment_source=",".join(sorted(sources_used)),
            field_sources=field_sources,
            website=merged_values.get("website"),
            linkedin=merged_values.get("linkedin"),
            industry=merged_values.get("industry"),
            employee_count=merged_values.get("employee_count"),
            headquarters=merged_values.get("headquarters"),
            description=merged_values.get("description"),
            founded_year=merged_values.get("founded_year"),
            metadata={
                "apollo_metadata": apollo.metadata if apollo.metadata else {},
                "gemini_metadata": gemini.metadata if gemini.metadata else {},
                "merge_strategy": "apollo_primary_with_gemini_fallback"
            }
        )

    async def enrich_single_with_fallback(self, name: str, domain: Optional[str] = None) -> EnrichmentData:
        """
        Enrich a single company with intelligent multi-source merging.

        Strategy:
        1. Try Apollo.io (primary source - has detailed company data).
        2. Try Gemini AI (fallback - good for website/LinkedIn URLs) if Apollo fails or provides incomplete data.
        3. Merge results, preferring Apollo data but filling gaps with Gemini AI.

        Args:
            name: Company name to enrich
            domain: Optional domain from article hyperlinks (improves Apollo accuracy)

        Returns:
            Merged EnrichmentData with best data from all sources
        """
        apollo_data = None
        gemini_data = None

        # 1. Try Apollo (primary source)
        try:
            apollo_data = await self.apollo_client.get_company_details(name, domain)
            if apollo_data and apollo_data.found:
                logger.debug(f"[EnrichmentService] Apollo found {name}")
        except Exception as e:
            logger.warning(f"[EnrichmentService] Apollo failed for {name}: {e}")

        # 2. Try Gemini AI if configured (ALWAYS try Gemini even if Apollo succeeded, to fill potential gaps)
        if self.gemini_client:
            # Only try Gemini if:
            # 1. Apollo didn't find the company, OR
            # 2. Apollo found it but data is incomplete (missing website or LinkedIn)
            should_try_gemini = (
                not (apollo_data and apollo_data.found) or
                not apollo_data.linkedin or
                not apollo_data.website
            )

            if should_try_gemini:
                try:
                    logger.debug(f"[EnrichmentService] Trying Gemini AI for {name}")
                    gemini_data = await self.gemini_client.get_company_details(name)
                    if gemini_data and gemini_data.found:
                        logger.debug(f"[EnrichmentService] Gemini AI found {name}")
                except Exception as e:
                    logger.warning(f"[EnrichmentService] Gemini AI failed for {name}: {e}")

        # 3. Merge results intelligently
        merged = self._merge_enrichments(apollo_data, gemini_data)

        # Log final result
        if merged.found:
            completeness = merged.completeness_score()
            logger.info(
                f"[EnrichmentService] Enriched {name} from {merged.enrichment_source} "
                f"(completeness: {completeness:.0%})"
            )
        else:
            logger.debug(f"[EnrichmentService] {name} not found in any source")

        return merged

    async def enrich_multiple(
        self,
        company_names: List[str],
        company_links: Optional[Dict[str, str]] = None
    ) -> Dict[str, EnrichmentData]:
        """
        Enrich multiple companies in parallel with waterfall fallback.

        Each company tries sources in order:
        1. Apollo.io (primary)
        2. Parallel AI (fallback, if configured)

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
            """Enrich single company with concurrency limit and fallback"""
            async with semaphore:
                try:
                    # Try to find domain for this company from article links
                    domain = None
                    if company_links:
                        from app.utils.link_extractor import LinkExtractor
                        domain = LinkExtractor.find_domain_for_company(name, company_links)
                        if domain:
                            logger.debug(f"[EnrichmentService] Using domain {domain} from article for {name}")

                    # If no domain from article, search the web for it
                    if not domain:
                        from app.utils.domain_finder import DomainFinder
                        domain = await DomainFinder.find_domain(name)
                        if domain:
                            logger.info(f"[EnrichmentService] Found domain {domain} via web search for {name}")

                    enrichment = await self.enrich_single_with_fallback(name, domain)
                    return (name, enrichment)
                except Exception as e:
                    logger.error(f"[EnrichmentService] Failed to enrich {name}: {e}")
                    # Return partial enrichment on error
                    return (name, EnrichmentData(name=name, found=False, enrichment_source="not_found"))

        # Process all companies in parallel (with limit)
        tasks = [enrich_with_limit(name) for name in unique_names]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        # Convert to dictionary
        enrichments = {name: enrichment for name, enrichment in results}

        # Log success rate by source (handle merged sources)
        found_count = sum(1 for e in enrichments.values() if e.found)
        apollo_only = sum(1 for e in enrichments.values() if e.enrichment_source == "apollo")
        gemini_only = sum(1 for e in enrichments.values() if e.enrichment_source == "gemini")
        merged_count = sum(1 for e in enrichments.values() if "," in e.enrichment_source)
        success_rate = found_count / len(enrichments) if enrichments else 0

        logger.info(
            f"[EnrichmentService] Enriched {found_count}/{len(enrichments)} companies "
            f"({success_rate:.0%} success rate) - "
            f"Apollo only: {apollo_only}, Gemini AI only: {gemini_only}, Merged: {merged_count}",
            extra={
                "total": len(enrichments),
                "found": found_count,
                "apollo_only": apollo_only,
                "gemini_only": gemini_only,
                "merged": merged_count,
                "success_rate": success_rate,
            }
        )

        return enrichments

    async def enrich_investments(
        self,
        investments: List[Investment],
        company_links: Optional[Dict[str, str]] = None
    ) -> List[InvestmentDetail]:
        """
        Enrich investments with company data.

        Args:
            investments: List of Investment objects
            company_links: Optional mapping of company names to domains from article

        Returns:
            List of InvestmentDetail objects with enriched data
        """
        if not investments:
            return []

        logger.info(f"[EnrichmentService] Enriching {len(investments)} investments")

        if company_links:
            logger.info(f"[EnrichmentService] Using {len(company_links)} extracted company domains")

        # Collect all unique company names
        company_names: Set[str] = set()
        for inv in investments:
            company_names.add(inv.investor)
            company_names.add(inv.investee)

        # Enrich all companies (with domain hints from article links)
        enrichments = await self.enrich_multiple(list(company_names), company_links)

        # Create InvestmentDetail objects with enrichment data
        enriched_investments = []

        for inv in investments:
            # Get enrichment data for investor and investee
            investor_data = enrichments.get(inv.investor)
            investee_data = enrichments.get(inv.investee)

            # Create InvestmentDetail with enrichment source and field-level tracking
            detail = InvestmentDetail(
                investor=inv.investor,
                investor_website=investor_data.website if investor_data else None,
                investor_linkedin=investor_data.linkedin if investor_data else None,
                investor_enrichment_source=investor_data.enrichment_source if investor_data else "not_found",
                investor_enrichment_breakdown=investor_data.field_sources if investor_data else {},
                investee=inv.investee,
                investee_website=investee_data.website if investee_data else None,
                investee_linkedin=investee_data.linkedin if investee_data else None,
                investee_enrichment_source=investee_data.enrichment_source if investee_data else "not_found",
                investee_enrichment_breakdown=investee_data.field_sources if investee_data else {},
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
        Enrich a single company with waterfall fallback.

        Args:
            company_name: Company name to enrich

        Returns:
            EnrichmentData from first successful source
        """
        return await self.enrich_single_with_fallback(company_name)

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
