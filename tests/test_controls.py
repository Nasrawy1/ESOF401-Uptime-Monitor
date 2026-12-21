import asyncio
import time
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.monitor import check_website, normalize_url, public_addresses


@pytest.mark.parametrize("target", [
    "file:///etc/passwd", "https://admin:password@example.com", "example.com:8080",
    "https://example.com/?secret=1", "https://example.com#token", "https://",
])
def test_bad_url(target):
    with pytest.raises(ValueError):
        normalize_url(target)


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.0.0.1", "169.254.169.254",
                                "::1", "::ffff:127.0.0.1", "ff02::1"])
def test_mixed_dns_is_rejected(ip):
    async def run():
        records = [(0, 0, 0, "", (i, 443)) for i in ["8.8.8.8", ip]]
        with patch.object(asyncio.get_running_loop(), "getaddrinfo", return_value=records):
            with pytest.raises(ValueError):
                await public_addresses(httpx.URL("https://example.com"))
    asyncio.run(run())


def test_ip_pinned_no_redirect(monkeypatch):
    monkeypatch.delenv("HTTPS_PROXY", raising=False)
    def respond(request):
        assert request.url.host == "8.8.8.8"
        assert request.headers["host"] == "www.google.com"
        assert request.extensions["sni_hostname"] == "www.google.com"
        return httpx.Response(302, headers={"Location": "https://localhost"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with patch("app.monitor.public_addresses", return_value=["8.8.8.8"]), \
         patch("app.monitor.httpx.AsyncClient", return_value=client):
        assert asyncio.run(check_website("https://www.google.com"))["status_code"] == 302


def wait_for_result(client):
    for _ in range(100):
        data = client.get("/monitor").json()
        if data["checks"]:
            return data
        time.sleep(.01)
    pytest.fail("No scheduled check")


def test_control_flow():
    async def fake(url):
        down = "google" in url
        return dict(url=url, status="DOWN" if down else "UP",
                    status_code=503 if down else 200, response_time_ms=140)
    with patch("app.main.check_website", side_effect=fake), \
         patch("app.main.public_addresses", return_value=["8.8.8.8"]), \
         TestClient(app) as client:
        assert "Start monitoring" in client.get("/").text
        assert wait_for_result(client)["failures"] == 0
        assert client.post("/monitor", json={"url": "file:///bad"}).status_code == 422
        assert client.delete("/monitor", headers={"Origin": "https://other.test"}).status_code == 403
        assert client.get("/monitor").json()["checks"] == 1
        assert client.post("/monitor", json={"url": "www.google.com"}).is_success
        state = wait_for_result(client)
        assert state["failures"] == state["checks"] == 1
        assert client.get("/status").json()["status"] == "DOWN"
        metrics = client.get("/metrics").text
        assert "example.com" not in metrics
        assert 'website_up{url="https://www.google.com"} 0.0' in metrics
        assert not client.delete("/monitor").json()["running"]
        assert client.get("/status").json()["status"] == "STOPPED"
        assert "www.google.com" not in client.get("/metrics").text
        client.post("/monitor", json={"url": "example.com"})
        assert wait_for_result(client)["failures"] == 0


def test_block_private_on_recheck():
    with patch("app.monitor.public_addresses", side_effect=ValueError), \
         patch("app.monitor.httpx.AsyncClient") as client:
        assert asyncio.run(check_website("https://example.com"))["status"] == "DOWN"
        client.assert_not_called()
