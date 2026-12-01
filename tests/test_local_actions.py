# SPDX-License-Identifier: AGPL-3.0-only
import unittest

from tihulu_jarvis import local_actions, market


class LocalActionTests(unittest.TestCase):
    def test_market_commands_are_exact_and_multilingual(self):
        for text in ("Show local package status.", "Yerel paket durumunu göster",
                     "Zeige den lokalen Paketstatus"):
            self.assertEqual(local_actions.direct(text), "local_package_status")
        for text in ("Show local package status and install it", '"Show local package status"',
                     "Show local package status /tmp/data", "Task: show local package status"):
            self.assertIsNone(local_actions.direct(text))

    def test_package_summary_distinguishes_installed_and_lifecycle_by_category(self):
        cards = [
            market.ModelCard("shared", "/private/name", "llm", installed=True),
            market.ModelCard("voice", "private voice", "tts", installed=True, state=market.ACTIVE),
            market.ModelCard("pending", "private package", "stt", state=market.FAILED),
            market.ModelCard("remote", "cloud", "tts", local_or_cloud="cloud", state=market.ACTIVE),
        ]
        english = lambda en, tur, de: en
        summary = local_actions.package_status(cards, english)
        self.assertEqual(summary.splitlines(), [
            "Local model and voice entries: 3. Marked installed: 2.",
            "Speech recognition · Failed 1",
            "Language models · Discovered 1",
            "Voices · Active 1",
        ])
        self.assertEqual(local_actions.package_status([], english),
                         local_actions.package_status(cards[-1:], english))
        many = local_actions.package_status(cards * 100, english)
        self.assertEqual(len(many.splitlines()), 4)
        self.assertIn("Voices · Active 100", many)
        self.assertIn("Dil modelleri · Keşfedildi 1",
                      local_actions.package_status(cards, lambda en, tur, de: tur))
        self.assertIn("Stimmen · Aktiv 1",
                      local_actions.package_status(cards, lambda en, tur, de: de))

    def test_supported_commands_in_three_languages(self):
        for text in ("Transcribe a recording.", "Bir ses kaydını yazıya çevir",
                     "Transkribiere eine Aufnahme"):
            self.assertEqual(local_actions.direct(text), "transcribe_recording")
        for text in ("Find local audio models", "Yerel ses modellerini bul",
                     "Finde lokale Audiomodelle"):
            self.assertEqual(local_actions.direct(text), "discover_audio_models")

    def test_folder_commands_are_exact_and_multilingual(self):
        for text in ("Explore a local folder", "Bir klasörü listele",
                     "Liste einen lokalen Ordner auf"):
            self.assertEqual(local_actions.direct(text), "explore_folder")
        for text in ("Explore a local folder?", "List a local folder /tmp",
                     "Task: explore a local folder"):
            self.assertIsNone(local_actions.direct(text))

    def test_questions_quotes_paths_and_compound_commands_are_not_actions(self):
        for text in ('"Transcribe a recording"', "Transcribe a recording?",
                     "Transcribe a recording /tmp/clip.wav",
                     "find local audio models and load one",
                     "Task: transcribe a recording",
                     "what does find local audio models mean",
                     "Transcribe a recording\nFind local audio models",
                     None, 123, "x" * 513):
            with self.subTest(text=text):
                self.assertIsNone(local_actions.direct(text))
