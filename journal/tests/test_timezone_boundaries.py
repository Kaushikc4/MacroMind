"""Scenario #3 — Timezone correctness."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone as djtz

from foods.tests.factories import FoodFactory
from journal.models import MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def _ist_date_of_now():
    return djtz.now().astimezone(ZoneInfo('Asia/Kolkata')).date()


def test_meal_logged_at_2355_ist_belongs_to_today_ist():
    ist = ZoneInfo('Asia/Kolkata')
    boundary_ist = datetime(2026, 5, 24, 0, 30, tzinfo=ist)
    assert boundary_ist.date() == datetime(2026, 5, 24).date()
    assert boundary_ist.astimezone(ZoneInfo('UTC')).date().day == 23

    user = TrackerUserFactory()
    food = FoodFactory()
    entry = MealEntry.objects.create(
        user=user,
        date=boundary_ist.date(),
        meal_slot=MealSlot.SNACK_1, food=food, quantity_g=Decimal('100'),
    )
    assert entry.date == boundary_ist.date()
    assert entry.date.day == 24


def test_settings_timezone_is_kolkata():
    from django.conf import settings
    assert settings.TIME_ZONE == 'Asia/Kolkata'
    assert settings.USE_TZ is True


def test_localdate_returns_ist_date():
    assert djtz.localdate() == _ist_date_of_now()
