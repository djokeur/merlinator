# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Ce qui demande Qt : pochettes, écriture de la carte, polices, dialogues.

Contrairement à ``test_names.py``, ces tests sont ignorés si PySide6 n'est pas
installé, pour que la suite reste lançable sans lui.
"""

import os
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

try:
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QColor, QFont, QImage
    from PySide6.QtWidgets import QApplication, QWidget

    from merlin import dialogs, media, theme
except ImportError:  # pragma: no cover — PySide6 absent
    media = None


def _app():
    return QApplication.instance() or QApplication([])


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class CoverBeside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="merlinator-test-")
        self.folder = Path(self._temp.name)
        self.addCleanup(self._temp.cleanup)

    def _sound(self, name: str) -> Path:
        path = self.folder / f"{name}.mp3"
        path.write_bytes(b"pas vraiment un mp3")
        return path

    def _image(self, name: str, extension: str = "jpg") -> Path:
        image = QImage(300, 300, QImage.Format_RGB888)
        image.fill(QColor("teal"))
        path = self.folder / f"{name}.{extension}"
        self.assertTrue(image.save(str(path)))
        return path

    def test_a_jpeg_of_the_same_name_is_adopted(self):
        sound = self._sound("Chanson")
        cover = self._image("Chanson")
        self.assertEqual(media.cover_beside(sound), cover)

    def test_nothing_beside_means_no_cover(self):
        self.assertIsNone(media.cover_beside(self._sound("Tout seul")))

    def test_other_readable_formats_are_accepted(self):
        for extension in ("png", "bmp"):
            with self.subTest(extension=extension):
                sound = self._sound(f"Image {extension}")
                cover = self._image(f"Image {extension}", extension)
                self.assertEqual(media.cover_beside(sound), cover)

    def test_jpeg_wins_over_the_others(self):
        sound = self._sound("Deux")
        self._image("Deux", "png")
        expected = self._image("Deux", "jpg")
        self.assertEqual(media.cover_beside(sound), expected)

    def test_an_unreadable_image_is_ignored(self):
        """Mieux vaut pas de pochette qu'une pochette qui échouera à l'export."""
        sound = self._sound("Abîmé")
        (self.folder / "Abîmé.jpg").write_bytes(b"ce n'est pas une image")
        self.assertIsNone(media.cover_beside(sound))

    def test_an_image_named_in_the_other_unicode_form_is_found(self):
        """Le son et son image peuvent porter leurs accents différemment."""
        name = "Laisse béton"
        sound = self._sound(unicodedata.normalize("NFD", name))
        self._image(unicodedata.normalize("NFC", name))
        found = media.cover_beside(sound)
        self.assertIsNotNone(found)
        self.assertEqual(
            unicodedata.normalize("NFC", found.stem), unicodedata.normalize("NFC", name)
        )

    def test_a_folder_of_its_own_name_is_not_a_cover(self):
        sound = self._sound("Piège")
        (self.folder / "Piège.jpg").mkdir()
        self.assertIsNone(media.cover_beside(sound))


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class WriteIfChanged(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="merlinator-test-")
        self.folder = Path(self._temp.name)
        self.addCleanup(self._temp.cleanup)

    def test_an_absent_file_is_written(self):
        cible = self.folder / "neuf.mp3"
        self.assertTrue(media.write_if_changed(cible, b"du son"))
        self.assertEqual(cible.read_bytes(), b"du son")

    def test_identical_content_is_left_alone(self):
        cible = self.folder / "pareil.mp3"
        cible.write_bytes(b"du son")
        avant = cible.stat().st_mtime_ns
        self.assertFalse(media.write_if_changed(cible, b"du son"))
        self.assertEqual(cible.stat().st_mtime_ns, avant)

    def test_different_content_of_the_same_length_is_written(self):
        """La taille seule ne suffit pas à conclure : il faut comparer."""
        cible = self.folder / "meme taille.mp3"
        cible.write_bytes(b"aaaa")
        self.assertTrue(media.write_if_changed(cible, b"bbbb"))
        self.assertEqual(cible.read_bytes(), b"bbbb")

    def test_a_shorter_content_is_written(self):
        cible = self.folder / "plus court.mp3"
        cible.write_bytes(b"aaaaaaaa")
        self.assertTrue(media.write_if_changed(cible, b"aaaa"))
        self.assertEqual(cible.read_bytes(), b"aaaa")


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class Orphans(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="merlinator-carte-")
        self.folder = Path(self._temp.name)
        self.addCleanup(self._temp.cleanup)
        # La destination doit être un dossier à nous : la placer dans le temp
        # partagé du système la ferait survivre d'une exécution à l'autre.
        self._out = tempfile.TemporaryDirectory(prefix="merlinator-ailleurs-")
        self.elsewhere = Path(self._out.name)
        self.addCleanup(self._out.cleanup)

    def _card(self):
        """Une carte : deux entrées référencées, plus divers intrus."""
        from merlin import model, names

        garde = names.new_identifier()
        muet = names.new_identifier()
        items = [
            {"uuid": garde, "type": model.KIND_SOUND, "title": "Gardé"},
            {"uuid": muet, "type": model.KIND_MENU, "title": "Un menu"},
        ]
        for nom in (f"{garde}.mp3", f"{garde}.jpg", f"{muet}.jpg"):
            (self.folder / nom).write_bytes(b"x")
        for nom in ("playlist.bin", "sleep.cfg", "wifi.cfg", "._cache.mp3"):
            (self.folder / nom).write_bytes(b"x")
        (self.folder / "default").mkdir()
        return items

    def test_only_unreferenced_sounds_and_images_are_orphans(self):
        items = self._card()
        (self.folder / "Ancien nom.mp3").write_bytes(b"x")
        (self.folder / "Maggy.jpg").write_bytes(b"x")

        noms = [p.name for p in media.orphans(self.folder, items)]
        self.assertEqual(noms, ["Ancien nom.mp3", "Maggy.jpg"])

    def test_the_speaker_own_files_are_never_touched(self):
        """sleep.cfg, wifi.cfg, playlist.bin, default : l'enceinte en a besoin."""
        items = self._card()
        noms = {p.name for p in media.orphans(self.folder, items)}
        self.assertFalse(noms & {"playlist.bin", "sleep.cfg", "wifi.cfg", "default", "._cache.mp3"})

    def test_a_menu_has_no_sound_to_keep(self):
        """Une image de menu compte ; un .mp3 du même nom serait bien orphelin."""
        items = self._card()
        menu = items[1]["uuid"]
        (self.folder / f"{menu}.mp3").write_bytes(b"x")
        self.assertIn(f"{menu}.mp3", [p.name for p in media.orphans(self.folder, items)])

    def test_a_file_named_in_the_other_unicode_form_is_kept(self):
        """Le piège : ce fichier EST le bon, l'effacer serait une perte sèche."""
        from merlin import model

        nom = unicodedata.normalize("NFC", "Laisse béton")
        items = [{"uuid": nom, "type": model.KIND_SOUND, "title": "Béton"}]
        (self.folder / (unicodedata.normalize("NFD", nom) + ".mp3")).write_bytes(b"x")
        self.assertEqual(media.orphans(self.folder, items), [])

    def test_move_aside_empties_the_card_without_losing_anything(self):
        items = self._card()
        (self.folder / "Ancien nom.mp3").write_bytes(b"contenu")
        ailleurs = self.elsewhere / "mis-de-cote"

        deplaces, echecs = media.move_aside(media.orphans(self.folder, items), ailleurs)

        self.assertEqual((deplaces, echecs), (1, []))
        self.assertFalse((self.folder / "Ancien nom.mp3").exists())
        self.assertEqual((ailleurs / "Ancien nom.mp3").read_bytes(), b"contenu")
        self.assertEqual(media.orphans(self.folder, items), [])

    def test_move_aside_never_overwrites_at_the_destination(self):
        items = self._card()
        (self.folder / "Doublon.mp3").write_bytes(b"le nouveau")
        ailleurs = self.elsewhere / "deja-pris"
        ailleurs.mkdir()
        (ailleurs / "Doublon.mp3").write_bytes(b"le precedent")

        media.move_aside(media.orphans(self.folder, items), ailleurs)

        self.assertEqual((ailleurs / "Doublon.mp3").read_bytes(), b"le precedent")
        self.assertEqual((ailleurs / "Doublon-2.mp3").read_bytes(), b"le nouveau")


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class ResizedFont(unittest.TestCase):
    """La feuille de style dimensionne en pixels ; une telle police renvoie -1
    en points, et l'agrandir d'un demi-point donnait une taille négative."""

    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def test_a_pixel_font_is_scaled_in_pixels(self):
        base = QFont()
        base.setPixelSize(14)

        self.assertEqual(theme.resized_font(base, 0.5).pixelSize(), 15)
        self.assertEqual(theme.resized_font(base, -1.5).pixelSize(), 12)

    def test_a_pixel_font_never_asks_for_a_point_size(self):
        """C'est ce calcul-là qui se plaignait à chaque mouvement de souris."""
        base = QFont()
        base.setPixelSize(14)
        for delta in (0.5, -1.5, -20.0):
            with self.subTest(delta=delta):
                grown = theme.resized_font(base, delta)
                self.assertLess(grown.pointSizeF(), 0)  # reste exprimée en pixels
                self.assertGreater(grown.pixelSize(), 0)

    def test_a_point_font_is_scaled_in_points(self):
        base = QFont()
        base.setPointSizeF(13.0)

        self.assertAlmostEqual(theme.resized_font(base, 0.5).pointSizeF(), 13.5)
        self.assertAlmostEqual(theme.resized_font(base, -1.5).pointSizeF(), 11.5)

    def test_shrinking_stops_at_the_floor(self):
        for base, lecture in ((QFont(), lambda f: f.pointSizeF()),):
            base.setPointSizeF(9.0)
            self.assertGreaterEqual(lecture(theme.resized_font(base, -40.0)), 7.5)

    def test_a_font_without_a_declared_size_is_left_alone(self):
        base = QFont()
        base.setFamily("Helvetica")
        self.assertEqual(theme.resized_font(base, 0.5).family(), "Helvetica")


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class Dialogs(unittest.TestCase):
    """Ouvrir vraiment chaque dialogue : deux d'entre eux ne s'ouvraient plus
    du tout, PySide6 6.11 refusant l'entier nu passé à setTextFormat."""

    @classmethod
    def setUpClass(cls):
        cls.app = _app()

    def _opens(self, ouvrir):
        parent = QWidget()
        QTimer.singleShot(0, lambda: [w.close() for w in self.app.topLevelWidgets()])
        ouvrir(parent)  # ne doit lever aucune exception

    def test_about_opens(self):
        self._opens(dialogs.about)

    def test_shortcuts_opens(self):
        self._opens(dialogs.shortcuts)

    def test_cleanup_opens(self):
        with tempfile.TemporaryDirectory() as dossier:
            orphelin = Path(dossier) / "Ancien nom.mp3"
            orphelin.write_bytes(b"x" * 4096)
            self._opens(
                lambda parent: dialogs.confirm_cleanup(
                    parent, [orphelin], theme.THEMES["light"]
                )
            )


if __name__ == "__main__":
    unittest.main()
