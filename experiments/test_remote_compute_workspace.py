# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from dataclasses import replace

from gateway import Refused
from remote_compute import ComputeProfile, Limits, ComputeProposal, JobReceipt, JobTracker
from portable_workspace import Storage, Snapshot, Handoff, HandoffTracker


class RemoteComputeTests(unittest.TestCase):
    def setUp(self):
        self.profile = ComputeProfile("cluster1", "a" * 64, "account1", "cpu")
        self.limits = Limits(2, 4, 2, 8192, 0, 3600, 2**30)
        self.p = ComputeProposal(self.profile, "project1", "session1", "attempt1",
                                 "mesa", "b" * 64, "c" * 64, "storage1", self.limits,
                                 "fortran", "fp64", "energy")
        self.r = JobReceipt(self.p.target(), "cluster1", "a" * 64, "123")

    def test_exact_remote_target_and_resource_limits(self):
        for p in (replace(self.p, profile=replace(self.profile, host_key_digest="d" * 64)),
                  replace(self.p, limits=replace(self.limits, nodes=3)),
                  replace(self.p, input_bundle_digest="e" * 64),
                  replace(self.p, storage_id="other"), replace(self.p, precision="fp32")):
            self.assertNotEqual(p.target(), self.p.target())
        for p in (replace(self.p, engine="/tmp/run"), replace(self.p, language="shell"),
                  replace(self.p, profile=replace(self.profile, scheduler="none")),
                  replace(self.p, limits=replace(self.limits, nodes=True)),
                  replace(self.p, limits=replace(self.limits, tasks_per_node=256))):
            with self.assertRaises(Refused):
                p.target()

    def test_lost_submission_never_replays_and_exact_job_can_reconcile(self):
        t = JobTracker(self.p)
        t.begin()
        t.disconnected()
        self.assertEqual(t.state, "submission_unknown")
        with self.assertRaises(Refused):
            t.begin()
        for bad in (replace(self.r, host_id="other"), replace(self.r, target="d" * 64),
                    replace(self.r, job_id="123;ls")):
            with self.assertRaises(Refused):
                t.attach(bad)
        t.attach(self.r)
        self.assertEqual(t.observe(self.r, 1, "running"), "running")
        t.disconnected()
        self.assertEqual(t.state, "reconcile_required")
        self.assertEqual(t.observe(self.r, 2, "running"), "running")

    def test_cancel_and_terminal_observations_are_exact_not_release_proof(self):
        t = JobTracker(self.p)
        t.begin()
        t.attach(self.r)
        t.observe(self.r, 1, "running")
        with self.assertRaises(Refused):
            t.observe(self.r, 2, "queued")
        t.cancel_requested()
        t.disconnected()
        with self.assertRaises(Refused):
            t.observe(self.r, 2, "queued")
        self.assertEqual(t.observe(self.r, 2, "running"), "cancel_requested")
        with self.assertRaises(Refused):
            t.observe(self.r, 2, "cancelled")
        with self.assertRaises(Refused):
            t.observe(replace(self.r, job_id="124"), 3, "cancelled")
        self.assertEqual(t.observe(self.r, 3, "cancelled"), "terminal_reported_cancelled")
        with self.assertRaises(Refused):
            t.begin()


class PortableWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.local = Storage("disk1", "local", "a" * 64)
        self.ext = Storage("disk2", "external", "b" * 64)
        self.remote = Storage("server1", "remote_owner", "c" * 64, "d" * 64)
        self.snap = Snapshot("project1", "session1", 7, 120, "e" * 64, 1024)

    def test_handoff_preserves_session_cursor_and_advances_owner_generation(self):
        for dest in (self.ext, self.remote):
            plan = Handoff(self.local, dest, self.snap)
            t = HandoffTracker(plan)
            t.freeze(quiesced=True, event_cursor=120)
            t.verify_copy(plan.target(), dest, "e" * 64, 1024)
            with self.assertRaises(Refused):
                t.commit(plan.target(), source_released=False)
            self.assertEqual(t.commit(plan.target(), source_released=True),
                             ("project1", "session1", 8, 120, dest.storage_id))
            self.assertEqual(t.state, "destination_active")
            with self.assertRaises(Refused):
                t.abort(destination_inactive=True)

    def test_external_identity_and_exact_copy_fences(self):
        for dest in (replace(self.ext, root_identity=self.local.root_identity),
                     replace(self.ext, storage_id=self.local.storage_id),
                     Storage("server2", "remote_artifacts", "f" * 64, "d" * 64)):
            with self.assertRaises(Refused):
                Handoff(self.local, dest, self.snap).target()
        plan = Handoff(self.local, self.ext, self.snap)
        t = HandoffTracker(plan)
        for q, cursor in ((False, 120), (True, 121)):
            with self.assertRaises(Refused):
                t.freeze(quiesced=q, event_cursor=cursor)
        t.freeze(quiesced=True, event_cursor=120)
        for dest, dg, size in ((replace(self.ext, root_identity="f" * 64), "e" * 64, 1024),
                               (self.ext, "f" * 64, 1024), (self.ext, "e" * 64, 1023)):
            with self.assertRaises(Refused):
                t.verify_copy(plan.target(), dest, dg, size)
        t.abort(destination_inactive=True)
        self.assertEqual(t.state, "source_active")

    def test_disconnect_refuses_blind_commit_or_rollback(self):
        plan = Handoff(self.local, self.ext, self.snap)
        t = HandoffTracker(plan)
        t.freeze(quiesced=True, event_cursor=120)
        t.verify_copy(plan.target(), self.ext, "e" * 64, 1024)
        t.disconnected()
        self.assertEqual(t.state, "reconcile_required")
        with self.assertRaises(Refused):
            t.commit(plan.target(), source_released=True)
        with self.assertRaises(Refused):
            t.abort(destination_inactive=True)
