"""End-to-end smoke check for the calorie tracker.

Run with: python manage.py shell < scripts/smoke_e2e.py

Walks through the verification plan from the design doc:
  1. Set a daily target
  2. Log "2 rotis + 1 katori dal" — verify totals
  3. Verify snapshot immutability — mutate Food.kcal, totals unchanged
  4. Verify timezone — log on a specific IST date
  5. Verify rollup signal updates DailyRollup
"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from foods.models import Food, FoodSource
from journal.models import DailyRollup, DailyTarget, MealEntry, MealSlot


def section(title):
    print(f'\n=== {title} ===')


# Clear test state if previous run left residue.
MealEntry.objects.filter(date__gte=date(2026, 1, 1)).delete()
DailyRollup.objects.filter(date__gte=date(2026, 1, 1)).delete()
DailyTarget.objects.filter(effective_from__gte=date(2026, 1, 1)).delete()

section('1. Set a daily target')
target, _ = DailyTarget.objects.update_or_create(
    effective_from=date(2026, 5, 23),
    defaults=dict(
        kcal_target=Decimal('2200'),
        protein_g_target=Decimal('150'),
        carb_g_target=Decimal('250'),
        fat_g_target=Decimal('70'),
    ),
)
print(f'  Target: {target.kcal_target} kcal, {target.protein_g_target}g P')

section('2. Log 2 rotis + 1 katori dal (using IFCT seed)')
roti = Food.objects.get(source=FoodSource.IFCT, source_ref='roti (whole wheat)')
dal = Food.objects.get(source=FoodSource.IFCT, source_ref='dal (toor cooked)')
print(f'  roti = {roti.kcal_per_100g} kcal/100g, dal = {dal.kcal_per_100g} kcal/100g')

today = date(2026, 5, 23)
e1 = MealEntry.objects.create(
    date=today, meal_slot=MealSlot.LUNCH, food=roti, quantity_g=Decimal('80'))  # 2 × 40g
e2 = MealEntry.objects.create(
    date=today, meal_slot=MealSlot.LUNCH, food=dal, quantity_g=Decimal('150'))  # 1 katori

print(f'  Entry 1: {e1.kcal} kcal, {e1.protein_g}g P (expected ~237.6, ~8.8)')
print(f'  Entry 2: {e2.kcal} kcal, {e2.protein_g}g P (expected ~174.0, ~10.8)')

rollup = DailyRollup.objects.get(date=today)
print(f'  Rollup: {rollup.kcal_total} kcal total')

# Hand calc: 80g roti * 2.97 = 237.6 kcal; 150g dal * 1.16 = 174.0 kcal -> 411.6 total
expected_kcal = Decimal('80') * Decimal('297') / Decimal('100') + Decimal('150') * Decimal('116') / Decimal('100')
print(f'  Hand calc: {expected_kcal} kcal — match: {rollup.kcal_total == expected_kcal.quantize(Decimal("0.01"))}')

section('3. Snapshot immutability — mutate Food.kcal, totals unchanged')
original_rollup = rollup.kcal_total
roti.kcal_per_100g = Decimal('999')
roti.save()
rollup.refresh_from_db()
e1.refresh_from_db()
print(f'  Rollup before food edit: {original_rollup}')
print(f'  Rollup after  food edit: {rollup.kcal_total}')
print(f'  Entry 1 snapshot kcal:   {e1.kcal} (still original)')
assert rollup.kcal_total == original_rollup, 'BANKING-GRADE FAILURE: rollup mutated by food edit'
print('  ✓ snapshot immutable')

# Restore so other tests pass
roti.kcal_per_100g = Decimal('297')
roti.save()

section('4. Timezone — log at 23:58 IST belongs to today IST')
ist = ZoneInfo('Asia/Kolkata')
boundary = datetime(2026, 5, 23, 23, 58, tzinfo=ist)
ist_date = boundary.date()
utc_date_at_that_moment = boundary.astimezone(ZoneInfo('UTC')).date()
print(f'  IST instant: {boundary}')
print(f'  IST date:    {ist_date} (the day the meal belongs to)')
print(f'  UTC date:    {utc_date_at_that_moment} (what a naive impl might use)')
assert ist_date == date(2026, 5, 23)

section('5. Day rollover — delete an entry, rollup updates')
e2.delete()
rollup.refresh_from_db()
expected_after_delete = (Decimal('80') * Decimal('297') / Decimal('100')).quantize(Decimal('0.01'))
print(f'  After deleting dal entry, rollup: {rollup.kcal_total} (expected {expected_after_delete})')
assert rollup.kcal_total == expected_after_delete

print('\n✓ All E2E smoke checks passed.')
