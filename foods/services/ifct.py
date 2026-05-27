"""IFCT (Indian Food Composition Tables) loader.

For v1 we ship a small curated CSV of common Indian dishes hand-mapped from
IFCT 2017 values. A future task is to ingest the full IFCT release.

CSV format: name,aliases,kcal,protein,carb,fat,fiber,portion_label,portion_g
'aliases' is pipe-separated.
"""

import csv
from decimal import Decimal
from pathlib import Path

from foods.models import Food, FoodAlias, FoodSource, Portion


def load_from_csv(path: Path) -> int:
    """Insert/update IFCT foods from CSV. Returns count created."""
    created = 0
    with open(path, newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            food, was_created = Food.objects.update_or_create(
                source=FoodSource.IFCT,
                source_ref=row['name'].lower().strip(),
                defaults={
                    'name': row['name'].strip(),
                    'kcal_per_100g': Decimal(row['kcal']),
                    'protein_g_per_100g': Decimal(row['protein']),
                    'carb_g_per_100g': Decimal(row['carb']),
                    'fat_g_per_100g': Decimal(row['fat']),
                    'fiber_g_per_100g': Decimal(row.get('fiber') or '0'),
                    'reviewed_by_user': True,
                },
            )
            if was_created:
                created += 1
            for alias in (row.get('aliases') or '').split('|'):
                alias = alias.strip()
                if alias:
                    FoodAlias.objects.get_or_create(food=food, alias=alias)
            if row.get('portion_label') and row.get('portion_g'):
                Portion.objects.update_or_create(
                    food=food, label=row['portion_label'],
                    defaults={'grams': Decimal(row['portion_g'])},
                )
    return created
