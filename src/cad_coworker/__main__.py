"""Entry point for `cad-coworker` console script and `python -m cad_coworker`."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(prog="cad-coworker")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--scripts",
        type=Path,
        default=None,
        help="CadQuery スクリプトのディレクトリ（デフォルト: examples/）",
    )
    parser.add_argument("--reload", action="store_true")
    parser.add_argument(
        "--dev", action="store_true",
        help="DEBUG ログを有効化し、ビルドエラーに traceback を含める",
    )
    args = parser.parse_args()

    if args.scripts is not None:
        os.environ["CAD_COWORKER_SCRIPTS_DIR"] = str(args.scripts.resolve())
    if args.dev:
        os.environ["CAD_COWORKER_DEV"] = "1"

    level = logging.DEBUG if args.dev else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    import uvicorn

    uvicorn.run(
        "cad_coworker.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="debug" if args.dev else "info",
    )


if __name__ == "__main__":
    main()
