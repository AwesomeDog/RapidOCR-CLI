"""Smoke test an extracted artifact or a source checkout.

Usage: python scripts/smoke_test.py [path/to/rapidocr(.exe)]

Without an argument the module is started with the current interpreter
(`python -m rapidocr_cli`), which is how CI tests a pull request.
"""

from __future__ import annotations

import base64
import io
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw


def make_image() -> bytes:
    image = Image.new("RGB", (480, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.text((20, 40), "RapidOCR 2026", fill="black")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run(command, **kwargs):
    print("$", " ".join(map(str, command)), flush=True)
    return subprocess.run(command, text=True, check=True, **kwargs)


def main() -> None:
    if len(sys.argv) > 1:
        command = [str(Path(sys.argv[1]).resolve())]
    else:
        command = [sys.executable, "-m", "rapidocr_cli"]

    version_output = run([*command, "--version"], capture_output=True).stdout.strip()
    print(version_output)
    if not version_output.startswith("rapidocr "):
        raise SystemExit("--version output must look like 'rapidocr <version>'")

    port = free_port()
    server = subprocess.Popen([*command, "serve", "--host", "127.0.0.1", "--port", str(port)])
    try:
        base = f"http://127.0.0.1:{port}"
        for _ in range(120):
            if server.poll() is not None:
                raise SystemExit(f"server exited early with code {server.returncode}")
            try:
                with urllib.request.urlopen(base + "/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            raise SystemExit("server did not become healthy")

        with urllib.request.urlopen(base + "/", timeout=5) as response:
            if "RapidOCR" not in response.read().decode("utf-8"):
                raise SystemExit("web UI did not load")

        payload = json.dumps({"image": base64.b64encode(make_image()).decode("ascii")}).encode("utf-8")
        request = urllib.request.Request(base + "/api/ocr", data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=300) as response:
            body = json.loads(response.read().decode("utf-8"))
        print(json.dumps(body, ensure_ascii=False))
        if not isinstance(body.get("results"), list):
            raise SystemExit("unexpected /api/ocr response")
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    main()
