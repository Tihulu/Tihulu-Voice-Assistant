# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Citation assistant tests: local matches, deterministic formats, no invention."""
import unittest

from tihulu_jarvis.paper_citations import (
    Entry, format, insertions, proposals, scan, suggest,
)
from tihulu_jarvis.voice.m1 import Hold

SOURCE = (
    "The temperature series was measured over 39 samples with the same CSV reader.\n"
    "We find that the orbit solution matches the two independent circular oracles.\n"
    "A generic sentence about the method follows without any claim marker at all.\n"
    "The survey covers 42 deg of sky per visit.\n"
    "The coarse and fine integrations used DOP853 with relative tolerance 1e-9.\n"
)

ENTRY = Entry(key="smith2020", kind="doi", value="10.1000/example",
              title="Circular orbit verification with independent oracles",
              authors=("J. Smith", "A. Doe"), year=2020)
OTHER = Entry(key="lee2019", kind="arxiv", value="1901.00001",
             title="Unrelated galaxy photometry survey",
             authors=("K. Lee",), year=2019)


class EntryTests(unittest.TestCase):
    def test_a_well_formed_entry_passes(self):
        ENTRY.checked()
        self.assertIn("orbit", ENTRY.terms())
        self.assertIn("verification", ENTRY.terms())

    def test_malformed_entries_are_refused_by_name(self):
        cases = (
            (Entry("", "doi", "v", "t", ("A. B",), 2020), "citation_key_required"),
            (Entry("k", "web", "v", "t", ("A. B",), 2020), "citation_unknown_kind"),
            (Entry("k", "doi", "", "t", ("A. B",), 2020), "citation_value_required"),
            (Entry("k", "doi", "v", "", ("A. B",), 2020), "citation_title_required"),
            (Entry("k", "doi", "v", "t", (), 2020), "citation_authors_required"),
            (Entry("k", "doi", "v", "t", ("A. B",), "2020"), "citation_year_required"),
            (Entry("k", "doi", "v", "t", ("A. B",), 20), "citation_year_required"),
            (Entry("k%", "doi", "v", "t", ("A. B",), 2020), "citation_key_shape"),
        )
        for candidate, reason in cases:
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(Hold, reason):
                    candidate.checked()


class ScanTests(unittest.TestCase):
    def test_claim_like_sentences_are_listed_with_offsets(self):
        spots = scan(SOURCE)
        self.assertTrue(spots)
        for spot in spots:
            with self.subTest(start=spot["start"]):
                self.assertEqual(SOURCE[spot["start"]:spot["end"]], spot["sentence"])

    def test_a_numeric_claim_is_marked(self):
        spots = {spot["sentence"]: spot["matched"] for spot in scan(SOURCE)}
        # The unit-bearing sentence is a numeric claim; the marker-only ones are not.
        self.assertTrue(spots["The survey covers 42 deg of sky per visit."])
        self.assertFalse(spots["We find that the orbit solution matches the two independent circular oracles."])
        # A sentence with no marker and no unit is not a candidate at all.
        self.assertNotIn("A generic sentence about the method follows without any claim marker at all.", spots)
        self.assertNotIn("The coarse and fine integrations used DOP853 with relative tolerance 1e-9.", spots)

    def test_a_non_string_or_oversized_source_is_refused(self):
        with self.assertRaisesRegex(Hold, "citation_source_required"):
            scan(42)
        with self.assertRaisesRegex(Hold, "citation_source_too_large"):
            scan("x" * (64 * 1024 + 2))


class SuggestTests(unittest.TestCase):
    def proposals(self):
        return suggest(SOURCE, [ENTRY, OTHER])

    def test_a_local_match_is_proposed_with_its_key(self):
        found = [p for p in self.proposals()
                 if "smith2020" in p["keys"]]
        self.assertEqual(len(found), 1)
        self.assertIn("orbit solution", found[0]["sentence"])

    def test_an_unmatched_claim_is_reported_not_invented(self):
        found = [p for p in self.proposals() if not p["keys"]]
        self.assertTrue(found, "a claim with no local match must appear, empty")
        for proposal in found:
            self.assertTrue(proposal["sentence"].strip())

    def test_foreign_entries_or_lists_are_refused(self):
        for entries, reason in (("one", "citation_entries_required"),
                                (42, "citation_entries_required"),
                                ([("k", "doi")], "citation_entry_required"),
                                ([["k", "doi"]], "citation_entry_required")):
            with self.subTest(entries=type(entries).__name__):
                with self.assertRaisesRegex(Hold, reason):
                    suggest(SOURCE, entries)
        with self.assertRaisesRegex(Hold, "citation_duplicate_key"):
            suggest(SOURCE, [ENTRY, ENTRY])


class FormatTests(unittest.TestCase):
    def test_the_styles_are_deterministic_and_distinct(self):
        inline = format(ENTRY, "inline")
        plain = format(ENTRY, "plain")
        bibtex = format(ENTRY, "bibtex")
        self.assertEqual(inline, "(Smith 2020)")
        self.assertIn("Circular orbit verification", plain)
        self.assertIn("10.1000/example", bibtex)
        self.assertIn("author = {J. Smith and A. Doe}", bibtex)
        self.assertTrue(bibtex.startswith("@misc{"))
        self.assertTrue(bibtex.endswith("}"))
        for produced in (inline, plain, bibtex):
            self.assertEqual(produced, produced.strip())

    def test_an_unknown_style_or_entry_is_refused(self):
        with self.assertRaisesRegex(Hold, "citation_unknown_style"):
            format(ENTRY, "apa")
        with self.assertRaisesRegex(Hold, "citation_entry_required"):
            format("smith2020", "inline")


class BoundaryTests(unittest.TestCase):
    def test_the_assistant_has_no_network_or_model_path(self):
        from tihulu_jarvis import paper_citations
        import inspect
        text = inspect.getsource(paper_citations)
        for marker in ("urllib", "requests", "socket", "http", "subprocess"):
            self.assertNotIn(marker, text,
                             "citation work stays local: %s" % marker)
        public = {name.lower() for name in dir(paper_citations) if not name.startswith("_")}
        for forbidden in ("fetch", "search", "download", "lookup", "ask"):
            self.assertNotIn(forbidden, public,
                             "no remote lookup may appear here: %s" % forbidden)

class ProposalsTests(unittest.TestCase):
    SOURCE_TEXT = (
        "We find that the orbit solution matches the two independent circular oracles.\n"
        "The survey covers 42 deg of sky per visit.\n"
    )

    def test_a_match_comes_with_its_formatted_citation(self):
        found = proposals(self.SOURCE_TEXT, [ENTRY, OTHER])
        matched = [p for p in found if p["citations"]]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["citations"][0]["key"], "smith2020")
        self.assertEqual(matched[0]["citations"][0]["citation"], "(Smith 2020)")

    def test_the_requested_style_carries_through(self):
        found = proposals(self.SOURCE_TEXT, [ENTRY, OTHER], "plain")
        matched = [p for p in found if p["citations"]]
        self.assertIn("Circular orbit verification", matched[0]["citations"][0]["citation"])

    def test_an_unmatched_claim_stays_empty_not_invented(self):
        found = proposals(self.SOURCE_TEXT, [OTHER])
        self.assertTrue(found)
        for proposal in found:
            self.assertEqual(proposal["citations"], [])
            self.assertTrue(proposal["sentence"].strip())

    def test_an_unknown_style_is_refused(self):
        with self.assertRaisesRegex(Hold, "citation_unknown_style"):
            proposals(self.SOURCE_TEXT, [ENTRY], "apa")


class AasStyleTests(unittest.TestCase):
    def test_the_aas_reference_form_is_deterministic(self):
        self.assertEqual(format(ENTRY, "aas"),
                         "Smith, J., & Doe, A. 2020, Circular orbit verification with "
                         "independent oracles, 10.1000/example")
        single = Entry(key="k", kind="doi", value="10.1/x", title="A title",
                       authors=("J. Smith",), year=2021)
        self.assertEqual(format(single, "aas"), "Smith, J. 2021, A title, 10.1/x")

    def test_the_apj_inline_form_uses_et_al_past_two_authors(self):
        many = Entry(key="k", kind="doi", value="10.1/x", title="A title",
                     authors=("J. Smith", "A. Doe", "K. Lee"), year=2020)
        self.assertEqual(format(many, "apj-inline"), "(Smith et al. 2020)")
        self.assertEqual(format(ENTRY, "apj-inline"), "(Smith & Doe 2020)")
        lone = Entry(key="k", kind="doi", value="10.1/x", title="A title",
                     authors=("J. Smith",), year=2020)
        self.assertEqual(format(lone, "apj-inline"), "(Smith 2020)")

    def test_proposals_carry_the_aas_citation_when_asked(self):
        found = proposals("We find the orbit solution matches the two independent circular "
                          "oracles today.", [ENTRY], "aas")
        matched = [p for p in found if p["citations"]]
        self.assertIn("Smith, J., & Doe, A. 2020,", matched[0]["citations"][0]["citation"])


class InsertionTests(unittest.TestCase):
    SOURCE_TEXT = ("We find that the orbit solution matches the two independent "
                   "circular oracles.\n"
                   "The survey covers 42 deg of sky per visit.\n")

    def test_a_matched_claim_gets_its_ready_text_and_place(self):
        found = insertions(self.SOURCE_TEXT, [ENTRY, OTHER])
        self.assertEqual(len(found), 1)
        one = found[0]
        self.assertEqual(one["keys"], ["smith2020"])
        self.assertEqual(one["text"], "\\citep{smith2020}.")
        self.assertIn("circular oracles", one["anchor"])
        self.assertEqual(self.SOURCE_TEXT[one["at"] - len(one["anchor"]):one["at"]],
                         one["anchor"])
        # The proposal replaces the sentence's final period in place.
        self.assertEqual(self.SOURCE_TEXT[one["at"]], ".")
        self.assertTrue(one["text"].endswith("."))
        self.assertEqual(self.SOURCE_TEXT[one["at"] + 1:],
                         "\nThe survey covers 42 deg of sky per visit.\n")

    def test_an_unmatched_claim_proposes_nothing(self):
        self.assertEqual(insertions(self.SOURCE_TEXT, [OTHER]), [])

    def test_two_keys_join_in_one_citation(self):
        twin = Entry(key="doe2021", kind="doi", value="10.1/y",
                     title="Orbit solution circular oracles verification",
                     authors=("J. Doe",), year=2021)
        found = insertions(self.SOURCE_TEXT, [ENTRY, twin])
        self.assertEqual(found[0]["keys"], ["doe2021", "smith2020"])
        self.assertEqual(found[0]["text"], "\\citep{doe2021,smith2020}.")

    def test_a_sentence_without_a_period_cites_at_its_end(self):
        text = ("We find that the orbit solution matches the two independent "
                "circular oracles")
        found = insertions(text, [ENTRY])
        self.assertEqual(found[0]["text"], "\\citep{smith2020}")
        self.assertEqual(found[0]["at"], len(text))
