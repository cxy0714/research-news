"""Local causal inference question answering, grounded only in cached PDFs."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CACHE = ROOT / ".cache" / "causal-rag"
DATABASE = CACHE / "library.sqlite3"


def prepare_runtime():
    # Anaconda on Windows can ship a VC++ runtime older than ONNX Runtime needs.
    # Load the system copy first, without changing the system or other jobs.
    if os.name == "nt":
        import ctypes

        for name in ("msvcp140.dll", "msvcp140_1.dll"):
            path = Path(os.environ["SystemRoot"]) / "System32" / name
            if path.is_file():
                ctypes.WinDLL(str(path))
