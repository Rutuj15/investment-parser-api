"""
Base parser interface for investment data extraction

Defines the abstract interface that all parsers must implement for
extracting investor-investee relationships from article text.
"""
from abc import ABC, abstractmethod
from typing import List
from app.models.domain import Investment


class BaseParser(ABC):
    """
    Abstract base class for all parsers.

    All parser implementations must inherit from this class and
    implement the parse method.
    """

    def __init__(self):
        """Initialize base parser"""
        self.name = self.__class__.__name__

    @abstractmethod
    async def parse(self, article_text: str) -> List[Investment]:
        """
        Parse article text to extract investment relationships.

        Args:
            article_text: Article content to parse

        Returns:
            List of Investment objects

        Raises:
            ParserError: If parsing fails
        """
        pass

    def get_priority(self) -> int:
        """
        Get parser priority (lower number = higher priority).

        Override in subclasses to control parsing order.
        Default priority is 50.

        Returns:
            Priority number (0-100)
        """
        return 50

    def is_available(self) -> bool:
        """
        Check if parser is available and properly configured.

        Override in subclasses that require specific setup.

        Returns:
            True if parser can be used
        """
        return True

    def __str__(self) -> str:
        """String representation"""
        return self.name

    def __repr__(self) -> str:
        """Developer representation"""
        return f"{self.name}()"
