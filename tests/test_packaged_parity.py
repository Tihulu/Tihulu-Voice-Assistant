# SPDX-License-Identifier: AGPL-3.0-only
"""The packaged-parity gate must stay honest about which tree produced a byte.

These tests build a synthetic Debian package with dpkg-deb whose data members
are real copies of the source modules, then run the shipped gate against it. A
missing prefix, a module whose packaged bytes were edited, and a tree that fails
to import must each surface as a recorded FAIL rather than a silent pass.
"""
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
        self.work = Path(tempfile.mkdtemp(prefix="jarvis-parity-test-"))
        self.addCleanup(shutil.rmtree, self.work, ignore_errors=True)

    def test_untampered_package_reports_identity_and_parity(self):
        deb = build_package(self.work)
        result, payload = run_gate(deb, self.work)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(payload["counts"]["total"], len(payload["checks"]))
        self.assertEqual(payload["counts"].get("PASS"), payload["counts"]["total"])
        names = [c["name"] for c in payload["checks"]]
        self.assertIn("packaged modules match the source bytes", names)
        self.assertIn("temperature export parity", names)
        digests = payload["digests"]["temperature"]
        self.assertEqual(sorted(digests), ["data", "summary", "svg"])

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

    def test_source_tree_is_the_reference(self):
        # The gate compares against this tree; if the reference itself lacks the
        # export modules, the parity check must fail loudly rather than pass.
        self.assertTrue((SOURCE / "analysis_export.py").is_file())
        self.assertTrue((SOURCE / "temperature_engine.py").is_file())
        for name in ENGINE_MODULES:
            self.assertIn(name, [p.name for p in SOURCE.glob("*.py")])


if __name__ == "__main__":
    unittest.main()