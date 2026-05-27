"""Scenario #10 — Effective-from targets, per user."""

from datetime import date
from decimal import Decimal

import pytest

from journal.models import DailyTarget
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_target_effective_on_returns_active_target_for_date():
    user = TrackerUserFactory()
    DailyTarget.objects.create(
        user=user, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('2000'), protein_g_target=Decimal('120'),
        carb_g_target=Decimal('250'), fat_g_target=Decimal('60'),
    )
    DailyTarget.objects.create(
        user=user, effective_from=date(2026, 5, 20),
        kcal_target=Decimal('2200'), protein_g_target=Decimal('150'),
        carb_g_target=Decimal('250'), fat_g_target=Decimal('70'),
    )

    assert DailyTarget.effective_on(user, date(2026, 5, 19)).kcal_target == Decimal('2000')
    assert DailyTarget.effective_on(user, date(2026, 5, 20)).kcal_target == Decimal('2200')
    assert DailyTarget.effective_on(user, date(2027, 1, 1)).kcal_target == Decimal('2200')


def test_no_target_returns_none_not_crash():
    user = TrackerUserFactory()
    assert DailyTarget.effective_on(user, date(2026, 5, 1)) is None


def test_target_does_not_leak_across_users():
    user_a = TrackerUserFactory(username='alpha')
    user_b = TrackerUserFactory(username='bravo')
    DailyTarget.objects.create(
        user=user_a, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('2000'), protein_g_target=Decimal('120'),
        carb_g_target=Decimal('250'), fat_g_target=Decimal('60'),
    )
    assert DailyTarget.effective_on(user_b, date(2026, 5, 23)) is None
