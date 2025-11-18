"""
Pytest configuration and fixtures

Provides common test fixtures for the test suite.
"""
import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    """
    FastAPI test client fixture.

    Returns:
        TestClient for making API requests
    """
    return TestClient(app)


@pytest.fixture
def sample_techcrunch_url():
    """
    Sample TechCrunch URL for testing.

    Returns:
        Sample URL string
    """
    return "https://techcrunch.com/2024/01/15/example-startup-raises-10m/"


@pytest.fixture
def sample_email():
    """
    Sample email address for testing.

    Returns:
        Sample email string
    """
    return "test@example.com"


@pytest.fixture
def sample_article_text():
    """
    Sample article text for parsing tests.

    Returns:
        Sample article content
    """
    return """
    Example Startup raises $10M in Series A led by Sequoia Capital

    Example Startup, a leading AI company, announced today that it has raised $10 million
    in Series A funding led by Sequoia Capital, with participation from Y Combinator and
    several angel investors.

    The funding will be used to expand the team and accelerate product development.
    Example Startup was founded in 2023 and has already gained significant traction
    in the market.
    """
