"""Page-level CPU OCR for sparse or damaged PDF text layers."""
from __future__ import annotations

from contextlib import closing
from functools import lru_cache

from . import DATABASE, DATA, prepare_runtime
from .index import add_page, clean, connect, stats


@lru_cache(maxsize=1)
def engine():
    prepare_runtime()
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1, use_cls=False,
                    det_limit_type="max", det_limit_side_len=960)


def recognize(path, page):
    import pypdfium2 as pdf

    with pdf.PdfDocument(path) as doc:
        sheet = doc[page - 1]
        width, height = sheet.get_size()
        pixels = 1280 if width > height else 1800
        img = sheet.render(scale=pixels / max(width, height)).to_numpy().copy()
    if (img < 210).mean() < 0.0006:
        return ""
    lines, _ = engine()(img)
    return clean(" ".join(text for _, text, score in (lines or []) if score >= 0.72))


def run_ocr(data=DATA, db=DATABASE):
    prepare_runtime()
    failed = 0
    with closing(connect(db)) as con:
        jobs = con.execute("""
            SELECT sha, page, path FROM scans JOIN docs USING(sha)
            WHERE status='pending' ORDER BY path,page
        """).fetchall()
        for n, (sha, page, path) in enumerate(jobs, 1):
            if n == 1 or n % 25 == 0:
                print(f"OCR {n}/{len(jobs)}", flush=True)
            try:
                text = recognize(data / path, page)
            except Exception as exc:
                print(f"OCR failed: {path} p.{page} ({exc})", flush=True)
                failed += 1
                if isinstance(exc, (ImportError, OSError)):
                    raise
                continue
            with con:
                original = " ".join(r[0] for r in con.execute(
                    "SELECT body FROM chunks WHERE sha=? AND page=?", (sha, page)))
                # Avoid replacing a clean short heading, or claiming a page of
                # isolated numbers is a reliable transcription of a table.
                use = sum(c.isalpha() for c in text) >= 24 and (
                    len(text) > len(original) or "\ufffd" in original or "(cid:" in original
                )
                if use:
                    con.execute("DELETE FROM chunks WHERE sha=? AND page=?", (sha, page))
                    add_page(con, sha, page, text, "ocr")
                    if page <= 2:
                        con.execute("DELETE FROM vectors WHERE sha=?", (sha,))
                con.execute("UPDATE scans SET status=? WHERE sha=? AND page=?",
                            ("ocr" if use else "kept", sha, page))
        print(stats(con), flush=True)
    return failed
