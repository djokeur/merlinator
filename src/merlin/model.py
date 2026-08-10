# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Sémantique des entrées de playlist : types, valeurs par défaut, normalisation."""

from __future__ import annotations

import uuid as uuid_module
from time import time

from . import DEFAULT_PICS

# Le champ ``type`` porte un drapeau dans le bit 5 (valeur 32) dont le rôle
# exact est inconnu ; seule la valeur modulo 32 identifie la nature de l'entrée.
KIND_MASK = 32

TYPE_ROOT = 1
KIND_MENU = 2  # menu (dossier)
KIND_SOUND = 4  # son (mp3)
KIND_NEW_MENU = 6  # menu créé par Merlinator
KIND_FAVORITES = 10  # dossier spécial « Favoris »
KIND_RECENT = 18  # dossier spécial « Ajouts récents »

#: Longueurs maximales imposées par le format binaire.
MAX_UUID_BYTES = 64
MAX_TITLE_BYTES = 66


def kind(item_type: int) -> int:
    return int(item_type) % KIND_MASK


def is_root(item_type: int) -> bool:
    return int(item_type) == TYPE_ROOT


def is_menu(item_type: int) -> bool:
    return kind(item_type) in (KIND_MENU, KIND_NEW_MENU)


def is_sound(item_type: int) -> bool:
    return kind(item_type) == KIND_SOUND


def is_favorites_folder(item_type: int) -> bool:
    return kind(item_type) == KIND_FAVORITES


def is_recent_folder(item_type: int) -> bool:
    return kind(item_type) == KIND_RECENT


def is_special_folder(item_type: int) -> bool:
    """Dossiers gérés par l'enceinte elle-même : on les préserve sans les éditer."""
    return is_favorites_folder(item_type) or is_recent_folder(item_type)


def is_container(item_type: int) -> bool:
    """Une entrée qui peut accueillir des enfants."""
    return is_menu(item_type) or is_special_folder(item_type) or is_root(item_type)


# ---------------------------------------------------------------------------
# Entrées par défaut d'une nouvelle session
# ---------------------------------------------------------------------------

ROOT_ITEM = {
    "id": 1,
    "parent_id": 0,
    "order": 0,
    "nb_children": 0,
    "fav_order": 0,
    "type": TYPE_ROOT,
    "limit_time": 0,
    "add_time": 0,
    "uuid": "",
    "title": "Root",
    "imagepath": "",
    "soundpath": "",
}

FAVORITES_ITEM = {
    "id": 2,
    "parent_id": 1,
    "order": 0,
    "nb_children": 0,
    "fav_order": 0,
    "type": KIND_FAVORITES,
    "limit_time": 0,
    "add_time": 0,
    "uuid": "cd6949db-7c5f-486a-aa2b-48a80a7950d5",
    "title": "Merlin_favorite",
    "imagepath": str(DEFAULT_PICS),
    "soundpath": "",
}

RECENT_ITEM = {
    "id": 3,
    "parent_id": 1,
    "order": 1,
    "nb_children": 0,
    "fav_order": 0,
    "type": KIND_RECENT,
    "limit_time": 0,
    "add_time": 0,
    "uuid": "8794f486-c461-4ace-a44b-85c359f84017",
    "title": "Merlin_discover",
    "imagepath": str(DEFAULT_PICS),
    "soundpath": "",
}


def default_items() -> list[dict]:
    """Les trois entrées minimales attendues par l'enceinte."""
    return [dict(ROOT_ITEM), dict(FAVORITES_ITEM), dict(RECENT_ITEM)]


def new_menu(title: str = "Nouveau menu") -> dict:
    return {
        "id": 0,
        "parent_id": 0,
        "order": 0,
        "nb_children": 0,
        "fav_order": 0,
        "type": KIND_NEW_MENU,
        "limit_time": 0,
        "add_time": int(time()),
        "uuid": str(uuid_module.uuid4()),
        "title": title,
        "imagepath": "",
        "soundpath": "",
    }


def new_sound(title: str, soundpath: str) -> dict:
    """Nouveau son. L'identifiant est tiré au sort, comme pour un menu —
    voir ``names.new_identifier`` pour la raison."""
    return {
        "id": 0,
        "parent_id": 0,
        "order": 0,
        "nb_children": 0,
        "fav_order": 0,
        "type": KIND_SOUND,
        "limit_time": 0,
        "add_time": int(time()),
        "uuid": str(uuid_module.uuid4()),
        "title": title,
        "imagepath": "",
        "soundpath": soundpath,
    }


# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

_INT_FIELDS = (
    "id",
    "parent_id",
    "order",
    "nb_children",
    "fav_order",
    "type",
    "limit_time",
    "add_time",
)
#: ``source_uuid`` retient le nom que le fichier porte *là où il se trouve
#: aujourd'hui*, quand il diffère de celui qu'il portera sur la carte. Il doit
#: traverser l'arbre et les sessions enregistrées, sans quoi on ne saurait plus
#: où lire le son après un renommage. La playlist binaire, elle, l'ignore.
_STR_FIELDS = ("uuid", "source_uuid", "title", "imagepath", "soundpath")


def normalize(item: dict) -> dict:
    """Ramène une entrée à des types Python sains.

    Les sessions écrites par Merlinator 1.x stockaient tous les champs sous
    forme de chaînes (héritage des colonnes Tk) : on les récupère ici.
    """
    clean = {}
    for field in _INT_FIELDS:
        value = item.get(field, 0)
        if isinstance(value, int):
            clean[field] = value
        else:
            try:
                clean[field] = int(str(value).strip() or 0)
            except ValueError:
                clean[field] = 0
    for field in _STR_FIELDS:
        value = item.get(field, "")
        clean[field] = "" if value is None else str(value)
    return clean


def describe(item: dict) -> str:
    """Libellé lisible du type d'une entrée."""
    item_type = item.get("type", 0)
    if is_favorites_folder(item_type):
        return "Dossier Favoris"
    if is_recent_folder(item_type):
        return "Dossier Ajouts récents"
    if is_menu(item_type):
        return "Menu"
    if is_sound(item_type):
        return "Son"
    if is_root(item_type):
        return "Racine"
    return f"Type {item_type}"
