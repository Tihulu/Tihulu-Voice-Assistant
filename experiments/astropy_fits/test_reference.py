# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import unittest

from reference import inspect_exposure
from synthetic import exposure


def inspect(source, extension=("SCI", 2)):
    return inspect_exposure(source, hashlib.sha256(source).hexdigest(), extension)


class FitsReferenceTests(unittest.TestCase):
    def test_selected_image_physical_values(self):
        image = inspect(exposure())
        self.assertEqual((image["adapter"], image["operation"]), ("astropy", "inspect_fits"))
        self.assertEqual((image["hdu_index"], image["extname"], image["extver"]), (2, "SCI", 2))
        self.assertEqual(image["shape_yx"], [2, 3])
        self.assertEqual((image["finite_pixels"], image["missing_pixels"]), (5, 1))
        self.assertEqual((image["minimum"], image["median"], image["maximum"], image["unit"]),
                         (100, 110, 125, "Jy"))
        self.assertEqual(inspect(exposure(), ("SCI", 1))["median"], 2600)
        self.assertEqual(image["source_sha256"], hashlib.sha256(exposure()).hexdigest())

    def test_ambiguous_extension_identity_cards(self):
        for key, value in (("EXTNAME", "'OTHER'"), ("EXTVER", "99")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "ambiguous"):
                inspect(exposure(extra_cards=((key, value),)))

        # The requested name occurs only in a later card of the second image.
        with self.assertRaisesRegex(ValueError, "ambiguous FITS image identity"):
            inspect(exposure(extra_cards=(("EXTNAME", "'OTHER'"),)), ("OTHER", 2))

    def test_requested_version_must_be_an_integer(self):
        for version in (True, 2.0):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "must be an integer"):
                inspect(exposure(), ("SCI", version))

    def test_equal_valued_noninteger_version_card_is_refused(self):
        source = exposure(version="2.0")
        with self.assertRaisesRegex(ValueError, "EXTVER must be an integer"):
            inspect(source, ("SCI", 2))
        # The unambiguous sibling still yields its own measured value.
        self.assertEqual(inspect(source, ("SCI", 1))["median"], 2600)

    def test_receipt_records_pixel_transform_and_mask(self):
        integer = inspect(exposure(blank=0, pixels=(0, -40, 4, 8, 10, 2)))
        self.assertEqual(integer["pixel_transform"], {
            "bitpix": 16, "bscale": 2.5, "bzero": 100, "blank": 0,
        })
        floating = inspect(exposure(bitpix=-32, blank=None))
        self.assertEqual(floating["pixel_transform"], {
            "bitpix": -32, "bscale": 2.5, "bzero": 100, "blank": None,
        })

    def test_changed_bytes_and_wrong_extension(self):
        with self.assertRaisesRegex(ValueError, "digest changed"):
            inspect_exposure(exposure(pixels=(0,) * 6), hashlib.sha256(exposure()).hexdigest(),
                             ("SCI", 2))
        for source, target in [(exposure(), ("SCI", 3)), (exposure(version=1), ("SCI", 1))]:
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "missing or ambiguous"):
                inspect(source, target)

    def test_zero_integer_blank_and_physical_zero(self):
        image = inspect(exposure(blank=0, pixels=(0, -40, 4, 8, 10, 2)))
        self.assertEqual((image["missing_pixels"], image["minimum"], image["median"]), (1, 0, 110))

    def test_float_nan(self):
        image = inspect(exposure(bitpix=-32, blank=None, pixels=(0, 4, float("nan"), 8, 10, 2)))
        self.assertEqual((image["missing_pixels"], image["median"]), (1, 110))
        with self.assertRaisesRegex(ValueError, "no finite pixels"):
            inspect(exposure(bitpix=-32, blank=None, pixels=(float("nan"),) * 6))

    def test_large_finite_median_and_ambiguous_calibration(self):
        image = inspect(exposure(offset="1E+308", pixels=(0,) * 6))
        self.assertEqual((image["minimum"], image["median"], image["maximum"]),
                         (1e308, 1e308, 1e308))
        for key in ("BSCALE", "BZERO", "BLANK"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "ambiguous " + key):
                inspect(exposure(extra_cards=((key, "1"),)))

    def test_no_invented_units_or_missing_pixel_statistic(self):
        with self.assertRaisesRegex(ValueError, "brightness unit"):
            inspect(exposure(unit=None))
        with self.assertRaisesRegex(ValueError, "brightness unit"):
            inspect(exposure(second_unit="K"))
        with self.assertRaises(ValueError):
            inspect(exposure(unit="unrecognized_unit"))
        with self.assertRaisesRegex(ValueError, "no finite pixels"):
            inspect(exposure(pixels=(-32768,) * 6))


if __name__ == "__main__":
    unittest.main()
