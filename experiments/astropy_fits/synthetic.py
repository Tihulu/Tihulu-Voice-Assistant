# SPDX-License-Identifier: AGPL-3.0-only
"""A byte-level independent FITS test vector with two image extensions."""
import struct


def header(cards):
    lines = []
    for key, value in cards:
        field = f"{value:<20}" if value.startswith("'") else f"{value:>20}"
        lines.append(f"{key:<8}= {field}".ljust(80))
    lines.append("END".ljust(80))
    return "".join(lines).encode("ascii").ljust(2880, b" ")


def exposure(*, version=2, unit="Jy", second_unit=None, bitpix=16, blank=-32768,
             pixels=(0, 4, -32768, 8, 10, 2), offset="100", extra_cards=()):
    primary = header([("SIMPLE", "T"), ("BITPIX", "8"), ("NAXIS", "0"), ("EXTEND", "T")])
    chunks = [primary]
    for extver, values in ((1, (1000,) * 6), (version, pixels)):
        cards = [
            ("XTENSION", "'IMAGE   '"), ("BITPIX", str(bitpix)), ("NAXIS", "2"),
            ("NAXIS1", "3"), ("NAXIS2", "2"), ("PCOUNT", "0"), ("GCOUNT", "1"),
            ("EXTNAME", "'SCI'"), ("EXTVER", str(extver)), ("BSCALE", "2.5"),
            ("BZERO", offset),
        ]
        if blank is not None:
            cards.append(("BLANK", str(blank)))
        if unit is not None:
            cards.append(("BUNIT", f"'{unit}'"))
        if second_unit is not None:
            cards.append(("BUNIT", f"'{second_unit}'"))
        cards.extend(extra_cards)
        fmt = ">6h" if bitpix == 16 else ">6f"
        chunks.extend((header(cards), struct.pack(fmt, *values).ljust(2880, b"\0")))
    return b"".join(chunks)
