"""Build or serve the local research assistant from the repository root."""
import argparse
import json
import os
from contextlib import closing

from . import DATABASE, prepare_runtime
from .index import build, connect, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    index = sub.add_parser("index")
    index.add_argument("--refresh", action="store_true", help="Re-extract unchanged PDFs too")
    index.add_argument("--skip-ocr", action="store_true", help="Leave sparse pages queued")
    sub.add_parser("status")
    sub.add_parser("serve")
    sub.add_parser("serve-public", help="Only the limited Q&A API, for the public tunnel")
    sub.add_parser("ask").add_argument("question")
    args = parser.parse_args()
    prepare_runtime()
    if args.command == "index":
        from .ocr import run_ocr
        from .vectors import embed

        skipped = build(refresh=args.refresh)
        embed()
        if not args.skip_ocr:
            skipped += run_ocr()
            embed()
        print(f"Skipped {skipped} file(s)/page(s).")
        return
    if not DATABASE.exists():
        parser.error("Run python -m research_news.causal_rag index first")
    if args.command == "status":
        with closing(connect()) as con:
            print(json.dumps(stats(con)))
        return

    # Interactive calls should fail promptly rather than doing long batch retries.
    if args.command == "serve-public":
        os.environ["SJTU_TIMEOUT"] = "45"
        os.environ["SJTU_MAX_ATTEMPTS"] = "1"
    else:
        os.environ.setdefault("SJTU_TIMEOUT", "90")
        os.environ.setdefault("SJTU_MAX_ATTEMPTS", "1")
    from research_news.llm.sjtu_client import SJTUClient
    from .agent import Agent
    from .vectors import Encoder

    agent = Agent(SJTUClient(), Encoder())
    if args.command == "ask":
        print(json.dumps(agent.ask(args.question), ensure_ascii=False, indent=2))
    elif args.command == "serve-public":
        from .public import serve_public

        serve_public(agent)
    else:
        import uvicorn
        from .server import PORT, create_app

        uvicorn.run(create_app(agent), host="127.0.0.1", port=PORT,
                    access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
