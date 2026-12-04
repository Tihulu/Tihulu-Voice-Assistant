# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit user-composer intents for local pickers, reviews and explanations.

No model-generated proposals, paths, shell commands, implicit execution,
or fuzzy matching. Recognizing a request cannot approve an operation.
"""
import math
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .voice.m1 import fold

COMMANDS = {
    "transcribe_recording": (
        "transcribe a recording", "transcribe this audio file",
        "bir ses kaydini yazıya cevir", "ses dosyasini yazıya cevir",
        "bir kaydi yazıya cevir", "transkribiere eine aufnahme",
        "transkribiere diese audiodatei",
    ),
    "explore_folder": (
        "explore a local folder", "list a local folder",
        "yerel klasoru incele", "bir klasoru listele",
        "untersuche einen lokalen ordner", "liste einen lokalen ordner auf",
    ),
    "explain_fits_orbit_inputs": (
        "Simulate two planetary orbits using only the selected FITS image",
        "Yalnızca seçili FITS görüntüsünü kullanarak iki gezegenin yörüngesini simüle et",
        "Simuliere die Umlaufbahnen zweier Planeten ausschließlich mit dem ausgewählten FITS-Bild",
    ),
    "clarify_fits_and_orbits": (
        "Measure the second science image in this folder. Using the separate orbit inputs, "
        "simulate the two orbits, show me the difference, and draft Methods",
        "Bu klasördeki ikinci bilim görüntüsünü ölç. Ayrı yörünge girdilerini kullanarak "
        "iki yörüngeyi simüle et, farkı göster ve Yöntemler bölümünü taslak olarak yaz",
        "Miss das zweite wissenschaftliche Bild in diesem Ordner. Simuliere mit den separaten "
        "Bahndaten die beiden Umlaufbahnen, zeige mir den Unterschied und entwirf den Methodenabschnitt",
    ),
    "review_orbit_model": (
        "Review the selected orbit model", "Seçili yörünge modelini gözden geçir",
        "Prüfe das ausgewählte Bahnmodell",
    ),
    "reopen_orbit_result": (
        "Reopen the selected orbit result", "Seçili yörünge sonucunu yeniden aç",
        "Öffne das ausgewählte Bahnergebnis erneut",
    ),
    "explain_orbit_sample": (
        "Explain the selected orbit sample", "Seçili yörünge örneğini açıkla",
        "Erkläre die ausgewählte Bahnstützstelle",
    ),
    "compare_orbit_sample": (
        "How far apart are the two bodies at the selected sample?",
        "Seçili örnekte iki cisim birbirinden ne kadar uzakta?",
        "Wie weit sind die beiden Körper an der ausgewählten Stützstelle voneinander entfernt?",
    ),
    "draft_orbit_methods": (
        "Draft Methods for the selected saved simulation",
        "Seçili kaydedilmiş simülasyon için Yöntemler bölümünü taslak olarak yaz",
        "Entwirf den Methodenabschnitt für die ausgewählte gespeicherte Simulation",
    ),
    "draft_orbit_sample_table": (
        "Draft a table for the selected saved orbit sample",
        "Kaydedilmiş yörüngenin seçili örneği için bir tablo taslağı hazırla",
        "Entwirf eine Tabelle für die ausgewählte Stützstelle der gespeicherten Bahn",
    ),
    "discover_audio_models": (
        "find existing audio models", "find local audio models",
        "mevcut ses modellerini bul", "yerel ses modellerini bul",
        "finde vorhandene audiomodelle", "finde lokale audiomodelle",
    ),
}
_LOOKUP = {fold(command): action for action, commands in COMMANDS.items()
           for command in commands}

@dataclass(frozen=True)
class FitsReviewRequest:
    extension: tuple[str, int] | None  # An ordinal needs clarification, never a default.


@dataclass(frozen=True)
class ReopenOrbitRequest:
    expected_sha256: str | None


@dataclass(frozen=True)
class CompareOrbitRequest:
    time: Decimal


_FITS_SELECTOR = re.compile(r"([A-Za-z][A-Za-z0-9_-]{0,67})[ ]*,[ ]*([+-]?[0-9]{1,20})")
_ORBIT_TIME = re.compile(r"t *= *([+-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)(?:e[+-]?[0-9]+)?)",
                         re.IGNORECASE | re.ASCII)
_ORBIT_COMPARISON_PHRASES = {fold(phrase) for phrase in (
    "Compare the two saved orbit results at {}",
    "Kaydedilmiş iki yörünge sonucunu {} anında karşılaştır",
    "Vergleiche die beiden gespeicherten Bahnergebnisse bei {}",
)}
_FITS_ORDINAL_PHRASES = {fold(phrase) for phrase in (
    "Measure the second science image", "Measure the second science image in this folder",
    "İkinci bilim görüntüsünü ölç", "Bu klasördeki ikinci bilim görüntüsünü ölç",
    "Miss das zweite wissenschaftliche Bild", "Miss das zweite wissenschaftliche Bild in diesem Ordner",
)}
_FITS_PHRASES = {fold(phrase) for phrase in (
    "Measure {} in the selected file",
    "What is the median pixel value of {} in the selected file?",
    "What is the median pixel value of {}?",
    "Seçili dosyadaki {} görüntüsünü ölç",
    "Seçili dosyadaki {} görüntüsünün ortanca piksel değeri nedir?",
    "{} görüntüsünün ortanca piksel değeri nedir?",
    "Miss {} in der ausgewählten Datei",
    "Was ist der Median der Pixelwerte von {} in der ausgewählten Datei?",
    "Was ist der Median der Pixelwerte von {}?",
)}


def direct(text):
    if not isinstance(text, str) or len(text) > 512:
        return None
    text = text.strip().removesuffix(".").strip()
    parts = re.split(r"\s+SHA-256\s*:", text, maxsplit=1, flags=re.IGNORECASE)
    if _LOOKUP.get(fold(parts[0])) == "reopen_orbit_result":
        # Even a malformed checksum on this explicit local command stays local.
        return ReopenOrbitRequest(parts[1].strip().lower() if len(parts) == 2 else None)
    folded = fold(text)
    if folded in _FITS_ORDINAL_PHRASES:
        return FitsReviewRequest(None)
    action = _LOOKUP.get(folded)
    if action is not None:
        return action
    time = _ORBIT_TIME.search(text)
    if time is not None:
        phrase = text[:time.start()] + "{}" + text[time.end():]
        token = time[1].replace(",", ".")
        if fold(phrase) in _ORBIT_COMPARISON_PHRASES and math.isfinite(float(token)):
            try:
                return CompareOrbitRequest(Decimal(token))
            except InvalidOperation:
                return None
    match = _FITS_SELECTOR.search(text)
    if match is not None:
        # Fold the natural language only: the file's EXTNAME is an exact identifier.
        phrase = text[:match.start()] + "{}" + text[match.end():]
        if fold(phrase) in _FITS_PHRASES:
            return FitsReviewRequest((match[1], int(match[2])))
    return None
