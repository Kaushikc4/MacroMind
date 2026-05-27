"""Signal handlers — keep DailyRollup in sync per (user, date)."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver

from .models import DailyRollup, MealEntry


def _recompute_rollup_for(user, date):
    if user is None:
        return
    with transaction.atomic():
        rollup, _ = DailyRollup.objects.select_for_update().get_or_create(user=user, date=date)
        totals = MealEntry.objects.filter(user=user, date=date).aggregate(
            kcal=Sum('kcal'),
            protein=Sum('protein_g'),
            carb=Sum('carb_g'),
            fat=Sum('fat_g'),
            fiber=Sum('fiber_g'),
        )
        rollup.kcal_total = totals['kcal'] or Decimal('0')
        rollup.protein_total = totals['protein'] or Decimal('0')
        rollup.carb_total = totals['carb'] or Decimal('0')
        rollup.fat_total = totals['fat'] or Decimal('0')
        rollup.fiber_total = totals['fiber'] or Decimal('0')
        rollup.save()


@receiver(post_save, sender=MealEntry)
def update_rollup_on_save(sender, instance, **kwargs):
    _recompute_rollup_for(instance.user, instance.date)


@receiver(post_delete, sender=MealEntry)
def update_rollup_on_delete(sender, instance, **kwargs):
    _recompute_rollup_for(instance.user, instance.date)
