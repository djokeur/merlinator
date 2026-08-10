# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Noms de fichiers écrits sur la carte micro-SD.

La Merlin ouvre chaque son en collant « .mp3 » derrière le champ ``uuid`` de
``playlist.bin``. Le nom rangé dans la playlist doit donc correspondre *octet
pour octet* à celui que porte le fichier sur la carte, sans quoi le morceau
reste muet. Trois pièges rompent cette correspondance :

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

Ce module est une feuille : il ne dépend que de la bibliothèque standard, pour
que ``playlist_io`` comme ``media`` puissent s'appuyer dessus.
"""

from __future__ import annotations

import unicodedata

#: Forme de normalisation Unicode retenue pour la carte. Voir l'entête.
CANONICAL_FORM = "NFD"

#: Taille du champ ``uuid`` de playlist.bin. ``playlist_io.UUID_FIELD_SIZE``
#: fait foi ; la valeur est répétée ici pour garder le module sans dépendance.
MAX_BYTES = 64

#: Caractères qu'une partition FAT32 refuse dans un nom de fichier.
ILLEGAL_CHARACTERS = '"*/:<>?\\|'

#: Ce qui les remplace : discret, et légal partout.
REPLACEMENT = "-"


def truncate(value: str, max_bytes: int = MAX_BYTES) -> str:
    """Tronque ``value`` à ``max_bytes`` sans jamais couper un caractère en deux."""
    raw = value.encode("UTF-8")
    if len(raw) <= max_bytes:
        return value
    return raw[:max_bytes].decode("UTF-8", errors="ignore")


def for_card(name: str, max_bytes: int = MAX_BYTES) -> str:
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
    cleaned = unicodedata.normalize(CANONICAL_FORM, cleaned)
    cleaned = truncate(cleaned.strip(" "), max_bytes)
    # La troncature peut redéposer un espace en fin de nom.
    return cleaned.rstrip(" ")


def is_canonical(name: str, max_bytes: int = MAX_BYTES) -> bool:
    """``True`` si ``name`` traversera la carte sans être réécrit."""
    return not name or name == for_card(name, max_bytes)


def hazards(name: str, max_bytes: int = MAX_BYTES) -> list[str]:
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

    if unicodedata.normalize(CANONICAL_FORM, name) != name:
        problems.append("accents composés, que la carte réécrit en forme décomposée")

    normalised = unicodedata.normalize(CANONICAL_FORM, name)
    length = len(normalised.encode("UTF-8"))
    if length > max_bytes:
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


def repair(items: list[dict], max_bytes: int = MAX_BYTES) -> list[tuple[str, str, str]]:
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
    taken = {item.get("uuid", "") for item in items if is_canonical(item.get("uuid", ""), max_bytes)}

    for item in items:
        original = item.get("uuid", "")
        if not original or is_canonical(original, max_bytes):
            continue

        candidate = for_card(original, max_bytes)
        if candidate in taken:
            counter = 2
            while True:
                suffix = f"-{counter}"
                candidate = for_card(original, max_bytes - len(suffix)) + suffix
                if candidate not in taken:
                    break
                counter += 1

        taken.add(candidate)
        item.setdefault("source_uuid", original)
        item["uuid"] = candidate
        changes.append((item.get("title", "") or "(sans titre)", original, candidate))

    return changes
