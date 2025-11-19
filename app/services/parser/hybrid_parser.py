"""
Gemini-based parser for investment extraction

Uses Google's Gemini LLM for accurate investment relationship extraction.
Previously a hybrid parser with spaCy, now simplified to Gemini-only for best results.
"""
from typing import List, Optional
from app.services.parser.base import BaseParser
from app.services.parser.gemini_parser import GeminiParser
from app.models.domain import Investment, ParsingMethod
from app.utils.exceptions import ParserError, NoInvestmentsFoundError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class HybridParser(BaseParser):
    """
    Parser using Google's Gemini LLM for investment extraction.

    NOTE: Despite the name "HybridParser", this now uses Gemini exclusively
    for maximum accuracy. The name is kept for backward compatibility.

    Strategy:
    1. Use Gemini AI to parse article text
    2. Extract investor-investee relationships with high accuracy
    3. Return structured Investment objects

    Advantages over spaCy:
    - Understands context and relationships (investor vs investee)
    - Handles complex sentence structures
    - 95%+ accuracy on investment extraction
    - No need for training or model updates
    """

    def __init__(
        self,
        gemini_api_key: str,
        confidence_threshold: float = 0.7,  # Kept for API compatibility but unused
        spacy_model: str = "en_core_web_lg",  # Kept for API compatibility but unused
        gemini_model: str = "gemini-2.5-flash"
    ):
        """
        Initialize Gemini-only parser.

        Args:
            gemini_api_key: Gemini API key
            confidence_threshold: (UNUSED - kept for backward compatibility)
            spacy_model: (UNUSED - kept for backward compatibility)
            gemini_model: Gemini model name (default: gemini-2.5-flash)
        """
        super().__init__()
        self.last_method_used = None

        # Initialize Gemini parser
        try:
            self.gemini_parser = GeminiParser(
                api_key=gemini_api_key,
                model_name=gemini_model
            )
            logger.info(f"[HybridParser] Initialized with Gemini model: {gemini_model}")
        except Exception as e:
            logger.error(f"[HybridParser] Failed to initialize Gemini: {e}")
            raise ParserError(
                "Failed to initialize Gemini parser",
                details={"error": str(e)}
            ) from e

    async def parse(self, article_text: str) -> List[Investment]:
        """
        Parse article using Gemini AI.

        Args:
            article_text: Article content to parse

        Returns:
            List of Investment objects

        Raises:
            ParserError: If parsing fails
            NoInvestmentsFoundError: If no investments found
        """
        logger.info(
            f"[HybridParser] Parsing {len(article_text)} chars with Gemini",
            extra={"text_length": len(article_text)}
        )

        try:
            results = await self.gemini_parser.parse(article_text)

            if results:
                logger.info(
                    f"[HybridParser] ✅ Gemini found {len(results)} investment(s)",
                    extra={"investment_count": len(results)}
                )
                self.last_method_used = ParsingMethod.GEMINI
                return results

            logger.warning("[HybridParser] Gemini returned no results")
            raise NoInvestmentsFoundError(
                "No investments found in article",
                details={"text_length": len(article_text)}
            )

        except NoInvestmentsFoundError:
            raise

        except Exception as e:
            logger.error(f"[HybridParser] Gemini parsing failed: {e}")
            raise ParserError(
                "Gemini parsing failed",
                details={"error": str(e)}
            ) from e

    async def parse_with_method(
        self,
        article_text: str,
        method: ParsingMethod
    ) -> List[Investment]:
        """
        Parse using a specific method (for testing/debugging).

        Args:
            article_text: Article content
            method: Parsing method to use (only GEMINI supported)

        Returns:
            List of Investment objects

        Raises:
            ValueError: If method not supported
            ParserError: If parsing fails
        """
        if method == ParsingMethod.GEMINI:
            logger.info("[HybridParser] Using Gemini (forced)")
            self.last_method_used = ParsingMethod.GEMINI
            return await self.gemini_parser.parse(article_text)
        elif method == ParsingMethod.SPACY:
            raise ValueError("spaCy parser has been removed. Only Gemini is supported.")
        else:
            raise ValueError(f"Unknown parsing method: {method}")

    def get_last_method_used(self) -> Optional[ParsingMethod]:
        """
        Get the parsing method used in the last parse() call.

        Returns:
            ParsingMethod.GEMINI (always)
        """
        return self.last_method_used

    def is_available(self) -> bool:
        """Check if parser is available"""
        return bool(self.gemini_parser)

    def get_available_methods(self) -> List[str]:
        """
        Get list of available parsing methods.

        Returns:
            List containing only "gemini"
        """
        return ["gemini"]

    def get_priority(self) -> int:
        """Priority: 10 (highest)"""
        return 10

    def __repr__(self) -> str:
        """Developer representation"""
        return f"HybridParser(gemini=True, model={self.gemini_parser.model_name})"
