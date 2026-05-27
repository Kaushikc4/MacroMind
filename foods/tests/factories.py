"""Test factories for foods app."""

from decimal import Decimal

import factory

from foods.models import Food, FoodAlias, FoodSource, Portion


class FoodFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Food

    name = factory.Sequence(lambda n: f'Test food {n}')
    source = FoodSource.MANUAL
    kcal_per_100g = Decimal('100.00')
    protein_g_per_100g = Decimal('10.00')
    carb_g_per_100g = Decimal('15.00')
    fat_g_per_100g = Decimal('2.00')
    fiber_g_per_100g = Decimal('1.00')


class FoodAliasFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FoodAlias

    food = factory.SubFactory(FoodFactory)
    alias = factory.Sequence(lambda n: f'alias-{n}')


class PortionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Portion

    food = factory.SubFactory(FoodFactory)
    label = factory.Sequence(lambda n: f'1 serving {n}')
    grams = Decimal('100.00')
