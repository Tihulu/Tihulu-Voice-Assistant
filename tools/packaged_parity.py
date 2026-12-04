# SPDX-License-Identifier: AGPL-3.0-only
"""Does the packaged export path produce exactly what the source tree produces?

This gate answers one narrow question without installing anything: are the
modules that ship inside the Debian package the same code as the source tree,
and do they render the same bytes for the same synthetic input? It compares

  * every packaged Python module against the source file it was built from, and
  * the exported SVG, numeric CSV and summary CSV digests for a fixed synthetic
    temperature series, computed from the packaged modules and from the source
    tree.

Nothing is installed, downloaded or recorded. A mismatch is a FAIL with the
offending path and digest, never a warning.

Usage:
    /usr/bin/python3 -I -B tools/packaged_parity.py --prefix PATH [--record FILE]
    /usr/bin/python3 -I -B tools/packaged_parity.py --package PATH.deb [--record FILE]

With --package the artefact is verified and extracted into a disposable
directory the gate removes at the end. With --prefix an already extracted
package root is used as-is.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SERIES = b"time_s,temperature_c\n0,20\n10,22\n20,24\n30,26\n40,28\n"
ROOT = Path(__file__).resolve().parents[1]
PACKAGED_RELATIVE = Path("usr/share/tihulu-jarvis/python")


def sha256(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


class Gate:
    def __init__(self):
        self.results = []

    def record(self, name, outcome, detail):
        assert outcome in ("PASS", "FAIL", "UNKNOWN"), outcome
        self.results.append(dict(name=name, outcome=outcome, detail=detail))
        print("%-4s %s :: %s" % (outcome, name, detail), flush=True)

    def check(self, name, function):
        try:
            detail = function()
        except Exception as exc:
            self.record(name, "FAIL", "%s: %s" % (type(exc).__name__, exc))
            return None
        if detail is None:
            self.record(name, "UNKNOWN", "no observable answer")
        else:
            self.record(name, "PASS", detail)
        return detail

    def summary(self):
        counts = {}
        for item in self.results:
            counts[item["outcome"]] = counts.get(item["outcome"], 0) + 1
        return dict(total=len(self.results), **counts)


DIGEST_PROGRAM = """
import hashlib, json, sys
from tihulu_jarvis.temperature_engine import analyze_temperature, render_svg
from tihulu_jarvis.analysis_export import Artifact, encode
series = analyze_temperature(sys.stdin.buffer.read())
svg = render_svg(series)
artifact = Artifact("parity", "task", None, "temperature-series/1", series,
                    "blue", svg, hashlib.sha256(svg).hexdigest(), "en", "summary")
digest = lambda value: hashlib.sha256(value).hexdigest()
print(json.dumps({"svg": digest(encode(artifact, "svg")),
                  "data": digest(encode(artifact, "data")),
                  "summary": digest(encode(artifact, "summary"))}))
"""


def export_digests(python_root):
    """Render one synthetic series inside one interpreter that owns that tree.

    Each tree is loaded in its own subprocess because a single process cannot
    import two different copies of the same package name.
    """
    # The tree under test is injected as an explicit sys.path entry inside the
    # program, so no environment setting decides which copy is imported.
    program = DIGEST_PROGRAM.replace("import hashlib, json, sys",
                                     "import hashlib, json, sys\nsys.path.insert(0, %r)" % str(python_root))
    result = subprocess.run([sys.executable, "-I", "-B", "-c", program],
                            input=SERIES, capture_output=True, timeout=180,
                            cwd=str(ROOT), env=dict(PATH=os.environ.get("PATH", "/usr/bin:/bin")))
    if result.returncode:
        raise AssertionError("export subprocess failed: %s"
                             % (result.stderr or result.stdout).decode(errors="replace")[-300:])
    return json.loads(result.stdout.decode())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--record", type=Path)
    options = parser.parse_args(argv)
    gate = Gate()
    if not (options.prefix or options.package):
        gate.record("target given", "FAIL", "use --prefix or --package")
        return report(gate, options, None)
    own = options.prefix is None
    prefix = options.prefix or Path(tempfile.mkdtemp(prefix="jarvis-parity-")) / "root"
    if own:
        subprocess.run(["dpkg-deb", "--extract", str(options.package), str(prefix)],
                       check=True, timeout=120)
        gate.record("fresh extraction", "PASS", "extracted to a disposable directory")
    try:
        verify(gate, prefix)
    finally:
        if own:
            shutil.rmtree(prefix.parent, ignore_errors=True)
    return report(gate, options, prefix)


def verify(gate, prefix):
    packaged_root = prefix / PACKAGED_RELATIVE
    source_root = ROOT / "src"

    def modules_present():
        if not packaged_root.is_dir():
            raise AssertionError("no packaged modules below " + str(packaged_root))
        found = sorted(p.relative_to(packaged_root).as_posix()
                       for p in packaged_root.glob("tihulu_jarvis/*.py"))
        if not found:
            raise AssertionError("packaged module set is empty")
        return "%d packaged modules below the package prefix" % len(found)

    gate.check("packaged modules are present", modules_present)

    def byte_identity():
        differing = []
        for packaged in sorted(packaged_root.glob("tihulu_jarvis/*.py")):
            relative = packaged.relative_to(packaged_root)
            source = source_root / relative
            if not source.is_file():
                differing.append("%s: not in the source tree" % relative)
            elif sha256(packaged.read_bytes()) != sha256(source.read_bytes()):
                differing.append(str(relative))
        if differing:
            raise AssertionError("packaged bytes differ from source: " + ", ".join(differing[:5]))
        return "every packaged module is byte-identical to its source file"

    gate.check("packaged modules match the source bytes", byte_identity)

    digests = {}

    def capture(label):
        def run():
            packaged = export_digests(packaged_root)
            source = export_digests(source_root)
            if packaged != source:
                raise AssertionError("%s digests differ: packaged %s vs source %s"
                                     % (label, packaged, source))
            digests[label] = packaged
            return "%s identical from both trees: svg %s" % (label, packaged["svg"][:16])
        gate.check("%s export parity" % label, run)

    capture("temperature")
    gate.last_digests = digests


def report(gate, options, prefix):
    counts = gate.summary()
    record = dict(prefix=str(prefix) if prefix else None,
                  package=str(options.package) if options.package else None,
                  counts=counts, checks=gate.results, digests=getattr(gate, "last_digests", {}))
    if options.record:
        options.record.write_text(json.dumps(record, indent=2) + "\n")
        print("record written to " + str(options.record), flush=True)
    overall = "UNKNOWN"
    if counts.get("FAIL"):
        overall = "FAIL"
    elif counts.get("PASS") == counts.get("total"):
        overall = "PASS"
    print("Packaged parity %s: %s" % (overall, counts), flush=True)
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())