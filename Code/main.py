"""HTTP boundary for Course Compass. Run: uvicorn Code.main:app --host 127.0.0.1 --port 8000"""
from __future__ import annotations

import hmac
import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.security import APIKeyHeader
from pydantic import AfterValidator, BaseModel, Field

from .course_core import DEPARTMENTS, document_path, get_assistant


log = logging.getLogger("course_compass.api")
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def configured_api_keys() -> list[str]:
    """Keys from the API_KEYS env var (comma-separated), read per request so tests/ops can change it."""
    return [k.strip() for k in os.environ.get("API_KEYS", "").split(",") if k.strip()]


def require_api_key(supplied: str | None = Depends(_api_key_header)) -> None:
    """No keys configured: open (startup warns). Keys configured: X-API-Key must match one, in constant time."""
    keys = configured_api_keys()
    if not keys:
        return
    supplied_bytes = (supplied or "").encode("utf-8")
    matched = False
    for key in keys:  # no early exit, so timing does not reveal which key matched
        matched |= hmac.compare_digest(supplied_bytes, key.encode("utf-8"))
    if not supplied or not matched:
        raise HTTPException(status_code=401, detail="Missing or invalid API key",
                            headers={"WWW-Authenticate": "ApiKey"})


def _known_department(value: str) -> str:
    if value not in DEPARTMENTS:
        raise ValueError(f"Unknown programme; choose one of: {', '.join(DEPARTMENTS)}")
    return value

Department = Annotated[str, AfterValidator(_known_department)]


class QueryRequest(BaseModel):
    question: str = Field(min_length=4, max_length=800)
    department: Department


class SourceReference(BaseModel):
    id: str
    document: str
    page: int | None
    department: str
    excerpt: str
    table: bool = False


class QueryResponse(BaseModel):
    question: str
    department: str
    retrieval_mode: str
    mode: str
    answer: str
    sources: list[SourceReference]
    warning: str | None = None
    grounding: dict[str, Any] | None = None
    review: dict[str, Any] | None = None
    table_check: dict[str, Any] | None = None
    verdict: str | None = None
    verdict_text: str | None = None
    searched_terms: list[str] = []
    question_language: str | None = None
    second_look: bool = False
    usage: dict[str, Any] | None = None
    model: str | None = None
    cached: bool = False


class CompareRequest(BaseModel):
    question: str = Field(min_length=4, max_length=800)
    departments: list[Department] | None = None


class CompareResponse(BaseModel):
    question: str
    results: list[QueryResponse]
    summary: str | None = None
    answered: list[str]


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if not configured_api_keys():
        log.warning("API_KEYS is not set: the HTTP API is UNAUTHENTICATED. Set API_KEYS=key1,key2 "
                    "and send X-API-Key to require authentication (/health stays open).")
    yield


app = FastAPI(title="Course Compass — AI University Course Assistant", version="4.0.0",
              lifespan=_lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": "course-compass"}


@app.get("/departments", dependencies=[Depends(require_api_key)])
def departments():
    return [{"id": k, "name": v} for k, v in DEPARTMENTS.items()]


@app.get("/stats", dependencies=[Depends(require_api_key)])
def stats():
    """Process-local counters: model calls avoided, tokens spent, cache hits."""
    assistant = get_assistant()
    return {
        "chat_model": assistant.chat_model if assistant.client else None,
        "review_model": assistant.review_model if assistant.second_reader else None,
        "ai_available": assistant.ai_available,
        "embedding_model": assistant.embedding_model if assistant.vector_enabled else None,
        "passages": len(assistant.passages),
        "counters": dict(assistant.stats),
    }


@app.post("/ask", response_model=QueryResponse, dependencies=[Depends(require_api_key)])
def ask(request: QueryRequest):
    try:
        return get_assistant().ask(request.question, request.department)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        # Do not leak API keys, filesystem paths, or document contents to callers.
        raise HTTPException(status_code=503, detail="Course assistant unavailable") from exc


@app.post("/compare", response_model=CompareResponse, dependencies=[Depends(require_api_key)])
def compare(request: CompareRequest):
    try:
        return get_assistant().compare(request.question, request.departments)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Course assistant unavailable") from exc


@app.get("/page", dependencies=[Depends(require_api_key)])
def page_image(department: Department, document: str = Query(max_length=200),
         page: int = Query(ge=1, le=150), highlight: str = Query("", max_length=600),
               crop: bool = False):
    """PNG of a cited PDF page with the supporting sentence highlighted."""
    from .page_view import render_page
    try:
        path = document_path(department, document)
        return Response(render_page(path, page, highlight, crop=crop), media_type="image/png")
    except (ValueError, IndexError) as exc:
        raise HTTPException(status_code=404, detail="Page not available") from exc
