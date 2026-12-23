"""
FastAPI Server for Project Atlas.
Provides:
- POST /chat (structured enterprise response)
- POST /ingest (document ingestion & vector index refresh)
- GET /escalations (tickets for human analysts)
- GET /health (system health check & metrics)
- POST /feedback (user thumbs-up / thumbs-down ratings)
"""

from contextlib import asynccontextmanager
import time
import logging
from typing import List, Dict, Any, Optional
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import Response
from secrets import compare_digest
from io import BytesIO
from app.rag.evidence import forecasts, pages
from reportlab.pdfgen.canvas import Canvas
import textwrap
from typing import Literal
from pydantic import BaseModel, Field

from app.config import settings
from app.database.connection import init_db, SessionLocal
from app.database.seed import seed_database
from app.database.models import ChatFeedback
from app.rag.vector_store import get_vector_store
from app.agent.workflow import AgentWorkflow

logging.basicConfig(level=settings.LOG_LEVEL)
logger = logging.getLogger("atlas_api")

@asynccontextmanager
async def lifespan(app):
    init_db()
    # Seed required database tables (clients, entitlements, reports) if empty
    if settings.DEMO_MODE:
        seed_database()
    # Preload vector store
    get_vector_store()
    logger.info("Project Atlas FastAPI Service started successfully.")
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Project Atlas: Enterprise Report Copilot API",
    version="1.0.0",
    description="Agentic RAG Copilot with Entitlement Control, Conflict Detection, and Guardrails."
)

@app.middleware("http")
async def disable_shared_cache(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


DEMO_CLIENTS = {"C-01", "C-02"}


def authorize(client_id, key):
    if settings.DEMO_MODE and client_id in DEMO_CLIENTS:
        return
    expected = settings.TENANT_KEYS.get(client_id)
    if not expected or not key or not compare_digest(expected.encode(), key.encode()):
        raise HTTPException(403, "Access denied")


def verify_api_key(x_api_key: Optional[str] = Header(None, alias="X-API-Key")):
    if not settings.ATLAS_API_KEY or not x_api_key or not compare_digest(
        settings.ATLAS_API_KEY.encode(), x_api_key.encode()
    ):
        raise HTTPException(401, "Management credentials required")


# --- Pydantic Data Models ---

class ChatRequest(BaseModel):
    client_id: str = Field(..., examples=["C-01"], description="Identifier of calling client")
    message: str = Field(..., min_length=1, max_length=1500, examples=["What was the global smart water meter market size in 2024?"], description="Question prompt")

class Citation(BaseModel):
    report_id: str
    page: int
    label: str
    snippet: Optional[str] = None

class Conflict(BaseModel):
    metric: str
    sources: List[Dict[str, Any]]
    explanation: str

class ChatResponse(BaseModel):
    mode: str = "rules"
    model: Optional[str] = None
    answer: str
    citations: List[Citation] = []
    cached: bool = False
    conflicts: List[Conflict] = []
    derived_values: List[Dict[str, Any]] = []
    escalated: bool

class FeedbackRequest(BaseModel):
    client_id: str
    question: str
    answer: str
    rating: Literal["up", "down"] = Field(..., examples=["up"], description="'up' or 'down'")

class IngestResponse(BaseModel):
    status: str
    total_reports_processed: int
    total_chunks_indexed: int

from fastapi.responses import StreamingResponse, HTMLResponse, FileResponse
import json
from pathlib import Path
from app.rag.semantic_cache import get_semantic_cache

@app.get("/", response_class=HTMLResponse, tags=["Web Portal"])
def serve_portal_ui(client_id: str = "C-01"):
    if not settings.DEMO_MODE or client_id not in DEMO_CLIENTS:
        raise HTTPException(403, "Demo portal disabled or unknown workspace")
    view_path = Path(__file__).resolve().parent.parent.parent / "php-portal" / "application" / "views" / "chat_view.php"
    if not view_path.exists():
        view_path = Path(__file__).resolve().parent / "chat_view.php"
    
    with open(view_path, "r", encoding="utf-8") as f:
        html = f.read()

    return HTMLResponse(content=html)


@app.get("/forecasts")
def dashboard(client_id: str, x_api_key: Optional[str] = Header(None)):
    authorize(client_id, x_api_key)
    return forecasts(get_vector_store(), client_id)


@app.get("/source")
def source(client_id: str, report_id: str, page: int, x_api_key: Optional[str] = Header(None)):
    """Render the authorized source page from Markdown as a PDF excerpt."""
    authorize(client_id, x_api_key)
    store = get_vector_store()
    if report_id not in store.get_allowed_reports(client_id):
        raise HTTPException(403, "Report unavailable")
    doc = next((d for d in pages(store, client_id, {report_id}) if d["page"] == page), None)
    if not doc:
        raise HTTPException(404, "Page unavailable")
    buf = BytesIO()
    pdf = Canvas(buf, pagesize=(612, 792))
    pdf.setTitle(f"{report_id} - Page {page}")
    pdf.setFont("Helvetica-Bold", 15)
    pdf.drawString(40, 742, f"SentinAI  /  {report_id}  /  Page {page}  /  Source excerpt")
    pdf.setFont("Helvetica", 11)
    y = 705
    for line in doc["text"].replace("**", "").splitlines():
        for part in textwrap.wrap(line.lstrip("# "), width=83) or [""]:
            if y < 46:
                pdf.showPage()
                pdf.setFont("Helvetica", 11)
                y = 740
            pdf.drawString(40, y, part)
            y -= 16
    pdf.save()
    return Response(buf.getvalue(), media_type="application/pdf", headers={
        "Content-Disposition": f'inline; filename="source-page-{page}.pdf"'
    })


@app.get("/assets/{filename}", include_in_schema=False)
def portal_asset(filename: str):
    if not settings.DEMO_MODE or filename not in {"portal.css", "portal.js", "licenses.txt"}:
        raise HTTPException(404, "Asset unavailable")
    assets = Path(__file__).resolve().parents[2] / "php-portal" / "assets"
    if not assets.exists():
        assets = Path(__file__).resolve().parent / "assets"
    return FileResponse(assets / filename)


@app.get("/health", tags=["Monitoring"])
def health_check():
    vector_store = get_vector_store()
    cache = get_semantic_cache()
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "demo": settings.DEMO_MODE,
        "indexed_chunks": len(vector_store.chunks),
        "total_documents": vector_store.total_docs,
        "bonus_features": {
            "hybrid_search_reranker": True,
            "entitlement_semantic_cache": cache.get_stats(),
            "external_embeddings_enabled": settings.EXTERNAL_EMBEDDINGS,
            "answer_mode": settings.LLM_PROVIDER,
            "streaming_responses": True
        }
    }

@app.post("/chat", response_model=ChatResponse, tags=["Agent"])
def chat_endpoint(payload: ChatRequest, x_api_key: Optional[str] = Header(None)):
    authorize(payload.client_id, x_api_key)
    start_time = time.time()
    workflow = AgentWorkflow()
    
    try:
        response_dict = workflow.process_query(
            client_id=payload.client_id,
            question=payload.message
        )
        latency = time.time() - start_time
        logger.info(f"Query completed in {latency:.2f}s for Client {payload.client_id}")
        return response_dict
    except Exception as e:
        logger.error(f"Error handling query: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Research service unavailable")

@app.post("/chat/stream", tags=["Agent"])
def chat_stream_endpoint(payload: ChatRequest, x_api_key: Optional[str] = Header(None)):
    authorize(payload.client_id, x_api_key)
    workflow = AgentWorkflow()
    response_dict = workflow.process_query(
        client_id=payload.client_id,
        question=payload.message
    )

    def event_generator():
        # Stream text words in real time
        words = response_dict["answer"].split(" ")
        for i, word in enumerate(words):
            chunk_token = word + (" " if i < len(words) - 1 else "")
            data_token = json.dumps({"type": "token", "content": chunk_token})
            yield f"data: {data_token}\n\n"
            time.sleep(0.01)

        # Final structured metadata event
        meta = {
            "type": "done",
            "mode": response_dict.get("mode", "rules"),
            "model": response_dict.get("model"),
            "citations": response_dict.get("citations", []),
            "conflicts": response_dict.get("conflicts", []),
            "derived_values": response_dict.get("derived_values", []),
            "escalated": response_dict.get("escalated", False),
            "cached": response_dict.get("cached", False)
        }
        yield f"data: {json.dumps(meta)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.post("/ingest", response_model=IngestResponse, tags=["RAG"])
def ingest_documents(authorized: bool = Depends(verify_api_key)):
    chunks = get_vector_store(force_refresh=True).chunks
    
    reports_count = len(list(settings.REPORTS_DIR.glob("*.md")))
    return {
        "status": "success",
        "total_reports_processed": reports_count,
        "total_chunks_indexed": len(chunks)
    }

@app.get("/escalations", tags=["Escalations"])
def get_escalations(authorized: bool = Depends(verify_api_key)):
    from app.agent.escalation import EscalationManager
    return EscalationManager.get_all_escalations()

@app.post("/feedback", tags=["Feedback"])
def record_feedback(payload: FeedbackRequest, x_api_key: Optional[str] = Header(None)):
    authorize(payload.client_id, x_api_key)
    session = SessionLocal()
    try:
        fb = ChatFeedback(
            client_id=payload.client_id,
            question=payload.question,
            answer=payload.answer,
            rating=payload.rating
        )
        session.add(fb)
        session.commit()
        return {"status": "success", "message": "Feedback recorded"}
    except Exception as e:
        session.rollback()
        raise HTTPException(status_code=500, detail="Feedback service unavailable")
    finally:
        session.close()
