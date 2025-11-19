"""
API response models using Pydantic

These models define the structure of API responses returned to clients.
"""
from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, List, Literal
from datetime import datetime


class InvestmentDetail(BaseModel):
    """
    Detailed information about a single investment.

    Attributes:
        investor: Name of the investor
        investor_website: Investor's website URL
        investor_linkedin: Investor's LinkedIn company page
        investor_enrichment_source: Source of investor enrichment data
        investee: Name of the company receiving investment
        investee_website: Investee's website URL
        investee_linkedin: Investee's LinkedIn company page
        investee_enrichment_source: Source of investee enrichment data
        funding_amount: Amount of funding (e.g., "$10M")
        round_type: Type of funding round (e.g., "Series A")
        confidence_score: Confidence in extraction (0.0 - 1.0)
        additional_investors: List of co-investors
        date_announced: Date investment was announced
    """

    investor: str = Field(..., description="Name of the investor")

    investor_website: Optional[str] = Field(
        None, description="Investor's website URL"
    )

    investor_linkedin: Optional[str] = Field(
        None, description="Investor's LinkedIn company page"
    )

    investor_enrichment_source: str = Field(
        "not_found", description="Source of investor data (apollo, parallel_ai, apollo,parallel_ai, not_found)"
    )

    investor_enrichment_breakdown: dict = Field(
        default_factory=dict, description="Field-level source tracking for investor (e.g., {'website': 'apollo', 'linkedin': 'parallel_ai'})"
    )

    investee: str = Field(..., description="Company receiving investment")

    investee_website: Optional[str] = Field(
        None, description="Investee's website URL"
    )

    investee_linkedin: Optional[str] = Field(
        None, description="Investee's LinkedIn company page"
    )

    investee_enrichment_source: str = Field(
        "not_found", description="Source of investee data (apollo, parallel_ai, apollo,parallel_ai, not_found)"
    )

    investee_enrichment_breakdown: dict = Field(
        default_factory=dict, description="Field-level source tracking for investee (e.g., {'website': 'apollo', 'linkedin': 'parallel_ai'})"
    )

    funding_amount: Optional[str] = Field(
        None, description="Funding amount (e.g., '$10M')"
    )

    round_type: Optional[str] = Field(
        None, description="Funding round type (e.g., 'Series A')"
    )

    confidence_score: float = Field(
        ..., ge=0.0, le=1.0, description="Confidence in extraction accuracy"
    )

    additional_investors: List[str] = Field(
        default_factory=list, description="List of co-investors"
    )

    date_announced: Optional[str] = Field(
        None, description="Date investment was announced"
    )

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "investor": "Sequoia Capital",
                "investor_website": "https://www.sequoiacap.com",
                "investor_linkedin": "https://www.linkedin.com/company/sequoia-capital",
                "investor_enrichment_source": "apollo",
                "investor_enrichment_breakdown": {
                    "website": "apollo",
                    "linkedin": "apollo",
                    "industry": "apollo"
                },
                "investee": "Example Startup Inc.",
                "investee_website": "https://www.examplestartup.com",
                "investee_linkedin": "https://www.linkedin.com/company/example-startup",
                "investee_enrichment_source": "apollo,parallel_ai",
                "investee_enrichment_breakdown": {
                    "website": "apollo",
                    "linkedin": "parallel_ai",
                    "industry": "apollo",
                    "employee_count": "apollo"
                },
                "funding_amount": "$10M",
                "round_type": "Series A",
                "confidence_score": 0.95,
                "additional_investors": ["Andreessen Horowitz", "Y Combinator"],
                "date_announced": "2024-01-15",
            }
        }


class ProcessInvestmentResponse(BaseModel):
    """
    Response for processing a single investment article.

    Attributes:
        request_id: Unique identifier for this request
        status: Processing status (success, partial_success, failed)
        article_title: Title of the processed article
        article_url: URL of the processed article
        article_published_date: Publication date of the article
        investments: List of extracted investments with enrichment data
        scraping_method: Method used for scraping
        parsing_method: Method used for parsing
        email_sent: Whether email was successfully sent
        email_error: Error message if email failed
        processing_time_seconds: Total processing time
        warnings: List of warnings encountered
        errors: List of errors encountered
        metadata: Additional metadata
    """

    request_id: str = Field(..., description="Unique request identifier")

    status: Literal["success", "partial_success", "failed"] = Field(
        ..., description="Processing status"
    )

    article_title: str = Field(..., description="Article title")

    article_url: str = Field(..., description="Article URL")

    article_published_date: Optional[str] = Field(
        None, description="Article publication date"
    )

    article_text: Optional[str] = Field(
        None, description="Cleaned article text content"
    )

    article_text_source: Optional[str] = Field(
        None, description="Source of article text (jina_reader, trafilatura, beautifulsoup)"
    )

    investments: List[InvestmentDetail] = Field(
        default_factory=list, description="Extracted investments"
    )

    scraping_method: str = Field(..., description="Scraping method used")

    parsing_method: str = Field(..., description="Parsing method used")

    email_sent: bool = Field(..., description="Whether email was sent")

    email_error: Optional[str] = Field(None, description="Email error if failed")

    processing_time_seconds: float = Field(
        ..., description="Total processing time in seconds"
    )

    warnings: List[str] = Field(default_factory=list, description="Warnings")

    errors: List[str] = Field(default_factory=list, description="Errors")

    metadata: dict = Field(
        default_factory=dict, description="Additional metadata"
    )

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
                "status": "success",
                "article_title": "Example Startup raises $10M Series A",
                "article_url": "https://techcrunch.com/2024/01/15/example-startup-raises-10m/",
                "article_published_date": "2024-01-15",
                "article_text": "Example Startup, a leading AI company, announced today...",
                "article_text_source": "jina_reader",
                "investments": [
                    {
                        "investor": "Sequoia Capital",
                        "investor_website": "https://www.sequoiacap.com",
                        "investor_linkedin": "https://www.linkedin.com/company/sequoia-capital",
                        "investee": "Example Startup Inc.",
                        "investee_website": "https://www.examplestartup.com",
                        "investee_linkedin": "https://www.linkedin.com/company/example-startup",
                        "funding_amount": "$10M",
                        "round_type": "Series A",
                        "confidence_score": 0.95,
                        "additional_investors": [],
                        "date_announced": "2024-01-15",
                    }
                ],
                "scraping_method": "trafilatura",
                "parsing_method": "hybrid",
                "email_sent": True,
                "email_error": None,
                "processing_time_seconds": 12.5,
                "warnings": [],
                "errors": [],
                "metadata": {},
            }
        }


class HealthCheckResponse(BaseModel):
    """
    Health check response.

    Attributes:
        status: Service status (healthy, degraded, unhealthy)
        version: Application version
        timestamp: Current server timestamp
        services: Status of external services
    """

    status: Literal["healthy", "degraded", "unhealthy"] = Field(
        ..., description="Overall service status"
    )

    version: str = Field(..., description="Application version")

    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Server timestamp"
    )

    services: dict = Field(
        default_factory=dict,
        description="Status of external services (Gemini, Apollo, etc.)",
    )

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "status": "healthy",
                "version": "1.0.0",
                "timestamp": "2024-01-15T10:30:00Z",
                "services": {
                    "gemini": "available",
                    "apollo": "available",
                    "gmail": "available",
                },
            }
        }


class ErrorResponse(BaseModel):
    """
    Error response model.

    Attributes:
        error: Error type/category
        message: Human-readable error message
        details: Additional error details
        request_id: Request ID if available
        timestamp: Error timestamp
    """

    error: str = Field(..., description="Error type")

    message: str = Field(..., description="Error message")

    details: Optional[dict] = Field(None, description="Additional error details")

    request_id: Optional[str] = Field(None, description="Request ID")

    timestamp: datetime = Field(
        default_factory=datetime.utcnow, description="Error timestamp"
    )

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "error": "ScraperError",
                "message": "Failed to scrape article: Connection timeout",
                "details": {
                    "url": "https://techcrunch.com/article/",
                    "timeout": 30,
                },
                "request_id": "550e8400-e29b-41d4-a716-446655440000",
                "timestamp": "2024-01-15T10:30:00Z",
            }
        }


class BatchProcessResponse(BaseModel):
    """
    Response for batch processing multiple articles (future feature).

    Attributes:
        request_id: Unique batch request identifier
        status: Overall batch status
        total_articles: Total number of articles to process
        processed_articles: Number successfully processed
        failed_articles: Number failed
        results: List of individual article results
        processing_time_seconds: Total batch processing time
        email_sent: Whether consolidated email was sent
    """

    request_id: str = Field(..., description="Batch request identifier")

    status: Literal["success", "partial_success", "failed"] = Field(
        ..., description="Overall batch status"
    )

    total_articles: int = Field(..., description="Total articles to process")

    processed_articles: int = Field(..., description="Successfully processed")

    failed_articles: int = Field(..., description="Failed to process")

    results: List[ProcessInvestmentResponse] = Field(
        default_factory=list, description="Individual results"
    )

    processing_time_seconds: float = Field(
        ..., description="Total processing time"
    )

    email_sent: bool = Field(..., description="Whether email was sent")

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "request_id": "batch-550e8400-e29b-41d4-a716-446655440000",
                "status": "success",
                "total_articles": 5,
                "processed_articles": 5,
                "failed_articles": 0,
                "results": [],
                "processing_time_seconds": 45.2,
                "email_sent": True,
            }
        }
