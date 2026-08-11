# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Lecteur d'écoute intégré, appuyé sur Qt Multimedia."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
)

from . import icons, theme

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

    AUDIO_AVAILABLE = True
except ImportError:  # pragma: no cover - dépend de l'installation de Qt
    AUDIO_AVAILABLE = False


def format_time(milliseconds: int) -> str:
    seconds = max(0, milliseconds) // 1000
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class PlayerBar(QFrame):
    """Barre d'écoute : lecture/pause, progression, volume."""

    def __init__(self, palette: theme.Palette, parent=None):
        super().__init__(parent)
        self.palette_ = palette
        self.setObjectName("Card")
        self._source: Path | None = None
        self._seeking = False

        from .widgets import IconButton  # import différé : évite une boucle

        self.play_button = IconButton("play", palette, tooltip="Lire / Pause (Espace)", size=22)
        self.play_button.setFixedSize(42, 42)
        self.play_button.clicked.connect(self.toggle)

        self.stop_button = IconButton("stop", palette, tooltip="Arrêter")
        self.stop_button.clicked.connect(self.stop)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.slider.sliderPressed.connect(self._begin_seek)
        self.slider.sliderReleased.connect(self._end_seek)

        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setObjectName("Hint")
        self.time_label.setMinimumWidth(92)
        self.time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.volume_icon = QLabel()
        self.volume_icon.setPixmap(icons.pixmap("volume", palette.dim, 16))
        self.volume = QSlider(Qt.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(80)
        self.volume.setFixedWidth(74)
        self.volume.valueChanged.connect(self._apply_volume)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(10)
        top.addWidget(self.play_button)
        top.addWidget(self.stop_button)
        top.addWidget(self.slider, 1)
        top.addWidget(self.time_label)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(2, 0, 2, 0)
        bottom.setSpacing(6)
        self.status = QLabel("Aucun son sélectionné")
        self.status.setObjectName("Hint")
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.volume_icon)
        bottom.addWidget(self.volume)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)
        layout.addLayout(top)
        layout.addLayout(bottom)

        if AUDIO_AVAILABLE:
            self.audio = QAudioOutput()
            self.audio.setVolume(0.8)
            self.player = QMediaPlayer()
            self.player.setAudioOutput(self.audio)
            self.player.positionChanged.connect(self._on_position)
            self.player.durationChanged.connect(self._on_duration)
            self.player.playbackStateChanged.connect(self._sync_play_icon)
        else:
            self.player = None
            self.audio = None
            self.status.setText("Lecture audio indisponible (Qt Multimedia absent)")

        self.set_source(None)

    # -- thème ------------------------------------------------------------

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self.play_button.set_palette(palette)
        self.stop_button.set_palette(palette)
        self.volume_icon.setPixmap(icons.pixmap("volume", palette.dim, 16))
        self._sync_play_icon()

    # -- source -----------------------------------------------------------

    def set_source(self, path: Path | None, label: str = "") -> None:
        self.stop()
        self._source = path
        enabled = bool(path) and AUDIO_AVAILABLE
        self.play_button.setEnabled(enabled)
        self.stop_button.setEnabled(False)
        self.slider.setEnabled(enabled)
        self.slider.setValue(0)
        self.slider.setRange(0, 0)
        self.time_label.setText("00:00 / 00:00")

        if not AUDIO_AVAILABLE:
            return
        if path is None:
            self.player.setSource(QUrl())
            self.status.setText(label or "Aucun son sélectionné")
        else:
            self.player.setSource(QUrl.fromLocalFile(str(path)))
            self.status.setText(label or path.name)

    # -- commandes --------------------------------------------------------

    def toggle(self) -> None:
        if not AUDIO_AVAILABLE or self._source is None:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def play(self) -> None:
        if AUDIO_AVAILABLE and self._source is not None:
            self.player.play()

    def stop(self) -> None:
        if AUDIO_AVAILABLE and self.player is not None:
            self.player.stop()
            self.slider.setValue(0)

    # -- synchronisation --------------------------------------------------

    def _apply_volume(self, value: int) -> None:
        if self.audio is not None:
            self.audio.setVolume(value / 100)
        name = "muted" if value == 0 else "volume"
        self.volume_icon.setPixmap(icons.pixmap(name, self.palette_.dim, 16))

    def _begin_seek(self) -> None:
        self._seeking = True

    def _end_seek(self) -> None:
        self._seeking = False
        if AUDIO_AVAILABLE:
            self.player.setPosition(self.slider.value())

    def _on_position(self, position: int) -> None:
        if not self._seeking:
            self.slider.setValue(position)
        self._update_time(position, self.player.duration())

    def _on_duration(self, duration: int) -> None:
        self.slider.setRange(0, max(0, duration))
        self._update_time(self.player.position(), duration)

    def _update_time(self, position: int, duration: int) -> None:
        self.time_label.setText(f"{format_time(position)} / {format_time(duration)}")

    def _sync_play_icon(self, *_) -> None:
        playing = (
            AUDIO_AVAILABLE
            and self.player is not None
            and self.player.playbackState() == QMediaPlayer.PlayingState
        )
        self.play_button.set_icon("pause" if playing else "play")
        self.stop_button.setEnabled(
            AUDIO_AVAILABLE
            and self.player is not None
            and self.player.playbackState() != QMediaPlayer.StoppedState
        )
