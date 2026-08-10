# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Vue arborescente de la playlist et liste des favoris.

Le glisser-déposer est piloté à la main plutôt que laissé au comportement par
défaut de Qt : on veut trois zones de dépôt claires (avant / dans / après) et
interdire de déposer un élément à l'intérieur d'un son.
"""

from __future__ import annotations

from itertools import count

from PySide6.QtCore import QMimeData, QModelIndex, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QTreeWidget,
    QTreeWidgetItem,
)

from . import media, model, theme

ROLE_KEY = Qt.UserRole + 1

MIME_TREE = "application/x-merlinator-item"

_keys = count(1)

#: Zones de dépôt.
ABOVE, INSIDE, BELOW = "above", "inside", "below"

#: Les données d'une entrée vivent ici, et les widgets ne portent que la clé.
#: Qt recopie les objets Python rangés dans les rôles d'un item : une mutation
#: faite après coup y serait perdue. Une clé de type ``str`` traverse sans
#: dommage, et l'arbre, les favoris et l'inspecteur partagent le même dict.
_store: dict[str, dict] = {}


def new_key(data: dict) -> str:
    key = f"n{next(_keys)}"
    _store[key] = data
    return key


def data_for(key: str | None) -> dict | None:
    return _store.get(key) if key else None


def forget(key: str) -> None:
    _store.pop(key, None)


def item_of(widget_item: QTreeWidgetItem | QListWidgetItem) -> dict:
    key = (
        widget_item.data(0, ROLE_KEY)
        if isinstance(widget_item, QTreeWidgetItem)
        else widget_item.data(ROLE_KEY)
    )
    return _store[key]


# ---------------------------------------------------------------------------
# Rendu des lignes
# ---------------------------------------------------------------------------


class RowDelegate(QStyledItemDelegate):
    """Vignette arrondie, titre, sous-titre et cœur des favoris."""

    def __init__(self, palette: theme.Palette, thumbs: media.ThumbnailCache, parent=None):
        super().__init__(parent)
        self.palette = palette
        self.thumbs = thumbs
        self.show_heart = True

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette = palette

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(theme.ROW_HEIGHT)
        return size

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:
        item = data_for(index.data(ROLE_KEY))
        if item is None:
            super().paint(painter, option, index)
            return

        p = self.palette
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)

        rect = option.rect.adjusted(4, 3, -8, -3)
        state = option.state
        background = None
        if state & QStyle.StateFlag.State_Selected:
            background = QColor(p.selected)
        elif state & QStyle.StateFlag.State_MouseOver:
            background = QColor(p.hover)
        if background is not None:
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect), 12, 12)
            painter.fillPath(path, background)

        # Vignette
        thumb = self.thumbs.get(item, theme.THUMB_SIZE, radius=11)
        thumb_x = rect.x() + 8
        thumb_y = rect.y() + (rect.height() - theme.THUMB_SIZE) // 2
        painter.drawPixmap(thumb_x, thumb_y, thumb)

        # Textes
        text_x = thumb_x + theme.THUMB_SIZE + 12
        heart_zone = 30 if self.show_heart else 8
        text_w = max(40, rect.right() - text_x - heart_zone)

        title_font = QFont(option.font)
        title_font.setPointSizeF(option.font.pointSizeF() + 0.5)
        title_font.setWeight(QFont.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QPen(QColor(p.text)))
        title = painter.fontMetrics().elidedText(
            item.get("title") or "(sans titre)", Qt.ElideRight, text_w
        )
        painter.drawText(text_x, rect.y() + 12, text_w, 20, Qt.AlignLeft | Qt.AlignVCenter, title)

        sub_font = QFont(option.font)
        sub_font.setPointSizeF(max(7.5, option.font.pointSizeF() - 1.5))
        painter.setFont(sub_font)
        painter.setPen(QPen(QColor(p.dim)))
        subtitle = painter.fontMetrics().elidedText(self._subtitle(item), Qt.ElideRight, text_w)
        painter.drawText(text_x, rect.y() + 30, text_w, 18, Qt.AlignLeft | Qt.AlignVCenter, subtitle)

        # Cœur des favoris
        if self.show_heart and item.get("favorite"):
            from . import icons

            heart = icons.pixmap("heart-filled", p.accent, 17)
            painter.drawPixmap(rect.right() - 26, rect.y() + (rect.height() - 17) // 2, heart)

        painter.restore()

    def _subtitle(self, item: dict) -> str:
        if model.is_menu(item.get("type", 0)):
            children = item.get("_child_count", 0)
            if children == 0:
                return "Menu vide"
            return f"Menu · {children} élément{'s' if children > 1 else ''}"
        uuid = item.get("uuid", "")
        return f"{uuid}.mp3" if uuid else "Son sans fichier"


# ---------------------------------------------------------------------------
# Arbre de la playlist
# ---------------------------------------------------------------------------


class PlaylistTree(QTreeWidget):

    structureChanged = Signal()
    favoriteDropped = Signal(str)  # clé de l'élément déposé sur les favoris

    def __init__(self, palette: theme.Palette, thumbs: media.ThumbnailCache, parent=None):
        super().__init__(parent)
        self.palette_ = palette
        self.thumbs = thumbs
        self._by_key: dict[str, QTreeWidgetItem] = {}
        #: Entrée racine, conservée telle qu'importée pour ne rien perdre à l'export.
        self.root_data: dict = dict(model.ROOT_ITEM)
        self._drop_target: QTreeWidgetItem | None = None
        self._drop_zone: str | None = None

        self.setObjectName("PlaylistTree")
        self.setHeaderHidden(True)
        self.setColumnCount(1)
        self.setRootIsDecorated(True)
        self.setIndentation(22)
        self.setUniformRowHeights(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMouseTracking(True)
        self.setExpandsOnDoubleClick(False)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)

        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setDragDropMode(QAbstractItemView.DragDrop)

        self.delegate = RowDelegate(palette, thumbs, self)
        self.setItemDelegate(self.delegate)

    # -- thème ------------------------------------------------------------

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette_ = palette
        self.delegate.set_palette(palette)
        self.viewport().update()

    # -- construction -----------------------------------------------------

    def clear_all(self) -> None:
        # Retirer les widgets d'abord : leur suppression émet un changement de
        # sélection, et les données doivent encore être là quand il se propage.
        keys = list(self._by_key)
        self.clear()
        self._by_key.clear()
        for key in keys:
            forget(key)
        self.root_data = dict(model.ROOT_ITEM)

    def add_item(
        self, data: dict, parent: QTreeWidgetItem | None = None, index: int = -1
    ) -> QTreeWidgetItem:
        widget_item = QTreeWidgetItem()
        key = new_key(data)
        widget_item.setData(0, ROLE_KEY, key)
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled
        if model.is_menu(data.get("type", 0)):
            flags |= Qt.ItemIsDropEnabled
        widget_item.setFlags(flags)
        self._by_key[key] = widget_item

        container = parent if parent is not None else self.invisibleRootItem()
        if index < 0 or index > container.childCount():
            container.addChild(widget_item)
        else:
            container.insertChild(index, widget_item)
        return widget_item

    def populate(self, items: list[dict], merge: bool = False) -> list[dict]:
        """Remplit l'arbre à partir d'une liste plate.

        Renvoie les entrées spéciales (Favoris, Ajouts récents) qui ne sont pas
        affichées mais doivent être réécrites à l'export.
        """
        if not merge:
            self.clear_all()

        specials: list[dict] = []
        by_id: dict[int, QTreeWidgetItem | None] = {}
        pending: list[dict] = []

        for raw in items:
            data = model.normalize(raw)
            item_type = data["type"]
            if model.is_root(item_type):
                by_id[data["id"]] = None
                if not merge:
                    self.root_data = data
                continue
            if model.is_special_folder(item_type):
                specials.append(data)
                by_id[data["id"]] = None
                continue
            data["favorite"] = data["fav_order"] > 0
            pending.append(data)

        # L'ordre du fichier est déjà celui d'un parcours préfixe : un parent
        # précède toujours ses enfants.
        for data in pending:
            parent_item = by_id.get(data["parent_id"])
            widget_item = self.add_item(data, parent_item)
            by_id[data["id"]] = widget_item

        self.refresh_counts()
        self.expandToDepth(0)
        return specials

    def refresh_counts(self) -> None:
        """Met à jour le nombre d'enfants affiché sous chaque menu."""
        for widget_item in self.iter_items():
            data = item_of(widget_item)
            if model.is_menu(data.get("type", 0)):
                data["_child_count"] = widget_item.childCount()
        self.viewport().update()

    # -- parcours ---------------------------------------------------------

    def iter_items(self, parent: QTreeWidgetItem | None = None):
        container = parent if parent is not None else self.invisibleRootItem()
        for i in range(container.childCount()):
            child = container.child(i)
            yield child
            yield from self.iter_items(child)

    def item_by_key(self, key: str) -> QTreeWidgetItem | None:
        return self._by_key.get(key)

    def selected(self) -> QTreeWidgetItem | None:
        items = self.selectedItems()
        return items[0] if items else None

    def counts(self) -> tuple[int, int, int]:
        menus = sounds = favorites = 0
        for widget_item in self.iter_items():
            data = item_of(widget_item)
            if model.is_menu(data.get("type", 0)):
                menus += 1
            else:
                sounds += 1
                if data.get("favorite"):
                    favorites += 1
        return menus, sounds, favorites

    # -- export -----------------------------------------------------------

    def to_item_list(self, specials: list[dict], favorite_keys: list[str]) -> list[dict]:
        """Reconstruit la liste plate attendue par ``playlist.bin``."""
        root = dict(self.root_data)
        root["id"] = 1
        root["parent_id"] = 0
        root["order"] = 0
        top_level = [
            self.topLevelItem(i) for i in range(self.topLevelItemCount())
        ]
        nb_fav = len(favorite_keys)
        fav_rank = {key: nb_fav - position for position, key in enumerate(favorite_keys)}

        items = [root]
        counter = 1
        for order, child in enumerate(top_level):
            subtree, counter = self._subtree(child, counter, order, root["id"], fav_rank)
            items.extend(subtree)

        order = len(top_level)
        root["nb_children"] = len(top_level)
        for special in specials:
            entry = dict(special)
            counter += 1
            entry["id"] = counter
            entry["order"] = order
            entry["parent_id"] = root["id"]
            entry["nb_children"] = nb_fav if model.is_favorites_folder(entry["type"]) else 0
            order += 1
            root["nb_children"] += 1
            items.append(entry)
        return items

    def _subtree(
        self,
        widget_item: QTreeWidgetItem,
        counter: int,
        order: int,
        parent_id: int,
        fav_rank: dict[str, int],
    ) -> tuple[list[dict], int]:
        data = dict(item_of(widget_item))
        data.pop("_child_count", None)
        data.pop("favorite", None)
        children = [widget_item.child(i) for i in range(widget_item.childCount())]

        counter += 1
        data["id"] = counter
        data["order"] = order
        data["parent_id"] = parent_id
        data["nb_children"] = len(children)
        data["fav_order"] = fav_rank.get(widget_item.data(0, ROLE_KEY), 0)

        result = [data]
        for child_order, child in enumerate(children):
            subtree, counter = self._subtree(child, counter, child_order, data["id"], fav_rank)
            result.extend(subtree)
        return result, counter

    def to_session(self, specials: list[dict], favorite_keys: list[str]) -> list[dict]:
        """Liste sérialisable en JSON, en conservant images et sons."""
        return self.to_item_list(specials, favorite_keys)

    # -- filtrage ---------------------------------------------------------

    def apply_filter(self, text: str) -> int:
        needle = text.strip().casefold()
        if not needle:
            for widget_item in self.iter_items():
                widget_item.setHidden(False)
            return -1
        matches = 0
        for widget_item in self.iter_items():
            data = item_of(widget_item)
            haystack = f"{data.get('title', '')} {data.get('uuid', '')}".casefold()
            visible = needle in haystack
            widget_item.setHidden(not visible)
            if visible:
                matches += 1
                parent = widget_item.parent()
                while parent is not None:
                    parent.setHidden(False)
                    parent.setExpanded(True)
                    parent = parent.parent()
        return matches

    # -- glisser-déposer --------------------------------------------------

    def mimeData(self, items):
        data = QMimeData()
        if items:
            data.setData(MIME_TREE, items[0].data(0, ROLE_KEY).encode("utf-8"))
        return data

    def _zone_at(self, pos: QPoint) -> tuple[QTreeWidgetItem | None, str]:
        target = self.itemAt(pos)
        if target is None:
            return None, BELOW
        rect = self.visualItemRect(target)
        data = item_of(target)
        offset = pos.y() - rect.y()
        if model.is_menu(data.get("type", 0)):
            if offset < rect.height() * 0.28:
                return target, ABOVE
            if offset > rect.height() * 0.72:
                return target, BELOW
            return target, INSIDE
        return target, ABOVE if offset < rect.height() / 2 else BELOW

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME_TREE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if not event.mimeData().hasFormat(MIME_TREE):
            event.ignore()
            return
        key = bytes(event.mimeData().data(MIME_TREE)).decode("utf-8")
        source = self._by_key.get(key)
        target, zone = self._zone_at(event.position().toPoint())

        if source is not None and target is not None and self._is_ancestor(source, target):
            self._set_drop_marker(None, None)
            event.ignore()
            return

        self._set_drop_marker(target, zone)
        event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._set_drop_marker(None, None)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        if not event.mimeData().hasFormat(MIME_TREE):
            event.ignore()
            return
        key = bytes(event.mimeData().data(MIME_TREE)).decode("utf-8")
        source = self._by_key.get(key)
        target, zone = self._drop_target, self._drop_zone
        self._set_drop_marker(None, None)

        if source is None or (target is not None and self._is_ancestor(source, target)):
            event.ignore()
            return

        if target is None:
            parent, index = self.invisibleRootItem(), self.topLevelItemCount()
        elif zone == INSIDE:
            parent, index = target, target.childCount()
        else:
            parent = target.parent() or self.invisibleRootItem()
            index = parent.indexOfChild(target) + (1 if zone == BELOW else 0)

        old_parent = source.parent() or self.invisibleRootItem()
        old_index = old_parent.indexOfChild(source)
        if old_parent is parent and old_index < index:
            index -= 1

        expanded = source.isExpanded()
        old_parent.takeChild(old_index)
        parent.insertChild(min(index, parent.childCount()), source)
        source.setExpanded(expanded)
        if parent is not self.invisibleRootItem():
            parent.setExpanded(True)

        self.setCurrentItem(source)
        self.scrollToItem(source)
        self.refresh_counts()
        self.structureChanged.emit()
        event.acceptProposedAction()

    def _is_ancestor(self, candidate: QTreeWidgetItem, node: QTreeWidgetItem) -> bool:
        while node is not None:
            if node is candidate:
                return True
            node = node.parent()
        return False

    def _set_drop_marker(self, target, zone) -> None:
        if (target, zone) != (self._drop_target, self._drop_zone):
            self._drop_target, self._drop_zone = target, zone
            self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._drop_zone is None:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.Antialiasing)
        color = QColor(self.palette_.primary)

        if self._drop_target is None:
            rect = self.viewport().rect()
            y = rect.bottom() - 3
            painter.setPen(QPen(color, 2.5, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(14, y, rect.width() - 14, y)
        else:
            rect = self.visualItemRect(self._drop_target)
            if self._drop_zone == INSIDE:
                painter.setPen(QPen(color, 2))
                path = QPainterPath()
                path.addRoundedRect(QRectF(rect.adjusted(5, 4, -9, -4)), 12, 12)
                painter.drawPath(path)
            else:
                y = rect.top() + 2 if self._drop_zone == ABOVE else rect.bottom() - 2
                painter.setPen(QPen(color, 2.5, Qt.SolidLine, Qt.RoundCap))
                painter.drawLine(rect.left() + 10, y, rect.right() - 12, y)
        painter.end()

    # -- interaction ------------------------------------------------------

    def heart_hit(self, pos: QPoint) -> QTreeWidgetItem | None:
        """L'utilisateur a-t-il cliqué sur le cœur d'une ligne ?"""
        target = self.itemAt(pos)
        if target is None:
            return None
        data = item_of(target)
        if not model.is_sound(data.get("type", 0)):
            return None
        rect = self.visualItemRect(target)
        if rect.right() - 34 <= pos.x() <= rect.right() - 4:
            return target
        return None


# ---------------------------------------------------------------------------
# Liste des favoris
# ---------------------------------------------------------------------------


class FavoritesList(QListWidget):

    orderChanged = Signal()
    addRequested = Signal(str)  # clé venant de l'arbre

    def __init__(self, palette: theme.Palette, thumbs: media.ThumbnailCache, parent=None):
        super().__init__(parent)
        self.setObjectName("FavoritesList")
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)

        self.delegate = RowDelegate(palette, thumbs, self)
        self.delegate.show_heart = False
        self.setItemDelegate(self.delegate)

    def set_palette(self, palette: theme.Palette) -> None:
        self.delegate.set_palette(palette)
        self.viewport().update()

    def add(self, key: str, index: int = -1) -> QListWidgetItem:
        entry = QListWidgetItem()
        entry.setData(ROLE_KEY, key)
        if index < 0 or index > self.count():
            self.addItem(entry)
        else:
            self.insertItem(index, entry)
        return entry

    def keys(self) -> list[str]:
        return [self.item(i).data(ROLE_KEY) for i in range(self.count())]

    def remove_key(self, key: str) -> None:
        for i in range(self.count()):
            if self.item(i).data(ROLE_KEY) == key:
                self.takeItem(i)
                return

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME_TREE) or event.source() is self:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.source() is self:
            super().dragMoveEvent(event)
        elif event.mimeData().hasFormat(MIME_TREE):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        if event.source() is self:
            super().dropEvent(event)
            self.orderChanged.emit()
            return
        if event.mimeData().hasFormat(MIME_TREE):
            key = bytes(event.mimeData().data(MIME_TREE)).decode("utf-8")
            self.addRequested.emit(key)
            event.acceptProposedAction()
        else:
            event.ignore()
