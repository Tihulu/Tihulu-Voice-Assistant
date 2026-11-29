# SPDX-License-Identifier: AGPL-3.0-only
"""Portable workspace handoff reference, not a filesystem or DB migration.

Only metadata and immutable content identifiers cross this boundary.
A live database, effective grants, secrets and private model reasoning
are never copied by this contract. Production requires durable exclusive
ownership, journaled copy/verification, crash recovery and real fs tests.
"""
from dataclasses import dataclass
from hashlib import sha256
import json

from gateway import Refused
from remote_compute import identity, digest, integer


@dataclass(frozen=True)
class Storage:
    storage_id: str
    kind: str
    root_identity: str
    server_key_digest: str | None = None

    def checked(self):
        identity(self.storage_id)
        digest(self.root_identity)
        if type(self.kind) is not str or self.kind not in (
                "local", "external", "remote_artifacts", "remote_owner"):
            raise Refused("unsupported_storage_kind")
        if self.kind.startswith("remote_"):
            digest(self.server_key_digest)
        elif self.server_key_digest is not None:
            raise Refused("unexpected_server_identity")
        return self


@dataclass(frozen=True)
class Snapshot:
    project: str
    session: str
    generation: int
    event_cursor: int
    manifest_digest: str
    byte_count: int

    def checked(self):
        identity(self.project)
        identity(self.session)
        integer(self.generation, 1, 2**63 - 2)
        integer(self.event_cursor, 0, 2**63 - 1)
        digest(self.manifest_digest)
        integer(self.byte_count, 1, 2**50)
        return self


@dataclass(frozen=True)
class Handoff:
    source: Storage
    destination: Storage
    snapshot: Snapshot

    def target(self):
        if (type(self.source) is not Storage or type(self.destination) is not Storage
                or type(self.snapshot) is not Snapshot):
            raise Refused("invalid_workspace_handoff")
        self.source.checked()
        self.destination.checked()
        self.snapshot.checked()
        if (self.source.storage_id == self.destination.storage_id
                or self.source.root_identity == self.destination.root_identity):
            raise Refused("storage_identity_conflict")
        # Remote artifact storage is not a remote SQLite owner.
        if "remote_artifacts" in (self.source.kind, self.destination.kind):
            raise Refused("artifact_store_not_session_owner")
        return sha256(json.dumps(
            {"schema": "workspace-handoff-v1", "source": vars(self.source),
             "destination": vars(self.destination), "snapshot": vars(self.snapshot)},
            sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


class HandoffTracker:
    """In-memory exclusive ownership *model*, not durable locking."""
    def __init__(self, plan):
        if type(plan) is not Handoff:
            raise Refused("invalid_workspace_handoff")
        plan.target()
        self.plan = plan
        self.state = "source_active"

    def freeze(self, *, quiesced, event_cursor):
        if (self.state != "source_active" or quiesced is not True
                or type(event_cursor) is not int
                or event_cursor != self.plan.snapshot.event_cursor):
            raise Refused("source_not_quiesced")
        self.state = "source_frozen"

    def verify_copy(self, target, destination, manifest_digest, byte_count):
        if (self.state != "source_frozen" or target != self.plan.target()
                or type(destination) is not Storage or destination != self.plan.destination
                or manifest_digest != self.plan.snapshot.manifest_digest
                or type(byte_count) is not int or byte_count != self.plan.snapshot.byte_count):
            raise Refused("workspace_copy_not_verified")
        self.state = "copy_verified"

    def commit(self, target, *, source_released):
        if (self.state != "copy_verified" or target != self.plan.target()
                or source_released is not True):
            raise Refused("workspace_owner_not_released")
        self.state = "destination_active"
        return (self.plan.snapshot.project, self.plan.snapshot.session,
                self.plan.snapshot.generation + 1, self.plan.snapshot.event_cursor,
                self.plan.destination.storage_id)

    def abort(self, *, destination_inactive):
        if (self.state not in ("source_frozen", "copy_verified")
                or destination_inactive is not True):
            raise Refused("workspace_abort_refused")
        self.state = "source_active"

    def disconnected(self):
        if self.state in ("source_frozen", "copy_verified", "destination_active"):
            self.state = "reconcile_required"
