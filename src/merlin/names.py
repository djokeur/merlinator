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

#: Forme de normalisation Unicode retenue pour la carte. Voir l'entête.
CANONICAL_FORM = "NFD"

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
