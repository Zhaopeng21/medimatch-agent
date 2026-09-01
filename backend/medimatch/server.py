from time import perf_counter
from contextlib import asynccontextmanager, suppress
import asyncio

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from medimatch.api.health import router as health_router
from medimatch.api.v1.router import api_router
from medimatch.core.config import CORS_ORIGINS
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
async def add_process_time_header(
    request: Request,
    call_next,
):
    start_time = perf_counter()
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/chat"):
        response.headers["Cache-Control"] = "no-store"
    process_time = perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.6f}"
    return response


app.include_router(health_router)
app.include_router(api_router)
