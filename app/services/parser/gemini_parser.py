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

Extract ALL investment/funding rounds mentioned in the following TechCrunch article, including both NEW announcements and historical context.

For each investment round, provide:
- investor: Name of the LEAD investor (the firm/person that led the round)
- investee: Name of the company receiving the investment
- funding_amount: Amount of funding (e.g., "$10M", "$5.5M") or null if not mentioned
- round_type: Type of funding round (e.g., "Series A", "Seed", "Pre-seed") or null if not mentioned
- additional_investors: Array of co-investor names (excluding the lead)
- date_announced: Date or year mentioned (e.g., "2024-12-09", "2022", null if not mentioned)
- confidence: Your confidence in this extraction (0.0 to 1.0)

CRITICAL RULES:
1. Create ONE entry per funding round, not one entry per investor
2. List the lead investor in "investor" field (look for "led by", "lead investor")
3. List ALL other investors in "additional_investors" array - look for phrases like:
   - "with participation from X"
   - "alongside X and Y"
   - "joined by X"
   - "including X, Y, and Z"
   - "angel investor X"
4. NEVER use "None", "null", "N/A", or empty strings as investor names - use the actual investor name or skip if unknown
5. Only extract CONFIRMED investments, not rumors or possibilities
6. If investor is unknown, skip the entry entirely (return null for investor field)
7. The investee is the company RECEIVING money
8. The investor is the entity PROVIDING money
9. Include both new announcements and historical rounds mentioned in the article

Return your response as a JSON array of objects with this exact structure:
[
  {{
    "investor": "Sequoia Capital",
    "investee": "Example Startup",
    "funding_amount": "$10M",
    "round_type": "Series A",
    "additional_investors": ["Andreessen Horowitz", "Y Combinator"],
    "date_announced": "2024-01-15",
    "confidence": 0.95
  }}
]

EXAMPLE - Article says: "Company X raised $30M Series C led by Zeev Ventures, with participation from Seven Seven Six, and angel investor Sam Lessin. The company previously raised $35M Series B in 2022."

CORRECT OUTPUT:
[
  {{
    "investor": "Zeev Ventures",
    "investee": "Company X",
    "funding_amount": "$30M",
    "round_type": "Series C",
    "additional_investors": ["Seven Seven Six", "Sam Lessin"],
    "date_announced": null,
    "confidence": 0.95
  }},
  {{
    "investor": null,
    "investee": "Company X",
    "funding_amount": "$35M",
    "round_type": "Series B",
    "additional_investors": [],
    "date_announced": "2022",
    "confidence": 0.8
  }}
]

If NO investments are found, return an empty array: []

Article text:
{article_text}

JSON Response:"""

    def __init__(self, api_key: str, model_name: str = "gemini-2.5-flash"):
        """
        Initialize Gemini parser.

        Args:
            api_key: Gemini API key
            model_name: Gemini model to use (default: gemini-2.5-flash)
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
        logger.info(f"[GeminiParser] Parsing {len(article_text)} chars")

        try:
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
            if not response:
                raise GeminiParserError(
                    "Gemini returned no response",
                    details={"prompt_length": len(prompt)}
                )

            # Check if response was blocked by safety filters
            if not response.candidates:
                raise GeminiParserError(
                    "Gemini response was blocked (no candidates)",
                    details={"prompt_length": len(prompt)}
                )

            candidate = response.candidates[0]

            # Check finish_reason (2 = SAFETY, 3 = RECITATION, etc.)
            if candidate.finish_reason not in [0, 1]:  # 0=UNSPECIFIED, 1=STOP (success)
                raise GeminiParserError(
                    f"Gemini response blocked: finish_reason={candidate.finish_reason}",
                    details={
                        "finish_reason": candidate.finish_reason,
                        "safety_ratings": str(candidate.safety_ratings) if hasattr(candidate, 'safety_ratings') else None
                    }
                )

            # Now safe to access text
            if not response.text or not response.text.strip():
                raise GeminiParserError(
                    "Gemini returned empty response text",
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
            ValueError: If required fields missing or invalid
        """
        # Validate required fields
        if "investor" not in data or "investee" not in data:
            raise ValueError("Missing required fields: investor or investee")

        # Skip if investor is None/null (historical round without known lead investor)
        investor = data.get("investor")
        if investor is None or str(investor).lower() in ["none", "null", "n/a", ""]:
            raise ValueError(f"Invalid investor: {investor} - skipping entry")

        investee = data.get("investee")
        if not investee or str(investee).lower() in ["none", "null", "n/a", ""]:
            raise ValueError(f"Invalid investee: {investee}")

        # Extract and validate confidence
        confidence = data.get("confidence", 0.8)
        if not isinstance(confidence, (int, float)):
            confidence = 0.8
        confidence = max(0.0, min(1.0, float(confidence)))

        # Extract additional investors (co-investors)
        additional_investors = data.get("additional_investors", [])
        if not isinstance(additional_investors, list):
            additional_investors = []

        # Extract date announced
        date_announced = data.get("date_announced")

        # Create Investment
        investment = Investment(
            investor=str(investor).strip(),
            investee=str(investee).strip(),
            funding_amount=data.get("funding_amount"),
            round_type=data.get("round_type"),
            confidence_score=confidence,
            additional_investors=additional_investors,
            date_announced=date_announced,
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
