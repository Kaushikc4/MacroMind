"""Validation parity for Streamlit's full_clean → save path."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from foods.tests.factories import FoodFactory
from journal.models import DailyRollup, MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_streamlit_path_rejects_zero_quantity():
    user = TrackerUserFactory()
    food = FoodFactory()
    entry = MealEntry(user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
                      food=food, quantity_g=Decimal('0'))
    with pytest.raises(ValidationError):
        entry.full_clean()


def test_streamlit_path_rejects_above_max_quantity():
    user = TrackerUserFactory()
    food = FoodFactory()
    entry = MealEntry(user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
                      food=food, quantity_g=Decimal('5001'))
    with pytest.raises(ValidationError):
        entry.full_clean()


def test_streamlit_path_updates_rollup():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    entry = MealEntry(user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
                      food=food, quantity_g=Decimal('200'))
    entry.full_clean()
    entry.save()
    assert DailyRollup.objects.get(user=user, date=date(2026, 5, 23)).kcal_total == Decimal('200.00')
