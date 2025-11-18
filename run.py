"""
Application runner script

Simple script to run the Investment Parser API.

Usage:
    python run.py
"""
import uvicorn
from app.config import settings


if __name__ == "__main__":
    print("=" * 60)
    print(f"🚀 Starting {settings.APP_NAME} v{settings.APP_VERSION}")
    print("=" * 60)
    print(f"Server: http://localhost:8000")
    print(f"API Docs: http://localhost:8000/docs")
    print(f"Debug Mode: {settings.DEBUG}")
    print("=" * 60)
    print("Press CTRL+C to stop")
    print("=" * 60)

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level=settings.LOG_LEVEL.lower(),
        access_log=True,
    )
