import os
import subprocess
import sys
import threading
import webbrowser

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from waitress import serve

from campus.models import User, Worker


class Command(BaseCommand):
    help = "Starts the ERP on this PC"

    def add_arguments(self, parser):
        parser.add_argument("--port", type=int, default=8100)
        parser.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other PCs reach it; put HTTPS in front of it first")
        parser.add_argument(
            "--worker", choices=("none", "stand-in", "videogen"), default="none", help="also make videos on this PC"
        )
        parser.add_argument("--no-browser", action="store_true")

    def handle(self, *args, port, host, worker, no_browser, **options):
        if settings.DEMO:
            host = "127.0.0.1"  # anyone can enter the demo as any person, so it stays on this PC
        call_command("migrate", verbosity=0)
        if settings.DEMO and not User.objects.exists():
            call_command("demo")
        elif not User.objects.filter(role="admin").exists():
            self.stdout.write("There is no administrator yet. Run: python manage.py first_admin")
            return
        address = f"http://127.0.0.1:{port}"
        helper = None
        if worker != "none":
            _, key = Worker.new("This PC")
            program = [sys.executable, str(settings.BASE_DIR / "worker" / "worker.py"), "--erp", address, "--maker", worker]
            helper = subprocess.Popen(program, env=os.environ | {"ERP_WORKER_KEY": key})
        if not no_browser:
            threading.Timer(1.5, webbrowser.open, [address]).start()
        self.stdout.write(f"The ERP is open at {address}. Close this window to stop it.")
        from config.wsgi import application

        try:
            serve(application, host=host, port=port, threads=16, max_request_body_size=settings.LARGEST_VIDEO, ident=None)
        finally:
            if helper:
                helper.terminate()
