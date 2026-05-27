"""USDA FoodData Central API client.

Docs: https://fdc.nal.usda.gov/api-guide.html

Used both at import time (seed_usda_top management command) and at runtime
to enrich the local cache on-demand. Keep the network surface narrow — this
module returns plain dicts; the model layer decides what to persist.
"""

from decimal import Decimal
from typing import Optional

import requests
from django.conf import settings


USDA_BASE = 'https://api.nal.usda.gov/fdc/v1'
TIMEOUT_SEC = 10


# USDA nutrient IDs we care about. Source: FDC nutrient list.
NUTRIENT_IDS = {
    'energy_kcal': 1008,
    'protein_g': 1003,
    'carb_g': 1005,
    'fat_g': 1004,
    'fiber_g': 1079,
}


def _nutrient(nutrients, key):
    target_id = NUTRIENT_IDS[key]
    for n in nutrients:
        # FDC returns under different shapes depending on the data type.
        nid = n.get('nutrientId') or n.get('nutrient', {}).get('id')
        if nid == target_id:
            val = n.get('value')
            if val is None:
                val = n.get('amount')
            if val is not None:
                return Decimal(str(val))
    return Decimal('0')


def search(query: str, page_size: int = 10) -> list:
    """Search the USDA FDC by name. Returns a list of food summaries."""
    resp = requests.get(
        f'{USDA_BASE}/foods/search',
        params={
            'api_key': settings.USDA_API_KEY,
            'query': query,
            'pageSize': page_size,
            'dataType': ['Foundation', 'SR Legacy'],
        },
        timeout=TIMEOUT_SEC,
    )
    resp.raise_for_status()
    return resp.json().get('foods', [])


def fetch_food(fdc_id: str) -> Optional[dict]:
    """Fetch full nutrient detail for a single food by FDC id.

    Returns a normalized dict ready for Food.objects.create(...).
    """
    resp = requests.get(
        f'{USDA_BASE}/food/{fdc_id}',
        params={'api_key': settings.USDA_API_KEY},
        timeout=TIMEOUT_SEC,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    data = resp.json()
    nutrients = data.get('foodNutrients', [])

    return {
        'name': data.get('description', '').strip()[:200],
        'brand': data.get('brandOwner', '')[:100] if data.get('brandOwner') else '',
        'source_ref': str(fdc_id),
        'kcal_per_100g': _nutrient(nutrients, 'energy_kcal'),
        'protein_g_per_100g': _nutrient(nutrients, 'protein_g'),
        'carb_g_per_100g': _nutrient(nutrients, 'carb_g'),
        'fat_g_per_100g': _nutrient(nutrients, 'fat_g'),
        'fiber_g_per_100g': _nutrient(nutrients, 'fiber_g'),
    }
