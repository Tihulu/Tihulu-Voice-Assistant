# SPDX-License-Identifier: AGPL-3.0-only
import unittest

from tihulu_jarvis import local_actions


class LocalActionTests(unittest.TestCase):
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

    def test_only_explicit_image_only_orbit_requests_get_the_clarification(self):
        question = "Simulate two planetary orbits using only the selected FITS image"
        for text in (question + ".",
                     "Yalnızca seçili FITS görüntüsünü kullanarak iki gezegenin yörüngesini simüle et.",
                     "Simuliere die Umlaufbahnen zweier Planeten ausschließlich mit dem ausgewählten FITS-Bild."):
            self.assertEqual(local_actions.direct(text), "explain_fits_orbit_inputs")
        for text in (f'"{question}"', "Task: " + question, question + " and draft Methods",
                     "Simulate two planetary orbits using the separate orbit inputs",
                     "Simulate two planetary orbits", "Explain the phrase: " + question):
            with self.subTest(text=text):
                self.assertIsNone(local_actions.direct(text))

    def test_exact_fits_requests_preserve_the_case_sensitive_image_name(self):
        for text in ("Measure Sci_Img, +2 in the selected file.",
                     "What is the median pixel value of Sci_Img,2 in the selected file?",
                     "What is the median pixel value of Sci_Img,2?",
                     "Sci_Img,2 görüntüsünün ortanca piksel değeri nedir?",
                     "Was ist der Median der Pixelwerte von Sci_Img,2?",
                     "Seçili dosyadaki Sci_Img,2 görüntüsünün ortanca piksel değeri nedir?",
                     "Miss Sci_Img,2 in der ausgewählten Datei"):
            with self.subTest(text=text):
                self.assertEqual(local_actions.direct(text), local_actions.FitsReviewRequest(("Sci_Img", 2)))
        for text in ('"Measure SCI,2 in the selected file"', "Task: measure SCI,2 in the selected file",
                     "Measure SCI,2.1 in the selected file", "Measure SCI,1 or SCI,2 in the selected file",
                     "Measure SCI,2 in /tmp/private.fits", "Measure SCI,2 in the selected file and export it",
                     "Measure SCI,\n2 in the selected file",
                     '"What is the median pixel value of SCI,2?"',
                     "What is the median pixel value of SCI,2.1?",
                     "What is the median pixel value of SCI,1 or SCI,2?",
                     "What is the median pixel value of SCI,2? Also run an orbit."):
            with self.subTest(text=text):
                self.assertIsNone(local_actions.direct(text))

    def test_second_science_image_asks_for_a_selector_without_choosing_one(self):
        question = "Measure the second science image in this folder"
        for text in (question + ".", "Measure the second science image",
                     "Bu klasördeki ikinci bilim görüntüsünü ölç.",
                     "Miss das zweite wissenschaftliche Bild in diesem Ordner."):
            with self.subTest(text=text):
                self.assertEqual(local_actions.direct(text), local_actions.FitsReviewRequest(None))
        for text in (f'"{question}"', question + " and run a simulation",
                     question + " /tmp/example.fits", "Explain the phrase: " + question):
            with self.subTest(text=text):
                self.assertIsNone(local_actions.direct(text))

    def test_only_the_explicit_sample_explanation_stays_local(self):
        for text in ("Explain the selected orbit sample.", "Seçili yörünge örneğini açıkla.",
                     "Erkläre die ausgewählte Bahnstützstelle."):
            self.assertEqual(local_actions.direct(text), "explain_orbit_sample")
        for text in ('"Explain the selected orbit sample"', "Explain the selected orbit sample and write Methods"):
            self.assertIsNone(local_actions.direct(text))

    def test_distance_question_only_matches_the_selected_sample(self):
        question = "How far apart are the two bodies at the selected sample?"
        for text in (question, "Seçili örnekte iki cisim birbirinden ne kadar uzakta?",
                     "Wie weit sind die beiden Körper an der ausgewählten Stützstelle voneinander entfernt?"):
            self.assertEqual(local_actions.direct(text), "compare_orbit_sample")
        for text in (f'"{question}"', "Task: " + question, question + " Start a new simulation.",
                     question.replace("selected sample", "next epoch"), "Show me the difference"):
            self.assertIsNone(local_actions.direct(text))

    def test_two_saved_orbits_accepts_only_a_whole_comparison_request(self):
        prefix = "Compare the two saved orbit results at "
        for text in (prefix + "t=25.5.", prefix + "t = -1.2e+3", prefix + "t=0",
                     "Kaydedilmiş iki yörünge sonucunu t=25,5 anında karşılaştır.",
                     "Vergleiche die beiden gespeicherten Bahnergebnisse bei t=25,5."):
            request = local_actions.direct(text)
            self.assertIsInstance(request, local_actions.CompareOrbitRequest)
            self.assertEqual(request.time, -1200 if "e+" in text else 0 if text.endswith("=0") else 25.5)
        self.assertNotEqual(local_actions.direct(prefix + "t=1e-400").time, 0)
        for text in (f'"{prefix}t=2"', "Explain: " + prefix + "t=2", prefix + "row 2",
                     prefix + "t=2 and export", prefix + "t=2 /tmp/save.json", prefix + "{}",
                     prefix + "t=NaN", prefix + "t=1e999", prefix + "t=1.2.3"):
            self.assertIsNone(local_actions.direct(text))

    def test_only_the_selected_saved_simulation_methods_request_is_local(self):
        phrase = "Draft Methods for the selected saved simulation"
        for text in (phrase + ".", "Seçili kaydedilmiş simülasyon için Yöntemler bölümünü taslak olarak yaz.",
                     "Entwirf den Methodenabschnitt für die ausgewählte gespeicherte Simulation."):
            self.assertEqual(local_actions.direct(text), "draft_orbit_methods")
        for text in (f'"{phrase}"', "Task: " + phrase, phrase + " and insert it",
                     "Draft Methods for my study", phrase.replace("selected saved simulation", "attached file")):
            self.assertIsNone(local_actions.direct(text))

    def test_only_the_selected_saved_orbit_sample_table_request_is_local(self):
        phrase = "Draft a table for the selected saved orbit sample"
        for text in (phrase + ".", "Kaydedilmiş yörüngenin seçili örneği için bir tablo taslağı hazırla.",
                     "Entwirf eine Tabelle für die ausgewählte Stützstelle der gespeicherten Bahn."):
            self.assertEqual(local_actions.direct(text), "draft_orbit_sample_table")
        for text in (f'"{phrase}"', "Explain: " + phrase, phrase + " and insert it",
                     "Draft a table for the attached file", phrase.replace("selected", "next")):
            self.assertIsNone(local_actions.direct(text))

    def test_compound_image_and_orbit_question_is_a_whole_clarification_only(self):
        question = ("Measure the second science image in this folder. Using the separate orbit inputs, "
                    "simulate the two orbits, show me the difference, and draft Methods")
        for text in (question + ".",
                     "Bu klasördeki ikinci bilim görüntüsünü ölç. Ayrı yörünge girdilerini kullanarak "
                     "iki yörüngeyi simüle et, farkı göster ve Yöntemler bölümünü taslak olarak yaz.",
                     "Miss das zweite wissenschaftliche Bild in diesem Ordner. Simuliere mit den separaten "
                     "Bahndaten die beiden Umlaufbahnen, zeige mir den Unterschied und entwirf den Methodenabschnitt."):
            with self.subTest(text=text):
                self.assertEqual(local_actions.direct(text), "clarify_fits_and_orbits")
        for text in (f'"{question}"', "Task: " + question, question + " and save it",
                     question + ". Approve and run this simulation once.",
                     question.replace("second science image", "SCI,2"), question.replace("this folder", "/tmp/data")):
            with self.subTest(text=text):
                self.assertIsNone(local_actions.direct(text))
