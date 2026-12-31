from types import SimpleNamespace

import pytest

from research_news.causal_rag import agent, index, ocr


BODY = (
    "Parallel trends is an assumption about untreated potential outcomes. "
    "The identifying assumptions differ across treatment cohorts."
)


@pytest.fixture
def library(tmp_path, monkeypatch):
    data = tmp_path / "data"
    db = tmp_path / "private" / "rag.db"
    paper = data / "highlights" / "causal_inference" / "a.pdf"
    paper.parent.mkdir(parents=True)
    paper.write_bytes(b"%PDF-test")
    other = data / "highlights" / "other"
    other.mkdir()
    (other / "copy.pdf").write_bytes(paper.read_bytes())
    (other / "space.pdf").write_bytes(b"%PDF-space")
    (other / "read.md").write_text("NEVER_INDEX_THIS", encoding="utf8")
    (data / "deep_reads_index.json").write_text("NEVER_INDEX_THIS", encoding="utf8")
    (data / "unrelated.pdf").write_bytes(b"%PDF-ignored")

    def fake_extract(path, preview=False):
        if path.name == "space.pdf":
            return ["Estimating the outer radius of a star from light curves."]
        assert path == paper
        return ["", BODY]

    monkeypatch.setattr(index, "extract", fake_extract)
    monkeypatch.setattr(index, "verify_pdf", lambda path, pages: "Cohort comparison")
    assert index.build(data, db) == 0
    return data, db, paper


def test_only_pdfs_dedup_and_incremental_cleanup(library, monkeypatch):
    data, db, paper = library
    con = index.connect(db)
    before = index.stats(con)
    assert before["files"] == 3 and before["unique_files"] == 2
    assert before["documents"] == 1 and before["pages"] == 2
    assert tuple(con.execute("SELECT body,page FROM chunks").fetchone()) == (BODY, 2)
    monkeypatch.setattr(index, "extract", lambda *_: pytest.fail("unchanged PDF reread"))
    index.build(data, db)
    assert index.stats(con) == before
    paper.unlink()
    (data / "highlights" / "other" / "copy.pdf").unlink()
    index.build(data, db)
    assert index.stats(con)["passages"] == 0
    assert not con.execute("SELECT rowid FROM fulltext WHERE fulltext MATCH 'trends'").fetchall()
    con.close()


def test_only_sparse_pages_go_to_ocr(library, monkeypatch):
    data, db, paper = library
    calls = []

    def recognize(path, page):
        calls.append((path, page))
        return "Identification under staggered adoption of treatment."

    monkeypatch.setattr(ocr, "recognize", recognize)
    ocr.run_ocr(data, db)
    ocr.run_ocr(data, db)
    assert calls == [(paper, 1)]
    con = index.connect(db)
    assert [tuple(r) for r in con.execute("SELECT page,method FROM chunks ORDER BY page")] == [
        (1, "ocr"), (2, "text")]
    con.close()


def test_form_feeds_in_a_font_do_not_shift_page_numbers(monkeypatch, tmp_path):
    monkeypatch.setattr(index.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(stdout=b"Chart\x00\x0cTitle\n\f\fNext page\n\f"))
    assert index.extract(tmp_path / "example.pdf") == ["Chart\x00\x0cTitle\n", "", "Next page\n"]
    text = "Causal inference. " * 250
    chunks = list(index.passages(text))
    assert len(chunks) > 1 and all(len(piece) <= 1350 for piece in chunks)
    assert "Causal inference." in chunks[-1]


def test_verification_removes_invented_quotes_and_wrong_sources(library):
    _, db, _ = library
    con = index.connect(db)
    rows = con.execute("SELECT * FROM chunks JOIN docs USING(sha)").fetchall()
    valid = {"source": 1, "text": "Valid"}
    _, spans = agent.numbered_evidence(rows)
    spans[3] = (rows[0], "invented " + BODY)
    result = agent.verify({"claims": [valid, dict(valid, source=0), dict(valid, source=2),
                                      dict(valid, source=3)]}, spans)
    assert result["claims"] == [{"text": "Valid", "citation": 1}]
    assert result["sources"][0]["file"] == "a.pdf"
    assert result["sources"][0]["page"] == 2
    assert result["sources"][0]["quote"] == BODY
    assert result["gap"]
    assert not agent.verify({"claims": []}, rows)["sources"]
    con.close()


def test_bilingual_retrieval_and_document_scope(library):
    np = pytest.importorskip("numpy")
    _, db, paper = library
    con = index.connect(db)
    encoder = SimpleNamespace(encode=lambda texts: np.ones((len(texts), 2), dtype="f"))
    args = (con, encoder, "平行趋势", "parallel trends", ["parallel trends", '") OR *'])
    assert agent.retrieve(*args, index.digest(paper))[0]["body"] == BODY
    assert not agent.retrieve(*args, "0" * 64)
    con.close()


def test_method_and_comparison_terms_are_retrieved_across_unit_names(library):
    np = pytest.importorskip("numpy")
    _, db, paper = library
    con = index.connect(db)
    body = ("Under staggered adoption, two-way fixed effects can compare the treated "
            "with never-treated, not-yet-treated, and already-treated jurisdictions.")
    con.execute("INSERT INTO chunks(sha,page,method,body) VALUES(?,1,'text',?)",
                (index.digest(paper), body))
    encoder = SimpleNamespace(encode=lambda texts: np.ones((len(texts), 2), dtype="f"))
    rows = agent.retrieve(con, encoder, "哪些对照组", "Who are the controls?",
                          ["never-treated units", "not-yet-treated units"])
    assert rows[0]["body"] == body
    assert agent._phrase("experimental units") == "experimental units"
    assert agent._phrase("treatment effect heterogeneity") == "treatment effect heterogeneity"
    con.close()


def test_agent_refusal_and_exact_evidence_only(library, monkeypatch):
    _, db, _ = library
    con = index.connect(db)
    rows = con.execute("SELECT * FROM chunks JOIN docs USING(sha)").fetchall()
    calls = []
    replies = iter(['{"phrases":[]}', '{"phrases":["parallel trends"]}',
                    '{"claims":[{"source":1,"text":"A"}]}'])

    def chat(messages, **kwargs):
        calls.append(messages)
        return next(replies)

    monkeypatch.setattr(agent, "retrieve", lambda *args: rows)
    bot = agent.Agent(SimpleNamespace(model_fast="fake", chat=chat), None, db)
    assert not bot.ask("weather")["claims"]
    assert len(calls) == 1
    assert bot.ask("why?", "parallel trends")["sources"][0]["page"] == 2
    assert BODY in calls[-1][-1]["content"]
    assert "NEVER_INDEX_THIS" not in str(calls)
    con.close()


def test_api_origin_host_stale_pdf_and_errors(library, tmp_path):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from research_news.causal_rag.server import create_app

    data, db, paper = library

    def fail(*_):
        raise RuntimeError("SECRET")

    bot = SimpleNamespace(model="local", ask=fail)
    app = create_app(bot, db=db, data=data, site=tmp_path / "absent")
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    base = "/api/causal/"
    bad = {"Origin": "https://example.org"}
    assert client.get(base + "status", headers={"Host": "example.org"}).status_code == 400
    assert client.get(base + "status", headers=bad).status_code == 403
    assert client.post(base + "ask", headers=bad, json={"question": "x"}).status_code == 403
    assert client.post(base + "ask", content="text").status_code == 415
    assert client.post(base + "ask", json={"question": "x" * 1201}).status_code == 422
    assert client.post(base + "ask", json={"question": " "}).status_code == 422
    assert client.post(base + "ask", json={"question": "x", "document": "../a.pdf"}).status_code == 422
    res = client.post(base + "ask", json={"question": "x"})
    assert res.status_code == 502 and "SECRET" not in res.text
    assert client.get(base + "status", headers={"Origin": "https://cxy0714.github.io"}).status_code == 403
    preflight = client.options(base + "ask", headers={
        "Origin": "http://127.0.0.1:8000", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Private-Network": "true",
    })
    assert preflight.headers["access-control-allow-private-network"] == "true"
    assert preflight.headers["access-control-allow-origin"] == "http://127.0.0.1:8000"
    url = base + "pdf/" + index.digest(paper)
    assert client.get(url).content == paper.read_bytes()
    paper.write_bytes(b"%PDF-new")
    assert client.get(url).status_code == 404
    assert client.get(base + "pdf/missing").status_code == 404
