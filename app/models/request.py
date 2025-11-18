"""
API request models using Pydantic for validation

These models define the structure and validation rules for incoming API requests.
"""
from pydantic import BaseModel, HttpUrl, EmailStr, Field, field_validator
from typing import Optional


class ProcessInvestmentRequest(BaseModel):
    """
    Request model for processing a TechCrunch investment article.

    Attributes:
        techcrunch_url: URL of the TechCrunch article to process
        recipient_email: Email address to send results to
        skip_enrichment: Optional flag to skip Apollo.io enrichment
        skip_email: Optional flag to skip sending email
    """

    techcrunch_url: HttpUrl = Field(
        ...,
        description="URL of the TechCrunch article to process",
        examples=["https://techcrunch.com/2024/01/15/startup-raises-10m-series-a/"],
    )

    recipient_email: EmailStr = Field(
        ...,
        description="Email address to receive the investment report",
        examples=["user@example.com"],
    )

    skip_enrichment: bool = Field(
        default=False,
        description="Skip Apollo.io enrichment (faster but less data)",
    )

    skip_email: bool = Field(
        default=False,
        description="Skip sending email (only return API response)",
    )

    @field_validator("techcrunch_url")
    @classmethod
    def validate_techcrunch_url(cls, v: HttpUrl) -> HttpUrl:
        """
        Validate that URL is from TechCrunch domain.

        Args:
            v: URL to validate

        Returns:
            Validated URL

        Raises:
            ValueError: If URL is not from TechCrunch
        """
        url_str = str(v)
        domain = v.host.lower() if v.host else ""

        # Check if domain is techcrunch.com
        if "techcrunch.com" not in domain:
            raise ValueError(
                f"URL must be from techcrunch.com domain, got: {domain}"
            )

        # Check if URL points to an article (has a path)
        if not v.path or v.path == "/":
            raise ValueError(
                "URL must point to a specific article, not the homepage"
            )

        return v

    @field_validator("recipient_email")
    @classmethod
    def validate_recipient_email(cls, v: str) -> str:
        """
        Additional validation for recipient email.

        Args:
            v: Email to validate

        Returns:
            Validated email

        Raises:
            ValueError: If email is invalid
        """
        # EmailStr already validates format, but we can add custom rules
        if not v or len(v) < 5:
            raise ValueError("Email address is too short")

        if len(v) > 254:  # RFC 5321
            raise ValueError("Email address is too long")

        return v.lower()  # Normalize to lowercase

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "techcrunch_url": "https://techcrunch.com/2024/01/15/example-startup-raises-10m/",
                "recipient_email": "user@example.com",
                "skip_enrichment": False,
                "skip_email": False,
            }
        }


class HealthCheckRequest(BaseModel):
    """
    Optional request model for health check with service verification.

    Attributes:
        check_services: Whether to check external service connectivity
    """

    check_services: bool = Field(
        default=False,
        description="Check connectivity to external services (Gemini, Apollo, Gmail)",
    )


class BatchProcessRequest(BaseModel):
    """
    Request model for batch processing multiple articles (future feature).

    Attributes:
        techcrunch_urls: List of TechCrunch article URLs
        recipient_email: Email address for consolidated report
        max_articles: Maximum number of articles to process
    """

    techcrunch_urls: list[HttpUrl] = Field(
        ...,
        description="List of TechCrunch article URLs to process",
        min_length=1,
        max_length=20,
    )

    recipient_email: EmailStr = Field(
        ...,
        description="Email address to receive consolidated report",
    )

    max_articles: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Maximum number of articles to process",
    )

    @field_validator("techcrunch_urls")
    @classmethod
    def validate_urls(cls, v: list[HttpUrl]) -> list[HttpUrl]:
        """Validate all URLs are from TechCrunch"""
        for url in v:
            domain = url.host.lower() if url.host else ""
            if "techcrunch.com" not in domain:
                raise ValueError(f"All URLs must be from techcrunch.com, got: {domain}")

        return v

    class Config:
        """Pydantic model configuration"""

        json_schema_extra = {
            "example": {
                "techcrunch_urls": [
                    "https://techcrunch.com/2024/01/15/startup-a-raises-10m/",
                    "https://techcrunch.com/2024/01/16/startup-b-raises-5m/",
                ],
                "recipient_email": "user@example.com",
                "max_articles": 5,
            }
        }
