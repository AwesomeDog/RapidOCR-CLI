# RapidOCR CLI — standalone OCR command line tool and HTTP server (no Python required)

Download one archive, run OCR in the terminal or start a local OCR API, with no Python installation and no PaddleOCR or PaddlePaddle setup. RapidOCR CLI packages the lightweight [RapidOCR](https://github.com/RapidAI/RapidOCR) engine, its ONNX OCR models, a FastAPI HTTP server and a browser UI into a single self-contained directory for Linux, macOS and Windows.

RapidOCR runs PaddleOCR-derived OCR models converted to ONNX and executes them with ONNX Runtime, so CPU-only machines get accurate Chinese and English text recognition out of the box.

## Why RapidOCR CLI

- **Zero-install OCR**: one archive, one executable named `rapidocr`. No system Python, no virtualenv, no `pip install`.
- **Offline OCR**: the default detection, classification and recognition ONNX models are bundled in the archive and work without network access.
- **Two ways to use it**: OCR image files from the command line, or run `rapidocr serve` for a JSON OCR API with an interactive web page and Swagger docs.
- **Cross-platform**: builds for Linux x86_64, Linux arm64, macOS arm64, Windows x86_64 and Windows arm64.
- **PaddleOCR model compatible**: PaddleOCR-trained or fine-tuned models can be deployed through RapidOCR after conversion to ONNX.

## Download and install

Pick the archive for your platform from the releases page:

| Platform | Architecture | Archive / folder | Executable |
|---|---|---|---|
| Linux | x86_64 | `rapidocr-linux-x86_64.tar.gz` | `rapidocr` |
| Linux | arm64 | `rapidocr-linux-arm64.tar.gz` | `rapidocr` |
| macOS | arm64 (Apple Silicon) | `rapidocr-macos-arm64.tar.gz` | `rapidocr` |
| Windows | x86_64 | `rapidocr-windows-x86_64.zip` | `rapidocr.exe` |
| Windows | arm64 | `rapidocr-windows-arm64.zip` | `rapidocr.exe` |

Extract the archive. The folder is named `rapidocr-<os>-<arch>/` and contains:

```text
rapidocr-<os>-<arch>/
  rapidocr(.exe)
  _internal/
    rapidocr/
      config.yaml
      models/*.onnx
    rapidocr_cli/web/index.html
```

The executable name never includes the platform, so scripts and package managers can always call `rapidocr`.

```bash
# Linux / macOS
tar -xzf rapidocr-<os>-<arch>.tar.gz
cd rapidocr-<os>-<arch>
./rapidocr --version
```

```powershell
# Windows PowerShell
Expand-Archive rapidocr-windows-x86_64.zip
cd rapidocr-windows-x86_64
.\rapidocr.exe --version
```

## OCR an image from the command line

```bash
./rapidocr -img path/to/image.png
./rapidocr -img invoice.jpg --text_score 0.6
./rapidocr -img scan.png --lang_type en
./rapidocr -img photo.png -vis --vis_save_dir ./out
```

`rapidocr` uses the upstream RapidOCR CLI argument names, so existing RapidOCR documentation and command lines apply. Other commands:

```bash
./rapidocr --help
./rapidocr --list-langs
./rapidocr config              # write ./default_rapidocr.yaml
./rapidocr download_models
./rapidocr check
```

On Windows, replace `./rapidocr` with `.\rapidocr.exe`.

## OCR over HTTP with `rapidocr serve`

Start the local HTTP server in the foreground:

```bash
./rapidocr serve --host 127.0.0.1 --port 9003 --open
```

| Option | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Listen address; use `0.0.0.0` for LAN or container access |
| `--port` | `9003` | Listen port |
| `--open` | off | Open the web UI in the default browser |

| Method | Path | Description |
|---|---|---|
| GET | `/` | Bundled web UI: drag, drop, paste or pick an image |
| GET | `/health` | Health check, returns `{"status": "ok"}` |
| GET | `/docs` | Interactive Swagger API documentation |
| POST | `/api/ocr` | Run OCR on a JSON request containing a base64 image |

Call the OCR API with curl:

```bash
curl -X POST http://127.0.0.1:9003/api/ocr \
  -H "Content-Type: application/json" \
  -d "{\"image\": \"$(base64 < image.png | tr -d '\\n')\"}"
```

```json
{
  "results": [{"box": [[17.0, 38.0], [95.0, 37.0], [95.0, 55.0], [17.0, 56.0]], "txt": "RapidOCR 2026", "score": 0.96}],
  "elapse": 0.24
}
```

Request fields: `image` (required, base64 string or data URL) plus the optional engine parameters `use_det`, `use_cls`, `use_rec`, `return_word_box`, `return_single_char_box`, `text_score`, `box_thresh`, `unclip_ratio`. Unknown fields are rejected with HTTP 400.

The response contains `results` (upstream `RapidOCROutput.to_json()`: box coordinates, recognized text and confidence score per line), `elapse` (seconds) and, when `return_word_box` is enabled, `word_results`.

Run it in the background on a server:

```bash
nohup ./rapidocr serve --host 0.0.0.0 --port 9003 > rapidocr.log 2>&1 &
```

## Models and offline use

The default ONNX OCR models ship inside the archive under `_internal/rapidocr/models/`. They are exactly the defaults from the bundled RapidOCR release, so OCR works offline immediately after extracting.

Models for other languages, OCR versions or model sizes are downloaded on demand by the upstream engine into `RAPIDOCR_MODEL_DIR`, or into the package model directory when the variable is not set:

```bash
export RAPIDOCR_MODEL_DIR=/opt/rapidocr/models
./rapidocr download_models
./rapidocr serve
```

## CLI and server version

```bash
./rapidocr --version
# rapidocr 3.10.1
```

The CLI version equals the bundled RapidOCR (upstream) version. A packaging-only fix on the same upstream release is published as `rapidocr 3.10.1+cli.1` (tag `v3.10.1-cli.1`). See [docs/MAINTAINING.md](docs/MAINTAINING.md).

## Build from source

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python scripts/build_cli.py
uv run python scripts/smoke_test.py dist/rapidocr-<os>-<arch>/rapidocr
```

Release archives are built with PyInstaller and carry GitHub build provenance attestations; verify a download with `gh attestation verify <archive> --repo <owner>/RapidOCR-CLI`.

## License

Apache-2.0. RapidOCR and its models are distributed by the RapidOCR project under their own licenses.
