"""Journal views — dashboard, log/delete meals, targets, plans, templates.

Multi-user (v2): all writes/reads filter by `request.tracker_user`, set by
journal.middleware.CurrentUserMiddleware. Anonymous requests are redirected
to /login/ before any view is called.
"""

from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone as djtz
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from foods.models import Food

from .models import (
    DailyRollup,
    DailyTarget,
    MealEntry,
    MealPlan,
    MealPlanEntry,
    MealSlot,
    MealTemplate,
    TrackerUser,
)


# ----- helpers --------------------------------------------------------------

def _parse_date_or_today(date_str):
    if not date_str:
        return djtz.localdate()
    try:
        return datetime.strptime(date_str, '%Y-%m-%d').date()
    except ValueError:
        raise Http404('Invalid date')


def _percent(used, target):
    if target is None or target == 0:
        return None
    return min(999, int(Decimal(used) / Decimal(target) * 100))


def _slot_order():
    return [
        MealSlot.BREAKFAST, MealSlot.LUNCH, MealSlot.DINNER,
        MealSlot.SNACK_1, MealSlot.SNACK_2, MealSlot.SNACK_3, MealSlot.SNACK_4,
    ]


# ----- login / logout -------------------------------------------------------

def _safe_next(request):
    """Return a safe redirect URL from ?next= or POST['next'], or the
    dashboard. Rejects absolute URLs to other hosts (open-redirect protection)."""
    candidate = request.POST.get('next') or request.GET.get('next', '')
    if candidate and url_has_allowed_host_and_scheme(
        url=candidate,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return candidate
    return reverse('journal:dashboard')


def login(request):
    """Pick an existing user or create a new one. No password.

    Supports ?next=<path> to return the user to the page they were trying
    to access. The next URL is validated against open-redirect attacks.
    """
    if request.method == 'POST':
        username = (request.POST.get('username') or '').lower().strip()
        next_url = _safe_next(request)

        if not username:
            messages.error(request, 'Username required.')
            return redirect(f'{reverse("journal:login")}?next={next_url}')

        existing = TrackerUser.objects.filter(username=username).first()
        if existing:
            request.session['tracker_username'] = existing.username
            return HttpResponseRedirect(next_url)

        # Create-new flow
        new_user = TrackerUser(username=username,
                               display_name=request.POST.get('display_name', '').strip())
        try:
            new_user.full_clean()
            new_user.save()
        except ValidationError as e:
            messages.error(request, f'Invalid username: {e.message_dict}')
            return redirect(f'{reverse("journal:login")}?next={next_url}')
        except IntegrityError:
            messages.error(request, 'Username already taken.')
            return redirect(f'{reverse("journal:login")}?next={next_url}')

        request.session['tracker_username'] = new_user.username
        return HttpResponseRedirect(next_url)

    users = TrackerUser.objects.all()
    return render(request, 'journal/login.html', {
        'users': users,
        'next': _safe_next(request),
    })


def logout(request):
    request.session.pop('tracker_username', None)
    return redirect('journal:login')


# ----- dashboard ------------------------------------------------------------

@require_GET
def dashboard(request, date_str=None):
    today = _parse_date_or_today(date_str)
    user = request.tracker_user
    target = DailyTarget.effective_on(user, today)
    rollup, _ = DailyRollup.objects.get_or_create(user=user, date=today)

    entries = MealEntry.objects.filter(user=user, date=today).select_related('food')
    entries_by_slot = {slot.value: [] for slot in _slot_order()}
    for entry in entries:
        entries_by_slot.setdefault(entry.meal_slot, []).append(entry)

    progress = {
        'kcal': _percent(rollup.kcal_total, target.kcal_target if target else None),
        'protein': _percent(rollup.protein_total, target.protein_g_target if target else None),
        'carb': _percent(rollup.carb_total, target.carb_g_target if target else None),
        'fat': _percent(rollup.fat_total, target.fat_g_target if target else None),
    }

    return render(request, 'journal/dashboard.html', {
        'date': today,
        'prev_date': today - timedelta(days=1),
        'next_date': today + timedelta(days=1),
        'target': target,
        'rollup': rollup,
        'progress': progress,
        'entries_by_slot': entries_by_slot,
        'slot_choices': MealSlot.choices,
        'templates': MealTemplate.objects.filter(user=user),
    })


# ----- log / delete meal ----------------------------------------------------

@require_POST
def log_meal(request):
    user = request.tracker_user
    food_id = request.POST.get('food_id')
    quantity_g = request.POST.get('quantity_g')
    meal_slot = request.POST.get('meal_slot')
    date_str = request.POST.get('date')

    try:
        food = Food.objects.get(pk=food_id)
        qty = Decimal(quantity_g)
    except (Food.DoesNotExist, TypeError, InvalidOperation):
        return HttpResponseBadRequest('Invalid food or quantity')

    if meal_slot not in dict(MealSlot.choices):
        return HttpResponseBadRequest('Invalid meal slot')

    log_date = _parse_date_or_today(date_str)
    entry = MealEntry(user=user, date=log_date, meal_slot=meal_slot, food=food, quantity_g=qty)
    try:
        entry.full_clean()
    except ValidationError as e:
        return HttpResponseBadRequest(f'Validation failed: {e}')
    entry.save()

    Food.objects.filter(pk=food.pk).update(usage_count=food.usage_count + 1)

    if request.headers.get('HX-Request'):
        return redirect(reverse('journal:dashboard_for_date', args=[log_date.isoformat()]))
    return redirect('journal:dashboard_for_date', date_str=log_date.isoformat())


@require_POST
def delete_entry(request, pk):
    # User-scoped get_object_or_404 — accessing another user's entry returns 404.
    entry = get_object_or_404(MealEntry, pk=pk, user=request.tracker_user)
    date_str = entry.date.isoformat()
    entry.delete()
    return redirect('journal:dashboard_for_date', date_str=date_str)


# ----- targets --------------------------------------------------------------

def targets(request):
    user = request.tracker_user
    if request.method == 'POST':
        try:
            DailyTarget.objects.update_or_create(
                user=user, effective_from=djtz.localdate(),
                defaults=dict(
                    kcal_target=Decimal(request.POST['kcal_target']),
                    protein_g_target=Decimal(request.POST['protein_g_target']),
                    carb_g_target=Decimal(request.POST['carb_g_target']),
                    fat_g_target=Decimal(request.POST['fat_g_target']),
                ),
            )
            messages.success(request, 'Target saved.')
        except (KeyError, InvalidOperation):
            messages.error(request, 'Invalid target values.')
        return redirect('journal:targets')

    current = DailyTarget.effective_on(user, djtz.localdate())
    history = DailyTarget.objects.filter(user=user)[:10]
    return render(request, 'journal/targets.html', {
        'current': current, 'history': history,
    })


# ----- meal plans -----------------------------------------------------------

def plans_list(request):
    plans = MealPlan.objects.filter(user=request.tracker_user)
    return render(request, 'journal/plans_list.html', {'plans': plans})


def plan_create(request):
    if request.method == 'POST':
        try:
            week_start = datetime.strptime(request.POST['week_start_date'], '%Y-%m-%d').date()
        except (KeyError, ValueError):
            return HttpResponseBadRequest('Invalid week_start_date')
        week_start = week_start - timedelta(days=week_start.weekday())
        plan = MealPlan.objects.create(
            user=request.tracker_user,
            name=request.POST.get('name', f'Plan for {week_start}'),
            week_start_date=week_start,
        )
        return redirect('journal:plan_detail', pk=plan.pk)

    today = djtz.localdate()
    monday = today - timedelta(days=today.weekday())
    return render(request, 'journal/plan_create.html', {'default_week_start': monday})


def plan_detail(request, pk):
    plan = get_object_or_404(MealPlan, pk=pk, user=request.tracker_user)
    grid = {}
    for day in range(7):
        grid[day] = {slot.value: [] for slot in _slot_order()}
    for entry in plan.entries.select_related('food'):
        grid[entry.day_of_week].setdefault(entry.meal_slot, []).append(entry)

    day_dates = [plan.week_start_date + timedelta(days=i) for i in range(7)]
    return render(request, 'journal/plan_detail.html', {
        'plan': plan,
        'grid': grid,
        'day_dates': day_dates,
        'slot_choices': MealSlot.choices,
    })


@require_POST
def plan_add_entry(request, pk):
    plan = get_object_or_404(MealPlan, pk=pk, user=request.tracker_user)
    try:
        food = Food.objects.get(pk=request.POST['food_id'])
        qty = Decimal(request.POST['quantity_g'])
        day = int(request.POST['day_of_week'])
        slot = request.POST['meal_slot']
    except (Food.DoesNotExist, KeyError, ValueError, InvalidOperation):
        return HttpResponseBadRequest('Invalid input')

    if slot not in dict(MealSlot.choices) or not 0 <= day <= 6:
        return HttpResponseBadRequest('Invalid day or slot')

    MealPlanEntry.objects.create(
        plan=plan, day_of_week=day, meal_slot=slot, food=food, quantity_g=qty,
    )
    return redirect('journal:plan_detail', pk=plan.pk)


@require_POST
def plan_apply(request, pk):
    plan = get_object_or_404(MealPlan, pk=pk, user=request.tracker_user)
    created_count = 0
    with transaction.atomic():
        for entry in plan.entries.all():
            log_date = plan.week_start_date + timedelta(days=entry.day_of_week)
            MealEntry.objects.create(
                user=request.tracker_user,
                date=log_date, meal_slot=entry.meal_slot,
                food=entry.food, quantity_g=entry.quantity_g,
            )
            created_count += 1
    messages.success(request, f'Applied plan: {created_count} entries logged.')
    return redirect('journal:dashboard_for_date', date_str=plan.week_start_date.isoformat())


# ----- templates ------------------------------------------------------------

def templates_list(request):
    return render(request, 'journal/templates_list.html', {
        'templates': MealTemplate.objects.filter(user=request.tracker_user),
    })


@require_POST
def template_apply(request, pk):
    template = get_object_or_404(MealTemplate, pk=pk, user=request.tracker_user)
    slot = request.POST.get('meal_slot', MealSlot.BREAKFAST)
    if slot not in dict(MealSlot.choices):
        return HttpResponseBadRequest('Invalid slot')
    log_date = _parse_date_or_today(request.POST.get('date'))
    with transaction.atomic():
        for item in template.item_set.select_related('food'):
            MealEntry.objects.create(
                user=request.tracker_user,
                date=log_date, meal_slot=slot,
                food=item.food, quantity_g=item.quantity_g,
            )
    return redirect('journal:dashboard_for_date', date_str=log_date.isoformat())
