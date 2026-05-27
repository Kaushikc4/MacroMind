"""Scenario #6 — LLM sanity bounds: a Gemini response with out-of-bounds
macros is rejected, never persisted. The view layer turns this into a
'please enter manually' fallback.
"""

import json
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from foods.services.llm_lookup import LLMOutOfBoundsError, fetch


def _mock_client_returning(payload):
    """Build a mock google-genai client whose .models.generate_content
    returns `payload` as response.text."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    mock_response = MagicMock()
    mock_response.text = text
    client = MagicMock()
    client.models.generate_content.return_value = mock_response
    return client


def test_valid_response_parsed_successfully():
    payload = {
        'name': 'Paneer butter masala',
        'kcal_per_100g': 260,
        'protein_g_per_100g': 9.5,
        'carb_g_per_100g': 8.0,
        'fat_g_per_100g': 21.0,
        'fiber_g_per_100g': 1.5,
        'common_portion_label': '1 katori',
        'common_portion_g': 200,
        'confidence': 0.85,
    }
    result = fetch('paneer butter masala', client=_mock_client_returning(payload))
    assert result.name == 'Paneer butter masala'
    assert result.kcal_per_100g == Decimal('260')


def test_protein_9999_rejected():
    """LLM hallucinates 9999g protein per 100g — must NOT be accepted."""
    payload = {
        'name': 'Mystery food',
        'kcal_per_100g': 200,
        'protein_g_per_100g': 9999,
        'carb_g_per_100g': 10,
        'fat_g_per_100g': 5,
        'fiber_g_per_100g': 1,
        'confidence': 0.5,
    }
    with pytest.raises(LLMOutOfBoundsError):
        fetch('mystery', client=_mock_client_returning(payload))


def test_negative_kcal_rejected():
    payload = {
        'name': 'Negative food',
        'kcal_per_100g': -10, 'protein_g_per_100g': 5, 'carb_g_per_100g': 10,
        'fat_g_per_100g': 1, 'fiber_g_per_100g': 0, 'confidence': 0.5,
    }
    with pytest.raises(LLMOutOfBoundsError):
        fetch('whatever', client=_mock_client_returning(payload))


def test_kcal_above_900_rejected():
    payload = {
        'name': 'Impossible',
        'kcal_per_100g': 1500, 'protein_g_per_100g': 5, 'carb_g_per_100g': 10,
        'fat_g_per_100g': 1, 'fiber_g_per_100g': 0, 'confidence': 0.9,
    }
    with pytest.raises(LLMOutOfBoundsError):
        fetch('whatever', client=_mock_client_returning(payload))


def test_malformed_json_rejected():
    with pytest.raises(LLMOutOfBoundsError):
        fetch('whatever', client=_mock_client_returning('not even json'))


def test_markdown_fenced_json_is_unwrapped():
    payload = {
        'name': 'Apple',
        'kcal_per_100g': 52, 'protein_g_per_100g': 0.3, 'carb_g_per_100g': 14,
        'fat_g_per_100g': 0.2, 'fiber_g_per_100g': 2.4, 'confidence': 0.95,
    }
    fenced = '```json\n' + json.dumps(payload) + '\n```'
    result = fetch('apple', client=_mock_client_returning(fenced))
    assert result.name == 'Apple'


def test_confidence_above_1_rejected():
    payload = {
        'name': 'Apple',
        'kcal_per_100g': 52, 'protein_g_per_100g': 0.3, 'carb_g_per_100g': 14,
        'fat_g_per_100g': 0.2, 'fiber_g_per_100g': 2.4, 'confidence': 2.5,
    }
    with pytest.raises(LLMOutOfBoundsError):
        fetch('apple', client=_mock_client_returning(payload))
