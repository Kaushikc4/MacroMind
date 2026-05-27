"""Scenario #8 — Concurrent saves: rollup correctly reflects N entries
saved back-to-back via transactional updates.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.db import transaction

from foods.tests.factories import FoodFactory
from journal.models import DailyRollup, MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_many_back_to_back_saves_all_reflected_in_rollup():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    for _ in range(20):
        MealEntry.objects.create(
            user=user, date=d, meal_slot=MealSlot.SNACK_1, food=food, quantity_g=Decimal('100'),
        )
    assert MealEntry.objects.filter(user=user, date=d).count() == 20
    assert DailyRollup.objects.get(user=user, date=d).kcal_total == Decimal('2000.00')


def test_rollup_correct_after_transactional_block():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    with transaction.atomic():
        for _ in range(5):
            MealEntry.objects.create(
                user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'),
            )
    assert DailyRollup.objects.get(user=user, date=d).kcal_total == Decimal('500.00')
