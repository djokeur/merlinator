# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Panneau de détail : tout ce qui concerne l'élément sélectionné."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from . import conformity, media, model, playlist_io, theme
from .player import PlayerBar
from .widgets import ActionButton, Badge, CoverView, IconButton, SectionTitle


class Inspector(QWidget):
    """Édition du titre, de la pochette, du rang et des favoris."""

    titleEdited = Signal(str)
    coverRequested = Signal()
    soundRequested = Signal()
    deleteRequested = Signal()
    favoriteToggled = Signal()
    moveRequested = Signal(str)  # "up" | "down" | "out"

    def __init__(self, palette: theme.Palette, thumbs: media.ThumbnailCache, parent=None):
        super().__init__(parent)
        self.palette_ = palette
        self.thumbs = thumbs
        self._item: dict | None = None
        self._temp_dir = Path(__import__("tempfile").mkdtemp(prefix="merlinator-audio-"))
        self._suppress = False

        # --- Pochette ----------------------------------------------------
        self.cover = CoverView(palette)
        self.cover.clicked.connect(self.coverRequested)

        cover_row = QHBoxLayout()
        cover_row.addStretch(1)
        cover_row.addWidget(self.cover)
        cover_row.addStretch(1)

        # --- Titre -------------------------------------------------------
        self.title_field = QLineEdit()
        self.title_field.setPlaceholderText("Titre affiché sur la Merlin")
        self.title_field.textEdited.connect(self._on_title_edited)

        self.counter = QLabel("")
        self.counter.setObjectName("Hint")
        self.counter.setAlignment(Qt.AlignRight)

        # --- Étiquettes --------------------------------------------------
        self.kind_badge = Badge()
        self.file_badge = Badge()
        self.image_badge = Badge()
        self.audio_badge = Badge()
        badges = QHBoxLayout()
        badges.setSpacing(6)
        for badge in (self.kind_badge, self.file_badge, self.image_badge, self.audio_badge):
            badges.addWidget(badge)
        badges.addStretch(1)

        # --- Actions -----------------------------------------------------
        self.favorite_button = ActionButton("Favori", "heart", palette, tooltip="Ajouter ou retirer des favoris (F)")
        self.favorite_button.clicked.connect(self.favoriteToggled)
        self.image_button = ActionButton("Image", "image", palette, tooltip="Choisir la pochette")
        self.image_button.clicked.connect(self.coverRequested)
        self.sound_button = ActionButton("Fichier son", "music", palette, tooltip="Associer un autre mp3")
        self.sound_button.clicked.connect(self.soundRequested)
        self.delete_button = ActionButton("Supprimer", "trash", palette, "danger", tooltip="Supprimer (Suppr)")
        self.delete_button.clicked.connect(self.deleteRequested)

        actions = QGridLayout()
        actions.setSpacing(8)
        actions.addWidget(self.favorite_button, 0, 0)
        actions.addWidget(self.image_button, 0, 1)
        actions.addWidget(self.sound_button, 1, 0)
        actions.addWidget(self.delete_button, 1, 1)

        # --- Déplacement -------------------------------------------------
        self.up_button = IconButton("arrow-up", palette, "Monter (Ctrl+↑)")
        self.up_button.clicked.connect(lambda: self.moveRequested.emit("up"))
        self.down_button = IconButton("arrow-down", palette, "Descendre (Ctrl+↓)")
        self.down_button.clicked.connect(lambda: self.moveRequested.emit("down"))
        self.out_button = IconButton("outdent", palette, "Sortir du menu (Ctrl+←)")
        self.out_button.clicked.connect(lambda: self.moveRequested.emit("out"))

        move_row = QHBoxLayout()
        move_row.setSpacing(4)
        move_row.addWidget(QLabel("Déplacer"))
        move_row.addStretch(1)
        move_row.addWidget(self.up_button)
        move_row.addWidget(self.down_button)
        move_row.addWidget(self.out_button)

        # --- Lecteur -----------------------------------------------------
        self.player = PlayerBar(palette)

        # --- Assemblage --------------------------------------------------
        self.body = QWidget()
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(12)
        body_layout.addLayout(cover_row)
        body_layout.addWidget(SectionTitle("Titre"))
        body_layout.addWidget(self.title_field)
        body_layout.addWidget(self.counter)
        body_layout.addLayout(badges)
        body_layout.addSpacing(2)
        body_layout.addWidget(SectionTitle("Actions"))
        body_layout.addLayout(actions)
        body_layout.addLayout(move_row)
        body_layout.addSpacing(2)
        body_layout.addWidget(SectionTitle("Écoute"))
        body_layout.addWidget(self.player)

        self.placeholder = QLabel(
            "Sélectionnez un menu ou un son\ndans la playlist pour l'éditer."
        )
        self.placeholder.setObjectName("Hint")
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setWordWrap(True)

        frame = QFrame()
        frame.setObjectName("Panel")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(16, 16, 16, 16)
        frame_layout.setSpacing(10)
        frame_layout.addWidget(self.body)
        frame_layout.addWidget(self.placeholder)
        frame_layout.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

        self.show_item(None)

    # -- thème ------------------------------------------------------------

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self.cover.set_palette(palette)
        for button in (
            self.favorite_button,
            self.image_button,
            self.sound_button,
            self.delete_button,
        ):
            button.set_palette(palette)
        for button in (self.up_button, self.down_button, self.out_button):
            button.set_palette(palette)
        self.player.set_palette(palette)
        self._sync_favorite_icon()

    # -- contenu ----------------------------------------------------------

    def show_item(self, item: dict | None, can_move: tuple[bool, bool, bool] = (False, False, False)) -> None:
        self._item = item
        self.body.setVisible(item is not None)
        self.placeholder.setVisible(item is None)
        if item is None:
            self.player.set_source(None)
            return

        self._suppress = True
        self.title_field.setText(item.get("title", ""))
        self._suppress = False
        self._update_counter()

        self.cover.set_cover(self.thumbs.get(item, theme.COVER_SIZE, radius=20))
        self.kind_badge.setText(model.describe(item))

        is_sound = model.is_sound(item.get("type", 0))
        uuid = item.get("uuid", "")
        self.file_badge.setText(f"{uuid}.{'mp3' if is_sound else 'jpg'}" if uuid else "sans fichier")
        self.file_badge.setToolTip(item.get("soundpath") or item.get("imagepath") or "")

        cover_data = media.image_bytes(item)
        if cover_data is None:
            self.image_badge.setText("sans image")
            self.image_badge.setToolTip("Aucune pochette : la Merlin affichera une vignette vide.")
        else:
            description = media.describe_image(cover_data)
            self.image_badge.setText(f"image {description}")
            if "progressif" in description:
                self.image_badge.setToolTip(
                    "JPEG progressif : ce format n'est pas lu par toutes les Merlin.\n"
                    "Merlinator le convertira à l'export."
                )
            else:
                self.image_badge.setToolTip("Convertie en 128×128 à l'export.")

        self.audio_badge.setVisible(is_sound)
        if is_sound:
            description = conformity.describe_sound(item)
            self.audio_badge.setText(description)
            deviations = self._audio_deviations(item)
            if deviations:
                listing = "\n".join(f"— {item_detail}" for item_detail in deviations)
                self.audio_badge.setToolTip(
                    "Écarts au profil attendu par la Merlin :\n" + listing
                )
            else:
                self.audio_badge.setToolTip("Conforme au profil attendu par la Merlin.")

        self.sound_button.setVisible(is_sound)
        self.favorite_button.setEnabled(is_sound)
        self._sync_favorite_icon()

        up, down, out = can_move
        self.up_button.setEnabled(up)
        self.down_button.setEnabled(down)
        self.out_button.setEnabled(out)

        if is_sound:
            path = media.sound_file(item, self._temp_dir)
            missing = "" if path else f"Fichier introuvable : {uuid}.mp3"
            self.player.set_source(path, missing or item.get("title", ""))
        else:
            self.player.set_source(None, "Un menu n'a pas de son")

    def _audio_deviations(self, item: dict) -> list[str]:
        probe = media.sound_probe(item)
        if probe is None:
            return ["fichier introuvable"]
        from . import mp3

        info = mp3.read_info(*probe)
        if info is None:
            return ["ce n'est pas un MP3 exploitable"]
        return conformity.audio_deviations(info)

    def refresh_cover(self) -> None:
        if self._item is not None:
            self.cover.set_cover(self.thumbs.get(self._item, theme.COVER_SIZE, radius=20))

    def focus_title(self) -> None:
        self.title_field.setFocus()
        self.title_field.selectAll()

    # -- interne ----------------------------------------------------------

    def _on_title_edited(self, text: str) -> None:
        if self._suppress:
            return
        clipped = playlist_io.truncate_utf8(text, model.MAX_TITLE_BYTES)
        if clipped != text:
            self._suppress = True
            self.title_field.setText(clipped)
            self._suppress = False
            text = clipped
        self._update_counter()
        self.titleEdited.emit(text)

    def _update_counter(self) -> None:
        used = playlist_io.utf8_length(self.title_field.text())
        limit = model.MAX_TITLE_BYTES
        self.counter.setText(f"{used} / {limit} octets")
        color = self.palette_.danger if used > limit * 0.9 else self.palette_.dim
        self.counter.setStyleSheet(f"color: {color};")

    def _sync_favorite_icon(self) -> None:
        favorite = bool(self._item and self._item.get("favorite"))
        self.favorite_button.setText("Retirer des favoris" if favorite else "Favori")
        self.favorite_button._name = "heart-filled" if favorite else "heart"
        self.favorite_button._variant = "primary" if favorite else "default"
        self.favorite_button.setProperty("variant", self.favorite_button._variant)
        self.favorite_button.style().unpolish(self.favorite_button)
        self.favorite_button.style().polish(self.favorite_button)
        self.favorite_button._refresh()
