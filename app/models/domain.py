"""
Business domain models for Investment Parser API

These dataclasses represent the core business entities used throughout
the application. They are independent of API request/response models
and represent the internal data structures.
"""
from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime
from enum import Enum


class ScrapingMethod(str, Enum):
    """Enumeration of scraping methods"""
    JINA = "jina_reader"
    TRAFILATURA = "trafilatura"
    BEAUTIFULSOUP = "beautifulsoup"
    RSS = "rss_feed"


class ParsingMethod(str, Enum):
    """Enumeration of parsing methods"""
    SPACY = "spacy_ner"
    GEMINI = "gemini_llm"
    HYBRID = "hybrid"


@dataclass
class ArticleContent:
    """
    Represents scraped article content.

    Attributes:
        url: Original article URL
        title: Article title
        author: Article author(s)
        published_date: Publication date
        text: Main article text content
        summary: Article summary/excerpt
        method: Scraping method used
        raw_html: Optional raw HTML (for debugging)
        metadata: Additional metadata
    """
    url: str
    text: str
    method: ScrapingMethod
    title: Optional[str] = None
    author: Optional[str] = None
    published_date: Optional[str] = None
    summary: Optional[str] = None
    raw_html: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        """Validate and normalize data after initialization"""
        # Ensure text is not empty
        if not self.text or not self.text.strip():
            raise ValueError("Article text cannot be empty")

        # Normalize whitespace
        self.text = " ".join(self.text.split())

        # Ensure title has a value (use URL if missing)
        if not self.title:
            self.title = self.url.split("/")[-1].replace("-", " ").title()

    def get_word_count(self) -> int:
        """Get word count of article text"""
        return len(self.text.split())

    def is_likely_investment_article(self) -> bool:
        """
        Quick heuristic check if article is likely about investment.

        Returns:
            True if article likely contains investment news
        """
        keywords = [
            "raised", "raises", "funding", "investment", "series",
            "seed", "venture", "capital", "investor", "investee",
            "million", "billion", "round", "closes", "secured"
        ]

        text_lower = self.text.lower()
        title_lower = (self.title or "").lower()

        # Check if at least 2 keywords present
        keyword_count = sum(
            1 for keyword in keywords
            if keyword in text_lower or keyword in title_lower
        )

        return keyword_count >= 2


@dataclass
class Investment:
    """
    Represents a single investment relationship.

    Attributes:
        investor: Name of investor (VC firm, angel, corporate)
        investee: Name of investee (startup, company receiving funding)
        funding_amount: Funding amount (e.g., "$10M", "$5.5M")
        round_type: Round type (e.g., "Series A", "Seed")
        confidence_score: Confidence in extraction (0.0 - 1.0)
        additional_investors: List of co-investors
        date_announced: Date investment was announced
        valuation: Company valuation if mentioned
        source_sentence: Original sentence from article
        metadata: Additional metadata
    """
    investor: str
    investee: str
    confidence_score: float
    funding_amount: Optional[str] = None
    round_type: Optional[str] = None
    additional_investors: List[str] = field(default_factory=list)
    date_announced: Optional[str] = None
    valuation: Optional[str] = None
    source_sentence: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        """Validate investment data"""
        # Ensure investor and investee are not empty
        if not self.investor or not self.investor.strip():
            raise ValueError("Investor name cannot be empty")

        if not self.investee or not self.investee.strip():
            raise ValueError("Investee name cannot be empty")

        # Validate confidence score
        if not 0 <= self.confidence_score <= 1:
            raise ValueError("Confidence score must be between 0 and 1")

        # Normalize names (remove extra whitespace)
        self.investor = " ".join(self.investor.split())
        self.investee = " ".join(self.investee.split())

    def is_high_confidence(self, threshold: float = 0.7) -> bool:
        """Check if investment extraction is high confidence"""
        return self.confidence_score >= threshold

    def has_complete_data(self) -> bool:
        """Check if investment has all key fields"""
        return all([
            self.investor,
            self.investee,
            self.funding_amount,
            self.round_type
        ])

    def to_dict(self) -> dict:
        """Convert to dictionary representation"""
        return {
            "investor": self.investor,
            "investee": self.investee,
            "funding_amount": self.funding_amount,
            "round_type": self.round_type,
            "confidence_score": self.confidence_score,
            "additional_investors": self.additional_investors,
            "date_announced": self.date_announced,
            "valuation": self.valuation,
        }


@dataclass
class EnrichmentData:
    """
    Represents enriched company data from Apollo.io, Parallel AI, or other sources.

    Attributes:
        name: Company name
        website: Company website URL
        linkedin: LinkedIn company page URL
        found: Whether company was found in enrichment source
        enrichment_source: Source of enrichment ("apollo", "parallel_ai", "apollo,parallel_ai", "not_found")
        field_sources: Dict mapping each field to its source (for merged data)
        industry: Company industry
        employee_count: Number of employees
        headquarters: Company headquarters location
        description: Company description
        founded_year: Year company was founded
        metadata: Additional metadata from enrichment source
    """
    name: str
    found: bool
    enrichment_source: str = "not_found"  # "apollo", "parallel_ai", "apollo,parallel_ai", "not_found"
    field_sources: dict = field(default_factory=dict)  # Maps field name -> source
    website: Optional[str] = None
    linkedin: Optional[str] = None
    industry: Optional[str] = None
    employee_count: Optional[int] = None
    headquarters: Optional[str] = None
    description: Optional[str] = None
    founded_year: Optional[int] = None
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        """Validate enrichment data"""
        if not self.name:
            raise ValueError("Company name cannot be empty")

        # Normalize name
        self.name = " ".join(self.name.split())

    def has_contact_info(self) -> bool:
        """Check if enrichment has contact information"""
        return bool(self.website or self.linkedin)

    def completeness_score(self) -> float:
        """
        Calculate completeness score based on available fields.

        Returns:
            Score between 0.0 and 1.0
        """
        fields = [
            self.website,
            self.linkedin,
            self.industry,
            self.employee_count,
            self.headquarters,
            self.description,
            self.founded_year
        ]

        filled_fields = sum(1 for field in fields if field)
        return filled_fields / len(fields)


@dataclass
class ProcessingResult:
    """
    Represents the complete result of processing an article.

    Attributes:
        request_id: Unique identifier for this processing request
        article: Scraped article content
        investments: List of extracted investments
        enrichments: Dictionary mapping company names to enrichment data
        scraping_method: Method used for scraping
        parsing_method: Method used for parsing
        processing_time_seconds: Total processing time
        errors: List of errors encountered
        warnings: List of warnings
        email_sent: Whether email was successfully sent
        email_error: Email error message if failed
        created_at: Timestamp of processing
    """
    request_id: str
    article: ArticleContent
    investments: List[Investment]
    enrichments: dict[str, EnrichmentData]
    scraping_method: ScrapingMethod
    parsing_method: ParsingMethod
    processing_time_seconds: float
    email_sent: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    email_error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)

    def get_status(self) -> str:
        """
        Determine overall processing status.

        Returns:
            "success", "partial_success", or "failed"
        """
        if self.errors:
            return "failed"

        if self.warnings or not self.email_sent:
            return "partial_success"

        return "success"

    def get_investment_count(self) -> int:
        """Get total number of investments found"""
        return len(self.investments)

    def get_enrichment_success_rate(self) -> float:
        """
        Calculate enrichment success rate.

        Returns:
            Percentage of companies successfully enriched (0.0 - 1.0)
        """
        if not self.enrichments:
            return 0.0

        successful = sum(
            1 for enrichment in self.enrichments.values()
            if enrichment.found
        )

        return successful / len(self.enrichments)

    def get_summary(self) -> dict:
        """Get processing summary"""
        return {
            "request_id": self.request_id,
            "article_title": self.article.title,
            "article_url": self.article.url,
            "investments_found": self.get_investment_count(),
            "enrichment_success_rate": f"{self.get_enrichment_success_rate():.0%}",
            "processing_time": f"{self.processing_time_seconds:.2f}s",
            "status": self.get_status(),
            "email_sent": self.email_sent,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
        }
