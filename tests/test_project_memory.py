# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Project-memory tests: inspectable records, correction with history, no model."""
import unittest

from tihulu_jarvis.project_memory import (
    MAX_QUERY_TERMS, correct, cube, make, recall,
)
from tihulu_jarvis.voice.m1 import Hold

ORBIT = make("orbit-solver", "The orbit solver wrote two independent oracles.",
             "src/tihulu_jarvis/orbit_engine.py blob=abc line=88 commit=85f28e7")
TEMPERATURE = make("temperature-bridge", "The temperature engine digest matched the "
                 "reduced bytes exactly.",
                 "docs/TEST_EVIDENCE.md line=1 commit=8ac3907")


class RecordTests(unittest.TestCase):
    def test_a_record_states_its_provenance_and_digest(self):
        self.assertEqual(ORBIT.revision, 1)
        self.assertEqual(ORBIT.parent_digest, "")
        self.assertEqual(len(ORBIT.digest()), 64)
        self.assertIn("commit=85f28e7", ORBIT.source)

    def test_a_correction_is_a_new_revision_whose_parent_is_the_old_digest(self):
        revised = correct(ORBIT, "The orbit solver wrote two independent circular oracles "
                                 "with a stated tolerance.",
                          "src/tihulu_jarvis/orbit_engine.py blob=def line=94 commit=91fff58")
        self.assertEqual(revised.revision, 2)
        self.assertEqual(revised.parent_digest, ORBIT.digest())

    def test_malformed_records_are_refused_by_name(self):
        for record_id, reason in (("", "memory_id_required"), (7, "memory_id_required")):
            with self.subTest(field="id", value=record_id):
                with self.assertRaisesRegex(Hold, reason):
                    make(record_id, "a body", "src")
        with self.assertRaisesRegex(Hold, "memory_body_required"):
            make("m", "  ", "src")
        with self.assertRaisesRegex(Hold, "memory_source_required"):
            make("m", "a body", "")
        with self.assertRaisesRegex(Hold, "memory_body_too_large"):
            make("m", "x" * (8 * 1024 + 2), "src")
        # An empty term set means "derive from the body", stated in the API.
        self.assertEqual(make("m", "a stated body of words", "src", terms=()).terms,
                         ("stated", "body", "words"))

    def test_a_foreign_object_is_refused(self):
        with self.assertRaisesRegex(Hold, "memory_record_required"):
            correct("orbit-solver", "a new body", "src")


class CubeTests(unittest.TestCase):
    def build(self, records=(ORBIT, TEMPERATURE)):
        return cube("project-context", list(records))

    def test_a_cube_holds_its_records_and_name(self):
        built = self.build()
        self.assertEqual(built.name, "project-context")
        self.assertEqual(len(built.records), 2)

    def test_a_correction_chain_stays_in_one_cube(self):
        revised = correct(ORBIT, "The orbit solver wrote two independent circular "
                                 "oracles with a stated tolerance.", "src line=94 commit=x")
        built = self.build((ORBIT, revised))
        self.assertEqual(len(built.records), 2)

    def test_a_repeated_revision_is_a_duplicate(self):
        with self.assertRaisesRegex(Hold, "memory_cube_duplicate_record"):
            self.build((ORBIT, ORBIT))

    def test_an_empty_or_foreign_cube_is_refused(self):
        with self.assertRaisesRegex(Hold, "memory_records_required"):
            cube("project-context", [])
        with self.assertRaisesRegex(Hold, "memory_cube_name_required"):
            cube("  ", [ORBIT])


class RecallTests(unittest.TestCase):
    def build(self):
        return cube("project-context", [ORBIT, TEMPERATURE])

    def test_a_recall_matches_terms_inside_one_named_cube(self):
        found = recall(self.build(), ["orbit"])
        self.assertEqual([record.record_id for record in found], ["orbit-solver"])
        self.assertEqual(recall(self.build(), ["temperature", "digest"])[0].record_id,
                         "temperature-bridge")

    def test_a_recall_answers_with_the_latest_revision(self):
        revised = correct(ORBIT, "The orbit solver wrote two independent circular "
                                 "oracles with a stated tolerance.", "src line=94 commit=x")
        found = recall(cube("project-context", [ORBIT, revised]), ["orbit"])
        self.assertEqual([record.revision for record in found], [2])

    def test_an_unmatched_query_returns_nothing(self):
        self.assertEqual(recall(self.build(), ["zzz"]), ())

    def test_a_query_is_bounded_and_refused_by_name(self):
        with self.assertRaisesRegex(Hold, "memory_query_required"):
            recall(self.build(), [])
        with self.assertRaisesRegex(Hold, "memory_query_required"):
            recall(self.build(), ["  "])
        with self.assertRaisesRegex(Hold, "memory_query_too_many_terms"):
            recall(self.build(), ["term"] * (MAX_QUERY_TERMS + 1))
        with self.assertRaisesRegex(Hold, "memory_cube_required"):
            recall("project-context", ["orbit"])


class BoundaryTests(unittest.TestCase):
    def test_memory_stays_local_inspectable_and_background_free(self):
        import ast
        import inspect
        from tihulu_jarvis import project_memory
        tree = ast.parse(inspect.getsource(project_memory))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        # Local, quiet, no remote and no model path: the import set is the proof.
        self.assertTrue(imported <= {"hashlib", "json", "dataclasses", "voice"},
                        "memory must stay local and quiet: %s" % sorted(imported))
        text = inspect.getsource(project_memory)
        for marker in ("urllib", "requests", "socket", "subprocess", "threading",
                       "asyncio"):
            self.assertNotIn(marker, text,
                             "memory is local and quiet: %s" % marker)
        public = {name.lower() for name in dir(project_memory) if not name.startswith("_")}
        for forbidden in ("fetch", "sync", "upload", "train", "embed"):
            self.assertNotIn(forbidden, public,
                             "no remote or model path may appear here: %s" % forbidden)