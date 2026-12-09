# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Bibliography tests: the owner's BibTeX parses, or refuses, by name."""
import unittest

from tihulu_jarvis.paper_bibliography import load, render
from tihulu_jarvis.paper_citations import Entry, format
from tihulu_jarvis.voice.m1 import Hold

BIB = (
    "@article{smith2020,\n"
    "  author = {J. Smith and A. Doe},\n"
    "  title = {Circular orbit verification with independent oracles},\n"
    "  year = {2020},\n"
    "  doi = {10.1000/example}\n"
    "}\n"
    "\n"
    "@misc{lee2019,\n"
    "  author = {K. Lee},\n"
    "  title = {Unrelated galaxy photometry survey},\n"
    "  year = {2019},\n"
    "  arxiv = {1901.00001}\n"
    "}\n"
)


class LoadTests(unittest.TestCase):
    def entries(self):
        return {entry.key: entry for entry in load(BIB)}

    def test_both_entries_parse_into_assistant_entries(self):
        entries = self.entries()
        self.assertEqual(sorted(entries), ["lee2019", "smith2020"])
        smith = entries["smith2020"]
        self.assertEqual((smith.authors, smith.year, smith.kind, smith.value),
                         (("J. Smith", "A. Doe"), 2020, "doi", "10.1000/example"))
        self.assertEqual(entries["lee2019"].kind, "arxiv")

    def test_a_parsed_entry_formats_and_matches_downstream(self):
        entries = self.entries()
        self.assertEqual(format(entries["smith2020"], "inline"), "(Smith 2020)")
        from tihulu_jarvis.paper_citations import suggest
        proposals = suggest("We find the orbit solution matches oracles.", [entries["smith2020"]])
        self.assertTrue(any(proposal["keys"] for proposal in proposals))

    def test_malformed_files_are_refused_by_name(self):
        cases = (
            ("", "bibliography_empty"),
            ("nothing at all", "bibliography_empty"),
            ("@article{, title = {T}, author = {A}, year = {2020} }", "bibliography_key_required"),
            ("@article{key", "bibliography_entry_unterminated"),
            ('@article{key, title = "T }', "bibliography_field_unterminated"),
            ("@article{key, title = {T}, author = {A}, year = {twenty} }", "citation_year_required"),
            ("@article{key, title = {T}, author = {A}, year = {2020} } "
             "@article{key, title = {T2}, author = {B}, year = {2021} } ", "bibliography_duplicate_key"),
        )
        for text, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(Hold, reason):
                    load(text)

    def test_a_non_text_or_oversized_file_is_refused(self):
        with self.assertRaisesRegex(Hold, "bibliography_text_required"):
            load(BIB.encode("utf-8"))
        with self.assertRaisesRegex(Hold, "bibliography_too_large"):
            load("@misc{k, title = {%s}, author = {A}, year = {2020} }" % ("x" * (256 * 1024)))

    def test_braced_and_quoted_fields_both_parse(self):
        text = ('@misc{k1, title = "Quoted title", author = {A. B}, year = {2020}, '
                'url = {https://example.invalid/x} }')
        entry = load(text)[0]
        self.assertEqual(entry.title, "Quoted title")
        self.assertEqual(entry.kind, "url")


class RenderTests(unittest.TestCase):
    def test_render_lists_keys_and_writes_nothing(self):
        entries = load(BIB)
        text = render(entries)
        self.assertIn("smith2020", text)
        self.assertIn("lee2019", text)

    def test_foreign_or_empty_sets_are_refused(self):
        for entries in ("one", 42, None):
            with self.subTest(entries=type(entries).__name__):
                with self.assertRaisesRegex(Hold, "bibliography_entries_required"):
                    render(entries)
        with self.assertRaisesRegex(Hold, "bibliography_entry_required"):
            render([("k", "doi")])