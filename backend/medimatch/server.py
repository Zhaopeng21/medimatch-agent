from time import perf_counter

from fastapi import FastAPI, Request

from medimatch.api.health import router as health_router
from medimatch.api.v1.router import api_router


app = FastAPI(
    title="MediMatch API",
    version="0.1.0",
)


@app.middleware("http")
async def add_process_time_header(
    request: Request,
    call_next,
):
    start_time = perf_counter()
    response = await call_next(request)
    process_time = perf_counter() - start_time
    response.headers["X-Process-Time"] = f"{process_time:.6f}"
    return response


app.include_router(health_router)
app.include_router(api_router)
