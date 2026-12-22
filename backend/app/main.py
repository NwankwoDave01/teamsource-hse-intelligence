from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.api.routes import health
from app.api.v1 import api_v1_router
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="HSE Intelligence API",
    description="AI-powered HSE Management and Incident Intelligence Platform",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(SQLAlchemyError)
def handle_database_error(_request: Request, _exc: SQLAlchemyError) -> JSONResponse:
    """Return a generic 500 response without exposing internal SQL details."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal database error occurred."},
    )


app.include_router(health.router)
app.include_router(api_v1_router)
