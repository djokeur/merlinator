# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Merlinator — éditeur de playlist pour l'enceinte Merlin (La Chouette Radio)."""

from pathlib import Path

__version__ = "2.0"

#: Racine du dépôt, quel que soit le dossier depuis lequel on lance l'application.
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
RES_DIR = ROOT_DIR / "res"
DEFAULT_PICS = RES_DIR / "defaultPics.zip"


def plural(count: int, singular: str, many: str | None = None) -> str:
    """« 1 fichier », « 3 fichiers » — de quoi éviter les « fichier(s) »."""
    word = singular if abs(count) < 2 else (many or singular + "s")
    return f"{count} {word}"
