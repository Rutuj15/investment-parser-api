"""
FastAPI middleware for error handling, logging, and CORS

Provides global error handling and request/response logging.
"""
from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
import time
from app.models.response import ErrorResponse
from app.utils.exceptions import InvestmentParserError
from app.utils.logger import get_logger

logger = get_logger(__name__)


async def error_handling_middleware(request: Request, call_next):
    """
    Global error handling middleware.

    Catches all exceptions and returns appropriate JSON responses.

    Args:
        request: FastAPI request
        call_next: Next middleware/handler

    Returns:
        Response with error handling
    """
    request_id = str(id(request))
    start_time = time.time()

    try:
        # Log incoming request
        logger.info(
            f"[API] Incoming request: {request.method} {request.url.path}",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "client": request.client.host if request.client else "unknown",
            }
        )

        # Process request
        response = await call_next(request)

        # Log response
        processing_time = time.time() - start_time
        logger.info(
            f"[API] Request completed: {request.method} {request.url.path} "
            f"- {response.status_code} ({processing_time:.2f}s)",
            extra={
                "request_id": request_id,
                "status_code": response.status_code,
                "processing_time": processing_time,
            }
        )

        return response

    except ValidationError as e:
        # Pydantic validation error
        logger.warning(
            f"[API] Validation error: {e}",
            extra={"request_id": request_id, "errors": e.errors()}
        )

        error_response = ErrorResponse(
            error="ValidationError",
            message="Invalid request data",
            details={"validation_errors": e.errors()},
            request_id=request_id,
        )

        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=error_response.dict()
        )

    except InvestmentParserError as e:
        # Application-specific error
        logger.error(
            f"[API] Application error: {e}",
            extra={
                "request_id": request_id,
                "error_type": e.__class__.__name__,
                "details": e.details if hasattr(e, 'details') else {}
            }
        )

        error_response = ErrorResponse(
            error=e.__class__.__name__,
            message=str(e),
            details=e.details if hasattr(e, 'details') else {},
            request_id=request_id,
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response.dict()
        )

    except Exception as e:
        # Unexpected error
        logger.critical(
            f"[API] Unexpected error: {e}",
            exc_info=True,
            extra={"request_id": request_id}
        )

        error_response = ErrorResponse(
            error="InternalServerError",
            message="An unexpected error occurred",
            details={"error": str(e)} if logger.level == "DEBUG" else {},
            request_id=request_id,
        )

        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=error_response.dict()
        )


def configure_cors(app):
    """
    Configure CORS middleware for the application.

    Args:
        app: FastAPI application instance
    """
    from app.config import settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    logger.info(f"[API] CORS configured with origins: {settings.ALLOWED_ORIGINS}")
