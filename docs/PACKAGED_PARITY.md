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
5. Orbit export parity, when a verified saved orbit record is supplied with
   `--orbit-record`: the same record is read and exported as the orbit JSON
   through the packaged tree and the source tree, and the digest, byte length,
   sample count, RHS evaluation counts, maximum position difference and the
   recorded job/artifact identifiers are identical. The identifiers are checked
   against the verified record's own values, so a rebuilt record with different
   provenance fails instead of being compared against itself.

Each check is recorded PASS / FAIL / UNKNOWN with a reason, and the summary
reports the counts per outcome. UNKNOWN is a result, never a silent pass.

## Running it

```sh
# Check a freshly built package (extracts to a disposable directory it removes):
/usr/bin/python3 -I -B tools/packaged_parity.py \
    --package .release-work/tihulu-jarvis.deb \
    --record parity-record.json

# Also compare the orbit export for a verified saved record:
/usr/bin/python3 -I -B tools/packaged_parity.py \
    --package .release-work/tihulu-jarvis.deb \
    --orbit-record tests/orbit_record_short.json \
    --record parity-record.json

# Check an already extracted prefix as-is:
/usr/bin/python3 -I -B tools/packaged_parity.py \
    --prefix .release-work/preview-root
```

## What it does not claim

The parity gate covers the temperature and, with `--orbit-record`, the orbit
export path against the source tree. Without a record the orbit check is
reported as UNKNOWN rather than assumed, and the overall result is UNKNOWN, so
a missing fixture cannot manufacture a PASS. The FITS measurement path is still
only source-tree-tested (`tests/test_analysis_export.py`, FITS/orbit suites) and
is not claimed here. Desktop integration, physical input and model inference
quality are out of scope. A PASS means: the shipped modules are the source
modules and both export paths are reproducible from the packaged prefix.