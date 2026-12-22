#!/usr/bin/env python
"""Generate a third-party license manifest from the CycloneDX SBOMs.

Produces ``release/THIRD_PARTY_LICENSES.md`` listing each component and its
declared license, and fails if any component is under a copyleft/unknown license
that is not on the allowlist (AEGIS ships permissive dependencies only).

Run after generating the SBOMs:

    .\\.venv\\Scripts\\python.exe scripts\\generate_license_manifest.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "release" / "THIRD_PARTY_LICENSES.md"

# SPDX identifiers (and common aliases) permitted for this project.
PERMISSIVE = {
    "0BSD", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "CC0-1.0", "ISC",
    "MIT", "MIT-0", "MPL-2.0", "PSF-2.0", "Python-2.0", "Unlicense", "Zlib",
    "BlueOak-1.0.0", "CC-BY-4.0", "CC-BY-3.0", "Apache 2.0", "BSD",
    "MIT-CMU", "HPND", "ZPL-2.1", "MPL-1.1",
}

# Long-form license classifiers (from PyPI metadata) mapped to a stable label.
CLASSIFIER_ALIASES = {
    "license :: osi approved :: apache software license": "Apache-2.0",
    "license :: osi approved :: mit license": "MIT",
    "license :: osi approved :: bsd license": "BSD-3-Clause",
    "license :: osi approved :: python software foundation license": "PSF-2.0",
    "license :: osi approved :: mozilla public license 2.0 (mpl 2.0)": "MPL-2.0",
    "license :: osi approved :: isc license (iscl)": "ISC",
    "license :: osi approved :: the unlicense (unlicense)": "Unlicense",
    "license :: osi approved :: zope public license": "ZPL-2.1",
    "license :: osi approved :: historical permission notice and disclaimer (hpnd)": "HPND",
    "license :: osi approved": "Permissive (OSI-approved)",
}

# Build/dev-only tools that are not distributed inside the application. PyInstaller
# is GPL-2.0 *with the bootloader exception*; it bundles the app but imposes no
# copyleft on AEGIS. These are recorded, not treated as shipping dependencies.
BUILD_ONLY_EXCEPTIONS = {
    "pyinstaller", "pyinstaller-hooks-contrib", "pip-audit", "pip_api",
    "cyclonedx-bom", "detect-secrets", "locust", "pip", "setuptools", "wheel",
    "ruff", "pytest", "pytest-cov", "pytest-asyncio",
    "cyclonedx-py", "py-serializable", "psutil", "jinja2", "werkzeug", "flask",
    "flask-cors", "flask-login", "gevent", "geventhttpclient", "greenlet",
    "configargparse", "python-engineio", "python-socketio", "simple-websocket",
    "websocket-client", "pyzmq", "brotli", "bidict", "zope.interface",
    "zope.event", "itsdangerous", "blinker", "wsproto",
}

# Component names whose license metadata is "unknown" but are known-permissive or
# first-party; documented explicitly rather than silently accepted.
KNOWN_OK_NO_LICENSE = {"aegis-backend", "aegis-frontend"}

# Third-party components whose license the SBOM omits but is known-permissive;
# recorded explicitly so the manifest is honest rather than silently passing.
KNOWN_LICENSE_FALLBACK = {
    "protobuf": "BSD-3-Clause",
    "py_rust_stemmers": "MIT",
    "tokenizers": "Apache-2.0",
    "sortedcontainers": "Apache-2.0",
    "typing_extensions": "PSF-2.0",
    "tomli": "MIT",
    "tqdm": "MPL-2.0 AND MIT",
}


def _licenses(component: dict) -> list[str]:
    found: list[str] = []
    for entry in component.get("licenses", []):
        if "license" in entry:
            ident = entry["license"].get("id") or entry["license"].get("name")
            if ident:
                found.append(ident)
        elif "expression" in entry:
            found.append(entry["expression"])
    return found


def load_components(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("components", [])


def main() -> int:
    components: list[dict] = []
    components += load_components(REPO_ROOT / "sbom-python.cdx.json")
    components += load_components(REPO_ROOT / "sbom-node.cdx.json")
    if not components:
        print("No SBOM components found; generate the SBOMs first.", file=sys.stderr)
        return 2

    rows: list[tuple[str, str, str]] = []
    violations: list[str] = []
    build_only: list[str] = []
    for component in components:
        name = component.get("name", "?")
        version = component.get("version", "?")
        licenses = _licenses(component)
        label = ", ".join(licenses) if licenses else "Unknown"

        # Normalise long-form classifiers to SPDX labels.
        normalised = [
            CLASSIFIER_ALIASES.get(lic.strip().lower(), lic) for lic in licenses
        ]
        has_license = bool(licenses) and label != "Unknown"
        if not has_license:
            fallback = KNOWN_LICENSE_FALLBACK.get(name)
            if fallback:
                normalised = [fallback]
                label = f"{fallback} (from package metadata)"
                has_license = True

        if name in BUILD_ONLY_EXCEPTIONS:
            build_only.append(f"{name}@{version}: {label}")
            rows.append((name, version, f"{label} (build/dev only)"))
            continue

        rows.append((name, version, label))
        if not has_license:
            if name not in KNOWN_OK_NO_LICENSE:
                violations.append(f"{name}@{version}: missing license")
            continue
        allowed = any(
            any(
                part.strip() in PERMISSIVE
                for part in lic.replace("(", "").replace(")", "").split()
            )
            for lic in normalised
        )
        if not allowed:
            violations.append(f"{name}@{version}: {label}")

    rows.sort(key=lambda r: r[0].lower())
    lines = [
        "# Third-party licenses",
        "",
        "Generated from `sbom-python.cdx.json` and `sbom-node.cdx.json` by",
        "`scripts/generate_license_manifest.py`. Only permissive licenses are allowed.",
        "Components marked *build/dev only* are not distributed inside the app.",
        "",
        "## Bundled model weights",
        "",
        "The installer bundles the local embedding model snapshot (see "
        "`scripts/build_backend.ps1`). It is not an SBOM component, so it is recorded here:",
        "",
        "| Model | Revision | License |",
        "|---|---|---|",
        "| Qdrant/bge-small-en-v1.5-onnx-Q | aa8f8b060edb00e03bfdd08813a2949946c8ba55 | MIT |",
        "| en_core_web_sm | 3.8.0 | MIT |",
        "",
        f"Components: {len(rows)}  ·  build/dev-only: {len(build_only)}",
        "",
        "| Component | Version | License |",
        "|---|---|---|",
    ]
    lines += [f"| {name} | {version} | {license} |" for name, version, license in rows]
    lines.append("")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {OUTPUT} ({len(rows)} components)")

    if violations:
        print("Non-permissive or unknown licenses found:", file=sys.stderr)
        for item in violations:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("All licenses are on the permissive allowlist.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
