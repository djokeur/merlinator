# Copyright 2022 by Cyril Joder.
# All rights reserved.
# This file is part of merlinator, and is released under the
# "MIT License Agreement". Please see the LICENSE file
# that should have been included as part of this package.

"""Contrôle de conformité des fichiers destinés à la carte micro-SD.

Le format attendu par la Merlin est étroit : MP3 stéréo 128 kb/s et JPEG
128×128 non progressif. Ce module compare ce que contient la playlist à ce
profil, et sait ramener un fichier audio aux bonnes caractéristiques quand
ffmpeg est disponible.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import media, model, mp3, names, playlist_io

#: Profil de référence, relevé sur les fichiers d'origine de l'enceinte.
REFERENCE_BITRATE = 128  # kb/s
REFERENCE_SAMPLE_RATE = 44100  # Hz
REFERENCE_CHANNELS = 2  # stéréo

#: Taille maximale tolérée pour l'étiquette ID3v2 d'un son.
#:
#: Une étiquette trop grosse ne rend pas le son inaudible : elle fait
#: *redémarrer l'enceinte*. Le firmware saute l'étiquette dans un tampon de
#: taille fixe, et déborde au-delà. Les sons d'origine de la Merlin plafonnent
#: à 33 ko (une pochette JPEG 400×400) ; un fichier récupéré ailleurs, avec sa
#: pochette d'origine en pleine résolution, atteint facilement dix fois plus et
#: provoque le redémarrage. On se cale au-dessus du maximum constaté d'usine,
#: assez bas pour arrêter les pochettes non redimensionnées.
MAX_TAG_BYTES = 48 * 1024

#: Niveaux de constat, du plus grave au plus anodin.
MISSING = "manquant"
UNREADABLE = "illisible"
DEVIATION = "écart"

#: Formats acceptés à l'ajout : tout ce que ffmpeg sait décoder, ou presque.
AUDIO_EXTENSIONS = (
    "mp3", "wav", "flac", "ogg", "oga", "opus", "m4a", "m4b", "aac", "wma",
    "aiff", "aif", "aifc", "ape", "mka", "amr", "au", "caf", "dsf", "mpc",
    "ra", "tta", "wv",
)
VIDEO_EXTENSIONS = (
    "mp4", "m4v", "mkv", "avi", "mov", "webm", "wmv", "flv", "mpg", "mpeg",
    "mts", "m2ts", "ts", "3gp", "3g2", "ogv", "vob", "asf", "rm", "rmvb",
)


def _pattern(extensions: tuple[str, ...]) -> str:
    return " ".join(f"*.{extension}" for extension in extensions)


#: Filtre du sélecteur de fichiers, à l'ajout d'un son.
MEDIA_FILTER = ";;".join(
    (
        f"Sons et vidéos ({_pattern(AUDIO_EXTENSIONS + VIDEO_EXTENSIONS)})",
        f"Fichiers audio ({_pattern(AUDIO_EXTENSIONS)})",
        f"Vidéos ({_pattern(VIDEO_EXTENSIONS)})",
        "Fichiers MP3 (*.mp3)",
        "Tous les fichiers (*)",
    )
)


def needs_conversion(source: Path) -> bool:
    """Un fichier qui n'est pas déjà un MP3 doit passer par ffmpeg."""
    return source.suffix.lower() != ".mp3"


@dataclass(frozen=True)
class Finding:
    title: str  # titre de l'élément dans la playlist
    filename: str  # nom du fichier tel qu'il sera écrit
    kind: str  # "son", "image", "nom" ou "titre"
    level: str
    detail: str
    fixable: bool  # Merlinator sait y remédier au moment de l'export
    remedy: str = ""  # remède, quand « converti » ne le décrit pas bien

    @property
    def action(self) -> str:
        if self.level == MISSING:
            return "absent de l'export"
        if self.remedy:
            return self.remedy
        return "converti à l'export" if self.fixable else "exporté tel quel"


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    audio_fix: set[str] = field(default_factory=set)  # uuid des sons à ré-encoder
    image_fix: set[str] = field(default_factory=set)  # uuid des images à reconvertir
    tag_fix: set[str] = field(default_factory=set)  # uuid des sons à alléger de leur étiquette
    name_fix: int = 0  # nombre d'identifiants à remettre à la forme de la carte
    title_fix: int = 0  # nombre de titres dont les accents sont à recomposer
    sounds: int = 0
    images: int = 0

    @property
    def missing(self) -> list[Finding]:
        return [f for f in self.findings if f.level == MISSING]

    @property
    def fixable(self) -> list[Finding]:
        return [f for f in self.findings if f.fixable]

    @property
    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if not f.fixable and f.level != MISSING]

    @property
    def clean(self) -> bool:
        return not self.findings

    def summary(self) -> str:
        pieces = [f"{self.sounds} son{'s' if self.sounds > 1 else ''}"]
        pieces.append(f"{self.images} image{'s' if self.images > 1 else ''}")
        text = " et ".join(pieces) + " analysés"
        if self.clean:
            return text + " — tout est conforme."
        details = []
        if self.fixable:
            details.append(f"{len(self.fixable)} à corriger automatiquement")
        if self.blocking:
            details.append(f"{len(self.blocking)} à corriger vous-même")
        if self.missing:
            count = len(self.missing)
            details.append(f"{count} introuvable{'s' if count > 1 else ''}")
        return text + " — " + ", ".join(details) + "."


# ---------------------------------------------------------------------------
# ffmpeg
# ---------------------------------------------------------------------------

_ffmpeg: str | None | bool = False  # False = pas encore cherché


def ffmpeg_path() -> str | None:
    global _ffmpeg
    if _ffmpeg is False:
        _ffmpeg = shutil.which("ffmpeg")
    return _ffmpeg


def audio_conversion_available() -> bool:
    return ffmpeg_path() is not None


def _encode_command(executable: str, source: Path, target: Path) -> list[str]:
    """Ligne de commande ffmpeg produisant un MP3 au profil de la Merlin.

    ``-vn`` écarte la piste vidéo : on peut donc donner un film aussi bien
    qu'un fichier son, seule la bande audio est retenue.
    """
    return [
        executable,
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-i", str(source),
        "-vn",
        "-codec:a", "libmp3lame",
        "-b:a", f"{REFERENCE_BITRATE}k",
        "-ac", str(REFERENCE_CHANNELS),
        "-ar", str(REFERENCE_SAMPLE_RATE),
        "-map_metadata", "-1",
        str(target),
    ]


def _run_ffmpeg(command: list[str]) -> tuple[bool, str]:
    """Exécute ffmpeg sans ouvrir de console ; renvoie (succès, message)."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        result = subprocess.run(command, capture_output=True, timeout=900, creationflags=flags)
    except subprocess.TimeoutExpired:
        return False, "la conversion a pris trop de temps"
    except OSError as error:
        return False, str(error)
    if result.returncode == 0:
        return True, ""
    return False, _readable_error(result.stderr.decode("utf-8", "replace"))


#: Traductions des échecs courants de ffmpeg. La cause utile n'est pas
#: toujours sur la dernière ligne : on cherche dans toute la sortie.
_ERROR_HINTS = (
    ("does not contain any stream", "ce fichier ne contient aucune piste audio"),
    ("no audio stream", "ce fichier ne contient aucune piste audio"),
    ("invalid data found", "format non reconnu ou fichier abîmé"),
    ("no such file", "fichier introuvable"),
    ("permission denied", "accès refusé au fichier"),
    ("unknown encoder", "encodeur MP3 absent de cette version de ffmpeg"),
)


def _readable_error(stderr: str) -> str:
    lowered = stderr.lower()
    for marker, message in _ERROR_HINTS:
        if marker in lowered:
            return message
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    return lines[-1] if lines else "échec de la conversion"


def convert_file(source: Path, target: Path) -> str | None:
    """Convertit n'importe quel fichier son ou vidéo en MP3.

    Renvoie ``None`` en cas de succès, sinon un message d'erreur lisible.
    Le fichier source n'est jamais modifié.
    """
    executable = ffmpeg_path()
    if executable is None:
        return "ffmpeg est introuvable"
    if not source.exists():
        return "fichier introuvable"

    target.parent.mkdir(parents=True, exist_ok=True)
    ok, message = _run_ffmpeg(_encode_command(executable, source, target))
    if not ok:
        target.unlink(missing_ok=True)
        return message
    if not target.exists() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        return "la conversion n'a produit aucun son"
    return None


def transcode(data: bytes) -> bytes | None:
    """Ré-encode un contenu audio au profil de la Merlin, en mémoire.

    Renvoie ``None`` si ffmpeg est absent ou si la conversion échoue ; le
    fichier d'origine n'est jamais modifié.
    """
    executable = ffmpeg_path()
    if executable is None or not data:
        return None

    with tempfile.TemporaryDirectory(prefix="merlinator-conv-") as folder:
        source = Path(folder) / "source"
        target = Path(folder) / "cible.mp3"
        source.write_bytes(data)
        ok, _ = _run_ffmpeg(_encode_command(executable, source, target))
        if not ok or not target.exists():
            return None
        return target.read_bytes()


# ---------------------------------------------------------------------------
# Dossier des fichiers convertis
# ---------------------------------------------------------------------------


def conversions_dir() -> Path:
    """Où déposer les MP3 produits à partir d'autres formats.

    Un emplacement stable propre à l'application : les sessions enregistrées
    continuent d'y retrouver leurs sons, et les dossiers de l'utilisateur ne
    se remplissent pas de fichiers intermédiaires.
    """
    from PySide6.QtCore import QStandardPaths

    base = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
    folder = Path(base or tempfile.gettempdir()) / "conversions"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def unique_target(folder: Path, stem: str) -> Path:
    """Nom libre dans ``folder``, pour ne jamais écraser une conversion."""
    candidate = folder / f"{stem}.mp3"
    counter = 2
    while candidate.exists():
        candidate = folder / f"{stem}-{counter}.mp3"
        counter += 1
    return candidate


# ---------------------------------------------------------------------------
# Analyse
# ---------------------------------------------------------------------------


def audio_deviations(info: mp3.Mp3Info) -> list[str]:
    """Écarts d'un MP3 par rapport au profil de référence."""
    problems = []
    if info.layer != 3 or info.version != 3:
        problems.append(f"{info.version_name} layer {info.layer} au lieu de MPEG-1 layer III")
    if info.channels != REFERENCE_CHANNELS:
        problems.append(f"{info.channel_name} au lieu de stéréo")
    if info.sample_rate != REFERENCE_SAMPLE_RATE:
        problems.append(f"{mp3.format_rate(info.sample_rate)} au lieu de 44,1 kHz")
    if info.variable:
        problems.append(f"débit variable (~{info.bitrate} kb/s) au lieu de 128 kb/s constant")
    elif info.bitrate != REFERENCE_BITRATE:
        problems.append(f"{info.bitrate} kb/s au lieu de 128 kb/s")
    return problems


def analyse(items: list[dict], repairs: names.Repairs | None = None) -> Report:
    """Passe en revue toutes les images et tous les sons de la playlist.

    ``repairs`` reprend ce que ``names.repair_all`` vient de corriger : cela
    figure au rapport, puisque l'export ne portera plus tout à fait ce que
    l'utilisateur a sous les yeux.
    """
    report = Report()
    seen: set[str] = set()
    can_convert_audio = audio_conversion_available()

    for title, before, after in repairs.renamed if repairs else ():
        report.name_fix += 1
        report.findings.append(
            Finding(
                title,
                before,
                "nom",
                DEVIATION,
                ", ".join(names.hazards(before)),
                True,
                remedy=f"renommé en « {after} »",
            )
        )

    for before, after in repairs.retitled if repairs else ():
        report.title_fix += 1
        report.findings.append(
            Finding(
                after,
                before,
                "titre",
                DEVIATION,
                "accents décomposés — la Merlin affiche un carré à la place",
                True,
                remedy="accents recomposés à l'export",
            )
        )

    for item in items:
        uuid = item.get("uuid", "")
        if not uuid or uuid in seen:
            continue
        seen.add(uuid)
        title = item.get("title") or "(sans titre)"

        _check_title(report, title, uuid)
        _check_name(report, title, uuid)
        if item.get("soundpath"):
            report.sounds += 1
            _check_sound(report, item, title, uuid, can_convert_audio)
        if item.get("imagepath"):
            report.images += 1
            _check_image(report, item, title, uuid)

    return report


def _check_title(report: Report, title: str, uuid: str) -> None:
    """Le titre s'affichera-t-il, ou l'enceinte dessinera-t-elle un carré ?"""
    if names.title_is_drawable(title):
        return
    report.title_fix += 1
    report.findings.append(
        Finding(
            title,
            title,
            "titre",
            DEVIATION,
            "accents décomposés — la Merlin affiche un carré à la place",
            True,
            remedy="accents recomposés à l'export",
        )
    )


def _check_name(report: Report, title: str, uuid: str) -> None:
    """Le nom de fichier survivra-t-il au passage sur la carte ?"""
    problems = names.hazards(uuid)
    if not problems:
        return
    report.name_fix += 1
    report.findings.append(
        Finding(
            title,
            uuid,
            "nom",
            DEVIATION,
            ", ".join(problems),
            True,
            remedy=f"renommé en « {names.for_card(uuid)} »",
        )
    )


def _check_sound(report: Report, item: dict, title: str, uuid: str, can_convert: bool) -> None:
    filename = f"{uuid}.mp3"
    probe = media.sound_probe(item)
    if probe is None:
        report.findings.append(
            Finding(title, filename, "son", MISSING, "fichier introuvable", False)
        )
        return

    head, size = probe
    _check_tag(report, head, title, filename, uuid)

    info = mp3.read_info(head, size)
    if info is None:
        report.findings.append(
            Finding(
                title,
                filename,
                "son",
                UNREADABLE,
                "ce n'est pas un MP3 exploitable"
                + ("" if can_convert else " — ffmpeg est requis pour le convertir"),
                can_convert,
            )
        )
        if can_convert:
            report.audio_fix.add(uuid)
        return

    problems = audio_deviations(info)
    if problems:
        report.findings.append(
            Finding(
                title,
                filename,
                "son",
                DEVIATION,
                ", ".join(problems)
                + ("" if can_convert else " — ffmpeg est requis pour le convertir"),
                can_convert,
            )
        )
        if can_convert:
            report.audio_fix.add(uuid)


def _check_tag(report: Report, head: bytes, title: str, filename: str, uuid: str) -> None:
    """Une étiquette ID3 démesurée fait redémarrer l'enceinte : voir ``MAX_TAG_BYTES``."""
    size = mp3.tag_size(head)
    if size <= MAX_TAG_BYTES:
        return
    report.tag_fix.add(uuid)
    report.findings.append(
        Finding(
            title,
            filename,
            "son",
            DEVIATION,
            f"étiquette ID3 de {size // 1024} ko — au-delà de "
            f"{MAX_TAG_BYTES // 1024} ko, l'enceinte redémarre",
            True,
            remedy="étiquette retirée à l'export",
        )
    )


def _check_image(report: Report, item: dict, title: str, uuid: str) -> None:
    filename = f"{uuid}.jpg"
    data = media.image_bytes(item)
    if data is None:
        report.findings.append(
            Finding(title, filename, "image", MISSING, "fichier introuvable", False)
        )
        return

    if media.cover_is_compliant(data):
        return

    description = media.describe_image(data)
    if description == "illisible":
        report.findings.append(
            Finding(title, filename, "image", UNREADABLE, "image illisible", False)
        )
        return

    problems = []
    if playlist_io.is_progressive_jpeg(data):
        problems.append("JPEG progressif")
    size = description.split(" · ")[0]
    if size != "128×128":
        problems.append(f"{size} au lieu de 128×128")
    if not problems:
        problems.append("format à réencoder en JPEG")

    report.findings.append(
        Finding(title, filename, "image", DEVIATION, ", ".join(problems), True)
    )
    report.image_fix.add(uuid)


def sound_filter(report: Report, reencode: bool = True):
    """Fabrique la fonction de conversion à passer aux fonctions d'export.

    ``reencode`` commande le seul traitement facultatif : repasser le son dans
    ffmpeg, qui le dégrade un peu et prend du temps. Retirer une étiquette ID3
    hors gabarit, en revanche, s'applique toujours — l'opération ne touche pas
    au son, et l'enceinte redémarrerait sans elle.
    """

    def convert(item: dict, data: bytes) -> bytes:
        uuid = item.get("uuid", "")
        if reencode and uuid in report.audio_fix:
            converted = transcode(data)
            if converted is not None:
                return converted  # ffmpeg a déjà écarté l'étiquette
        if uuid in report.tag_fix:
            return mp3.strip_tag(data)
        return data

    return convert


def describe_sound(item: dict) -> str:
    """Résumé affiché dans l'inspecteur pour un son."""
    if not model.is_sound(item.get("type", 0)):
        return ""
    probe = media.sound_probe(item)
    if probe is None:
        return "fichier introuvable"
    info = mp3.read_info(*probe)
    if info is None:
        return "format audio non reconnu"
    return f"{info.describe()} · {mp3.format_duration(info.duration)}"


def sound_deviations(item: dict) -> list[str]:
    """Tous les écarts d'un son : profil audio et étiquette ID3.

    L'inspecteur s'en sert pour dire, avant l'export, ce qui sera corrigé.
    """
    probe = media.sound_probe(item)
    if probe is None:
        return ["fichier introuvable"]

    head, size = probe
    problems = []
    tag = mp3.tag_size(head)
    if tag > MAX_TAG_BYTES:
        problems.append(
            f"étiquette ID3 de {tag // 1024} ko — au-delà de "
            f"{MAX_TAG_BYTES // 1024} ko, l'enceinte redémarre"
        )

    info = mp3.read_info(head, size)
    if info is None:
        return problems + ["ce n'est pas un MP3 exploitable"]
    return problems + audio_deviations(info)
