"""Runs on a PC that makes videos. It asks the ERP for work, so the ERP never has to reach into this PC.

    python worker/worker.py --erp https://erp.example.edu --maker videogen

The key is read from ERP_WORKER_KEY, or from a file with --key-file. `python manage.py new_worker NAME` makes one.
"""

import argparse
import hashlib
import json
import os
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

import makers


class Refused(RuntimeError):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


class Erp:
    def __init__(self, address: str, key: str):
        parts = urlsplit(address)
        if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise SystemExit("Use an https:// address. Without it, others on the network could read the key.")
        self.address, self.key = address.rstrip("/"), key

    def post(self, path: str, data=None, lease: str = "", headers: dict | None = None, timeout: int = 60) -> dict:
        body = data if hasattr(data, "read") else json.dumps(data or {}).encode()
        request = urllib.request.Request(f"{self.address}/worker/{path}", body, method="POST")
        for name, value in ({"Authorization": f"Bearer {self.key}", "X-Lease": lease} | (headers or {})).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as problem:
            text = problem.read().decode("utf-8", "replace")
            try:
                message = json.loads(text)["error"]
            except (ValueError, KeyError, TypeError):
                message = text[:200]
            raise Refused(problem.code, message) from None

    def send(self, job: dict, number: int, file: Path) -> None:
        digest = hashlib.sha256()
        with file.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
        headers = {"X-Sha256": digest.hexdigest(), "X-Seconds": f"{makers.seconds_of(file):.3f}", "Content-Type": "video/mp4",
                   "Content-Length": str(file.stat().st_size)}  # fmt: skip
        with file.open("rb") as source:
            self.post(f"jobs/{job['job']}/parts/{number}", source, job["lease"], headers, timeout=1800)


def keep_lease(erp: Erp, job: dict, step: list[str], done: threading.Event, stop: threading.Event) -> None:
    while not done.wait(job["heartbeat_seconds"]):
        try:
            erp.post(f"jobs/{job['job']}/heartbeat", {"step": step[0]}, job["lease"])
        except Refused as problem:
            if problem.code == 409:
                stop.set()  # the job was given to someone else
                return
        except OSError:
            pass  # no network for a moment


def work(erp: Erp, job: dict, make) -> None:
    done, stop, step = threading.Event(), threading.Event(), ["Starting"]
    threading.Thread(target=keep_lease, args=(erp, job, step, done, stop), daemon=True).start()
    folder = Path(tempfile.mkdtemp(prefix="erp_video_"))

    def report(text: str) -> None:
        step[0] = text
        print(f"  {text}", flush=True)

    def tell(path: str, data: dict) -> None:
        for wait in (0, 5, 20, 60):
            time.sleep(wait)
            try:
                erp.post(f"jobs/{job['job']}/{path}", data, job["lease"])
                return
            except Refused:
                raise
            except OSError:
                continue
        raise OSError("The ERP can't be reached")

    try:
        made = make(job, folder, report, stop)
        report("Sending the video")
        for number, file in enumerate(made.files, 1):
            erp.send(job, number, file)
        tell(
            "result", {"parts": len(made.files), "stand_in": made.stand_in, "models": made.models, "notes": "\n".join(made.notes)}
        )
        print("  Finished", flush=True)
    except makers.Stopped:
        print("  This job belongs to someone else now", flush=True)
    except makers.Busy as problem:
        tell("fail", {"error": str(problem), "later": True})
    except makers.NotReady as problem:
        tell("fail", {"error": str(problem), "later": True})
        raise SystemExit(str(problem)) from None
    except Refused as problem:
        print(f"  The ERP refused this: {problem}", flush=True)
        if problem.code != 409:
            tell("fail", {"error": str(problem)})
    except Exception as problem:  # noqa: BLE001 - one bad lesson must not stop the worker
        print(f"  {problem}", flush=True)
        tell("fail", {"error": str(problem)})
    finally:
        done.set()
        shutil.rmtree(folder, ignore_errors=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Makes the videos that wait in the ERP")
    parser.add_argument("--erp", default="http://127.0.0.1:8100")
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--maker", choices=("stand-in", "videogen"), default="stand-in")
    parser.add_argument("--quality", default="full", help="for videogen: draft or full")
    parser.add_argument("--videogen-home", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--once", action="store_true", help="stop when nothing is waiting")
    options = parser.parse_args()
    key = options.key_file.read_text(encoding="utf-8").strip() if options.key_file else os.environ.get("ERP_WORKER_KEY", "")
    if not key:
        parser.error("There is no key. Set ERP_WORKER_KEY or use --key-file.")
    erp = Erp(options.erp, key)
    make = makers.stand_in
    if options.maker == "videogen":
        make = partial(makers.videogen, home=options.videogen_home, quality=options.quality)
    wait = 2
    while True:
        try:
            job = erp.post("lease")
            if job["job"]:
                print(f"{job['title']}", flush=True)
                work(erp, job, make)
                wait = 2
                continue
        except Refused as problem:
            if problem.code == 401:
                raise SystemExit("The ERP does not know this key.") from None
            print(f"The ERP refused this: {problem}", flush=True)
        except OSError as problem:
            print(f"The ERP can't be reached: {problem}", flush=True)
        if options.once:
            return
        time.sleep(wait)
        wait = min(wait * 2, 30)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
