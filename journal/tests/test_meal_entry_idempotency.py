"""Scenario #2 — Idempotency: logging the same food twice creates two
distinct entries; deleting one preserves the other.
"""

from datetime import date
from decimal import Decimal

import pytest

from foods.tests.factories import FoodFactory
from journal.models import MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_two_identical_entries_create_two_rows():
    user = TrackerUserFactory()
    food = FoodFactory()
    d = date(2026, 5, 23)
    e1 = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    e2 = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    assert e1.pk != e2.pk
    assert MealEntry.objects.filter(user=user, date=d).count() == 2


def test_deleting_one_preserves_the_other():
    user = TrackerUserFactory()
    food = FoodFactory()
    d = date(2026, 5, 23)
    e1 = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    e2 = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    e1.delete()
    assert MealEntry.objects.filter(pk=e2.pk).exists()
    assert MealEntry.objects.filter(user=user, date=d).count() == 1
