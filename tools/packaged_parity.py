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
# The verified synthetic short record the packaged cold runs reopen and explain.
EXPECTED_ORBIT_JOB = "abc7627aa774490da2f9fe80bd3ce9bc"
EXPECTED_ORBIT_ARTIFACT = "4e822cb42bdc4530946cf939b457c67b"
ROOT = Path(__file__).resolve().parents[1]
FITS_DIGEST_TOOL = ROOT / "tools" / "fits_measurement_digest.py"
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

# The orbit path is checked from a verified saved record, so the export is
# compared for a real solution rather than a fixture.
ORBIT_DIGEST_PROGRAM = """
import hashlib, json, sys
from tihulu_jarvis.orbit_record import read_saved_orbit
from tihulu_jarvis.analysis_controller import OrbitArtifact
from tihulu_jarvis.analysis_export import encode
data = open(sys.argv[1], "rb").read()
record = read_saved_orbit(data)
artifact = OrbitArtifact("parity", record.job_id, record.solution)
orbit = encode(artifact, "orbit")
digest = lambda value: hashlib.sha256(value).hexdigest()
print(json.dumps({"orbit": digest(orbit), "orbit_bytes": len(orbit),
                  "job": record.job_id, "artifact": record.artifact_id,
                  "file_sha256": record.file_sha256,
                  "samples": len(record.solution.samples),
                  "rhs": list(record.solution.rhs_evaluations),
                  "max_position_difference": record.solution.max_position_difference}))
"""


# The temperature sample table's rendered cell text and derived statistics are
# what a user reads, so they are what must be identical between the trees.
TABLE_DIGEST_PROGRAM = """
import hashlib, json, sys
from tihulu_jarvis.temperature_engine import analyze_temperature
series = analyze_temperature(sys.stdin.buffer.read())
headers = ("Time (s)", "Temperature (\u00b0C)")
# The shipped table renders each point with this exact cell formatting.
cells = [str(value).removesuffix(".0") for point in series.points for value in point]
report = {"headers": list(headers), "rows": len(series.points), "cells": cells,
          "input_sha256": series.input_sha256,
          "count": series.count, "mean_c": series.mean_c,
          "minimum_c": series.minimum_c, "maximum_c": series.maximum_c,
          "delta_c": series.delta_c, "duration_s": series.duration_s}
digest = hashlib.sha256(json.dumps(report, sort_keys=True,
                                   separators=(",", ":"), allow_nan=False).encode()).hexdigest()
print(json.dumps({"digest": digest, "report": report, "bytes": len(series.points)}))
"""


def run_tool(python_root):
    """Run the FITS digest tool inside one interpreter that owns one tree.

    The tool is a file, so its payload never travels through a command line and
    needs no byte escaping. The tree under test is passed as an explicit argv
    entry rather than an environment setting, so no PYTHONPATH decides which
    copy is imported.
    """
    result = subprocess.run([sys.executable, "-I", "-B", str(FITS_DIGEST_TOOL),
                             str(python_root)],
                            capture_output=True, timeout=300, cwd=str(ROOT),
                            env=dict(PATH=os.environ.get("PATH", "/usr/bin:/bin")))
    if result.returncode:
        raise AssertionError("measurement subprocess failed: %s"
                             % (result.stderr or result.stdout).decode(errors="replace")[-300:])
    return json.loads(result.stdout.decode())


def run_in_tree(program, python_root, stdin=b"", argument=None):
    """Run one digest program inside an interpreter that owns that tree.

    Each tree is loaded in its own subprocess because a single process cannot
    import two different copies of the same package name. The tree under test is
    injected as an explicit sys.path entry inside the program, so no environment
    setting decides which copy is imported.
    """
    sourced = program.replace("import hashlib, json, sys",
                              "import hashlib, json, sys\nsys.path.insert(0, %r)" % str(python_root))
    command = [sys.executable, "-I", "-B", "-c", sourced]
    if argument is not None:
        command.append(str(argument))
    result = subprocess.run(command, input=stdin, capture_output=True, timeout=300,
                            cwd=str(ROOT),
                            env=dict(PATH=os.environ.get("PATH", "/usr/bin:/bin")))
    if result.returncode:
        raise AssertionError("subprocess failed: %s"
                             % (result.stderr or result.stdout).decode(errors="replace")[-300:])
    return json.loads(result.stdout.decode())


def export_digests(python_root):
    """Render one synthetic series through one pair of modules."""
    return run_in_tree(DIGEST_PROGRAM, python_root, stdin=SERIES)


def orbit_digests(python_root, record_path):
    """Read one verified saved orbit record and export it through one tree."""
    return run_in_tree(ORBIT_DIGEST_PROGRAM, python_root, argument=record_path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--package", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--orbit-record", type=Path, dest="record_path",
                        help="a verified saved orbit record to export from both trees")
    parser.add_argument("--fits", action="store_true", dest="fits_fixture",
                        help="also compare the FITS measurement on a synthetic image")
    parser.add_argument("--table-series", type=Path, dest="table_series",
                        help="a synthetic temperature series whose table must match both trees")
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
        verify(gate, prefix, options)
    finally:
        if own:
            shutil.rmtree(prefix.parent, ignore_errors=True)
    return report(gate, options, prefix)


def verify(gate, prefix, options):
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
    if options.fits_fixture:
        if not FITS_DIGEST_TOOL.is_file():
            raise AssertionError("missing " + str(FITS_DIGEST_TOOL))
        def fits():
            packaged = run_tool(packaged_root)
            source = run_tool(source_root)
            if packaged["digest"] != source["digest"]:
                raise AssertionError("FITS measurement digests differ: packaged %s vs source %s"
                                     % (packaged["digest"], source["digest"]))
            if packaged["report"]["fixture_sha256"] != source["report"]["fixture_sha256"]:
                raise AssertionError("the two trees measured different fixture bytes")
            digests["fits"] = packaged
            statistics = packaged["report"]["statistics"]
            return "FITS measurement identical from both trees: median %s %s over %s finite pixels" % (
                statistics.get("median"), packaged["report"]["unit"],
                statistics.get("finite_pixels"))
        gate.check("FITS measurement parity", fits)
    else:
        gate.record("FITS measurement parity", "UNKNOWN",
                    "FITS fixture was not requested; use --fits to measure the synthetic image")
    if options.table_series is not None:
        series_bytes = options.table_series.read_bytes()
        def table():
            packaged = run_in_tree(TABLE_DIGEST_PROGRAM, packaged_root,
                                   stdin=series_bytes)
            source = run_in_tree(TABLE_DIGEST_PROGRAM, source_root,
                                 stdin=series_bytes)
            if packaged["digest"] != source["digest"]:
                raise AssertionError("table digests differ: packaged %s vs source %s"
                                     % (packaged["digest"], source["digest"]))
            digests["table"] = packaged
            return "table identical from both trees: %s rows, digest %s" % (
                packaged["report"]["rows"], packaged["digest"][:16])
        gate.check("temperature sample-table parity", table)
    else:
        gate.record("temperature sample-table parity", "UNKNOWN",
                    "no synthetic series was supplied with --table-series")
    if options.record_path is not None:
        def orbit():
            packaged = orbit_digests(packaged_root, options.record_path)
            source = orbit_digests(source_root, options.record_path)
            if packaged != source:
                raise AssertionError("orbit digests differ: packaged %s vs source %s"
                                     % (packaged, source))
            if packaged["job"] != EXPECTED_ORBIT_JOB or packaged["artifact"] != EXPECTED_ORBIT_ARTIFACT:
                raise AssertionError("orbit identifiers changed: %s/%s"
                                     % (packaged["job"], packaged["artifact"]))
            digests["orbit"] = packaged
            return "orbit identical from both trees: %s bytes, job %s, artifact %s" % (
                packaged["orbit_bytes"], packaged["job"], packaged["artifact"])
        gate.check("orbit export parity", orbit)
    else:
        gate.record("orbit export parity", "UNKNOWN",
                    "no verified saved orbit record was supplied")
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