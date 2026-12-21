import httpx
import time


async def check_website(url: str):
    start_time = time.perf_counter()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url)

        response_time = (time.perf_counter() - start_time) * 1000

        return {
            "url": url,
            "status": "UP" if response.status_code < 400 else "DOWN",
            "status_code": response.status_code,
            "response_time_ms": round(response_time, 2)
        }

    except httpx.RequestError as error:
        return {
            "url": url,
            "status": "DOWN",
            "status_code": None,
            "response_time_ms": None,
            "error": type(error).__name__
        }