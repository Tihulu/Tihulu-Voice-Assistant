# SPDX-License-Identifier: AGPL-3.0-only
import hashlib
import json
import unittest

from tihulu_jarvis import analysis_export, local_actions
from tihulu_jarvis.analysis_controller import OrbitArtifact
from tihulu_jarvis.orbit_engine import OrbitSample, OrbitSolution
from tihulu_jarvis.orbit_model import SolverSettings, parse_model
from tihulu_jarvis.orbit_record import PayloadChecksumMismatch, read_saved_orbit
from tihulu_jarvis.voice.m1 import Hold


class SavedOrbitTests(unittest.TestCase):
    def setUp(self):
        source = (b'{"model":"fixed-central-mass","frame":"central-inertial-xy","units":"normalized",'
                  b'"mu":1,"epoch":0,"end_time":256,"states":[[1,0,0,1],[4,0,0,0.5]]}')
        model = parse_model(source)
        states = tuple(tuple(map(float, s)) for s in model.states)
        samples = tuple(OrbitSample(float(t), states) for t in range(257))
        sol = OrbitSolution(model, SolverSettings(), "1.11.4", "1.26.4", (123, 456), 1e-10, samples)
        self.artifact = OrbitArtifact("1" * 32, "2" * 32, sol)
        self.data = analysis_export.encode(self.artifact, "orbit")

    def test_digest_covers_exact_file_but_payload_digest_covers_canonical_data(self):
        digest = hashlib.sha256(self.data).hexdigest()
        opened = read_saved_orbit(self.data, digest)
        self.assertEqual(opened.solution, self.artifact.solution)
        self.assertEqual((opened.artifact_id, opened.job_id), (self.artifact.id, self.artifact.task_id))
        another = self.data + b" "
        self.assertEqual(read_saved_orbit(another).solution, opened.solution)
        with self.assertRaisesRegex(Hold, "orbit_file_digest_mismatch"):
            read_saved_orbit(another, digest)

    def test_recomputed_checksum_cannot_bypass_v1_semantics(self):
        for path, replacement in (
                (("schema",), "v2"), (("source_sha256",), "invalid"), (("artifact_id",), "unbounded name"),
                (("runtime", "producer"), "unknown"), (("runtime", "scipy"), "fake\nversion"),
                (("solver", "samples_per_grid"), 257.0), (("rhs_evaluations", "coarse"), True),
                (("rhs_evaluations", "fine"), 20001), (("max_position_difference",), 1.0),
                (("inputs", "mu"), "-1"), (("inputs", "units"), "SI"), (("inputs", "epoch"), "1"),
                (("samples", 0, 1, 0), 9), (("samples", 100, 0), 99), (("samples", -1, 0), 258),
                (("samples", 10, 2), [4, 0]), (("samples", 10, 2, 0), True),
                (("samples", 1, 1, 0), "0"), (("samples", 1, 1, 2), 2**53 + 1), (("samples",), [])):
            doc = json.loads(self.data)
            node = doc["payload"]
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = replacement
            canonical = json.dumps(doc["payload"], sort_keys=True, separators=(",", ":")).encode()
            doc["payload_sha256"] = hashlib.sha256(canonical).hexdigest()
            with self.subTest(path=path), self.assertRaisesRegex(Hold, "orbit_invalid_record"):
                read_saved_orbit(json.dumps(doc).encode())

    def test_matched_file_can_have_an_inconsistent_payload(self):
        edited = self.data.replace(b'"1.11.4"', b'"1.11.5"')
        self.assertNotEqual(edited, self.data)
        with self.assertRaises(PayloadChecksumMismatch):
            read_saved_orbit(edited, hashlib.sha256(edited).hexdigest())
        with self.assertRaisesRegex(Hold, "orbit_file_digest_mismatch"):
            read_saved_orbit(edited, hashlib.sha256(self.data).hexdigest())
        doc = json.loads(edited)
        doc["payload_sha256"] = None
        with self.assertRaisesRegex(Hold, "orbit_invalid_record") as invalid:
            read_saved_orbit(json.dumps(doc).encode())
        self.assertNotIsInstance(invalid.exception, PayloadChecksumMismatch)

    def test_truncation_duplicate_keys_nonfinite_and_bad_checksum(self):
        for raw in (self.data[:-40], self.data.replace(b'"payload":', b'"payload":null,"payload":'),
                    self.data.replace(b"1e-10", b"NaN"), self.data.replace(b"1e-10", b"1e-9999"),
                    self.data.replace(b'"1.11.4"', b'"1.11.5"'), self.data + b" " * 65536):
            with self.assertRaisesRegex(Hold, "orbit_invalid_record"):
                read_saved_orbit(raw)

    def test_local_command_with_or_without_separate_checksum(self):
        for command in local_actions.COMMANDS["reopen_orbit_result"]:
            self.assertEqual(local_actions.direct(command), local_actions.ReopenOrbitRequest(None))
            self.assertEqual(local_actions.direct(command + " SHA-256: " + "A" * 64),
                             local_actions.ReopenOrbitRequest("a" * 64))
            self.assertEqual(local_actions.direct(command + " SHA-256: bad"), local_actions.ReopenOrbitRequest("bad"))
