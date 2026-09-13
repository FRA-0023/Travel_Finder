import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_search_flight_only():
    payload = {
        "mode": "FLIGHT_ONLY",
        "origin": "MXP",
        "destination": "JFK",
        "date": "2026-10-15"
    }
    response = client.post("/api/v1/search/", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "deals" in data
    assert isinstance(data["deals"], list)
    assert "cached" in data

    if len(data["deals"]) > 0:
        first_deal = data["deals"][0]
        assert "price_eur" in first_deal
        assert "provider" in first_deal

def test_search_invalid_mode():
    payload = {
        "mode": "INVALID",
        "origin": "MXP",
        "destination": "JFK",
        "date": "2026-10-15"
    }
    response = client.post("/api/v1/search/", json=payload)
    assert response.status_code == 422  # Pydantic validation error or internal validation
