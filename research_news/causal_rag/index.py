"""Incremental, page-preserving PDF index. No manifests, notes, or web pages."""
from __future__ import annotations

import hashlib
import re
import sqlite3
import subprocess
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from . import DATA, DATABASE

TOPIC = re.compile(
    r"\b(causal(?:ity|ly)?|counterfactuals?|treatment effects?|potential outcomes?|"
    r"instrumental variables?|propensity scores?|confound(?:er|ing)|"
    r"double machine learning|difference[s]?[- ]in[- ]differences?|"
    r"regression discontinuity|synthetic controls?|target trial|"
    r"mediation analysis|marginal structural models?|mendelian randomi[sz]ation|"
    r"treatment regimes?|policy evaluation|randomi[sz]ed (?:controlled )?trials?)\b"
    r"|因果|倾向得分|工具变量|双重机器学习|潜在结果|反事实|处理效应", re.I,
)


def connect(db=DATABASE):
    db.parent.mkdir(exist_ok=True, parents=True)
    con = sqlite3.connect(db, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init(con):
    con.executescript("""
        PRAGMA journal_mode = WAL;
        CREATE TABLE IF NOT EXISTS files(
            path TEXT PRIMARY KEY, size INTEGER, mtime INTEGER, sha TEXT);
        CREATE TABLE IF NOT EXISTS docs(
            sha TEXT PRIMARY KEY, path TEXT, title TEXT, pages INTEGER, core INTEGER);
        CREATE TABLE IF NOT EXISTS chunks(
            id INTEGER PRIMARY KEY, sha TEXT REFERENCES docs ON DELETE CASCADE,
            page INTEGER, method TEXT, body TEXT);
        CREATE INDEX IF NOT EXISTS by_page ON chunks(sha,page);
        CREATE VIRTUAL TABLE IF NOT EXISTS fulltext USING fts5(
            body, content=chunks, content_rowid=id, tokenize='porter unicode61');
        CREATE TRIGGER IF NOT EXISTS insert_chunk AFTER INSERT ON chunks BEGIN
            INSERT INTO fulltext(rowid,body) VALUES(new.id,new.body);
        END;
        CREATE TRIGGER IF NOT EXISTS delete_chunk AFTER DELETE ON chunks BEGIN
            INSERT INTO fulltext(fulltext,rowid,body) VALUES('delete',old.id,old.body);
        END;
        CREATE TABLE IF NOT EXISTS scans(
            sha TEXT REFERENCES docs ON DELETE CASCADE, page INTEGER,
            status TEXT DEFAULT 'pending', PRIMARY KEY(sha,page));
        CREATE TABLE IF NOT EXISTS vectors(
            sha TEXT PRIMARY KEY REFERENCES docs ON DELETE CASCADE, embedding BLOB);
    """)


def source_files(data: Path):
    """Only these cache directories contain original papers or seminar slides."""
    for pattern in ("highlights/*/*.pdf", "conferences/*/pdfs/*.pdf", "talks/slides/*.pdf"):
        for path in sorted(data.glob(pattern)):
            if path.is_file() and path.resolve() == path.absolute():
                yield path


def core(path: str):
    return path.startswith(("highlights/causal_inference/", "highlights/efficiency_dml/",
                            "talks/slides/ocis-"))


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def extract(path, preview=False):
    cmd = ["pdftotext", "-enc", "UTF-8"]
    if preview:
        cmd.extend(["-l", "2"])
    run = subprocess.run(
        [*cmd, str(path), "-"], capture_output=True, check=True, timeout=75,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    # A broken embedded font can also emit U+000C *inside* a chart label.
    raw = run.stdout.decode("utf-8", "replace").removesuffix("\f")
    return re.split(r"(?<![^\n\f])\f", raw)


def clean(raw):
    text = unicodedata.normalize("NFKC", raw).replace("\u00ad", "")
    text = re.sub(r"(?<=[a-z])-\s*\n\s*(?=[a-z])", "", text)
    return " ".join(re.sub(r"[\x00-\x1f]", " ", text).split())


def passages(text, size=1350, overlap=160):
    while len(text) > size:
        stop = text.rfind(". ", size // 2, size)
        if stop < 0:
            stop = text.rfind(" ", size // 2, size)
        stop = stop + 1 if stop > 0 else size
        yield text[:stop].strip()
        start = text.find(" ", stop - overlap, stop)
        text = text[start + 1 if start >= 0 else stop - overlap:]
    if text.strip():
        yield text.strip()


def needs_ocr(text):
    return (sum(c.isalpha() for c in text) < 24
            or text.count("\ufffd") > max(5, len(text) // 40)
            or text.count("(cid:") > 3)


def verify_pdf(path, pages):
    import pypdfium2 as pdf

    with pdf.PdfDocument(path) as doc:
        title = clean(doc.get_metadata_dict().get("Title", ""))
        if len(pages) != len(doc):
            # Never offset a citation by guessing which page break was wrong.
            pages[:] = [page.get_textpage().get_text_bounded() for page in doc]
    if 12 <= len(title) <= 260 and not re.search(
        r"Microsoft|PowerPoint|untitled|\.dvi|\.tex|\.pdf|^arXiv:", title, re.I
    ):
        return title
    # Empty metadata is common. Prefer a heading to an author or affiliation.
    for block in re.split(r"\n\s*\n", pages[0].replace("\r", ""))[:6]:
        lines = [clean(x) for x in block.strip().splitlines()]
        if not lines or re.search(
            r"^arxiv:|^https?:|^doi:|^copyright|^journal of|^downloaded |^preprint|"
            r"^abstract|^university|^department|^accepted|@",
            lines[0], re.I,
        ):
            continue
        heading = []
        for line in lines[:3]:
            if re.search(r"@|\b(university|department|institute)\b", line, re.I):
                break
            if heading and ("," in line or re.fullmatch(r"(?:[A-Z][a-z]+ ){1,2}[A-Z][a-z]+", line)):
                break
            heading.append(line)
        line = " ".join(heading)
        if len(line) >= 18:
            return line[:160].strip()
    return path.stem


def add_page(con, sha, page, text, method):
    con.executemany("INSERT INTO chunks(sha,page,method,body) VALUES (?,?,?,?)",
                    ((sha, page, method, body) for body in passages(text)))


def _read(item):
    path, sha, rel = item
    try:
        if not core(rel):
            preview = clean(" ".join(extract(path, preview=True)))
            if preview and not needs_ocr(preview) and not TOPIC.search(preview):
                return item, [], None
        return item, extract(path), None
    except (OSError, subprocess.SubprocessError) as exc:
        return item, [], exc


def build(data=DATA, db=DATABASE, *, workers=4, refresh=False):
    """Reuse unchanged files. Delete stale chunks, vectors and OCR records together."""
    with closing(connect(db)) as con:
        init(con)
        known = {r["path"]: r for r in con.execute("SELECT * FROM files")}
        old = {r["sha"]: r for r in con.execute("SELECT * FROM docs")}
        current, selected = [], {}
        for path in source_files(data):
            rel = path.relative_to(data).as_posix()
            info = path.stat()
            prev = known.get(rel)
            stamp = (info.st_size, info.st_mtime_ns)
            if not refresh and prev and (prev["size"], prev["mtime"]) == stamp:
                sha = prev["sha"]
            else:
                sha = digest(path)
            current.append((rel, *stamp, sha))
            if sha not in selected or core(rel):
                selected[sha] = rel
        print(f"{len(current)} PDF files, {len(selected)} unique", flush=True)
        if not current and old:
            raise RuntimeError("PDF cache is empty. Check the data directory before rebuilding.")
        todo = []
        with con:
            con.execute("DELETE FROM files")
            con.executemany("INSERT INTO files VALUES (?,?,?,?)", current)
            con.executemany("DELETE FROM docs WHERE sha=?", ((k,) for k in old.keys() - selected.keys()))
            for sha, rel in selected.items():
                if refresh or sha not in old or old[sha]["core"] != core(rel):
                    todo.append((data / rel, sha, rel))
                elif old[sha]["path"] != rel:
                    con.execute("UPDATE docs SET path=? WHERE sha=?", (rel, sha))

        todo.sort(key=lambda item: not core(item[2]))
        failed = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for n, ((path, sha, rel), pages, error) in enumerate(pool.map(_read, todo), 1):
                if n % 100 == 0:
                    print(f"Read {n}/{len(todo)} files", flush=True)
                if not error and pages:
                    try:
                        title = verify_pdf(path, pages)
                    except Exception as exc:
                        error = exc
                if error:
                    failed += 1
                    print(f"Skipped {rel}: {error}", flush=True)
                    continue
                con.execute("DELETE FROM docs WHERE sha=?", (sha,))
                con.execute("INSERT INTO docs VALUES (?,?,?,?,?)",
                            (sha, rel, title if pages else "", len(pages), core(rel)))
                for num, raw in enumerate(pages, 1):
                    text = clean(raw)
                    if needs_ocr(text) or raw.count("\x00") > 30:
                        con.execute("INSERT INTO scans(sha,page) VALUES (?,?)", (sha, num))
                    if text:
                        add_page(con, sha, num, text, "text")
                if n % 25 == 0:
                    con.commit()
        con.commit()
        print(stats(con), flush=True)
        return failed


def stats(con):
    row = con.execute("""
        SELECT (SELECT count(*) FROM files) AS files,
               (SELECT count(*) FROM docs) AS unique_files,
               (SELECT count(*) FROM docs WHERE pages>0) AS documents,
               (SELECT coalesce(sum(pages),0) FROM docs) AS pages,
               (SELECT count(*) FROM chunks) AS passages,
               (SELECT count(*) FROM scans WHERE status='pending') AS pending,
               (SELECT count(*) FROM scans WHERE status='ocr') AS ocr_pages,
               (SELECT count(*) FROM vectors) AS vectors
    """).fetchone()
    return dict(row)
