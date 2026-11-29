# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only Market discovery evidence, no network or install authority."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from gateway import Refused
from remote_compute import digest, identity, integer

SOURCES = frozenset(("github", "gitlab", "huggingface", "pypi", "conda",
                     "crates", "npm", "apt", "flatpak", "homebrew", "winget",
                     "mcp", "ctan", "official"))
MAX_BODY = 2 * 1024 * 1024
MAX_AGE = 86400
_PACKAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,191}\Z")


def package_key(value):
    if (type(value) is not str or not _PACKAGE.fullmatch(value)
            or any(part in ("", ".", "..") for part in value.split("/"))):
        raise Refused("invalid_package_key")
    return value


def pin(value):
    digest(value)
    if value == "0" * 64:
        raise Refused("missing_metadata_evidence")


def normalize_pypi(value):
    package_key(value)
    if "/" in value:
        raise Refused("invalid_pypi_name")
    return re.sub(r"[-_.]+", "-", value).lower()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refused("duplicate_metadata_key")
        result[key] = value
    return result


@dataclass(frozen=True)
class Metadata:
    source: str
    package: str
    version: str
    evidence_digest: str
    checked_at: int
    file_count: int
    available_files: int


def parse_pypi_project(body, requested, checked_at):
    """Parse already-received project metadata. NOT a verified resolver.

    'info.version' is a reported release, not a compatible update decision.
    No URLs from response are followed; no version ordering inferred.
    """
    requested = normalize_pypi(requested)
    integer(checked_at, 0, 2**53 - 1)
    if type(body) is not bytes or not 1 <= len(body) <= MAX_BODY:
        raise Refused("metadata_size")
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(
                              Refused("invalid_json_constant")))
    except (ValueError, UnicodeError, RecursionError):
        raise Refused("invalid_registry_json") from None
    if type(data) is not dict or type(data.get("info")) is not dict:
        raise Refused("invalid_project_metadata")
    info = data["info"]
    if normalize_pypi(info.get("name")) != requested:
        raise Refused("foreign_project_metadata")
    version = info.get("version")
    identity(version)
    files = data.get("urls")
    if type(files) is not list or len(files) > 512:
        raise Refused("invalid_release_files")
    available = 0
    names = set()
    for f in files:
        if type(f) is not dict or type(f.get("yanked")) is not bool:
            raise Refused("invalid_file_metadata")
        name = f.get("filename")
        if (type(name) is not str or not 1 <= len(name) <= 255
                or "/" in name or "\\" in name or name in names):
            raise Refused("invalid_file_name")
        names.add(name)
        if not f["yanked"]:
            if type(f.get("digests")) is not dict:
                raise Refused("missing_file_digest")
            pin(f["digests"].get("sha256"))
            available += 1
    return Metadata("pypi", requested, version, sha256(body).hexdigest(),
                    checked_at, len(files), available)


@dataclass(frozen=True)
class Target:
    source: str
    package: str
    platform: str
    project: str
    policy: str
    installed_revision: str | None

    def checked(self):
        if type(self.source) is not str or self.source not in SOURCES:
            raise Refused("unknown_registry")
        package_key(self.package)
        for field in (self.platform, self.project, self.policy):
            identity(field)
        if self.installed_revision is not None:
            pin(self.installed_revision)
        return self


@dataclass(frozen=True)
class Resolution:
    target: Target
    candidate_revision: str
    version: str
    metadata_digest: str
    comparison_digest: str
    checked_at: int
    coverage: str
    channel: str
    relation: str
    license_state: str
    compatibility: str
    withdrawn: bool
    security: str


def recommendation(target, result, now, *, allow_preview=False):
    """Return review-only status; trusted resolver must supply observations.

    No lexicographic/version/date comparison; ecosystem resolver owns it.
    A recommendation never installs or approves a transaction.
    """
    if type(target) is not Target or type(result) is not Resolution:
        raise Refused("invalid_update_evidence")
    target.checked()
    if type(result.target) is not Target or result.target != target:
        raise Refused("update_scope_drift")
    for value in (result.candidate_revision, result.metadata_digest,
                  result.comparison_digest):
        pin(value)
    identity(result.version)
    integer(now, 0, 2**53 - 1)
    integer(result.checked_at, 0, 2**53 - 1)
    if type(allow_preview) is not bool or type(result.withdrawn) is not bool:
        raise Refused("invalid_update_flags")
    for value, allowed in (
            (result.coverage, ("complete", "partial", "offline", "failed")),
            (result.channel, ("stable", "preview", "unknown")),
            (result.relation, ("newer", "same", "older", "incomparable", "uninstalled")),
            (result.license_state, ("reviewed", "changed", "unknown", "restricted")),
            (result.compatibility, ("compatible", "incompatible", "unknown")),
            (result.security, ("clear", "advisory", "unknown"))):
        if type(value) is not str or value not in allowed:
            raise Refused("invalid_update_state")
    if result.checked_at > now:
        raise Refused("future_metadata")
    if result.coverage != "complete" or now - result.checked_at > MAX_AGE:
        return "REFRESH_REQUIRED"
    if result.withdrawn:
        return "WITHDRAWN_HOLD"
    if result.license_state != "reviewed":
        return "LICENSE_REVIEW_HOLD"
    if result.security != "clear":
        return "SECURITY_REVIEW_HOLD"
    if result.compatibility != "compatible":
        return "COMPATIBILITY_HOLD"
    if result.channel == "unknown" or (result.channel == "preview" and not allow_preview):
        return "CHANNEL_HOLD"
    installed = target.installed_revision
    if installed is None:
        if result.relation != "uninstalled":
            raise Refused("inconsistent_version_relation")
        return "DISCOVERY_REVIEW_ONLY"
    if result.relation == "uninstalled":
        raise Refused("inconsistent_version_relation")
    if result.candidate_revision == installed:
        if result.relation != "same":
            raise Refused("inconsistent_version_relation")
        return "CURRENT_FOR_CHECKED_SOURCE"
    if result.relation == "same":
        return "REVISION_CHANGED_REVIEW"
    if result.relation == "newer":
        return "UPDATE_REVIEW_ONLY"
    return "NO_AUTOMATIC_RECOMMENDATION"
