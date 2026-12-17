"""Command line entry point.

All arguments except `serve` and `--version` are forwarded to the upstream
`rapidocr` CLI unchanged.
"""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from typing import List, Optional

from rapidocr_cli import __version__

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 9003


def version_text() -> str:
    return f"rapidocr {__version__}"


def _parse_serve_args(arg_list: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog=f"{_prog()} serve",
        description="Start the RapidOCR HTTP server in the foreground.",
    )
    parser.add_argument("--host", default=DEFAULT_HOST, help="Listen address")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Listen port")
    parser.add_argument(
        "--open",
        action="store_true",
        default=False,
        help="Open the web UI in the default browser after startup",
    )
    return parser.parse_args(arg_list)


def _prog() -> str:
    return "rapidocr"


def _browser_url(host: str, port: int) -> str:
    browser_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    if ":" in browser_host:
        browser_host = f"[{browser_host}]"
    return f"http://{browser_host}:{port}/"


def serve(arg_list: List[str]) -> None:
    args = _parse_serve_args(arg_list)

    if args.open:
        threading.Timer(1.0, webbrowser.open, args=(_browser_url(args.host, args.port),)).start()

    import uvicorn

    from rapidocr_cli.server import app

    uvicorn.run(app, host=args.host, port=args.port)


def main(arg_list: Optional[List[str]] = None) -> None:
    if getattr(sys, "frozen", False):
        from multiprocessing import freeze_support

        freeze_support()

    argv = list(sys.argv[1:] if arg_list is None else arg_list)

    if argv[:1] in (["--version"], ["-V"]):
        print(version_text())
        return

    if argv[:1] == ["serve"]:
        serve(argv[1:])
        return

    from rapidocr.main import main as upstream_main

    upstream_main(argv)
