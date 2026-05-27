"""Scenario #11 — DailyRollup correctness, per user."""

from datetime import date
from decimal import Decimal

import pytest
from django.db.models import Sum

from foods.tests.factories import FoodFactory
from journal.models import DailyRollup, MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_rollup_matches_after_add():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.DINNER, food=food, quantity_g=Decimal('150'))

    rollup = DailyRollup.objects.get(user=user, date=d)
    assert rollup.kcal_total == Decimal('250.00')


def test_rollup_matches_after_delete():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    e1 = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.DINNER, food=food, quantity_g=Decimal('150'))
    e1.delete()

    rollup = DailyRollup.objects.get(user=user, date=d)
    totals = MealEntry.objects.filter(user=user, date=d).aggregate(kcal=Sum('kcal'))
    assert rollup.kcal_total == (totals['kcal'] or Decimal('0'))
    assert rollup.kcal_total == Decimal('150.00')


def test_rollup_zero_when_all_entries_deleted():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d = date(2026, 5, 23)
    e = MealEntry.objects.create(user=user, date=d, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    e.delete()
    assert DailyRollup.objects.get(user=user, date=d).kcal_total == Decimal('0.00')


def test_rollup_isolated_per_date():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    d1, d2 = date(2026, 5, 23), date(2026, 5, 24)
    MealEntry.objects.create(user=user, date=d1, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('100'))
    MealEntry.objects.create(user=user, date=d2, meal_slot=MealSlot.LUNCH, food=food, quantity_g=Decimal('200'))
    assert DailyRollup.objects.get(user=user, date=d1).kcal_total == Decimal('100.00')
    assert DailyRollup.objects.get(user=user, date=d2).kcal_total == Decimal('200.00')
