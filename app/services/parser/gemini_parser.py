"""
Gemini AI-based parser for investment extraction

Uses Google's Gemini LLM to extract investor-investee relationships
using natural language understanding. More accurate than regex/NER
but slower and requires API calls.
"""
import json
import asyncio
from typing import List, Dict, Any
import google.generativeai as genai
from app.services.parser.base import BaseParser
from app.models.domain import Investment
from app.utils.exceptions import GeminiParserError, InvalidParserResponseError
from app.utils.retry import retry
from app.utils.logger import get_logger

logger = get_logger(__name__)


class GeminiParser(BaseParser):
    """
    Parser using Google's Gemini LLM for investment extraction.

    Strategy:
    1. Send article text to Gemini with structured prompt
    2. Request JSON response with investment data
    3. Parse and validate response
    4. Return Investment objects

    Advantages:
    - High accuracy (understands context and nuance)
    - Handles complex/unusual patterns
    - Can disambiguate entities
    - Works with various writing styles

    Disadvantages:
    - Slower (API latency)
    - Costs money (API usage)
    - Requires internet connection
    """

    PRIORITY = 10  # Highest priority (most accurate)

    # Prompt template for Gemini
    EXTRACTION_PROMPT = """You are an expert at extracting investment and funding information from news articles.

Extract ALL investment/funding announcements from the following TechCrunch article.

For each investment, provide:
- investor: Name of the investor (VC firm, angel investor, or corporate investor)
- investee: Name of the company receiving the investment
- funding_amount: Amount of funding (e.g., "$10M", "$5.5M") or null if not mentioned
- round_type: Type of funding round (e.g., "Series A", "Seed", "Pre-seed") or null if not mentioned
- confidence: Your confidence in this extraction (0.0 to 1.0)

IMPORTANT RULES:
1. Only extract CONFIRMED investments, not rumors or speculation
2. If there are multiple investors, create separate entries for each
3. Use null for missing data, don't make up information
4. The investee is the company RECEIVING money
5. The investor is the entity PROVIDING money
6. If an investor is described as "leading" a round, still create an entry for them

Return your response as a JSON array of objects with this exact structure:
[
  {
    "investor": "Sequoia Capital",
    "investee": "Example Startup",
    "funding_amount": "$10M",
    "round_type": "Series A",
    "confidence": 0.95
  }
]

If NO investments are found, return an empty array: []

Article text:
{article_text}

JSON Response:"""

    def __init__(self, api_key: str, model_name: str = "gemini-pro"):
        """
        Initialize Gemini parser.

        Args:
            api_key: Gemini API key
            model_name: Gemini model to use
        """
        super().__init__()
        self.api_key = api_key
        self.model_name = model_name

        # Configure Gemini
        try:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel(model_name)
            logger.info(f"[GeminiParser] Initialized with model: {model_name}")
        except Exception as e:
            logger.error(f"[GeminiParser] Failed to initialize: {e}")
            raise GeminiParserError(
                f"Failed to initialize Gemini: {str(e)}",
                details={"model": model_name}
            ) from e

    @retry(max_attempts=2, backoff=3.0, exceptions=(Exception,))
    async def parse(self, article_text: str) -> List[Investment]:
        """
        Parse article text using Gemini LLM.

        Args:
            article_text: Article content

        Returns:
            List of Investment objects

        Raises:
            GeminiParserError: If parsing fails
        """
        logger.info(f"[GeminiParser] Parsing {len(article_text)} chars with Gemini")

        try:
            # Truncate article if too long (Gemini has token limits)
            max_chars = 15000
            if len(article_text) > max_chars:
                logger.warning(
                    f"[GeminiParser] Truncating article from {len(article_text)} to {max_chars} chars"
                )
                article_text = article_text[:max_chars] + "..."

            # Create prompt
            prompt = self.EXTRACTION_PROMPT.format(article_text=article_text)

            # Call Gemini API (run in thread since it's blocking)
            response = await asyncio.to_thread(
                self.model.generate_content,
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.1,  # Low temperature for consistent output
                    top_p=0.8,
                    top_k=40,
                    max_output_tokens=2048,
                )
            )

            # Extract text from response
            if not response or not response.text:
                raise GeminiParserError(
                    "Gemini returned empty response",
                    details={"prompt_length": len(prompt)}
                )

            response_text = response.text.strip()

            logger.debug(
                f"[GeminiParser] Gemini response: {response_text[:200]}...",
                extra={"response_length": len(response_text)}
            )

            # Parse JSON response
            investments = self._parse_gemini_response(response_text)

            logger.info(
                f"[GeminiParser] Extracted {len(investments)} investment(s)",
                extra={"investment_count": len(investments)}
            )

            return investments

        except GeminiParserError:
            raise

        except Exception as e:
            logger.error(f"[GeminiParser] Parsing failed: {e}", exc_info=True)
            raise GeminiParserError(
                f"Gemini parsing failed: {str(e)}",
                details={"error": str(e)}
            ) from e

    def _parse_gemini_response(self, response_text: str) -> List[Investment]:
        """
        Parse Gemini's JSON response into Investment objects.

        Args:
            response_text: JSON response from Gemini

        Returns:
            List of Investment objects

        Raises:
            InvalidParserResponseError: If response is invalid
        """
        try:
            # Try to extract JSON from response (Gemini might wrap it in markdown)
            json_text = self._extract_json(response_text)

            # Parse JSON
            data = json.loads(json_text)

            # Validate it's a list
            if not isinstance(data, list):
                raise InvalidParserResponseError(
                    "Gemini response is not a JSON array",
                    details={"response": response_text[:200]}
                )

            # Convert to Investment objects
            investments = []

            for item in data:
                try:
                    investment = self._create_investment_from_dict(item)
                    investments.append(investment)
                except Exception as e:
                    logger.warning(
                        f"[GeminiParser] Failed to create investment from item: {e}",
                        extra={"item": item}
                    )
                    continue

            return investments

        except json.JSONDecodeError as e:
            logger.error(f"[GeminiParser] JSON decode error: {e}")
            raise InvalidParserResponseError(
                f"Failed to parse Gemini JSON response: {str(e)}",
                details={"response": response_text[:500]}
            ) from e

    def _extract_json(self, text: str) -> str:
        """
        Extract JSON from text (handles markdown code blocks).

        Args:
            text: Text potentially containing JSON

        Returns:
            Extracted JSON string
        """
        # Remove markdown code blocks if present
        if "```json" in text:
            # Extract content between ```json and ```
            start = text.find("```json") + 7
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        if "```" in text:
            # Extract content between ``` and ```
            start = text.find("```") + 3
            end = text.find("```", start)
            if end != -1:
                return text[start:end].strip()

        # Try to find JSON array
        if "[" in text and "]" in text:
            start = text.find("[")
            end = text.rfind("]") + 1
            return text[start:end]

        return text.strip()

    def _create_investment_from_dict(self, data: Dict[str, Any]) -> Investment:
        """
        Create Investment object from dictionary.

        Args:
            data: Dictionary with investment data

        Returns:
            Investment object

        Raises:
            ValueError: If required fields missing
        """
        # Validate required fields
        if "investor" not in data or "investee" not in data:
            raise ValueError("Missing required fields: investor or investee")

        # Extract and validate confidence
        confidence = data.get("confidence", 0.8)
        if not isinstance(confidence, (int, float)):
            confidence = 0.8
        confidence = max(0.0, min(1.0, float(confidence)))

        # Create Investment
        investment = Investment(
            investor=str(data["investor"]).strip(),
            investee=str(data["investee"]).strip(),
            funding_amount=data.get("funding_amount"),
            round_type=data.get("round_type"),
            confidence_score=confidence,
            metadata={
                "source": "gemini",
                "model": self.model_name,
            }
        )

        return investment

    def is_available(self) -> bool:
        """Check if Gemini parser is available"""
        return bool(self.api_key and self.model)

    def get_priority(self) -> int:
        """Priority: 10 (highest - most accurate)"""
        return self.PRIORITY
