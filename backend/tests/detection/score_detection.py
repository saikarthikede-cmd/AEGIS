"""Score AEGIS detection on made-up samples.

Ported from the owner's ``score_detection.py`` into the test tree so it ships with
the repository and can be run directly:

    .venv\\Scripts\\python.exe backend\\tests\\detection\\score_detection.py

It reads ``data/detection_samples.json`` (default) or a path given as argv[1].
Before detecting it registers the ``company_terms`` list from the sample file, so
company-term samples are scored the same way the running app would score them.

A value counts as caught only if every letter and digit of it is hidden after
sanitizing. ``clean`` samples that produce any finding are reported as noise.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "backend"))

from app.privacy_engine.company_terms import set_company_terms  # noqa: E402
from app.privacy_engine.detectors import detect  # noqa: E402

DEFAULT_SAMPLES = Path(__file__).resolve().parent / "data" / "detection_samples.json"


def score(samples_path: Path = DEFAULT_SAMPLES) -> dict:
    payload = json.loads(samples_path.read_text(encoding="utf-8"))
    samples = payload["samples"]
    set_company_terms(payload.get("company_terms", []))

    totals: dict[str, list[int]] = {}
    missed: list[str] = []
    noisy: list[str] = []
    for sample in samples:
        text = sample["text"]
        hidden = [False] * len(text)
        findings = detect(text)
        for finding in findings:
            for index in range(finding.start, finding.end):
                hidden[index] = True
        if sample["kind"] == "clean" and findings:
            noisy.append(sample["id"])
        for value in sample["must_mask"]:
            start = text.index(value)
            ok = all(hidden[start + i] for i, c in enumerate(value) if c.isalnum())
            caught, total = totals.get(sample["kind"], [0, 0])
            totals[sample["kind"]] = [caught + int(ok), total + 1]
            if not ok:
                missed.append(sample["id"])

    return {"totals": totals, "missed": missed, "noisy": noisy}


def main() -> int:
    samples_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SAMPLES
    result = score(samples_path)
    totals: dict[str, list[int]] = result["totals"]
    for kind in sorted(totals):
        caught, total = totals[kind]
        print(f"{kind:18} {caught}/{total}")
    caught_all = sum(c for c, _ in totals.values())
    total_all = sum(t for _, t in totals.values())
    print(f"{'ALL':18} {caught_all}/{total_all}")
    print("missed:", ", ".join(result["missed"]) or "none")
    print("clean samples wrongly flagged:", ", ".join(result["noisy"]) or "none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
