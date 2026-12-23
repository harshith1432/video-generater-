# Video Generater architecture plan

23 December 2026

The system turns a topic into a narrated lesson video on one Windows PC, with no AI API keys. Our own fine-tuned model writes the lesson plan and the animation code. Manim, Blender and FFmpeg draw and assemble the video, and Premiere Pro is the optional finishing step. The first version should make one good 3-minute lesson in English and one Indian language before any model training starts.

## Main decisions

| Decision | Choice | Reason |
|---|---|---|
| How visuals are made | Code that drives real software, not AI-generated pixels | On one teaching test, code videos scored 86.0 on the quiz; pixel models scored 0 to 2.5 ([Code2Video](https://arxiv.org/abs/2510.01174)) |
| What “our own model” means | Fine-tune an open model on our own checked data | Training a 3B model from scratch took 384 H100 GPUs for 24 days ([SmolLM3](https://raw.githubusercontent.com/huggingface/blog/main/smollm3.md)) |
| Starting model | Qwen3.5-4B, Apache-2.0, reads text and images | The strongest small-model Manim result we found uses it ([ManimCode](https://arxiv.org/abs/2611.08294)) |
| Main drawing engine | Manim for diagrams, maths and text | Small local models already reach about 97% render success with it |
| Blender | Selected 3D shots, through templates we test | Free-form Blender code from open models ran only 52 to 58% of the time at first try ([3DCodeBench](https://arxiv.org/abs/2606.01057)) |
| Premiere Pro | Optional polish of a finished draft | It must be open on screen, and AI editing agents solved at most 26.8% of realistic edits ([Timeline-Bench](https://arxiv.org/abs/2609.35143)) |
| Timing | Narration is recorded first and sets the clock | Showing a visual as it is spoken has the largest effect in Mayer’s review (d = 1.31) |

## Architecture

![System pipeline and training loop](architecture.png)

Every approved lesson also becomes training data, so the model improves with use.

| Part | Job | Built with |
|---|---|---|
| 1. Lesson planner | Turns topic, class level and language into goals, steps, script and quiz | Our model, plus search over Wikipedia text |
| 2. Plan checker | Rejects missing fields, unknown templates, over-long scenes | JSON schema and ordinary Python |
| 3. Language and voice | Translates each step, speaks it, measures its length | IndicTrans2, Maya2-Native or Piper |
| 4. Scene builder | Turns each step into Manim or Blender work at the measured length | Our model, templates, API reference search |
| 5. Render workers | Run each job in its own process, with time and memory limits | Manim, Blender in background mode |
| 6. Checker and repair | Finds errors, overlaps and off-screen text; sends them back, up to 3 tries | Geometry checks, then our model looking at frames |
| 7. Assembler | Joins clips, voice, captions and sound | FFmpeg |
| 8. Editor hand-off | Opens the draft as an editable timeline | OTIO or XML file, Premiere bridge |
| 9. Lesson store | Saves every plan, code file, error and fix as training data | SQLite and files on D |

## The lesson plan file

The model writes this file, and trusted code does the rest. This is the most important design choice: a structured plan ran correctly on 110 of 120 scenes, against 62 of 120 for direct Blender code ([SceneFabric](https://arxiv.org/abs/2612.11115), using a paid model). One plan also serves every language.

```json
{
  "topic": "Why does the Moon have phases?",
  "level": "class 8",
  "languages": [
    "en",
    "hi",
    "kn"
  ],
  "goal": "Student can explain phases by the Sun-Moon-Earth angle",
  "steps": [
    {
      "id": "s03",
      "idea": "Half of the Moon is always lit",
      "say": "The Sun always lights one half of the Moon.",
      "engine": "blender",
      "template": "sun_moon_earth",
      "params": {
        "moon_angle_deg": 90,
        "camera": "top_down"
      },
      "cues": [
        {
          "on_word": "half",
          "action": "highlight",
          "target": "lit_side"
        }
      ],
      "min_seconds": 4
    }
  ],
  "quiz": [
    {
      "q": "How much of the Moon does the Sun light?",
      "a": "Half"
    }
  ]
}
```

## How one video is made

1.  The person enters a topic, class level, length and languages.

2.  The planner drafts the goals, steps, script and quiz. A person can edit them before rendering.

3.  Each step is translated and spoken as its own audio file, and the length is measured.

4.  Each scene is built to last as long as its audio. Indian-language lecture audio often runs 1.2 to 1.5 times longer, so the picture stretches and the speech is not squeezed ([IIT Madras](https://arxiv.org/abs/2211.01338)).

5.  Scenes render at low quality first. Failed scenes go back with the error text and the matching API help.

6.  The checker looks for overlaps, off-screen text, black frames and late cues.

7.  Passed scenes render at full quality. FFmpeg joins them with captions.

8.  The system saves an MP4 and caption files for each language, and an editable timeline for Premiere.

## Our own model

Build the render-and-repair loop first. In ManimCode’s test the untrained 4B model rose from 31% to 82% render success on ManimBench with the loop, and to 97% after training.

| Stage | What we do | Move on when |
|---|---|---|
| A. No training | Qwen3.5-4B with the loop, templates and API search | 80% of test scenes render |
| B. Collect | Save 1,000 to 3,000 scenes that render and pass the checks | Every record has a source and licence |
| C. First fine-tune | LoRA on planning, writing, repairing and reviewing | It beats stage A on lessons it has never seen |
| D. Preferences | About 1,500 pairs of better and worse renders | Reviewers prefer the new output |
| E. Reinforcement | Short run rewarded by successful, clean renders | Gain is worth the GPU time |

The data amounts are our estimate from published work: 317 examples gave a small gain, and 24,034 gave a large one. ManimCode’s main training took about 32 hours on four L40S GPUs.

| Graphics memory | Can run | Can train |
|---|---|---|
| None | 4B compressed, slowly | Use Kaggle’s free GPUs |
| 8 GB | 4B compressed | 2B |
| 12 to 16 GB | 9B compressed | 4B |
| 24 GB | 9B at higher quality | 9B, tight |

Blender and Premiere control stay as tested code. We found no published model trained to run Premiere.

## Voice and languages

| Need | First choice | Licence | Note |
|---|---|---|---|
| Translate to Indian languages | IndicTrans2 | MIT | All 22 scheduled languages |
| Translate to other languages | MADLAD-400 3B | Apache-2.0 | Needs human review |
| Speak 11 Indian languages and English | Maya2-Native | Apache-2.0 | 12 GB graphics memory advised; needs Linux, so WSL2 on this PC |
| Speak without a graphics card | Piper | Varies by voice | Kannada, Tamil, Telugu, Malayalam, Marathi and Bengali voices allow commercial use; no Hindi voice does |
| Speak other world languages | VoxCPM2 | Apache-2.0 | 30 languages; weak in Hindi |

- Start with English, Hindi and Kannada, then add languages one at a time after a native speaker approves a test lesson.

- Keep two texts per step: what is shown (x²) and what is spoken (“x squared”). We found no open maths-to-speech tool for Kannada, Tamil, Telugu, Malayalam, Marathi or Bengali, so we write those rules.

- XTTS-v2, F5-TTS, MMS-TTS and NLLB-200 are non-commercial, so they stay out of the product.

- Use only built-in voices or a teacher who has given written consent.

## Rules that make lessons easy to understand

The planner and checker enforce these. Effect sizes are medians from [Mayer’s review](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf); independent studies often report smaller ones.

| Rule | Effect (d) | How the system applies it |
|---|---|---|
| Show each thing as it is spoken | 1.31 | Cues are tied to words in the narration |
| Explain pictures by voice, not paragraphs | 1.00 | Few words on screen; captions can be turned off |
| Speak as “you” and “we” | 1.00 | Script style check |
| Remove decoration that does not teach | 0.86 | Every object must belong to a step |
| Put labels beside the part | 0.82 | Label templates |
| Introduce key words first | 0.78 | A short “words you need” step |
| Ask the student to think | 0.71 | A pause and a question |
| Highlight the current item | 0.70 | Highlight, arrow or zoom |
| Split into short steps | 0.67 | One idea per step |

Generated Manim lessons have helped real students: 100 undergraduates scored 83% after them and 78% after slides ([LLM2Manim](https://arxiv.org/abs/2604.05266)). People stayed involved in making those lessons.

## Quality checks

- **Runs:** the scene renders without errors.

- **Looks right:** no overlap, nothing off screen, text readable. In one benchmark, the pass rate fell by about 41% on average from “runs” to “layout is correct” ([PRISM](https://arxiv.org/abs/2605.19382)).

- **In time:** each cue lands within 0.3 seconds of its word. This limit is our starting value.

- **Correct:** a person approves the facts. AI judges matched human ratings of accuracy poorly, with a correlation of 0.14 ([TheoremExplainAgent](https://arxiv.org/abs/2502.19400)).

- **Teaches:** a small group of students takes a quiz before and after.

## Data

| Data | Use | Licence | Where |
|---|---|---|---|
| 85 research papers and an index | Design reference | Personal reading copies | In the D folder |
| 450 Manim examples | Seed examples | MIT | In the D folder |
| Manim and Blender 5.2 API cards (5,326) | Search during coding and repair | MIT sources | In the D folder |
| TheoremExplainBench, 240 topics | Testing only | MIT | In the D folder |
| ManimBench test set, 100 scenes | Testing only | Non-commercial | In the D folder |
| Noto fonts for 11 scripts | On-screen text | Open Font License | In the D folder |
| JanusCode Manim set, 8,316 scenes | First fine-tune | Apache-2.0 | Starter download |
| Wikipedia, Simple English and Hindi | Facts and topics | CC BY-SA | Starter download |
| TQA, AI2D, LJSpeech | Quizzes, diagrams, voice test | Check AI2D before use | Optional download, about 5.4 GB |
| Our own approved lessons | Main training data | Ours | Made by the system |

The big Indian speech sets (IndicVoices, Rasa and others) total over 2 TB and are not needed until we train a voice. Keep these out of training for a commercial product: 3Blue1Brown code, OpenStax and NCERT books, and data written by closed AI models.

## Software on the PC

- **Blender 5.2 LTS**, run in the background, one fixed version. Changes between versions were the main cause of failed code in 3DCodeBench.

- **Manim Community**, which can now draw maths without installing LaTeX.

- **Premiere Pro 2025**, already installed with a control bridge. We allow only a short list of safe commands on a copy of the project.

- **DaVinci Resolve**, optional. From version 21.1, Python control needs the paid Studio edition.

- Model-written code runs in a limited Windows account with no internet access and write access to one job folder.

## Build order

| Phase | We build | Finished when |
|---|---|---|
| 1. Hand-made lesson | Plan format, 8 Manim and 3 Blender templates, voice, assembly | One 3-minute lesson plays in English and Hindi or Kannada, from a plan typed by hand |
| 2. Local model | Planner, scene builder, repair loop, checker | 20 topics run end to end; 16 finish without a person fixing code |
| 3. Data and first fine-tune | Lesson store, review screen, training script | Our model beats the starting model on 50 unseen topics |
| 4. Editors and languages | Premiere hand-off, more languages, more templates | A timeline opens in Premiere with every clip in place |
| 5. Student trial | Quiz before and after, teacher review | Results show which topics and rules need work |

## Risks

- **Graphics card unknown.** It decides the model size and voice system. The system check script records it.

- **Blender licence.** Published scripts that use Blender’s Python API must be GPL. Keep the Blender worker as a separate GPL part of the repository.

- **Premiere can stall** on a sign-in or pop-up. A video must always finish without it.

- **Wrong facts look convincing in a video.** Human approval stays on until student trials show it can be relaxed.

## Open decisions

- Is the product commercial, or for study and research only? This plan assumes commercial, which is the stricter choice.

- Which subject and class level come first? This plan assumes school science and maths.

- Which languages come first? This plan assumes English, Hindi and Kannada.
