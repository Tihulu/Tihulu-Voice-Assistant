# SPDX-License-Identifier: AGPL-3.0-only
"""Criteria linting: an acceptance criterion states what is proven, or nothing.

The discipline this project borrows from the Blender skill's visual quality
contract and makes its own: a criterion that says only that something is good
is not a criterion. Each one must name what is observable, where or at what
size, and the evidence that proves it. This linter checks that shape and
reports which criteria fail and why — the report is the refusal.
"""
MAX_CRITERIA = 24
MAX_CRITERION_BYTES = 512

# Words that say how good something is without saying what is observable.
ADJECTIVES = (
    "cinematic", "premium", "aaa", "photoreal", "photorealistic", "studio quality",
    "beautiful", "stunning", "high quality", "professional grade", "world class",
    "polished", "slick", "gorgeous", "amazing", "perfect", "best in class",
)
# Words that stand for evidence a reviewer can open or a machine can produce.
EVIDENCE = (
    "render", "crop", "still", "clip", "log", "test", "tests", "measured",
    "digest", "sha-256", "sha256", "receipt", "fixture", "screenshot", "chart",
    "table", "report", "proof", "evidence", "trace", "check", "output",
)
# Words that fix a place or a size for the observation.
PLACE = (
    "1:1", "2:1", "4:1", "full", "side by side", "crop", "at the", "under the",
    "in the", "on the", "where", "window", "panel", "page", "screen", "field",
    "axis", "column", "row", "header", "label", "setting",
)


def _words(text):
    return [word.strip(".,;:()[]") for word in text.lower().split()]


def lint(criteria):
    """Check each criterion's shape. A report, never a silent pass."""
    if not isinstance(criteria, (list, tuple)):
        return {"status": "FAIL", "errors": ["criteria_must_be_a_list"]}
    if not criteria:
        return {"status": "FAIL", "errors": ["criteria_empty"]}
    if len(criteria) > MAX_CRITERIA:
        return {"status": "FAIL", "errors": ["criteria_too_many"]}
    errors = []
    for index, criterion in enumerate(criteria):
        if not isinstance(criterion, str) or not criterion.strip():
            errors.append("criterion_%d_empty" % index)
            continue
        if len(criterion.encode("utf-8")) > MAX_CRITERION_BYTES:
            errors.append("criterion_%d_too_large" % index)
            continue
        words = _words(criterion)
        if any(word in ADJECTIVES for word in words) and not any(
                word in EVIDENCE for word in words):
            errors.append("criterion_%d_adjective_only" % index)
            continue
        if not any(word in EVIDENCE for word in words):
            errors.append("criterion_%d_no_evidence" % index)
        if not any(marker in criterion.lower() for marker in PLACE):
            errors.append("criterion_%d_no_place" % index)
    return {"status": "FAIL" if errors else "PASS", "errors": errors}