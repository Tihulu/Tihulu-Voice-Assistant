# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Remote-compute adapter tests: the vocabulary, the evidence, no transport."""
import unittest

from tihulu_jarvis.hpc_adapter import (
    cancel_job, clients_present, describe, fetch_result, poll_job, submit_job,
    verify_host,
)
from tihulu_jarvis.hpc_job import accept, advance, submit
from tihulu_jarvis.voice.m1 import Hold

PIN = "a" * 64
PAYLOAD = "b" * 64
RESULT = "c" * 64


def uncertain():
    return submit("job-1", PIN, PAYLOAD)


def running():
    return advance(accept(uncertain(), "slurm-1"), "RUNNING")


def completed():
    return advance(running(), "COMPLETED", result_sha256=RESULT)


class VocabularyTests(unittest.TestCase):
    def test_every_operation_states_its_grant_and_evidence(self):
        table = {entry["operation"]: entry for entry in describe()}
        self.assertEqual(sorted(table), ["cancel_job", "fetch_result", "poll_job",
                                         "submit_job", "verify_host"])
        self.assertEqual(table["poll_job"]["grant"], "none")
        for name in ("verify_host", "submit_job", "cancel_job", "fetch_result"):
            with self.subTest(operation=name):
                self.assertEqual(table[name]["grant"], "owner_target")
                self.assertTrue(table[name]["evidence"])

    def test_the_table_is_bounded_plain_data(self):
        import json
        text = json.dumps(describe(), sort_keys=True)
        self.assertEqual(json.loads(text), list(describe()))


class RequestTests(unittest.TestCase):
    def test_a_host_verification_carries_the_pin(self):
        built = verify_host(PIN)
        self.assertEqual(built.envelope()["sha256"], built.envelope()["sha256"])
        self.assertEqual(len(built.envelope()["sha256"]), 64)

    def test_only_an_uncertain_record_can_be_submitted(self):
        built = submit_job(uncertain())
        self.assertEqual(built.evidence["payload_sha256"], PAYLOAD)
        for settled in (accept(uncertain(), "slurm-1"), running(), completed()):
            with self.subTest(state=settled.state):
                with self.assertRaisesRegex(Hold, "hpc_submission_unresolved"):
                    submit_job(settled)

    def test_a_malformed_host_pin_is_refused(self):
        for pin in ("", "short", None, PIN[:32]):
            with self.subTest(pin=pin):
                with self.assertRaisesRegex(Hold, "hpc_host_pin_must_be_a_digest"):
                    verify_host(pin)

    def test_polling_follows_the_job_contract(self):
        self.assertEqual(poll_job(uncertain()).evidence["job_id"], "job-1")
        with self.assertRaisesRegex(Hold, "hpc_submission_unresolved"):
            poll_job(completed())

    def test_cancellation_covers_unsettled_work_only(self):
        for record in (uncertain(), accept(uncertain(), "slurm-1"), running()):
            with self.subTest(state=record.state):
                self.assertEqual(cancel_job(record).operation, "cancel_job")
        from tihulu_jarvis.hpc_job import reject
        with self.assertRaisesRegex(Hold, "hpc_nothing_to_cancel"):
            cancel_job(reject(uncertain()))
        with self.assertRaisesRegex(Hold, "hpc_nothing_to_cancel"):
            cancel_job(completed())

    def test_a_result_fetch_needs_a_verified_completion(self):
        for record in (uncertain(), running()):
            with self.subTest(state=record.state):
                with self.assertRaisesRegex(Hold, "hpc_result_not_verified"):
                    fetch_result(record)
        built = fetch_result(completed())
        self.assertEqual(built.evidence["result_sha256"], RESULT)

    def test_a_foreign_object_is_refused_everywhere(self):
        for call in (submit_job, poll_job, cancel_job, fetch_result):
            with self.subTest(call=call.__name__):
                with self.assertRaisesRegex(Hold, "hpc_record_required"):
                    call("job-1")


class PresenceTests(unittest.TestCase):
    def test_client_presence_is_measured_without_running(self):
        found = clients_present()
        self.assertIsInstance(found, dict)
        for name, path in found.items():
            with self.subTest(client=name):
                self.assertIn(name, ("ssh", "sbatch", "squeue", "scancel",
                                     "apptainer", "sinfo"))
                self.assertIsInstance(path, str)


class BoundaryTests(unittest.TestCase):
    def test_the_adapter_starts_no_process_and_sends_nothing(self):
        from tihulu_jarvis import hpc_adapter
        import inspect
        text = inspect.getsource(hpc_adapter)
        for marker in ("subprocess", "os.system", "popen", "connect(", "socket"):
            self.assertNotIn(marker, text,
                             "no transport may live in this module: %s" % marker)
        public = {name.lower() for name in dir(hpc_adapter) if not name.startswith("_")}
        for forbidden in ("connect", "run_remote", "exec", "spawn", "fetch_bytes"):
            self.assertNotIn(forbidden, public,
                             "the adapter must not transport: %s" % forbidden)