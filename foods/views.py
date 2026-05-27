"""Food endpoints — search autocomplete + LLM fallback flow."""

from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET, require_POST

from .models import Food, FoodSource, Portion
from .search import search_foods
from .services.llm_lookup import LLMOutOfBoundsError, fetch as llm_fetch


@require_GET
def search(request):
    """HTMX autocomplete endpoint.

    Returns an HTML partial when hx-request, JSON otherwise. The HTML form
    is what the dashboard consumes; JSON exists for tests and API use.
    """
    q = request.GET.get('q', '').strip()
    results = search_foods(q, limit=10) if q else []

    if request.headers.get('HX-Request'):
        return render(request, 'foods/_search_results.html', {
            'results': results,
            'query': q,
        })

    return JsonResponse({
        'query': q,
        'results': [
            {
                'id': f.pk,
                'name': f.name,
                'brand': f.brand,
                'source': f.source,
                'kcal_per_100g': str(f.kcal_per_100g),
            }
            for f in results
        ],
    })


@require_POST
def llm_lookup(request):
    """Call Claude for a missing food, then render the review form.

    User must confirm before persistence — we do NOT auto-save LLM output.
    """
    query = request.POST.get('q', '').strip()
    if not query:
        return HttpResponseBadRequest('q required')

    try:
        macros = llm_fetch(query)
    except LLMOutOfBoundsError as e:
        return render(request, 'foods/_llm_failed.html', {'query': query, 'error': str(e)})

    return render(request, 'foods/_llm_review.html', {
        'query': query,
        'macros': macros,
    })


@require_POST
def llm_save(request):
    """Persist the user-reviewed LLM macros as a new Food + Portion."""
    from decimal import Decimal

    name = request.POST.get('name', '').strip()
    if not name:
        return HttpResponseBadRequest('name required')

    def _dec(field):
        return Decimal(request.POST.get(field, '0'))

    food = Food.objects.create(
        name=name,
        source=FoodSource.LLM_CLAUDE,
        kcal_per_100g=_dec('kcal_per_100g'),
        protein_g_per_100g=_dec('protein_g_per_100g'),
        carb_g_per_100g=_dec('carb_g_per_100g'),
        fat_g_per_100g=_dec('fat_g_per_100g'),
        fiber_g_per_100g=_dec('fiber_g_per_100g'),
        reviewed_by_user=True,
    )
    portion_label = request.POST.get('portion_label', '').strip()
    portion_g = request.POST.get('portion_g', '').strip()
    if portion_label and portion_g:
        Portion.objects.create(food=food, label=portion_label, grams=Decimal(portion_g))

    return render(request, 'foods/_llm_saved.html', {'food': food})
