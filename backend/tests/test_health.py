from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_stub_laws_endpoint():
    response = client.get("/api/laws")
    assert response.status_code == 200
    data = response.json()
    assert len(data) >= 1
    assert data[0]["status"] == "verified"


def test_assistant_ask_requires_authentication():
    response = client.post("/api/assistant/ask", json={"question": "What are the rules for bail under 497 CrPC?"})
    assert response.status_code == 401
