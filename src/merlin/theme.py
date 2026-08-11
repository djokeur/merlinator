# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Palette et feuille de style de l'application.

Deux thèmes partagent le même gabarit QSS : seules les couleurs changent.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QPalette


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str  # fond de la fenêtre
    panel: str  # panneaux latéraux
    card: str  # cartes et champs
    card_alt: str  # cartes en retrait
    border: str
    text: str
    dim: str  # texte secondaire
    primary: str
    primary_dim: str
    on_primary: str
    accent: str  # favoris
    folder: str  # menus
    sound: str  # sons
    danger: str
    hover: str
    selected: str
    scrollbar: str


LIGHT = Palette(
    name="light",
    bg="#FBF4EC",
    panel="#FFFFFF",
    card="#FFFFFF",
    card_alt="#F5EDE4",
    border="#E8DCCE",
    text="#2C2340",
    dim="#8B7F98",
    primary="#6D5BD0",
    primary_dim="#5A48BC",
    on_primary="#FFFFFF",
    accent="#F2547D",
    folder="#EF9A21",
    sound="#17A398",
    danger="#D93A40",
    hover="#F3EDFD",
    selected="#E9E2FF",
    scrollbar="#DCD0C2",
)

DARK = Palette(
    name="dark",
    bg="#131022",
    panel="#1B162E",
    card="#221C39",
    card_alt="#2A2347",
    border="#342B54",
    text="#F1ECFF",
    dim="#9C91B7",
    primary="#9B8CFF",
    primary_dim="#8B7AF7",
    on_primary="#17122B",
    accent="#FF7FA6",
    folder="#FFBE4D",
    sound="#4FD6C2",
    danger="#FF6B70",
    hover="#2A2247",
    selected="#352B5B",
    scrollbar="#3B3163",
)

THEMES = {"light": LIGHT, "dark": DARK}

#: Teintes pastel des vignettes sans image, choisies d'après le nom du fichier.
PASTELS_LIGHT = ["#F7C9D6", "#CFE3F7", "#D8F0D3", "#FBE3BE", "#E2D4F7", "#C9EDE8"]
PASTELS_DARK = ["#5A3B4B", "#33465F", "#3A5140", "#5E4A2C", "#463A63", "#2F5450"]


def pastel_for(seed: str, palette: Palette) -> QColor:
    """Couleur stable et distincte pour une entrée donnée."""
    table = PASTELS_DARK if palette.name == "dark" else PASTELS_LIGHT
    index = sum(seed.encode("utf-8", "ignore")) % len(table) if seed else 0
    return QColor(table[index])


# --- Métriques partagées ---------------------------------------------------

ROW_HEIGHT = 58
THUMB_SIZE = 42
COVER_SIZE = 168
RADIUS = 14


#: Un point typographique vaut quatre tiers de pixel.
_PIXELS_PER_POINT = 4 / 3


def resized_font(base: QFont, delta_points: float, minimum_points: float = 7.5) -> QFont:
    """Police dérivée de ``base``, décalée de ``delta_points``.

    La feuille de style dimensionne tout en pixels. Or une police réglée en
    pixels renvoie ``-1`` à ``pointSizeF()`` : lui ajouter un demi-point
    donnait ``-0.5``, que Qt refusait en se plaignant à chaque repeint — soit,
    pour un délégué qui redessine au survol, à chaque mouvement de souris. Et
    la police réduite, elle, se retrouvait figée au minimum au lieu de suivre
    la taille de base.

    On décale donc dans l'unité que la police emploie réellement.
    """
    font = QFont(base)
    if base.pointSizeF() > 0:
        font.setPointSizeF(max(minimum_points, base.pointSizeF() + delta_points))
    elif base.pixelSize() > 0:
        font.setPixelSize(
            max(
                round(minimum_points * _PIXELS_PER_POINT),
                base.pixelSize() + round(delta_points * _PIXELS_PER_POINT),
            )
        )
    # Ni points ni pixels : police par défaut du système, on n'y touche pas.
    return font


def qpalette(p: Palette) -> QPalette:
    """Palette Qt assortie au thème.

    Indispensable : la feuille de style ne couvre pas tout ce que dessine Qt.
    Sans elle, un poste sous thème sombre repeint en noir les zones laissées à
    la charge du style natif — la colonne des chevrons, par exemple.
    ``Highlight`` est volontairement transparent : la sélection est dessinée
    par ``RowDelegate``, en pastille arrondie.
    """
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(p.bg))
    palette.setColor(QPalette.WindowText, QColor(p.text))
    palette.setColor(QPalette.Base, QColor(p.panel))
    palette.setColor(QPalette.AlternateBase, QColor(p.card_alt))
    palette.setColor(QPalette.Text, QColor(p.text))
    palette.setColor(QPalette.PlaceholderText, QColor(p.dim))
    palette.setColor(QPalette.Button, QColor(p.card_alt))
    palette.setColor(QPalette.ButtonText, QColor(p.text))
    palette.setColor(QPalette.ToolTipBase, QColor(p.text))
    palette.setColor(QPalette.ToolTipText, QColor(p.bg))
    palette.setColor(QPalette.Highlight, QColor(0, 0, 0, 0))
    palette.setColor(QPalette.HighlightedText, QColor(p.text))
    palette.setColor(QPalette.Link, QColor(p.primary))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(p.dim))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(p.dim))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(p.dim))
    return palette


def stylesheet(p: Palette, assets: dict[str, str]) -> str:
    """Construit le QSS. ``assets`` fournit les chemins des SVG utilisés par Qt."""
    return f"""
* {{
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", sans-serif;
    font-size: 14px;
    color: {p.text};
}}

QWidget#Root, QMainWindow {{ background: {p.bg}; }}

/* ---------- Barre d'en-tête ---------- */

QFrame#Header {{
    background: {p.panel};
    border-bottom: 1px solid {p.border};
}}
QLabel#AppName {{
    font-size: 20px;
    font-weight: 700;
    letter-spacing: -0.4px;
}}
QLabel#SessionName {{
    color: {p.dim};
    font-size: 12px;
}}

/* ---------- Boutons ---------- */

QPushButton {{
    background: {p.card_alt};
    border: 1px solid {p.border};
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 600;
    color: {p.text};
}}
QPushButton:hover {{ background: {p.hover}; border-color: {p.primary}; }}
QPushButton:pressed {{ background: {p.selected}; }}
QPushButton:disabled {{ color: {p.dim}; background: transparent; border-color: {p.border}; }}

QPushButton[variant="primary"] {{
    background: {p.primary};
    border: 1px solid {p.primary};
    color: {p.on_primary};
}}
QPushButton[variant="primary"]:hover {{ background: {p.primary_dim}; border-color: {p.primary_dim}; }}
QPushButton[variant="primary"]:disabled {{
    background: transparent;
    border-color: {p.border};
    color: {p.dim};
}}

QPushButton[variant="ghost"] {{
    background: transparent;
    border: 1px solid transparent;
    padding: 8px 10px;
}}
QPushButton[variant="ghost"]:hover {{ background: {p.hover}; }}

QPushButton[variant="danger"]:hover {{
    background: {p.danger};
    border-color: {p.danger};
    color: #FFFFFF;
}}

QPushButton#IconButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 7px;
}}
QPushButton#IconButton:hover {{ background: {p.hover}; }}
QPushButton#IconButton:checked {{ background: {p.selected}; border-color: {p.primary}; }}

QPushButton::menu-indicator {{ image: none; width: 0px; }}

/* ---------- Champs ---------- */

QLineEdit {{
    background: {p.card};
    border: 1px solid {p.border};
    border-radius: 10px;
    padding: 9px 12px;
    selection-background-color: {p.primary};
    selection-color: {p.on_primary};
}}
QLineEdit:focus {{ border: 1px solid {p.primary}; }}
QLineEdit:disabled {{ color: {p.dim}; background: {p.card_alt}; }}

/* ---------- Panneaux ---------- */

QFrame#Panel {{
    background: {p.panel};
    border: 1px solid {p.border};
    border-radius: {RADIUS}px;
}}
QFrame#Card {{
    background: {p.card_alt};
    border: 1px solid {p.border};
    border-radius: 12px;
}}
QLabel#SectionTitle {{
    font-size: 11px;
    font-weight: 700;
    color: {p.dim};
    letter-spacing: 1.2px;
}}
QLabel#Hint {{ color: {p.dim}; font-size: 12px; }}
QLabel#EmptyTitle {{ font-size: 22px; font-weight: 700; }}
QLabel#EmptyText {{ color: {p.dim}; font-size: 14px; }}
QLabel#Badge {{
    background: {p.card_alt};
    border: 1px solid {p.border};
    border-radius: 9px;
    padding: 3px 9px;
    font-size: 11px;
    font-weight: 600;
    color: {p.dim};
}}

QFrame#Separator {{ background: {p.border}; border: none; }}

/* ---------- Arbre et listes ---------- */

QTreeWidget#PlaylistTree, QListWidget#FavoritesList {{
    background: transparent;
    border: none;
    outline: none;
}}
/* La sélection et le survol sont peints par RowDelegate, en pastille
   arrondie : on neutralise le fond que Qt étalerait sur la ligne entière,
   colonne des chevrons comprise. */
#PlaylistTree::item, #FavoritesList::item,
#PlaylistTree::item:hover, #FavoritesList::item:hover,
#PlaylistTree::item:selected, #FavoritesList::item:selected {{
    background: transparent;
    color: {p.text};
}}

#PlaylistTree::branch,
#PlaylistTree::branch:selected,
#PlaylistTree::branch:hover {{ background: transparent; border: none; }}
#PlaylistTree::branch:has-children:!has-siblings:closed,
#PlaylistTree::branch:closed:has-children:has-siblings {{
    image: url("{assets['chevron-right']}");
}}
#PlaylistTree::branch:open:has-children:!has-siblings,
#PlaylistTree::branch:open:has-children:has-siblings {{
    image: url("{assets['chevron-down']}");
}}

/* ---------- Tableau du bilan de conformité ---------- */

QTreeWidget#ReportTable {{
    background: {p.card};
    border: 1px solid {p.border};
    border-radius: 12px;
    outline: none;
}}
QTreeWidget#ReportTable::item {{ padding: 7px 6px; color: {p.text}; }}
QTreeWidget#ReportTable::item:selected {{ background: {p.hover}; }}

QHeaderView::section {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {p.border};
    padding: 8px 6px;
    color: {p.dim};
    font-size: 11px;
    font-weight: 700;
}}

QProgressBar {{
    border: 1px solid {p.border};
    border-radius: 8px;
    background: {p.card_alt};
    height: 12px;
    text-align: center;
    color: {p.dim};
}}
QProgressBar::chunk {{ background: {p.primary}; border-radius: 7px; }}

/* ---------- Barres de défilement ---------- */

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {p.scrollbar}; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {p.primary}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {p.scrollbar}; border-radius: 4px; min-width: 32px; }}
QScrollBar::handle:horizontal:hover {{ background: {p.primary}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---------- Lecteur audio ---------- */

QSlider::groove:horizontal {{
    height: 6px;
    background: {p.border};
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{ background: {p.primary}; border-radius: 3px; }}
QSlider::handle:horizontal {{
    background: {p.primary};
    border: 2px solid {p.panel};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{ background: {p.primary_dim}; }}
QSlider:disabled::sub-page:horizontal {{ background: {p.border}; }}
QSlider:disabled::handle:horizontal {{ background: {p.dim}; }}

/* ---------- Menus, infobulles, boîtes de dialogue ---------- */

QMenu {{
    background: {p.panel};
    border: 1px solid {p.border};
    border-radius: 12px;
    padding: 6px;
}}
QMenu::item {{ padding: 8px 16px; border-radius: 8px; }}
QMenu::item:selected {{ background: {p.hover}; }}
QMenu::separator {{ height: 1px; background: {p.border}; margin: 5px 8px; }}

QToolTip {{
    background: {p.text};
    color: {p.bg};
    border: none;
    border-radius: 7px;
    padding: 5px 9px;
}}

QSplitter::handle {{ background: transparent; width: 10px; }}

QMessageBox, QDialog {{ background: {p.bg}; }}
QStatusBar {{ background: transparent; color: {p.dim}; }}
QStatusBar::item {{ border: none; }}
"""
