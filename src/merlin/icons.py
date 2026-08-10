# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Jeu d'icônes vectorielles, dessinées à la volée et teintées par le thème.

Tout est embarqué dans le code : aucun fichier binaire à distribuer, et les
icônes suivent automatiquement la couleur du thème actif.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer

#: Tracés au format Lucide (grille 24×24, contour arrondi).
STROKE_ICONS: dict[str, str] = {
    "folder": "M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.6a2 2 0 0 1-1.7-.9l-.9-1.3a2 2 0 0 0-1.7-.9H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2Z",
    "folder-plus": "M4 20h16a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.6a2 2 0 0 1-1.7-.9l-.9-1.3a2 2 0 0 0-1.7-.9H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2Z|M12 10v6|M9 13h6",
    "music": "M9 18V5l12-2v13|M6 15a3 3 0 1 0 0 6 3 3 0 0 0 0-6|M18 13a3 3 0 1 0 0 6 3 3 0 0 0 0-6",
    "music-plus": "M9 17V4l9-1.5V9|M6 14a3 3 0 1 0 0 6 3 3 0 0 0 0-6|M17 17h6|M20 14v6",
    "trash": "M3 6h18|M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2|M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6|M10 11v6|M14 11v6",
    "heart": "M20.8 5.1a5.4 5.4 0 0 0-7.7 0L12 6.2l-1.1-1.1a5.4 5.4 0 1 0-7.7 7.7l8.8 8.7 8.8-8.7a5.4 5.4 0 0 0 0-7.7Z",
    "image": "M5 3h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z|M21 15l-5-5L5 21",
    "arrow-up": "M12 19V5|M5 12l7-7 7 7",
    "arrow-down": "M12 5v14|M19 12l-7 7-7-7",
    "outdent": "M14 9 9 4 4 9|M20 20h-7a4 4 0 0 1-4-4V4",
    "pause": "M9 4v16|M15 4v16",
    "stop": "M7 6h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z",
    "import": "M12 21V9|M7 14l5-5 5 5|M4 3h16",
    "export": "M12 3v12|M7 10l5 5 5-5|M4 21h16",
    "save": "M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2Z|M17 21v-8H7v8|M7 3v5h8",
    "new-file": "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Z|M14 2v6h6|M12 12v6|M9 15h6",
    "open": "M3 7a2 2 0 0 1 2-2h4.2a2 2 0 0 1 1.6.8l1 1.4a2 2 0 0 0 1.6.8H19a2 2 0 0 1 2 2v1|M2.6 12.4A2 2 0 0 1 4.5 11h15.2a2 2 0 0 1 1.9 2.6l-1.8 6A2 2 0 0 1 17.9 21H4.7a2 2 0 0 1-2-1.6l-1-6Z",
    "archive": "M3 8h18v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8Z|M2 3h20v5H2z|M10 12h4",
    "search": "M11 4a7 7 0 1 1 0 14 7 7 0 0 1 0-14Z|M21 21l-4.3-4.3",
    "sun": "M12 8a4 4 0 1 1 0 8 4 4 0 0 1 0-8Z|M12 2v2|M12 20v2|M4.9 4.9l1.4 1.4|M17.7 17.7l1.4 1.4|M2 12h2|M20 12h2|M4.9 19.1l1.4-1.4|M17.7 6.3l1.4-1.4",
    "moon": "M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z",
    "chevron-right": "M9 6l6 6-6 6",
    "chevron-down": "M6 9l6 6 6-6",
    "close": "M18 6 6 18|M6 6l12 12",
    "volume": "M11 5 6 9H3v6h3l5 4V5Z|M15.5 9a3.5 3.5 0 0 1 0 6|M18.5 6.5a7 7 0 0 1 0 11",
    "muted": "M11 5 6 9H3v6h3l5 4V5Z|M22 9l-6 6|M16 9l6 6",
    "warning": "M10.3 3.9 2.3 18a2 2 0 0 0 1.7 3h16a2 2 0 0 0 1.7-3l-8-14.1a2 2 0 0 0-3.4 0Z|M12 9v4|M12 17h.01",
    "info": "M12 3a9 9 0 1 1 0 18 9 9 0 0 1 0-18Z|M12 11v5|M12 8h.01",
    "wand": "M15 4V2|M15 16v-2|M8 9h2|M20 9h2|M17.8 11.8 19 13|M15 9h.01|M17.8 6.2 19 5|M3 21l9-9|M12.2 6.2 11 5",
}

#: Icônes pleines : plus lisibles en très petite taille ou en état « actif ».
FILL_ICONS: dict[str, str] = {
    "heart-filled": "M20.8 5.1a5.4 5.4 0 0 0-7.7 0L12 6.2l-1.1-1.1a5.4 5.4 0 1 0-7.7 7.7l8.8 8.7 8.8-8.7a5.4 5.4 0 0 0 0-7.7Z",
    "play": "M8 5.1a1 1 0 0 1 1.5-.9l9 6.9a1 1 0 0 1 0 1.8l-9 6.9a1 1 0 0 1-1.5-.9V5.1Z",
    "dots": "M6 10.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Zm6 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Zm6 0a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Z",
    "note": "M9 18.2V6.4l10-1.7v9.5a3 3 0 1 1-2-2.8V7l-6 1v9.4a3 3 0 1 1-2-2.8Z",
}

_SVG_STROKE = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="{color}" stroke-width="{width}" stroke-linecap="round" '
    'stroke-linejoin="round" opacity="{opacity}">{body}</svg>'
)
_SVG_FILL = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
    'fill="{color}" opacity="{opacity}">{body}</svg>'
)

_cache: dict[tuple, QIcon] = {}
_asset_dir: Path | None = None


def svg_source(name: str, color: str, width: float = 1.9, opacity: float = 1.0) -> str:
    """Renvoie le SVG textuel d'une icône, teinté."""
    if name in FILL_ICONS:
        body = f'<path d="{FILL_ICONS[name]}"/>'
        return _SVG_FILL.format(color=color, body=body, opacity=opacity)
    if name not in STROKE_ICONS:
        raise KeyError(f"Icône inconnue : {name}")
    body = "".join(f'<path d="{d}"/>' for d in STROKE_ICONS[name].split("|"))
    return _SVG_STROKE.format(color=color, body=body, width=width, opacity=opacity)


def pixmap(name: str, color: str, size: int = 20, width: float = 1.9) -> QPixmap:
    renderer = QSvgRenderer(svg_source(name, color, width).encode("utf-8"))
    ratio = 3  # rendu net sur écrans HiDPI
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def icon(name: str, color: str, size: int = 20, width: float = 1.9) -> QIcon:
    key = (name, color, size, width)
    if key not in _cache:
        _cache[key] = QIcon(pixmap(name, color, size, width))
    return _cache[key]


def clear_cache() -> None:
    """À appeler au changement de thème."""
    _cache.clear()


def export_qss_assets(color: str) -> dict[str, str]:
    """Écrit sur disque les SVG dont le QSS a besoin (``url(...)``)."""
    global _asset_dir
    if _asset_dir is None:
        _asset_dir = Path(tempfile.mkdtemp(prefix="merlinator-icons-"))
    paths = {}
    for name in ("chevron-right", "chevron-down"):
        target = _asset_dir / f"{name}.svg"
        target.write_text(svg_source(name, color, width=2.2), encoding="utf-8")
        paths[name] = target.as_posix()
    return paths


# ---------------------------------------------------------------------------
# Marque de l'application
# ---------------------------------------------------------------------------


def logo_pixmap(size: int, start: str, end: str, glyph: str = "#FFFFFF") -> QPixmap:
    """Pastille dégradée frappée d'une note de musique — la marque Merlinator."""
    ratio = 3
    pm = QPixmap(size * ratio, size * ratio)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(ratio, ratio)

    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor(start))
    gradient.setColorAt(1.0, QColor(end))
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), size * 0.30, size * 0.30)
    painter.fillPath(path, QBrush(gradient))

    inset = size * 0.22
    renderer = QSvgRenderer(svg_source("note", glyph).encode("utf-8"))
    renderer.render(painter, QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
    painter.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def app_icon(start: str, end: str) -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = logo_pixmap(size, start, end)
        pm.setDevicePixelRatio(1)
        result.addPixmap(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return result


__all__ = [
    "QSize",
    "app_icon",
    "clear_cache",
    "export_qss_assets",
    "icon",
    "logo_pixmap",
    "pixmap",
    "svg_source",
]
