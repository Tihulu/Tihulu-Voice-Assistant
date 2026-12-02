# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import importlib.util
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tihulu_jarvis import files
from tihulu_jarvis.fits_image import inspect_image
from tihulu_jarvis.voice.m1 import Hold


def header(cards):
    # Independent byte-level fixture: Astropy does not write its own test oracle.
    rows = []
    for key, value in cards:
        field = f"{value:<20}" if value.startswith("'") else f"{value:>20}"
        rows.append(f"{key:<8}= {field}".ljust(80))
    rows.append("END".ljust(80))
    return "".join(rows).encode("ascii").ljust(2880, b" ")


def exposure(*, version="2", bitpix=16, blank=-32768, unit="Jy", extra=(),
             pixels=(0, 4, -32768, 8, 10, 2), offset="100"):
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
        cards.extend(extra)
        fmt = ">6h" if bitpix == 16 else ">6f"
        blocks.extend((header(cards), struct.pack(fmt, *samples).ljust(2880, b"\0")))
    return b"".join(blocks)


def measure(data, selector=("SCI", 2)):
    return inspect_image(data, hashlib.sha256(data).hexdigest(), selector)


class FitsInputTests(unittest.TestCase):
    def test_digest_and_selector_are_checked_before_loading_the_engine(self):
        data = exposure()
        with patch.dict(sys.modules, {"astropy": None}):
            with self.assertRaisesRegex(Hold, "fits_source_changed"):
                inspect_image(data, "0" * 64, ("SCI", 2))
            for selector in (("SCI", True), ("SCI", 2.0), ("SCI",), ("", 1)):
                with self.subTest(selector=selector), self.assertRaisesRegex(Hold, "fits_invalid_extension"):
                    measure(data, selector)

    def test_missing_optional_dependencies_do_not_produce_a_measurement(self):
        for module in ("astropy", "numpy"):
            with self.subTest(module=module), patch.dict(sys.modules, {module: None}):
                with self.assertRaisesRegex(Hold, "fits_engine_unavailable"):
                    measure(exposure())

    def test_paths_and_oversized_input_are_refused(self):
        for source in ("selected.fits", bytearray(exposure()), exposure()[:-1],
                       exposure().ljust(65_537, b"\0")):
            with self.assertRaisesRegex(Hold, "fits_invalid_image"):
                inspect_image(source, "", ("SCI", 2))


@unittest.skipUnless(importlib.util.find_spec("astropy") and importlib.util.find_spec("numpy"),
                     "optional FITS runtime unavailable")
class FitsMeasurementTests(unittest.TestCase):
    def test_selected_folder_bytes_produce_distinct_pixel_statistics(self):
        digest = "cc958c110843868dc5f7a0efa6a2f6ae8c4e52e3c4444e70a00934e84f89e709"
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "target.fits").write_bytes(exposure())
            listing = files.list_dir(root)
            data = files.read_reviewed_bytes(listing, listing.entries[0], checkpoint=lambda: None)
            image = inspect_image(data, digest, ("SCI", 2))
            sibling = inspect_image(data, digest, ("SCI", 1))
        self.assertEqual((image["source_sha256"], image["evidence"]), (digest, "reviewed_bytes"))
        self.assertEqual((image["hdu_index"], image["extname"], image["extver"]), (2, "SCI", 2))
        self.assertEqual((image["shape_yx"], image["finite_pixels"], image["missing_pixels"]), ([2, 3], 5, 1))
        self.assertEqual((image["minimum"], image["median"], image["maximum"], image["unit"]),
                         (100, 110, 125, "Jy"))
        self.assertEqual(image["pixel_transform"], {"bitpix": 16, "bscale": 2.5, "bzero": 100, "blank": -32768})
        self.assertEqual((sibling["hdu_index"], sibling["median"]), (1, 2600))

    def test_selector_is_unique_and_integer_typed_in_the_source(self):
        cases = [
            (exposure(), ("SCI", 3), "fits_extension_not_found"),
            (exposure(version="1"), ("SCI", 1), "fits_ambiguous_extension"),
            (exposure(extra=(("EXTNAME", "'OTHER'"),)), ("OTHER", 2), "fits_ambiguous_extension"),
            (exposure(version="2.0"), ("SCI", 2), "fits_invalid_extension"),
        ]
        for data, selector, reason in cases:
            with self.subTest(selector=selector, reason=reason), self.assertRaisesRegex(Hold, reason):
                measure(data, selector)
        self.assertEqual(measure(exposure(version="2.0"), ("SCI", 1))["median"], 2600)

    def test_masks_are_applied_before_scaling_and_even_median_stays_finite(self):
        integer = measure(exposure(blank=0, pixels=(0, -40, 4, 8, 10, 2)))
        self.assertEqual((integer["missing_pixels"], integer["minimum"], integer["median"]), (1, 0, 110))
        floating = measure(exposure(bitpix=-32, blank=None, pixels=(0, 4, float("nan"), 8, 10, 2)))
        self.assertEqual((floating["missing_pixels"], floating["median"]), (1, 110))
        self.assertEqual(measure(exposure(offset="1E+308", pixels=(0,) * 6))["median"], 1e308)

    def test_no_invented_units_calibration_or_empty_statistics(self):
        missing_unit = exposure(unit=None)
        self.assertEqual(measure(missing_unit, ("SCI", 1))["unit"], "Jy")
        with self.assertRaisesRegex(Hold, "fits_missing_unit"):
            measure(missing_unit, ("SCI", 2))
        for data in (exposure(unit=""), exposure(unit="unrecognized_unit"),
                     exposure(extra=(("BUNIT", "'K'"),)), exposure(extra=(("BSCALE", "1"),))):
            with self.assertRaisesRegex(Hold, "fits_invalid_image"):
                measure(data)
        with self.assertRaisesRegex(Hold, "fits_no_finite_pixels"):
            measure(exposure(pixels=(-32768,) * 6))
