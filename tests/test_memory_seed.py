# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Archive-seed tests: turns become inspectable records, or the tool refuses."""
import unittest
from pathlib import Path

from tools.memory_seed import _terms, parse, seed

INDEX = (
    "[Jarvis Proje Planı / T2] U: bu arada mevcutsa uygulamalari engine olarak da "
    "kontrol edebilsin || A: Kesinlikle. Jarvis bilgisayardaki uygulamalari kendi "
    "işlem motorları olarak kullanabilen bir sistem olsun.\n"
    "[Jarvis Proje Planı / T6] U: sudo gerekirse dumduz sudo sifresini biz girelim "
    "modellerin bile haberi olmasin || A: Sudo şifresini hiçbir yapay zekâ modeli "
    "görmemeli; yerel model bile. Privileged Execution Gateway.\n"
    "[Gözlemevi / T1] U: ds9 da engine gibi bagli olabilsin || A: Tihulu-Jarvis "
    "Science & Research — Observatory & Data Lab.\n"
    "[bozuk satir]\n"
)


class ParseTests(unittest.TestCase):
    def records(self):
        return {r["record_id"]: r for r in parse(INDEX, "a" * 64)}

    def test_every_turn_becomes_one_record_with_its_provenance(self):
        records = self.records()
        ids = sorted(records)
        self.assertEqual(len(ids), 3)
        for identity in ids:
            self.assertRegex(identity, r"^[a-zğüşiöçı-]+-[0-9a-f]{6}/t\d+$")
        self.assertTrue(any(identity.startswith("jarvis-proje-planı-") for identity in ids))
        orbit = next(r for r in records.values() if r["source"].endswith("turn=2 sha=" + "a" * 64))
        self.assertIn("engine", orbit["terms"])
        self.assertIn("chat=Jarvis Proje Planı", orbit["source"])
        self.assertIn("sha=" + "a" * 64, orbit["source"])
        self.assertEqual(orbit["revision"], 1)
        self.assertEqual(orbit["parent_digest"], "")

    def test_the_body_carries_both_sides_bounded(self):
        for record in self.records().values():
            with self.subTest(record=record["record_id"]):
                self.assertLessEqual(len(record["body"].encode("utf-8")), 8 * 1024)
                self.assertIn("Sahibin isteği:", record["body"])
                self.assertIn("Asistan sonucu:", record["body"])

    def test_a_malformed_or_empty_index_is_refused(self):
        with self.assertRaises(SystemExit):
            parse("", "a" * 64)
        with self.assertRaises(SystemExit):
            parse("[not a turn line]\n[also not]\n", "a" * 64)
        with self.assertRaises(SystemExit):
            parse(7, "a" * 64)

    def test_terms_are_bounded_and_deduplicated(self):
        terms = _terms("orbit orbit orbit solver solver solver verified")
        self.assertEqual(terms[:3], ["orbit", "solver", "verified"])
        self.assertLessEqual(len(terms), 24)

    def test_the_seed_is_plain_data(self):
        import json
        text = json.dumps(seed(parse(INDEX, "a" * 64)), sort_keys=True)
        back = json.loads(text)
        self.assertEqual(back["kind"], "archive-memory-seed")
        self.assertEqual(len(back["records"]), 3)


class IntegrationTests(unittest.TestCase):
    def test_the_records_load_into_our_memory_unchanged(self):
        from tihulu_jarvis.project_memory import Record, cube, recall
        parsed = parse(INDEX, "a" * 64)
        records = [Record(record_id=r["record_id"], terms=tuple(r["terms"]),
                         body=r["body"], source=r["source"], revision=r["revision"],
                         parent_digest=r["parent_digest"]) for r in parsed]
        built = cube("gpt-archive", records)
        self.assertEqual(len(built.records), 3)
        found = recall(built, ["sudo"])
        self.assertEqual(len(found), 1)
        self.assertIn("/t6", found[0].record_id)

    def test_a_body_over_the_limit_is_truncated_refusing_nothing(self):
        big = "[Büyük / T1] U: %s || A: %s\n" % ("x" * 5000, "y" * 5000)
        records = parse(big, "a" * 64)
        self.assertLessEqual(len(records[0]["body"].encode("utf-8")), 8 * 1024)

class RealSeedTests(unittest.TestCase):
    """The committed archive seed loads into our memory, as stated."""

    def setUp(self):
        import json
        from tihulu_jarvis.project_memory import Record
        self.seed = json.loads(Path("experiments/project-context/archive-memory-seed.json")
                               .read_text(encoding="utf-8"))
        self.records = [Record(r["record_id"], tuple(r["terms"]), r["body"], r["source"],
                               r["revision"], r["parent_digest"]) for r in self.seed["records"]]

    def test_every_turn_of_the_archive_is_one_record(self):
        self.assertEqual(self.seed["turns"], 472)
        self.assertEqual(len(self.records), 472)

    def test_the_seed_cites_the_archive_digest_it_was_read_from(self):
        self.assertEqual(len(self.seed["archive_sha256"]), 64)
        for record in self.records[:20]:
            with self.subTest(record=record.record_id):
                self.assertIn("sha=" + self.seed["archive_sha256"], record.source)

    def test_the_cube_loads_and_recalls_the_stated_turns(self):
        from tihulu_jarvis.project_memory import cube, recall
        built = cube("gpt-archive", self.records)
        self.assertEqual(len(built.records), 472)
        sudo = recall(built, ["sudo"])
        self.assertEqual(len(sudo), 1)
        self.assertIn("/t6", sudo[0].record_id)
        citation = recall(built, ["citation"])
        self.assertTrue(citation)
