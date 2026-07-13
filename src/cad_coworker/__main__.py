"""Entry point for `cad-coworker` console script and `python -m cad_coworker`."""

from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

log = logging.getLogger(__name__)


def _browser_url(host: str, port: int) -> str:
    """Return a locally reachable URL for the configured bind address."""
    if host == "0.0.0.0":
        browser_host = "127.0.0.1"
    elif host in {"::", "[::]"}:
        browser_host = "::1"
    else:
        browser_host = host
    if ":" in browser_host and not browser_host.startswith("["):
        browser_host = f"[{browser_host}]"
    return f"http://{browser_host}:{port}"


def _wait_and_open_browser(base_url: str, timeout: float = 30.0) -> None:
    """Open the browser after the cad-coworker health endpoint responds."""
    health_url = f"{base_url}/api/health"
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=1.0) as response:
                payload = json.load(response)
            if response.status == 200 and payload == {"status": "ok"}:
                webbrowser.open(f"{base_url}/")
                return
        except (OSError, ValueError, urllib.error.URLError):
            pass
        time.sleep(0.5)

    log.error("server did not become ready within %.0fs: %s", timeout, health_url)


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
        "--open-browser",
        action="store_true",
        help="サーバー起動後にブラウザを開く",
    )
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

    if args.open_browser:
        browser_url = _browser_url(args.host, args.port)
        threading.Thread(
            target=_wait_and_open_browser,
            args=(browser_url,),
            name="cad-coworker-browser",
            daemon=True,
        ).start()

    uvicorn.run(
        "cad_coworker.server:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="debug" if args.dev else "info",
    )


if __name__ == "__main__":
    main()
