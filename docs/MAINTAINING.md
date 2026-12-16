# Maintaining RapidOCR CLI

This repository only contains packaging code. The OCR engine, CLI flags, default models, and model download logic all come from the pinned `rapidocr` release on PyPI.

## Layout

| Path | Role |
|---|---|
| `pyproject.toml` | Pins `rapidocr==<version>` and carries the same value in `[project].version`. Single source of truth for the upstream version. |
| `uv.lock` | Full lockfile; CI and builds use `uv sync --frozen`. |
| `rapidocr_cli/entry.py` | Executable entry point. Handles `--version` and `serve`, forwards everything else to `rapidocr.main.main`. |
| `rapidocr_cli/server.py` | FastAPI app: `/api/ocr`, `/health`, `/`, `/docs`. |
| `rapidocr_cli/web/index.html` | Bundled web UI, served at `/`. Plain HTML/CSS/JS, no build step. |
| `rapidocr_cli/__init__.py` | `__version__`, must equal `[project].version`. |
| `scripts/build_cli.py` | Builds the PyInstaller bundle for the current platform, validates the result, and checks that a CI tag matches the version. |
| `scripts/smoke_test.py` | Tests a source checkout or a built artifact end to end offline. |
| `scripts/update_upstream.py` | Bumps the pin and both version fields to the latest PyPI release and refreshes `uv.lock`. |
| `.github/workflows/build-cli.yml` | Tag push (or manual dispatch): builds all five platforms, smoke tests each artifact, and on tags attests and publishes the GitHub Release. |
| `.github/workflows/update-upstream.yml` | Daily: bumps to a new upstream release, commits to `prod`, tags `v<version>`, pushes, and starts `build-cli.yml`. |

There is no separate CI workflow. The smoke test that runs on every built artifact in `build-cli.yml` is the gate: an artifact is published only when its own build, smoke test and upload succeeded.

## Branch

`prod` is the only branch. Release tags are cut from it. The update workflow commits directly to `prod`.

## Versioning

The CLI version always equals the upstream `rapidocr` version. A packaging-only fix on the same upstream release adds a PEP 440 local version segment, `+cli.<n>`:

| Situation | Version shown by `rapidocr --version` | Tag |
|---|---|---|
| New upstream release | `rapidocr 3.10.1` | `v3.10.1` |
| First packaging fix on it | `rapidocr 3.10.1+cli.1` | `v3.10.1-cli.1` |
| Second packaging fix | `rapidocr 3.10.1+cli.2` | `v3.10.1-cli.2` |

Tags use `-` instead of `+` because `+` is not valid in a Docker-style tag reference in some tools; the build script maps `+` to `-` when it checks the tag. Both `[project].version` in `pyproject.toml` and `__version__` in `rapidocr_cli/__init__.py` must hold the same string; `build_cli.py` fails otherwise. There is no separate CLI version number.

Never reuse a tag; publish the next `+cli.<n>`.

## Releasing

1. Make the change on `prod`. If `pyproject.toml` changed, run `uv lock`.
2. If this is a packaging fix, set `[project].version` and `__version__` to `<upstream>+cli.<n>` and commit.
3. Tag the commit and push the tag:

   ```bash
   git tag v3.10.1
   git push origin v3.10.1
   ```

4. `build-cli.yml` builds Linux x86_64, Linux arm64, macOS arm64, Windows x86_64 and Windows arm64 in parallel and smoke tests each artifact. If every build and smoke test passes, the release job archives the artifacts, creates build provenance attestations for them, and publishes a GitHub Release with generated notes. One failed platform blocks the whole release.
5. `workflow_dispatch` on `build-cli.yml` runs build and smoke test on all platforms without publishing.

Users verify a downloaded archive with:

```bash
gh attestation verify rapidocr-macos-arm64.tar.gz --repo <owner>/RapidOCR-CLI
```

Publishing needs `id-token: write` and `attestations: write` on the release job; both are set in the workflow.

### Windows arm64

`rapidocr-windows-arm64` is built on the `windows-11-arm` runner. If GitHub retires that label or Python 3.12 is unavailable on it, the Windows arm64 matrix entry fails while the other platforms still build; update the runner label or drop that one entry.

## Following upstream

`update-upstream.yml` runs daily and can be triggered by hand. It asks PyPI for the latest `rapidocr` release; when it differs from the pin it:

1. Rewrites `rapidocr==<version>`, `[project].version` and `__version__` to the new version (dropping any `+cli.<n>` suffix), then runs `uv lock`.
2. Commits `deps: bump rapidocr to <version>` to `prod`, creates tag `v<version>`, and pushes both.
3. Starts `build-cli.yml` for that tag with `gh workflow run`. Pushing with `GITHUB_TOKEN` does not trigger other workflows by itself, so this explicit dispatch is what starts the build.

The build then runs the same smoke test as a manual release and publishes. If the upstream bump breaks the build, the tag exists but no release is published; fix the code on `prod`, bump to `<version>+cli.1`, and tag `v<version>-cli.1`.

No PRs are opened. Failures appear as red runs of `Update upstream rapidocr` or `Build RapidOCR CLI`.

`uv run --no-project python scripts/update_upstream.py` runs the same bump locally and prints the new version when it changed. On macOS, Python's default certificates can reject pypi.org with `CERTIFICATE_VERIFY_FAILED`; prefix with `SSL_CERT_FILE=/etc/ssl/cert.pem`.

## Upstream assumptions to check when a bump fails

These are the only places this repo depends on upstream internals. Each one fails the build with an explicit message instead of producing a broken artifact.

| Assumption | Where enforced | Symptom when upstream changes |
|---|---|---|
| `config.yaml` has `Global.use_det/use_cls/use_rec` and `Det/Cls/Rec` sections with `engine_type`, `ocr_version`, `task_type`, `lang_type`, `model_type` | `resolve_default_models` | `KeyError` or `AttributeError` during model resolution |
| Default models are ONNX Runtime and ship inside the wheel under `rapidocr/models/` | `resolve_default_models` | `... is not shipped in the installed rapidocr package` |
| The ONNX Runtime backend is selected by the `onnxruntime` dependency declared in this repo; upstream does not pull it in | `pyproject.toml` | smoke test fails with `onnxruntime is not installed` |
| `rapidocr.main.main(argv)` accepts the CLI argument list and `rapidocr.RapidOCR` is importable from the package root | `entry.py` | the CLI exits with `ImportError` or the smoke test fails |
| `RapidOCR()(image_bytes, **options)` accepts the eight optional parameters listed in the README and returns an object with `to_json()`, `elapse`, `word_results` | `server.py` | `/api/ocr` returns 500 or the smoke test fails |
| `RapidOCR()` with no `params` reads and writes the package's own `models/` directory | upstream, unchanged | smoke test on the artifact fails offline |

The fix for any of these goes into `scripts/build_cli.py`, `rapidocr_cli/entry.py` or `rapidocr_cli/server.py`. There is no upstream source in this repo to patch.

## Local verification

```bash
uv sync
uv run python scripts/smoke_test.py
uv run python scripts/build_cli.py
uv run python scripts/smoke_test.py dist/rapidocr-macos-arm64/rapidocr
```

Build outputs go to `build/` and `dist/`, both git-ignored. The build removes and recreates them each run.
