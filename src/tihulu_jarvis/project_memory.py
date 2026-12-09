# SPDX-License-Identifier: AGPL-3.0-only
"""Project memory: one inspectable local memory, corrected in place, never silently.

The design is borrowed from the MemOS evaluation and kept to this product's
rules: a memory is a small record the owner can read, a cube is a named set
with explicit isolation, a recall is an exact term match (no embeddings, no
model), and a correction is a new revision whose parent is recorded — memory
changes with history, not by overwriting. Nothing runs in the background,
nothing leaves the machine, and every record carries the provenance of where
it came from.
"""
import hashlib
import json
from dataclasses import dataclass

from .voice.m1 import Hold

MAX_CUBES = 8
MAX_RECORDS = 512
MAX_BODY_BYTES = 8 * 1024
MAX_QUERY_TERMS = 8

_STOPWORDS = frozenset("""the a an and or of for in on to with by from as is are was were be been
this that these those it its their not no than then so such via using used between each per
both all more most other some any can could would should may might will shall what when where
which who whom how why""".split())


@dataclass(frozen=True, slots=True, repr=False)
class Record:
    """One memory: its words, its body, its provenance and its revision."""
    record_id: str
    terms: tuple[str, ...]
    body: str
    source: str          # file/blob/commit/line, as the trajectory records state it
    revision: int
    parent_digest: str  # "" for a first revision, the previous record's digest after

    def checked(self):
        if not isinstance(self.record_id, str) or not self.record_id.strip():
            raise Hold("memory_id_required")
        if not isinstance(self.terms, tuple) or not self.terms:
            raise Hold("memory_terms_required")
        if any(not isinstance(term, str) or not term.strip() for term in self.terms):
            raise Hold("memory_terms_entries")
        if not isinstance(self.body, str) or not self.body.strip():
            raise Hold("memory_body_required")
        if len(self.body.encode("utf-8")) > MAX_BODY_BYTES:
            raise Hold("memory_body_too_large")
        if not isinstance(self.source, str) or not self.source.strip():
            raise Hold("memory_source_required")
        if type(self.revision) is not int or self.revision < 1:
            raise Hold("memory_revision_required")
        if not isinstance(self.parent_digest, str):
            raise Hold("memory_parent_digest_type")

    def digest(self):
        body = json.dumps({
            "record_id": self.record_id, "terms": list(self.terms),
            "body": self.body, "source": self.source, "revision": self.revision,
            "parent_digest": self.parent_digest,
        }, sort_keys=True, ensure_ascii=True).encode("utf-8")
        return _sha256(body)


@dataclass(frozen=True, slots=True, repr=False)
class Cube:
    """A named, bounded set of records. Isolation is by name, never by search."""
    name: str
    records: tuple[Record, ...]

    def checked(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise Hold("memory_cube_name_required")
        if len(self.records) > MAX_RECORDS:
            raise Hold("memory_cube_too_many_records")
        revisions = {}
        for record in self.records:
            record.checked()
            prior = revisions.get(record.record_id)
            if prior is not None and record.revision <= prior:
                # One correction chain per id: a repeated revision is a duplicate.
                raise Hold("memory_cube_duplicate_record")
            revisions[record.record_id] = record.revision


def _sha256(body):
    return hashlib.sha256(body).hexdigest()


def _terms(words):
    found = [w for w in words if w not in _STOPWORDS and len(w) > 2]
    return tuple(dict.fromkeys(found)) or ("memory",)


def make(record_id, body, source, terms=()):
    """Create the first revision of one record from stated material."""
    if terms:
        if not isinstance(terms, (list, tuple)) or not terms:
            raise Hold("memory_terms_required")
        stated = tuple(str(t) for t in terms)
    else:
        stated = _terms(body.lower().replace(",", " ").replace(".", " ").split())
    record = Record(record_id, stated, body, source, 1, "")
    record.checked()
    return record


def correct(record, body, source):
    """Correct a record as a new revision whose parent is the old digest.

    The old revision stays; the correction records where it came from and what
    it replaces. A silent overwrite is not a correction.
    """
    if not isinstance(record, Record):
        raise Hold("memory_record_required")
    revised = Record(record.record_id, _terms(body.lower().replace(",", " ").replace(".", " ").split()),
                     body, source, record.revision + 1, record.digest())
    revised.checked()
    return revised


def cube(name, records):
    """One named cube, or this module's refusal."""
    if not isinstance(records, (list, tuple)) or not records:
        raise Hold("memory_records_required")
    built = Cube(name, tuple(records))
    built.checked()
    return built


def recall(target, terms, limit=8):
    """Exact term overlap inside one named cube. No embeddings, no model.

    The cube is named by the caller: isolation is explicit, so one project's
    memory is never searched by naming another's.
    """
    if not isinstance(target, Cube):
        raise Hold("memory_cube_required")
    if not isinstance(terms, (list, tuple)) or not terms:
        raise Hold("memory_query_required")
    if len(terms) > MAX_QUERY_TERMS:
        raise Hold("memory_query_too_many_terms")
    wanted = {str(term).lower() for term in terms if str(term).strip()}
    if not wanted:
        raise Hold("memory_query_required")
    scored = {}
    for record in target.records:
        overlap = len(wanted & {t.lower() for t in record.terms})
        if not overlap:
            continue
        prior = scored.get(record.record_id)
        # A correction chain answers with its latest revision, not its history.
        if prior is None or record.revision > prior[0]:
            scored[record.record_id] = (record.revision, -overlap, record)
    ordered = sorted(scored.values(), key=lambda item: (item[1], item[0]))
    if not ordered:
        return ()
    return tuple(item[2] for item in ordered[:max(1, limit)])