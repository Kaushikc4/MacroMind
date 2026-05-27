"""Test factories for journal app."""

from datetime import date
from decimal import Decimal

import factory

from foods.tests.factories import FoodFactory
from journal.models import (
    DailyTarget,
    MealEntry,
    MealPlan,
    MealPlanEntry,
    MealSlot,
    MealTemplate,
    MealTemplateItem,
    TrackerUser,
)


class TrackerUserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TrackerUser

    username = factory.Sequence(lambda n: f'user_{n}')


class MealEntryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MealEntry

    user = factory.SubFactory(TrackerUserFactory)
    date = factory.LazyFunction(date.today)
    meal_slot = MealSlot.BREAKFAST
    food = factory.SubFactory(FoodFactory)
    quantity_g = Decimal('100.00')


class DailyTargetFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DailyTarget

    user = factory.SubFactory(TrackerUserFactory)
    effective_from = factory.LazyFunction(date.today)
    kcal_target = Decimal('2200.00')
    protein_g_target = Decimal('150.00')
    carb_g_target = Decimal('250.00')
    fat_g_target = Decimal('70.00')


class MealPlanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MealPlan

    user = factory.SubFactory(TrackerUserFactory)
    name = factory.Sequence(lambda n: f'Plan {n}')
    week_start_date = factory.LazyFunction(date.today)


class MealPlanEntryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MealPlanEntry

    plan = factory.SubFactory(MealPlanFactory)
    day_of_week = 0
    meal_slot = MealSlot.BREAKFAST
    food = factory.SubFactory(FoodFactory)
    quantity_g = Decimal('100.00')


class MealTemplateFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MealTemplate

    user = factory.SubFactory(TrackerUserFactory)
    name = factory.Sequence(lambda n: f'Template {n}')


class MealTemplateItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = MealTemplateItem

    template = factory.SubFactory(MealTemplateFactory)
    food = factory.SubFactory(FoodFactory)
    quantity_g = Decimal('100.00')
