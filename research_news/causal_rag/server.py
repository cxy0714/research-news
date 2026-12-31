"""Loopback-only companion to the static Research News site."""
from __future__ import annotations

import threading
from contextlib import closing

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import CACHE, DATA, DATABASE
from .index import connect, digest, stats

PORT = 8765
ORIGINS = (
    "https://cxy0714.github.io",
    f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}",
    "http://127.0.0.1:8000", "http://localhost:8000",
)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=1200)
    previous: str = Field(default="", max_length=1200)
    document: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


def create_app(agent, *, db=DATABASE, data=DATA, site=CACHE / "site"):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    gate = threading.Lock()
    app.add_middleware(CORSMiddleware, allow_origins=list(ORIGINS),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin is not None and origin not in ORIGINS:
            return JSONResponse({"detail": "来源不受信任"}, 403)
        if request.method == "POST":
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"detail": "只接受 JSON"}, 415)
            if not request.headers.get("content-length", "").isdigit() or int(
                request.headers["content-length"]
            ) > 16384:
                return JSONResponse({"detail": "问题过长"}, 413)
        response = await call_next(request)
        if request.method == "OPTIONS" and origin in ORIGINS:
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/api/causal/status")
    def status():
        with closing(connect(db)) as con:
            return {**stats(con), "model": agent.model}

    @app.post("/api/causal/ask")
    def ask(body: Question):
        if not gate.acquire(blocking=False):
            raise HTTPException(429, "上一个问题仍在处理，请稍后再试。")
        try:
            return agent.ask(body.question, body.previous, body.document)
        except Exception as exc:
            # The OpenAI client may include the request or key in an error.
            print(f"Question failed ({type(exc).__name__})", flush=True)
            raise HTTPException(502, "本地检索或交大模型调用失败，请稍后再试。") from None
        finally:
            gate.release()

    @app.get("/api/causal/pdf/{sha}")
    def pdf(sha: str):
        with closing(connect(db)) as con:
            row = con.execute("SELECT path FROM docs WHERE sha=? AND pages>0", (sha,)).fetchone()
        if row is None:
            raise HTTPException(404, "未找到论文")
        path = data / row["path"]
        if (not path.is_file() or path.suffix.lower() != ".pdf"
                or not path.resolve().is_relative_to(data.resolve()) or digest(path) != sha):
            raise HTTPException(404, "原件已移动或更新，请重新建库。")
        return FileResponse(path, media_type="application/pdf", filename=path.name,
                            content_disposition_type="inline")

    if site.is_dir():
        app.mount("/", StaticFiles(directory=site, html=True))
    return app
