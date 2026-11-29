# SPDX-License-Identifier: AGPL-3.0-only
"""Compatibility runner proposal only; never launches, installs or grants."""
from dataclasses import dataclass
from types import MappingProxyType
from gateway import Refused
from remote_compute import identity, digest
from market_discovery import Target

RUNNERS = MappingProxyType({
    "wine": ("windows", "https://www.winehq.org/", "compatibility"),
    "proton": ("windows", "https://github.com/ValveSoftware/Proton", "steam"),
    "bottles": ("windows", "https://usebottles.com/", "compatibility"),
    "darling": ("macos", "https://github.com/darlinghq/darling", "experimental"),
    "qemu": ("guest", "https://www.qemu.org/", "virtual_machine"),
    "libvirt": ("guest", "https://libvirt.org/", "virtual_machine"),
    "remote_mac": ("macos", None, "external_host"),
})
COMPONENTS = MappingProxyType({
    "dxvk": "https://github.com/doitsujin/dxvk",
    "vkd3d-proton": "https://github.com/HansKristian-Work/vkd3d-proton",
    "umu": "https://github.com/Open-Wine-Components/umu-launcher",
})


def pin(v):
    digest(v)
    if v == "0" * 64:
        raise Refused("missing_runner_evidence")


@dataclass(frozen=True)
class Compatibility:
    project: str
    host: str
    platform: str
    application: str
    application_revision: str
    guest: str
    runner: str
    runner_revision: str
    environment: str
    environment_digest: str
    policy: str
    license_review: str
    test_evidence: str
    operation: str

    def checked(self):
        for v in (self.project, self.host, self.platform, self.application,
                  self.environment, self.policy):
            identity(v)
        for v in (self.application_revision, self.runner_revision,
                  self.environment_digest, self.license_review, self.test_evidence):
            pin(v)
        if type(self.runner) is not str or self.runner not in RUNNERS:
            raise Refused("unknown_runner")
        if type(self.guest) is not str or self.guest not in ("windows", "macos", "linux"):
            raise Refused("unknown_guest")
        guest, _, kind = RUNNERS[self.runner]
        if guest != "guest" and guest != self.guest:
            raise Refused("guest_runner_mismatch")
        if kind in ("compatibility", "steam", "experimental") and self.platform not in (
                "linux-x64", "linux-arm64"):
            raise Refused("host_platform_hold")
        if self.runner == "darling" and self.platform != "linux-x64":
            raise Refused("darling_platform_unverified")
        if type(self.operation) is not str or self.operation not in (
                "launch", "control", "compute"):
            raise Refused("unknown_operation")
        return self


def review(request, observation, *, license_ok, smoke_passed, isolation_verified,
           adapter_verified, scientific_validation, host_entitled):
    """Exact observation, separate entitlement and adapter evidence.
    All flags are synthetic trusted observations, not permission or proof.
    """
    if type(request) is not Compatibility or type(observation) is not Compatibility:
        raise Refused("invalid_runner_review")
    request.checked()
    if observation != request:
        raise Refused("runner_scope_drift")
    flags = (license_ok, smoke_passed, isolation_verified, adapter_verified,
             scientific_validation, host_entitled)
    if any(type(f) is not bool for f in flags):
        raise Refused("invalid_runner_observation")
    if not license_ok or not host_entitled:
        return "ENTITLEMENT_HOLD"
    if not isolation_verified or not smoke_passed:
        return "COMPATIBILITY_HOLD"
    if request.operation != "launch" and not adapter_verified:
        return "ADAPTER_HOLD"
    if request.operation == "compute" and not scientific_validation:
        return "SCIENTIFIC_VALIDATION_HOLD"
    return "REVIEW_ONLY"


def runner_refresh_target(request):
    """Return metadata refresh identity, not an update of the application.

    An existing externally owned runner must still use its actual package
    manager/source; this candidate represents upstream discovery only.
    """
    if type(request) is not Compatibility:
        raise Refused("invalid_runner_review")
    request.checked()
    if request.runner == "remote_mac":
        raise Refused("external_host_not_managed_package")
    source = "github" if request.runner in ("proton", "darling") else "official"
    package = {"proton": "ValveSoftware/Proton", "darling": "darlinghq/darling"}.get(
        request.runner, request.runner)
    return Target(source, package, request.platform, request.project,
                  request.policy, request.runner_revision).checked()
