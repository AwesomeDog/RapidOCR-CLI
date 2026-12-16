"""Build the standalone RapidOCR CLI for the current OS and architecture.

Run from the repository root with `uv run python scripts/build_cli.py`.
The upstream `rapidocr` wheel ships its default ONNX models, so nothing is
downloaded here: the script checks that every model the upstream default
config resolves to is present in the installed package and in the final
artifact.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import sys
import tomllib
from pathlib import Path
from typing import Dict, List, Optional, Sequence

EXECUTABLE_NAME = "rapidocr"
CONTENTS_DIR_NAME = "_internal"
PACKAGE_NAME = "rapidocr"
ARTIFACT_PREFIX = "rapidocr"

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
DIST_DIR = REPO_ROOT / "dist"
BUILD_DIR = REPO_ROOT / "build"
PYINSTALLER_WORK_DIR = BUILD_DIR / "pyinstaller"
MODEL_SECTIONS = (("Det", "use_det"), ("Cls", "use_cls"), ("Rec", "use_rec"))
SUPPORTED_ENGINE = "onnxruntime"

# Upstream resolves its optional backends with importlib.import_module(), which
# PyInstaller cannot see. Excluding them keeps the bundle on ONNX Runtime.
EXCLUDED_MODULES = [
    "MNN",
    "openvino",
    "paddle",
    "torch",
    "torchvision",
    "tensorrt",
    "rapidocr.inference_engine.mnn",
    "rapidocr.inference_engine.openvino",
    "rapidocr.inference_engine.paddle",
    "rapidocr.inference_engine.pytorch",
    "rapidocr.inference_engine.tensorrt",
]

# uvicorn picks its loop, HTTP protocol and lifespan implementation at runtime.
UVICORN_MODULES = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
]


def read_project_table() -> Dict:
    with PYPROJECT.open("rb") as file:
        return tomllib.load(file)["project"]


def upstream_pin() -> str:
    for requirement in read_project_table()["dependencies"]:
        match = re.match(r"^rapidocr==([^\s;]+)$", requirement)
        if match:
            return match.group(1)
    raise RuntimeError("pyproject.toml must pin rapidocr with 'rapidocr==<version>'.")


def cli_version() -> str:
    return read_project_table()["version"]


def detect_os() -> str:
    system_name = platform.system().lower()
    if system_name == "linux":
        return "linux"
    if system_name == "darwin":
        return "macos"
    if system_name == "windows":
        return "windows"
    raise RuntimeError(f"Unsupported OS: {platform.system()}")


def detect_architecture() -> str:
    machine = platform.machine().lower()
    if machine in {"amd64", "x86_64"}:
        return "x86_64"
    if machine in {"aarch64", "arm64"}:
        return "arm64"
    raise RuntimeError(f"Unsupported architecture: {platform.machine()}")


def artifact_name() -> str:
    return f"{ARTIFACT_PREFIX}-{detect_os()}-{detect_architecture()}"


def executable_filename() -> str:
    return f"{EXECUTABLE_NAME}.exe" if detect_os() == "windows" else EXECUTABLE_NAME


def resolve_default_models(rapidocr_dir: Path) -> List[Path]:
    """Return the model files the upstream default config points at.

    The wheel ships these under `rapidocr/models/`; a missing file means the
    upstream package layout changed and the build should stop here.
    """
    from rapidocr.inference_engine.base import FileInfo, InferSession
    from rapidocr.utils.parse_parameters import ParseParams

    cfg = ParseParams.load(rapidocr_dir / "config.yaml")
    models_dir = rapidocr_dir / "models"
    files: Dict[Path, None] = {}

    for section_name, use_key in MODEL_SECTIONS:
        if not cfg.Global.get(use_key, True):
            continue
        section = getattr(cfg, section_name)
        if section.get("model_path"):
            raise RuntimeError(f"{section_name}.model_path is set; bundled defaults are expected.")
        if section.engine_type.value != SUPPORTED_ENGINE:
            raise RuntimeError(f"{section_name} uses engine {section.engine_type.value}; only {SUPPORTED_ENGINE} is bundled.")

        model_info = InferSession.get_model_url(
            FileInfo(section.engine_type, section.ocr_version, section.task_type, section.lang_type, section.model_type)
        )
        paths = [models_dir / Path(model_info["model_dir"]).name]
        if section_name == "Rec" and model_info.get("dict_url"):
            paths.append(models_dir / Path(model_info["dict_url"]).name)
        for path in paths:
            if not path.is_file():
                raise FileNotFoundError(
                    f"Default model {path.name} is not shipped in the installed rapidocr package ({models_dir})."
                )
            files[path] = None

    if not files:
        raise RuntimeError("No default OCR models were resolved for bundling.")
    return sorted(files)


def pyinstaller_args(rapidocr_dir: Path) -> List[str]:
    args = [
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        EXECUTABLE_NAME,
        "--contents-directory",
        CONTENTS_DIR_NAME,
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(PYINSTALLER_WORK_DIR),
        "--specpath",
        str(PYINSTALLER_WORK_DIR),
        "--paths",
        str(REPO_ROOT),
        # Collects config.yaml, default_models.yaml and the shipped ONNX models.
        "--collect-data",
        PACKAGE_NAME,
        "--copy-metadata",
        PACKAGE_NAME,
        "--collect-binaries",
        "onnxruntime",
        "--hidden-import",
        "rapidocr_cli.server",
        "--add-data",
        f"{REPO_ROOT / 'rapidocr_cli' / 'web' / 'index.html'}{os.pathsep}rapidocr_cli/web",
    ]
    for module in UVICORN_MODULES:
        args += ["--hidden-import", module]
    for module in EXCLUDED_MODULES:
        args += ["--exclude-module", module]
    args.append(str(Path(__file__).resolve()))
    return args


def build() -> Path:
    import rapidocr

    rapidocr_dir = Path(rapidocr.__file__).resolve().parent
    init_text = (REPO_ROOT / "rapidocr_cli" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__ = "([^"]+)"', init_text, re.MULTILINE)
    project_version = read_project_table()["version"]
    if match is None or match.group(1) != project_version:
        raise RuntimeError("rapidocr_cli.__version__ does not match pyproject.toml [project].version.")
    check_tag(project_version)

    pinned = upstream_pin()
    installed = version_of(PACKAGE_NAME)
    if installed != pinned:
        raise RuntimeError(f"Installed rapidocr {installed} does not match the pin {pinned}. Run `uv sync` first.")

    models = resolve_default_models(rapidocr_dir)
    print(f"rapidocr {installed}, bundling {len(models)} default model files: {', '.join(p.name for p in models)}")

    for path in (DIST_DIR, PYINSTALLER_WORK_DIR):
        if path.exists():
            shutil.rmtree(path)

    import PyInstaller.__main__

    PyInstaller.__main__.run(pyinstaller_args(rapidocr_dir))

    output_dir = DIST_DIR / EXECUTABLE_NAME
    artifact_dir = DIST_DIR / artifact_name()
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    output_dir.rename(artifact_dir)

    validate_artifact(artifact_dir, models)
    print(f"Created {artifact_dir}")
    return artifact_dir


def check_tag(project_version: str) -> None:
    """On a tagged CI run, require tag v<version> (PEP 440 '+' is written as '-')."""
    tag = os.environ.get("GITHUB_REF_NAME", "")
    if os.environ.get("GITHUB_ACTIONS") != "true" or not os.environ.get("GITHUB_REF", "").startswith("refs/tags/"):
        return
    expected = "v" + project_version.replace("+", "-")
    if tag != expected:
        raise RuntimeError(f"Tag {tag} does not match project version: expected {expected}.")


def version_of(distribution: str) -> str:
    from importlib.metadata import version

    return version(distribution)


def validate_artifact(artifact_dir: Path, models: Sequence[Path]) -> None:
    if not (artifact_dir / executable_filename()).is_file():
        raise FileNotFoundError(f"Executable missing in {artifact_dir}")
    internal = artifact_dir / CONTENTS_DIR_NAME
    if not internal.is_dir():
        raise FileNotFoundError(f"Contents directory missing in {artifact_dir}")

    expected = [internal / "rapidocr_cli" / "web" / "index.html", internal / "rapidocr" / "config.yaml"]
    expected += [internal / "rapidocr" / "models" / model.name for model in models]
    missing = [str(path.relative_to(artifact_dir)) for path in expected if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing runtime files:\n  - " + "\n  - ".join(missing))


if __name__ == "__main__":
    # PyInstaller freezes this file as the executable entry point. Inside the
    # frozen binary there is no source tree to build, so hand over to the CLI.
    if getattr(sys, "frozen", False):
        from rapidocr_cli.entry import main

        main()
    else:
        build()
