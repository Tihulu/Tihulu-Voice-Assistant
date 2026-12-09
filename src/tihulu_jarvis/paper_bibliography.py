# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's bibliography: read a BibTeX file into citation entries.

Local, bounded and honest. A file the owner pastes is parsed into the
assistant's entries; anything that does not parse is refused with a reason
instead of a guessed record. Nothing is fetched, written or submitted: this
turns the owner's own bibliography into material the citation assistant
matches against.
"""
from .paper_citations import Entry, MAX_ENTRIES
from .voice.m1 import Hold

MAX_FILE_BYTES = 256 * 1024
KIND_FIELDS = ("doi", "arxiv", "url", "eprint")
TEXT_FIELDS = ("title", "author", "year")


def _fields(body):
    """One entry's fields: name → value, braces or quotes, in order."""
    out = {}
    index = 0
    while index < len(body):
        while index < len(body) and body[index] in " \t\r\n,":
            index += 1
        start = index
        while index < len(body) and (body[index].isalnum() or body[index] in "_-"):
            index += 1
        name = body[start:index].lower()
        if not name:
            if index < len(body):
                index += 1
            continue
        while index < len(body) and body[index] in " \t\r\n":
            index += 1
        if index >= len(body) or body[index] != "=":
            continue
        index += 1
        while index < len(body) and body[index] in " \t\r\n":
            index += 1
        if index >= len(body):
            raise Hold("bibliography_field_unterminated")
        opener = body[index]
        closer = "}" if opener == "{" else ('"' if opener == '"' else None)
        if closer is None:
            stop = index
            while stop < len(body) and body[stop] not in ",\r\n":
                stop += 1
            out[name] = body[index:stop].strip()
            index = stop
            continue
        depth = 0
        start = index + 1
        index += 1
        while index < len(body):
            if body[index] == opener and closer == "}":
                depth += 1
            elif body[index] == closer:
                if depth:
                    depth -= 1
                else:
                    break
            index += 1
        if index >= len(body):
            raise Hold("bibliography_field_unterminated")
        out[name] = body[start:index].strip()
        index += 1
    return out


def _entry(key, fields):
    authors = tuple(name.strip() for name in fields.get("author", "").split(" and ")
                    if name.strip())
    kind, value = None, ""
    for field in KIND_FIELDS:
        if fields.get(field, "").strip():
            kind, value = field, fields[field].strip()
            break
    try:
        year = int(fields.get("year", "").strip())
    except ValueError:
        year = 0
    entry = Entry(key=key, kind=kind or "manual", value=value or "unspecified",
                  title=fields.get("title", "").strip(), authors=authors or ("unknown",),
                  year=year)
    entry.checked()
    return entry


def load(text):
    """Parse a pasted BibTeX file into entries, or refuse it by name."""
    if not isinstance(text, str):
        raise Hold("bibliography_text_required")
    if len(text.encode("utf-8")) > MAX_FILE_BYTES:
        raise Hold("bibliography_too_large")
    entries = []
    index = 0
    while True:
        start = text.find("@", index)
        if start < 0:
            break
        brace = text.find("{", start)
        if brace < 0:
            raise Hold("bibliography_entry_unterminated")
        comma = text.find(",", brace)
        if comma < 0:
            raise Hold("bibliography_entry_unterminated")
        key = text[brace + 1:comma].strip()
        if not key:
            raise Hold("bibliography_key_required")
        depth = 0
        index = brace
        while index < len(text):
            if text[index] == "{":
                depth += 1
            elif text[index] == "}":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        if index >= len(text):
            raise Hold("bibliography_entry_unterminated")
        fields = _fields(text[comma + 1:index])
        entries.append(_entry(key, fields))
        index += 1
    if not entries:
        raise Hold("bibliography_empty")
    if len(entries) > MAX_ENTRIES:
        raise Hold("bibliography_too_many_entries")
    keys = [entry.key for entry in entries]
    if len(set(keys)) != len(keys):
        raise Hold("bibliography_duplicate_key")
    return tuple(entries)


def render(entries):
    """The assistant's own text for these entries — no file is written."""
    if not isinstance(entries, (list, tuple)) or not entries:
        raise Hold("bibliography_entries_required")
    for entry in entries:
        if not isinstance(entry, Entry):
            raise Hold("bibliography_entry_required")
        entry.checked()
    return "\n\n".join(entry.key for entry in entries)