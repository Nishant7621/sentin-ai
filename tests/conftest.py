"""Keep test traffic away from configured tenant databases and external services."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
_tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = os.environ["READONLY_DATABASE_URL"] = "sqlite:///" + str(Path(_tmp.name) / "tests.db")
os.environ.update(DEMO_MODE="true", EXTERNAL_EMBEDDINGS="false", LLM_PROVIDER="extractive", GEMINI_API_KEY="", HUGGINGFACE_API_KEY="")
from app.database.seed import seed_database

seed_database()
