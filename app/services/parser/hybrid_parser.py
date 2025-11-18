"""
Hybrid parser combining spaCy and Gemini

Intelligently combines fast pattern matching with accurate LLM parsing.
Uses spaCy first, falls back to Gemini if confidence is low or no results found.
"""
from typing import List, Optional
from app.services.parser.base import BaseParser
from app.services.parser.spacy_parser import SpacyParser
from app.services.parser.gemini_parser import GeminiParser
from app.models.domain import Investment, ParsingMethod
from app.utils.exceptions import ParserError, NoInvestmentsFoundError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class HybridParser(BaseParser):
    """
    Hybrid parser combining spaCy NER and Gemini LLM.

    Strategy:
    1. Try spaCy first (fast, free, good for common patterns)
    2. If spaCy confidence < threshold or no results, use Gemini
    3. If both fail, raise NoInvestmentsFoundError

    This provides the best balance of speed, cost, and accuracy.
    """

    def __init__(
        self,
        gemini_api_key: str,
        confidence_threshold: float = 0.7,
        spacy_model: str = "en_core_web_lg",
        gemini_model: str = "gemini-pro"
    ):
        """
        Initialize hybrid parser.

        Args:
            gemini_api_key: Gemini API key
            confidence_threshold: Minimum confidence for spaCy (0.0-1.0)
            spacy_model: spaCy model name
            gemini_model: Gemini model name
        """
        super().__init__()
        self.confidence_threshold = confidence_threshold
        self.last_method_used = None

        # Initialize parsers
        self.spacy_parser = None
        self.gemini_parser = None

        # Try to initialize spaCy
        try:
            self.spacy_parser = SpacyParser(model_name=spacy_model)
            if not self.spacy_parser.is_available():
                logger.warning("[HybridParser] spaCy not available")
                self.spacy_parser = None
            else:
                logger.info("[HybridParser] spaCy parser initialized")
        except Exception as e:
            logger.warning(f"[HybridParser] Failed to initialize spaCy: {e}")
            self.spacy_parser = None

        # Initialize Gemini
        try:
            self.gemini_parser = GeminiParser(
                api_key=gemini_api_key,
                model_name=gemini_model
            )
            logger.info("[HybridParser] Gemini parser initialized")
        except Exception as e:
            logger.error(f"[HybridParser] Failed to initialize Gemini: {e}")
            raise ParserError(
                "Failed to initialize Gemini parser",
                details={"error": str(e)}
            ) from e

        # Ensure at least one parser is available
        if not self.spacy_parser and not self.gemini_parser:
            raise ParserError("No parsers available (both spaCy and Gemini failed)")

        logger.info(
            f"[HybridParser] Initialized "
            f"(spaCy: {bool(self.spacy_parser)}, "
            f"Gemini: {bool(self.gemini_parser)}, "
            f"threshold: {confidence_threshold})"
        )

    async def parse(self, article_text: str) -> List[Investment]:
        """
        Parse article using hybrid strategy.

        Args:
            article_text: Article content to parse

        Returns:
            List of Investment objects

        Raises:
            ParserError: If parsing fails
            NoInvestmentsFoundError: If no investments found
        """
        logger.info(
            f"[HybridParser] Parsing {len(article_text)} chars",
            extra={"text_length": len(article_text)}
        )

        # Strategy 1: Try spaCy first (fast and free)
        if self.spacy_parser:
            try:
                logger.info("[HybridParser] Attempting spaCy extraction...")
                spacy_results = await self.spacy_parser.parse(article_text)

                # Check if results are high confidence
                if spacy_results:
                    avg_confidence = sum(inv.confidence_score for inv in spacy_results) / len(spacy_results)

                    logger.info(
                        f"[HybridParser] spaCy found {len(spacy_results)} investment(s) "
                        f"with avg confidence {avg_confidence:.2f}",
                        extra={
                            "investment_count": len(spacy_results),
                            "avg_confidence": avg_confidence,
                        }
                    )

                    # If confidence is high enough, use spaCy results
                    if avg_confidence >= self.confidence_threshold:
                        logger.info(
                            f"[HybridParser] ✅ Using spaCy results "
                            f"(confidence {avg_confidence:.2f} >= {self.confidence_threshold})"
                        )
                        self.last_method_used = ParsingMethod.SPACY
                        return spacy_results

                    logger.info(
                        f"[HybridParser] spaCy confidence too low "
                        f"({avg_confidence:.2f} < {self.confidence_threshold}), "
                        f"falling back to Gemini"
                    )

            except NoInvestmentsFoundError:
                logger.info("[HybridParser] spaCy found no investments, trying Gemini")

            except Exception as e:
                logger.warning(f"[HybridParser] spaCy parsing failed: {e}")

        # Strategy 2: Use Gemini (more accurate, costs API usage)
        if self.gemini_parser:
            try:
                logger.info("[HybridParser] Using Gemini for extraction...")
                gemini_results = await self.gemini_parser.parse(article_text)

                if gemini_results:
                    logger.info(
                        f"[HybridParser] ✅ Gemini found {len(gemini_results)} investment(s)",
                        extra={"investment_count": len(gemini_results)}
                    )
                    self.last_method_used = ParsingMethod.GEMINI
                    return gemini_results

                logger.warning("[HybridParser] Gemini returned no results")

            except Exception as e:
                logger.error(f"[HybridParser] Gemini parsing failed: {e}")
                raise ParserError(
                    "Gemini parsing failed",
                    details={"error": str(e)}
                ) from e

        # Both strategies failed or returned no results
        logger.error("[HybridParser] All parsing strategies failed")
        raise NoInvestmentsFoundError(
            "No investments found in article using any parsing method",
            details={"text_length": len(article_text)}
        )

    async def parse_with_method(
        self,
        article_text: str,
        method: ParsingMethod
    ) -> List[Investment]:
        """
        Parse using a specific method (for testing/debugging).

        Args:
            article_text: Article content
            method: Parsing method to use

        Returns:
            List of Investment objects

        Raises:
            ValueError: If method not available
            ParserError: If parsing fails
        """
        if method == ParsingMethod.SPACY:
            if not self.spacy_parser:
                raise ValueError("spaCy parser not available")
            logger.info("[HybridParser] Using spaCy (forced)")
            self.last_method_used = ParsingMethod.SPACY
            return await self.spacy_parser.parse(article_text)

        elif method == ParsingMethod.GEMINI:
            if not self.gemini_parser:
                raise ValueError("Gemini parser not available")
            logger.info("[HybridParser] Using Gemini (forced)")
            self.last_method_used = ParsingMethod.GEMINI
            return await self.gemini_parser.parse(article_text)

        else:
            raise ValueError(f"Unknown parsing method: {method}")

    def get_last_method_used(self) -> Optional[ParsingMethod]:
        """
        Get the parsing method used in the last parse() call.

        Returns:
            ParsingMethod or None
        """
        return self.last_method_used

    def is_available(self) -> bool:
        """Check if hybrid parser is available"""
        return bool(self.gemini_parser)  # At minimum, need Gemini

    def get_available_methods(self) -> List[str]:
        """
        Get list of available parsing methods.

        Returns:
            List of method names
        """
        methods = []
        if self.spacy_parser:
            methods.append("spacy")
        if self.gemini_parser:
            methods.append("gemini")
        return methods

    def get_priority(self) -> int:
        """Priority: 10 (use hybrid by default)"""
        return 10

    def __repr__(self) -> str:
        """Developer representation"""
        return (
            f"HybridParser("
            f"spacy={bool(self.spacy_parser)}, "
            f"gemini={bool(self.gemini_parser)}, "
            f"threshold={self.confidence_threshold})"
        )
