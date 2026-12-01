from fastapi.testclient import TestClient

from app.main import app


def test_health():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_shows_example_data():
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert "Bandit Roadblock" in response.text
    assert "Bandit 4" in response.text
    assert "Locked strongbox beside the road" in response.text
