from time import perf_counter
from contextlib import asynccontextmanager, suppress
import asyncio
import logging
import re
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from medimatch.api.health import router as health_router
from medimatch.api.v1.router import api_router
from medimatch.core.config import CORS_ORIGINS, LOG_LEVEL
from medimatch.core.observability import (
    configure_observability,
    log_event,
    reset_request_id,
    set_request_id,
)
from medimatch.services.chat_service import chat_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    async def expire_chats():
        while True:
            await asyncio.sleep(60)
            chat_service.purge_expired()

    cleanup = asyncio.create_task(expire_chats())
    try:
        yield
    finally:
        cleanup.cancel()
        with suppress(asyncio.CancelledError):
            await cleanup
        chat_service.clear_all()


configure_observability(LOG_LEVEL)
logger = logging.getLogger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


app = FastAPI(
    title="MediMatch API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def observe_request(
    request: Request,
    call_next,
):
    supplied_request_id = request.headers.get("X-Request-ID", "")
    request_id = (
        supplied_request_id
        if REQUEST_ID_PATTERN.fullmatch(supplied_request_id)
        else uuid4().hex
    )
    request_id_token = set_request_id(request_id)
    start_time = perf_counter()
    log_event(
        logger,
        logging.INFO,
        "request_started",
        method=request.method,
        path=request.url.path,
    )
    try:
        try:
            response = await call_next(request)
        except Exception as error:
            log_event(
                logger,
                logging.ERROR,
                "request_unhandled_error",
                method=request.method,
                path=request.url.path,
                error_type=type(error).__name__,
            )
            response = JSONResponse(
                status_code=500,
                content={
                    "detail": "The service could not complete the request.",
                    "request_id": request_id,
                },
            )
        if request.url.path.startswith("/api/v1/chat"):
            response.headers["Cache-Control"] = "no-store"
        process_time = perf_counter() - start_time
        response.headers["X-Process-Time"] = f"{process_time:.6f}"
        response.headers["X-Request-ID"] = request_id
        log_event(
            logger,
            logging.INFO,
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(process_time * 1000, 2),
        )
        return response
    finally:
        reset_request_id(request_id_token)


app.include_router(health_router)
app.include_router(api_router)
