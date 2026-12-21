import asyncio
from collections import deque
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.logger import log_check
from app.metrics import clear_target, update_metrics
from app.monitor import check_website, normalize_url, public_addresses
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


WEBSITE_URL = "https://example.com"
CHECK_INTERVAL = 30


class Monitor:
    def __init__(self):
        self.url = WEBSITE_URL
        self.task = None
        self.lock = asyncio.Lock()
        self.history = deque(maxlen=40)
        self.checks = self.failures = 0

    async def run(self):
        while True:
            result = await check_website(self.url)
            result["checked_at"] = datetime.now(timezone.utc).isoformat()
            self.history.append(result)
            self.checks += 1
            self.failures += int(result["status"] == "DOWN")
            log_check(result)
            update_metrics(result)
            await asyncio.sleep(CHECK_INTERVAL)

    async def switch(self, url=None):
        async with self.lock:
            if self.task:
                self.task.cancel()
                with suppress(asyncio.CancelledError):
                    await self.task
                self.task = None
            clear_target()
            if url:
                self.url = url
                self.history.clear()
                self.checks = self.failures = 0
                self.task = asyncio.create_task(self.run())

    def snapshot(self):
        return {"url": self.url, "running": self.task is not None and not self.task.done(),
                "checks": self.checks, "failures": self.failures,
                "interval": CHECK_INTERVAL, "history": list(self.history)}


monitor = Monitor()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global monitor
    monitor = Monitor()
    await monitor.switch(WEBSITE_URL)
    try:
        yield
    finally:
        await monitor.switch()


app = FastAPI(title="Website Uptime Monitor", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[
    "localhost", "127.0.0.1", "app", "testserver"
])


@app.get("/", include_in_schema=False)
async def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "uptime-monitor"}


@app.get("/check")
async def check():
    return await check_website(monitor.url)


@app.get("/status")
async def get_status():
    if not monitor.task:
        return {"status": "STOPPED", "url": monitor.url}
    if not monitor.history:
        return {"status": "Waiting for first check"}
    return monitor.history[-1]


@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/monitor")
async def summary():
    return monitor.snapshot()


class Target(BaseModel):
    url: str


def same_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Use the local monitor page.")


@app.post("/monitor")
async def start(target: Target, request: Request):
    same_origin(request)
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        raise HTTPException(415, "Send JSON.")
    try:
        url = normalize_url(target.url)
        await asyncio.wait_for(public_addresses(httpx.URL(url)), timeout=5)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(422, "Could not resolve this site. Check the hostname.") from exc
    await monitor.switch(url)
    return monitor.snapshot()


@app.delete("/monitor")
async def stop(request: Request):
    same_origin(request)
    await monitor.switch()
    return monitor.snapshot()
