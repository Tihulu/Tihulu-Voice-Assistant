# SPDX-License-Identifier: AGPL-3.0-only
"""Print the measurement one FITS image produces, for tree-vs-tree comparison.

Runs inside one interpreter that owns one copy of the package, prints a JSON
report of exactly what ``inspect_image`` answers, and exits nonzero with a
bounded reason on any failure. It never chooses a package itself: whoever
invokes it decides which tree is on ``sys.path``.

    /usr/bin/python3 -I -B tools/fits_measurement_digest.py /path/to/package/python
"""
import hashlib
import json
import struct
import sys


def header(cards):
    rows = []
    for key, value in cards:
        field = f"{value:<20}" if value.startswith("'") else f"{value:>20}"
        rows.append(f"{key:<8}= {field}".ljust(80))
    rows.append("END".ljust(80))
    return "".join(rows).encode("ascii").ljust(2880, b" ")


def exposure(*, version="2", bitpix=16, blank=-32768, unit="Jy",
             pixels=(0, 4, -32768, 8, 10, 2), offset="100"):
    """The independent byte-level fixture the source suite uses."""
    blocks = [header([("SIMPLE", "T"), ("BITPIX", "8"), ("NAXIS", "0"), ("EXTEND", "T")])]
    for ver, samples, image_unit in (("1", (1000,) * 6, "Jy"), (version, pixels, unit)):
        cards = [
            ("XTENSION", "'IMAGE   '"), ("BITPIX", str(bitpix)), ("NAXIS", "2"),
            ("NAXIS1", "3"), ("NAXIS2", "2"), ("PCOUNT", "0"), ("GCOUNT", "1"),
            ("EXTNAME", "'SCI'"), ("EXTVER", ver), ("BSCALE", "2.5"), ("BZERO", offset),
        ]
        if blank is not None:
            cards.append(("BLANK", str(blank)))
        if image_unit is not None:
            cards.append(("BUNIT", f"'{image_unit}'"))
        fmt = ">6h" if bitpix == 16 else ">6f"
        blocks.extend((header(cards), struct.pack(fmt, *samples).ljust(2880, b"\x00")))
    return b"".join(blocks)


SELECTOR = ("SCI", 2)


def report():
    """Measure the fixture inside whichever package tree this argv names."""
    from tihulu_jarvis.fits_image import inspect_image
    data = exposure()
    digest = hashlib.sha256(data).hexdigest()
    image = inspect_image(data, digest, SELECTOR)
    # Only fields inspect_image actually answers; the selector is the input.
    return {
        "source_sha256": image["source_sha256"],
        "fixture_sha256": digest,
        "operation": image["operation"],
        "evidence": image["evidence"],
        "adapter": image["adapter"],
        "unit": image["unit"],
        "extname": image["extname"],
        "extver": image["extver"],
        "hdu_index": image["hdu_index"],
        "shape_yx": list(image["shape_yx"]),
        "pixel_transform": image["pixel_transform"],
        "statistics": {key: image[key] for key in sorted(image)
                       if isinstance(image[key], (int, float))},
        "reported_keys": sorted(image),
    }


def main():
    # The caller names the tree; the tool never chooses a package itself.
    if len(sys.argv) > 1:
        sys.path.insert(0, sys.argv[1])
    try:
        payload = report()
    except Exception as exc:  # a failed measurement must stay a bounded reason
        print("fits_measurement_digest failed: %s: %s" % (type(exc).__name__, exc),
              file=sys.stderr)
        return 1
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    print(json.dumps({"digest": hashlib.sha256(body.encode()).hexdigest(),
                      "report": payload}))
    return 0


if __name__ == "__main__":
    sys.exit(main())