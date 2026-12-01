# SPDX-License-Identifier: AGPL-3.0-only
"""Inspect one named image in a curated, in-memory synthetic FITS exposure."""
import hashlib
import io
import json
import math

import astropy
from astropy import units
from astropy.io import fits
import numpy as np

from science_research import propose


def finite_median(values):
    ordered = np.sort(values)
    lower = float(ordered[(len(ordered) - 1) // 2])
    upper = float(ordered[len(ordered) // 2])
    total = lower + upper
    if math.isfinite(total):
        return total / 2
    # Same-sign finite center values can overflow only when added together.
    return lower / 2 + upper / 2


def matches_extension(hdu, extension):
    if type(hdu) is not fits.ImageHDU:
        return False
    # Look at every identity card so a later copy cannot hide a match.
    header = hdu.header
    names = [card.value for card in header.cards if card.keyword == "EXTNAME"] or [hdu.name]
    versions = [card.value for card in header.cards if card.keyword == "EXTVER"] or [hdu.ver]
    name, version = extension
    if name not in names or version not in versions:
        return False
    if len(names) != 1 or len(versions) != 1:
        raise ValueError("ambiguous FITS image identity")
    if type(versions[0]) is not int:
        raise ValueError("selected FITS EXTVER must be an integer")
    return True


def inspect_exposure(source, expected_digest, extension):
    """For the fixed synthetic image recipe only. No path, URL or side effects."""
    if len(source) > 65536 or not source.startswith(b"SIMPLE  ="):
        raise ValueError("expected a small uncompressed FITS fixture")
    digest = hashlib.sha256(source).hexdigest()
    if digest != expected_digest:
        raise ValueError("source digest changed")
    if type(extension[1]) is not int:
        raise ValueError("requested FITS extension version must be an integer")
    call = propose("fits_analysis", astropy.__version__, (
        ("artifact", "synthetic-exposure"), ("digest", digest), ("output", "image-summary"),
    ))
    with fits.open(io.BytesIO(source), memmap=False, do_not_scale_image_data=True) as hdus:
        matches = [(index, hdu) for index, hdu in enumerate(hdus)
                   if matches_extension(hdu, extension)]
        if len(matches) != 1:
            raise ValueError("selected image extension is missing or ambiguous")
        index, hdu = matches[0]
        header = hdu.header
        bitpix = header["BITPIX"]
        if (header["NAXIS"] != 2 or bitpix not in (16, -32)
                or not all(1 <= header[key] <= 64 for key in ("NAXIS1", "NAXIS2"))):
            raise ValueError("expected a small 16-bit integer or 32-bit floating-point image")
        if "BUNIT" not in header or header.count("BUNIT") != 1:
            raise ValueError("expected one brightness unit on the selected image")
        unit = header["BUNIT"]
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError("selected image is missing its brightness unit")
        units.Unit(unit, format="fits", parse_strict="raise")
        for key in ("BSCALE", "BZERO", "BLANK"):
            if key in header and header.count(key) != 1:
                raise ValueError(f"ambiguous {key} on the selected image")
        scale, offset = header.get("BSCALE", 1), header.get("BZERO", 0)
        if not (math.isfinite(scale) and math.isfinite(offset)) or scale == 0:
            raise ValueError("invalid physical image scaling")
        # Mask the stored integer code before applying the FITS linear transform.
        # BLANK=0 is valid, including when a physical zero is a different pixel.
        image = hdu.data
        valid = np.isfinite(image)
        blank = header.get("BLANK")
        if "BLANK" in header:
            if bitpix != 16 or type(blank) is not int or not -32768 <= blank <= 32767:
                raise ValueError("invalid stored integer blank code")
            valid &= image != blank
        if not valid.any():
            raise ValueError("selected image contains no finite pixels")
        with np.errstate(over="raise", invalid="raise"):
            finite = image[valid].astype(np.float64) * scale + offset
        return {
            "adapter": call.adapter, "operation": call.operation,
            "astropy_version": call.version, "numpy_version": np.__version__,
            "source_sha256": digest, "evidence": "synthetic",
            "hdu_index": index, "extname": extension[0], "extver": extension[1],
            "shape_yx": list(image.shape), "unit": unit.strip(),
            "pixel_transform": {"bitpix": bitpix, "bscale": scale, "bzero": offset, "blank": blank},
            "finite_pixels": int(finite.size), "missing_pixels": int(image.size - finite.size),
            "minimum": float(finite.min()), "median": finite_median(finite),
            "maximum": float(finite.max()),
        }


if __name__ == "__main__":
    from synthetic import exposure
    source = exposure()
    print(json.dumps(inspect_exposure(source, hashlib.sha256(source).hexdigest(), ("SCI", 2)),
                     sort_keys=True, allow_nan=False))
