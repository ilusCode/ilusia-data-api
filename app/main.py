"""The data API of Ilusia: reads the store's data and saves the app's changes."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from bson.errors import BSONError
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pymongo import AsyncMongoClient
from pymongo.errors import PyMongoError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import data, health
from app.api.dependencies import SignedOutError
from app.api.http import InvalidRequestError, error
from app.core.config import Settings, get_settings
from app.core.infisical import InfisicalError, mongodb_uri
from app.repositories.data import MongoStore, Store
from app.services.data import DataService, InvalidDataError

VERSION = "1.2.3"
logger = logging.getLogger("ilusia_data_api")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def create_app(settings: Settings | None = None, store: Store | None = None) -> FastAPI:
    """With `store`, it uses that one instead of connecting to MongoDB, as the tests do."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if store is not None:
            app.state.data = DataService(store)
            yield
            return
        try:
            uri = await mongodb_uri(settings)
        except InfisicalError as problem:
            logger.error("Cannot start: %s", problem)
            await asyncio.sleep(settings.startup_retry_seconds)
            raise
        client: AsyncMongoClient = AsyncMongoClient(
            uri, serverSelectionTimeoutMS=5000, appname="ilusia-data-api", tz_aware=True
        )
        try:
            app.state.data = DataService(MongoStore(client.get_default_database()))
            logger.info("Ready.")
            yield
        finally:
            await client.close()

    app = FastAPI(
        title="Ilusia data API",
        version=VERSION,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.enable_docs else None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    @app.exception_handler(InvalidRequestError)
    async def not_valid_request(_: Request, problem: InvalidRequestError) -> JSONResponse:
        return error(400, str(problem))

    @app.exception_handler(InvalidDataError)
    async def not_valid_data(_: Request, problem: InvalidDataError) -> JSONResponse:
        return error(400, str(problem))

    @app.exception_handler(SignedOutError)
    async def signed_out(_: Request, __: SignedOutError) -> JSONResponse:
        return error(401, "Sign in first.")

    @app.exception_handler(RequestValidationError)
    async def not_valid(_: Request, __: RequestValidationError) -> JSONResponse:
        return error(400, "The request is not valid.")

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, problem: HTTPException) -> JSONResponse:
        message = "Not found." if problem.status_code in (404, 405) else str(problem.detail)
        return error(404 if problem.status_code == 405 else problem.status_code, message)

    @app.exception_handler(PyMongoError)
    @app.exception_handler(BSONError)
    async def database_error(_: Request, problem: Exception) -> JSONResponse:
        logger.error("Database error: %s", type(problem).__name__)
        return error(503, "The database could not be used.")

    app.include_router(data.router)
    app.include_router(health.router)
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# Its request lines carry the project's id; only its problems are of interest.
logging.getLogger("httpx").setLevel(logging.WARNING)
app = create_app()
