"""Scenario #1 — Macro math: snapshot fields must equal
food.macros × quantity_g / 100 exactly (Decimal, no float drift).
"""

from datetime import date
from decimal import Decimal

import pytest

from foods.tests.factories import FoodFactory
from journal.models import MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_250g_of_known_food_computes_to_exactly_2_5x():
    user = TrackerUserFactory()
    food = FoodFactory(
        kcal_per_100g=Decimal('100.00'),
        protein_g_per_100g=Decimal('10.00'),
        carb_g_per_100g=Decimal('15.00'),
        fat_g_per_100g=Decimal('2.50'),
        fiber_g_per_100g=Decimal('3.00'),
    )
    entry = MealEntry.objects.create(
        user=user,
        date=date(2026, 5, 23),
        meal_slot=MealSlot.LUNCH,
        food=food,
        quantity_g=Decimal('250.00'),
    )
    assert entry.kcal == Decimal('250.00')
    assert entry.protein_g == Decimal('25.00')
    assert entry.carb_g == Decimal('37.50')
    assert entry.fat_g == Decimal('6.25')
    assert entry.fiber_g == Decimal('7.50')


def test_fractional_quantity_rounds_half_up_to_two_dp():
    user = TrackerUserFactory()
    food = FoodFactory(
        kcal_per_100g=Decimal('33.33'),
        protein_g_per_100g=Decimal('0'),
        carb_g_per_100g=Decimal('0'),
        fat_g_per_100g=Decimal('0'),
        fiber_g_per_100g=Decimal('0'),
    )
    entry = MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.SNACK_1,
        food=food, quantity_g=Decimal('37.00'),
    )
    assert entry.kcal == Decimal('12.33')


def test_zero_grams_food_zero_macros():
    user = TrackerUserFactory()
    food = FoodFactory(
        kcal_per_100g=Decimal('0'), protein_g_per_100g=Decimal('0'),
        carb_g_per_100g=Decimal('0'), fat_g_per_100g=Decimal('0'),
        fiber_g_per_100g=Decimal('0'),
    )
    entry = MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.SNACK_1,
        food=food, quantity_g=Decimal('500.00'),
    )
    assert entry.kcal == Decimal('0.00')
    assert entry.protein_g == Decimal('0.00')


def test_snapshot_stored_as_decimal_not_float():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100.00'))
    entry = MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('100.00'),
    )
    entry.refresh_from_db()
    assert isinstance(entry.kcal, Decimal)
