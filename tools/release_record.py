#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Release record: what this state ships, measured, as plain data.

A hand-off needs one answer a reader can check: which modules, which digests,
which test evidence, which gates. This tool reads the source tree and prints
that record as JSON. It writes nothing, changes nothing and runs no test: the
evidence is what the caller states, recorded beside the modules it covers.
"""
import hashlib
import json
import sys
from pathlib import Path

PACKAGE = Path("src/tihulu_jarvis")


def module_digests(root):
    """Every shipped module with its SHA-256, sorted by path."""
    package = root / PACKAGE
    digests = {}
    for path in sorted(package.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        digests[str(path.relative_to(root))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


def record(root, evidence=None):
    """The release record: modules, their digests and the stated evidence.

    Evidence defaults to the honest one: tests are run and stated by the
    caller, never claimed by this tool.
    """
    digests = module_digests(root)
    if not digests:
        raise SystemExit("no modules found under %s" % (root / PACKAGE))
    if evidence is None:
        evidence = {"note": "tests are run and stated by the caller, never by this tool"}
    body = {
        "modules": digests,
        "module_count": len(digests),
        "tree_digest": hashlib.sha256(
            "\n".join("%s %s" % item for item in sorted(digests.items())).encode("utf-8")
        ).hexdigest(),
        "evidence": evidence,
    }
    return body


def main(argv):
    root = Path(argv[1]) if len(argv) > 1 else Path(".").resolve()
    out = record(root)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))