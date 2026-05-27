"""Scenario #4 — Targets edge cases at the view layer (multi-user).

Each test logs in as a TrackerUser via session before the GET.
"""

from datetime import date
from decimal import Decimal

import pytest
from django.test import Client

from foods.tests.factories import FoodFactory
from journal.models import DailyTarget, MealEntry, MealSlot
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def _signed_in_client(user):
    client = Client()
    session = client.session
    session['tracker_username'] = user.username
    session.save()
    return client


def test_dashboard_renders_with_no_target():
    user = TrackerUserFactory()
    client = _signed_in_client(user)
    resp = client.get('/')
    assert resp.status_code == 200
    assert b'No target set' in resp.content


def test_dashboard_renders_with_zero_kcal_target():
    user = TrackerUserFactory()
    DailyTarget.objects.create(
        user=user, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('0'), protein_g_target=Decimal('0'),
        carb_g_target=Decimal('0'), fat_g_target=Decimal('0'),
    )
    client = _signed_in_client(user)
    resp = client.get('/day/2026-05-23/')
    assert resp.status_code == 200


def test_dashboard_for_date_with_entries():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('100'),
    )
    DailyTarget.objects.create(
        user=user, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('2200'), protein_g_target=Decimal('150'),
        carb_g_target=Decimal('250'), fat_g_target=Decimal('70'),
    )
    client = _signed_in_client(user)
    resp = client.get('/day/2026-05-23/')
    assert resp.status_code == 200
    assert b'100' in resp.content


def test_dashboard_invalid_date_returns_404():
    user = TrackerUserFactory()
    client = _signed_in_client(user)
    resp = client.get('/day/not-a-date/')
    assert resp.status_code == 404


def test_anonymous_dashboard_redirects_to_login():
    """No session = redirect, never a data leak."""
    client = Client()
    resp = client.get('/')
    assert resp.status_code == 302
    assert resp.url.startswith('/login/')


def test_anonymous_targets_redirects_to_login():
    client = Client()
    resp = client.get('/targets/')
    assert resp.status_code == 302
    assert resp.url.startswith('/login/')
