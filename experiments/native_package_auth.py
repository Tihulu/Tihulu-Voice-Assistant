# SPDX-License-Identifier: AGPL-3.0-only
"""Native system authentication boundary reference (no real authentication).

Only trusted local broker observations are modeled. There is deliberately
no password, PIN, secret, shell, command line, stdin or credential API.
The existing runtime policy and the OS authority must independently agree
before a real fixed privileged transaction can be initiated.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from gateway import Refused
from remote_compute import identity, digest, integer


@dataclass(frozen=True)
class SystemTransaction:
    transaction_id: str
    session_id: str
    generation: int
    operation: str
    package_plan_digest: str
    host_identity: str

    def target(self):
        identity(self.transaction_id)
        identity(self.session_id)
        integer(self.generation, 1, 2**63 - 1)
        if type(self.operation) is not str or self.operation not in (
                "install", "update", "remove"):
            raise Refused("unsupported_system_transaction")
        digest(self.package_plan_digest)
        digest(self.host_identity)
        return sha256(json.dumps({"schema": "system-package-transaction-v1",
                                  **vars(self)}, sort_keys=True,
                                 separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class NativeAuthObservation:
    target: str
    transaction_id: str
    provider: str
    decision: str


class NativeAuthFixture:
    """One attempt, no credential data or authorization issuance.

    Boolean approval and native observation are synthetic stand-ins for
    authenticated owner consent and verified IPC; not callable as grants
    by a real model. Final state is a fixture receipt, never root access.
    """
    def __init__(self, transaction):
        if type(transaction) is not SystemTransaction:
            raise Refused("invalid_system_transaction")
        self.target = transaction.target()
        self.transaction = transaction
        self.state = "proposal"

    def owner_review(self, target, *, accepted, actor):
        if (self.state != "proposal" or type(target) is not str
                or target != self.target or actor != "local_owner"
                or type(actor) is not str or type(accepted) is not bool):
            raise Refused("owner_review_required")
        self.state = "awaiting_native_auth" if accepted else "denied"

    def observe_native(self, observation, *, trusted_channel):
        if (self.state != "awaiting_native_auth" or trusted_channel is not True
                or type(observation) is not NativeAuthObservation):
            raise Refused("native_auth_observation_refused")
        if (any(type(v) is not str for v in vars(observation).values())
                or observation.target != self.target
                or observation.transaction_id != self.transaction.transaction_id
                or observation.provider != "os_polkit"
                or observation.decision not in (
                    "authorized", "denied", "cancelled", "unavailable")):
            self.state = "held"
            raise Refused("native_auth_mismatch")
        self.state = ("fixture_authorized" if observation.decision == "authorized"
                      else observation.decision)
        return self.state

    def consume_fixture(self, transaction, *, policy_current):
        authorized = self.state == "fixture_authorized"
        # Close the attempt before validating caller-supplied fields, including
        # invalid transaction objects that raise during canonicalization.
        self.state = "held"
        if (not authorized or type(transaction) is not SystemTransaction
                or transaction.target() != self.target or policy_current is not True):
            raise Refused("native_transaction_not_permitted")
        self.state = "consumed"
        return ("SIMULATED_ONLY", self.target)

    def revoke(self):
        self.state = "held"
