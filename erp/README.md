# Campus: the ERP, first version

Someone enters courses, modules and topics. The video of each topic is made in the background, a teacher checks it, and students watch it, take quizzes and hand in work. Each class gives marks out of 100.

**Status:** first version, tried with made-up people only. Videos are stand-ins that show the lesson text, and the drafted questions only hide a word of the text. Both wait for the trained models. Don't put real students in it yet: see "Before real use".

## Try it

Double-click `try_erp.bat`. The first start takes a few minutes. Then choose who you want to be: the administrator, the teacher or a student. It needs `uv` and FFmpeg, which `setup.bat` of the video app installs.

On Linux or a Mac: `ERP_DEMO=1 uv run python manage.py serve --worker stand-in`

## What it does

| Who | What |
|---|---|
| Administrator | imports courses and people from Excel or CSV, starts classes, watches the video queue |
| Teacher | writes the lesson text, approves or sends back each video, checks drafted questions and writes others, makes quizzes and activities, gives and corrects marks, releases final marks |
| Student | watches, reads the lesson, takes quizzes, hands in files, sees where every mark comes from, asks for a second look |

A module has as many topics as the teacher wants.

## The 100 marks

| Part | Marks | From |
|---|---|---|
| Watching | 10 | 7 for how much was seen (each second counts once, 90% is all of it), 3 for finishing by the module's date |
| Teacher | 50 | quizzes, oral tests, games, class tests |
| Activities | 40 | marks for each line of the task; late work keeps the share the teacher chose |

- Every module that has something to count carries the same share of its part.
- During the course only what is over or marked counts, so the page says for example "47.1 of 60 so far".
- A teacher can change 10 / 50 / 40 for a class until the first mark is given.
- Marks are never changed or removed. A correction is a new entry with a reason, and the old one stays in the history.
- A teacher releases the final marks, and only when nothing is missing.

## Where the videos come from

The ERP never makes a video itself. A video PC, or later a graphics card in the cloud, runs `worker/worker.py`. It asks the ERP for a lesson text, makes the video and sends it back. If it stops for 5 minutes, the job goes back to the queue.

```
uv run python manage.py new_worker second-pc          # on the ERP: shows a key once
ERP_WORKER_KEY=... uv run python worker/worker.py --erp https://erp.example.edu --maker videogen
```

`--maker stand-in` is for trying things out. `--maker videogen` runs `videogen make` of this repository. It is tested with a stand-in program, not yet with the trained models.

Topics with the same title and text share one video. A changed text needs a new video and a new approval, and until then students keep the approved text and video.

## Folders

| Path | What is in it |
|---|---|
| `campus/models.py` | all tables |
| `campus/marks.py`, `watching.py` | the rules for marks and for seconds seen |
| `campus/videos.py` | queue, approval |
| `campus/questions.py` | drafted questions; a question model replaces `write_drafts` |
| `campus/access.py` | who may open what |
| `campus/views`, `templates`, `static` | the pages |
| `worker/` | the program for a video PC |
| `../data/erp`, `../data/erp_demo` | database, videos and handed-in files; never uploaded |

Settings come from environment variables, listed at the top of `config/settings.py`. SQLite is used until `ERP_DATABASE_URL` names a PostgreSQL database.

## For developers

```
uv run pytest
uvx ruff check . && uvx ruff format --check .
uv run python manage.py makemigrations
```

## Before real use

- PostgreSQL, HTTPS (`ERP_HTTPS=1` behind a web server) and daily backups of the database and files
- a virus check for handed-in files
- the university's rules for keeping student data, and who may see it
- a test with a real class next to the present way of giving marks

Not in this version: departments with their own heads, group projects, games on the site, a time limit in quizzes, answers saved while a quiz is open, e-mail, and lesson texts written from a textbook.
