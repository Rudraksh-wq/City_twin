"""FastAPI application."""

from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from citycare import __version__
from citycare.config import get_settings


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    llm_provider: str


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="CityCare Twin BLR", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health", response_model=Health)
    def health() -> Health:
        return Health(status="ok", version=__version__, llm_provider=settings.llm_provider)

    return app


app = create_app()
