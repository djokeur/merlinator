# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Fenêtre principale de Merlinator."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressDialog,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import (
    conformity,
    dialogs,
    icons,
    media,
    model,
    names,
    playlist_io,
    plural,
    theme,
    tree,
)
from .inspector import Inspector
from .widgets import ActionButton, EmptyState, IconButton, SectionTitle

SESSION_FILTER = "Session Merlinator (*.json)"
PLAYLIST_FILTER = "Playlist Merlin (*.bin)"
ARCHIVE_FILTER = "Archive zip (*.zip)"
IMPORT_FILTER = "Playlist ou archive (*.bin *.zip);;Playlist Merlin (*.bin);;Archive zip (*.zip)"


def _copy_summary(result: media.ExportResult) -> str:
    """Complément de message : ce qui a été écrit, ce qui était déjà en place."""
    if not result.written and not result.unchanged:
        return ""
    pieces = []
    if result.written:
        pieces.append(f"{plural(result.written, 'fichier')} écrits")
    if result.unchanged:
        pieces.append(f"{result.unchanged} déjà à jour")
    return " · " + ", ".join(pieces)


class MainWindow(QMainWindow):

    def __init__(self, theme_name: str = "light"):
        super().__init__()
        self.palette_ = theme.THEMES[theme_name]
        self.thumbs = media.ThumbnailCache(self.palette_)
        self.specials: list[dict] = []
        self.session_path: Path | None = None
        self.playlist_dir: Path | None = None
        self.dirty = False

        self.setWindowTitle("Merlinator")
        self.resize(1220, 780)
        self.setMinimumSize(940, 620)

        self._build_header()
        self._build_content()
        self._build_statusbar()

        root = QWidget()
        root.setObjectName("Root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.header)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self._build_actions()
        self.apply_theme(theme_name)
        self._show_empty_state()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_header(self) -> None:
        self.header = QFrame()
        self.header.setObjectName("Header")
        self.header.setFixedHeight(66)

        self.logo = QLabel()
        self.app_name = QLabel("Merlinator")
        self.app_name.setObjectName("AppName")
        self.session_label = QLabel("Aucune playlist ouverte")
        self.session_label.setObjectName("SessionName")

        identity = QVBoxLayout()
        identity.setContentsMargins(0, 0, 0, 0)
        identity.setSpacing(0)
        identity.addWidget(self.app_name)
        identity.addWidget(self.session_label)

        self.new_button = ActionButton("Nouvelle", "new-file", self.palette_, tooltip="Nouvelle playlist (Ctrl+N)")
        self.open_button = ActionButton("Ouvrir", "open", self.palette_, tooltip="Ouvrir une session (Ctrl+O)")
        self.save_button = ActionButton("Enregistrer", "save", self.palette_, tooltip="Enregistrer la session (Ctrl+S)")
        self.import_button = ActionButton("Importer", "import", self.palette_, tooltip="Importer playlist.bin ou une archive (Ctrl+I)")
        self.export_button = ActionButton("Exporter", "export", self.palette_, "primary", tooltip="Exporter vers la carte micro-SD")

        self.export_menu = QMenu(self)
        self.export_menu.addAction("Exporter playlist.bin…", self.export_playlist)
        self.export_menu.addAction("Exporter une archive zip…", self.export_archive)
        self.export_button.setMenu(self.export_menu)

        self.theme_button = IconButton("moon", self.palette_, "Basculer en thème sombre")
        self.theme_button.clicked.connect(self.toggle_theme)
        self.help_button = IconButton("info", self.palette_, "Aide et raccourcis")
        self.help_menu = QMenu(self)
        self.help_menu.addAction("Raccourcis clavier", lambda: dialogs.shortcuts(self))
        self.help_menu.addAction("Dossier des fichiers convertis", self.open_conversions_folder)
        self.help_menu.addAction("Nettoyer la carte micro-SD…", self.clean_card)
        self.help_menu.addAction("À propos de Merlinator", lambda: dialogs.about(self))
        self.help_button.setMenu(self.help_menu)

        layout = QHBoxLayout(self.header)
        layout.setContentsMargins(18, 0, 14, 0)
        layout.setSpacing(8)
        layout.addWidget(self.logo)
        layout.addSpacing(4)
        layout.addLayout(identity)
        layout.addStretch(1)
        layout.addWidget(self.new_button)
        layout.addWidget(self.open_button)
        layout.addWidget(self.save_button)
        layout.addSpacing(6)
        layout.addWidget(self.import_button)
        layout.addWidget(self.export_button)
        layout.addSpacing(6)
        layout.addWidget(self.theme_button)
        layout.addWidget(self.help_button)

        self.new_button.clicked.connect(self.new_playlist)
        self.open_button.clicked.connect(self.open_session)
        self.save_button.clicked.connect(self.save_session)
        self.import_button.clicked.connect(self.import_playlist)

    def _build_content(self) -> None:
        self.stack = QStackedWidget()

        self.empty_state = EmptyState(self.palette_)
        self.empty_state.import_button.clicked.connect(self.import_playlist)
        self.empty_state.new_button.clicked.connect(self.new_playlist)
        self.empty_state.open_button.clicked.connect(self.open_session)

        # --- Playlist ----------------------------------------------------
        self.tree = tree.PlaylistTree(self.palette_, self.thumbs)
        self.tree.itemSelectionChanged.connect(self.on_selection_changed)
        self.tree.structureChanged.connect(self.on_structure_changed)
        self.tree.itemDoubleClicked.connect(self.on_tree_double_click)
        self.tree.mousePressEvent = self._tree_mouse_press  # type: ignore[assignment]
        self._tree_base_press = tree.PlaylistTree.mousePressEvent

        self.search = QLineEdit()
        self.search.setObjectName("SearchField")
        self.search.setPlaceholderText("Rechercher un titre ou un fichier…")
        self.search.setClearButtonEnabled(True)
        self.search_action = self.search.addAction(
            icons.icon("search", self.palette_.dim, 16), QLineEdit.LeadingPosition
        )
        self.search.textChanged.connect(self.on_search)

        self.add_menu_button = ActionButton("Menu", "folder-plus", self.palette_, tooltip="Nouveau menu (Ctrl+M)")
        self.add_menu_button.clicked.connect(self.add_menu)
        self.add_sound_button = ActionButton(
            "Sons",
            "music-plus",
            self.palette_,
            tooltip="Ajouter des sons ou des vidéos — convertis en MP3 au besoin (Ctrl+L)",
        )
        self.add_sound_button.clicked.connect(self.add_sounds)

        playlist_header = QHBoxLayout()
        playlist_header.setSpacing(8)
        playlist_header.addWidget(SectionTitle("Playlist"))
        playlist_header.addStretch(1)
        playlist_header.addWidget(self.add_menu_button)
        playlist_header.addWidget(self.add_sound_button)

        playlist_panel = QFrame()
        playlist_panel.setObjectName("Panel")
        playlist_layout = QVBoxLayout(playlist_panel)
        playlist_layout.setContentsMargins(14, 12, 8, 12)
        playlist_layout.setSpacing(10)
        playlist_layout.addLayout(playlist_header)
        playlist_layout.addWidget(self.search)
        playlist_layout.addWidget(self.tree, 1)

        # --- Favoris -----------------------------------------------------
        self.favorites = tree.FavoritesList(self.palette_, self.thumbs)
        self.favorites.addRequested.connect(self.add_to_favorites)
        self.favorites.orderChanged.connect(self.mark_dirty)
        self.favorites.itemSelectionChanged.connect(self.on_favorite_selected)

        self.fav_title = SectionTitle("Favoris")
        self.fav_up = IconButton("arrow-up", self.palette_, "Monter dans les favoris")
        self.fav_up.clicked.connect(lambda: self.move_favorite(-1))
        self.fav_down = IconButton("arrow-down", self.palette_, "Descendre dans les favoris")
        self.fav_down.clicked.connect(lambda: self.move_favorite(1))
        self.fav_remove = IconButton("close", self.palette_, "Retirer des favoris")
        self.fav_remove.clicked.connect(self.remove_selected_favorite)

        fav_header = QHBoxLayout()
        fav_header.setSpacing(4)
        fav_header.addWidget(self.fav_title)
        fav_header.addStretch(1)
        fav_header.addWidget(self.fav_up)
        fav_header.addWidget(self.fav_down)
        fav_header.addWidget(self.fav_remove)

        self.fav_hint = QLabel("Glissez un son ici pour en faire un favori.")
        self.fav_hint.setObjectName("Hint")
        self.fav_hint.setAlignment(Qt.AlignCenter)

        favorites_panel = QFrame()
        favorites_panel.setObjectName("Panel")
        fav_layout = QVBoxLayout(favorites_panel)
        fav_layout.setContentsMargins(14, 12, 8, 12)
        fav_layout.setSpacing(8)
        fav_layout.addLayout(fav_header)
        fav_layout.addWidget(self.fav_hint)
        fav_layout.addWidget(self.favorites, 1)

        left = QSplitter(Qt.Vertical)
        left.setChildrenCollapsible(False)
        left.addWidget(playlist_panel)
        left.addWidget(favorites_panel)
        left.setSizes([520, 240])

        # --- Inspecteur --------------------------------------------------
        self.inspector = Inspector(self.palette_, self.thumbs)
        self.inspector.titleEdited.connect(self.on_title_edited)
        self.inspector.coverRequested.connect(self.choose_cover)
        self.inspector.soundRequested.connect(self.choose_sound)
        self.inspector.deleteRequested.connect(self.delete_selected)
        self.inspector.favoriteToggled.connect(self.toggle_favorite)
        self.inspector.moveRequested.connect(self.move_selected)

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(left)
        self.splitter.addWidget(self.inspector)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setSizes([720, 380])

        editor = QWidget()
        editor_layout = QVBoxLayout(editor)
        editor_layout.setContentsMargins(14, 12, 14, 6)
        editor_layout.addWidget(self.splitter)

        self.stack.addWidget(self.empty_state)
        self.stack.addWidget(editor)

    def _build_statusbar(self) -> None:
        bar = QStatusBar()
        bar.setSizeGripEnabled(False)
        self.counts_label = QLabel("")
        self.path_label = QLabel("")
        self.path_label.setObjectName("Hint")
        bar.addWidget(self.counts_label)
        bar.addPermanentWidget(self.path_label)
        self.setStatusBar(bar)

    def _build_actions(self) -> None:
        def add(shortcut: str, slot, context=Qt.ApplicationShortcut) -> QAction:
            action = QAction(self)
            action.setShortcut(QKeySequence(shortcut))
            action.setShortcutContext(context)
            action.triggered.connect(slot)
            self.addAction(action)
            return action

        add("Ctrl+N", self.new_playlist)
        add("Ctrl+O", self.open_session)
        add("Ctrl+S", self.save_session)
        add("Ctrl+Shift+S", self.save_session_as)
        add("Ctrl+I", self.import_playlist)
        add("Ctrl+E", self.export_playlist)
        add("Ctrl+Shift+E", self.export_archive)
        add("Ctrl+M", self.add_menu)
        add("Ctrl+L", self.add_sounds)
        add("Ctrl+F", lambda: (self.search.setFocus(), self.search.selectAll()))
        add("F2", self.inspector.focus_title)
        add("Ctrl+Up", lambda: self.move_selected("up"))
        add("Ctrl+Down", lambda: self.move_selected("down"))
        add("Ctrl+Left", lambda: self.move_selected("out"))

        for key, slot in (
            (Qt.Key_Delete, self.delete_selected),
            (Qt.Key_Backspace, self.delete_selected),
            (Qt.Key_F, self.toggle_favorite),
            (Qt.Key_Space, self.inspector.player.toggle),
        ):
            shortcut = QShortcut(QKeySequence(key), self.tree)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(slot)

    # ------------------------------------------------------------------
    # Thème
    # ------------------------------------------------------------------

    def apply_theme(self, name: str) -> None:
        self.palette_ = theme.THEMES[name]
        p = self.palette_
        icons.clear_cache()
        self.thumbs.set_palette(p)

        assets = icons.export_qss_assets(p.dim)
        application = QApplication.instance()
        application.setPalette(theme.qpalette(p))
        application.setStyleSheet(theme.stylesheet(p, assets))

        self.logo.setPixmap(icons.logo_pixmap(38, p.primary, p.accent))
        QApplication.instance().setWindowIcon(icons.app_icon(p.primary, p.accent))
        self.setWindowIcon(icons.app_icon(p.primary, p.accent))

        for button in (
            self.new_button,
            self.open_button,
            self.save_button,
            self.import_button,
            self.export_button,
            self.add_menu_button,
            self.add_sound_button,
        ):
            button.set_palette(p)
        for button in (
            self.theme_button,
            self.help_button,
            self.fav_up,
            self.fav_down,
            self.fav_remove,
        ):
            button.set_palette(p)

        self.theme_button.set_icon("sun" if name == "dark" else "moon")
        self.theme_button.setToolTip(
            "Basculer en thème clair" if name == "dark" else "Basculer en thème sombre"
        )
        self.search_action.setIcon(icons.icon("search", p.dim, 16))
        self.tree.set_palette(p)
        self.favorites.set_palette(p)
        self.inspector.set_palette(p)
        self.empty_state.set_palette(p)
        self.inspector.refresh_cover()

    def toggle_theme(self) -> None:
        self.apply_theme("light" if self.palette_.name == "dark" else "dark")

    # ------------------------------------------------------------------
    # Chargement / enregistrement
    # ------------------------------------------------------------------

    def _show_empty_state(self) -> None:
        self.stack.setCurrentIndex(0)
        self.update_status()

    def _show_editor(self) -> None:
        self.stack.setCurrentIndex(1)
        self.update_status()

    def has_content(self) -> bool:
        return self.tree.topLevelItemCount() > 0 or bool(self.specials)

    def mark_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        self.update_status()

    def new_playlist(self) -> None:
        items = model.default_items()
        self.tree.clear_all()
        self.favorites.clear()
        self.specials = self.tree.populate(items)
        self.session_path = None
        self.playlist_dir = None
        self.mark_dirty(False)
        self._show_editor()
        self.session_label.setText("Nouvelle playlist")
        self.on_selection_changed()

    def import_playlist(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Importer une playlist", str(self.playlist_dir or Path.home()), IMPORT_FILTER
        )
        if not path:
            return

        mode = "replace"
        if self.has_content():
            mode = dialogs.ask_merge(self)
            if mode is None:
                return

        try:
            items = self._read_playlist_file(Path(path))
        except (playlist_io.PlaylistFormatError, OSError, zipfile.BadZipFile, KeyError) as error:
            dialogs.warn(self, "Import impossible", "Ce fichier n'a pas pu être lu.", str(error))
            return

        # Les chemins des fichiers sont déjà en place : on peut renommer sans
        # perdre de vue où lire le son et l'image d'origine.
        adopted = names.adopt_identifiers(items)
        names.repair_titles(items)

        if mode == "replace":
            self.tree.clear_all()
            self.favorites.clear()
            self.specials = []
            self.session_path = None
            self.thumbs.invalidate()

        specials = self.tree.populate(items, merge=(mode == "merge"))
        if not self.specials:
            self.specials = specials
        self.playlist_dir = Path(path).parent
        self.rebuild_favorites()
        self.mark_dirty(mode == "merge")
        self._show_editor()
        self.session_label.setText(f"Importé depuis {Path(path).name}")
        self.on_selection_changed()

        if adopted:
            dialogs.inform(
                self,
                "Noms de fichiers modernisés",
                f"{plural(len(adopted), 'son')} {'était nommé' if len(adopted) == 1 else 'étaient nommés'} "
                "d'après son titre sur la carte.",
                "Un titre apporte ses accents, sa ponctuation et sa longueur — autant "
                "d'occasions pour la Merlin de ne plus retrouver le fichier, voire de "
                "redémarrer. Merlinator leur donne désormais un identifiant tiré au "
                "sort, comme les sons d'origine de l'enceinte. Les titres affichés ne "
                "changent pas.\n\n"
                "Au prochain export, les fichiers seront écrits sous ces nouveaux "
                "noms ; les anciens resteront sur la carte tant que vous ne les aurez "
                "pas effacés.\n\n"
                + "\n".join(f"{title} — {before}" for title, before, _ in adopted),
            )

    def _read_playlist_file(self, path: Path) -> list[dict]:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path, "r") as zfile:
                raw = playlist_io.read_zip_member(zfile, "playlist.bin")
            import io

            items = playlist_io.read_playlist(io.BytesIO(raw))
            for item in items:
                if model.is_root(item["type"]):
                    item["imagepath"] = ""
                    item["soundpath"] = ""
                    continue
                item["imagepath"] = str(path)
                item["soundpath"] = str(path) if model.is_sound(item["type"]) else ""
            return items

        with open(path, "rb") as stream:
            items = playlist_io.read_playlist(stream)
        directory = path.parent
        for item in items:
            if model.is_root(item["type"]):
                item["imagepath"] = ""
                item["soundpath"] = ""
                continue
            item["imagepath"] = str(directory / f"{item['uuid']}.jpg")
            item["soundpath"] = (
                str(directory / f"{item['uuid']}.mp3") if model.is_sound(item["type"]) else ""
            )
        return items

    def open_session(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Ouvrir une session", str(Path.home()), SESSION_FILTER
        )
        if not path:
            return
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("Le fichier ne contient pas une liste d'éléments.")
        except (OSError, ValueError) as error:
            dialogs.warn(self, "Ouverture impossible", "Ce fichier de session est illisible.", str(error))
            return

        self.tree.clear_all()
        self.favorites.clear()
        self.thumbs.invalidate()
        self.specials = self.tree.populate(raw)
        self.session_path = Path(path)
        self.rebuild_favorites()
        self.mark_dirty(False)
        self._show_editor()
        self.session_label.setText(self.session_path.name)
        self.on_selection_changed()

    def save_session(self) -> None:
        if not self.has_content():
            return
        if self.session_path is None:
            self.save_session_as()
            return
        try:
            items = self.tree.to_session(self.specials, self.favorites.keys())
            self.session_path.write_text(
                json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except (OSError, playlist_io.PlaylistFormatError) as error:
            dialogs.warn(self, "Enregistrement impossible", "La session n'a pas pu être écrite.", str(error))
            return
        self.mark_dirty(False)
        self.statusBar().showMessage(f"Session enregistrée · {self.session_path.name}", 4000)

    def save_session_as(self) -> None:
        if not self.has_content():
            return
        suggestion = str((self.playlist_dir or Path.home()) / "merlinator.json")
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer la session", suggestion, SESSION_FILTER)
        if not path:
            return
        self.session_path = Path(path)
        self.session_label.setText(self.session_path.name)
        self.save_session()

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def _plan_conversion(self, items: list[dict], repairs: names.Repairs):
        """Analyse les fichiers, montre le bilan, et renvoie le filtre audio.

        Renvoie ``False`` si l'utilisateur renonce à l'export.
        """
        report = conformity.analyse(items, repairs)
        choice = dialogs.check_conformity(self, report, self.palette_)
        if choice is None:
            return False
        return conformity.sound_filter(report, reencode=choice == "convert")

    def _with_progress(self, title: str, work):
        """Exécute une tâche d'export en montrant sa progression."""
        dialog = QProgressDialog(title, "Annuler", 0, 100, self)
        dialog.setWindowTitle("Export en cours")
        dialog.setWindowModality(Qt.WindowModal)
        dialog.setMinimumDuration(400)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)

        def progress(step: int, total: int, label: str) -> bool:
            dialog.setMaximum(max(total, 1))
            dialog.setValue(step)
            dialog.setLabelText(f"{title}\n{label}")
            QApplication.processEvents()
            return not dialog.wasCanceled()

        try:
            return work(progress)
        finally:
            dialog.close()

    def _collect_items(self) -> tuple[list[dict], names.Repairs] | None:
        """Liste plate prête pour l'export, et les identifiants qu'il a fallu corriger.

        La remise en forme se fait ici, avant la moindre écriture :
        ``playlist.bin`` part parfois en premier, et il doit désigner très
        exactement les fichiers qui seront copiés ensuite. La liste est
        fraîchement construite — le modèle affiché n'est jamais modifié.
        """
        try:
            items = self.tree.to_item_list(self.specials, self.favorites.keys())
        except playlist_io.PlaylistFormatError as error:
            dialogs.warn(self, "Export impossible", "Un élément dépasse les limites du format.", str(error))
            return None
        return items, names.repair_all(items)

    def export_playlist(self) -> None:
        if not self.has_content():
            return
        collected = self._collect_items()
        if collected is None:
            return
        items, repairs = collected
        suggestion = str((self.playlist_dir or Path.home()) / "playlist.bin")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter la playlist", suggestion, PLAYLIST_FILTER)
        if not path:
            return
        try:
            with open(path, "wb") as stream:
                playlist_io.write_playlist(stream, items)
        except (OSError, playlist_io.PlaylistFormatError) as error:
            dialogs.warn(self, "Export impossible", "Le fichier n'a pas pu être écrit.", str(error))
            return

        result = media.ExportResult([])
        if self._ask_copy_assets():
            audio_filter = self._plan_conversion(items, repairs)
            if audio_filter is not False:
                folder = Path(path).parent
                try:
                    result = self._with_progress(
                        "Copie des images et des sons…",
                        lambda progress: media.export_covers_beside(
                            items, folder, audio_filter, progress
                        ),
                    )
                except OSError as error:
                    dialogs.warn(
                        self, "Copie incomplète", "Les fichiers n'ont pas tous pu être copiés.", str(error)
                    )
        dialogs.report_missing(self, result.missing)
        self.statusBar().showMessage(
            f"Playlist exportée · {Path(path).name}{_copy_summary(result)}", 6000
        )

    def _ask_copy_assets(self) -> bool:
        from PySide6.QtWidgets import QMessageBox

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Images et sons")
        box.setText("<b>Copier aussi les images et les sons à côté du fichier ?</b>")
        box.setInformativeText(
            "La Merlin attend les fichiers <b>uuid.jpg</b> et <b>uuid.mp3</b> dans le "
            "même dossier que playlist.bin. Les images seront converties en JPEG "
            "128×128 non progressif."
        )
        yes = box.addButton("Copier les fichiers", QMessageBox.AcceptRole)
        box.addButton("Playlist seule", QMessageBox.RejectRole)
        box.setDefaultButton(yes)
        box.exec()
        return box.clickedButton() is yes

    def export_archive(self) -> None:
        if not self.has_content():
            return
        collected = self._collect_items()
        if collected is None:
            return
        items, repairs = collected
        suggestion = str((self.playlist_dir or Path.home()) / "merlin.zip")
        path, _ = QFileDialog.getSaveFileName(self, "Exporter une archive", suggestion, ARCHIVE_FILTER)
        if not path:
            return
        audio_filter = self._plan_conversion(items, repairs)
        if audio_filter is False:
            return
        try:
            result = self._with_progress(
                "Écriture de l'archive…",
                lambda progress: media.export_archive(items, path, audio_filter, progress),
            )
        except (OSError, playlist_io.PlaylistFormatError) as error:
            dialogs.warn(self, "Export impossible", "L'archive n'a pas pu être écrite.", str(error))
            return
        dialogs.report_missing(self, result.missing)
        self.statusBar().showMessage(f"Archive exportée · {Path(path).name}", 5000)

    # ------------------------------------------------------------------
    # Sélection
    # ------------------------------------------------------------------

    def on_selection_changed(self) -> None:
        selected = self.tree.selected()
        if selected is None:
            self.inspector.show_item(None)
            self.update_status()
            return

        data = tree.item_of(selected)
        parent = selected.parent() or self.tree.invisibleRootItem()
        index = parent.indexOfChild(selected)
        can_move = (index > 0, index < parent.childCount() - 1, selected.parent() is not None)
        self.inspector.show_item(data, can_move)

        key = selected.data(0, tree.ROLE_KEY)
        for i in range(self.favorites.count()):
            entry = self.favorites.item(i)
            if entry.data(tree.ROLE_KEY) == key:
                self.favorites.blockSignals(True)
                self.favorites.setCurrentRow(i)
                self.favorites.blockSignals(False)
                break
        else:
            self.favorites.blockSignals(True)
            self.favorites.clearSelection()
            self.favorites.blockSignals(False)
        self.update_status()

    def on_favorite_selected(self) -> None:
        entry = self.favorites.currentItem()
        if entry is None:
            return
        target = self.tree.item_by_key(entry.data(tree.ROLE_KEY))
        if target is not None and self.tree.selected() is not target:
            self.tree.setCurrentItem(target)
            self.tree.scrollToItem(target)

    def on_structure_changed(self) -> None:
        self.mark_dirty()
        self.on_selection_changed()

    def on_tree_double_click(self, item: QTreeWidgetItem, column: int) -> None:
        data = tree.item_of(item)
        if model.is_sound(data.get("type", 0)):
            self.inspector.player.play()
        else:
            item.setExpanded(not item.isExpanded())

    def _tree_mouse_press(self, event) -> None:
        target = self.tree.heart_hit(event.position().toPoint())
        if target is not None:
            self.tree.setCurrentItem(target)
            self.toggle_favorite()
            return
        self._tree_base_press(self.tree, event)

    def on_search(self, text: str) -> None:
        matches = self.tree.apply_filter(text)
        if matches < 0:
            self.statusBar().clearMessage()
        else:
            self.statusBar().showMessage(f"{matches} résultat{'s' if matches > 1 else ''}", 2500)

    # ------------------------------------------------------------------
    # Édition
    # ------------------------------------------------------------------

    def on_title_edited(self, title: str) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        tree.item_of(selected)["title"] = title
        self.tree.viewport().update()
        self.favorites.viewport().update()
        self.mark_dirty()

    def add_menu(self) -> None:
        if self.stack.currentIndex() == 0:
            return
        data = model.new_menu()
        selected = self.tree.selected()
        if selected is None:
            widget_item = self.tree.add_item(data)
        elif model.is_menu(tree.item_of(selected).get("type", 0)):
            widget_item = self.tree.add_item(data, selected)
            selected.setExpanded(True)
        else:
            parent = selected.parent()
            index = (parent or self.tree.invisibleRootItem()).indexOfChild(selected) + 1
            widget_item = self.tree.add_item(data, parent, index)

        self.tree.refresh_counts()
        self.tree.setCurrentItem(widget_item)
        self.tree.scrollToItem(widget_item)
        self.mark_dirty()
        QTimer.singleShot(0, self.inspector.focus_title)

    def add_sounds(self) -> None:
        if self.stack.currentIndex() == 0:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Ajouter des sons",
            str(self.playlist_dir or Path.home()),
            conformity.MEDIA_FILTER,
        )
        if not paths:
            return

        resolved = self._to_mp3([Path(path) for path in paths])
        if not resolved:
            return

        selected = self.tree.selected()
        if selected is not None and model.is_menu(tree.item_of(selected).get("type", 0)):
            parent, index = selected, selected.childCount()
            selected.setExpanded(True)
        elif selected is not None:
            parent = selected.parent()
            index = (parent or self.tree.invisibleRootItem()).indexOfChild(selected) + 1
        else:
            parent, index = None, -1

        last = None
        covers = 0
        for source, playable in resolved:
            # Le nom du fichier sur la carte est tiré au sort ; c'est le titre,
            # lui, qui reprend celui du fichier d'origine. macOS rend un nom de
            # fichier accents décomposés : on les recompose pour l'affichage.
            title = playlist_io.truncate_utf8(
                names.for_display(source.stem), model.MAX_TITLE_BYTES
            )
            data = model.new_sound(title, str(playable))

            # Une image du même nom, posée à côté du son, devient sa pochette.
            # On la cherche auprès du fichier d'origine : c'est là qu'elle se
            # trouve, pas auprès du MP3 issu d'une conversion.
            cover = media.cover_beside(source)
            if cover is not None:
                data["imagepath"] = str(cover)
                covers += 1
            last = self.tree.add_item(data, parent, index)
            if index >= 0:
                index += 1

        self.tree.refresh_counts()
        if last is not None:
            self.tree.setCurrentItem(last)
            self.tree.scrollToItem(last)
        self.mark_dirty()

        if covers:
            self.statusBar().showMessage(
                f"{plural(covers, 'pochette')} "
                f"{'trouvée' if covers == 1 else 'trouvées'} à côté des sons ajoutés.",
                6000,
            )

    def _to_mp3(self, sources: list[Path]) -> list[tuple[Path, Path]]:
        """Ramène une sélection de fichiers à des MP3 lisibles par la Merlin.

        Les fichiers qui n'en sont pas — wav, flac, m4a, mp4, mkv… — sont
        convertis à la volée avec ffmpeg. Renvoie les couples
        (fichier d'origine, MP3 à utiliser) ; le premier ne sert qu'à nommer
        l'entrée. Une liste vide signifie que l'utilisateur a renoncé.
        """
        to_convert = [source for source in sources if conformity.needs_conversion(source)]
        keep = [source for source in sources if not conformity.needs_conversion(source)]
        if not to_convert:
            return [(source, source) for source in sources]

        if not conformity.audio_conversion_available():
            if not dialogs.ask_without_ffmpeg(self, len(to_convert), len(keep)):
                return []
            return [(source, source) for source in keep]

        folder = conformity.conversions_dir()
        produced: dict[Path, Path] = {}
        failures: list[tuple[Path, str]] = []

        progress = QProgressDialog("Conversion en MP3…", "Annuler", 0, len(to_convert), self)
        progress.setWindowTitle("Conversion")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        try:
            for step, source in enumerate(to_convert):
                progress.setValue(step)
                progress.setLabelText(f"Conversion en MP3…\n{source.name}")
                QApplication.processEvents()
                if progress.wasCanceled():
                    break
                target = conformity.unique_target(folder, source.stem)
                error = conformity.convert_file(source, target)
                if error:
                    failures.append((source, error))
                else:
                    produced[source] = target
            progress.setValue(len(to_convert))
        finally:
            progress.close()

        if failures:
            dialogs.warn(
                self,
                "Conversion impossible",
                f"{plural(len(failures), 'fichier')} n'a pas pu être converti en MP3."
                if len(failures) == 1
                else f"{plural(len(failures), 'fichier')} n'ont pas pu être convertis en MP3.",
                "\n".join(f"• {source.name} : {reason}" for source, reason in failures),
            )
        if produced:
            self.statusBar().showMessage(
                f"{plural(len(produced), 'fichier')} "
                f"{'converti' if len(produced) == 1 else 'convertis'} en MP3 · {folder}",
                8000,
            )

        result = []
        for source in sources:
            if not conformity.needs_conversion(source):
                result.append((source, source))
            elif source in produced:
                result.append((source, produced[source]))
        return result

    def open_conversions_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(conformity.conversions_dir())))

    def clean_card(self) -> None:
        """Sort de la carte les sons et images que sa playlist ne désigne plus.

        On se fie au ``playlist.bin`` posé sur la carte, et non à ce qui est
        ouvert dans Merlinator : c'est lui que l'enceinte lira, et lui seul dit
        quels fichiers comptent encore. Une playlist en cours d'édition, elle,
        peut désigner des fichiers qui n'y sont pas encore.
        """
        folder = QFileDialog.getExistingDirectory(
            self,
            "Choisir la racine de la carte micro-SD",
            str(self.playlist_dir or Path.home()),
        )
        if not folder:
            return

        card = Path(folder)
        playlist = card / "playlist.bin"
        if not playlist.exists():
            dialogs.warn(
                self,
                "Ce n'est pas une carte Merlin",
                "Aucun playlist.bin dans ce dossier.",
                "Choisissez la racine de la carte micro-SD, celle qui contient "
                "playlist.bin à côté des sons et des images.",
            )
            return

        try:
            with open(playlist, "rb") as stream:
                items = playlist_io.read_playlist(stream)
            found = media.orphans(card, items)
        except (OSError, playlist_io.PlaylistFormatError) as error:
            dialogs.warn(self, "Lecture impossible", "La carte n'a pas pu être analysée.", str(error))
            return

        if not found:
            dialogs.inform(
                self,
                "Rien à nettoyer",
                "La carte ne porte que ce que sa playlist désigne.",
            )
            return

        if not dialogs.confirm_cleanup(self, found, self.palette_):
            return

        destination = QFileDialog.getExistingDirectory(
            self, "Où mettre les fichiers de côté ?", str(Path.home())
        )
        if not destination:
            return
        if Path(destination) == card:
            dialogs.warn(
                self,
                "Destination impossible",
                "Le dossier choisi est la carte elle-même.",
                "Choisissez un dossier sur votre ordinateur, sinon les fichiers "
                "ne quitteraient pas la carte.",
            )
            return

        moved, failures = media.move_aside(found, destination)
        if failures:
            dialogs.warn(
                self,
                "Déplacement incomplet",
                f"{plural(len(failures), 'fichier')} n'a pas pu être déplacé."
                if len(failures) == 1
                else f"{plural(len(failures), 'fichier')} n'ont pas pu être déplacés.",
                "\n".join(failures),
            )
        self.statusBar().showMessage(
            f"Carte nettoyée · {plural(moved, 'fichier')} déplacés vers "
            f"{Path(destination).name}",
            8000,
        )

    def choose_cover(self) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        data = tree.item_of(selected)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choisir une image de couverture",
            str(self.playlist_dir or Path.home()),
            "Images (*.jpg *.jpeg *.png *.bmp *.webp)",
        )
        if not path:
            return

        try:
            raw = Path(path).read_bytes()
        except OSError as error:
            dialogs.warn(self, "Image illisible", "Le fichier n'a pas pu être ouvert.", str(error))
            return
        if media.encode_cover(raw) is None:
            dialogs.warn(self, "Image illisible", "Ce fichier n'est pas une image exploitable.")
            return

        data["imagepath"] = path
        self.thumbs.invalidate(data.get("uuid", ""))
        self.tree.viewport().update()
        self.favorites.viewport().update()
        self.inspector.show_item(data, self._move_flags(selected))
        self.mark_dirty()

        if playlist_io.is_progressive_jpeg(raw):
            self.statusBar().showMessage(
                "JPEG progressif détecté — il sera converti automatiquement à l'export.", 6000
            )

    def choose_sound(self) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        data = tree.item_of(selected)
        if not model.is_sound(data.get("type", 0)):
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choisir un fichier son",
            str(self.playlist_dir or Path.home()),
            conformity.MEDIA_FILTER,
        )
        if not path:
            return
        resolved = self._to_mp3([Path(path)])
        if not resolved:
            return
        data["soundpath"] = str(resolved[0][1])
        self.inspector.show_item(data, self._move_flags(selected))
        self.mark_dirty()

    def delete_selected(self) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        data = tree.item_of(selected)
        descendants = list(self.tree.iter_items(selected))
        if not dialogs.confirm_delete(self, data.get("title", "sans titre"), len(descendants)):
            return

        keys = [widget_item.data(0, tree.ROLE_KEY) for widget_item in [selected, *descendants]]
        for key in keys:
            self.favorites.remove_key(key)

        parent = selected.parent() or self.tree.invisibleRootItem()
        parent.removeChild(selected)
        # Les données ne sont oubliées qu'une fois les widgets détachés : la
        # sélection change entre-temps et l'affichage relit encore ces entrées.
        for key in keys:
            self.tree._by_key.pop(key, None)
            tree.forget(key)
        self.tree.refresh_counts()
        self.mark_dirty()
        self.on_selection_changed()

    def move_selected(self, direction: str) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        parent = selected.parent()
        container = parent or self.tree.invisibleRootItem()
        index = container.indexOfChild(selected)
        expanded = selected.isExpanded()

        if direction == "up" and index > 0:
            container.takeChild(index)
            container.insertChild(index - 1, selected)
        elif direction == "down" and index < container.childCount() - 1:
            container.takeChild(index)
            container.insertChild(index + 1, selected)
        elif direction == "out" and parent is not None:
            grand = parent.parent() or self.tree.invisibleRootItem()
            position = grand.indexOfChild(parent) + 1
            container.takeChild(index)
            grand.insertChild(position, selected)
        else:
            return

        selected.setExpanded(expanded)
        self.tree.setCurrentItem(selected)
        self.tree.scrollToItem(selected)
        self.tree.refresh_counts()
        self.mark_dirty()
        self.on_selection_changed()

    def _move_flags(self, widget_item: QTreeWidgetItem) -> tuple[bool, bool, bool]:
        container = widget_item.parent() or self.tree.invisibleRootItem()
        index = container.indexOfChild(widget_item)
        return index > 0, index < container.childCount() - 1, widget_item.parent() is not None

    # ------------------------------------------------------------------
    # Favoris
    # ------------------------------------------------------------------

    def rebuild_favorites(self) -> None:
        self.favorites.clear()
        entries = []
        for widget_item in self.tree.iter_items():
            data = tree.item_of(widget_item)
            if data.get("favorite"):
                entries.append((data.get("fav_order", 0), widget_item))
        for _, widget_item in sorted(entries, key=lambda pair: -pair[0]):
            self.favorites.add(widget_item.data(0, tree.ROLE_KEY))
        self.update_status()

    def toggle_favorite(self) -> None:
        selected = self.tree.selected()
        if selected is None:
            return
        data = tree.item_of(selected)
        if not model.is_sound(data.get("type", 0)):
            return
        key = selected.data(0, tree.ROLE_KEY)
        if data.get("favorite"):
            data["favorite"] = False
            self.favorites.remove_key(key)
        else:
            data["favorite"] = True
            self.favorites.add(key)
        self.tree.viewport().update()
        self.inspector.show_item(data, self._move_flags(selected))
        self.mark_dirty()

    def add_to_favorites(self, key: str) -> None:
        widget_item = self.tree.item_by_key(key)
        if widget_item is None:
            return
        data = tree.item_of(widget_item)
        if not model.is_sound(data.get("type", 0)) or data.get("favorite"):
            return
        data["favorite"] = True
        self.favorites.add(key)
        self.tree.viewport().update()
        self.mark_dirty()

    def remove_selected_favorite(self) -> None:
        entry = self.favorites.currentItem()
        if entry is None:
            return
        key = entry.data(tree.ROLE_KEY)
        widget_item = self.tree.item_by_key(key)
        self.favorites.remove_key(key)
        if widget_item is not None:
            tree.item_of(widget_item)["favorite"] = False
            if self.tree.selected() is widget_item:
                self.inspector.show_item(
                    tree.item_of(widget_item), self._move_flags(widget_item)
                )
        self.tree.viewport().update()
        self.mark_dirty()

    def move_favorite(self, delta: int) -> None:
        row = self.favorites.currentRow()
        target = row + delta
        if row < 0 or not 0 <= target < self.favorites.count():
            return
        entry = self.favorites.takeItem(row)
        self.favorites.insertItem(target, entry)
        self.favorites.setCurrentRow(target)
        self.mark_dirty()

    # ------------------------------------------------------------------
    # État
    # ------------------------------------------------------------------

    def update_status(self) -> None:
        menus, sounds, favorites = self.tree.counts()
        self.fav_title.setText(f"FAVORIS · {self.favorites.count()}")
        self.fav_hint.setVisible(self.favorites.count() == 0)

        has_content = self.has_content()
        for button in (self.save_button, self.export_button, self.add_menu_button, self.add_sound_button):
            button.setEnabled(has_content)

        if not has_content:
            self.counts_label.setText("")
            self.path_label.setText("")
            return

        pieces = [
            f"{menus} menu{'s' if menus > 1 else ''}",
            f"{sounds} son{'s' if sounds > 1 else ''}",
            f"{favorites} favori{'s' if favorites > 1 else ''}",
        ]
        self.counts_label.setText("   ·   ".join(pieces) + ("   ·   modifié" if self.dirty else ""))
        location = self.session_path or self.playlist_dir
        self.path_label.setText(str(location) if location else "")

    def closeEvent(self, event) -> None:
        if dialogs.confirm_quit(self, self.dirty and self.has_content()):
            event.accept()
        else:
            event.ignore()
