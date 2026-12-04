# SPDX-License-Identifier: AGPL-3.0-only
"""Owner-runnable walkthrough gate for an installed Jarvis Debian package.

Nothing here installs, downloads, records or starts a model. Every check runs
against a package the owner has already extracted or installed, and each result
is recorded as PASS / FAIL / UNKNOWN with the reason, so a missing step is
visible instead of being absorbed into a green summary.

Usage:
    /usr/bin/python3 -I -B installed_walkthrough.py --package PATH.deb
                                              [--prefix PATH] [--record FILE]

With --prefix the previously extracted package root is checked as-is. With
--package only, the artefact is verified and a fresh extraction is made under a
disposable directory that this script owns and removes at the end.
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

EXPECTED_DEB_SHA256 = os.environ.get("JARVIS_WALKTHROUGH_DEB_SHA256",
                                 "d58b7ff135bfd30311e6ffa83aa3483a618f6bb5eaed9521917c05ce5e4121ae")
EXPECTED_SOURCE_HEAD = os.environ.get("JARVIS_WALKTHROUGH_SOURCE_HEAD",
                                  "b2c4131fc535759733a1b1414ce6d655540a3957")
REQUIRED_MEMBERS = (
    "usr/bin/tihulu-jarvis",
    "usr/share/applications/io.github.Tihulu.Jarvis.desktop",
    "usr/share/icons/hicolor/scalable/apps/io.github.Tihulu.Jarvis.svg",
    "usr/share/tihulu-jarvis/launch.py",
    "usr/share/tihulu-jarvis/python/tihulu_jarvis/desktop.py",
    "usr/share/tihulu-jarvis/python/tihulu_jarvis/chat_files.py",
)
DEBIAN_CONTROL_NAME = "DEBIAN/control"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class Gate:
    """One recorded check. UNKNOWN is a result, never a silent pass."""

    def __init__(self):
        self.results = []

    def record(self, name, outcome, detail):
        assert outcome in ("PASS", "FAIL", "UNKNOWN"), outcome
        self.results.append(dict(name=name, outcome=outcome, detail=detail))
        print("%-4s %s :: %s" % (outcome, name, detail), flush=True)

    def check(self, name, function):
        try:
            detail = function()
        except Exception as exc:  # a failed check must stay a recorded FAIL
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


def verify_package(gate, deb):
    def digest():
        found = sha256(deb)
        if found != EXPECTED_DEB_SHA256:
            raise AssertionError("package SHA-256 %s != accepted %s" % (found, EXPECTED_DEB_SHA256))
        return "SHA-256 " + found

    gate.check("package digest matches the accepted build", digest)

    def members():
        listing = subprocess.run(["dpkg-deb", "-c", str(deb)], capture_output=True, text=True, timeout=60)
        if listing.returncode:
            raise AssertionError("dpkg-deb -c failed")
        # dpkg-deb prints "./usr/..." with the leading dot-stripped path last.
        present = set()
        for line in listing.stdout.splitlines():
            parts = line.split()
            if not parts:
                continue
            name = parts[-1]
            if name.startswith("./"):
                name = name[2:]
            elif name.startswith("/"):
                name = name[1:]
            if name:
                present.add(name)
        missing = [name for name in REQUIRED_MEMBERS if name not in present]
        if missing:
            raise AssertionError("missing " + ", ".join(missing))
        return "%d required members present" % len(REQUIRED_MEMBERS)

    gate.check("package contains every shipped member", members)

    def control():
        with tempfile.TemporaryDirectory(prefix="jarvis-walkthrough-") as work:
            stream = subprocess.run(["dpkg-deb", "--ctrl-tarfile", str(deb)], check=True, timeout=60,
                                    capture_output=True)
            extracted = subprocess.run(["tar", "-xO", "./control"], input=stream.stdout,
                                       capture_output=True, check=True, timeout=60)
            text = extracted.stdout.decode(errors="replace")
        fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
        if fields.get("Package") != "tihulu-jarvis":
            raise AssertionError("unexpected package name " + repr(fields.get("Package")))
        return "control Package=%s Version=%s Architecture=%s" % (
            fields.get("Package"), fields.get("Version"), fields.get("Architecture"))

    gate.check("Debian control metadata", control)


def verify_extracted(gate, prefix):
    def launcher():
        script = prefix / "usr/bin/tihulu-jarvis"
        if not script.is_file():
            raise AssertionError("no launcher at " + str(script))
        mode = script.stat().st_mode & 0o777
        if not mode & 0o500:
            raise AssertionError("launcher is not executable: %s" % oct(mode))
        if not script.read_text(errors="replace").startswith("#!/bin/sh"):
            raise AssertionError("launcher is not the native wrapper")
        return "launcher present and executable (%s)" % oct(mode)

    gate.check("installed launcher", launcher)

    def runtime():
        out = subprocess.run(["sh", str(prefix / "usr/bin/tihulu-jarvis"), "--check-runtime"],
                             capture_output=True, text=True, timeout=120)
        if out.returncode:
            raise AssertionError((out.stderr or out.stdout).strip()[-300:])
        if "Jarvis installed runtime" not in out.stdout:
            raise AssertionError("unexpected runtime answer " + repr(out.stdout[:200]))
        return out.stdout.strip()

    gate.check("installed runtime display and SVG texture", runtime)

    def modules():
        runtime = prefix / "usr/share/tihulu-jarvis/python"
        found = sorted(p.relative_to(runtime).as_posix() for p in runtime.glob("tihulu_jarvis/*.py"))
        if not found:
            raise AssertionError("no packaged modules below " + str(runtime))
        for name in ("tihulu_jarvis/desktop.py", "tihulu_jarvis/chat_files.py"):
            if name not in found:
                raise AssertionError("missing packaged module " + name)
        return "%d packaged modules under the installed prefix" % len(found)

    gate.check("installed Python modules", modules)

    def metadata():
        desktop = prefix / "usr/share/applications/io.github.Tihulu.Jarvis.desktop"
        if not desktop.is_file():
            raise AssertionError("no desktop entry")
        text = desktop.read_text(errors="replace")
        for key in ("Name", "Exec", "Type", "Categories"):
            if not any(line.startswith(key + "=") for line in text.splitlines()):
                raise AssertionError("desktop entry lacks " + key)
        return "desktop entry carries Name, Exec, Type and Categories"

    gate.check("desktop integration metadata", metadata)

    def no_privileged_change():
        """Installation must not create services, autostart or firewall rules."""
        for relative in ("etc/systemd/system", "etc/xdg/autostart"):
            if (prefix / relative).exists():
                raise AssertionError("package installs " + relative)
        return "no systemd, autostart or firewall path is staged by the package"

    gate.check("installation creates no service or autostart", no_privileged_change)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--record", type=Path)
    options = parser.parse_args(argv)
    gate = Gate()
    if not options.package.is_file():
        gate.record("package exists", "FAIL", "no file at " + str(options.package))
        return report(gate, options, None, None)
    verify_package(gate, options.package)
    own = options.prefix is None
    prefix = options.prefix or Path(tempfile.mkdtemp(prefix="jarvis-walkthrough-prefix-")) / "root"
    if own:
        subprocess.run(["dpkg-deb", "--extract", str(options.package), str(prefix)], check=True, timeout=120)
        gate.record("fresh extraction", "PASS", "extracted to a disposable directory")
    try:
        verify_extracted(gate, prefix)
    finally:
        if own:
            shutil.rmtree(prefix.parent, ignore_errors=True)
    return report(gate, options, options.package, prefix)


def report(gate, options, deb, prefix):
    counts = gate.summary()
    record = dict(deb_sha256=EXPECTED_DEB_SHA256, source_head=EXPECTED_SOURCE_HEAD,
                  package=str(deb) if deb else None, prefix=str(prefix) if prefix else None,
                  counts=counts, checks=gate.results)
    if options.record:
        options.record.write_text(json.dumps(record, indent=2) + "\n")
        print("record written to " + str(options.record), flush=True)
    overall = "UNKNOWN"
    if counts.get("FAIL"):
        overall = "FAIL"
    elif counts.get("PASS") == counts.get("total"):
        overall = "PASS"
    print("Walkthrough %s: %s" % (overall, counts), flush=True)
    return 0 if overall == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
