# SPDX-License-Identifier: AGPL-3.0-only
"""Unified Market inventory and maintenance proposal reference.

No scanning, package manager, filesystem, network, privilege or execution.
Inventory comes from a trusted fixture caller, not from model claims.
Existing Market/Engine Foundry and transfer policy remain authoritative.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
from gateway import Refused
from remote_compute import identity, digest, integer

KINDS = ("ai_model", "science_library", "framework", "engine", "application",
         "mcp_server", "reference_data", "developer_tool")
LOCATIONS = ("managed_local", "external", "remote", "system", "linked")


@dataclass(frozen=True)
class Package:
    package_id: str
    name: str
    kind: str
    version: str
    release_digest: str
    storage_id: str
    storage_identity: str
    location: str
    installed_bytes: int
    projects: tuple = ()
    active_jobs: int = 0

    def checked(self):
        for value in (self.package_id, self.version, self.storage_id):
            identity(value)
        if (type(self.name) is not str or not 1 <= len(self.name) <= 128
                or not self.name.isprintable()):
            raise Refused("invalid_package_name")
        if (type(self.kind) is not str or self.kind not in KINDS
                or type(self.location) is not str or self.location not in LOCATIONS):
            raise Refused("invalid_package_category")
        digest(self.release_digest)
        digest(self.storage_identity)
        integer(self.installed_bytes, 0, 2**50)
        integer(self.active_jobs, 0, 2**31 - 1)
        if (type(self.projects) is not tuple or len(self.projects) > 1024
                or any(type(p) is not str for p in self.projects)
                or len(set(self.projects)) != len(self.projects)):
            raise Refused("invalid_package_references")
        for p in self.projects:
            identity(p)
        return self


def search_inventory(packages, query="", *, kind=None, storage_id=None):
    if type(packages) is not tuple or len(packages) > 4096:
        raise Refused("invalid_market_inventory")
    if type(query) is not str or len(query) > 128 or (query and not query.isprintable()):
        raise Refused("invalid_market_query")
    if kind is not None and (type(kind) is not str or kind not in KINDS):
        raise Refused("invalid_package_category")
    if storage_id is not None:
        identity(storage_id)
    seen, results = set(), []
    for p in packages:
        if type(p) is not Package:
            raise Refused("invalid_market_package")
        p.checked()
        key = (p.package_id, p.release_digest, p.storage_id)
        if key in seen:
            raise Refused("duplicate_package_inventory")
        seen.add(key)
        if ((kind is None or p.kind == kind)
                and (storage_id is None or p.storage_id == storage_id)
                and query.casefold() in (p.name + " " + p.package_id).casefold()):
            results.append(p)
    return tuple(sorted(results, key=lambda p: (p.name.casefold(), p.package_id,
                                                p.release_digest, p.storage_id)))


@dataclass(frozen=True)
class Maintenance:
    package: Package
    operation: str
    resolution_digest: str
    destination_id: str | None = None
    destination_identity: str | None = None

    def target(self):
        if type(self.package) is not Package:
            raise Refused("invalid_market_package")
        p = self.package.checked()
        digest(self.resolution_digest)
        if type(self.operation) is not str or self.operation not in ("remove", "move"):
            raise Refused("unsupported_maintenance")
        # No deletion/relocation of externally owned or active/shared assets.
        if p.location == "linked" or p.active_jobs or p.projects:
            raise Refused("package_in_use_or_not_owned")
        if self.operation == "move":
            if p.location == "system":
                raise Refused("system_package_not_relocatable")
            identity(self.destination_id)
            digest(self.destination_identity)
            if (self.destination_id == p.storage_id
                    or self.destination_identity == p.storage_identity):
                raise Refused("destination_conflict")
        elif self.destination_id is not None or self.destination_identity is not None:
            raise Refused("unexpected_destination")
        return sha256(json.dumps(
            {"schema": "market-maintenance-v1", "package": vars(p),
             "operation": self.operation, "resolution_digest": self.resolution_digest,
             "destination_id": self.destination_id,
             "destination_identity": self.destination_identity},
            sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


@dataclass(frozen=True)
class CatalogEntry:
    """Trusted metadata projection from an existing catalog, never a download."""
    catalog_id: str
    name: str
    kind: str
    source_id: str

    def checked(self):
        identity(self.catalog_id)
        identity(self.source_id)
        if (type(self.name) is not str or not 1 <= len(self.name) <= 128
                or not self.name.isprintable()
                or type(self.kind) is not str or self.kind not in KINDS):
            raise Refused("invalid_market_catalog_entry")
        return self


def search_catalog(entries, query="", *, kind=None):
    """Search metadata supplied by the existing trusted market registries."""
    if type(entries) is not tuple or len(entries) > 16384:
        raise Refused("invalid_market_catalog")
    if type(query) is not str or len(query) > 128 or (query and not query.isprintable()):
        raise Refused("invalid_market_query")
    if kind is not None and (type(kind) is not str or kind not in KINDS):
        raise Refused("invalid_package_category")
    seen, results = set(), []
    for entry in entries:
        if type(entry) is not CatalogEntry:
            raise Refused("invalid_market_catalog_entry")
        entry.checked()
        if entry.catalog_id in seen:
            raise Refused("duplicate_market_catalog_entry")
        seen.add(entry.catalog_id)
        if ((kind is None or entry.kind == kind)
                and query.casefold() in (entry.name + " " + entry.catalog_id).casefold()):
            results.append((entry, "metadata_only"))
    return tuple(sorted(results, key=lambda pair: (pair[0].name.casefold(),
                                                    pair[0].catalog_id)))
