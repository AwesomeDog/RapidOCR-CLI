"""Bump the pinned upstream rapidocr version and refresh uv.lock.

Prints the new version on stdout when the pin changed, prints nothing
otherwise. Used by .github/workflows/update-upstream.yml.
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
INIT = REPO_ROOT / "rapidocr_cli" / "__init__.py"
PIN_PATTERN = re.compile(r'(\s*"rapidocr)==([^"\s;]+)(")')
PROJECT_VERSION_PATTERN = re.compile(r'(^version = ")([^"]+)(")', re.MULTILINE)
INIT_VERSION_PATTERN = re.compile(r'(__version__ = ")([^"]+)(")')


def latest_upstream_version() -> str:
    with urllib.request.urlopen("https://pypi.org/pypi/rapidocr/json", timeout=30) as response:
        return json.load(response)["info"]["version"]


def current_pin() -> str:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    for requirement in project["dependencies"]:
        if requirement.startswith("rapidocr=="):
            return requirement.split("==", 1)[1]
    raise SystemExit("No rapidocr== pin in pyproject.toml")


def rewrite(path: Path, pattern: re.Pattern, replacement: str) -> None:
    text = path.read_text(encoding="utf-8")
    updated, count = pattern.subn(replacement, text, count=1)
    if count != 1:
        raise SystemExit(f"Could not rewrite the version in {path.name}")
    path.write_text(updated, encoding="utf-8")


def main() -> None:
    latest = latest_upstream_version()
    current = current_pin()
    if latest == current:
        return

    # A new upstream release starts a fresh version line: any "+cli.<n>"
    # packaging-fix suffix from the previous line is dropped.
    rewrite(PYPROJECT, PIN_PATTERN, rf"\g<1>=={latest}\g<3>")
    rewrite(PYPROJECT, PROJECT_VERSION_PATTERN, rf"\g<1>{latest}\g<3>")
    rewrite(INIT, INIT_VERSION_PATTERN, rf"\g<1>{latest}\g<3>")
    subprocess.run(["uv", "lock"], cwd=REPO_ROOT, check=True)
    print(latest)


if __name__ == "__main__":
    main()
