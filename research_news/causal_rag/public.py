"""Public question service. Does not mount the website, PDF routes or local API."""
from __future__ import annotations

import hashlib
import ipaddress
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import CACHE, DATABASE
from .index import connect, stats

PUBLIC_PORT = 8766
WEB_ORIGIN = "https://cxy0714.github.io"


class PublicQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=2, max_length=500)
    previous: str = Field(default="", max_length=500)
    document: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


def publication(file, page):
    """Generate publisher links from recognized cache identifiers only."""
    arxiv = re.fullmatch(r"(?:hexagon_)?(\d{4}\.\d{4,5}(?:v\d+)?)\.pdf", file)
    if arxiv:
        return f"https://arxiv.org/pdf/{arxiv[1]}#page={int(page)}"
    doi = re.fullmatch(r"(10\.\d{4,9})_([a-z0-9_.()-]+)\.pdf", file, re.I)
    if doi:
        suffix = doi[2].replace("_", "/") if doi[1] in ("10.1093", "10.3847") else doi[2]
        return f"https://doi.org/{doi[1]}/{quote(suffix)}"
    jmlr = re.fullmatch(r"jmlr_v(\d+)_([\d-]+)\.pdf", file)
    if jmlr:
        return f"https://www.jmlr.org/papers/v{jmlr[1]}/{jmlr[2]}.html"
    return ""


def safe_title(title):
    return re.sub(r"\S+@\S+|\b(?:\+?86[- ]?)?1[3-9]\d{9}\b", "", title).strip()[:210]


def preprints(con):
    """Use the PDF's own arXiv version so cited pages refer to the indexed edition."""
    versions = {}
    for sha, path, first in con.execute("""
        SELECT d.sha,d.path,(SELECT body FROM chunks c WHERE c.sha=d.sha AND page=1
                             ORDER BY id LIMIT 1) FROM docs d WHERE d.pages>0"""):
        match = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})v(\d+)\b", (first or "")[:600])
        if match and (path.endswith(match[1] + ".pdf") or "/10." in path):
            versions[sha] = f"{match[1]}v{match[2]}.pdf"
    return versions


def public_result(result, versions=None):
    # Reveal only the bibliographic references and short supporting excerpts.
    # Never relay arbitrary fields, local paths, original files or model errors.
    sources, claims = [], []
    for claim in result["claims"][:6]:
        source = result["sources"][claim["citation"] - 1]
        if not re.fullmatch(r"[a-f0-9]{64}", source["id"]):
            continue
        url = publication((versions or {}).get(source["id"], source["file"]), source["page"])
        if not url and not re.fullmatch(r"ocis-[\w.-]+\.pdf", source["file"]):
            continue
        excerpt = source["quote"] if "@" not in source["quote"] else ""
        # Trim along word boundaries when available, but also bound CJK text.
        end = min(170, len(excerpt))
        if end < len(excerpt):
            end = max(0, excerpt.rfind(" ", 105, end)) or end
        sources.append({
            "id": source["id"], "title": safe_title(source["title"]),
            "url": url, "page": source["page"], "method": source["method"],
            "quote": excerpt[:end] + ("…" if end < len(excerpt) else ""),
        })
        claims.append({"text": claim["text"][:500], "citation": len(sources)})
    gap = result["gap"]
    if not claims and not gap:
        gap = "未找到可以公开核对的来源。"
    return {"claims": claims, "sources": sources, "gap": gap}


class Quota:
    """Single-process concurrency, persistent global budget, short-lived IP buckets."""
    def __init__(self, path, daily):
        self.path = path
        self.daily = daily
        self.salt = secrets.token_bytes(32)
        self.busy = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS calls(t INTEGER, bucket BLOB)")

    def reserve(self, address):
        now = int(time.time())
        start_day = (now + 28800) // 86400 * 86400 - 28800
        # A single /64 counts as one source for IPv6. No raw IPs or questions in the DB.
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            raise HTTPException(403, "无法识别访问来源。") from None
        key = ip.packed if ip.version == 4 else ip.packed[:8]
        bucket = hashlib.blake2b(key, key=self.salt, digest_size=16).digest()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM calls WHERE t<?", (min(start_day, now - 600),))
            count = db.execute("SELECT count(*) FROM calls WHERE t>=?", (start_day,)).fetchone()[0]
            if count >= self.daily:
                raise HTTPException(429, "今日实时问答额度已用完，请明天再试。")
            count = db.execute("SELECT count(*) FROM calls WHERE t>? AND bucket=?",
                               (now - 600, bucket)).fetchone()[0]
            if count >= 3:
                raise HTTPException(429, "同一来源每 10 分钟可提问 3 次，请稍后再试。")
            if db.execute("SELECT count(*) FROM calls WHERE t>?", (now - 60,)).fetchone()[0] >= 2:
                raise HTTPException(429, "当前提问较多，请稍等一分钟。")
            db.execute("INSERT INTO calls VALUES (?,?)", (now, bucket))


def create_public_app(agent, *, db=DATABASE, quota_path=CACHE / "public-quota.db", daily=100):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    quota = Quota(quota_path, daily)
    with closing(connect(db)) as con:
        counts = stats(con)
        versions = preprints(con)
    status = {"documents": counts["documents"], "pages": counts["pages"],
              "model": agent.model, "mode": "public"}

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        if request.method == "POST":
            if request.headers.get("origin") != WEB_ORIGIN:
                return JSONResponse({"detail": "请从网站提问。"}, 403)
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                return JSONResponse({"detail": "只接受 JSON。"}, 415)
            length = request.headers.get("content-length", "")
            if not re.fullmatch(r"[0-9]{1,5}", length) or int(length) > 8192:
                return JSONResponse({"detail": "问题过长。"}, 413)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    app.add_middleware(CORSMiddleware, allow_origins=[WEB_ORIGIN], allow_methods=["POST", "GET"],
                       allow_headers=["Content-Type"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost",
                                                           "*.trycloudflare.com"])

    @app.exception_handler(RequestValidationError)
    async def validation(_request, _exc):
        return JSONResponse({"detail": "请输入 2 至 500 字的研究问题。"}, 422)

    @app.get("/api/causal/status")
    def health():
        return status

    @app.post("/api/causal/ask")
    def ask(body: PublicQuestion, request: Request):
        if not quota.busy.acquire(blocking=False):
            raise HTTPException(429, "正在回答另一位读者的问题，请稍后再试。")
        try:
            # Only cloudflared talks to this loopback port. Never use X-Forwarded-For.
            quota.reserve(request.headers.get("cf-connecting-ip", ""))
            try:
                return public_result(agent.ask(body.question, body.previous, body.document), versions)
            except Exception as exc:
                print(f"Public question failed ({type(exc).__name__})", flush=True)
                raise HTTPException(503, "实时问答暂时不可用，请稍后重试。") from None
        finally:
            quota.busy.release()

    return app


def serve_public(agent):
    import uvicorn

    daily = int(os.getenv("RAG_PUBLIC_DAILY", "100"))
    uvicorn.run(create_public_app(agent, daily=daily), host="127.0.0.1",
                port=PUBLIC_PORT, proxy_headers=False, access_log=False,
                limit_concurrency=24, timeout_keep_alive=5)
