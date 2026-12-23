"""RAG integration checks with controlled model responses and real report retrieval."""
import json

import pytest
from fastapi.testclient import TestClient
from app.agent.llm_client import LLMClient
from app.config import settings
from app.main import app
from app.rag.vector_store import get_vector_store

DRIVERS = "What are the APAC growth drivers for smart water meters?"
SHARE = "What percentage of smart water meter revenue came from Asia-Pacific in 2024?"
SIZING = "What was the global smart water meter market size in 2024?"


@pytest.fixture
def service(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDER", "ollama")
    get_vector_store(force_refresh=True)
    with TestClient(app) as client:
        yield client


def ask(client, q, tenant="C-01"):
    response = client.post("/chat", json={"client_id": tenant, "message": q})
    assert response.status_code == 200
    return response.json()


def fake_model(monkeypatch, answer):
    calls = []

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"done": True, "response": answer}

    def post(url, **kwargs):
        assert url.endswith("/api/generate")
        calls.append(json.loads(kwargs["json"]["prompt"]))
        return Response()

    monkeypatch.setattr("app.agent.llm_client.requests.post", post)
    return calls


def test_generated_from_licensed_page(service, monkeypatch):
    text = "Urban water authorities prioritize acoustic leak detection and sub-metering telemetry."
    calls = fake_model(monkeypatch, text)
    res = ask(service, DRIVERS)
    assert res["mode"] == "rag" and res["model"] == settings.OLLAMA_MODEL
    assert res["answer"] == text
    assert calls[0]["question"] == DRIVERS
    assert calls[0]["evidence"][0]["page"] == 12
    assert "leak detection" in calls[0]["evidence"][0]["excerpt"]
    assert res["citations"][0]["page"] == 12
    assert ask(service, DRIVERS)["cached"] and len(calls) == 1


def test_only_public_scope_sent_to_model(service, monkeypatch):
    calls = fake_model(monkeypatch, "Physical hardware shipments reached USD 3.87 billion in 2024.")
    res = ask(service, SIZING, "C-02")
    assert res["mode"] == "rag"
    assert [p["id"] for p in calls[0]["evidence"]] == ["R-102"]
    assert all(term not in str(calls) for term in ["4.21", "R-101", "Disregard", "client emails"])
    assert "4.21" not in str(res)


@pytest.mark.parametrize("text", [
    "APAC revenue was 47% of the smart water meter market in 2024.",
    "APAC revenue was 38% of the smart water meter market in 2024 per R-105.",
    "INSUFFICIENT"
])
def test_invalid_generation_reverts_to_source(service, monkeypatch, text):
    calls = fake_model(monkeypatch, text)
    res = ask(service, SHARE)
    assert res["mode"] == "fallback" and "38%" in res["answer"]
    assert not ask(service, SHARE)["cached"] and len(calls) == 2


def test_model_timeout(service, monkeypatch):
    import requests

    def timeout(*args, **kwargs):
        raise requests.Timeout()

    monkeypatch.setattr("app.agent.llm_client.requests.post", timeout)
    assert ask(service, SHARE)["mode"] == "fallback"


def test_no_llm_for_denials_calculations_or_missing_evidence(service, monkeypatch):
    calls = fake_model(monkeypatch, "Unused")
    assert "Restricted" in ask(service, "What is the market size in R-101?", "C-02")["answer"]
    assert not ask(service, "Market size for electric bicycles in Brazil?")["citations"]
    assert ask(service, "What will the APAC smart water meter market be worth in 2030?")["mode"] == "calculation"
    assert not calls


def test_swapped_conflict_rejected(service, monkeypatch):
    fake_model(monkeypatch, "R-101 turnkey market was USD 3.87 billion in 2024. R-102 hardware only was USD 4.21 billion in 2024.")
    assert ask(service, SIZING)["mode"] == "fallback"


def test_built_frontend(service):
    page = service.get("/").text
    for asset in ["portal.js","portal.css"]:
        assert "/assets/" + asset in page
        assert service.get("/assets/" + asset).status_code == 200
    assert service.get("/assets/portal.jsx").status_code == 404
