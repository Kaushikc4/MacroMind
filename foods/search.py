"""Food search with stable, deterministic ranking.

Tiers (highest to lowest priority):
  1. Exact name (case-insensitive)
  2. Exact alias
  3. Name starts-with
  4. Name icontains
  5. Alias icontains

Within each tier, results are ordered by usage_count DESC, then name ASC.
This guarantees the same query yields the same order across calls
(scenario #12) and avoids surprising re-orderings as usage_count ties.
"""

from django.db.models import Q

from .models import Food


def search_foods(query: str, limit: int = 10) -> list[Food]:
    q = (query or '').strip()
    if not q:
        return []

    seen_ids: set[int] = set()
    results: list[Food] = []

    def add_tier(qs):
        nonlocal results, seen_ids
        for food in qs.order_by('-usage_count', 'name')[:limit]:
            if food.pk in seen_ids:
                continue
            seen_ids.add(food.pk)
            results.append(food)
            if len(results) >= limit:
                return True
        return False

    tier1 = Food.objects.filter(name__iexact=q)
    if add_tier(tier1):
        return results

    tier2 = Food.objects.filter(aliases__alias__iexact=q).distinct()
    if add_tier(tier2):
        return results

    tier3 = Food.objects.filter(name__istartswith=q).exclude(pk__in=seen_ids)
    if add_tier(tier3):
        return results

    tier4 = Food.objects.filter(name__icontains=q).exclude(pk__in=seen_ids)
    if add_tier(tier4):
        return results

    tier5 = Food.objects.filter(aliases__alias__icontains=q).distinct().exclude(pk__in=seen_ids)
    add_tier(tier5)

    return results
