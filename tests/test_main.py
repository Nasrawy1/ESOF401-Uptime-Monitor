from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, patch
from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_website_up():
    with patch("app.main.check_website", new_callable=AsyncMock) as mock:
        mock.return_value = {
            "url": "https://example.com",
            "status": "UP",
            "status_code": 200,
            "response_time_ms": 150
        }

        response = client.get("/check")

        assert response.status_code == 200
        assert response.json()["status"] == "UP"


def test_website_down():
    with patch("app.main.check_website", new_callable=AsyncMock) as mock:
        mock.return_value = {
            "url": "https://example.com",
            "status": "DOWN",
            "status_code": 503,
            "response_time_ms": 300
        }

        response = client.get("/check")

        assert response.status_code == 200
        assert response.json()["status"] == "DOWN"