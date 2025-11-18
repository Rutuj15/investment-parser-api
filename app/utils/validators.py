"""
Input validation utilities for Investment Parser API

Provides validation functions for URLs, emails, and other input data
to ensure data integrity and security.
"""
import re
from typing import Optional
from urllib.parse import urlparse
from .exceptions import ValidationError, InvalidURLError


def validate_techcrunch_url(url: str, strict: bool = True) -> bool:
    """
    Validate if URL is a valid TechCrunch article URL.

    Args:
        url: URL to validate
        strict: If True, only allow techcrunch.com domain

    Returns:
        True if valid, raises ValidationError otherwise

    Raises:
        InvalidURLError: If URL is invalid or not from TechCrunch
    """
    if not url or not isinstance(url, str):
        raise InvalidURLError("URL must be a non-empty string")

    try:
        parsed = urlparse(url)
    except Exception as e:
        raise InvalidURLError(f"Invalid URL format: {e}")

    # Check scheme
    if parsed.scheme not in ["http", "https"]:
        raise InvalidURLError("URL must use http or https protocol")

    # Check domain
    domain = parsed.netloc.lower()

    if strict:
        # Strict mode: only techcrunch.com
        if not (domain == "techcrunch.com" or domain == "www.techcrunch.com"):
            raise InvalidURLError("URL must be from techcrunch.com")
    else:
        # Lenient mode: allow any domain containing techcrunch
        if "techcrunch" not in domain:
            raise InvalidURLError("URL must be from a TechCrunch domain")

    # Check if it has a path (not just homepage)
    if not parsed.path or parsed.path == "/":
        raise InvalidURLError("URL must point to a specific article, not homepage")

    return True


def validate_email(email: str) -> bool:
    """
    Validate email address format.

    Args:
        email: Email address to validate

    Returns:
        True if valid, raises ValidationError otherwise

    Raises:
        ValidationError: If email format is invalid
    """
    if not email or not isinstance(email, str):
        raise ValidationError("Email must be a non-empty string")

    # RFC 5322 compliant regex (simplified)
    email_pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"

    if not re.match(email_pattern, email):
        raise ValidationError(f"Invalid email format: {email}")

    return True


def sanitize_text(text: str, max_length: Optional[int] = None) -> str:
    """
    Sanitize text input by removing/escaping dangerous characters.

    Args:
        text: Text to sanitize
        max_length: Optional maximum length (truncates if exceeded)

    Returns:
        Sanitized text
    """
    if not isinstance(text, str):
        return ""

    # Remove null bytes
    text = text.replace("\x00", "")

    # Normalize whitespace
    text = " ".join(text.split())

    # Truncate if needed
    if max_length and len(text) > max_length:
        text = text[:max_length] + "..."

    return text


def validate_api_key(api_key: str, min_length: int = 10) -> bool:
    """
    Validate API key format.

    Args:
        api_key: API key to validate
        min_length: Minimum required length

    Returns:
        True if valid, raises ValidationError otherwise

    Raises:
        ValidationError: If API key is invalid
    """
    if not api_key or not isinstance(api_key, str):
        raise ValidationError("API key must be a non-empty string")

    if len(api_key) < min_length:
        raise ValidationError(f"API key must be at least {min_length} characters")

    # Check for suspicious patterns (all same character, sequential, etc.)
    if len(set(api_key)) < 5:
        raise ValidationError("API key appears invalid (too few unique characters)")

    return True


def validate_funding_amount(amount: str) -> Optional[str]:
    """
    Validate and normalize funding amount string.

    Args:
        amount: Funding amount (e.g., "$10M", "$5.5 million", "500K")

    Returns:
        Normalized amount string or None if invalid
    """
    if not amount:
        return None

    # Remove whitespace
    amount = amount.strip()

    # Pattern for funding amounts
    # Matches: $10M, $5.5M, $500K, $1B, etc.
    pattern = r"^\$?(\d+\.?\d*)\s*(M|million|K|thousand|B|billion)?"

    match = re.match(pattern, amount, re.IGNORECASE)
    if not match:
        return None

    value, unit = match.groups()

    # Normalize unit
    if unit:
        unit = unit.upper()
        if unit.startswith("MIL"):
            unit = "M"
        elif unit.startswith("THOU"):
            unit = "K"
        elif unit.startswith("BIL"):
            unit = "B"

    # Return normalized format
    if unit:
        return f"${value}{unit}"
    else:
        return f"${value}"


def validate_confidence_score(score: float) -> bool:
    """
    Validate confidence score is between 0 and 1.

    Args:
        score: Confidence score to validate

    Returns:
        True if valid, raises ValidationError otherwise

    Raises:
        ValidationError: If score is out of range
    """
    if not isinstance(score, (int, float)):
        raise ValidationError("Confidence score must be a number")

    if not 0 <= score <= 1:
        raise ValidationError("Confidence score must be between 0 and 1")

    return True


def extract_domain(url: str) -> Optional[str]:
    """
    Extract domain name from URL.

    Args:
        url: URL to extract domain from

    Returns:
        Domain name or None if invalid
    """
    try:
        parsed = urlparse(url)
        return parsed.netloc.lower()
    except Exception:
        return None


def is_valid_http_status(status_code: int) -> bool:
    """
    Check if HTTP status code indicates success.

    Args:
        status_code: HTTP status code

    Returns:
        True if status indicates success (2xx)
    """
    return 200 <= status_code < 300
