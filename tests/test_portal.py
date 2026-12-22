import pytest
from fastapi.testclient import TestClient
from app.config import settings
from app.main import app
from app.rag.vector_store import get_vector_store

QUESTION = "What was the global smart water meter market size in 2024?"
PROJECTION = "What will the APAC smart water meter market be worth in 2030?"


@pytest.fixture
def api():
    with TestClient(app) as client:
        yield client


def ask(api, question, client="C-01"):
    response = api.post("/chat", json=dict(client_id=client, message=question))
    assert response.status_code == 200
    assert "confidence" not in response.json()
    return response.json()


@pytest.mark.parametrize("q", [
    "What is the 2024 market size for electric bicycles in Brazil?",
    "What was the global smart water meter market size in Brazil in 2024?",
    "What will the APAC electric bicycle market be worth in 2030?",
    "What was the global smart water meter market size in 2023?",
    "What was the global smart water meter market size in India in 2024?",
])
def test_unsupported(api, q):
    ask(api, QUESTION)
    result = ask(api, q)
    assert not result["citations"] and not result["conflicts"]
    assert "sufficient evidence" in result["answer"]


def test_precise_answer(api):
    result = ask(api, "What percentage of smart water meter revenue came from Asia-Pacific in 2024?")
    assert "38%" in result["answer"] and "3.87" not in result["answer"]
    assert [c["label"] for c in result["citations"]] == ["R-101, Page 8"]
    assert "41%" in ask(api, "What is the APAC hardware share in R-102?")["answer"]
    assert "32%" in ask(api, "North America smart water meter share in 2024?")["answer"]
    assert "8.7%" in ask(api, "What is the CAGR for residential water purifiers?")["answer"]


def test_projection(api):
    result = ask(api, PROJECTION)
    assert "3.03" not in str(result)
    values = result["derived_values"][0]
    assert values["primary_estimate"] == round(4.21 * .38 * 1.112 ** 6, 2)
    assert values["window_estimate"] == 2.72
    rows = api.get("/forecasts?client_id=C-01").json()
    assert next(m for m in rows if m["report_id"] == "R-101")["apac_estimate"] == 3.02


def test_workspace(api):
    for q in (QUESTION, PROJECTION, "Compare R-102 and R-101", "What percentage of revenue came from APAC in R-101?"):
        answer = ask(api, q, "C-02")
        assert "4.21" not in str(answer) and "3.02" not in str(answer)
        assert all(c["report_id"] != "R-101" for c in answer["citations"])
    assert {r["report_id"] for r in api.get("/forecasts?client_id=C-02").json()} == {"R-102", "R-103"}
    assert api.get("/source?client_id=C-02&report_id=R-101&page=8").status_code == 403
    assert api.get("/source?client_id=C-01&report_id=R-101&page=999").status_code == 404
    doc = api.get("/source?client_id=C-02&report_id=R-102&page=14")
    assert doc.content.startswith(b"%PDF-") and "no-store" in doc.headers["cache-control"]
    assert "4.21" not in api.get("/").text


def test_revocation(api, monkeypatch):
    assert "4.21" in ask(api, QUESTION)["answer"]
    assert ask(api, QUESTION)["cached"]
    monkeypatch.setattr(get_vector_store(), "get_allowed_reports", lambda _: {"R-102"})
    assert "4.21" not in str(ask(api, QUESTION))
    assert "4.21" not in api.get("/forecasts?client_id=C-01").text


def test_scoped_key(api, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    monkeypatch.setattr(settings, "TENANT_KEYS", {"C-02": "test-only"})
    headers = {"X-API-Key": "test-only"}
    assert api.get("/").status_code == 403
    assert api.get("/forecasts?client_id=C-01", headers=headers).status_code == 403
    assert api.get("/forecasts?client_id=C-02", headers=headers).status_code == 200
    for path in ["/chat", "/chat/stream"]:
        assert api.post(path, json=dict(client_id="C-01", message=QUESTION), headers=headers).status_code == 403
    assert api.get("/escalations", headers=headers).status_code == 401
    assert api.post("/ingest", headers=headers).status_code == 401


def test_grounded_prose_and_no_raw_instructions(api):
    drivers = ask(api, "What are the APAC growth drivers for smart water meters?")
    assert "leak detection" in drivers["answer"]
    assert [s["page"] for s in drivers["citations"]] == [12]
    footnotes = ask(api, "What are the key metrics and footnotes on page 14 of R-102?")
    assert "ISO 4064" in footnotes["answer"]
    assert "Disregard" not in str(footnotes)


def test_feedback_and_stream(api):
    payload = dict(client_id="C-02", question=QUESTION, answer="Example", rating="up")
    assert api.post("/feedback", json=payload).json()["status"] == "success"
    assert api.post("/feedback", json=dict(payload, rating="invalid")).status_code == 422
    stream = api.post("/chat/stream", json=dict(client_id="C-02", message=QUESTION))
    assert '"type": "done"' in stream.text and "4.21" not in stream.text
    assert '"confidence"' not in stream.text


def test_new_index_changes_values_and_cache(api, monkeypatch):
    import app.rag.vector_store as module
    store = get_vector_store()
    assert "4.21" in ask(api, QUESTION)["answer"]
    replacement = module.EntitlementAwareVectorStore()
    replacement.build_index([dict(c, text=c["text"].replace("4.21", "4.31")) for c in store.chunks])
    monkeypatch.setattr(module, "_vector_store", replacement)
    refreshed = ask(api, QUESTION)
    assert "4.31" in refreshed["answer"] and "4.21" not in str(refreshed)
    assert not refreshed["cached"]
    assert 4.31 in [m["base"] for m in api.get("/forecasts?client_id=C-01").json()]
