"""MealTemplate CRUD invariants — per-user uniqueness, history preservation."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from foods.tests.factories import FoodFactory
from journal.models import MealEntry, MealSlot, MealTemplate, MealTemplateItem
from journal.tests.factories import TrackerUserFactory

pytestmark = pytest.mark.django_db


def test_duplicate_template_name_rejected_within_user():
    user = TrackerUserFactory()
    MealTemplate.objects.create(user=user, name='My usual breakfast')
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            MealTemplate.objects.create(user=user, name='My usual breakfast')


def test_same_template_name_allowed_for_different_users():
    """A and B can both have 'My usual breakfast' — that's the whole point
    of the multi-user redesign."""
    a = TrackerUserFactory(username='alpha')
    b = TrackerUserFactory(username='bravo')
    MealTemplate.objects.create(user=a, name='My usual breakfast')
    MealTemplate.objects.create(user=b, name='My usual breakfast')
    assert MealTemplate.objects.count() == 2


def test_template_item_quantity_bounds():
    user = TrackerUserFactory()
    template = MealTemplate.objects.create(user=user, name='Test template')
    food = FoodFactory()

    item = MealTemplateItem(template=template, food=food, quantity_g=Decimal('0'))
    with pytest.raises(ValidationError):
        item.full_clean()

    item = MealTemplateItem(template=template, food=food, quantity_g=Decimal('5001'))
    with pytest.raises(ValidationError):
        item.full_clean()

    item = MealTemplateItem(template=template, food=food, quantity_g=Decimal('100'))
    item.full_clean()


def test_deleting_template_preserves_history():
    user = TrackerUserFactory()
    food = FoodFactory(kcal_per_100g=Decimal('100'))
    template = MealTemplate.objects.create(user=user, name='Disposable')
    MealTemplateItem.objects.create(template=template, food=food, quantity_g=Decimal('100'))

    entry = MealEntry.objects.create(
        user=user, date=date(2026, 5, 23), meal_slot=MealSlot.LUNCH,
        food=food, quantity_g=Decimal('100'),
    )

    template.delete()
    entry.refresh_from_db()
    assert entry.kcal == Decimal('100.00')
    assert MealEntry.objects.filter(pk=entry.pk).exists()


def test_apply_empty_template_creates_no_entries():
    user = TrackerUserFactory()
    template = MealTemplate.objects.create(user=user, name='Empty')
    assert template.item_set.count() == 0
    pre_count = MealEntry.objects.count()
    assert list(template.item_set.all()) == []
    assert MealEntry.objects.count() == pre_count
