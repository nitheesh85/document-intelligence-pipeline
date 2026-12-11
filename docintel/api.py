"""HTTP API. A thin layer: all behaviour lives in pipeline.py, which is tested without a web server.

Run:  uvicorn docintel.api:app --reload
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .pipeline import Pipeline, ReviewError, build_pipeline_from_env


class DocumentIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    text: str = Field(min_length=1, max_length=200_000)


class Reviewer(BaseModel):
    reviewer: str = Field(min_length=1, max_length=100)


class Rejection(Reviewer):
    reason: str = Field(default="", max_length=500)


class Correction(Reviewer):
    fields: dict[str, str]


def create_app(pipeline: Pipeline | None = None) -> FastAPI:
    app = FastAPI(title="Document Intelligence Pipeline", version="1.0.0")
    state = {"pipeline": pipeline}

    def pl() -> Pipeline:
        if state["pipeline"] is None:
            state["pipeline"] = build_pipeline_from_env()
        return state["pipeline"]

    def public(doc: dict) -> dict:
        return {k: v for k, v in doc.items() if k != "text"}

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/documents", status_code=201)
    def submit(body: DocumentIn) -> dict:
        result = pl().process_text(body.filename, body.text)
        return {"id": result.doc_id, "status": result.status, "reasons": result.reasons,
                "invoice": result.invoice}

    @app.get("/documents")
    def list_documents(status: str | None = None, limit: int = 100) -> list[dict]:
        return [public(d) for d in pl().store.list(status, min(max(limit, 1), 500))]

    @app.get("/documents/{doc_id}")
    def get_document(doc_id: str) -> dict:
        doc = pl().store.get(doc_id)
        if doc is None:
            raise HTTPException(404, "document not found")
        return doc

    def review(action, doc_id: str, *args) -> dict:
        try:
            result = action(doc_id, *args)
        except KeyError:
            raise HTTPException(404, "document not found") from None
        except ReviewError as exc:
            raise HTTPException(422, {"message": str(exc), "errors": exc.errors}) from None
        return {"id": doc_id, "result": result or "ok"}

    @app.post("/documents/{doc_id}/approve")
    def approve(doc_id: str, body: Reviewer) -> dict:
        return review(pl().approve, doc_id, body.reviewer)

    @app.post("/documents/{doc_id}/reject")
    def reject(doc_id: str, body: Rejection) -> dict:
        return review(pl().reject, doc_id, body.reviewer, body.reason)

    @app.post("/documents/{doc_id}/correct")
    def correct(doc_id: str, body: Correction) -> dict:
        return review(lambda d, *_: pl().correct(d, body.fields, body.reviewer), doc_id)

    return app


app = create_app()
