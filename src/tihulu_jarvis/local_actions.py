# SPDX-License-Identifier: AGPL-3.0-only
"""Explicit user-composer intents for local tools.

No model-generated proposals, paths, shell commands, implicit execution,
or fuzzy matching.
"""
from collections import Counter

from . import market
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
    "discover_audio_models": (
        "find existing audio models", "find local audio models",
        "mevcut ses modellerini bul", "yerel ses modellerini bul",
        "finde vorhandene audiomodelle", "finde lokale audiomodelle",
    ),
    "local_package_status": (
        "show local package status", "show local model and voice status",
        "yerel paket durumunu göster", "yerel model ve ses durumunu göster",
        "zeige den lokalen paketstatus", "zeige den status lokaler modelle und stimmen",
    ),
}
_LOOKUP = {fold(command): action for action, commands in COMMANDS.items()
           for command in commands}


def direct(text):
    if not isinstance(text, str) or len(text) > 512:
        return None
    return _LOOKUP.get(fold(text.strip()).removesuffix(".").strip())


def package_status(cards, tr):
    """Render a count-only snapshot of this computer's local Market entries."""
    local = [card for card in cards if card.local_or_cloud == "local"]
    if not local:
        return tr("AI Market has no entries for local models or voices.",
                  "Yapay Zeka Pazarı’nda yerel model veya ses kaydı yok.",
                  "Der KI-Markt enthält keine Einträge für lokale Modelle oder Stimmen.")

    states = {
        market.DISCOVERED: tr("Discovered", "Keşfedildi", "Entdeckt"),
        market.REVIEWED: tr("Reviewed", "İncelendi", "Geprüft"),
        market.APPROVED: tr("Approved", "Onaylandı", "Genehmigt"),
        market.QUEUED: tr("Queued", "Sırada", "Eingereiht"),
        market.DOWNLOADING: tr("Downloading", "İndiriliyor", "Wird heruntergeladen"),
        market.VERIFIED: tr("Verified", "Doğrulandı", "Verifiziert"),
        market.REGISTERED: tr("Registered", "Kaydedildi", "Registriert"),
        market.TESTABLE: tr("Testable", "Test edilebilir", "Testbar"),
        market.ACTIVE: tr("Active", "Etkin", "Aktiv"),
        market.CANCELLED: tr("Cancelled", "İptal edildi", "Abgebrochen"),
        market.HOLD: tr("On hold", "Beklemede", "Zurückgestellt"),
        market.FAILED: tr("Failed", "Başarısız", "Fehlgeschlagen"),
    }
    categories = {
        "stt": tr("Speech recognition", "Konuşma tanıma", "Spracherkennung"),
        "llm": tr("Language models", "Dil modelleri", "Sprachmodelle"),
        "tts": tr("Voices", "Sesler", "Stimmen"),
    }
    counts = Counter((card.category, card.state) for card in local)
    lines = [tr("Local model and voice entries: %d. Marked installed: %d.",
                "Yerel model ve ses kaydı: %d. Kurulu olarak işaretlenen: %d.",
                "Lokale Modell- und Stimmeinträge: %d. Als installiert markiert: %d.")
             % (len(local), sum(card.installed is True for card in local))]
    for category, label in categories.items():
        parts = [f"{states[state]} {counts[category, state]}" for state in market.STATES
                 if counts[category, state]]
        if parts:
            lines.append(label + " · " + ", ".join(parts))
    return "\n".join(lines)
