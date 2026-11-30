# SPDX-License-Identifier: AGPL-3.0-only
# Distributed without warranty; see LICENSE for the full terms.
"""Export tests: only temporary files in a private directory are written."""
import tempfile
import unittest
from pathlib import Path

from tihulu_jarvis.transcript import MAX_BYTES, MAX_MESSAGES, render, write
from tihulu_jarvis.voice.m1 import Hold, Message


def history(*items):
    return tuple(Message("user" if index % 2 == 0 else "assistant", item)
                 for index, item in enumerate(items))


class RenderTests(unittest.TestCase):
    def test_messages_are_rendered_with_their_speaker(self):
        text = render(history("naber nasilsin", "Merhaba!"))
        self.assertEqual(text, "user: naber nasilsin\nassistant: Merhaba!\n")

    def test_a_header_states_the_fields_and_nothing_else(self):
        exported = render(history("naber"), started=1.0)
        self.assertEqual(exported.splitlines(), [
            "# TIHULU JARVIS conversation exported locally",
            "# fields: speaker, text. Nothing else is recorded.",
            "user: naber",
        ])

    def test_unknown_entries_are_skipped(self):
        mixed = history("naber nasilsin") + ((None, "x"), 5)
        self.assertEqual(render(mixed), "user: naber nasilsin\n")

    def test_message_limit_is_disclosed_only_when_history_is_omitted(self):
        for count in (MAX_MESSAGES - 1, MAX_MESSAGES, MAX_MESSAGES + 1):
            with self.subTest(count=count):
                rendered = render(history(*(f"message {i}" for i in range(count))))
                kept = min(count, MAX_MESSAGES)
                self.assertIn(f": message {kept - 1}\n", rendered)
                self.assertNotIn(f": message {kept}\n", rendered)
                self.assertEqual(rendered.count("# truncated:"), int(count > kept))

    def test_exact_utf8_fit_with_header_and_one_byte_over(self):
        header = render((), started=1.0)
        space = MAX_BYTES - len((header + "user: \n").encode())
        content = "α" * (space // 2) + "x" * (space % 2)
        self.assertEqual(render(history(content), started=1.0),
                         header + "user: " + content + "\n")
        overflow = render(history(content + "x"), started=1.0)
        self.assertTrue(overflow.startswith(header + "# truncated:"))
        self.assertNotIn("α", overflow)

    def test_notice_fits_even_when_previous_whole_line_filled_the_budget(self):
        prefix = "user: önce\n"
        remaining = MAX_BYTES - len((prefix + "assistant: \n").encode())
        rendered = render(history("önce", "a" * remaining, "sonra"))
        self.assertTrue(rendered.startswith(prefix + "# truncated:"))
        self.assertNotIn("assistant:", rendered)
        self.assertLessEqual(len(rendered.encode()), MAX_BYTES)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "conversation.txt"
            write(str(path), rendered)
            self.assertEqual(path.read_bytes(), rendered.encode())


class WriteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_a_write_is_atomic_and_private(self):
        path = str(self.tmp / "conversation.txt")
        self.assertEqual(write(path, "user: naber\n"), path)
        self.assertEqual(Path(path).read_text(encoding="utf-8"), "user: naber\n")
        self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)

    def test_a_relative_path_or_oversized_text_is_refused(self):
        with self.assertRaises(Hold):
            write("relative.txt", "user: naber\n")
        with self.assertRaisesRegex(Hold, "export_too_large"):
            write(str(self.tmp / "big.txt"), "x" * (MAX_BYTES + 1))

    def test_a_failed_write_leaves_no_half_file(self):
        path = str(self.tmp / "conversation.txt")
        with self.assertRaises(Hold):
            write(path, "x" * (MAX_BYTES + 1))
        self.assertFalse(Path(path).exists())
        leftovers = [p.name for p in self.tmp.iterdir() if p.name.startswith("tihulu-export-")]
        self.assertEqual(leftovers, [])
