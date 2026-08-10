# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Lecture et écriture du format binaire ``playlist.bin`` de l'enceinte Merlin.

Ce module ne dépend que de la bibliothèque standard : il décrit uniquement le
format de fichier, sans rien savoir de l'interface graphique.

Chaque entrée occupe exactement 152 octets, en little-endian :

===========  =======  ==============================================
Décalage     Taille   Champ
===========  =======  ==============================================
0            2        ``id``
2            2        ``parent_id``
4            2        ``order``        (rang dans la fratrie)
6            2        ``nb_children``
8            2        ``fav_order``    (rang dans les favoris, 0 = pas favori)
10           2        ``type``
12           4        ``limit_time``   (date d'expiration, epoch)
16           4        ``add_time``     (date d'ajout, epoch)
20           1+64     ``uuid``         (longueur + UTF-8, complété de zéros)
85           1+66     ``title``        (longueur + UTF-8, complété de zéros)
===========  =======  ==============================================
"""

from __future__ import annotations

import struct
import zipfile
from typing import BinaryIO, Iterable

#: Mot de passe des archives fournies par La Chouette Radio.
ARCHIVE_PASSWORD = b"ChouetteRadio"

RECORD_SIZE = 152
UUID_FIELD_SIZE = 64
TITLE_FIELD_SIZE = 66

_ZERO = b"\x00"

#: Ordre canonique des champs d'une entrée de playlist.
FIELDS = (
    "id",
    "parent_id",
    "order",
    "nb_children",
    "fav_order",
    "type",
    "limit_time",
    "add_time",
    "uuid",
    "title",
)


class PlaylistFormatError(ValueError):
    """Le flux lu ne respecte pas le format attendu."""


# ---------------------------------------------------------------------------
# playlist.bin
# ---------------------------------------------------------------------------


def read_playlist(stream: BinaryIO) -> list[dict]:
    """Décode un flux ``playlist.bin`` et renvoie la liste des entrées."""
    items: list[dict] = []
    while True:
        record = stream.read(RECORD_SIZE)
        if not record:
            break
        if len(record) < RECORD_SIZE:
            raise PlaylistFormatError(
                f"Entrée n°{len(items) + 1} incomplète "
                f"({len(record)} octets au lieu de {RECORD_SIZE})."
            )
        items.append(_decode_record(record, len(items) + 1))
    if not items:
        raise PlaylistFormatError("Le fichier est vide.")
    return items


def _decode_record(record: bytes, position: int) -> dict:
    (
        item_id,
        parent_id,
        order,
        nb_children,
        fav_order,
        item_type,
        limit_time,
        add_time,
    ) = struct.unpack_from("<6H2I", record, 0)

    uuid_value = _decode_string(record, 20, UUID_FIELD_SIZE, position, "uuid")
    title = _decode_string(record, 85, TITLE_FIELD_SIZE, position, "titre")

    return {
        "id": item_id,
        "parent_id": parent_id,
        "order": order,
        "nb_children": nb_children,
        "fav_order": fav_order,
        "type": item_type,
        "limit_time": limit_time,
        "add_time": add_time,
        "uuid": uuid_value,
        "title": title,
    }


def _decode_string(record: bytes, offset: int, field_size: int, position: int, label: str) -> str:
    length = record[offset]
    if length > field_size:
        raise PlaylistFormatError(
            f"Entrée n°{position} : longueur de {label} invalide ({length} > {field_size})."
        )
    raw = record[offset + 1 : offset + 1 + length]
    try:
        return raw.decode("UTF-8")
    except UnicodeDecodeError as error:
        raise PlaylistFormatError(f"Entrée n°{position} : {label} illisible.") from error


def write_playlist(stream: BinaryIO, items: Iterable[dict]) -> None:
    """Encode une liste d'entrées dans un flux binaire."""
    for position, item in enumerate(items, start=1):
        stream.write(_encode_record(item, position))


def _encode_record(item: dict, position: int) -> bytes:
    record = bytearray(RECORD_SIZE)
    struct.pack_into(
        "<6H2I",
        record,
        0,
        int(item["id"]),
        int(item["parent_id"]),
        int(item["order"]),
        int(item["nb_children"]),
        int(item["fav_order"]),
        int(item["type"]),
        int(item["limit_time"]),
        int(item["add_time"]),
    )
    _encode_string(record, 20, UUID_FIELD_SIZE, item.get("uuid", ""), position, "nom de fichier")
    _encode_string(record, 85, TITLE_FIELD_SIZE, item.get("title", ""), position, "titre")
    return bytes(record)


def _encode_string(
    record: bytearray, offset: int, field_size: int, value: str, position: int, label: str
) -> None:
    raw = value.encode("UTF-8")
    if len(raw) > field_size:
        raise PlaylistFormatError(
            f"Entrée n°{position} : le {label} « {value} » fait {len(raw)} octets, "
            f"or la Merlin en accepte {field_size} au maximum."
        )
    record[offset] = len(raw)
    record[offset + 1 : offset + 1 + len(raw)] = raw


def utf8_length(value: str) -> int:
    """Longueur en octets UTF-8 — c'est elle qui compte pour la Merlin."""
    return len(value.encode("UTF-8"))


def truncate_utf8(value: str, max_bytes: int) -> str:
    """Tronque ``value`` sans jamais couper un caractère en deux."""
    raw = value.encode("UTF-8")
    if len(raw) <= max_bytes:
        return value
    return raw[:max_bytes].decode("UTF-8", errors="ignore")


# ---------------------------------------------------------------------------
# Archives zip
# ---------------------------------------------------------------------------


def zip_has(zfile: zipfile.ZipFile, name: str) -> bool:
    try:
        zfile.getinfo(name)
    except KeyError:
        return False
    return True


def read_zip_member(zfile: zipfile.ZipFile, name: str) -> bytes:
    """Lit un membre d'archive, chiffré (mot de passe Chouette Radio) ou non."""
    try:
        return zfile.read(name)
    except RuntimeError:
        return zfile.read(name, pwd=ARCHIVE_PASSWORD)


# ---------------------------------------------------------------------------
# Détection du JPEG progressif
# ---------------------------------------------------------------------------


def is_progressive_jpeg(data: bytes) -> bool:
    """Indique si ``data`` est un JPEG progressif.

    Toutes les révisions de la Merlin ne savent pas décoder ce sous-format ; on
    préfère prévenir l'utilisateur plutôt que de lui livrer une image muette.
    Renvoie ``False`` si le fichier n'est pas un JPEG exploitable.
    """
    if len(data) < 4 or data[0] != 0xFF or data[1] != 0xD8:
        return False

    offset = 2
    end = len(data)
    while offset + 1 < end:
        if data[offset] != 0xFF:
            offset += 1
            continue
        marker = data[offset + 1]
        offset += 2
        if marker in (0xC2, 0xC6, 0xCA):  # SOF progressif (0/1/2)
            return True
        if marker in (0xC0, 0xC1, 0xC3, 0xC5, 0xC7, 0xC9, 0xCB, 0xCD, 0xCE, 0xCF):
            return False  # SOF séquentiel
        if marker in (0x01, 0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue  # marqueurs sans charge utile
        if marker == 0xDA:  # début du flux compressé : plus rien à analyser
            return False
        if offset + 2 > end:
            return False
        (segment_size,) = struct.unpack_from(">H", data, offset)
        offset += max(segment_size, 2)
    return False
