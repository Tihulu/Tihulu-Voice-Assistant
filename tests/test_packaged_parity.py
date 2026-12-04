# SPDX-License-Identifier: AGPL-3.0-only
"""The packaged-parity gate must stay honest about which tree produced a byte.

These tests build a synthetic Debian package with dpkg-deb whose data members
are real copies of the source modules, then run the shipped gate against it. A
missing prefix, a module whose packaged bytes were edited, and a tree that fails
to import must each surface as a recorded FAIL rather than a silent pass.
"""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "tools" / "packaged_parity.py"
SOURCE = ROOT / "src" / "tihulu_jarvis"
sys.path.insert(0, str(ROOT / "tools"))
import packaged_parity as gate_mod  # noqa: E402

# The verified synthetic short record the packaged cold runs reopen and explain;
# the test refuses to run if this fixture ever stops being the accepted bytes.
ORBIT_RECORD = Path(__file__).with_name("orbit_record_short.json")
TABLE_SERIES = Path(__file__).with_name("temperature_series_short.csv")
ORBIT_RECORD_SHA256 = "c63e8c754ca475d27b32179722fcac3ebfd1bdb5ad7b5470ba50571a92d90199"
PACKAGED_ROOT = Path("usr/share/tihulu-jarvis/python/tihulu_jarvis")
ENGINE_MODULES = ("temperature_engine.py", "analysis_export.py")


def control():
    return ("Package: tihulu-jarvis\nVersion: 0.1.0\nArchitecture: all\n"
            "Maintainer: TIHULU JARVIS maintainers <maintainers@tihulu.invalid>\n").encode()


def build_package(root, *, tamper=()):
    """Stage the real export modules plus decoys, then package them with dpkg-deb."""
    staging = root / "staging"
    (staging / "DEBIAN").mkdir(parents=True)
    (staging / "DEBIAN" / "control").write_bytes(control())
    python_root = staging / "usr/share/tihulu-jarvis/python"
    packaged = python_root / "tihulu_jarvis"
    packaged.mkdir(parents=True)
    (staging / "usr/share/tihulu-jarvis/launch.py").write_text("# launcher\n")
    # The whole package tree is staged, because the export modules import the
    # package's own submodules; a partial copy would fail for an unrelated reason.
    for source in sorted(SOURCE.rglob("*.py")):
        # relative_to the package root yields "tihulu_jarvis/..." so the whole
        # package tree lands below python/ exactly as dpkg staging expects.
        target = python_root / source.relative_to(SOURCE.parent)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        target.chmod(0o644)
    for name in tamper:
        (packaged / name).write_bytes(b"# edited after packaging\n")
    deb = root / "tihulu-jarvis_0.1.0_all.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(staging), str(deb)],
                   check=True, timeout=120, capture_output=True)
    return deb


def run_gate(deb, work, extra=()):
    out = work / "record.json"
    result = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--package", str(deb),
                             "--record", str(out), *extra],
                            capture_output=True, text=True, timeout=600, cwd=str(ROOT))
    payload = json.loads(out.read_text()) if out.exists() else None
    return result, payload


class PackagedParityTests(unittest.TestCase):
    def setUp(self):
        digest = hashlib.sha256(ORBIT_RECORD.read_bytes()).hexdigest()
        assert digest == ORBIT_RECORD_SHA256, "orbit fixture drifted: " + digest
        self.work = Path(tempfile.mkdtemp(prefix="jarvis-parity-test-"))
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)

    def test_untampered_package_reports_identity_and_temperature_parity(self):
        deb = build_package(self.work)
        # Without the three optional fixtures the orbit, table and FITS checks
        # are UNKNOWN, so the gate reports UNKNOWN overall; the structural and
        # temperature checks are what must be clean here.
        result, payload = run_gate(deb, self.work)
        self.assertEqual(payload["counts"].get("FAIL", 0), 0)
        self.assertEqual(payload["counts"].get("UNKNOWN", 0), 3)
        self.assertIn("Packaged parity UNKNOWN", result.stdout)
        self.assertEqual(payload["counts"]["total"], len(payload["checks"]))
        names = [c["name"] for c in payload["checks"]]
        self.assertIn("packaged modules match the source bytes", names)
        self.assertIn("temperature export parity", names)
        digests = payload["digests"]["temperature"]
        self.assertEqual(sorted(digests), ["data", "summary", "svg"])

    def test_untampered_package_with_both_optional_fixtures_passes_outright(self):
        deb = build_package(self.work)
        record = self.work / "short.json"
        shutil.copyfile(ORBIT_RECORD, record)
        series = self.work / "series.csv"
        shutil.copyfile(TABLE_SERIES, series)
        result, payload = run_gate(deb, self.work,
                                   extra=["--orbit-record", str(record),
                                          "--table-series", str(series), "--fits"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(payload["counts"].get("PASS"), payload["counts"]["total"])
        self.assertEqual(payload["counts"].get("UNKNOWN", 0), 0)

    def test_tampered_module_is_a_recorded_failure(self):
        deb = build_package(self.work, tamper=("temperature_engine.py",))
        result, payload = run_gate(deb, self.work)
        self.assertEqual(result.returncode, 1)
        failed = [c for c in payload["checks"] if c["outcome"] == "FAIL"]
        self.assertTrue(failed)
        self.assertTrue(any("temperature_engine.py" in c["detail"] for c in failed),
                        "the tampered module must be named in the failure")
        self.assertIn("Packaged parity FAIL", result.stdout)

    def test_no_target_is_a_failure_not_an_exception(self):
        result = subprocess.run([sys.executable, "-I", "-B", str(GATE)],
                                capture_output=True, text=True, timeout=120, cwd=str(ROOT))
        self.assertEqual(result.returncode, 1)
        self.assertIn("use --prefix or --package", result.stdout)
        self.assertIn("target given", result.stdout)

    def test_orbit_record_is_optional_and_the_identifiers_are_checked(self):
        # A verified saved record must round-trip through both trees, and its
        # recorded job/artifact identifiers are part of the comparison.
        deb = build_package(self.work)
        record = self.work / "short.json"
        shutil.copyfile(ORBIT_RECORD, record)
        series = self.work / "series.csv"
        shutil.copyfile(TABLE_SERIES, series)
        result, payload = run_gate(deb, self.work,
                                   extra=["--orbit-record", str(record),
                                          "--table-series", str(series), "--fits"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(payload["counts"].get("UNKNOWN", 0), 0)
        orbit = payload["digests"]["orbit"]
        self.assertEqual(orbit["job"], gate_mod.EXPECTED_ORBIT_JOB)
        self.assertEqual(orbit["artifact"], gate_mod.EXPECTED_ORBIT_ARTIFACT)
        self.assertEqual(orbit["samples"], 257)
        self.assertEqual(orbit["rhs"], [1637, 3077])
        self.assertAlmostEqual(orbit["max_position_difference"], 8.968307548322919e-10,
                               delta=1e-18)

    def test_orbit_check_without_a_record_is_unknown_not_silent(self):
        deb = build_package(self.work)
        result, payload = run_gate(deb, self.work)
        orbit = [c for c in payload["checks"] if c["name"] == "orbit export parity"]
        self.assertEqual(len(orbit), 1)
        self.assertEqual(orbit[0]["outcome"], "UNKNOWN")
        self.assertIn("no verified saved orbit record", orbit[0]["detail"])

    def test_tampered_orbit_module_breaks_the_orbit_check(self):
        deb = build_package(self.work, tamper=("analysis_export.py",))
        record = self.work / "short.json"
        shutil.copyfile(ORBIT_RECORD, record)
        result, payload = run_gate(deb, self.work, extra=["--orbit-record", str(record)])
        self.assertEqual(result.returncode, 1)
        orbit = [c for c in payload["checks"] if c["name"] == "orbit export parity"][0]
        self.assertEqual(orbit["outcome"], "FAIL")

    def test_table_series_parity_and_the_missing_case(self):
        deb = build_package(self.work)
        series = self.work / "series.csv"
        shutil.copyfile(TABLE_SERIES, series)
        result, payload = run_gate(deb, self.work, extra=["--table-series", str(series)])
        self.assertEqual(payload["counts"].get("FAIL", 0), 0)
        table = [c for c in payload["checks"]
                 if c["name"] == "temperature sample-table parity"][0]
        self.assertEqual(table["outcome"], "PASS")
        digests = payload["digests"]["table"]
        self.assertEqual(sorted(digests["report"]),
                         ["cells", "count", "delta_c", "duration_s", "headers",
                          "input_sha256", "maximum_c", "mean_c", "minimum_c", "rows"])
        self.assertEqual(digests["report"]["rows"], 5)
        self.assertEqual(len(digests["report"]["cells"]), 10)
        # The rendered cells use the shipped formatting, trailing ".0" removed.
        self.assertEqual(digests["report"]["cells"][:4], ["0", "20", "10", "22.5"])
        # A missing series stays UNKNOWN rather than a silent pass.
        _, missing = run_gate(deb, self.work)
        unknown = [c for c in missing["checks"]
                   if c["name"] == "temperature sample-table parity"][0]
        self.assertEqual(unknown["outcome"], "UNKNOWN")

    def test_tampered_engine_breaks_table_parity(self):
        deb = build_package(self.work, tamper=("temperature_engine.py",))
        series = self.work / "series.csv"
        shutil.copyfile(TABLE_SERIES, series)
        result, payload = run_gate(deb, self.work, extra=["--table-series", str(series)])
        table = [c for c in payload["checks"]
                 if c["name"] == "temperature sample-table parity"][0]
        self.assertEqual(table["outcome"], "FAIL")

    def test_fits_measurement_parity_and_the_missing_case(self):
        deb = build_package(self.work)
        result, payload = run_gate(deb, self.work, extra=["--fits"])
        self.assertEqual(payload["counts"].get("FAIL", 0), 0)
        fits = [c for c in payload["checks"]
                if c["name"] == "FITS measurement parity"][0]
        self.assertEqual(fits["outcome"], "PASS")
        report = payload["digests"]["fits"]["report"]
        statistics = report["statistics"]
        # The verified synthetic image: median 110 Jy over five finite pixels.
        self.assertEqual(statistics["median"], 110.0)
        self.assertEqual(statistics["minimum"], 100.0)
        self.assertEqual(statistics["maximum"], 125.0)
        self.assertEqual(statistics["finite_pixels"], 5)
        self.assertEqual(statistics["missing_pixels"], 1)
        self.assertEqual(report["unit"], "Jy")
        self.assertEqual((report["extname"], report["extver"]), ("SCI", 2))
        self.assertEqual(report["fixture_sha256"], report["source_sha256"])
        # Without --fits the check is UNKNOWN, never a silent pass.
        _, missing = run_gate(deb, self.work)
        unknown = [c for c in missing["checks"]
                   if c["name"] == "FITS measurement parity"][0]
        self.assertEqual(unknown["outcome"], "UNKNOWN")

    def test_tampered_fits_module_breaks_measurement_parity(self):
        deb = build_package(self.work, tamper=("fits_image.py",))
        result, payload = run_gate(deb, self.work, extra=["--fits"])
        self.assertEqual(result.returncode, 1)
        fits = [c for c in payload["checks"]
                if c["name"] == "FITS measurement parity"][0]
        self.assertEqual(fits["outcome"], "FAIL")

    def test_source_tree_is_the_reference(self):
        # The gate compares against this tree; if the reference itself lacks the
        # export modules, the parity check must fail loudly rather than pass.
        self.assertTrue((SOURCE / "analysis_export.py").is_file())
        self.assertTrue((SOURCE / "temperature_engine.py").is_file())
        for name in ENGINE_MODULES:
            self.assertIn(name, [p.name for p in SOURCE.glob("*.py")])


if __name__ == "__main__":
    unittest.main()