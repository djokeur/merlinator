# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Noms de fichiers écrits sur la carte micro-SD.

La Merlin ouvre chaque son en collant « .mp3 » derrière le champ ``uuid`` de
``playlist.bin``. Le nom rangé dans la playlist doit donc correspondre *octet
pour octet* à celui que porte le fichier sur la carte, sans quoi le morceau
reste muet — quand l'enceinte ne redémarre pas.

D'où la règle que suit Merlinator : **le nom d'un fichier n'est pas son titre**.
Chaque son reçoit un identifiant tiré au sort (``new_identifier``), trente-six
caractères ASCII, exactement comme les fichiers d'origine de l'enceinte. Le
titre affiché vit dans un champ à part, où sa ponctuation et sa longueur ne
gênent personne. C'est la seule façon d'échapper d'un coup aux pièges décrits
ci-dessous.

Le reste du module les traite quand même : une carte gravée par une version
antérieure porte des noms tirés des titres, et il faut savoir les relire, les
signaler et les remettre d'aplomb. Quatre pièges rompent la correspondance :

* **Les accents.** « â » s'écrit soit d'un seul caractère (forme composée,
  NFC), soit d'un « a » suivi d'un accent combinant (forme décomposée, NFD).
  Les deux s'affichent pareil et ne s'encodent pas pareil. Or macOS réécrit
  systématiquement en NFD les noms qu'on pose sur une partition FAT32, quelle
  que soit la forme fournie : une playlist en NFC ne peut alors désigner aucun
  fichier. On écrit donc tout en NFD, la seule forme qui survive à l'aller-
  retour aussi bien sous macOS que sous Windows.

* **Les caractères interdits par FAT32.** ``/`` et ``:`` en particulier, qu'un
  titre comme « AC/DC — Highway » amène sans prévenir.

* **Les espaces en bordure.** Les pilotes FAT les rabotent volontiers ; le nom
  survivant ne ressemble alors plus à celui de la playlist.

* **La longueur.** Passé une soixantaine de caractères, la Merlin n'ouvre plus
  le fichier et redémarre. Voir ``MAX_FILENAME_CHARS``.

Ce module est une feuille : il ne dépend que de la bibliothèque standard, pour
que ``playlist_io`` comme ``media`` puissent s'appuyer dessus.
"""

from __future__ import annotations

import re
import unicodedata
import uuid as uuid_module
from typing import NamedTuple

#: Forme de normalisation Unicode retenue pour les *noms de fichiers*. Voir
#: l'entête : c'est celle que la carte impose.
CANONICAL_FORM = "NFD"

#: Forme retenue pour les *titres*, et c'est l'inverse.
#:
#: Un titre n'est pas ouvert par le système de fichiers, il est dessiné par la
#: police de l'enceinte. Or celle-ci a des glyphes précomposés — « ê » d'un
#: seul tenant — et aucun pour les accents combinants : un titre décomposé
#: s'affiche « e » suivi d'un carré. Les 33 titres accentués d'origine sont
#: tous en NFC, et s'affichent correctement ; c'est la référence.
DISPLAY_FORM = "NFC"

#: Taille du champ ``uuid`` de playlist.bin. ``playlist_io.UUID_FIELD_SIZE``
#: fait foi ; la valeur est répétée ici pour garder le module sans dépendance.
FIELD_BYTES = 64

#: Longueur de « .mp3 » et « .jpg », que la Merlin colle derrière l'identifiant.
EXTENSION_LENGTH = 4

#: Longueur maximale du *nom de fichier complet*, extension comprise.
#:
#: Le champ de playlist.bin en accepte 64 octets, mais la Merlin cale bien
#: avant : un nom de 67 caractères la fait redémarrer, et sa pochette ne
#: s'affiche pas davantage — preuve que le fichier n'est même pas ouvert, le
#: JPEG étant par ailleurs irréprochable. Le firmware assemble sans doute le
#: chemin dans un tampon de taille fixe, à la manière d'un FatFs compilé avec
#: un ``FF_MAX_LFN`` étroit.
#:
#: La limite exacte n'a pas été mesurée. On se cale donc sur le terrain connu :
#: les sons d'usine tiennent en 40 caractères — un identifiant de 36 plus
#: l'extension — et c'est aussi ce que produit ``new_identifier``. Quatre
#: caractères de marge suffisent ; rien ici n'a besoin de noms plus longs.
MAX_FILENAME_CHARS = 44
MAX_FILENAME_BYTES = 46

#: Ce qu'il reste pour l'identifiant lui-même.
MAX_CHARS = MAX_FILENAME_CHARS - EXTENSION_LENGTH
MAX_BYTES = min(FIELD_BYTES, MAX_FILENAME_BYTES - EXTENSION_LENGTH)

#: Caractères qu'une partition FAT32 refuse dans un nom de fichier.
ILLEGAL_CHARACTERS = '"*/:<>?\\|'

#: Ce qui les remplace : discret, et légal partout.
REPLACEMENT = "-"


#: Un identifiant d'usine : cinq groupes hexadécimaux, 36 caractères en tout.
_IDENTIFIER = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def new_identifier() -> str:
    """Identifiant neuf, à la façon des fichiers d'origine de l'enceinte.

    Trente-six caractères ASCII : ni accent à normaliser, ni caractère que
    FAT32 refuse, ni longueur qui déborde le tampon du firmware. Le titre
    affiché par la Merlin est stocké à part et reste ce que l'utilisateur veut.
    """
    return str(uuid_module.uuid4())


def is_identifier(name: str) -> bool:
    """``True`` si ``name`` est déjà un identifiant de cette forme."""
    return bool(_IDENTIFIER.match(name))


def truncate(value: str, max_bytes: int = MAX_BYTES) -> str:
    """Tronque ``value`` à ``max_bytes`` sans jamais couper un caractère en deux."""
    raw = value.encode("UTF-8")
    if len(raw) <= max_bytes:
        return value
    return raw[:max_bytes].decode("UTF-8", errors="ignore")


def for_card(name: str, max_bytes: int = MAX_BYTES, max_chars: int = MAX_CHARS) -> str:
    """Forme canonique de ``name`` : celle qui sera écrite sur la carte.

    Normalise les accents, remplace les caractères interdits, retire les
    espaces de bordure et raccourcit au besoin. La troncature vient en dernier :
    la normalisation NFD *allonge* le nom (« â » passe de deux à trois octets),
    couper avant elle laisserait repasser la limite.
    """
    if not name:
        return name

    cleaned = "".join(
        REPLACEMENT if character in ILLEGAL_CHARACTERS or ord(character) < 0x20 else character
        for character in name
    )
    cleaned = unicodedata.normalize(CANONICAL_FORM, cleaned).strip(" ")
    # Deux plafonds à respecter : le nombre de caractères, que le firmware
    # compte pour dimensionner son tampon, et le nombre d'octets, que le champ
    # de playlist.bin ne peut pas dépasser.
    cleaned = truncate(cleaned[:max_chars], max_bytes)
    # La troncature peut redéposer un espace en fin de nom.
    return cleaned.rstrip(" ")


def is_canonical(name: str, max_bytes: int = MAX_BYTES, max_chars: int = MAX_CHARS) -> bool:
    """``True`` si ``name`` traversera la carte sans être réécrit."""
    return not name or name == for_card(name, max_bytes, max_chars)


def hazards(name: str, max_bytes: int = MAX_BYTES, max_chars: int = MAX_CHARS) -> list[str]:
    """Ce qui, dans ``name``, empêcherait la Merlin de retrouver le fichier.

    Renvoie des constats en clair, prêts à figurer dans le rapport d'export.
    """
    problems: list[str] = []
    if not name:
        return problems

    illegal = sorted({c for c in name if c in ILLEGAL_CHARACTERS or ord(c) < 0x20})
    if illegal:
        listing = " ".join(f"« {c} »" if ord(c) >= 0x20 else "caractère de contrôle" for c in illegal)
        problems.append(f"caractère interdit par FAT32 : {listing}")

    if name != name.strip(" "):
        side = "au début" if name != name.lstrip(" ") else "à la fin"
        problems.append(f"espace {side} du nom, que la carte peut raboter")

    normalised = unicodedata.normalize(CANONICAL_FORM, name)
    if normalised != name:
        problems.append("accents composés, que la carte réécrit en forme décomposée")

    if len(normalised) > max_chars:
        problems.append(
            f"nom de fichier de {len(normalised) + EXTENSION_LENGTH} caractères — "
            f"au-delà de {MAX_FILENAME_CHARS}, la Merlin ne l'ouvre pas et redémarre"
        )
    elif len(normalised.encode("UTF-8")) > max_bytes:
        length = len(normalised.encode("UTF-8"))
        problems.append(f"{length} octets une fois normalisé, au lieu de {max_bytes} au maximum")

    return problems


def variants(name: str) -> tuple[str, ...]:
    """Écritures possibles de ``name``, pour retrouver un fichier malgré tout.

    Sert à la *lecture* : une carte déjà gravée peut porter des noms dans une
    autre forme que sa playlist — c'est précisément le défaut qu'on corrige à
    l'écriture. Plutôt que de déclarer le son introuvable, on essaie les
    variantes plausibles. L'ordre va du plus fidèle au plus permissif.
    """
    if not name:
        return ()
    candidates = [
        name,
        unicodedata.normalize("NFD", name),
        unicodedata.normalize("NFC", name),
        for_card(name),
    ]
    stripped = name.rstrip(" ")
    if stripped != name:
        candidates.extend(
            (stripped, unicodedata.normalize("NFD", stripped), unicodedata.normalize("NFC", stripped))
        )

    seen: set[str] = set()
    ordered: list[str] = []
    for candidate in candidates:
        if candidate and candidate not in seen:
            seen.add(candidate)
            ordered.append(candidate)
    return tuple(ordered)


def for_display(title: str) -> str:
    """Titre tel que la Merlin saura le dessiner : accents recomposés."""
    return unicodedata.normalize(DISPLAY_FORM, title) if title else title


def title_is_drawable(title: str) -> bool:
    """``False`` si l'enceinte afficherait un carré à la place d'un accent."""
    return not title or title == for_display(title)


def repair_titles(items: list[dict]) -> list[tuple[str, str]]:
    """Recompose les accents des titres. Renvoie les couples ``(avant, après)``.

    La recomposition ne fait que raccourcir : aucun titre ne peut déborder du
    champ de playlist.bin qui l'accueillait déjà.
    """
    changes: list[tuple[str, str]] = []
    for item in items:
        original = item.get("title", "")
        if title_is_drawable(original):
            continue
        item["title"] = for_display(original)
        changes.append((original, item["title"]))
    return changes


class Repairs(NamedTuple):
    """Ce qu'il a fallu corriger avant d'écrire sur la carte."""

    renamed: list[tuple[str, str, str]]  # (titre, ancien nom, nouveau nom)
    retitled: list[tuple[str, str]]  # (ancien titre, nouveau titre)

    def __bool__(self) -> bool:
        return bool(self.renamed or self.retitled)


def repair_all(items: list[dict], max_bytes: int = MAX_BYTES, max_chars: int = MAX_CHARS) -> Repairs:
    """Remet noms de fichiers *et* titres dans la forme qu'attend l'enceinte.

    Les deux vont dans des sens opposés — décomposé pour les noms, recomposé
    pour les titres — d'où l'intérêt de les corriger d'un même geste, au même
    endroit, plutôt que de laisser le choix à chaque appelant.
    """
    return Repairs(
        renamed=repair(items, max_bytes, max_chars),
        retitled=repair_titles(items),
    )


def adopt_identifiers(items: list[dict]) -> list[tuple[str, str, str]]:
    """Donne un identifiant d'usine aux entrées qui portent encore un titre.

    Les premières versions de Merlinator nommaient les fichiers d'après le
    titre du morceau. C'était lisible, mais chaque titre apportait ses accents,
    sa ponctuation et sa longueur — autant d'occasions pour la Merlin de ne
    plus retrouver le fichier, voire de redémarrer. Un identifiant tiré au sort
    n'a aucun de ces défauts, et c'est déjà ce que reçoivent les menus.

    Modifie ``items`` sur place et renvoie des triplets ``(titre, avant,
    après)``. L'ancien nom passe dans ``source_uuid`` : c'est lui qui désigne
    encore le fichier là où il se trouve aujourd'hui.
    """
    changes: list[tuple[str, str, str]] = []
    for item in items:
        original = item.get("uuid", "")
        if not original or is_identifier(original):
            continue
        if not item.get("source_uuid"):
            item["source_uuid"] = original
        item["uuid"] = new_identifier()
        changes.append((item.get("title", "") or "(sans titre)", original, item["uuid"]))
    return changes


def repair(
    items: list[dict], max_bytes: int = MAX_BYTES, max_chars: int = MAX_CHARS
) -> list[tuple[str, str, str]]:
    """Met les identifiants d'une liste d'entrées à la forme de la carte.

    Modifie ``items`` sur place — on lui passe la liste fraîchement construite
    pour l'export, jamais le modèle affiché. Renvoie les changements sous forme
    de triplets ``(titre, avant, après)``.

    L'ancien nom est conservé dans ``source_uuid`` : c'est encore lui qui
    désigne le fichier dans la carte ou l'archive d'origine, dont on va lire le
    contenu. Seule la copie exportée porte le nom corrigé.

    Les collisions éventuelles sont écartées : deux noms distincts ne doivent
    jamais se réduire au même fichier, sous peine d'en perdre un.
    """
    changes: list[tuple[str, str, str]] = []
    taken = {
        item.get("uuid", "")
        for item in items
        if is_canonical(item.get("uuid", ""), max_bytes, max_chars)
    }

    for item in items:
        original = item.get("uuid", "")
        if not original or is_canonical(original, max_bytes, max_chars):
            continue

        candidate = for_card(original, max_bytes, max_chars)
        if candidate in taken:
            counter = 2
            while True:
                suffix = f"-{counter}"
                candidate = (
                    for_card(original, max_bytes - len(suffix), max_chars - len(suffix)) + suffix
                )
                if candidate not in taken:
                    break
                counter += 1

        taken.add(candidate)
        if not item.get("source_uuid"):
            item["source_uuid"] = original
        item["uuid"] = candidate
        changes.append((item.get("title", "") or "(sans titre)", original, candidate))

    return changes
