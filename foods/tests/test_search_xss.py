"""Scenario #5 — XSS: a food name containing HTML/script must be rendered
as escaped text in the search results, never executed.

Django's auto-escape is the first line of defense; this test guards
against accidentally marking the search template `|safe`.
"""

import pytest
from django.test import Client

from foods.tests.factories import FoodFactory

pytestmark = pytest.mark.django_db


def test_food_name_with_script_tag_is_escaped_in_results():
    FoodFactory(name='<script>alert(1)</script>')
    client = Client()
    resp = client.get('/foods/search/', {'q': 'script'}, HTTP_HX_REQUEST='true')
    assert resp.status_code == 200
    body = resp.content.decode()
    # The literal tag should NOT appear unescaped:
    assert '<script>alert(1)</script>' not in body
    # But the escaped form should:
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in body


def test_alias_with_html_is_escaped():
    from foods.tests.factories import FoodAliasFactory
    food = FoodFactory(name='Innocent food')
    FoodAliasFactory(food=food, alias='<img src=x onerror=alert(1)>')
    client = Client()
    resp = client.get('/foods/search/', {'q': 'img'}, HTTP_HX_REQUEST='true')
    body = resp.content.decode()
    assert '<img src=x onerror=alert(1)>' not in body


def test_query_with_html_does_not_inject():
    """Reflecting the search query into HTML must auto-escape."""
    client = Client()
    resp = client.get('/foods/search/', {'q': '<b>boom</b>'}, HTTP_HX_REQUEST='true')
    body = resp.content.decode()
    assert '<b>boom</b>' not in body
