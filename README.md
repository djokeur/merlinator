# Merlinator

Éditeur de playlist pour l'enceinte **Merlin** de La Chouette Radio (Bayard / Radio France).

*Playlist editor for the Merlin children loudspeaker from La Chouette Radio (Bayard / Radio France).*

Merlinator lit et réécrit le fichier `playlist.bin` de la carte micro-SD de l'enceinte :
organiser les menus et les sons, choisir les pochettes, gérer les favoris, puis
tout réexporter au format attendu par la Merlin.

---

## Installation

### 1. Python 3.10 ou plus récent

Disponible librement pour Windows, macOS et Linux sur
<https://python.org/downloads/>. Pour vérifier ce dont vous disposez :

```bash
python3 --version
```

Sous Windows, la commande s'appelle `python` et non `python3` ; pensez à cocher
« Add Python to PATH » pendant l'installation.

### 2. PySide6 — la seule dépendance Python

```bash
python3 -m pip install -r requirements.txt
```

Qt fournit l'interface, le décodage et l'encodage des images (QImage) ainsi que
la lecture audio (Qt Multimedia) : ni Pillow, ni pygame, ni mutagen ne sont
nécessaires. L'analyse des MP3 et le format `playlist.bin` sont écrits en
Python pur.

Un environnement virtuel évite de mêler cette dépendance au reste du système :

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 3. ffmpeg — facultatif, mais recommandé

[ffmpeg](https://ffmpeg.org/download.html) doit être accessible depuis le
`PATH`. Merlinator s'en sert pour convertir en MP3 les sons et vidéos que vous
ajoutez, et pour ré-encoder à l'export ceux qui s'écartent du profil de
l'enceinte.

| Système | Commande |
|---|---|
| macOS | `brew install ffmpeg` |
| Debian / Ubuntu | `sudo apt install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Windows | `winget install Gyan.FFmpeg` |

Sans ffmpeg, tout le reste fonctionne : seuls les MP3 peuvent être ajoutés, et
les écarts de format sont signalés au lieu d'être corrigés. Les corrections qui
ne touchent pas au son — noms de fichiers, accents des titres, étiquettes ID3
trop lourdes, pochettes — s'appliquent de toute façon.

Pour vérifier qu'il est bien vu :

```bash
ffmpeg -version
```

### Sous Linux

La lecture audio de Qt Multimedia s'appuie sur GStreamer. Si l'aperçu sonore
reste muet, installez les greffons de décodage :

```bash
sudo apt install libgstreamer1.0-0 gstreamer1.0-plugins-good gstreamer1.0-plugins-bad
```

## Lancement

Double-cliquer sur `merlinator.py` dans le sous-dossier `src`, ou depuis une
invite de commande :

```bash
python src/merlinator.py
```

L'application peut démarrer directement en thème sombre :

```bash
python src/merlinator.py --theme dark
```

---

## Accéder à la carte micro-SD

Ouvrir la Merlin en dévissant les 4 vis dans le dos de l'enceinte. Sur le
circuit imprimé principal, un emplacement pour carte micro-SD est accessible.
Pour libérer la carte, pousser dessus comme pour l'enfoncer un peu plus dans le
lecteur ; vous pouvez maintenant la retirer. Elle est lisible sur n'importe quel
lecteur de micro-SD — un téléphone portable équipé d'un emplacement micro-SD
peut parfaitement jouer ce rôle.

> **Sauvegardez le contenu initial de la carte avant toute modification.**
> On ne sait jamais ce qui peut arriver, et Merlinator n'a pas de fonction
> « annuler ».

## Utilisation

1. **Importer** la playlist (`Ctrl+I`) : sélectionner `playlist.bin` à la racine
   de la carte micro-SD. Merlinator accepte aussi une archive `.zip` produite
   par un export précédent.
2. **Éditer** : ajouter des menus et des sons, les faire glisser pour les
   réorganiser ou les ranger dans un menu, renommer, choisir une pochette,
   marquer des favoris. Le panneau de droite montre tout ce qui concerne
   l'élément sélectionné, et permet de l'écouter.
   Le bouton **Sons** accepte aussi bien un MP3 qu'un WAV, un FLAC, un M4A —
   ou carrément une vidéo (MP4, MKV, MOV, AVI…), dont seule la bande son est
   extraite. Tout ce qui n'est pas déjà un MP3 est converti à la volée.
   Si une image porte le même nom que le son, dans le même dossier
   (`Zigalou.mp3` et `Zigalou.jpg`), elle devient sa pochette sans rien avoir à
   demander — y compris quand vous ajoutez toute une fournée d'un coup.
3. **Exporter** : `Exporter playlist.bin` (`Ctrl+E`) écrit le fichier de
   playlist et propose de copier à côté les images et les sons ; `Exporter une
   archive zip` (`Ctrl+Maj+E`) produit une archive contenant l'ensemble.
4. Replacer le tout à la racine de la carte micro-SD, remonter la carte dans
   l'enceinte, et c'est parti.

Une **session** (`Ctrl+S`) enregistre un travail en cours dans un fichier
`.json`, sans toucher à la carte. Les sessions produites par Merlinator 1.x
restent lisibles.

### Nettoyer la carte

Renommer un son laisse son ancien fichier sur la carte : au fil des exports,
elle se remplit de doublons que l'enceinte ignore mais qui occupent la place.
**Nettoyer la carte micro-SD…**, dans le menu d'aide, liste les sons et images
que le `playlist.bin` de la carte ne désigne plus, et propose de les mettre de
côté dans un dossier de votre choix.

Ils sont *déplacés*, jamais effacés : la carte est libérée et rien n'est perdu
tant que ce dossier existe. Seuls les `.mp3` et les `.jpg` sont concernés —
`playlist.bin`, `sleep.cfg`, `wifi.cfg` et le dossier `default` ne sont jamais
touchés, l'enceinte en a besoin. Un fichier dont les accents ne sont pas écrits
dans la même forme que dans la playlist est reconnu comme le bon fichier, et
gardé.

### Raccourcis clavier

| Raccourci | Action | | Raccourci | Action |
|---|---|---|---|---|
| `Ctrl+N` | Nouvelle playlist | | `Ctrl+M` | Nouveau menu |
| `Ctrl+O` | Ouvrir une session | | `Ctrl+L` | Ajouter sons/vidéos |
| `Ctrl+S` | Enregistrer la session | | `F2` | Renommer |
| `Ctrl+I` | Importer une playlist | | `F` | Favori |
| `Ctrl+E` | Exporter `playlist.bin` | | `Suppr` | Supprimer |
| `Ctrl+Maj+E` | Exporter une archive | | `Ctrl+↑` `Ctrl+↓` | Monter / descendre |
| `Ctrl+F` | Rechercher | | `Ctrl+←` | Sortir du menu |

---

## Format des fichiers

La playlist est le fichier `playlist.bin`, à la racine de la carte micro-SD.
Les sons et les images doivent se trouver dans ce même dossier, nommés d'après
l'identifiant de l'élément : `<uuid>.mp3` et `<uuid>.jpg`. Pour qu'une image
s'affiche sur l'enceinte, elle doit donc porter le même nom que le son
correspondant, à l'extension près.

- Noms de fichiers : le champ de `playlist.bin` accepte **64 octets**, mais
  l'enceinte cale bien avant — un nom de 67 caractères la fait *redémarrer*.
  Merlinator nomme donc chaque son par un identifiant tiré au sort de 36
  caractères, exactement comme les fichiers d'origine. Titres : **66 octets**.
- Images : JPEG **128×128**. Le sous-format « progressive JPEG » n'est pas lu
  par toutes les révisions de l'enceinte.
- Sons : MP3 **stéréo 128 kb/s**, 44,1 kHz d'après les fichiers d'origine, avec
  une **étiquette ID3 légère**. Une pochette embarquée en pleine résolution
  suffit à faire redémarrer l'enceinte ; les fichiers d'usine plafonnent à
  33 ko d'étiquette.
- Accents : les **titres** doivent porter leurs accents sous forme composée
  (NFC), faute de quoi l'enceinte dessine un carré à la place. Les **noms de
  fichiers**, à l'inverse, doivent les porter sous forme décomposée (NFD) —
  c'est la seule que macOS conserve sur une partition FAT32, et la Merlin
  compare les octets.

Merlinator applique ces contraintes au lieu de les laisser à votre charge.

**À l'ajout.** Tout fichier qui n'est pas un MP3 — son ou vidéo — est converti
en MP3 128 kb/s stéréo 44,1 kHz avec ffmpeg, sans toucher à l'original ; le
fichier produit est déposé dans un dossier de travail propre à l'application,
que le menu d'aide permet d'ouvrir. Le son reçoit un identifiant tiré au sort,
et son titre reprend le nom du fichier d'origine, borné à 66 octets pendant la
frappe avec le compteur sous le champ.

Une image du même nom posée dans le même dossier — `.jpg`, `.jpeg`, `.png`,
`.bmp` ou `.webp` — devient automatiquement la pochette du son. Elle est
cherchée auprès du fichier d'origine, et non du MP3 issu d'une conversion, et
n'est retenue que si elle se décode réellement : une pochette illisible ne vaut
pas mieux que pas de pochette, et ne se signalerait qu'à l'export.

**À l'import.** Une carte gravée par une version antérieure porte des fichiers
nommés d'après leur titre. Merlinator leur attribue un identifiant une bonne
fois, tout en retenant l'ancien nom pour continuer de lire le fichier là où il
se trouve. Il sait aussi retrouver un fichier dont les accents ne sont pas
écrits dans la même forme que dans la playlist — le défaut le plus courant de
ces cartes-là, et celui qui rend un morceau muet sans rien dire.

**À l'export.** Chaque image et chaque son est analysé, puis un bilan
récapitule ce qui s'écarte du profil de l'enceinte — format, dimensions, JPEG
progressif, débit, nombre de canaux, fréquence d'échantillonnage, étiquette
trop lourde, nom de fichier hasardeux, titre mal accentué, fichier introuvable
— avant que quoi que ce soit ne soit écrit :

- Les **pochettes** sont systématiquement recadrées au carré, redimensionnées
  en 128×128 et réencodées en JPEG non progressif. Sans cela l'enceinte ne les
  afficherait pas.
- Les **noms de fichiers** et les **accents des titres** sont remis dans la
  forme attendue, chacun dans la sienne.
- Les **étiquettes ID3** hors gabarit sont retirées. L'opération ne touche pas
  au son et ne perd rien : l'enceinte affiche le `.jpg` posé à côté, jamais la
  pochette embarquée.
- Les **sons** non conformes sont ré-encodés en MP3 128 kb/s stéréo 44,1 kHz si
  ffmpeg est disponible ; sinon ils sont signalés et laissés tels quels. Un
  fichier déjà conforme n'est jamais recompressé. Vous pouvez aussi refuser la
  conversion audio depuis le bilan.

Seul le ré-encodage audio est facultatif, parce qu'il dégrade un peu le son.
Les autres corrections s'appliquent toujours : elles ne perdent rien, et
l'enceinte ne saurait s'en passer.

**Un fichier déjà en place et identique n'est pas réécrit.** Réexporter après
avoir changé trois titres ne recopie plus toute la carte : Merlinator compare
la taille, puis le contenu, et ne pose que ce qui diffère. Lire une carte
micro-SD est bien plus rapide que d'y écrire, et l'use bien moins. La barre
d'état indique combien de fichiers ont été écrits et combien étaient déjà à
jour.

Les fichiers d'origine ne sont jamais modifiés : seule la copie écrite sur la
carte micro-SD (ou dans l'archive) est mise au format. L'analyse audio est
faite en Python pur, elle fonctionne donc même sans ffmpeg ; le panneau de
droite affiche en permanence les caractéristiques du son sélectionné.

---

## Organisation du code

```
src/
  merlinator.py        point d'entrée
  merlin/
    playlist_io.py     format binaire playlist.bin (bibliothèque standard seule)
    mp3.py             caractéristiques d'un MP3 (bibliothèque standard seule)
    names.py           noms de fichiers et accents (bibliothèque standard seule)
    model.py           types d'entrées, valeurs par défaut, normalisation
    media.py           images, vignettes, export d'archive
    conformity.py      contrôle du format des fichiers et ré-encodage audio
    theme.py           palettes claire et sombre, feuille de style
    icons.py           icônes vectorielles dessinées à la volée
    tree.py            arbre de la playlist et liste des favoris
    inspector.py       panneau de l'élément sélectionné
    player.py          lecteur audio
    widgets.py         composants réutilisables
    dialogs.py         boîtes de dialogue
    window.py          fenêtre principale
tests/
  test_names.py        noms de fichiers, accents et étiquettes ID3
  test_media.py        pochette trouvée à côté du son (demande Qt)
```

`playlist_io.py`, `mp3.py` et `names.py` ne dépendent que de la bibliothèque
standard : ils sont utilisables seuls, sans Qt, pour lire ou écrire une
playlist par script, inspecter un fichier audio ou vérifier un nom de fichier.

Les tests ne demandent rien de plus que Python :

```bash
python3 -m unittest discover tests
```

Un mode de développement rend une playlist d'exemple dans une image, sans
interaction :

```bash
python src/merlinator.py --screenshot apercu.png --theme dark
```

## Crédits

- **Cyril Joder** ([djokeur](https://github.com/djokeur)) — version d'origine,
  2022 : rétro-ingénierie du format `playlist.bin` et première interface.
- **Semtex** — refonte 2.0 : interface PySide6, contrôle du format des fichiers
  et corrections de conformité pour la carte micro-SD.

*Refonte 2.0 menée avec l'assistance de Claude (Anthropic).*

## Licence

Publié sous licence MIT — voir le fichier `LICENSE`.
