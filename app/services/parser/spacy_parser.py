"""
spaCy NER-based parser for investment extraction

Uses spaCy's Named Entity Recognition and pattern matching to extract
investor-investee relationships from article text.

This is the fast, free option that works well for common patterns.
"""
import re
import asyncio
from typing import List, Dict, Tuple, Optional
from app.services.parser.base import BaseParser
from app.models.domain import Investment
from app.utils.exceptions import SpacyParserError, NoInvestmentsFoundError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class SpacyParser(BaseParser):
    """
    Parser using spaCy NER and pattern matching.

    Strategy:
    1. Use spaCy NER to identify organizations and money entities
    2. Use regex patterns to find investment keywords
    3. Use dependency parsing to find relationships
    4. Calculate confidence scores based on pattern matches

    Advantages:
    - Fast (no API calls)
    - Free (no costs)
    - Good for common patterns

    Disadvantages:
    - May miss complex/unusual patterns
    - Lower accuracy than LLM for ambiguous cases
    """

    # Investment keywords and patterns
    FUNDING_VERBS = [
        "raised", "raises", "secured", "secures", "closed", "closes",
        "received", "receives", "announced", "announces", "landed", "lands",
        "obtains", "obtained", "gets", "got"
    ]

    ROUND_TYPES = [
        "seed", "pre-seed", "series a", "series b", "series c", "series d",
        "series e", "series f", "bridge", "convertible", "safe"
    ]

    INVESTOR_KEYWORDS = [
        "led by", "led", "from", "investors", "participated", "participation",
        "backed by", "backed", "funding from", "investment from"
    ]

    # Regex patterns for investment amounts
    AMOUNT_PATTERN = r'\$(\d+(?:\.\d+)?)\s*(million|billion|M|B|K|thousand)'

    def __init__(self, model_name: str = "en_core_web_lg"):
        """
        Initialize spaCy parser.

        Args:
            model_name: spaCy model to use
        """
        super().__init__()
        self.model_name = model_name
        self.nlp = None

        # Try to load spaCy model
        try:
            import spacy
            self.nlp = spacy.load(model_name)
            logger.info(f"[SpacyParser] Loaded model: {model_name}")
        except Exception as e:
            logger.error(f"[SpacyParser] Failed to load spaCy model: {e}")
            self.nlp = None

    async def parse(self, article_text: str) -> List[Investment]:
        """
        Parse article text to extract investments using spaCy NER.

        Args:
            article_text: Article content

        Returns:
            List of Investment objects

        Raises:
            SpacyParserError: If parsing fails
            NoInvestmentsFoundError: If no investments found
        """
        if not self.nlp:
            raise SpacyParserError("spaCy model not loaded")

        logger.info(f"[SpacyParser] Parsing {len(article_text)} chars")

        try:
            # Process text with spaCy (run in thread since it's CPU-bound)
            doc = await asyncio.to_thread(self.nlp, article_text)

            # Extract investments using multiple strategies
            investments = []

            # Strategy 1: Pattern matching with NER
            pattern_investments = self._extract_with_patterns(doc, article_text)
            investments.extend(pattern_investments)

            # Strategy 2: Sentence-by-sentence analysis
            sentence_investments = self._extract_from_sentences(doc)
            investments.extend(sentence_investments)

            # Deduplicate and merge
            investments = self._deduplicate_investments(investments)

            if not investments:
                logger.warning("[SpacyParser] No investments found")
                raise NoInvestmentsFoundError(
                    "No investment relationships found in article",
                    details={"text_length": len(article_text)}
                )

            logger.info(
                f"[SpacyParser] Found {len(investments)} investment(s)",
                extra={"investment_count": len(investments)}
            )

            return investments

        except NoInvestmentsFoundError:
            raise

        except Exception as e:
            logger.error(f"[SpacyParser] Parsing failed: {e}", exc_info=True)
            raise SpacyParserError(
                f"spaCy parsing failed: {str(e)}",
                details={"error": str(e)}
            ) from e

    def _extract_with_patterns(self, doc, article_text: str) -> List[Investment]:
        """Extract investments using regex patterns and NER"""
        investments = []

        # Find all organizations mentioned
        orgs = [ent.text for ent in doc.ents if ent.label_ == "ORG"]

        # Find funding amounts
        amounts = re.findall(self.AMOUNT_PATTERN, article_text, re.IGNORECASE)

        # Find sentences with funding keywords
        for sent in doc.sents:
            sent_text = sent.text.lower()

            # Check if sentence has funding keywords
            has_funding_verb = any(verb in sent_text for verb in self.FUNDING_VERBS)

            if not has_funding_verb:
                continue

            # Extract organizations from this sentence
            sent_orgs = [ent.text for ent in sent.ents if ent.label_ == "ORG"]

            if len(sent_orgs) < 1:
                continue

            # Determine investee (usually first org mentioned with funding verb)
            investee = sent_orgs[0] if sent_orgs else None

            # Determine investor (org mentioned after investor keywords)
            investor = self._find_investor_in_sentence(sent_text, sent_orgs)

            # Extract funding amount from sentence
            amount_match = re.search(self.AMOUNT_PATTERN, sent.text, re.IGNORECASE)
            funding_amount = None
            if amount_match:
                value, unit = amount_match.groups()
                unit_normalized = unit.upper()[0] if unit else "M"
                funding_amount = f"${value}{unit_normalized}"

            # Extract round type
            round_type = self._extract_round_type(sent_text)

            # Create investment if we have minimum info
            if investee:
                confidence = self._calculate_confidence(
                    investee, investor, funding_amount, round_type, sent_text
                )

                investment = Investment(
                    investee=investee,
                    investor=investor or "Unknown Investor",
                    funding_amount=funding_amount,
                    round_type=round_type,
                    confidence_score=confidence,
                    source_sentence=sent.text[:500]
                )

                investments.append(investment)

        return investments

    def _extract_from_sentences(self, doc) -> List[Investment]:
        """Extract investments by analyzing individual sentences"""
        investments = []

        for sent in doc.sents:
            # Get organizations in sentence
            orgs = [ent.text for ent in sent.ents if ent.label_ == "ORG"]

            if len(orgs) < 1:
                continue

            # Look for funding pattern: "Company raised $X"
            match = re.search(
                r'(\b\w+(?:\s+\w+)*)\s+(?:raised|secured|closed)\s+(\$[\d.]+\s*(?:million|billion|M|B))',
                sent.text,
                re.IGNORECASE
            )

            if match:
                investee = match.group(1)
                amount = match.group(2)

                # Normalize amount
                amount = re.sub(r'\s+', '', amount)
                amount = amount.replace('million', 'M').replace('billion', 'B')

                # Look for investor
                investor_match = re.search(
                    r'(?:from|led by|backed by)\s+([A-Z][A-Za-z\s&]+)',
                    sent.text
                )

                investor = investor_match.group(1).strip() if investor_match else "Unknown"

                investment = Investment(
                    investee=investee,
                    investor=investor,
                    funding_amount=amount,
                    round_type=self._extract_round_type(sent.text.lower()),
                    confidence_score=0.75,
                    source_sentence=sent.text[:500]
                )

                investments.append(investment)

        return investments

    def _find_investor_in_sentence(self, sent_text: str, orgs: List[str]) -> Optional[str]:
        """Find investor in sentence using keywords"""
        for keyword in self.INVESTOR_KEYWORDS:
            if keyword in sent_text:
                # Find org mentioned after keyword
                keyword_pos = sent_text.find(keyword)
                text_after = sent_text[keyword_pos:]

                for org in orgs:
                    if org.lower() in text_after.lower():
                        return org

        # If multiple orgs, second one is likely investor
        if len(orgs) >= 2:
            return orgs[1]

        return None

    def _extract_round_type(self, text: str) -> Optional[str]:
        """Extract funding round type from text"""
        text_lower = text.lower()

        for round_type in self.ROUND_TYPES:
            if round_type in text_lower:
                # Capitalize properly
                if "series" in round_type:
                    letter = round_type.split()[-1].upper()
                    return f"Series {letter}"
                else:
                    return round_type.title()

        return None

    def _calculate_confidence(
        self,
        investee: str,
        investor: Optional[str],
        amount: Optional[str],
        round_type: Optional[str],
        sentence: str
    ) -> float:
        """
        Calculate confidence score based on extracted data quality.

        Args:
            investee: Investee name
            investor: Investor name
            amount: Funding amount
            round_type: Round type
            sentence: Source sentence

        Returns:
            Confidence score (0.0 - 1.0)
        """
        confidence = 0.5  # Base confidence

        # Boost for having investor
        if investor and investor != "Unknown Investor":
            confidence += 0.2

        # Boost for having amount
        if amount:
            confidence += 0.15

        # Boost for having round type
        if round_type:
            confidence += 0.1

        # Boost for clear funding keywords
        sentence_lower = sentence.lower()
        if any(verb in sentence_lower for verb in ["raised", "secured", "closed"]):
            confidence += 0.05

        return min(confidence, 1.0)

    def _deduplicate_investments(self, investments: List[Investment]) -> List[Investment]:
        """Remove duplicate investments"""
        seen = set()
        unique = []

        for inv in investments:
            # Create key from investee and investor
            key = f"{inv.investee.lower()}:{inv.investor.lower()}"

            if key not in seen:
                seen.add(key)
                unique.append(inv)

        return unique

    def is_available(self) -> bool:
        """Check if spaCy parser is available"""
        return self.nlp is not None

    def get_priority(self) -> int:
        """Priority: 20 (after LLM)"""
        return 20
