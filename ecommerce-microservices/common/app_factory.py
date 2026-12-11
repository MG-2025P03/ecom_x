"""One place that wires the cross-cutting concerns every service needs."""
import inspect
from contextlib import asynccontextmanager
from typing import Callable, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from common.config import Settings
from common.discovery import Registration
from common.logging_utils import RequestIdMiddleware, setup_logging
from common.resilience import ServiceUnavailable


def create_app(settings: Settings, title: str, startup: Optional[Callable] = None,
               shutdown: Optional[Callable] = None, register: bool = True) -> FastAPI:
    setup_logging(settings.service_name)
    registration = Registration(settings) if (register and settings.discovery_enabled) else None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if startup:
            result = startup()
            if inspect.isawaitable(result):
                await result
        if registration:
            registration.start()
        yield
        if registration:
            registration.stop()
        if shutdown:
            result = shutdown()
            if inspect.isawaitable(result):
                await result

    app = FastAPI(title=title, version="1.0.0", lifespan=lifespan)
    app.add_middleware(RequestIdMiddleware)

    @app.get("/health", tags=["ops"])
    def health():
        return {"status": "UP", "service": settings.service_name}

    @app.exception_handler(ServiceUnavailable)
    async def _service_unavailable(_: Request, exc: ServiceUnavailable):
        return JSONResponse(status_code=503, content={"detail": str(exc)}, headers={"Retry-After": "5"})

    return app
