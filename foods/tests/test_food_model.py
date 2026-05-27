"""Food model validation tests.

Banking-grade discipline: macros are bounded at physically plausible limits,
and validation fires at both clean() and form save paths.
"""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from foods.models import Food, FoodSource

pytestmark = pytest.mark.django_db


def _valid_food_kwargs(**overrides):
    base = dict(
        name='Test food',
        source=FoodSource.MANUAL,
        kcal_per_100g=Decimal('200'),
        protein_g_per_100g=Decimal('10'),
        carb_g_per_100g=Decimal('20'),
        fat_g_per_100g=Decimal('5'),
        fiber_g_per_100g=Decimal('3'),
    )
    base.update(overrides)
    return base


def test_valid_food_passes_full_clean():
    Food(**_valid_food_kwargs()).full_clean()


def test_kcal_above_sanity_bound_rejected():
    food = Food(**_valid_food_kwargs(kcal_per_100g=Decimal('9999')))
    with pytest.raises(ValidationError) as exc:
        food.full_clean()
    assert 'kcal_per_100g' in exc.value.message_dict


def test_negative_kcal_rejected():
    food = Food(**_valid_food_kwargs(kcal_per_100g=Decimal('-1')))
    with pytest.raises(ValidationError) as exc:
        food.full_clean()
    assert 'kcal_per_100g' in exc.value.message_dict


@pytest.mark.parametrize('field', [
    'protein_g_per_100g', 'carb_g_per_100g', 'fat_g_per_100g', 'fiber_g_per_100g',
])
def test_macro_grams_above_100_per_100g_rejected(field):
    """No macronutrient can exceed the food's own mass."""
    food = Food(**_valid_food_kwargs(**{field: Decimal('101')}))
    with pytest.raises(ValidationError) as exc:
        food.full_clean()
    assert field in exc.value.message_dict


def test_source_ref_uniqueness_only_when_present():
    """Two manual entries with empty source_ref should coexist; two USDA
    entries with the same source_ref should not."""
    Food.objects.create(**_valid_food_kwargs(name='A'))
    Food.objects.create(**_valid_food_kwargs(name='B'))  # both empty source_ref — fine

    Food.objects.create(**_valid_food_kwargs(
        name='Apple', source=FoodSource.USDA, source_ref='171688'))
    with pytest.raises(Exception):  # IntegrityError from constraint
        Food.objects.create(**_valid_food_kwargs(
            name='Apple-dup', source=FoodSource.USDA, source_ref='171688'))
