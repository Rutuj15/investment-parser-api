"""
Custom exception hierarchy for Investment Parser API

All application-specific exceptions inherit from InvestmentParserError
to allow easy identification and handling of application errors.
"""


class InvestmentParserError(Exception):
    """Base exception for all Investment Parser errors"""

    def __init__(self, message: str, details: dict = None):
        self.message = message
        self.details = details or {}
        super().__init__(self.message)


# ============================================================================
# Scraping Exceptions
# ============================================================================


class ScraperError(InvestmentParserError):
    """Base exception for all scraping errors"""
    pass


class JinaScraperError(ScraperError):
    """Jina Reader API specific errors"""
    pass


class TrafilaturaError(ScraperError):
    """Trafilatura scraping errors"""
    pass


class BeautifulSoupError(ScraperError):
    """BeautifulSoup scraping errors"""
    pass


class ScraperTimeoutError(ScraperError):
    """Scraper timeout exceeded"""
    pass


class InvalidURLError(ScraperError):
    """Invalid or non-TechCrunch URL provided"""
    pass


class ArticleNotFoundError(ScraperError):
    """Article not found (404) or access denied"""
    pass


# ============================================================================
# Parsing Exceptions
# ============================================================================


class ParserError(InvestmentParserError):
    """Base exception for parsing errors"""
    pass


class GeminiParserError(ParserError):
    """Gemini API specific errors"""
    pass


class SpacyParserError(ParserError):
    """spaCy NER parsing errors"""
    pass


class NoInvestmentsFoundError(ParserError):
    """No investment data could be extracted from article"""
    pass


class InvalidParserResponseError(ParserError):
    """Parser returned invalid/malformed data"""
    pass


# ============================================================================
# Enrichment Exceptions
# ============================================================================


class EnrichmentError(InvestmentParserError):
    """Base exception for enrichment errors"""
    pass


class ApolloAPIError(EnrichmentError):
    """Apollo.io API errors"""
    pass


class ApolloRateLimitError(ApolloAPIError):
    """Apollo.io rate limit exceeded"""
    pass


class ApolloNotFoundError(ApolloAPIError):
    """Company not found in Apollo.io database"""
    pass


class ApolloAuthenticationError(ApolloAPIError):
    """Invalid Apollo.io API key"""
    pass


class ApolloQuotaExceededError(ApolloAPIError):
    """Apollo.io monthly quota exceeded"""
    pass


# ============================================================================
# Email Exceptions
# ============================================================================


class EmailError(InvestmentParserError):
    """Base exception for email errors"""
    pass


class EmailAuthError(EmailError):
    """Email authentication failed"""
    pass


class EmailSendError(EmailError):
    """Failed to send email"""
    pass


class InvalidRecipientError(EmailError):
    """Invalid email recipient"""
    pass


# ============================================================================
# Validation Exceptions
# ============================================================================


class ValidationError(InvestmentParserError):
    """Input validation errors"""
    pass


class ConfigurationError(InvestmentParserError):
    """Application configuration errors"""
    pass
