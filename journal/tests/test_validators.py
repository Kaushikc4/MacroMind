"""Scenario #9 — Validators."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from foods.tests.factories import FoodFactory
from journal.models import MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def _entry(**overrides):
    base = dict(
        user=TrackerUserFactory(),
        date=date(2026, 5, 23),
        meal_slot=MealSlot.LUNCH,
        food=FoodFactory(),
        quantity_g=Decimal('100'),
    )
    base.update(overrides)
    return MealEntry(**base)


def test_zero_quantity_rejected():
    with pytest.raises(ValidationError) as exc:
        _entry(quantity_g=Decimal('0')).full_clean()
    assert 'quantity_g' in exc.value.message_dict


def test_negative_quantity_rejected():
    with pytest.raises(ValidationError) as exc:
        _entry(quantity_g=Decimal('-1')).full_clean()
    assert 'quantity_g' in exc.value.message_dict


def test_above_max_quantity_rejected():
    with pytest.raises(ValidationError) as exc:
        _entry(quantity_g=Decimal('5001')).full_clean()
    assert 'quantity_g' in exc.value.message_dict


def test_max_quantity_accepted():
    _entry(quantity_g=Decimal('5000')).full_clean()
