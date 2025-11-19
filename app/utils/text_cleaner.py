"""
Text cleaning utilities for scraped article content

Removes navigation, footers, ads, and other noise from scraped articles
to provide clean text for LLM processing.
"""
import re
from typing import Optional


class ArticleTextCleaner:
    """
    Cleans scraped article text by removing common noise patterns.

    Removes:
    - Navigation menus
    - Social media buttons
    - Newsletter signup forms
    - Cookie consent messages
    - Footer content
    - Image markdown that's not useful
    - Ads and promotional content
    """

    # Common noise patterns to remove
    NOISE_PATTERNS = [
        # Social media sharing
        r'\[?\]?\(https?://(?:www\.)?(facebook|twitter|linkedin|reddit)\.com/[^\)]*\)',
        r'\[Share on (?:Facebook|Twitter|LinkedIn|Reddit)\]',

        # Newsletter/subscription prompts
        r'(?i)sign up(?:\s+now)?(?:\s+for)?(?:\s+(?:our|the))?\s+newsletter',
        r'(?i)subscribe\s+to\s+(?:our|the)\s+newsletter',
        r'(?i)get\s+(?:the|our)\s+(?:latest|top)\s+(?:stories|news|updates)',
        r'(?i)join\s+(?:our|the)\s+mailing\s+list',
        r'(?i)I don\'t want.*news',

        # Cookie consent
        r'(?i)this\s+(?:site|website)\s+uses\s+cookies',
        r'(?i)by\s+continuing.*you\s+agree',
        r'(?i)accept\s+(?:all\s+)?cookies',

        # Navigation elements
        r'(?i)skip\s+to\s+(?:content|main)',
        r'(?i)jump\s+to\s+(?:content|navigation)',

        # Common footer text
        r'(?i)©\s*\d{4}.*(?:LLC|Inc|Ltd)',
        r'(?i)all\s+rights\s+reserved',
        r'(?i)terms\s+of\s+service',
        r'(?i)privacy\s+policy',
        r'(?i)do\s+not\s+sell.*personal\s+information',

        # Ad markers
        r'(?i)advertisement',
        r'(?i)sponsored\s+content',

        # Image placeholders with no alt text
        r'!\[Image\s+\d+\]\([^\)]*\)',

        # Multiple consecutive newlines (more than 2)
        r'\n{3,}',
    ]

    # Menu/navigation keywords that indicate non-article content
    MENU_KEYWORDS = [
        'Latest', 'Startups', 'Venture', 'Apps', 'Events', 'Podcasts',
        'Newsletters', 'Search', 'Submit', 'Toggle', 'Topics',
        'More from', 'Most Popular', 'Loading the next article',
    ]

    @classmethod
    def clean(cls, text: str) -> str:
        """
        Clean article text by removing noise patterns.

        Args:
            text: Raw scraped article text

        Returns:
            Cleaned article text suitable for LLM processing
        """
        if not text:
            return text

        cleaned = text

        # Remove noise patterns using regex
        for pattern in cls.NOISE_PATTERNS:
            cleaned = re.sub(pattern, '', cleaned, flags=re.MULTILINE)

        # Remove menu/navigation sections
        cleaned = cls._remove_menu_sections(cleaned)

        # Remove lines that are just URLs
        lines = cleaned.split('\n')
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            # Skip if line is just a URL
            if re.match(r'^https?://', line):
                continue
            # Skip if line is very short and looks like navigation
            if len(line) < 50 and any(keyword in line for keyword in cls.MENU_KEYWORDS):
                continue
            cleaned_lines.append(line)

        cleaned = '\n'.join(cleaned_lines)

        # Normalize whitespace
        cleaned = cls._normalize_whitespace(cleaned)

        # Extract main article body if we can identify it
        cleaned = cls._extract_main_content(cleaned)

        return cleaned.strip()

    @classmethod
    def _remove_menu_sections(cls, text: str) -> str:
        """Remove navigation menu sections"""
        # Remove lines with multiple menu items in sequence
        lines = text.split('\n')
        cleaned_lines = []
        menu_line_count = 0

        for line in lines:
            # Count how many menu keywords are in this line
            keyword_count = sum(1 for keyword in cls.MENU_KEYWORDS if keyword in line)

            if keyword_count >= 2:
                menu_line_count += 1
                if menu_line_count > 3:  # Skip if we're in a menu section
                    continue
            else:
                menu_line_count = 0  # Reset counter
                cleaned_lines.append(line)

        return '\n'.join(cleaned_lines)

    @classmethod
    def _normalize_whitespace(cls, text: str) -> str:
        """Normalize excessive whitespace"""
        # Replace multiple spaces with single space
        text = re.sub(r' {2,}', ' ', text)

        # Replace multiple newlines with max 2
        text = re.sub(r'\n{3,}', '\n\n', text)

        # Remove leading/trailing whitespace from each line
        lines = [line.strip() for line in text.split('\n')]
        text = '\n'.join(lines)

        return text

    @classmethod
    def _extract_main_content(cls, text: str) -> str:
        """
        Extract main article content by finding the largest coherent text block.

        Strategy:
        - Look for the start of actual article content (usually after title/metadata)
        - Find where article ends (before footer/related articles)
        """
        lines = text.split('\n')

        # Find the start of main content (skip header material)
        start_idx = 0
        for i, line in enumerate(lines):
            # Article usually starts after we see a substantial paragraph
            if len(line) > 100 and not any(keyword in line for keyword in cls.MENU_KEYWORDS):
                start_idx = i
                break

        # Find the end of main content (before footer)
        end_idx = len(lines)
        footer_markers = [
            'Most Popular', 'Related Articles', 'Topics',
            'TechCrunch Logo', 'Contact Us', 'Advertise',
            'Loading the next article', 'Error loading'
        ]

        for i in range(start_idx, len(lines)):
            if any(marker in lines[i] for marker in footer_markers):
                end_idx = i
                break

        # Extract main content
        main_content = '\n'.join(lines[start_idx:end_idx])

        return main_content if main_content.strip() else text


def clean_article_text(text: str) -> str:
    """
    Convenience function to clean article text.

    Args:
        text: Raw article text

    Returns:
        Cleaned article text
    """
    return ArticleTextCleaner.clean(text)
