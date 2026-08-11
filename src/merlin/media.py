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
import shutil
import zipfile
from pathlib import Path
from typing import Callable, NamedTuple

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


class ExportResult(NamedTuple):
    """Bilan d'un export : ce qui manquait, ce qui a été écrit, ce qui dormait déjà."""

    missing: list[str]
    written: int = 0
    unchanged: int = 0


def write_if_changed(target: Path, data: bytes) -> bool:
    """Écrit ``data`` dans ``target``, sauf si le fichier a déjà ce contenu.

    Renvoie ``True`` si l'écriture a bien eu lieu.

    Réexporter une playlist réécrivait jusqu'ici la totalité des sons et des
    images, quand bien même un seul titre avait changé — soit, pour une carte
    pleine, près d'un gigaoctet reposé à l'identique. On compare donc avant
    d'écrire : la taille d'abord, qui ne coûte qu'un ``stat`` et écarte la
    plupart des cas, puis le contenu. Lire une carte micro-SD est nettement
    plus rapide que d'y écrire, et l'use bien moins.
    """
    try:
        if target.stat().st_size == len(data) and target.read_bytes() == data:
            return False
    except OSError:
        pass  # absent, illisible : on écrit, c'est le cas normal
    target.write_bytes(data)
    return True


# ---------------------------------------------------------------------------
# Nettoyage de la carte
# ---------------------------------------------------------------------------

#: Seules ces extensions peuvent être tenues pour orphelines. Une carte Merlin
#: porte aussi ``sleep.cfg``, ``wifi.cfg``, un dossier ``default`` et les
#: dossiers système de macOS et de Windows : l'enceinte en a besoin, et un
#: « efface tout ce qui n'est pas dans la playlist » naïf les emporterait.
CLEANABLE_EXTENSIONS = (".mp3", ".jpg")


def referenced_names(items: list[dict]) -> set[str]:
    """Tous les noms de fichiers que la playlist désigne, écritures voisines comprises.

    Un fichier peut porter ses accents autrement que la playlist ne les écrit
    *tout en étant le bon fichier* : le tenir pour orphelin le ferait
    disparaître à tort. On accepte donc toutes les variantes.
    """
    expected: set[str] = set()
    for item in items:
        uuid = item.get("uuid", "")
        if not uuid:
            continue
        extensions = [".jpg"]
        if model.is_sound(item.get("type", 0)):
            extensions.append(".mp3")
        for extension in extensions:
            for variant in names.variants(uuid):
                expected.add(variant + extension)
    return expected


def orphans(directory: str | os.PathLike, items: list[dict]) -> list[Path]:
    """Sons et images du dossier que la playlist ne désigne plus, triés par nom.

    Renommer un son laisse son ancien fichier sur la carte : au fil des
    exports, elle se remplit de doublons que l'enceinte ignore mais qui
    occupent la place.
    """
    expected = referenced_names(items)
    found: list[Path] = []
    for path in Path(directory).iterdir():
        if path.name.startswith("._") or not path.is_file():
            continue  # métadonnées macOS, dossiers : hors de portée
        if path.suffix.lower() not in CLEANABLE_EXTENSIONS:
            continue
        if path.name not in expected:
            found.append(path)
    return sorted(found, key=lambda p: p.name.casefold())


def move_aside(paths: list[Path], destination: str | os.PathLike) -> tuple[int, list[str]]:
    """Déplace des fichiers hors de la carte. Renvoie ``(déplacés, échecs)``.

    Déplacer plutôt qu'effacer : la carte est libérée et rien n'est perdu tant
    que le dossier de destination existe. Un nom déjà pris dans la destination
    est décliné plutôt qu'écrasé.
    """
    folder = Path(destination)
    folder.mkdir(parents=True, exist_ok=True)
    moved = 0
    failures: list[str] = []
    for path in paths:
        target = folder / path.name
        counter = 2
        while target.exists():
            target = folder / f"{path.stem}-{counter}{path.suffix}"
            counter += 1
        try:
            shutil.move(str(path), str(target))
            moved += 1
        except OSError as error:
            failures.append(f"{path.name} — {error}")
    return moved, failures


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
) -> ExportResult:
    """Écrit playlist.bin + toutes les images et sons dans une archive zip.

    ``sound_filter`` permet de ré-encoder un son au passage ; ``progress`` est
    appelé avant chaque fichier et peut renvoyer ``False`` pour interrompre.
    Les fichiers introuvables sont signalés dans le bilan ; l'archive est
    produite malgré tout, sans eux. Une archive naissant vide, rien n'y est
    jamais « inchangé ».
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
                    return ExportResult(missing, len(written))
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
                    return ExportResult(missing, len(written))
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
    return ExportResult(missing, len(written))


def export_covers_beside(
    items: list[dict],
    directory: str | os.PathLike,
    sound_filter: Callable[[dict, bytes], bytes] | None = None,
    progress: Callable[[int, int, str], bool] | None = None,
) -> ExportResult:
    """Écrit les images et sons à côté d'un playlist.bin exporté.

    Un fichier déjà présent et identique n'est pas réécrit : voir
    ``write_if_changed``. Réexporter après avoir changé trois titres ne coûte
    donc plus que la relecture de la carte.
    """
    missing: list[str] = []
    written = unchanged = 0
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
                return ExportResult(missing, written, unchanged)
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
                if write_if_changed(directory / f"{uuid}.jpg", data):
                    written += 1
                else:
                    unchanged += 1
        if item.get("soundpath"):
            step += 1
            if progress is not None and not progress(step, total, f"{uuid}.mp3"):
                return ExportResult(missing, written, unchanged)
            data = sound_bytes(item)
            if data is None:
                missing.append(f"{uuid}.mp3")
            else:
                if sound_filter is not None:
                    data = sound_filter(item, data)
                if write_if_changed(directory / f"{uuid}.mp3", data):
                    written += 1
                else:
                    unchanged += 1
    return ExportResult(missing, written, unchanged)
