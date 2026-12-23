# Video Generater

Makes narrated educational videos on a local PC, without AI API keys.

You give it a lesson plan. It speaks the narration in each language, draws and animates the pictures in time with the words, and joins everything into one video.

**Status:** in development. The first working version is being built and is not in this repository yet.

## What it focuses on

- **Clear visuals.** Blender draws realistic pictures, and Manim animates the diagrams and labels over them.
- **An expressive voice.** The narrator slows down to explain and stresses the important word, and the picture reacts at the same moment.
- **Several languages.** One lesson plan makes a video for each language. English and Kannada come first.
- **Subtitles you can switch on and off** in the video player. They are never burned into the picture.

## How it works

1. A lesson plan says what is spoken, which words are stressed and what is shown.
2. A local voice model speaks the narration and reports when each word is said.
3. Blender and Manim make the pictures to match that timing.
4. FFmpeg joins the video, sound and subtitles. Premiere Pro is an optional finishing step.

The first lesson is about the phases of the Moon.
