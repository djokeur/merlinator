# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Point d'entrée de Merlinator.

Lancement : ``python merlinator.py`` (ou double-clic sur ce fichier).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Permet le double-clic depuis n'importe quel dossier.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from merlin import __version__  # noqa: E402
from merlin.window import MainWindow  # noqa: E402


def build_application(argv: list[str]) -> QApplication:
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(argv)
    app.setApplicationName("Merlinator")
    app.setApplicationDisplayName("Merlinator")
    app.setApplicationVersion(__version__)
    # Pas de setOrganizationName : sans elle, les dossiers de données de
    # l'application sont « …/Merlinator » plutôt que « …/Merlinator/Merlinator ».
    app.setStyle("Fusion")

    font = QFont()
    for family in ("Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", "Sans Serif"):
        font.setFamily(family)
        if font.exactMatch():
            break
    font.setPointSizeF(10.0)
    app.setFont(font)
    return app


def _demo_content(window: MainWindow) -> None:
    """Playlist d'exemple, utilisée uniquement pour les captures d'écran."""
    from merlin import model, tree

    window.new_playlist()
    layout = [
        ("menu", "Histoires du soir", ["Le petit chaperon rouge", "Les trois brigands", "La chèvre de M. Seguin"]),
        ("menu", "Comptines", ["Une souris verte", "Ah les crocodiles"]),
        ("menu", "Documentaires", ["Pourquoi la mer est salée", "Les volcans"]),
    ]
    favorites = []
    for _, title, children in layout:
        parent = window.tree.add_item(model.new_menu(title))
        for child in children:
            slug = child.lower().replace(" ", "-").replace("'", "")
            entry = model.new_sound(slug, child, "")
            item = window.tree.add_item(entry, parent)
            if child in ("Une souris verte", "Les volcans"):
                entry["favorite"] = True
                favorites.append((item.data(0, tree.ROLE_KEY), entry))
        parent.setExpanded(True)

    window.tree.add_item(model.new_sound("berceuse-du-soir", "Berceuse du soir", ""))
    for key, entry in favorites:
        window.favorites.add(key)
    window.tree.refresh_counts()
    window.tree.setCurrentItem(window.tree.topLevelItem(0).child(0))
    window.session_label.setText("playlist.bin · carte micro-SD")
    window.update_status()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Éditeur de playlist pour l'enceinte Merlin.")
    parser.add_argument("--theme", choices=("light", "dark"), default="light", help="thème de départ")
    parser.add_argument(
        "--screenshot",
        metavar="FICHIER",
        help="rend une playlist d'exemple dans une image PNG puis quitte (outil de développement)",
    )
    args, qt_args = parser.parse_known_args(argv if argv is not None else sys.argv[1:])

    app = build_application([sys.argv[0], *qt_args])
    window = MainWindow(args.theme)

    if args.screenshot:
        window.show()
        _demo_content(window)
        for _ in range(6):
            app.processEvents()
        window.grab().save(args.screenshot)
        return 0

    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
