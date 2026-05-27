"""Seed Food table from data/ifct_seed.csv.

Idempotent — re-running updates existing rows by source_ref.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from foods.services.ifct import load_from_csv


class Command(BaseCommand):
    help = 'Seed Food table from data/ifct_seed.csv (Indian foods).'

    def handle(self, *args, **options):
        csv_path = Path(settings.BASE_DIR) / 'data' / 'ifct_seed.csv'
        if not csv_path.exists():
            self.stderr.write(f'Missing seed file: {csv_path}')
            return
        n = load_from_csv(csv_path)
        self.stdout.write(self.style.SUCCESS(f'Seeded {n} new IFCT foods.'))
