"""Public boundary tests. No network, papers, credentials or model are required."""
from types import SimpleNamespace

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from research_news.causal_rag import catalog, index, public  # noqa: E402


@pytest.fixture
def gateway(tmp_path):
    path = tmp_path / "corpus.db"
    con = index.connect(path)
    index.init(con)
    con.close()
    bot = SimpleNamespace(model="fake")
    app = public.create_public_app(bot, db=path, quota_path=tmp_path / "quota.db")
    client = TestClient(app, base_url="https://gateway.trycloudflare.com")
    client.headers.update({"Origin": public.WEB_ORIGIN, "CF-Connecting-IP": "192.0.2.1"})
    return client, bot


ASK = "/api/causal/ask"


def test_public_api_has_no_files(gateway):
    client, _ = gateway
    status = client.get("/api/causal/status")
    assert status.json()["mode"] == "public"
    assert status.json()["quota"] == {"daily_limit": 200, "remaining": 200}
    assert status.headers["access-control-allow-origin"] == public.WEB_ORIGIN
    for url in ["/", "/.env", "/docs", "/openapi.json", "/api/causal/pdf/" + "a" * 64,
                "/data/highlights/test.pdf", "/.cache/causal-rag/library.sqlite3"]:
        assert client.get(url).status_code == 404
    opts = client.options(ASK, headers={"Access-Control-Request-Method": "POST",
                                       "Access-Control-Request-Headers": "Content-Type"})
    assert opts.status_code == 200
    assert "access-control-allow-private-network" not in opts.headers


def test_controls_run_before_inference(gateway):
    client, bot = gateway
    bot.ask = lambda *_: pytest.fail("should not run")
    body = {"question": "test"}
    assert client.post(ASK, headers={"Origin": "https://example.org"}, json=body).status_code == 403
    assert client.post(ASK, json={"question": "x" * 501}).status_code == 422
    assert client.post(ASK, json={**body, "model": "other"}).status_code == 422
    assert client.post(ASK, json={"question": "x" * 9000}).status_code == 413
    assert client.post(ASK, content="test").status_code == 415
    del client.headers["CF-Connecting-IP"]
    assert client.post(ASK, json=body).status_code == 403


def test_only_public_fields_are_sent(gateway):
    client, bot = gateway
    bot.ask = lambda *_: {
        "claims": [{"text": "test", "citation": 1}],
        "sources": [{"file": "2605.01234.pdf", "page": 8, "id": "1"*64,
                     "quote": "word " * 78, "title": "Research", "method": "text",
                     "path": "private"}],
        "gap": "", "token": "private",
    }
    r = client.post(ASK, json={"question": "What is DML?"})
    assert r.status_code == 200
    assert r.json()["quota"] == {"daily_limit": 200, "remaining": 199}
    assert "private" not in r.text and "file" not in r.json()["sources"][0]
    s = r.json()["sources"][0]
    assert len(s["quote"]) <= 171
    assert s["url"] == "https://arxiv.org/pdf/2605.01234#page=8"
    assert public.publication("10.1016_j.jeconom.2026.106302.pdf", 1).startswith("https://doi.org/")
    assert public.publication("10.1093_biomtc_ujag157.pdf", 3) == "https://doi.org/10.1093/biomtc/ujag157"
    assert not public.publication("../../test.pdf", 2)
    assert not public.publication("https://example.com/", 2)


def test_limits_persist_and_do_not_log_questions(gateway, tmp_path, monkeypatch):
    client, bot = gateway
    clock = [1000000000]
    monkeypatch.setattr(public, "time", SimpleNamespace(time=lambda: clock[0]))
    bot.ask = lambda *_: {"claims": [], "sources": [], "gap": "ok"}

    def ask():
        return client.post(ASK, json={"question": "personal_question"})

    assert ask().status_code == ask().status_code == 200
    assert ask().status_code == 429
    clock[0] += 61
    assert ask().status_code == 200
    assert ask().status_code == 429
    path = tmp_path / "quota.db"
    assert b"192.0.2.1" not in path.read_bytes() and b"personal_question" not in path.read_bytes()
    with pytest.raises(public.HTTPException) as exc:
        public.Quota(path, daily=3).reserve("192.0.2.2")
    assert exc.value.status_code == 429
    clock[0] += 86400
    assert ask().status_code == 200


def test_shared_daily_cap_and_beijing_midnight(gateway, tmp_path, monkeypatch):
    client, bot = gateway
    midnight = 20000 * 86400 - 8 * 3600
    clock = [midnight - 200 * 240 - 1]
    monkeypatch.setattr(public, "time", SimpleNamespace(time=lambda: clock[0]))
    bot.ask = lambda *_: {"claims": [], "sources": [], "gap": "ok"}
    for i in range(200):
        # Space the simulated visitors out so the daily limit is the only one hit.
        response = client.post(ASK, json={"question": "DML?"}, headers={
            "CF-Connecting-IP": f"192.0.2.{i + 1}"})
        assert response.json()["quota"]["remaining"] == 199 - i
        clock[0] += 240
    assert clock[0] == midnight - 1
    quota = public.Quota(tmp_path / "quota.db", daily=999)
    assert quota.status() == {"daily_limit": 200, "remaining": 0}
    assert client.post(ASK, json={"question": "DML?"}).status_code == 429
    assert client.get("/api/causal/status").json()["quota"]["remaining"] == 0
    clock[0] += 1
    assert quota.status()["remaining"] == 200
    assert client.post(ASK, json={"question": "DML?"}).json()["quota"]["remaining"] == 199


def test_short_quote_preserves_lists_and_redacts_email():
    tail = "treated versus never treated, not-yet-treated, and already treated."
    assert public.short_quote("Introduction " * 16 + "comparisons: " + tail) == "…" + tail
    assert public.short_quote("Researcher hello@example.org") == ""
    assert len(public.short_quote("文" * 400)) == 171


def test_model_errors_redacted(gateway):
    client, bot = gateway

    def fail(*_):
        raise RuntimeError("hidden credential")

    bot.ask = fail
    response = client.post(ASK, json={"question": "test"})
    assert response.status_code == 503 and "hidden credential" not in response.text


def test_catalog_keeps_only_reviewed_passages_and_links_to_indexed_version(tmp_path, monkeypatch):
    con = index.connect(tmp_path / "test.db")
    index.init(con)
    sha = "a" * 64
    con.execute("INSERT INTO docs VALUES(?,?,?,?,1)",
                (sha, "highlights/causal_inference/10.1093_test_abc.pdf", "Title a@x.edu", 4))
    con.execute("INSERT INTO chunks(sha,page,method,body) VALUES(?,1,'text',?)",
                (sha, "arXiv:2401.00001v2 [stat.ME] Private metadata"))
    con.execute("INSERT INTO chunks(sha,page,method,body) VALUES(?,3,'text',?)",
                (sha, "Private paragraph mentions double machine learning here."))
    reviewed = {0: [("10.1093_test_abc", 3, "double machine learning", "Test")]}
    monkeypatch.setattr(catalog, "REVIEWED", reviewed)
    data = catalog.catalog(con)
    assert "Private" not in str(data) and "highlights" not in str(data) and "@" not in str(data)
    paper, = data["papers"]
    assert paper["topics"]["0"] == 3 and paper["title"] == "Title"
    source, = data["examples"][0]["result"]["sources"]
    assert source["url"] == "https://arxiv.org/pdf/2401.00001v2#page=3"
    assert source["quote"] == "double machine learning"
    con.execute("DELETE FROM chunks WHERE page=3")
    with pytest.raises(ValueError, match="Recheck evidence"):
        catalog.catalog(con)
    con.close()
