# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Pochette trouvée à côté du son.

Ces tests-là demandent Qt, contrairement à ``test_names.py`` : ils sont ignorés
si PySide6 n'est pas installé, pour que la suite reste lançable sans lui.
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
    from PySide6.QtGui import QColor, QGuiApplication, QImage

    from merlin import media
except ImportError:  # pragma: no cover — PySide6 absent
    media = None


@unittest.skipIf(media is None, "PySide6 n'est pas installé")
class CoverBeside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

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


if __name__ == "__main__":
    unittest.main()
