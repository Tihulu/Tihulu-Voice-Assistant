# SPDX-License-Identifier: AGPL-3.0-only
"""Citation assistant: find where a citation belongs, format what you own.

This works on local material only. It scans the manuscript for claim-like
sentences, matches them against the owner's own bibliography, and formats the
matched entries in the requested style. It never searches the network, never
asks a model, and never invents a source: a claim with no local match is
reported as unmatched, and the owner places every citation by hand.
"""
import re
from dataclasses import dataclass

from .voice.m1 import Hold

MAX_SOURCE_BYTES = 64 * 1024
MAX_ENTRIES = 512
MAX_SPOTS = 200
STYLES = ("inline", "plain", "bibtex", "aas", "apj-inline")
KINDS = ("bibcode", "doi", "arxiv", "url", "manual")

# Words that mark a sentence making a claim that usually carries a citation.
CLAIM_MARKERS = (
    "show", "shows", "showed", "found", "find", "measured", "report",
    "consistent", "disagree", "predict", "assuming", "according", "cited",
)
# A numeric claim with a unit is a citation-bearing sentence as well.
_MEASURE_CLAIM = re.compile(r"\b\d+(?:\.\d+)?\s*(?:km|AU|au|pc|kpc|Mpc|K|eV|keV|MeV|TeV|"
                            r"erg|Jy|mJy|mag|Msun|MJup|RJup|day|days|year|years|deg|Hz)\b")
_STOPWORDS = frozenset("""the a an and or of for in on to with by from as is are was were be been
we our this that these those it its their not no than then so such via using used between
each per both all more most other some any can could would should may might will shall""".split())


@dataclass(frozen=True, slots=True, repr=False)
class Entry:
    """One bibliography entry the owner already has. A record, not a claim."""
    key: str
    kind: str
    value: str
    title: str
    authors: tuple[str, ...]
    year: int

    def checked(self):
        if not isinstance(self.key, str) or not self.key.strip():
            raise Hold("citation_key_required")
        if self.kind not in KINDS:
            raise Hold("citation_unknown_kind")
        for field in ("value", "title"):
            if not isinstance(getattr(self, field), str) or not getattr(self, field).strip():
                raise Hold("citation_%s_required" % field)
        if not isinstance(self.authors, tuple) or not self.authors:
            raise Hold("citation_authors_required")
        if not all(isinstance(a, str) and a.strip() for a in self.authors):
            raise Hold("citation_authors_required")
        if type(self.year) is not int or not (1000 <= self.year <= 9999):
            raise Hold("citation_year_required")
        if "%" in self.key or ";" in self.key:
            raise Hold("citation_key_shape")

    def terms(self):
        words = set(re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", self.title.lower()))
        for author in self.authors:
            words.update(re.findall(r"[A-Za-z][A-Za-z-]{2,}", author.lower()))
        return {w for w in words if w not in _STOPWORDS}


def _sentences(text):
    out = []
    for block in text.split("\n"):
        block = block.strip()
        if block:
            out.extend(s for s in re.split(r"(?<=[.!?])\s+", block) if s)
    return out


def _terms(sentence):
    words = set(re.findall(r"[A-Za-z][A-Za-z0-9-]{2,}", sentence.lower()))
    return {w for w in words if w not in _STOPWORDS}


def scan(source):
    """Sentences that look like they carry a claim. A candidate list, not a verdict."""
    if not isinstance(source, str):
        raise Hold("citation_source_required")
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise Hold("citation_source_too_large")
    spots = []
    offset = 0
    for sentence in _sentences(source):
        start = source.index(sentence, offset)
        offset = start + len(sentence)
        lowered = sentence.lower()
        marked = any(marker in lowered for marker in CLAIM_MARKERS)
        numeric = bool(_MEASURE_CLAIM.search(sentence))
        if marked or numeric:
            spots.append({"start": start, "end": start + len(sentence), "sentence": sentence,
                          "matched": bool(numeric)})
    return spots


def suggest(source, entries):
    """Match candidate spots against the owner's entries. Nothing is invented."""
    if not isinstance(entries, (list, tuple)) or len(entries) > MAX_ENTRIES:
        raise Hold("citation_entries_required")
    for entry in entries:
        if not isinstance(entry, Entry):
            raise Hold("citation_entry_required")
        entry.checked()
    library = {entry.key: entry for entry in entries}
    if len(library) != len(entries):
        raise Hold("citation_duplicate_key")
    spots = scan(source)
    if len(spots) > MAX_SPOTS:
        raise Hold("citation_too_many_spots")
    proposals = []
    for spot in spots:
        terms = _terms(spot["sentence"])
        matched = []
        for key, entry in sorted(library.items()):
            overlap = terms & entry.terms()
            if len(overlap) >= 2:
                matched.append(key)
        proposals.append({"start": spot["start"], "end": spot["end"],
                          "sentence": spot["sentence"], "keys": matched,
                          "numeric_claim": spot["matched"]})
    return proposals


def proposals(source, entries, style="inline"):
    """The owner-facing loop: spots, matched keys and formatted citations.

    Each proposal carries where the claim sits, which local entries matched,
    and the formatted citation for each match — so the owner can place them
    one by one. An unmatched claim stays unmatched, with no invented source.
    """
    if style not in STYLES:
        raise Hold("citation_unknown_style")
    library = {entry.key: entry for entry in entries if isinstance(entry, Entry)}
    found = []
    for spot in suggest(source, entries):
        citations = [{"key": key, "citation": format(library[key], style)}
                     for key in spot["keys"]]
        found.append({"start": spot["start"], "end": spot["end"],
                      "sentence": spot["sentence"],
                      "numeric_claim": spot["numeric_claim"],
                      "citations": citations})
    return found


def insertions(source, entries):
    """Where a citation would go and the exact text to place there.

    For each matched claim the owner gets the sentence, the keys to cite and
    the ready string — `\\citep{key1,key2}` before the sentence's final
    period, or at its end when it has none. Nothing is inserted: the owner
    places each one by hand, which is the whole point of this feature.
    """
    found = []
    for spot in proposals(source, entries):
        if not spot["citations"]:
            continue
        keys = ",".join(item["key"] for item in spot["citations"])
        sentence = spot["sentence"]
        stripped = sentence.rstrip()
        if stripped.endswith("."):
            at = spot["end"] - 1
            text = "\\citep{%s}." % keys
        else:
            at = spot["end"]
            text = "\\citep{%s}" % keys
        anchor = sentence[:at - spot["start"]][-40:]
        found.append({"sentence": sentence, "anchor": anchor, "at": at,
                      "text": text, "keys": [item["key"] for item in spot["citations"]]})
    return found


def format(entry, style):
    """Format one entry deterministically. No style guesswork, no fallback."""
    if not isinstance(entry, Entry):
        raise Hold("citation_entry_required")
    entry.checked()
    if style not in STYLES:
        raise Hold("citation_unknown_style")
    first = entry.authors[0].split()[-1] if entry.authors else ""
    year = entry.year
    if style == "inline":
        return "(%s %d)" % (first, year)
    if style == "apj-inline":
        # AAS journals' in-text form: et al. past two authors.
        if len(entry.authors) > 2:
            return "(%s et al. %d)" % (first, year)
        if len(entry.authors) == 2:
            second = entry.authors[1].split()[-1]
            return "(%s & %s %d)" % (first, second, year)
        return "(%s %d)" % (first, year)
    if style == "aas":
        # AAS journal reference list form: "Surname, I., & Surname, I. Year, Title, value".
        named = []
        for author in entry.authors:
            parts = author.split()
            surname = parts[-1]
            initials = "".join(part[0] + "." for part in parts[:-1] if part[0].isalpha())
            named.append(("%s, %s" % (surname, initials)).rstrip(", "))
        authors = ", ".join(named[:-1]) + (", & " if len(named) > 1 else "") + named[-1]
        return "%s %d, %s, %s" % (authors, year, entry.title, entry.value)
    if style == "plain":
        return "%s (%d). %s. %s: %s." % (", ".join(entry.authors), year,
                                        entry.title, entry.kind, entry.value)
    fields = [
        "  author = {%s}" % " and ".join(entry.authors),
        "  title = {%s}" % entry.title,
        "  year = {%d}" % year,
        "  %s = {%s}" % (entry.kind, entry.value),
    ]
    return "@misc{%s,\n%s\n}" % (re.sub(r"[^A-Za-z0-9]", "", entry.key), ",\n".join(fields))