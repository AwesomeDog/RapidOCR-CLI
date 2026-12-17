# RapidOCR CLI — standalone OCR command line tool and HTTP server

[![Release](https://img.shields.io/github/v/release/AwesomeDog/RapidOCR-CLI?style=flat-square&logo=github&logoColor=white)](https://github.com/AwesomeDog/RapidOCR-CLI/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/AwesomeDog/RapidOCR-CLI/total?style=flat-square&logo=github&logoColor=white)](https://github.com/AwesomeDog/RapidOCR-CLI/releases)
[![License](https://img.shields.io/github/license/AwesomeDog/RapidOCR-CLI?style=flat-square)](LICENSE)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)](https://github.com/AwesomeDog/RapidOCR-CLI/actions)
[![Homebrew](https://img.shields.io/badge/homebrew-rapidocr-orange?style=flat-square&logo=homebrew)](https://github.com/AwesomeDog/homebrew-tap)
[![winget](https://img.shields.io/badge/winget-rapidocr-0078D4?style=flat-square&logo=windows11)](#install)
[![macOS, Linux, Windows](https://img.shields.io/badge/-macOS%20%7C%20Linux%20%7C%20Windows-blue?style=flat-square)](#install)
[![Attested](https://img.shields.io/badge/attested-GitHub%20Attestations-2088FF?style=flat-square&logo=github&logoColor=white)](#build-from-source)

Download one archive, run OCR in the terminal or start a local OCR API, with no Python installation and no PaddleOCR or PaddlePaddle setup. RapidOCR CLI packages the lightweight [RapidOCR](https://github.com/RapidAI/RapidOCR) engine, its ONNX OCR models, a FastAPI HTTP server and a browser UI into a single self-contained directory for Linux, macOS and Windows.

RapidOCR runs PaddleOCR-derived OCR models converted to ONNX and executes them with ONNX Runtime, so CPU-only machines get accurate Chinese and English text recognition out of the box.

## Why RapidOCR CLI

- **Zero-install OCR**: one archive, one executable named `rapidocr`. No system Python, no virtualenv, no `pip install`.
- **Offline OCR**: the default detection, classification and recognition ONNX models are bundled in the archive and work without network access.
- **Two ways to use it**: OCR image files from the command line, or run `rapidocr serve` for a JSON OCR API with an interactive web page and Swagger docs.
- **Cross-platform**: builds for Linux x86_64, Linux arm64, macOS arm64, Windows x86_64 and Windows arm64.
- **PaddleOCR model compatible**: PaddleOCR-trained or fine-tuned models can be deployed through RapidOCR after conversion to ONNX.

## Install

### macOS (Apple Silicon)

```bash
brew install AwesomeDog/tap/rapidocr
```

### Windows

```powershell
winget install --id AwesomeDog.rapidocr -e
```

### Linux

```bash
curl -fLO https://github.com/AwesomeDog/RapidOCR-CLI/releases/latest/download/rapidocr-linux-x86_64.tar.gz
tar -xzf rapidocr-linux-x86_64.tar.gz
cd rapidocr-linux-x86_64
chmod +x rapidocr
```

Use `rapidocr-linux-arm64.tar.gz` on arm64. Release archives drop the executable bit, so `chmod +x` is needed once after extracting; Homebrew and winget handle it for you.

`rapidocr` is ready right after installing: try `rapidocr -img photo.png` or `rapidocr serve`. On Windows, open a new terminal first so the command is on PATH. On Linux, add the extracted folder to your PATH to use the commands below. All release archives are on the [releases page](https://github.com/AwesomeDog/RapidOCR-CLI/releases).

## OCR an image from the command line

```bash
rapidocr -img path/to/image.png
rapidocr -img invoice.jpg --text_score 0.6
rapidocr -img scan.png --lang_type en
rapidocr -img photo.png -vis --vis_save_dir ./out
```

`rapidocr` uses the upstream RapidOCR CLI argument names, so existing RapidOCR documentation and command lines apply. Other commands:

```bash
rapidocr --help
rapidocr --list-langs
rapidocr config              # write ./default_rapidocr.yaml
rapidocr download_models
rapidocr check
```

## OCR over HTTP with `rapidocr serve`

Start the local HTTP server in the foreground:

```bash
rapidocr serve --host 127.0.0.1 --port 9003 --open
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
nohup rapidocr serve --host 0.0.0.0 --port 9003 > rapidocr.log 2>&1 &
```

## Models and offline use

The default ONNX OCR models ship inside the archive under `_internal/rapidocr/models/`. They are exactly the defaults from the bundled RapidOCR release, so OCR works offline immediately after extracting.

Models for other languages, OCR versions or model sizes are downloaded on demand by the upstream engine into `RAPIDOCR_MODEL_DIR`, or into the package model directory when the variable is not set:

```bash
export RAPIDOCR_MODEL_DIR=/opt/rapidocr/models
rapidocr download_models
rapidocr serve
```

## Build from source

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python scripts/build_cli.py
uv run python scripts/smoke_test.py dist/rapidocr-<os>-<arch>/rapidocr
```

Release archives are built with PyInstaller and carry GitHub build provenance attestations; verify a download with `gh attestation verify <archive> --repo AwesomeDog/RapidOCR-CLI`.

## License

Apache-2.0. RapidOCR and its models are distributed by the RapidOCR project under their own licenses.
