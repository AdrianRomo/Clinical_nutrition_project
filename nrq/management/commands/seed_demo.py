"""Seed fake demo data. NO real patient data — all invented for demos/tests."""

from django.core.management.base import BaseCommand

from nrq.demo import seed_demo_data


class Command(BaseCommand):
    help = "Seed fake demo users, patients, screenings, referrals, and tasks."

    def handle(self, *args, **options):
        summary = seed_demo_data(reset=True)
        self.stdout.write(self.style.SUCCESS(summary))
        self.stdout.write(
            "Demo logins (password 'demo12345'): nurse_demo / dietitian_demo / admin_demo"
        )
