from getpass import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from campus.models import User


class Command(BaseCommand):
    help = "Makes the first administrator. That person adds everyone else on the site."

    def add_arguments(self, parser):
        parser.add_argument("--if-missing", action="store_true", help="do nothing when there is one already")

    def handle(self, *args, if_missing, **options):
        call_command("migrate", verbosity=0)
        if User.objects.filter(role="admin").exists():
            if if_missing:
                return
            raise CommandError("There is an administrator already. They can add more people on the site.")
        name, username = input("Your name: ").strip(), input("Username: ").strip()
        password = getpass("Password (at least 10 characters): ")
        if password != getpass("The same password again: "):
            raise CommandError("The two passwords are different.")
        person = User(username=username, name=name, role="admin")
        try:
            validate_password(password, person)
            person.set_password(password)
            person.full_clean()
        except ValidationError as problem:
            raise CommandError(" ".join(problem.messages)) from None
        person.save()
        self.stdout.write("Done. Start the ERP and sign in.")
