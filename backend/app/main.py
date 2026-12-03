from fastapi import FastAPI

from app.api.routes import health
from app.api.v1 import api_v1_router

app = FastAPI(
    title="HSE Intelligence API",
    description="AI-powered HSE Management and Incident Intelligence Platform",
    version="0.1.0",
)

app.include_router(health.router)
app.include_router(api_v1_router)