# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Remote-compute job tests: submission is not acceptance, uncertainty is work."""
import unittest
from dataclasses import replace

from tihulu_jarvis.hpc_job import (
    ALLOWED_NEXT, JobRecord, accept, advance, reject, submit, uncertain,
)
from tihulu_jarvis.voice.m1 import Hold

PIN = "a" * 64
OTHER_PIN = "1" * 64
PAYLOAD = "b" * 64
RESULT = "c" * 64
OTHER_RESULT = "d" * 64
STATES = ("UNCERTAIN", "ACCEPTED", "RUNNING", "COMPLETED", "CANCELLED",
          "REJECTED", "FAILED")


def fresh():
    return submit("job-1", PIN, PAYLOAD)


class SubmitTests(unittest.TestCase):
    def test_a_submission_is_recorded_as_uncertain_work(self):
        record = fresh()
        self.assertEqual(record.state, "UNCERTAIN")
        self.assertEqual(record.job_id, "job-1")
        self.assertEqual(record.payload_sha256, PAYLOAD)

    def test_identity_fields_must_be_stated_and_digests(self):
        for job_id in ("", "  ", None, 7):
            with self.subTest(field="job_id", value=job_id):
                with self.assertRaisesRegex(Hold, "hpc_job_id_required"):
                    submit(job_id, PIN, PAYLOAD)
        for pin, reason in (("", "hpc_host_pin_required"), (None, "hpc_host_pin_required"),
                            ("short", "hpc_pin_must_be_a_digest"), (OTHER_PIN[:32],
                            "hpc_pin_must_be_a_digest")):
            with self.subTest(field="host_pin", value=pin):
                with self.assertRaisesRegex(Hold, reason):
                    submit("job-1", pin, PAYLOAD)
        for payload, reason in (("", "hpc_payload_sha256_required"),
                                (None, "hpc_payload_sha256_required"),
                                ("not-a-digest", "hpc_pin_must_be_a_digest")):
            with self.subTest(field="payload", value=payload):
                with self.assertRaisesRegex(Hold, reason):
                    submit("job-1", PIN, payload)


class AcceptanceTests(unittest.TestCase):
    def test_only_an_acceptance_receipt_settles_a_submission(self):
        record = fresh()
        for acceptance_id in ("", "   ", None):
            with self.subTest(acceptance_id=acceptance_id):
                with self.assertRaisesRegex(Hold, "hpc_acceptance_id_required"):
                    accept(record, acceptance_id)
        settled = accept(record, "slurm-12345")
        self.assertEqual(settled.state, "ACCEPTED")
        self.assertEqual(settled.acceptance_id, "slurm-12345")

    def test_a_settled_submission_cannot_be_settled_again(self):
        record = accept(fresh(), "slurm-1")
        with self.assertRaisesRegex(Hold, "hpc_submission_already_settled"):
            accept(record, "slurm-2")
        rejected = reject(fresh())
        with self.assertRaisesRegex(Hold, "hpc_submission_already_settled"):
            accept(rejected, "slurm-3")

    def test_a_rejection_is_a_terminal_answer(self):
        record = reject(fresh())
        self.assertEqual(record.state, "REJECTED")


class TransitionTests(unittest.TestCase):
    def test_an_uncertain_submission_never_advances(self):
        record = fresh()
        for state in ("RUNNING", "COMPLETED", "ACCEPTED", "FAILED"):
            with self.subTest(state=state):
                with self.assertRaisesRegex(Hold, "hpc_submission_unresolved"):
                    advance(record, state)

    def test_the_lifecycle_follows_the_allowed_table(self):
        record = advance(accept(fresh(), "slurm-1"), "RUNNING")
        for state in ("RUNNING", "COMPLETED"):
            with self.subTest(from_state=record.state, state=state):
                if state in ALLOWED_NEXT[record.state]:
                    record = advance(record, state, result_sha256=OTHER_RESULT
                                     if state == "COMPLETED" else "")
                else:
                    with self.assertRaisesRegex(Hold, "hpc_illegal_transition"):
                        advance(record, state)
        self.assertEqual(record.state, "COMPLETED")

    def test_a_completion_requires_a_result_digest(self):
        running = advance(accept(fresh(), "slurm-1"), "RUNNING")
        for result in ("", "short", None):
            with self.subTest(result=result):
                with self.assertRaisesRegex(Hold, "hpc_result_digest_required"):
                    advance(running, "COMPLETED", result_sha256=result)
        done = advance(running, "COMPLETED", result_sha256=RESULT)
        self.assertEqual(done.result_sha256, RESULT)

    def test_a_terminal_state_moves_no_further(self):
        done = advance(advance(accept(fresh(), "slurm-1"), "RUNNING"),
                       "COMPLETED", result_sha256=OTHER_RESULT)
        for state in STATES:
            with self.subTest(state=state):
                with self.assertRaisesRegex(Hold, "hpc_illegal_transition"):
                    advance(done, state)

    def test_an_unknown_state_is_refused(self):
        running = advance(accept(fresh(), "slurm-1"), "RUNNING")
        with self.assertRaisesRegex(Hold, "hpc_unknown_state"):
            advance(running, "SOMEWHERE")

    def test_a_foreign_object_is_refused(self):
        with self.assertRaisesRegex(Hold, "hpc_record_required"):
            advance({"state": "RUNNING"}, "COMPLETED", result_sha256=RESULT)
        with self.assertRaisesRegex(Hold, "hpc_record_required"):
            accept("job-1", "slurm-1")


class ReconciliationTests(unittest.TestCase):
    def test_uncertain_submissions_are_listed_separately(self):
        uncertain_job = fresh()
        accepted = accept(fresh(), "slurm-2")
        done = advance(advance(accept(fresh(), "slurm-3"), "RUNNING"),
                       "COMPLETED", result_sha256=OTHER_RESULT)
        rejected = reject(fresh())
        still = uncertain([uncertain_job, accepted, done, rejected])
        self.assertEqual([record.job_id for record in still], [uncertain_job.job_id])

    def test_a_foreign_collection_is_refused(self):
        with self.assertRaisesRegex(Hold, "hpc_record_required"):
            uncertain([fresh(), "job-1"])


class RecordDataTests(unittest.TestCase):
    def test_the_record_is_bounded_plain_data_with_a_digest(self):
        record = accept(fresh(), "slurm-1")
        text = record.digest()
        self.assertEqual(len(text), 64)
        self.assertEqual(text, text.lower())
        int(text, 16)
        moved = replace(record, acceptance_id="slurm-2")
        self.assertNotEqual(moved.digest(), text)

    def test_the_module_exposes_no_transport_verb(self):
        from tihulu_jarvis import hpc_job
        public = {name.lower() for name in dir(hpc_job) if not name.startswith("_")}
        for forbidden in ("connect", "ssh", "run", "execute", "submit_remote", "fetch"):
            self.assertNotIn(forbidden, public,
                             "the contract must not transport or execute: %s" % forbidden)


OTHER_RESULT = "d" * 64
STATES = ("UNCERTAIN", "ACCEPTED", "RUNNING", "COMPLETED", "CANCELLED",
          "REJECTED", "FAILED")