# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Noms de fichiers et étiquettes ID3 — les deux pièges qui muselaient la Merlin.

À lancer depuis la racine du dépôt : ``python -m unittest discover tests``.
Aucune dépendance : ces modules-là ne connaissent pas Qt.
"""

import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from merlin import model, mp3, names  # noqa: E402


class ForCard(unittest.TestCase):
    def test_accents_are_decomposed(self):
        """La carte réécrit les accents en NFD : autant les y mettre nous-mêmes."""
        composed = unicodedata.normalize("NFC", "La chanson de l'âne")
        result = names.for_card(composed)
        self.assertEqual(result, unicodedata.normalize("NFD", composed))
        self.assertNotEqual(result, composed)

    def test_illegal_characters_are_replaced(self):
        self.assertEqual(names.for_card("AC/DC: Highway"), "AC-DC- Highway")

    def test_border_spaces_are_dropped(self):
        self.assertEqual(names.for_card("  Cinq Petits Singes "), "Cinq Petits Singes")

    def test_trailing_dot_is_kept(self):
        """« H.L.M. » est un nom légal : le raboter casserait les cartes gravées."""
        self.assertEqual(names.for_card("Renaud - Dans mon H.L.M."), "Renaud - Dans mon H.L.M.")

    def test_truncation_happens_after_normalisation(self):
        """La décomposition allonge : tronquer avant laisserait repasser la limite."""
        title = "Vanessa Paradis & -M- La seine (Extrait du film Un monstre à Paris)"
        result = names.for_card(title)
        self.assertLessEqual(len(result.encode("UTF-8")), names.MAX_BYTES)
        self.assertEqual(result, unicodedata.normalize("NFD", result))

    def test_filename_fits_what_the_speaker_opens(self):
        """Un nom de 67 caractères fait redémarrer la Merlin : on reste en deçà."""
        title = "Vanessa Paradis & -M- La seine (Extrait du film Un monstre à Paris)"
        filename = names.for_card(title) + ".mp3"
        self.assertLessEqual(len(filename), names.MAX_FILENAME_CHARS)
        self.assertLessEqual(len(filename.encode("UTF-8")), names.MAX_FILENAME_BYTES)

    def test_a_fresh_identifier_is_always_canonical(self):
        """Le plafond doit laisser passer ce que new_identifier produit."""
        for _ in range(50):
            identifier = names.new_identifier()
            self.assertTrue(names.is_identifier(identifier))
            self.assertTrue(names.is_canonical(identifier))
            self.assertLessEqual(
                len(identifier) + names.EXTENSION_LENGTH, names.MAX_FILENAME_CHARS
            )

    def test_accents_count_as_characters_not_bytes(self):
        """En NFD chaque accent est un caractère de plus, que le tampon compte."""
        result = names.for_card("é" * 60)
        self.assertLessEqual(len(result), names.MAX_CHARS)

    def test_truncation_never_splits_a_character(self):
        for size in range(1, 40):
            with self.subTest(size=size):
                result = names.for_card("éléphant très très long", size)
                result.encode("UTF-8").decode("UTF-8")  # ne doit pas lever

    def test_is_canonical_is_a_fixed_point(self):
        for raw in ("AC/DC", "  espace ", "déjà", "H.L.M.", "", "simple"):
            with self.subTest(raw=raw):
                once = names.for_card(raw)
                self.assertTrue(names.is_canonical(once))
                self.assertEqual(names.for_card(once), once)

    def test_empty_name_is_left_alone(self):
        self.assertEqual(names.for_card(""), "")
        self.assertEqual(names.hazards(""), [])


class Hazards(unittest.TestCase):
    def test_clean_name_has_none(self):
        self.assertEqual(names.hazards("La famille tortue"), [])

    def test_composed_accents_are_reported(self):
        problems = names.hazards(unicodedata.normalize("NFC", "béton"))
        self.assertTrue(any("accents composés" in p for p in problems))

    def test_oversize_is_reported(self):
        name = "z" * (names.MAX_CHARS + 5)
        self.assertTrue(any("caractères" in p and "redémarre" in p for p in names.hazards(name)))

    def test_a_long_name_is_measured_after_normalisation(self):
        """En composé le nom paraît court ; décomposé il déborde."""
        name = unicodedata.normalize("NFC", "é" * (names.MAX_CHARS - 2))
        self.assertLessEqual(len(name), names.MAX_CHARS)
        self.assertTrue(any("redémarre" in p for p in names.hazards(name)))


class Identifiers(unittest.TestCase):
    def test_fresh_identifiers_differ(self):
        self.assertEqual(len({names.new_identifier() for _ in range(200)}), 200)

    def test_a_title_is_not_an_identifier(self):
        for raw in ("Renaud - Laisse béton", "", "La Seine", "AC-DC"):
            with self.subTest(raw=raw):
                self.assertFalse(names.is_identifier(raw))

    def test_adopt_replaces_titles_and_keeps_the_source(self):
        items = [
            {"uuid": "Renaud - Laisse béton", "title": "Laisse béton"},
            {"uuid": "a2f7094d-764d-41d5-bded-6296a7bce806", "title": "D'usine"},
        ]
        changes = names.adopt_identifiers(items)

        self.assertEqual(len(changes), 1)
        self.assertTrue(names.is_identifier(items[0]["uuid"]))
        self.assertEqual(items[0]["source_uuid"], "Renaud - Laisse béton")
        self.assertEqual(items[1]["uuid"], "a2f7094d-764d-41d5-bded-6296a7bce806")
        self.assertNotIn("source_uuid", items[1])

    def test_adopt_is_idempotent(self):
        """Un second import ne doit pas relancer un nouveau renommage."""
        items = [{"uuid": "La Seine", "title": "La Seine"}]
        names.adopt_identifiers(items)
        assigned = items[0]["uuid"]
        self.assertEqual(names.adopt_identifiers(items), [])
        self.assertEqual(items[0]["uuid"], assigned)

    def test_adopt_leaves_the_root_alone(self):
        items = [{"uuid": "", "title": "Root"}]
        self.assertEqual(names.adopt_identifiers(items), [])


class Titles(unittest.TestCase):
    """Les titres vont dans le sens inverse des noms de fichiers : la police de
    l'enceinte a les caractères précomposés, pas les accents combinants."""

    def test_a_title_is_recomposed(self):
        decomposed = unicodedata.normalize("NFD", "Même les Montres")
        self.assertEqual(names.for_display(decomposed), "Même les Montres")
        self.assertEqual(names.for_display(decomposed), unicodedata.normalize("NFC", decomposed))

    def test_titles_and_filenames_disagree_on_purpose(self):
        raw = "Même"
        self.assertNotEqual(names.for_display(raw), names.for_card(raw))

    def test_a_decomposed_title_is_flagged(self):
        self.assertFalse(names.title_is_drawable(unicodedata.normalize("NFD", "bébé")))

    def test_a_composed_title_passes(self):
        self.assertTrue(names.title_is_drawable("bébé"))
        self.assertTrue(names.title_is_drawable("sans accent"))
        self.assertTrue(names.title_is_drawable(""))

    def test_repair_titles_reports_what_changed(self):
        items = [
            {"title": unicodedata.normalize("NFD", "La sorcière")},
            {"title": "Baby Shark"},
        ]
        changes = names.repair_titles(items)

        self.assertEqual(len(changes), 1)
        self.assertEqual(items[0]["title"], "La sorcière")
        self.assertEqual(items[1]["title"], "Baby Shark")

    def test_recomposing_never_overflows_the_field(self):
        """La recomposition ne fait que raccourcir : aucun débordement possible."""
        for raw in ("Même les Montres se Brossent les Dents", "àéîõü", "bébé"):
            with self.subTest(raw=raw):
                decomposed = unicodedata.normalize("NFD", raw)
                composed = names.for_display(decomposed)
                self.assertLessEqual(
                    len(composed.encode("UTF-8")), len(decomposed.encode("UTF-8"))
                )

    def test_repair_all_handles_both_directions(self):
        items = [{
            "uuid": unicodedata.normalize("NFC", "La sorcière Grabouilla"),
            "title": unicodedata.normalize("NFD", "La sorcière Grabouilla"),
        }]
        repairs = names.repair_all(items)

        self.assertTrue(repairs)
        self.assertEqual(len(repairs.renamed), 1)
        self.assertEqual(len(repairs.retitled), 1)
        self.assertEqual(items[0]["uuid"], unicodedata.normalize("NFD", items[0]["uuid"]))
        self.assertEqual(items[0]["title"], unicodedata.normalize("NFC", items[0]["title"]))

    def test_repair_all_is_falsy_when_nothing_moved(self):
        self.assertFalse(names.repair_all([{"uuid": "Baby Shark", "title": "Baby Shark"}]))


class Variants(unittest.TestCase):
    def test_finds_the_other_normalisation(self):
        composed = unicodedata.normalize("NFC", "âne")
        self.assertIn(unicodedata.normalize("NFD", composed), names.variants(composed))

    def test_offers_the_space_stripped_form(self):
        self.assertIn("Cinq Petits Singes", names.variants("Cinq Petits Singes "))

    def test_first_variant_is_the_name_itself(self):
        self.assertEqual(names.variants("déjà")[0], "déjà")

    def test_no_duplicates(self):
        for raw in ("simple", "déjà ", unicodedata.normalize("NFC", "â")):
            with self.subTest(raw=raw):
                produced = names.variants(raw)
                self.assertEqual(len(produced), len(set(produced)))


class Repair(unittest.TestCase):
    def test_keeps_the_original_name_for_reading(self):
        composed = unicodedata.normalize("NFC", "La chanson de l'âne")
        items = [{"uuid": composed, "title": "L'âne"}]
        changes = names.repair(items)

        self.assertEqual(len(changes), 1)
        self.assertEqual(items[0]["source_uuid"], composed)
        self.assertEqual(items[0]["uuid"], unicodedata.normalize("NFD", composed))

    def test_leaves_canonical_entries_untouched(self):
        items = [{"uuid": "La famille tortue", "title": "Tortue"}]
        self.assertEqual(names.repair(items), [])
        self.assertNotIn("source_uuid", items[0])

    def test_avoids_collisions(self):
        """Deux noms distincts ne doivent pas se réduire au même fichier."""
        items = [
            {"uuid": "AC-DC", "title": "un"},
            {"uuid": "AC/DC", "title": "deux"},
        ]
        names.repair(items)
        self.assertNotEqual(items[0]["uuid"], items[1]["uuid"])

    def test_ignores_entries_without_identifier(self):
        items = [{"uuid": "", "title": "Root"}]
        self.assertEqual(names.repair(items), [])


class SourceName(unittest.TestCase):
    """``source_uuid`` doit survivre partout : sans lui, plus moyen de relire
    le fichier après un renommage."""

    def test_the_model_keeps_it(self):
        kept = model.normalize({"uuid": "neuf", "source_uuid": "ancien", "title": "T"})
        self.assertEqual(kept["source_uuid"], "ancien")

    def test_repair_fills_an_empty_field(self):
        """``normalize`` dépose un champ vide : le remplir demande plus qu'un setdefault."""
        composed = unicodedata.normalize("NFC", "béton")
        items = [model.normalize({"uuid": composed, "title": "Béton"})]
        self.assertEqual(items[0]["source_uuid"], "")
        names.repair(items)
        self.assertEqual(items[0]["source_uuid"], composed)

    def test_adopt_fills_an_empty_field(self):
        items = [model.normalize({"uuid": "La Seine", "title": "La Seine"})]
        names.adopt_identifiers(items)
        self.assertEqual(items[0]["source_uuid"], "La Seine")

    def test_an_existing_source_is_never_overwritten(self):
        """Deux passes de renommage ne doivent pas perdre le nom d'origine."""
        items = [{"uuid": "La Seine", "title": "La Seine"}]
        names.adopt_identifiers(items)
        items[0]["uuid"] = "La Seine bis"
        names.adopt_identifiers(items)
        self.assertEqual(items[0]["source_uuid"], "La Seine")


class Id3Tag(unittest.TestCase):
    @staticmethod
    def _tagged(payload_size: int) -> bytes:
        """Fichier factice : étiquette ID3v2 de taille voulue, puis du « son »."""
        size = bytes(((payload_size >> shift) & 0x7F) for shift in (21, 14, 7, 0))
        return b"ID3\x03\x00\x00" + size + b"\x00" * payload_size + b"\xff\xfb\x90d"

    def test_size_of_a_tagged_file(self):
        self.assertEqual(mp3.tag_size(self._tagged(100)), 110)

    def test_untagged_file_has_no_tag(self):
        self.assertEqual(mp3.tag_size(b"\xff\xfb\x90d"), 0)

    def test_strip_keeps_the_audio_byte_for_byte(self):
        data = self._tagged(500)
        self.assertEqual(mp3.strip_tag(data), b"\xff\xfb\x90d")

    def test_strip_is_idempotent(self):
        once = mp3.strip_tag(self._tagged(500))
        self.assertEqual(mp3.strip_tag(once), once)

    def test_strip_leaves_an_untagged_file_alone(self):
        raw = b"\xff\xfb\x90d" * 10
        self.assertEqual(mp3.strip_tag(raw), raw)


if __name__ == "__main__":
    unittest.main()
