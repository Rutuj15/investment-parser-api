"""
Test script to verify intelligent enrichment merging logic
"""
import asyncio
from app.models.domain import EnrichmentData
from app.services.enrichment.enrichment_service import EnrichmentService
from app.services.enrichment.apollo_client import ApolloClient


class MockApolloClient:
    """Mock Apollo client for testing"""

    async def get_company_details(self, name: str) -> EnrichmentData:
        # Simulate Apollo finding website but no LinkedIn
        if name.lower() == "riverside":
            return EnrichmentData(
                name=name,
                found=True,
                enrichment_source="apollo",
                field_sources={"website": "apollo", "industry": "apollo", "employee_count": "apollo"},
                website="https://riverside.fm",
                linkedin=None,  # Missing LinkedIn!
                industry="Media",
                employee_count=50
            )
        # Simulate Apollo not finding company
        return EnrichmentData(name=name, found=False, enrichment_source="not_found")


class MockParallelClient:
    """Mock Parallel AI client for testing"""

    async def get_company_details(self, name: str) -> EnrichmentData:
        # Simulate Parallel AI finding LinkedIn URL
        if name.lower() == "riverside":
            return EnrichmentData(
                name=name,
                found=True,
                enrichment_source="parallel_ai",
                field_sources={"website": "parallel_ai", "linkedin": "parallel_ai"},
                website="https://riverside.fm",  # Also has website
                linkedin="https://www.linkedin.com/company/riverside-fm/"  # Has LinkedIn!
            )
        # Simulate finding a company Apollo didn't have
        elif name.lower() == "unknown startup":
            return EnrichmentData(
                name=name,
                found=True,
                enrichment_source="parallel_ai",
                field_sources={"website": "parallel_ai", "linkedin": "parallel_ai"},
                website="https://unknownstartup.com",
                linkedin="https://www.linkedin.com/company/unknown-startup/"
            )
        return EnrichmentData(name=name, found=False, enrichment_source="not_found")


async def test_merge_logic():
    """Test the intelligent merge functionality"""

    print("=" * 70)
    print("Testing Intelligent Enrichment Merging")
    print("=" * 70)

    # Create service with mock clients
    service = EnrichmentService(
        apollo_client=MockApolloClient(),
        parallel_client=MockParallelClient(),
        max_concurrent=5
    )

    # Test Case 1: Apollo has website but no LinkedIn, Parallel AI has LinkedIn
    print("\nTest 1: Apollo finds partial data, Parallel AI fills LinkedIn gap")
    print("-" * 70)
    result1 = await service.enrich_single_with_fallback("Riverside")
    print(f"Company: {result1.name}")
    print(f"Found: {result1.found}")
    print(f"Enrichment Source: {result1.enrichment_source}")
    print(f"Website: {result1.website}")
    print(f"LinkedIn: {result1.linkedin}")
    print(f"Industry: {result1.industry}")
    print(f"Employee Count: {result1.employee_count}")
    print(f"Completeness: {result1.completeness_score():.0%}")
    print(f"\nField-level breakdown:")
    for field, source in result1.field_sources.items():
        print(f"  - {field}: {source}")

    expected_source = "apollo,parallel_ai"
    assert result1.found == True, "Should be found"
    assert result1.enrichment_source == expected_source, f"Should be merged from both sources, got: {result1.enrichment_source}"
    assert result1.website == "https://riverside.fm", "Should have website from Apollo"
    assert result1.linkedin == "https://www.linkedin.com/company/riverside-fm/", "Should have LinkedIn from Parallel AI"
    assert result1.industry == "Media", "Should have industry from Apollo"

    # Verify field-level tracking
    assert result1.field_sources.get("website") == "apollo", "Website should be from Apollo"
    assert result1.field_sources.get("linkedin") == "parallel_ai", "LinkedIn should be from Parallel AI"
    assert result1.field_sources.get("industry") == "apollo", "Industry should be from Apollo"

    print("[PASS] Data correctly merged with field-level tracking!")

    # Test Case 2: Apollo doesn't find, Parallel AI finds
    print("\nTest 2: Apollo not found, Parallel AI finds data")
    print("-" * 70)
    result2 = await service.enrich_single_with_fallback("Unknown Startup")
    print(f"Company: {result2.name}")
    print(f"Found: {result2.found}")
    print(f"Enrichment Source: {result2.enrichment_source}")
    print(f"Website: {result2.website}")
    print(f"LinkedIn: {result2.linkedin}")
    print(f"Completeness: {result2.completeness_score():.0%}")

    assert result2.found == True, "Should be found"
    assert result2.enrichment_source == "parallel_ai", "Should be from Parallel AI only"
    assert result2.website == "https://unknownstartup.com", "Should have website"
    assert result2.linkedin, "Should have LinkedIn"
    print("[PASS] Parallel AI correctly used as fallback!")

    # Test Case 3: Neither finds the company
    print("\nTest 3: Neither source finds data")
    print("-" * 70)
    result3 = await service.enrich_single_with_fallback("Nonexistent Company")
    print(f"Company: {result3.name}")
    print(f"Found: {result3.found}")
    print(f"Enrichment Source: {result3.enrichment_source}")

    assert result3.found == False, "Should not be found"
    assert result3.enrichment_source == "not_found", "Should be not_found"
    print("[PASS] Correctly returns not_found!")

    print("\n" + "=" * 70)
    print("All Tests Passed!")
    print("=" * 70)
    print("\nMerge Logic Summary:")
    print("- [OK] Prefers Apollo data when available (primary source)")
    print("- [OK] Fills gaps with Parallel AI data (LinkedIn, website)")
    print("- [OK] Tracks enrichment sources (apollo, parallel_ai, apollo,parallel_ai)")
    print("- [OK] Field-level tracking shows exactly which field came from which source")
    print("- [OK] Uses completeness_score() to measure data quality")
    print("- [OK] Falls back gracefully when sources fail")


if __name__ == "__main__":
    asyncio.run(test_merge_logic())
