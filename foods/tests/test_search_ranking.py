"""Scenario #12 — Search ranking: exact-name beats alias beats partial,
results are stable (same query → same order, run-to-run).
"""

from decimal import Decimal

import pytest

from foods.search import search_foods
from foods.tests.factories import FoodAliasFactory, FoodFactory

pytestmark = pytest.mark.django_db


def test_exact_name_beats_partial_match():
    """A food whose name *is* 'Roti' should rank above one whose name
    just *contains* 'roti' (like 'Roti chana sabzi')."""
    target = FoodFactory(name='Roti')
    FoodFactory(name='Roti chana sabzi')
    FoodFactory(name='Boiled roti something')

    results = search_foods('roti')
    assert results[0].pk == target.pk


def test_exact_alias_beats_partial_name():
    """Searching 'rajma' should surface the food with alias='rajma' before
    a food that just contains 'rajma' in its name."""
    food_alias = FoodFactory(name='Kidney beans, red, cooked')
    FoodAliasFactory(food=food_alias, alias='rajma')
    FoodFactory(name='Some rajma masala variant')

    results = search_foods('rajma')
    assert results[0].pk == food_alias.pk


def test_stable_order_across_runs():
    """Three foods with the same usage_count, all matching equally — order
    must be name-ASC and identical across calls."""
    FoodFactory(name='Apple Z')
    FoodFactory(name='Apple A')
    FoodFactory(name='Apple M')

    r1 = [f.name for f in search_foods('apple')]
    r2 = [f.name for f in search_foods('apple')]
    assert r1 == r2
    assert r1 == ['Apple A', 'Apple M', 'Apple Z']  # alphabetical within tier


def test_usage_count_breaks_ties_within_tier():
    """When two foods are in the same tier, higher usage_count wins."""
    popular = FoodFactory(name='Apple A', usage_count=50)
    rare = FoodFactory(name='Apple B', usage_count=1)

    results = search_foods('apple')
    assert results[0].pk == popular.pk
    assert results[1].pk == rare.pk


def test_empty_query_returns_empty():
    FoodFactory(name='Anything')
    assert search_foods('') == []
    assert search_foods('   ') == []


def test_no_matches_returns_empty():
    FoodFactory(name='Apple')
    assert search_foods('nonexistent food xyz') == []


def test_limit_respected():
    for i in range(20):
        FoodFactory(name=f'Apple {i:02d}')
    results = search_foods('apple', limit=5)
    assert len(results) == 5
