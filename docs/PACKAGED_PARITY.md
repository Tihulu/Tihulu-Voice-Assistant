# Packaged parity gate

A green source-tree suite says the export code is correct **here**. This gate
says something narrower and different: the modules that actually ship inside the
Debian package are the same bytes as the source tree, and they render the same
bytes for the same synthetic input. Nothing is installed, downloaded or
recorded; a mismatch is a recorded FAIL with the offending path and digest.

## What it checks

1. A fresh extraction of the given package into a disposable directory the gate
   owns and removes.
2. The packaged module set is present below the package prefix.
3. Every packaged Python module is byte-identical to the source file it was
   built from — so a build step that silently rewrote or dropped a module fails.
4. Temperature export parity: the same synthetic series renders through
   `tihulu_jarvis.temperature_engine` and `tihulu_jarvis.analysis_export` from
   the packaged tree and from the source tree, and the SVG, numeric-CSV and
   summary-CSV digests are identical.

Each check is recorded PASS / FAIL / UNKNOWN with a reason, and the summary
reports the counts per outcome. UNKNOWN is a result, never a silent pass.

## Running it

```sh
# Check a freshly built package (extracts to a disposable directory it removes):
/usr/bin/python3 -I -B tools/packaged_parity.py \
    --package .release-work/tihulu-jarvis.deb \
    --record parity-record.json

# Check an already extracted prefix as-is:
/usr/bin/python3 -I -B tools/packaged_parity.py \
    --prefix .release-work/preview-root
```

## What it does not claim

The parity gate covers the temperature export path against the source tree. It
does not cover the FITS measurement or orbit-export paths (those are exercised
from the source tree in `tests/test_analysis_export.py` and the packaged cold
runs), desktop integration, physical input, or model inference quality. A PASS
means: the shipped modules are the source modules and the temperature export is
reproducible from the installed prefix.