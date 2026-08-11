# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Boîtes de dialogue de l'application."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import __version__, conformity, icons, plural, theme
from .widgets import ActionButton


def _box(parent: QWidget, icon, title: str, text: str, detail: str = "") -> QMessageBox:
    box = QMessageBox(parent)
    box.setIcon(icon)
    box.setWindowTitle(title)
    box.setText(f"<b>{text}</b>")
    if detail:
        box.setInformativeText(detail)
    return box


def ask_merge(parent: QWidget) -> str | None:
    """Combiner la playlist importée avec la courante, ou la remplacer ?"""
    box = _box(
        parent,
        QMessageBox.Question,
        "Une playlist est déjà ouverte",
        "Que faire de la playlist importée ?",
        "« Combiner » ajoute les nouveaux éléments à la suite de la playlist "
        "courante. « Remplacer » repart de zéro.",
    )
    combine = box.addButton("Combiner", QMessageBox.AcceptRole)
    replace = box.addButton("Remplacer", QMessageBox.DestructiveRole)
    box.addButton("Annuler", QMessageBox.RejectRole)
    box.setDefaultButton(combine)
    box.exec()
    clicked = box.clickedButton()
    if clicked is combine:
        return "merge"
    if clicked is replace:
        return "replace"
    return None


def confirm_delete(parent: QWidget, label: str, children: int) -> bool:
    detail = (
        f"Ce menu contient {children} élément{'s' if children > 1 else ''}, "
        "qui seront supprimés eux aussi."
        if children
        else "Cette action est définitive : Merlinator n'a pas de fonction « annuler »."
    )
    box = _box(parent, QMessageBox.Warning, "Confirmer la suppression", f"Supprimer « {label} » ?", detail)
    delete = box.addButton("Supprimer", QMessageBox.DestructiveRole)
    cancel = box.addButton("Annuler", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is delete


def confirm_quit(parent: QWidget, dirty: bool) -> bool:
    if not dirty:
        return True
    box = _box(
        parent,
        QMessageBox.Warning,
        "Quitter Merlinator",
        "Des modifications n'ont pas été enregistrées.",
        "Elles seront perdues si vous quittez maintenant.",
    )
    quit_button = box.addButton("Quitter sans enregistrer", QMessageBox.DestructiveRole)
    cancel = box.addButton("Rester", QMessageBox.RejectRole)
    box.setDefaultButton(cancel)
    box.exec()
    return box.clickedButton() is quit_button


def report_missing(parent: QWidget, missing: list[str]) -> None:
    if not missing:
        return
    box = _box(
        parent,
        QMessageBox.Warning,
        "Fichiers introuvables",
        f"{plural(len(missing), 'fichier')} n’a pas pu être exporté."
        if len(missing) == 1
        else f"{plural(len(missing), 'fichier')} n’ont pas pu être exportés.",
        "L'archive a été créée sans eux. Vérifiez que les images et les sons "
        "sont toujours à leur emplacement d'origine.",
    )
    box.setDetailedText("\n".join(missing))
    box.exec()


def ask_without_ffmpeg(parent: QWidget, to_convert: int, ready: int) -> bool:
    """ffmpeg manque alors qu'une conversion serait nécessaire.

    Renvoie ``True`` s'il faut ajouter malgré tout les fichiers déjà au format.
    """
    detail = (
        "Merlinator s'appuie sur ffmpeg pour convertir les autres formats en "
        "MP3. Installez-le depuis ffmpeg.org et assurez-vous qu'il est "
        "accessible depuis le PATH, puis réessayez."
    )
    box = _box(
        parent,
        QMessageBox.Warning,
        "ffmpeg est introuvable",
        f"{plural(to_convert, 'fichier')} n’est pas un MP3 et ne peut pas être converti."
        if to_convert == 1
        else f"{plural(to_convert, 'fichier')} ne sont pas des MP3 et ne peuvent pas "
        "être convertis.",
        detail,
    )
    if ready == 0:
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        return False

    keep = box.addButton(
        f"Ajouter seulement {plural(ready, 'MP3', 'MP3')}", QMessageBox.AcceptRole
    )
    box.addButton("Annuler", QMessageBox.RejectRole)
    box.setDefaultButton(keep)
    box.exec()
    return box.clickedButton() is keep


def warn(parent: QWidget, title: str, text: str, detail: str = "") -> None:
    _box(parent, QMessageBox.Warning, title, text, detail).exec()


def inform(parent: QWidget, title: str, text: str, detail: str = "") -> None:
    _box(parent, QMessageBox.Information, title, text, detail).exec()


class ConformityDialog(QDialog):
    """Bilan des fichiers avant écriture sur la carte micro-SD.

    Renvoie ``"convert"`` (corriger puis exporter), ``"as-is"`` (exporter tel
    quel) ou ``None`` si l'utilisateur renonce.
    """

    _LEVEL_ICONS = {
        conformity.MISSING: ("warning", "danger"),
        conformity.UNREADABLE: ("warning", "danger"),
        conformity.DEVIATION: ("info", "folder"),
    }

    def __init__(self, parent: QWidget, report: conformity.Report, palette: theme.Palette):
        super().__init__(parent)
        self.report = report
        self.palette_ = palette
        self.choice: str | None = None

        self.setWindowTitle("Contrôle avant export")
        self.setMinimumSize(660, 420)

        heading = QLabel("<b>Conformité des fichiers</b>")
        summary = QLabel(report.summary())
        summary.setObjectName("Hint")
        summary.setWordWrap(True)

        table = QTreeWidget()
        table.setObjectName("ReportTable")
        table.setColumnCount(3)
        table.setHeaderLabels(["Fichier", "Constat", "Action"])
        table.setRootIsDecorated(False)
        table.setAlternatingRowColors(False)
        table.setUniformRowHeights(True)
        for finding in sorted(report.findings, key=lambda f: (f.level != conformity.MISSING, f.kind)):
            row = QTreeWidgetItem([finding.filename, finding.detail, finding.action])
            name, tint = self._LEVEL_ICONS.get(finding.level, ("info", "dim"))
            row.setIcon(0, icons.icon(name, getattr(palette, tint), 15))
            row.setToolTip(0, f"{finding.kind.capitalize()} de « {finding.title} »")
            row.setToolTip(1, finding.detail)  # la colonne est souvent trop étroite
            row.setToolTip(2, finding.detail)
            table.addTopLevelItem(row)
        table.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        table.header().setSectionResizeMode(1, QHeaderView.Stretch)
        table.header().setSectionResizeMode(2, QHeaderView.ResizeToContents)

        note = QLabel(self._note())
        note.setObjectName("Hint")
        note.setWordWrap(True)
        note.setTextFormat(Qt.RichText)

        # Seul le ré-encodage des sons se décide ici : noms, étiquettes et
        # pochettes sont corrigés dans tous les cas, l'enceinte ne saurait s'en
        # passer. Sans son à ré-encoder, le choix n'a plus lieu d'être.
        reencoding = bool(report.audio_fix)
        convert = ActionButton("Tout convertir puis exporter", "export", palette, "primary")
        convert.clicked.connect(lambda: self._choose("convert"))
        plain = ActionButton(
            "Ne pas ré-encoder les sons" if reencoding else "Exporter",
            "archive",
            palette,
            "default" if reencoding else "primary",
        )
        plain.clicked.connect(lambda: self._choose("as-is"))
        cancel = ActionButton("Annuler", "close", palette)
        cancel.clicked.connect(self.reject)

        convert.setVisible(reencoding)
        convert.setDefault(reencoding)
        plain.setDefault(not reencoding)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(plain)
        buttons.addWidget(convert)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(summary)
        layout.addWidget(table, 1)
        layout.addWidget(note)
        layout.addLayout(buttons)

    def _note(self) -> str:
        pieces = []
        if self.report.title_fix:
            pieces.append(
                "Les accents des titres signalés sont recomposés : décomposés, "
                "l'enceinte dessine un carré à la place."
            )
        if self.report.name_fix:
            pieces.append(
                "Les noms de fichiers signalés sont remis à la forme que la carte "
                "impose, sans quoi l'enceinte ne les retrouverait pas."
            )
        if self.report.tag_fix:
            pieces.append(
                "Les étiquettes ID3 hors gabarit sont retirées — c'est ce qui fait "
                "redémarrer l'enceinte. Le son n'est pas ré-encodé pour autant."
            )
        if self.report.image_fix:
            pieces.append(
                "Les images seront recadrées et réencodées en JPEG 128×128 non progressif."
            )
        if self.report.audio_fix:
            pieces.append(
                f"Les sons seront ré-encodés en MP3 {conformity.REFERENCE_BITRATE} kb/s "
                "stéréo 44,1 kHz avec ffmpeg."
            )
        elif not conformity.audio_conversion_available() and any(
            f.kind == "son" and f.level != conformity.MISSING for f in self.report.findings
        ):
            pieces.append(
                "<b>ffmpeg est introuvable</b> : les sons ne peuvent pas être convertis "
                "automatiquement. Installez-le puis relancez l'export, ou corrigez les "
                "fichiers vous-même."
            )
        pieces.append(
            "Les pochettes sont mises au format dans tous les cas — sans quoi "
            "l'enceinte ne les afficherait pas. Les fichiers d'origine, eux, ne "
            "sont jamais modifiés."
        )
        return " ".join(pieces)

    def _choose(self, value: str) -> None:
        self.choice = value
        self.accept()


def check_conformity(
    parent: QWidget, report: conformity.Report, palette: theme.Palette
) -> str | None:
    """Affiche le bilan si nécessaire ; renvoie le choix de l'utilisateur."""
    if report.clean:
        return "as-is"
    dialog = ConformityDialog(parent, report, palette)
    if dialog.exec() != QDialog.Accepted:
        return None
    return dialog.choice


def _human(size: float) -> str:
    for unit in ("o", "ko", "Mo", "Go"):
        if size < 1024 or unit == "Go":
            return f"{size:.0f} o" if unit == "o" else f"{size:.1f} {unit}"
        size /= 1024
    return ""


class CleanupDialog(QDialog):
    """Sons et images d'une carte que sa playlist ne désigne plus.

    Renvoie ``True`` s'il faut les mettre de côté.
    """

    def __init__(self, parent: QWidget, orphans: list[Path], palette: theme.Palette):
        super().__init__(parent)
        self.orphans = orphans

        self.setWindowTitle("Nettoyer la carte")
        self.setMinimumSize(620, 400)

        total = sum(path.stat().st_size for path in orphans)
        heading = QLabel("<b>Fichiers que la playlist ne désigne plus</b>")
        summary = QLabel(
            f"{plural(len(orphans), 'fichier')} "
            f"{'occupe' if len(orphans) == 1 else 'occupent'} {_human(total)} "
            "sans que l'enceinte y touche jamais."
        )
        summary.setObjectName("Hint")
        summary.setWordWrap(True)

        table = QTreeWidget()
        table.setObjectName("ReportTable")
        table.setColumnCount(2)
        table.setHeaderLabels(["Fichier", "Taille"])
        table.setRootIsDecorated(False)
        table.setUniformRowHeights(True)
        for path in orphans:
            row = QTreeWidgetItem([path.name, _human(path.stat().st_size)])
            son = path.suffix.lower() == ".mp3"
            row.setIcon(0, icons.icon("note" if son else "image", palette.dim, 15))
            table.addTopLevelItem(row)
        table.header().setSectionResizeMode(0, QHeaderView.Stretch)
        table.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)

        note = QLabel(
            "Ils viennent des sons renommés au fil des exports : l'ancien fichier "
            "reste sur la carte, ignoré par l'enceinte mais encombrant.<br>"
            "Merlinator les <b>déplace</b> vers un dossier de votre choix plutôt que "
            "de les effacer — la carte est libérée, et rien n'est perdu tant que ce "
            "dossier existe.<br>"
            "<b>playlist.bin, sleep.cfg, wifi.cfg</b> et le dossier <b>default</b> "
            "ne sont jamais touchés : l'enceinte en a besoin."
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)
        note.setTextFormat(Qt.RichText)

        move = ActionButton("Mettre de côté…", "export", palette, "primary")
        move.clicked.connect(self.accept)
        move.setDefault(True)
        cancel = ActionButton("Ne rien faire", "close", palette)
        cancel.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(move)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(summary)
        layout.addWidget(table, 1)
        layout.addWidget(note)
        layout.addLayout(buttons)


def confirm_cleanup(parent: QWidget, orphans: list[Path], palette: theme.Palette) -> bool:
    """Montre les orphelins ; renvoie ``True`` s'il faut les mettre de côté."""
    return CleanupDialog(parent, orphans, palette).exec() == QDialog.Accepted


def about(parent: QWidget) -> None:
    box = QMessageBox(parent)
    box.setWindowTitle("À propos de Merlinator")
    box.setTextFormat(Qt.RichText)
    box.setText(
        f"<h3 style='margin-bottom:2px'>Merlinator {__version__}</h3>"
        "<p style='margin-top:0'>Éditeur de playlist pour l'enceinte Merlin "
        "de La Chouette Radio (Bayard / Radio France).</p>"
    )
    box.setInformativeText(
        "<p><b>Crédits</b><br>"
        "• <b>Cyril Joder</b> (<i>djokeur</i>) — version d'origine, 2022 : "
        "rétro-ingénierie du format <tt>playlist.bin</tt> et première interface.<br>"
        "• <b>Semtex</b> — refonte 2.0 : interface PySide6, contrôle du format "
        "des fichiers et corrections de conformité pour la carte micro-SD.</p>"
        "<p><b>Rappels utiles</b><br>"
        "• Les images doivent être des JPEG 128×128 non progressifs — Merlinator "
        "s'en charge à l'export.<br>"
        "• Les sons doivent être des MP3 stéréo 128 kb/s, 44,1 kHz, sans "
        "étiquette ID3 volumineuse.<br>"
        "• Les fichiers sont nommés par identifiant, comme ceux d'origine ; les "
        "titres sont limités à 66 octets.<br>"
        "• Sauvegardez le contenu d'origine de la carte micro-SD avant toute "
        "modification.</p>"
        "<p style='color:gray'>Refonte 2.0 menée avec l'assistance de Claude "
        "(Anthropic).<br>Publié sous licence MIT.</p>"
    )
    box.exec()


SHORTCUTS = [
    ("Ctrl+N", "Nouvelle playlist"),
    ("Ctrl+O", "Ouvrir une session"),
    ("Ctrl+S", "Enregistrer la session"),
    ("Ctrl+Maj+S", "Enregistrer la session sous…"),
    ("Ctrl+I", "Importer une playlist ou une archive"),
    ("Ctrl+E", "Exporter playlist.bin"),
    ("Ctrl+Maj+E", "Exporter une archive zip"),
    ("Ctrl+F", "Rechercher"),
    ("Ctrl+M", "Nouveau menu"),
    ("Ctrl+L", "Ajouter des sons ou des vidéos"),
    ("F2", "Renommer l'élément sélectionné"),
    ("F", "Ajouter / retirer des favoris"),
    ("Suppr", "Supprimer l'élément sélectionné"),
    ("Ctrl+↑ / ↓", "Monter / descendre l'élément"),
    ("Ctrl+←", "Sortir l'élément de son menu"),
    ("Espace", "Lire / mettre en pause"),
]


def shortcuts(parent: QWidget) -> None:
    rows = "".join(
        f"<tr><td style='padding:3px 18px 3px 0'><b>{key}</b></td>"
        f"<td style='padding:3px 0'>{label}</td></tr>"
        for key, label in SHORTCUTS
    )
    box = QMessageBox(parent)
    box.setWindowTitle("Raccourcis clavier")
    box.setTextFormat(Qt.RichText)
    box.setText("<h3>Raccourcis clavier</h3>")
    # Le texte principal est rendu tout en gras : la table va en secondaire.
    box.setInformativeText(f"<table>{rows}</table>")
    box.exec()
