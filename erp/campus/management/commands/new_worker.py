from django.core.management.base import BaseCommand

from campus.models import Worker


class Command(BaseCommand):
    help = "Makes the key for a PC that makes videos. Running it again for the same name replaces the key."

    def add_arguments(self, parser):
        parser.add_argument("name")

    def handle(self, *args, name, **options):
        _, key = Worker.new(name)
        self.stderr.write("Keep this key secret. It is shown only once.")
        self.stdout.write(key)
