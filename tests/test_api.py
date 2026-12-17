import time
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(settings: Settings | None = None) -> TestClient:
    cfg = settings or Settings(llm_provider="mock", default_mode="offline")
    app = create_app(cfg)
    return TestClient(app, raise_server_exceptions=False)


def test_healthz_returns_200():
    client = _make_client()
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_post_research_empty_question_returns_400():
    client = _make_client()
    resp1 = client.post("/research", json={"question": "   "})
    assert resp1.status_code == 400
    resp2 = client.post("/research", json={})
    assert resp2.status_code == 400


def test_post_research_async_and_poll_job():
    client = _make_client()
    resp = client.post(
        "/research",
        json={
            "question": "400 V AC industrial electrical panel for EU market, manufacturer",
            "mode": "offline",
            "sync": False,
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["job_id"]

    # Poll until done (BackgroundTasks runs synchronously inside TestClient)
    poll = client.get(f"/jobs/{job_id}")
    assert poll.status_code == 200
    data = poll.json()
    assert data["status"] == "done"
    assert data["result"]["status"] == "partial"
    assert len(data["result"]["obligations"]) >= 3


def test_get_unknown_job_returns_404():
    client = _make_client()
    resp = client.get("/jobs/nonexistent-job-id")
    assert resp.status_code == 404


def test_unexpected_server_error_returns_500_without_leaking_secrets():
    fake_secret = "AIzaSyFAKE_SECRET_KEY_1234567890"
    cfg = Settings(llm_provider="mock", default_mode="offline", gemini_api_key=fake_secret)
    client = _make_client(cfg)

    with patch(
        "app.main.run_compliance_research",
        side_effect=RuntimeError(f"Unexpected upstream failure with key={fake_secret}"),
    ):
        resp = client.post(
            "/research",
            json={
                "question": "400 V AC panel EU manufacturer",
                "mode": "offline",
                "sync": True,
            },
        )
    assert resp.status_code == 500
    assert fake_secret not in resp.text
    assert "[REDACTED]" in resp.text or "internal_server_error" in resp.text
