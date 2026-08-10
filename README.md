# Merlinator

Éditeur de playlist pour l'enceinte **Merlin** de La Chouette Radio (Bayard / Radio France).

*Playlist editor for the Merlin children loudspeaker from La Chouette Radio (Bayard / Radio France).*

Merlinator lit et réécrit le fichier `playlist.bin` de la carte micro-SD de l'enceinte :
organiser les menus et les sons, choisir les pochettes, gérer les favoris, puis
tout réexporter au format attendu par la Merlin.

---

## Installation

Merlinator nécessite **Python 3.10 ou plus récent**, disponible librement pour
Windows, macOS et Linux sur <https://python.org/downloads/>.

Une seule bibliothèque est à installer :

```bash
python -m pip install --upgrade PySide6
```

Qt fournit l'interface, le décodage des images et la lecture audio : ni Pillow,
ni pygame, ni mutagen ne sont nécessaires.

**Optionnel — [ffmpeg](https://ffmpeg.org/download.html).** S'il est présent
dans le `PATH`, Merlinator sait convertir en MP3 n'importe quel fichier son ou
vidéo que vous ajoutez, et ré-encoder à l'export les sons qui s'écartent du
format attendu. Sans lui, tout le reste fonctionne : seuls les MP3 peuvent être
ajoutés, et les écarts sont signalés au lieu d'être corrigés.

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
3. **Exporter** : `Exporter playlist.bin` (`Ctrl+E`) écrit le fichier de
   playlist et propose de copier à côté les images et les sons ; `Exporter une
   archive zip` (`Ctrl+Maj+E`) produit une archive contenant l'ensemble.
4. Replacer le tout à la racine de la carte micro-SD, remonter la carte dans
   l'enceinte, et c'est parti.

Une **session** (`Ctrl+S`) enregistre un travail en cours dans un fichier
`.json`, sans toucher à la carte. Les sessions produites par Merlinator 1.x
restent lisibles.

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

- Noms de fichiers : **64 octets** maximum en UTF-8 (un octet par caractère
  simple, deux par caractère accentué). Titres : **66 octets**.
- Images : JPEG **128×128**. Le sous-format « progressive JPEG » n'est pas lu
  par toutes les révisions de l'enceinte.
- Sons : MP3 **stéréo 128 kb/s**, 44,1 kHz d'après les fichiers d'origine.

Merlinator applique ces contraintes au lieu de les laisser à votre charge.

**À l'ajout.** Tout fichier qui n'est pas un MP3 — son ou vidéo — est converti
en MP3 128 kb/s stéréo 44,1 kHz avec ffmpeg, sans toucher à l'original ; le
fichier produit est déposé dans un dossier de travail propre à l'application,
que le menu d'aide permet d'ouvrir. Les titres sont bornés à 66 octets pendant
la frappe, avec le compteur sous le champ, et les noms de fichiers dépassant
64 octets sont raccourcis en évitant les doublons.

**À l'export.** Chaque image et chaque son est analysé, puis un bilan
récapitule ce qui s'écarte du profil de l'enceinte — format, dimensions, JPEG
progressif, débit, nombre de canaux, fréquence d'échantillonnage, fichier
introuvable — avant que quoi que ce soit ne soit écrit :

- Les **pochettes** sont systématiquement recadrées au carré, redimensionnées
  en 128×128 et réencodées en JPEG non progressif. Sans cela l'enceinte ne les
  afficherait pas.
- Les **sons** non conformes sont ré-encodés en MP3 128 kb/s stéréo 44,1 kHz si
  ffmpeg est disponible ; sinon ils sont signalés et laissés tels quels. Un
  fichier déjà conforme n'est jamais recompressé. Vous pouvez aussi refuser la
  conversion audio depuis le bilan.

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
```

`playlist_io.py` et `mp3.py` ne dépendent que de la bibliothèque standard : ils
sont utilisables seuls, sans Qt, pour lire ou écrire une playlist par script ou
inspecter un fichier audio.

Un mode de développement rend une playlist d'exemple dans une image, sans
interaction :

```bash
python src/merlinator.py --screenshot apercu.png --theme dark
```

## Licence

Publié sous licence MIT — voir le fichier `LICENSE`.
