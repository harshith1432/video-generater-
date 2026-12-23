"""Command line: videogen check | build | app"""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from videogen.lesson import load_lesson
from videogen.visuals.render import SIZES


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="videogen", description="Make a narrated lesson video from a lesson plan.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check a lesson plan")
    check.add_argument("lesson", type=Path)
    build = commands.add_parser("build", help="make the videos of a lesson")
    build.add_argument("lesson", type=Path)
    build.add_argument("--language", action="append", help="make only this language (can be repeated)")
    build.add_argument("--quality", choices=list(SIZES), default="full")
    build.add_argument("--silent", action="store_true", help="no voice, with guessed timing, to look at the pictures")
    app = commands.add_parser("app", help="open the app in the browser")
    app.add_argument("--port", type=int, default=8090)
    app.add_argument("--no-browser", action="store_true")
    options = parser.parse_args()
    try:
        if options.command == "check":
            lesson = load_lesson(options.lesson)
            print(f"The lesson plan is fine: {len(lesson.steps)} steps, languages {', '.join(lesson.languages)}")
        elif options.command == "build":
            from videogen.build import build as make

            for result in make(options.lesson, options.language, options.quality, options.silent):
                print(result.video)
        else:
            from videogen.app import start

            start(options.port, not options.no_browser)
    except ValidationError as error:
        print("The lesson plan has problems:", file=sys.stderr)
        for problem in error.errors():
            print(f"- {'.'.join(map(str, problem['loc']))} {problem['msg']}", file=sys.stderr)
        sys.exit(1)
    except (RuntimeError, ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
