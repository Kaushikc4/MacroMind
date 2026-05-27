"""Template filter for dict lookup by variable key — used by dashboard
and plan grid where the key isn't a static string."""

from django import template

register = template.Library()


@register.filter
def get_item(d, key):
    if d is None:
        return None
    if hasattr(d, 'get'):
        return d.get(key, [])
    try:
        return d[key]
    except (KeyError, IndexError, TypeError):
        return None
