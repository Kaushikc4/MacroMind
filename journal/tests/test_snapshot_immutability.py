"""Scenario #7 — Macro snapshot immutability."""

from datetime import date
from decimal import Decimal

import pytest

from foods.tests.factories import FoodFactory
from journal.models import DailyRollup, MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_editing_food_macros_does_not_mutate_existing_entry():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'), protein_g_per_100g=Decimal('10'))
    entry = MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('200'),
    )
    original_kcal = entry.kcal
    original_protein = entry.protein_g

    food.kcal_per_100g = Decimal('200')
    food.protein_g_per_100g = Decimal('20')
    food.save()

    entry.refresh_from_db()
    assert entry.kcal == original_kcal == Decimal('200.00')
    assert entry.protein_g == original_protein == Decimal('20.00')


def test_editing_food_does_not_mutate_rollup():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    rollup_before = DailyRollup.objects.get(user=user, date=d).kcal_total

    food.kcal_per_100g = Decimal('999')
    food.save()
    rollup_after = DailyRollup.objects.get(user=user, date=d).kcal_total
    assert rollup_before == rollup_after
