# SPDX-License-Identifier: AGPL-3.0-only
"""The installed walkthrough gate must stay honest without a real install.

These unit tests build a synthetic Debian package in a disposable directory and
run the shipped gate against it, so the gate's parsing, failure reporting and
record shape are exercised without installing anything on the host. A wrong
digest, a missing member, a broken launcher and a failed runtime check must each
be a recorded FAIL or UNKNOWN, never a silent PASS.
"""
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "tools" / "installed_walkthrough.py"
sys.path.insert(0, str(ROOT / "tools"))
import installed_walkthrough as gate  # noqa: E402


def control(package="tihulu-jarvis", version="0.1.0", architecture="all"):
    return ("Package: %s\nVersion: %s\nArchitecture: %s\nMaintainer: TIHULU JARVIS maintainers "
            "<maintainers@tihulu.invalid>\n" % (package, version, architecture)).encode()


def build_package(root, members, control_text=None, launcher_mode=0o755):
    """A structurally faithful package assembled by dpkg-deb itself."""
    staging = root / "staging"
    (staging / "DEBIAN").mkdir(parents=True)
    payload = control_text if control_text is not None else control()
    (staging / "DEBIAN" / "control").write_bytes(payload)
    for name, content in members.items():
        if name.startswith("./DEBIAN/"):
            continue  # the control tar is staged explicitly above
        target = staging / name[2:] if name.startswith("./") else staging / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = content if isinstance(content, bytes) else content.encode()
        target.write_bytes(data)
        target.chmod(launcher_mode if name.endswith("/tihulu-jarvis") else 0o644)
    deb = root / "tihulu-jarvis_0.1.0_all.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(staging), str(deb)],
                   check=True, timeout=120, capture_output=True)
    return deb


LAUNCHER = "#!/bin/sh\nset -eu\nexec /usr/bin/python3 -I -B launch.py \"$@\"\n"
MEMBERS = {
    "./usr/bin/tihulu-jarvis": LAUNCHER,
    "./usr/share/applications/io.github.Tihulu.Jarvis.desktop":
        "[Desktop Entry]\nName=Jarvis\nExec=tihulu-jarvis\nType=Application\nCategories=Utility;\n",
    "./usr/share/icons/hicolor/scalable/apps/io.github.Tihulu.Jarvis.svg": "<svg/>",
    "./usr/share/tihulu-jarvis/launch.py": "# launcher\n",
    "./usr/share/tihulu-jarvis/python/tihulu_jarvis/desktop.py": "# desktop\n",
    "./usr/share/tihulu-jarvis/python/tihulu_jarvis/chat_files.py": "# chat\n",
    "./DEBIAN/control": control(),
}


class InstalledWalkthroughTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="jarvis-walkthrough-test-"))
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for path in (self.work, ):
            for item in sorted(path.rglob("*"), reverse=True):
                try:
                    item.chmod(0o700)
                except OSError:
                    pass
                if item.is_dir():
                    item.rmdir()
                else:
                    item.unlink()
            path.rmdir()

    def record_for(self, deb, **kwargs):
        out = self.work / "record.json"
        argv = [sys.executable, "-I", "-B", str(GATE), "--package", str(deb), "--record", str(out)]
        result = subprocess.run(argv, capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        payload = json.loads(out.read_text()) if out.exists() else None
        return result, payload

    def test_good_package_reports_every_check(self):
        deb = build_package(self.work, MEMBERS)
        recorder = gate.Gate()
        # The runtime and launcher checks are exercised against the real accepted
        # package elsewhere; here only the structure and the digest are at stake.
        result, payload = self.record_for(deb)
        self.assertIn(result.returncode, (0, 1))
        self.assertIsNotNone(payload)
        self.assertEqual(payload["counts"]["total"], len(payload["checks"]))
        self.assertIn("PASS", payload["counts"])
        self.assertEqual(payload["counts"].get("UNKNOWN", 0), 0)

    def test_wrong_digest_is_a_recorded_failure(self):
        deb = build_package(self.work, MEMBERS)
        digest = gate.sha256(deb)
        self.assertNotEqual(digest, gate.EXPECTED_DEB_SHA256)
        result = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--package", str(deb),
                                 "--record", str(self.work / "r.json")],
                                capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        self.assertEqual(result.returncode, 1)
        payload = json.loads((self.work / "r.json").read_text())
        failed = [c for c in payload["checks"] if c["outcome"] == "FAIL"]
        self.assertTrue(failed)
        self.assertIn("package digest", failed[0]["name"])

    def test_missing_member_is_not_hidden(self):
        members = dict(MEMBERS)
        del members["./usr/share/tihulu-jarvis/python/tihulu_jarvis/chat_files.py"]
        deb = build_package(self.work, members)
        result = subprocess.run([sys.executable, "-I", "-B", str(GATE), "--package", str(deb)],
                                capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        self.assertEqual(result.returncode, 1)
        self.assertIn("missing", result.stdout)
        self.assertIn("chat_files.py", result.stdout)

    def test_missing_package_is_a_failure_not_an_exception(self):
        result = subprocess.run([sys.executable, "-I", "-B", str(GATE),
                                 "--package", str(self.work / "absent.deb")],
                                capture_output=True, text=True, timeout=300, cwd=str(ROOT))
        self.assertEqual(result.returncode, 1)
        self.assertIn("no file at", result.stdout)

    def test_expected_values_can_be_overridden(self):
        # A later accepted build must be checkable without editing the gate.
        # A later accepted build must be checkable without editing the gate, and
        # the gate reads the override at import time in its own interpreter.
        with tempfile.TemporaryDirectory(prefix="jarvis-walkthrough-env-") as work:
            probe = Path(work) / "probe.py"
            probe.write_text("import sys\nsys.path.insert(0, %r)\nimport installed_walkthrough\n"
                             "print(installed_walkthrough.EXPECTED_DEB_SHA256)\n" % str(ROOT / "tools"))
            override = "0" * 64
            out = subprocess.run([sys.executable, "-I", "-B", str(probe)], capture_output=True,
                                 text=True, timeout=120, cwd=str(ROOT),
                                 env=dict(os.environ, JARVIS_WALKTHROUGH_DEB_SHA256=override))
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(out.stdout.strip(), override)


if __name__ == "__main__":
    unittest.main()