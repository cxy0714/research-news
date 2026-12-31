"""Quantized multilingual MiniLM. Only the model files are downloaded."""
from __future__ import annotations

import os
import re
from contextlib import closing

from . import CACHE, DATABASE, prepare_runtime
from .index import connect, digest

MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
FILES = {
    "tokenizer.json": "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    "onnx/model_quint8_avx2.onnx": "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
}
FOLDER = CACHE / "minilm"


def weights(download=False):
    import httpx

    base = os.getenv("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        dest = FOLDER / name.split("/")[-1]
        if dest.is_file() and digest(dest) == sha:
            continue
        if not download:
            raise FileNotFoundError("Run python -m research_news.causal_rag index first")
        url = f"{base}/{MODEL}/resolve/{REVISION}/{name}"
        temp = dest.with_suffix(".download")
        with httpx.stream("GET", url, timeout=90, follow_redirects=True) as response:
            response.raise_for_status()
            with temp.open("wb") as f:
                for block in response.iter_bytes():
                    f.write(block)
        if digest(temp) != sha:
            raise ValueError(f"Unexpected checksum for {name}")
        temp.replace(dest)


class Encoder:
    def __init__(self, *, download=False):
        prepare_runtime()
        import onnxruntime as ort
        from tokenizers import Tokenizer

        weights(download)
        self.tokenizer = Tokenizer.from_file(str(FOLDER / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=128)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"))
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 3
        self.model = ort.InferenceSession(str(FOLDER / "model_quint8_avx2.onnx"), opts,
                                          providers=["CPUExecutionProvider"])

    def encode(self, texts):
        import numpy as np

        tokens = self.tokenizer.encode_batch(texts)
        ids = np.array([t.ids for t in tokens], dtype=np.int64)
        mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
        hidden, = self.model.run(None, {"input_ids": ids, "attention_mask": mask,
                                        "token_type_ids": np.zeros_like(ids)})
        # Mean pooling over the unpadded tokens, followed by cosine normalization.
        pooled = (hidden * mask[:, :, None].astype("f")).sum(axis=1)
        return pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)


def introduction(con, sha, title):
    rows = con.execute("SELECT body FROM chunks WHERE sha=? AND page<=2 ORDER BY page,id", (sha,))
    text = " ".join(r[0] for r in rows)
    return title + " " + re.split(r"\babstract\b|摘要", text, 1, flags=re.I)[-1][:1100]


def embed(db=DATABASE):
    encoder = Encoder(download=True)
    with closing(connect(db)) as con:
        missing = con.execute("""
            SELECT sha,title FROM docs LEFT JOIN vectors USING(sha)
            WHERE pages>0 AND embedding IS NULL
        """).fetchall()
        for start in range(0, len(missing), 16):
            batch = missing[start:start + 16]
            encoded = encoder.encode([introduction(con, *row) for row in batch])
            with con:
                con.executemany("INSERT OR REPLACE INTO vectors VALUES (?,?)",
                                ((row["sha"], vec.tobytes()) for row, vec in zip(batch, encoded)))
        print(f"Embedded {len(missing)} new PDFs.", flush=True)
