# SPDX-License-Identifier: AGPL-3.0-only
"""Set up an app-private interpreter only after an explicit Market action."""
from pathlib import Path
import subprocess as sp
import sys
import venv

root = Path(sys.argv[1])
venv.create(root, with_pip=False)
python = root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python3")
if sp.run([sys.executable, "-I", "-m", "pip", "--python", python, "--version"],
          stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0:
    pip = [sys.executable, "-I", "-m", "pip", "--python", python]
else:
    sp.run([python, "-I", "-m", "ensurepip"], check=True)
    pip = [python, "-I", "-m", "pip"]
sp.run([*pip, "--isolated", "install", "--no-input", "--only-binary=:all:",
        "--disable-pip-version-check", "ctranslate2==4.6.1", "sentencepiece==0.2.1"], check=True)
sp.run([python, "-I", "-c", "import ctranslate2,sentencepiece"], check=True)
