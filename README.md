# Video Generater

[![CI](https://github.com/harshith1432/video-generater-/actions/workflows/ci.yml/badge.svg)](https://github.com/harshith1432/video-generater-/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) ![Python](https://img.shields.io/badge/python-3.12-blue.svg)

Makes narrated educational videos on a local PC, without AI API keys.

You give it a lesson plan. It speaks the narration in each language, draws and animates the pictures in time with the words, and joins everything into one video.

**Status:** first working version. It makes the lesson “Why does the Moon have phases?” in English and Kannada.

## What it focuses on

- **Clear visuals.** Blender draws realistic pictures, and Manim animates the diagrams and labels over them.
- **An expressive voice.** The narrator slows down to explain and stresses the important word, and the picture reacts at the same moment.
- **Several languages.** One lesson plan makes a video for each language. English and Kannada come first.
- **Subtitles you can switch on and off** in the video player. They are never burned into the picture.

## Three models, one video

| Step | Model | Folder on the PC |
|---|---|---|
| 1. Read a lesson, write a story-like script | our script model | `data/script_model` |
| 2. Draw a scene for every part | our video model | `data/model` |
| 3. Speak it, with a built-in or cloned voice | our voice model, `tools/voice_teacher` | `data/voices/teacher` |

`videogen make lesson.txt`, or **New lesson from a text** in the app, runs them one after another. Before the drawing, the large teacher model reads the script a second time and corrects false sentences, if it is on the PC (`data/script_model/gguf`). The voice comes before the final drawing: the real time of every word is measured, and each picture change, zoom and sound effect is placed on its word. A scene with a drawing fault is replaced by cards with its main points.

**Status:** the linking is tested with stand-ins for the models. The script model and the voice model are not trained yet.

**Themes:** every scene gets a look (`videogen/visuals/themes.json`) from its job and what it is about, for example `alarm` for a mistake, and two scenes in a row never look the same (`for_scenes` in `videogen/theme.py`). A script or a lesson plan can also name the look of a scene. **Sound effects** are made by `videogen/sounds.py`.

## How it works

1. A lesson plan says what is spoken, which words are stressed and what is shown.
2. A local voice model speaks the narration and reports when each word is said.
3. Blender and Manim make the pictures to match that timing.
4. FFmpeg joins the video, sound and subtitles. Premiere Pro is an optional finishing step.

## Use it on Windows

1. Double-click `setup.bat`. It installs uv, FFmpeg, Blender, the Python packages and the voices (about 1.5 GB in all).
2. Double-click `start.bat`. Choose the lesson, the voice and the quality, then press **Make video**.

Tested on Windows 11 with Blender 5.3.1 and an NVIDIA graphics card. A draft of the Moon lesson in English and Kannada took 5.5 minutes for both.

## Keep two PCs the same

GitHub holds the shared copy. Windows checks it every 10 minutes and updates the folder, also when the app is closed, so all PCs get a change at about the same time. `start.bat` checks too, before the app opens. An update waits while a video is being made. The app shows its version at the top, so you can compare two PCs, and tells you when a newer one has arrived.

To add another PC, install [Git](https://git-scm.com/download/win) and run this in PowerShell, then double-click `setup.bat` in the new folder:

```
git clone https://github.com/harshith1432/video-generater-.git "$HOME\Video Generater"
```

To stop the 10-minute updates, run `powershell -ExecutionPolicy Bypass -File update.ps1 -TurnOff`.

The `data` folder (videos, voices, trained models, training data) stays on each PC and is never uploaded. A lesson you change on one PC reaches the other only after it is put on GitHub.

## What you get

Finished videos are in `data/videos`. Each video comes with:

- an `.mp4` that has English and Kannada subtitles as separate tracks (in VLC: Subtitle menu, or press V)
- an `.html` player with subtitle buttons; keep it in the same folder as the video
- `.srt` files for YouTube
- an `.otio` timeline for Premiere Pro and other editors

## Commands

```
uv run videogen check lessons/moon_phases/lesson.json
uv run videogen build lessons/moon_phases/lesson.json --language en --quality draft
uv run videogen make my_lesson.txt --language en --speaker by-lesson   # all three models; each lesson gets its own voice
uv run videogen build lessons/moon_phases/lesson.json --silent    # pictures only, no voice needed
uv run pytest
```

## Write a lesson

A lesson is one `lesson.json` file; copy `lessons/moon_phases`. Marks in a spoken line control the voice and the picture:

| Mark | Meaning |
|---|---|
| `*word*` | stress this word: higher, longer and a little louder |
| `\|` and `\|\|` | short pause (0.25 s) and long pause (0.5 s) |
| `{cue}` | change the picture when the next word starts |

`delivery` sets the way a line is spoken: `story`, `explain`, `stress`, `question`, `wonder`, `excited`, `thinking`, `serious`, `calm` or `recap`. A step can have `beats`: a zoom or a sound effect at a cue. The pictures and their cues are listed in `videogen/catalog.py`.

## Clone a voice

Clone only your own voice, or one whose owner agreed. Recordings and cloned voices stay in `data`, which is never uploaded. Say in a published video that the voice is made by AI.

Record the lines in `tools/voice_teacher/lines`, one file for each section, named like `en_story.ogg`. Then run the steps of `tools/voice_teacher/run.ps1`.

Your own videos also work: put them, or the zip files of Google Takeout, in a folder in `data` and run the step `videos`. It keeps only the speech that matches your voice sample and has no music behind it, and reports the clean minutes in each language.

## Folders

| Folder | What is in it |
|---|---|
| `videogen/` | the app, timing, pictures, subtitles and joining |
| `tools/voice_kokoro`, `tools/voice_piper` | the English and Kannada voices, each a separate program |
| `tools/voice_teacher` | our own voice model: cloning, training and listening tests; the steps are at the top of `run.ps1` |
| `tools/blender` | the script that draws 3D pictures in Blender |
| `lessons/` | lesson plans |

## Licences of parts made by others

| Part | Licence or source |
|---|---|
| Kokoro voice model | Apache 2.0 |
| Piper voice `kn_IN-google-medium` | trained on OpenSLR 79, Google Kannada speech, CC BY-SA 4.0: name the source when you publish a video |
| Indic-Mio voice model | Apache 2.0, but part of its training data (Expresso) is non-commercial: use it for private tests until this is cleared |
| MioCodec, omniASR aligner | MIT, Apache 2.0 |
| `microsoft/wavlm-base-plus-sv`, which recognises the speaker | CC BY-SA 3.0; used only to sort recordings |
| `bodhan-ai/indic-transcribe-core`, which writes down recordings | Indic Open Model License 1.0, built on `nvidia/canary-1b-v2`: accept its terms before the download |
| Piper, Praat (parselmouth), eSpeak NG, Blender and the scripts that use them | GPL, kept as separate programs |
| Baloo 2, Baloo Tamma 2 and Noto Sans fonts | SIL Open Font Licence, texts in `videogen/visuals/fonts` |
| 430 drawings in `videogen/visuals/icons/svg` | Microsoft Fluent Emoji, MIT, text in `videogen/visuals/icons/LICENSE-FluentEmoji.txt`. The other drawings there are our own |
| Large flat shapes in `videogen/visuals/icons/kit.py` | Our own. The video model draws with them from version 3 on |
| Moon and Earth pictures | NASA (LRO and Blue Marble), copied from public examples; confirm the source files before selling videos |
