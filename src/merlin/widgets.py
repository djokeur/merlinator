# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Petits composants réutilisables de l'interface."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme


def _two_state_icon(name: str, tint: str, disabled_tint: str, size: int) -> QIcon:
    """Icône teintée, avec une variante grisée quand le bouton est inactif."""
    result = QIcon(icons.pixmap(name, tint, size))
    result.addPixmap(icons.pixmap(name, disabled_tint, size), QIcon.Disabled)
    return result


class IconButton(QPushButton):
    """Bouton carré ne portant qu'une icône, teintée par le thème."""

    def __init__(
        self,
        name: str,
        palette: theme.Palette,
        tooltip: str = "",
        size: int = 18,
        color: str | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("IconButton")
        self._name = name
        self._size = size
        self._color = color
        self.palette_ = palette
        self.setCursor(Qt.PointingHandCursor)
        self.setIconSize(QSize(size, size))
        if tooltip:
            self.setToolTip(tooltip)
        self._refresh()

    def set_icon(self, name: str) -> None:
        self._name = name
        self._refresh()

    def set_color(self, color: str | None) -> None:
        self._color = color
        self._refresh()

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self._refresh()

    def _refresh(self) -> None:
        tint = self._color or self.palette_.text
        self.setIcon(_two_state_icon(self._name, tint, self.palette_.dim, self._size))


class ActionButton(QPushButton):
    """Bouton texte + icône, décliné en plusieurs variantes visuelles."""

    def __init__(
        self,
        text: str,
        name: str,
        palette: theme.Palette,
        variant: str = "default",
        tooltip: str = "",
        parent=None,
    ):
        super().__init__(text, parent)
        self._name = name
        self._variant = variant
        self.palette_ = palette
        self.setProperty("variant", variant)
        self.setCursor(Qt.PointingHandCursor)
        self.setIconSize(QSize(17, 17))
        if tooltip:
            self.setToolTip(tooltip)
        self._refresh()

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self._refresh()

    def _refresh(self) -> None:
        tint = self.palette_.on_primary if self._variant == "primary" else self.palette_.text
        self.setIcon(_two_state_icon(self._name, tint, self.palette_.dim, 17))


class SectionTitle(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(text.upper(), parent)
        self.setObjectName("SectionTitle")


class Badge(QLabel):
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setObjectName("Badge")
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class CoverView(QLabel):
    """Pochette cliquable de l'élément sélectionné."""

    clicked = Signal()

    def __init__(self, palette: theme.Palette, parent=None):
        super().__init__(parent)
        self.palette_ = palette
        self._hover = False
        self._pixmap = QPixmap()
        self.setFixedSize(theme.COVER_SIZE, theme.COVER_SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Choisir une image de couverture")

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(26)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 45))
        self.setGraphicsEffect(shadow)

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self.update()

    def set_cover(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        side = theme.COVER_SIZE
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, side, side), 20, 20)

        if self._pixmap.isNull():
            painter.fillPath(path, QColor(self.palette_.card_alt))
        else:
            painter.setClipPath(path)
            painter.drawPixmap(0, 0, self._pixmap)
            painter.setClipping(False)

        if self._hover and self.isEnabled():
            overlay = QColor(0, 0, 0, 120)
            painter.fillPath(path, overlay)
            pm = icons.pixmap("image", "#FFFFFF", 26)
            painter.drawPixmap((side - 26) // 2, side // 2 - 28, pm)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                0, side // 2 + 4, side, 22, Qt.AlignHCenter | Qt.AlignVCenter, "Changer l'image"
            )
        painter.end()


class EmptyState(QWidget):
    """Écran d'accueil quand aucune playlist n'est chargée."""

    def __init__(self, palette: theme.Palette, parent=None):
        super().__init__(parent)
        self.palette_ = palette

        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)

        title = QLabel("Prêt à composer une playlist ?")
        title.setObjectName("EmptyTitle")
        title.setAlignment(Qt.AlignCenter)

        text = QLabel(
            "Importez le fichier <b>playlist.bin</b> de la carte micro-SD de votre "
            "Merlin,<br>ou repartez d'une playlist vierge."
        )
        text.setObjectName("EmptyText")
        text.setAlignment(Qt.AlignCenter)
        text.setTextFormat(Qt.RichText)

        self.import_button = ActionButton("Importer une playlist", "import", palette, "primary")
        self.new_button = ActionButton("Nouvelle playlist", "new-file", palette)
        self.open_button = ActionButton("Ouvrir une session", "open", palette)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.open_button)
        buttons.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.addStretch(1)
        layout.addWidget(self.logo)
        layout.addSpacing(18)
        layout.addWidget(title)
        layout.addSpacing(8)
        layout.addWidget(text)
        layout.addSpacing(26)
        layout.addLayout(buttons)
        layout.addStretch(1)

        self.set_palette(palette)

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self.logo.setPixmap(icons.logo_pixmap(88, palette.primary, palette.accent))
        for button in (self.import_button, self.new_button, self.open_button):
            button.set_palette(palette)


def horizontal_rule() -> QFrame:
    line = QFrame()
    line.setObjectName("Separator")
    line.setFrameShape(QFrame.HLine)
    line.setFixedHeight(1)
    return line
