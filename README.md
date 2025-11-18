# 📊 Investment Parser API

> Extract investor-investee relationships from TechCrunch articles using AI-powered parsing and data enrichment.

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-green.svg)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

## 🌟 Features

- **🔍 Hybrid Scraping**: Multiple scraping strategies (Jina Reader API, Trafilatura, BeautifulSoup) with intelligent fallback
- **🧠 AI-Powered Parsing**: Combines spaCy NER with Google Gemini LLM for accurate investment extraction
- **💼 Data Enrichment**: Enriches company data with websites and LinkedIn URLs via Apollo.io
- **📧 Email Reports**: Sends professional HTML email reports with investment details
- **⚡ High Performance**: Parallel processing with async/await throughout
- **🛡️ Production-Ready**: Comprehensive error handling, logging, and retry logic

## 📋 Table of Contents

- [Architecture](#-architecture)
- [Prerequisites](#-prerequisites)
- [Installation](#-installation)
- [Configuration](#-configuration)
- [Usage](#-usage)
- [API Documentation](#-api-documentation)
- [Project Structure](#-project-structure)
- [Development](#-development)
- [Deployment](#-deployment)
- [Troubleshooting](#-troubleshooting)
- [License](#-license)

## 🏗️ Architecture

### System Overview

```
┌─────────────┐
│   Client    │
└──────┬──────┘
       │ HTTP Request
       ▼
┌─────────────────────┐
│    FastAPI App      │
│  (API Layer)        │
└──────┬──────────────┘
       │
       ▼
┌─────────────────────┐
│   Orchestrator      │
│ (Workflow Manager)  │
└──────┬──────────────┘
       │
       ├────────┬────────┬────────┐
       ▼        ▼        ▼        ▼
┌─────────┐ ┌────────┐ ┌────────┐ ┌──────┐
│ Scraper │ │ Parser │ │Enrich. │ │Email │
│(Hybrid) │ │(Hybrid)│ │(Apollo)│ │(SMTP)│
└─────────┘ └────────┘ └────────┘ └──────┘
```

### Technology Stack

**Backend:**
- **Framework**: FastAPI (async Python web framework)
- **Scraping**: Jina Reader API, Trafilatura, BeautifulSoup
- **Parsing**: Google Gemini AI, spaCy NER
- **Enrichment**: Apollo.io API
- **Email**: Gmail SMTP

**Key Libraries:**
- `fastapi` - Web framework
- `trafilatura` - Article extraction
- `google-generativeai` - Gemini AI
- `spacy` - NER and NLP
- `httpx` - Async HTTP client
- `pydantic` - Data validation

## 📦 Prerequisites

- **Python 3.9+**
- **API Keys:**
  - Google Gemini API key ([Get it here](https://makersuite.google.com/app/apikey))
  - Apollo.io API key ([Get it here](https://app.apollo.io/#/settings/integrations/api))
  - Gmail App Password ([Setup guide](https://support.google.com/accounts/answer/185833))

## 🚀 Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd investment-parser-api
```

### 2. Create Virtual Environment

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Download spaCy Model

```bash
python -m spacy download en_core_web_lg
```

### 5. Configure Environment Variables

```bash
# Copy example environment file
cp .env.example .env

# Edit .env and add your API keys
```

## ⚙️ Configuration

Edit `.env` file with your credentials:

```bash
# API Keys (REQUIRED)
GEMINI_API_KEY=your_gemini_api_key_here
APOLLO_API_KEY=your_apollo_api_key_here
GMAIL_USER=your_email@gmail.com
GMAIL_APP_PASSWORD=your_16_char_app_password

# Optional Settings
SCRAPING_TIMEOUT=30
MAX_RETRIES=3
CONFIDENCE_THRESHOLD=0.7
DEBUG=False
LOG_LEVEL=INFO
```

### Getting API Keys

#### 1. Gemini API Key
1. Visit [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Sign in with Google account
3. Click "Create API Key"
4. Copy the key to `.env`

#### 2. Apollo.io API Key
1. Sign up at [Apollo.io](https://www.apollo.io/)
2. Go to Settings → Integrations → API
3. Copy your API key to `.env`

#### 3. Gmail App Password
1. Enable 2-Step Verification on your Google Account
2. Go to Security → App Passwords
3. Generate password for "Mail"
4. Copy 16-character password to `.env`

## 💻 Usage

### Starting the Server

```bash
# Simple start
python run.py

# Or with uvicorn directly
uvicorn app.main:app --reload
```

The server will start at: `http://localhost:8000`

### Using the Web Interface

1. Open browser to `http://localhost:8000`
2. Enter TechCrunch article URL
3. Enter your email address
4. Click "Process Article"
5. Wait 15-30 seconds for results
6. Check your email for the report!

### Using the API

#### cURL Example

```bash
curl -X POST http://localhost:8000/api/v1/process-investment \
  -H "Content-Type: application/json" \
  -d '{
    "techcrunch_url": "https://techcrunch.com/2024/01/15/example-startup-raises-10m/",
    "recipient_email": "your@email.com",
    "skip_enrichment": false,
    "skip_email": false
  }'
```

#### Python Example

```python
import requests

response = requests.post(
    "http://localhost:8000/api/v1/process-investment",
    json={
        "techcrunch_url": "https://techcrunch.com/2024/01/15/example-startup-raises-10m/",
        "recipient_email": "your@email.com",
        "skip_enrichment": False,
        "skip_email": False
    }
)

data = response.json()
print(f"Status: {data['status']}")
print(f"Investments found: {len(data['investments'])}")
```

#### JavaScript Example

```javascript
const response = await fetch('http://localhost:8000/api/v1/process-investment', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    techcrunch_url: 'https://techcrunch.com/2024/01/15/example-startup-raises-10m/',
    recipient_email: 'your@email.com',
    skip_enrichment: false,
    skip_email: false
  })
});

const data = await response.json();
console.log(data);
```

## 📚 API Documentation

### Interactive API Docs

- **Swagger UI**: `http://localhost:8000/docs`
- **ReDoc**: `http://localhost:8000/redoc`

### Endpoints

#### `POST /api/v1/process-investment`

Process a TechCrunch investment article.

**Request Body:**
```json
{
  "techcrunch_url": "string (required)",
  "recipient_email": "string (required)",
  "skip_enrichment": "boolean (optional, default: false)",
  "skip_email": "boolean (optional, default: false)"
}
```

**Response:**
```json
{
  "request_id": "uuid",
  "status": "success | partial_success | failed",
  "article_title": "string",
  "article_url": "string",
  "investments": [
    {
      "investor": "string",
      "investor_website": "string",
      "investor_linkedin": "string",
      "investee": "string",
      "investee_website": "string",
      "investee_linkedin": "string",
      "funding_amount": "string",
      "round_type": "string",
      "confidence_score": "float (0-1)"
    }
  ],
  "scraping_method": "string",
  "parsing_method": "string",
  "email_sent": "boolean",
  "processing_time_seconds": "float",
  "warnings": ["string"],
  "errors": ["string"]
}
```

#### `GET /health`

Health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "api": "available",
    "scraper": "available",
    "parser": "available"
  }
}
```

#### `GET /api/v1/info`

Get API information and capabilities.

## 📁 Project Structure

```
investment-parser-api/
├── app/
│   ├── __init__.py
│   ├── main.py                    # FastAPI application
│   ├── config.py                  # Configuration
│   │
│   ├── models/
│   │   ├── domain.py              # Business models
│   │   ├── request.py             # API request models
│   │   └── response.py            # API response models
│   │
│   ├── services/
│   │   ├── scraper/
│   │   │   ├── base.py            # Base scraper interface
│   │   │   ├── jina_scraper.py    # Jina Reader API
│   │   │   ├── trafilatura_scraper.py  # Trafilatura
│   │   │   ├── beautifulsoup_scraper.py  # BeautifulSoup
│   │   │   └── hybrid_scraper.py  # Orchestrator
│   │   │
│   │   ├── parser/
│   │   │   ├── base.py            # Base parser interface
│   │   │   ├── spacy_parser.py    # spaCy NER
│   │   │   ├── gemini_parser.py   # Gemini AI
│   │   │   └── hybrid_parser.py   # Hybrid strategy
│   │   │
│   │   ├── enrichment/
│   │   │   ├── apollo_client.py   # Apollo.io API
│   │   │   └── enrichment_service.py  # Enrichment orchestration
│   │   │
│   │   ├── email/
│   │   │   ├── templates.py       # Email templates
│   │   │   └── email_sender.py    # Gmail SMTP
│   │   │
│   │   └── orchestrator.py        # Main workflow coordinator
│   │
│   ├── utils/
│   │   ├── exceptions.py          # Custom exceptions
│   │   ├── logger.py              # Logging setup
│   │   ├── retry.py               # Retry decorator
│   │   ├── validators.py          # Input validation
│   │   └── rate_limiter.py        # Rate limiting
│   │
│   ├── api/
│   │   ├── routes.py              # API endpoints
│   │   ├── dependencies.py        # Dependency injection
│   │   └── middleware.py          # Error handling
│   │
│   └── templates/
│       └── index.html             # Frontend UI
│
├── tests/                         # Test suite
├── logs/                          # Application logs
├── .env                           # Environment variables
├── .gitignore
├── requirements.txt               # Dependencies
├── run.py                         # Application runner
└── README.md
```

## 🧪 Development

### Running Tests

```bash
# Install dev dependencies
pip install pytest pytest-asyncio pytest-cov

# Run tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# View coverage report
open htmlcov/index.html
```

### Code Formatting

```bash
# Install formatter
pip install black

# Format code
black app/
```

### Linting

```bash
# Install linter
pip install flake8

# Run linter
flake8 app/
```

## 🚢 Deployment

### Deploy to Render

1. Create `render.yaml`:

```yaml
services:
  - type: web
    name: investment-parser-api
    env: python
    buildCommand: "pip install -r requirements.txt && python -m spacy download en_core_web_lg"
    startCommand: "uvicorn app.main:app --host 0.0.0.0 --port $PORT"
    envVars:
      - key: GEMINI_API_KEY
        sync: false
      - key: APOLLO_API_KEY
        sync: false
      - key: GMAIL_USER
        sync: false
      - key: GMAIL_APP_PASSWORD
        sync: false
```

2. Push to GitHub
3. Connect to Render
4. Add environment variables
5. Deploy!

### Docker Deployment

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN python -m spacy download en_core_web_lg

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

```bash
# Build
docker build -t investment-parser-api .

# Run
docker run -p 8000:8000 --env-file .env investment-parser-api
```

## 🐛 Troubleshooting

### Common Issues

#### 1. spaCy Model Not Found

```bash
# Download the model
python -m spacy download en_core_web_lg
```

#### 2. Gmail Authentication Failed

- Ensure 2-Step Verification is enabled
- Use App Password, not regular password
- Check that GMAIL_USER and GMAIL_APP_PASSWORD are correct in `.env`

#### 3. Apollo.io Rate Limit

- Free tier: 50 requests/month
- Consider caching results
- Or skip enrichment: `"skip_enrichment": true`

#### 4. Gemini API Errors

- Check API key is valid
- Ensure billing is enabled (free tier has limits)
- Check quota at [Google AI Studio](https://makersuite.google.com)

#### 5. Import Errors

```bash
# Reinstall dependencies
pip install -r requirements.txt --force-reinstall
```

### Debug Mode

Enable debug mode in `.env`:

```bash
DEBUG=True
LOG_LEVEL=DEBUG
```

Check logs in `logs/app.log`

## 🤝 Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## 📄 License

This project is licensed under the MIT License.

## 🙏 Acknowledgments

- **Jina AI** for the Reader API
- **Google** for Gemini AI
- **Apollo.io** for company enrichment
- **FastAPI** team for the excellent framework
- **spaCy** team for NLP tools

## 📞 Support

For issues, questions, or contributions:
- Open an issue on GitHub
- Check the [API Documentation](http://localhost:8000/docs)
- Review troubleshooting section above

---

**Built with ❤️ using FastAPI, Gemini AI, and Claude Code**
