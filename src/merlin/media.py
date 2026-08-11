# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Images et sons : vignettes, pochettes, conversion et export d'archive.

Tout passe par Qt (``QImage``) : Merlinator n'a plus besoin de Pillow.
"""

from __future__ import annotations

import os
import zipfile
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPixmap

from . import icons, model, names, playlist_io, theme

#: Format exigé par l'enceinte pour les pochettes.
COVER_SIZE = 128
COVER_QUALITY = 90


# ---------------------------------------------------------------------------
# Accès aux fichiers de la carte SD (dossier ou archive zip)
# ---------------------------------------------------------------------------


def source_name(item: dict, extension: str) -> str:
    """Nom sous lequel le fichier est rangé *à la source*.

    Après une remise en forme des identifiants (``names.repair``), l'entrée
    porte déjà le nom qu'aura la copie exportée ; c'est ``source_uuid`` qui
    désigne encore le fichier d'origine.
    """
    stem = item.get("source_uuid") or item.get("uuid", "")
    return f"{stem}.{extension}"


def _existing_path(path: str) -> Path | None:
    """Chemin réellement présent sur le disque, accents mis à part.

    Une carte gravée par une version antérieure peut porter ses accents dans
    une autre forme Unicode que sa playlist : le nom s'affiche à l'identique
    mais ne s'ouvre pas. Plutôt que de déclarer le fichier introuvable, on
    essaie les écritures équivalentes.
    """
    candidate = Path(path)
    if candidate.exists():
        return candidate
    # Les variantes portent sur l'identifiant seul : c'est lui qui change de
    # forme, l'extension reste « .mp3 » ou « .jpg ». Découper évite aussi de
    # laisser filer un espace tapi juste avant le point.
    for variant in names.variants(candidate.stem)[1:]:
        alternative = candidate.with_name(variant + candidate.suffix)
        if alternative.exists():
            return alternative
    return None


def _zip_member(zfile: zipfile.ZipFile, member: str) -> str | None:
    stem, _, extension = member.rpartition(".")
    for variant in names.variants(stem or member):
        candidate = f"{variant}.{extension}" if stem else variant
        if playlist_io.zip_has(zfile, candidate):
            return candidate
    return None


def read_asset(path: str, member: str) -> bytes | None:
    """Lit un fichier, qu'il soit posé sur le disque ou rangé dans une archive.

    Merlinator mémorise dans ``imagepath``/``soundpath`` soit le chemin direct
    du fichier, soit celui de l'archive dont il provient ; ``member`` est alors
    le nom recherché à l'intérieur.
    """
    if not path:
        return None
    try:
        if path.lower().endswith(".zip"):
            with zipfile.ZipFile(path, "r") as zfile:
                found = _zip_member(zfile, member)
                return None if found is None else playlist_io.read_zip_member(zfile, found)
        existing = _existing_path(path)
        if existing is not None:
            return existing.read_bytes()
    except (OSError, zipfile.BadZipFile, RuntimeError):
        return None
    return None


def image_bytes(item: dict) -> bytes | None:
    return read_asset(item.get("imagepath", ""), source_name(item, "jpg"))


def sound_bytes(item: dict) -> bytes | None:
    return read_asset(item.get("soundpath", ""), source_name(item, "mp3"))


def sound_probe(item: dict, head_bytes: int = 192 * 1024) -> tuple[bytes, int] | None:
    """Début du fichier son et taille totale, pour l'analyser sans tout lire.

    Un fichier rangé dans une archive doit être décompressé en entier ; posé
    sur le disque, quelques centaines de kilo-octets suffisent.
    """
    path = item.get("soundpath", "")
    if not path:
        return None
    if path.lower().endswith(".zip"):
        data = sound_bytes(item)
        return (data, len(data)) if data is not None else None
    existing = _existing_path(path)
    if existing is None:
        return None
    try:
        size = existing.stat().st_size
        with open(existing, "rb") as stream:
            return stream.read(head_bytes), size
    except OSError:
        return None


def sound_file(item: dict, temp_dir: Path) -> Path | None:
    """Chemin lisible par le lecteur audio, en extrayant de l'archive si besoin."""
    path = item.get("soundpath", "")
    if not path:
        return None
    if not path.lower().endswith(".zip"):
        return _existing_path(path)
    data = sound_bytes(item)
    if data is None:
        return None
    target = temp_dir / f"{item.get('uuid', 'extrait')}.mp3"
    if not target.exists() or target.stat().st_size != len(data):
        target.write_bytes(data)
    return target


def asset_exists(item: dict, extension: str) -> bool:
    key = "imagepath" if extension == "jpg" else "soundpath"
    path = item.get(key, "")
    if not path:
        return False
    if path.lower().endswith(".zip"):
        try:
            with zipfile.ZipFile(path, "r") as zfile:
                return _zip_member(zfile, source_name(item, extension)) is not None
        except (OSError, zipfile.BadZipFile):
            return False
    return _existing_path(path) is not None


# ---------------------------------------------------------------------------
# Vignettes
# ---------------------------------------------------------------------------


def rounded_pixmap(image: QImage, size: int, radius: int) -> QPixmap:
    """Recadre au carré, redimensionne et arrondit les coins."""
    side = min(image.width(), image.height())
    if side <= 0:
        return QPixmap()
    square = image.copy(
        (image.width() - side) // 2, (image.height() - side) // 2, side, side
    ).scaled(
        size * 3, size * 3, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
    )

    pm = QPixmap(size * 3, size * 3)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size * 3, size * 3), radius * 3, radius * 3)
    painter.setClipPath(path)
    painter.drawImage(0, 0, square)
    painter.end()
    pm.setDevicePixelRatio(3)
    return pm


def placeholder_pixmap(item: dict, size: int, radius: int, palette: theme.Palette) -> QPixmap:
    """Vignette de substitution : pastille colorée + pictogramme."""
    pm = QPixmap(size * 3, size * 3)
    pm.fill(Qt.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(3, 3)

    background = theme.pastel_for(item.get("uuid") or item.get("title", ""), palette)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.fillPath(path, QBrush(background))

    item_type = item.get("type", 0)
    if model.is_favorites_folder(item_type):
        name, tint = "heart-filled", palette.accent
    elif model.is_recent_folder(item_type):
        name, tint = "wand", palette.primary
    elif model.is_menu(item_type):
        name, tint = "folder", palette.folder
    else:
        name, tint = "note", palette.sound

    color = QColor(tint)
    color.setAlpha(215)
    inset = size * 0.26
    from PySide6.QtSvg import QSvgRenderer  # import local : dépendance optionnelle de Qt

    renderer = QSvgRenderer(icons.svg_source(name, color.name(), width=2.1).encode("utf-8"))
    renderer.render(painter, QRectF(inset, inset, size - 2 * inset, size - 2 * inset))
    painter.end()
    pm.setDevicePixelRatio(3)
    return pm


class ThumbnailCache:
    """Cache de vignettes, invalidé au changement de thème."""

    def __init__(self, palette: theme.Palette):
        self.palette = palette
        self._cache: dict[tuple[str, int], QPixmap] = {}

    def set_palette(self, palette: theme.Palette) -> None:
        self.palette = palette
        self._cache.clear()

    def invalidate(self, uuid: str = "") -> None:
        if not uuid:
            self._cache.clear()
        else:
            for key in [k for k in self._cache if k[0] == uuid]:
                del self._cache[key]

    def get(self, item: dict, size: int, radius: int = 10) -> QPixmap:
        key = (item.get("uuid", ""), size)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        pm = QPixmap()
        data = image_bytes(item)
        if data:
            image = QImage.fromData(QByteArray(data))
            if not image.isNull():
                pm = rounded_pixmap(image, size, radius)
        if pm.isNull():
            pm = placeholder_pixmap(item, size, radius, self.palette)
        self._cache[key] = pm
        return pm


# ---------------------------------------------------------------------------
# Conversion au format attendu par l'enceinte
# ---------------------------------------------------------------------------


def encode_cover(data: bytes) -> bytes | None:
    """Convertit une image en JPEG 128×128 non progressif.

    Renvoie ``None`` si l'image est illisible.
    """
    image = QImage.fromData(QByteArray(data))
    if image.isNull():
        return None

    side = min(image.width(), image.height())
    square = image.copy(
        (image.width() - side) // 2, (image.height() - side) // 2, side, side
    ).scaled(COVER_SIZE, COVER_SIZE, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    square = square.convertToFormat(QImage.Format_RGB888)

    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if not square.save(buffer, "JPEG", COVER_QUALITY):
        return None
    return bytes(buffer.data())


def cover_is_compliant(data: bytes) -> bool:
    """L'image est-elle déjà exploitable telle quelle par la Merlin ?"""
    if playlist_io.is_progressive_jpeg(data):
        return False
    image = QImage.fromData(QByteArray(data))
    return (
        not image.isNull()
        and image.width() == COVER_SIZE
        and image.height() == COVER_SIZE
        and data[:2] == b"\xff\xd8"
    )


#: Extensions d'image reconnues, dans l'ordre où on les essaie. Les mêmes que
#: le sélecteur de pochette : tout ce que Qt sait décoder est acceptable,
#: puisque l'export ramène de toute façon l'image en JPEG 128×128.
COVER_EXTENSIONS = ("jpg", "jpeg", "png", "bmp", "webp")


def cover_beside(sound: Path) -> Path | None:
    """Image portant le même nom que ``sound``, dans le même dossier.

    « Renaud - Laisse béton.mp3 » adopte « Renaud - Laisse béton.jpg » sans
    qu'on ait à le demander. On vérifie que l'image se décode : un fichier
    abîmé ou mal nommé ne vaut pas mieux que pas de pochette du tout, et il ne
    se signalerait qu'au moment de l'export.
    """
    for extension in COVER_EXTENSIONS:
        for candidate in (extension, extension.upper()):
            # ``_existing_path`` rattrape au passage les accents écrits dans
            # une autre forme que celle du nom du son.
            found = _existing_path(str(sound.with_suffix(f".{candidate}")))
            if found is None:
                continue
            try:
                if encode_cover(found.read_bytes()) is not None:
                    return found
            except OSError:
                continue
    return None


def describe_image(data: bytes) -> str:
    image = QImage.fromData(QByteArray(data))
    if image.isNull():
        return "illisible"
    flag = " · progressif" if playlist_io.is_progressive_jpeg(data) else ""
    return f"{image.width()}×{image.height()}{flag}"


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def _asset_count(items: list[dict]) -> int:
    seen: set[str] = set()
    total = 0
    for item in items:
        uuid = item.get("uuid", "")
        if not uuid or uuid in seen:
            continue
        seen.add(uuid)
        total += bool(item.get("imagepath")) + bool(item.get("soundpath"))
    return total


def export_archive(
    items: list[dict],
    target: str | os.PathLike,
    sound_filter: Callable[[dict, bytes], bytes] | None = None,
    progress: Callable[[int, int, str], bool] | None = None,
) -> list[str]:
    """Écrit playlist.bin + toutes les images et sons dans une archive zip.

    ``sound_filter`` permet de ré-encoder un son au passage ; ``progress`` est
    appelé avant chaque fichier et peut renvoyer ``False`` pour interrompre.
    Renvoie la liste des fichiers introuvables (l'archive est produite malgré
    tout, sans eux).
    """
    missing: list[str] = []
    total = _asset_count(items)
    step = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zfile:
        written: set[str] = set()
        for item in items:
            uuid = item.get("uuid", "")
            if not uuid:
                continue

            if item.get("imagepath"):
                name = f"{uuid}.jpg"
                step += 1
                if progress is not None and not progress(step, total, name):
                    return missing
                if name not in written:
                    data = image_bytes(item)
                    if data is None:
                        missing.append(name)
                    else:
                        if not cover_is_compliant(data):
                            converted = encode_cover(data)
                            if converted is None:
                                missing.append(name)
                                continue
                            data = converted
                        zfile.writestr(name, data)
                        written.add(name)

            if item.get("soundpath"):
                name = f"{uuid}.mp3"
                step += 1
                if progress is not None and not progress(step, total, name):
                    return missing
                if name not in written:
                    data = sound_bytes(item)
                    if data is None:
                        missing.append(name)
                    else:
                        if sound_filter is not None:
                            data = sound_filter(item, data)
                        zfile.writestr(name, data)
                        written.add(name)

        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        payload = bytearray()

        class _Sink:
            def write(self, chunk: bytes) -> int:
                payload.extend(chunk)
                return len(chunk)

        playlist_io.write_playlist(_Sink(), items)
        zfile.writestr("playlist.bin", bytes(payload))
    return missing


def export_covers_beside(
    items: list[dict],
    directory: str | os.PathLike,
    sound_filter: Callable[[dict, bytes], bytes] | None = None,
    progress: Callable[[int, int, str], bool] | None = None,
) -> list[str]:
    """Écrit les images et sons à côté d'un playlist.bin exporté."""
    missing: list[str] = []
    directory = Path(directory)
    total = _asset_count(items)
    step = 0
    for item in items:
        uuid = item.get("uuid", "")
        if not uuid:
            continue
        if item.get("imagepath"):
            step += 1
            if progress is not None and not progress(step, total, f"{uuid}.jpg"):
                return missing
            data = image_bytes(item)
            if data is None:
                missing.append(f"{uuid}.jpg")
            else:
                if not cover_is_compliant(data):
                    converted = encode_cover(data)
                    if converted is None:
                        missing.append(f"{uuid}.jpg")
                        continue
                    data = converted
                (directory / f"{uuid}.jpg").write_bytes(data)
        if item.get("soundpath"):
            step += 1
            if progress is not None and not progress(step, total, f"{uuid}.mp3"):
                return missing
            data = sound_bytes(item)
            if data is None:
                missing.append(f"{uuid}.mp3")
            else:
                if sound_filter is not None:
                    data = sound_filter(item, data)
                (directory / f"{uuid}.mp3").write_bytes(data)
    return missing
