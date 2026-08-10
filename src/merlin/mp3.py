# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Lecture des caractéristiques d'un fichier MP3, sans dépendance externe.

Assez pour répondre aux questions que pose la Merlin : est-ce bien un MP3,
quel débit, combien de canaux, quelle fréquence d'échantillonnage ?
"""

from __future__ import annotations

from dataclasses import dataclass

# Débits en kb/s, indexés par le champ « bitrate index » de l'en-tête de trame.
_BITRATES_V1_L3 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
_BITRATES_V2_L3 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)

_SAMPLE_RATES = {
    3: (44100, 48000, 32000),  # MPEG-1
    2: (22050, 24000, 16000),  # MPEG-2
    0: (11025, 12000, 8000),  # MPEG-2.5
}

_VERSION_NAMES = {3: "MPEG-1", 2: "MPEG-2", 0: "MPEG-2.5"}
_CHANNEL_NAMES = {0: "stéréo", 1: "stéréo joint", 2: "double mono", 3: "mono"}


@dataclass(frozen=True)
class Mp3Info:
    version: int  # 3 = MPEG-1, 2 = MPEG-2, 0 = MPEG-2.5
    layer: int  # 3 = Layer III
    bitrate: int  # kb/s (débit de la première trame)
    sample_rate: int  # Hz
    channels: int  # 1 ou 2
    channel_mode: int  # 0..3, voir _CHANNEL_NAMES
    variable: bool  # débit variable (en-tête Xing/Info/VBRI)
    duration: float  # secondes, estimation

    @property
    def version_name(self) -> str:
        return _VERSION_NAMES.get(self.version, "?")

    @property
    def channel_name(self) -> str:
        return _CHANNEL_NAMES.get(self.channel_mode, "?")

    def describe(self) -> str:
        debit = f"~{self.bitrate} kb/s (VBR)" if self.variable else f"{self.bitrate} kb/s"
        return f"MP3 · {debit} · {self.channel_name} · {format_rate(self.sample_rate)}"


def _id3_offset(data: bytes) -> int:
    """Longueur de l'étiquette ID3v2 en tête de fichier, s'il y en a une."""
    if len(data) < 10 or data[:3] != b"ID3":
        return 0
    size = 0
    for byte in data[6:10]:
        if byte & 0x80:  # entier « syncsafe » : le bit de poids fort est nul
            return 0
        size = (size << 7) | byte
    return 10 + size


def tag_size(data: bytes) -> int:
    """Taille, en octets, de l'étiquette ID3v2 en tête de fichier (0 s'il n'y en a pas).

    C'est tout ce que la Merlin doit sauter avant d'atteindre le son. Une
    étiquette démesurée — une pochette en pleine résolution, typiquement — la
    fait redémarrer : voir ``conformity.MAX_TAG_BYTES``.
    """
    return _id3_offset(data)


def strip_tag(data: bytes) -> bytes:
    """Retire l'étiquette ID3v2 de tête, sans toucher au son.

    Aucun ré-encodage : on se contente de rendre le fichier à partir de sa
    première trame. La pochette embarquée disparaît, ce qui ne coûte rien —
    l'enceinte affiche le ``.jpg`` posé à côté, jamais celle du MP3.
    """
    offset = _id3_offset(data)
    return data[offset:] if offset else data


def _parse_header(data: bytes, offset: int) -> tuple[Mp3Info, int] | None:
    """Décode une en-tête de trame ; renvoie (infos, longueur de la trame)."""
    if offset + 4 > len(data):
        return None
    h0, h1, h2, h3 = data[offset : offset + 4]
    if h0 != 0xFF or (h1 & 0xE0) != 0xE0:
        return None

    version = (h1 >> 3) & 0x03  # 1 = réservé
    layer_bits = (h1 >> 1) & 0x03  # 0 = réservé
    if version == 1 or layer_bits == 0:
        return None
    layer = 4 - layer_bits

    bitrate_index = (h2 >> 4) & 0x0F
    rate_index = (h2 >> 2) & 0x03
    if bitrate_index in (0, 15) or rate_index == 3:
        return None

    table = _BITRATES_V1_L3 if version == 3 else _BITRATES_V2_L3
    bitrate = table[bitrate_index]
    sample_rate = _SAMPLE_RATES[version][rate_index]
    padding = (h2 >> 1) & 0x01
    channel_mode = (h3 >> 6) & 0x03

    if layer == 1:
        samples_per_frame = 384
        length = (12 * bitrate * 1000 // sample_rate + padding) * 4
    else:
        samples_per_frame = 1152 if version == 3 else 576
        length = samples_per_frame // 8 * bitrate * 1000 // sample_rate + padding
    if length <= 4:
        return None

    info = Mp3Info(
        version=version,
        layer=layer,
        bitrate=bitrate,
        sample_rate=sample_rate,
        channels=1 if channel_mode == 3 else 2,
        channel_mode=channel_mode,
        variable=False,
        duration=0.0,
    )
    return info, length


def _find_first_frame(data: bytes, start: int) -> tuple[Mp3Info, int, int] | None:
    """Cherche une trame suivie d'une seconde : c'est ce qui écarte les faux positifs."""
    limit = min(len(data), start + 128 * 1024)
    offset = start
    while offset < limit:
        index = data.find(b"\xff", offset)
        if index < 0 or index >= limit:
            return None
        parsed = _parse_header(data, index)
        if parsed is not None:
            info, length = parsed
            following = _parse_header(data, index + length)
            if following is not None or index + length >= len(data):
                return info, index, length
        offset = index + 1
    return None


def _vbr_header(data: bytes, frame_start: int, frame_length: int) -> tuple[int | None, bool] | None:
    """En-tête de première trame : (nombre de trames, débit variable).

    ``Xing`` et ``VBRI`` signalent un débit variable ; ``Info`` est la variante
    que LAME écrit pour un fichier à débit *constant* — les confondre reviendrait
    à traiter comme non conforme un MP3 parfaitement réglé.
    Renvoie ``None`` quand la première trame ne porte aucun de ces en-têtes.
    """
    frame = data[frame_start : frame_start + frame_length]
    for marker, variable in ((b"Xing", True), (b"Info", False)):
        position = frame.find(marker)
        if position < 0:
            continue
        flags_at = position + 4
        if flags_at + 8 > len(frame):
            return None, variable
        flags = int.from_bytes(frame[flags_at : flags_at + 4], "big")
        if flags & 0x01:
            return int.from_bytes(frame[flags_at + 4 : flags_at + 8], "big"), variable
        return None, variable

    position = frame.find(b"VBRI")
    if position >= 0 and position + 18 <= len(frame):
        return int.from_bytes(frame[position + 14 : position + 18], "big"), True
    return None


def read_info(data: bytes, total_size: int | None = None) -> Mp3Info | None:
    """Analyse un fichier MP3 en mémoire. Renvoie ``None`` si ce n'en est pas un.

    ``data`` peut n'être que le début du fichier : les caractéristiques tiennent
    dans les premières trames. ``total_size`` sert alors à estimer la durée.
    """
    if not data:
        return None
    start = _id3_offset(data)
    found = _find_first_frame(data, start)
    if found is None:
        return None
    info, frame_start, frame_length = found

    samples_per_frame = 1152 if info.version == 3 else 576
    if info.layer == 1:
        samples_per_frame = 384

    size = len(data) if total_size is None else total_size
    header = _vbr_header(data, frame_start, frame_length)
    frames, variable = header if header is not None else (None, False)

    if frames:
        duration = frames * samples_per_frame / info.sample_rate
    elif info.bitrate:
        duration = (size - frame_start) * 8 / (info.bitrate * 1000)
    else:
        duration = 0.0

    if variable and duration:
        # L'en-tête occupe une trame entière qui ne contient pas de son.
        audio_bytes = max(0, size - frame_start - frame_length)
        bitrate = round(audio_bytes * 8 / duration / 1000)
    else:
        bitrate = info.bitrate

    return Mp3Info(
        version=info.version,
        layer=info.layer,
        bitrate=bitrate,
        sample_rate=info.sample_rate,
        channels=info.channels,
        channel_mode=info.channel_mode,
        variable=variable,
        duration=duration,
    )


def format_rate(hertz: int) -> str:
    """Fréquence d'échantillonnage en kHz, avec la virgule décimale française."""
    return f"{hertz / 1000:g}".replace(".", ",") + " kHz"


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    return f"{total // 60}:{total % 60:02d}"
