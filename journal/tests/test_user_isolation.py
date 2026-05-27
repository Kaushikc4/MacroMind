"""Banking-grade user isolation: A must never read/write B's data.

Tests cross-user access at every entry point:
  - Dashboard cannot see another user's entries
  - Delete entry by ID against another user's row -> 404
  - Plan detail by ID against another user's plan -> 404
  - Template apply by ID against another user's template -> 404
  - Targets are per-user (effective_on already covered in test_target_effective_from)
  - Per-user uniqueness on template names (covered in test_meal_template)
"""

from datetime import date
from decimal import Decimal

import pytest
from django.test import Client

from foods.tests.factories import FoodFactory
from journal.models import (
    DailyTarget, MealEntry, MealPlan, MealSlot, MealTemplate, MealTemplateItem,
)
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def _signed_in_client(user):
    client = Client()
    session = client.session
    session['tracker_username'] = user.username
    session.save()
    return client


def test_dashboard_does_not_show_other_users_entries():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    food = FoodFactory(name='Bobs Secret Food', kcal_per_100g=Decimal('100'))
    MealEntry.objects.create(
        user=bob, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('100'),
    )
    client = _signed_in_client(alice)
    resp = client.get('/day/2026-05-23/')
    assert resp.status_code == 200
    assert b'Bobs Secret Food' not in resp.content


def test_dashboard_does_not_show_other_users_rollup():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    food = FoodFactory(kcal_per_100g=Decimal('500'))
    MealEntry.objects.create(
        user=bob, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('200'),  # bob = 1000 kcal
    )
    client = _signed_in_client(alice)
    resp = client.get('/day/2026-05-23/')
    assert b'1000' not in resp.content  # bob's kcal not reflected


def test_delete_other_users_entry_returns_404():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    food = FoodFactory()
    bobs_entry = MealEntry.objects.create(
        user=bob, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('100'),
    )
    client = _signed_in_client(alice)
    resp = client.post(f'/entry/{bobs_entry.pk}/delete/')
    assert resp.status_code == 404
    assert MealEntry.objects.filter(pk=bobs_entry.pk).exists()  # still there


def test_view_other_users_plan_returns_404():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    bobs_plan = MealPlan.objects.create(user=bob, name='Bobs plan',
                                        week_start_date=date(2026, 5, 18))
    client = _signed_in_client(alice)
    resp = client.get(f'/plans/{bobs_plan.pk}/')
    assert resp.status_code == 404


def test_apply_other_users_plan_returns_404():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    bobs_plan = MealPlan.objects.create(user=bob, name='Bobs plan',
                                        week_start_date=date(2026, 5, 18))
    client = _signed_in_client(alice)
    resp = client.post(f'/plans/{bobs_plan.pk}/apply/')
    assert resp.status_code == 404
    # No entries materialized for alice.
    assert not MealEntry.objects.filter(user=alice).exists()


def test_apply_other_users_template_returns_404():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    food = FoodFactory()
    bobs_template = MealTemplate.objects.create(user=bob, name='Bobs breakfast')
    MealTemplateItem.objects.create(template=bobs_template, food=food, quantity_g=Decimal('100'))
    client = _signed_in_client(alice)
    resp = client.post(f'/templates/{bobs_template.pk}/apply/',
                       {'meal_slot': MealSlot.BREAKFAST, 'date': '2026-05-23'})
    assert resp.status_code == 404
    assert not MealEntry.objects.filter(user=alice).exists()


def test_plans_list_only_shows_own_plans():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    MealPlan.objects.create(user=bob, name='Bobs plan', week_start_date=date(2026, 5, 18))
    alice_plan = MealPlan.objects.create(user=alice, name='Alices plan', week_start_date=date(2026, 5, 18))
    client = _signed_in_client(alice)
    resp = client.get('/plans/')
    body = resp.content.decode()
    assert 'Alices plan' in body
    assert 'Bobs plan' not in body


def test_templates_list_only_shows_own_templates():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    MealTemplate.objects.create(user=bob, name='Bobs breakfast')
    MealTemplate.objects.create(user=alice, name='Alices breakfast')
    client = _signed_in_client(alice)
    resp = client.get('/templates/')
    body = resp.content.decode()
    assert 'Alices breakfast' in body
    assert 'Bobs breakfast' not in body


def test_targets_history_only_shows_own_targets():
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    DailyTarget.objects.create(
        user=bob, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('9999'), protein_g_target=Decimal('1'),
        carb_g_target=Decimal('1'), fat_g_target=Decimal('1'),
    )
    DailyTarget.objects.create(
        user=alice, effective_from=date(2026, 5, 1),
        kcal_target=Decimal('2200'), protein_g_target=Decimal('150'),
        carb_g_target=Decimal('250'), fat_g_target=Decimal('70'),
    )
    client = _signed_in_client(alice)
    resp = client.get('/targets/')
    assert b'9999' not in resp.content  # bob's target not visible


def test_username_validation_rejects_bad_input():
    """The login flow must reject spaces, hyphens, special chars,
    too-short/too-long. (Mixed case is auto-lowercased and accepted.)"""
    client = Client()
    for bad in ['has space', 'has-hyphen', 'a', 'with.dot',
                '<script>', 'a' * 33, '!!!!']:
        resp = client.post('/login/', {'username': bad})
        if 'tracker_username' in client.session:
            client.session.flush()
            pytest.fail(f'Bad username {bad!r} was accepted')


def test_username_auto_lowercase_on_login():
    """User types 'KAUSH' -> stored and matched as 'kaush'."""
    client = Client()
    resp = client.post('/login/', {'username': 'KAUSH_NEW', 'display_name': 'K'})
    assert client.session.get('tracker_username') == 'kaush_new'


def test_food_search_is_shared_across_users():
    """Foods are global reference data — both users see the same matches."""
    food = FoodFactory(name='Shared apple')
    alice = TrackerUserFactory(username='alice')
    bob = TrackerUserFactory(username='bob')
    for user in [alice, bob]:
        client = _signed_in_client(user)
        resp = client.get('/foods/search/?q=shared', HTTP_HX_REQUEST='true')
        assert resp.status_code == 200
        assert b'Shared apple' in resp.content
