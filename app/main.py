import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone

from fastapi import FastAPI, Response
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

from app.monitor import check_website
from app.logger import log_check
from app.metrics import update_metrics


WEBSITE_URL = "https://example.com"
CHECK_INTERVAL = 30

latest_result = {}


async def automatic_monitor():
    global latest_result

    while True:
        result = await check_website(WEBSITE_URL)

        result["checked_at"] = datetime.now(
            timezone.utc
        ).isoformat()

        latest_result = result

        log_check(result)

        update_metrics(result)

        await asyncio.sleep(CHECK_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(automatic_monitor())

    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(
    title="Website Uptime Monitor",
    description="A simple website availability monitoring system",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "uptime-monitor"
    }


@app.get("/check")
async def check():
    return await check_website(WEBSITE_URL)


@app.get("/status")
def get_status():
    if not latest_result:
        return {"status": "Waiting for first check"}

    return latest_result


@app.get("/metrics")
def metrics():
    return Response(
        content=generate_latest(),
        headers={"Content-Type": CONTENT_TYPE_LATEST}
    )