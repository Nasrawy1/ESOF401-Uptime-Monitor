from fastapi import FastAPI
from app.monitor import check_website


app = FastAPI(
    title="Website Uptime Monitor",
    description="A simple website availability monitoring system",
    version="1.0.0"
)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "uptime-monitor"
    }


@app.get("/check")
async def check():
    return await check_website("https://example.com")