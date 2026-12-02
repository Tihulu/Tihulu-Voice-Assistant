# SPDX-License-Identifier: AGPL-3.0-only
"""Descriptive pixel statistics for one reviewed image in a small FITS snapshot."""
import hashlib
import io
import math

from .files import MAX_REVIEWED_BYTES
from .voice.m1 import Hold


def _matches_extension(hdu, name, version):
    # Inspect all identity cards: a later duplicate can also match the selector.
    names = [c.value for c in hdu.header.cards if c.keyword == "EXTNAME"] or [hdu.name]
    versions = [c.value for c in hdu.header.cards if c.keyword == "EXTVER"] or [hdu.ver]
    if name not in names or version not in versions:
        return False
    if len(names) != 1 or len(versions) != 1:
        raise Hold("fits_ambiguous_extension")
    if type(versions[0]) is not int:
        raise Hold("fits_invalid_extension")
    return True


def _pixel_summary(hdu, units, np):
    header = hdu.header
    for key in ("BITPIX", "NAXIS", "NAXIS1", "NAXIS2"):
        if key not in header or header.count(key) != 1:
            raise Hold("fits_invalid_image")
    bitpix = header["BITPIX"]
    if header["NAXIS"] != 2 or bitpix not in (16, -32):
        raise Hold("fits_unsupported_image")
    width, height = header["NAXIS1"], header["NAXIS2"]
    if not all(type(n) is int and 1 <= n <= 64 for n in (width, height)):
        raise Hold("fits_unsupported_image")
    if "BUNIT" not in header:
        raise Hold("fits_missing_unit")
    unit = header["BUNIT"]
    if header.count("BUNIT") != 1 or not isinstance(unit, str) or not unit.strip():
        raise Hold("fits_invalid_image")
    units.Unit(unit, format="fits", parse_strict="raise")
    for key in ("BSCALE", "BZERO", "BLANK"):
        if key in header and header.count(key) != 1:
            raise Hold("fits_invalid_image")
    scale, offset = header.get("BSCALE", 1), header.get("BZERO", 0)
    if (not all(type(v) in (int, float) and math.isfinite(v) for v in (scale, offset))
            or scale == 0):
        raise Hold("fits_invalid_image")
    blank = header.get("BLANK")
    if "BLANK" in header and (
            bitpix != 16 or type(blank) is not int or not -32768 <= blank <= 32767):
        raise Hold("fits_invalid_image")

    image = hdu.data
    if image is None or image.shape != (height, width):
        raise Hold("fits_invalid_image")
    valid = np.isfinite(image)
    if blank is not None:
        valid &= image != blank  # BLANK is in stored coordinates, before scaling.
    if not valid.any():
        raise Hold("fits_no_finite_pixels")
    with np.errstate(over="raise", invalid="raise"):
        values = image[valid].astype(np.float64) * scale + offset
    values.sort()
    lower = float(values[(values.size - 1) // 2])
    upper = float(values[values.size // 2])
    total = lower + upper
    median = total / 2 if math.isfinite(total) else lower / 2 + upper / 2
    return {
        "shape_yx": [height, width], "unit": unit.strip(),
        "pixel_transform": {"bitpix": bitpix, "bscale": scale, "bzero": offset, "blank": blank},
        "finite_pixels": int(values.size), "missing_pixels": int(image.size - values.size),
        "minimum": float(values[0]), "median": median, "maximum": float(values[-1]),
    }


def inspect_image(source: bytes, expected_digest: str, extension: tuple[str, int]) -> dict:
    """Measure approved bytes and an exact (EXTNAME, EXTVER); never opens a path."""
    if (type(source) is not bytes or len(source) > MAX_REVIEWED_BYTES
            or len(source) % 2880 or not source.startswith(b"SIMPLE  =")):
        raise Hold("fits_invalid_image")
    digest = hashlib.sha256(source).hexdigest()
    if type(expected_digest) is not str or digest != expected_digest:
        raise Hold("fits_source_changed")
    if (not isinstance(extension, tuple) or len(extension) != 2
            or not isinstance(extension[0], str) or not extension[0].strip()
            or type(extension[1]) is not int):
        raise Hold("fits_invalid_extension")
    name, version = extension

    # The application can start without the optional scientific runtime.
    try:
        import numpy as np
        import astropy
        from astropy import units
        from astropy.io import fits
        from astropy.io.fits.verify import VerifyError
    except (ImportError, OSError):
        raise Hold("fits_engine_unavailable") from None

    try:
        with fits.open(io.BytesIO(source), memmap=False, do_not_scale_image_data=True) as hdus:
            matches = [(index, hdu) for index, hdu in enumerate(hdus)
                       if type(hdu) is fits.ImageHDU and _matches_extension(hdu, name, version)]
            if not matches:
                raise Hold("fits_extension_not_found")
            if len(matches) != 1:
                raise Hold("fits_ambiguous_extension")
            index, hdu = matches[0]
            location = hdu.fileinfo()
            if location["datLoc"] + location["datSpan"] > len(source):
                raise Hold("fits_invalid_image")
            hdu.verify("exception")
            summary = _pixel_summary(hdu, units, np)
    except (OSError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, VerifyError):
        raise Hold("fits_invalid_image") from None

    return {
        "adapter": "astropy", "operation": "inspect_fits", "evidence": "reviewed_bytes",
        "astropy_version": astropy.__version__, "numpy_version": np.__version__,
        "source_sha256": digest, "hdu_index": index, "extname": name, "extver": version,
        **summary,
    }
